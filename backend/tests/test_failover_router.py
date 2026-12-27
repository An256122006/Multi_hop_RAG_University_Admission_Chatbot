"""Unit tests proving zero-downtime multi-provider LLM failover & circuit-breaker recovery."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.database import Database
from app.core.security import KeyCipher
from app.llm.provider_store import ActiveProviderConfig, LLMProviderStore
from app.llm.router import AllProvidersFailedError, ResilientLLMRouter
from app.models.schemas import LLMProviderCreate, LLMProviderUpdate


class FakeHttpError(Exception):
    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code


def _make_fake_client(behavior: dict[str, object]):
    def factory(cfg: ActiveProviderConfig):
        action = behavior[cfg.name]

        class _Completions:
            async def create(self, **kwargs):
                if isinstance(action, Exception):
                    raise action
                if kwargs.get("stream"):
                    async def _gen():
                        for tok in str(action).split(" "):
                            yield SimpleNamespace(
                                choices=[SimpleNamespace(delta=SimpleNamespace(content=tok + " "))]
                            )
                    return _gen()
                return SimpleNamespace(
                    choices=[SimpleNamespace(message=SimpleNamespace(content=str(action)))]
                )

        return SimpleNamespace(chat=SimpleNamespace(completions=_Completions()))

    return factory


@pytest.mark.asyncio
async def test_automatic_failover_on_401_and_429(tmp_path: Path):
    db = Database(tmp_path / "failover.db")
    store = LLMProviderStore(db, KeyCipher("unit-test-secret-key"))

    p1 = store.create_provider(
        LLMProviderCreate(
            name="Key1-Invalid",
            provider_type="openrouter",
            model_name="google/gemini-2.5-flash",
            api_key="sk-bad-key-11111111",
            priority=1,
        )
    )
    p2 = store.create_provider(
        LLMProviderCreate(
            name="Key2-RateLimited",
            provider_type="groq",
            model_name="llama-3.3-70b-versatile",
            api_key="gsk-limited-22222222",
            priority=2,
        )
    )
    p3 = store.create_provider(
        LLMProviderCreate(
            name="Key3-HealthyBackup",
            provider_type="openai",
            model_name="gpt-4o-mini",
            api_key="sk-good-backup-33333333",
            priority=3,
        )
    )

    router = ResilientLLMRouter(
        store,
        client_factory=_make_fake_client(
            {
                "Key1-Invalid": FakeHttpError(401, "Invalid API key"),
                "Key2-RateLimited": FakeHttpError(429, "Quota exceeded"),
                "Key3-HealthyBackup": "Trả lời thành công từ backup [C1]",
            }
        ),
    )

    result = await router.complete([{"role": "user", "content": "Học phí CNTT?"}])
    assert result.provider_id == p3.id
    assert result.failover_triggered is True
    assert len(result.attempts) == 3
    assert result.attempts[0].error_type == "auth_error"
    assert result.attempts[1].error_type == "rate_limit"
    assert result.attempts[2].success is True

    # Verify circuit-breaker persisted statuses cleanly
    assert store.get_provider(p1.id).status == "invalid"
    assert store.get_provider(p2.id).status == "cooldown"
    assert store.get_provider(p3.id).status == "healthy"

    # Next request skips Key1-Invalid & prioritizes healthy Key3 immediately!
    chain = store.get_candidate_chain()
    assert chain[0].id == p3.id
    assert all(c.id != p1.id for c in chain)

    # Failover audit event recorded
    events = store.list_failover_events()
    assert len(events) >= 1
    assert events[0].to_provider_id == p3.id

    # Replacing Key1 API key automatically restores it to `healthy`!
    restored = store.update_provider(p1.id, LLMProviderUpdate(api_key="sk-new-valid-99999999"))
    assert restored is not None
    assert restored.status == "healthy"
    assert restored.consecutive_failures == 0


@pytest.mark.asyncio
async def test_streaming_pre_first_token_failover(tmp_path: Path):
    db = Database(tmp_path / "stream.db")
    store = LLMProviderStore(db, KeyCipher("unit-test-secret-key"))

    store.create_provider(
        LLMProviderCreate(
            name="Primary-503",
            provider_type="openrouter",
            model_name="google/gemini-2.5-flash",
            api_key="sk-primary-12345678",
            priority=1,
        )
    )
    backup = store.create_provider(
        LLMProviderCreate(
            name="Backup-Stream-OK",
            provider_type="groq",
            model_name="llama-3.3-70b-versatile",
            api_key="gsk-backup-87654321",
            priority=2,
        )
    )

    router = ResilientLLMRouter(
        store,
        client_factory=_make_fake_client(
            {
                "Primary-503": FakeHttpError(503, "Service temporarily unavailable"),
                "Backup-Stream-OK": "PTIT học phí 1.020.000 VNĐ/tín chỉ",
            }
        ),
    )

    cfg, attempts, stream_iter = await router.stream([{"role": "user", "content": "test"}])
    tokens = [tok async for tok in stream_iter]
    assert cfg.id == backup.id
    assert len(attempts) == 2
    assert "1.020.000" in "".join(tokens)


@pytest.mark.asyncio
async def test_all_providers_failed_raises_cleanly(tmp_path: Path):
    db = Database(tmp_path / "allfail.db")
    store = LLMProviderStore(db, KeyCipher("unit-test-secret-key"))
    store.create_provider(
        LLMProviderCreate(
            name="OnlyKey-Dead",
            provider_type="openai",
            model_name="gpt-4o-mini",
            api_key="sk-dead-12345678",
            priority=1,
        )
    )
    router = ResilientLLMRouter(
        store,
        client_factory=_make_fake_client({"OnlyKey-Dead": FakeHttpError(500, "Server boom")}),
    )
    with pytest.raises(AllProvidersFailedError) as exc_info:
        await router.complete([{"role": "user", "content": "hello"}])
    assert len(exc_info.value.attempts) == 1
