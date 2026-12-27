"""Encrypted Supabase-first store for Multi-Provider LLM API Keys, priorities, and circuit-breaker state."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from app.core.config import Settings
from app.core.database import Database
from app.core.security import KeyCipher, mask_api_key
from app.core.supabase_client import SupabaseAdminClient
from app.models.schemas import (
    FailoverEventOut,
    LLMProviderCreate,
    LLMProviderOut,
    LLMProviderUpdate,
    PriorityReorderItem,
)

logger = logging.getLogger(__name__)

DEFAULT_BASE_URLS: dict[str, str] = {
    "openrouter": "https://openrouter.ai/api/v1",
    "groq": "https://api.groq.com/openai/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/",
    "openai": "https://api.openai.com/v1",
    "ollama": "http://localhost:11434/v1",
    "custom": "https://api.openai.com/v1",
}


@dataclass
class ActiveProviderConfig:
    id: str
    name: str
    provider_type: str
    base_url: str
    model_name: str
    api_key: str
    priority: int
    timeout_seconds: float
    status: str
    consecutive_failures: int


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


class LLMProviderStore:
    """Manages CRUD, Fernet encryption, health/cooldown metrics, and failover logs in Supabase (or SQLite fallback)."""

    def __init__(
        self,
        db: Database,
        cipher: KeyCipher,
        sb: SupabaseAdminClient | None = None,
    ) -> None:
        self.db = db
        self.cipher = cipher
        self.sb = sb or SupabaseAdminClient()

    def _row_to_out(self, row: Any) -> LLMProviderOut:
        return LLMProviderOut(
            id=str(row["id"]),
            name=str(row["name"]),
            provider_type=str(row["provider_type"]),
            base_url=str(row["base_url"]),
            model_name=str(row["model_name"]),
            api_key_masked=str(row["api_key_masked"]),
            priority=int(row["priority"]),
            is_enabled=bool(row["is_enabled"]),
            timeout_seconds=float(row["timeout_seconds"]),
            status=str(row["status"]),
            cooldown_until=row["cooldown_until"],
            consecutive_failures=int(row["consecutive_failures"]),
            total_requests=int(row["total_requests"]),
            total_successes=int(row["total_successes"]),
            total_failures=int(row["total_failures"]),
            avg_latency_ms=round(float(row["avg_latency_ms"] or 0.0), 1),
            last_error=row["last_error"],
            last_used_at=row["last_used_at"],
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    def seed_from_settings(self, settings: Settings) -> int:
        """Seed initial LLM providers from environment variables if database has none yet."""
        if self.list_providers():
            return 0

        seeds: list[LLMProviderCreate] = []
        if settings.openrouter_api_key:
            seeds.append(
                LLMProviderCreate(
                    name="OpenRouter Primary (Gemini 2.5 Flash)",
                    provider_type="openrouter",
                    model_name=settings.openrouter_model,
                    api_key=settings.openrouter_api_key,
                    priority=1,
                )
            )
            if settings.openrouter_fallback_model:
                seeds.append(
                    LLMProviderCreate(
                        name="OpenRouter Secondary (GPT-4o-mini)",
                        provider_type="openrouter",
                        model_name=settings.openrouter_fallback_model,
                        api_key=settings.openrouter_api_key,
                        priority=3,
                    )
                )
        if settings.groq_api_key:
            seeds.append(
                LLMProviderCreate(
                    name="Groq Fast Failover (Llama-3.3-70B)",
                    provider_type="groq",
                    model_name=settings.groq_model,
                    api_key=settings.groq_api_key,
                    priority=2,
                )
            )
        if settings.gemini_api_key:
            seeds.append(
                LLMProviderCreate(
                    name="Google Gemini Direct",
                    provider_type="gemini",
                    model_name=settings.gemini_model,
                    api_key=settings.gemini_api_key,
                    priority=4,
                )
            )
        if settings.openai_api_key:
            seeds.append(
                LLMProviderCreate(
                    name="OpenAI Direct",
                    provider_type="openai",
                    model_name=settings.openai_model,
                    api_key=settings.openai_api_key,
                    priority=5,
                )
            )
        if settings.ollama_base_url:
            seeds.append(
                LLMProviderCreate(
                    name="Ollama Self-Hosted Local",
                    provider_type="ollama",
                    base_url=settings.ollama_base_url,
                    model_name=settings.ollama_model,
                    api_key="ollama",
                    priority=6,
                )
            )

        for item in seeds:
            self.create_provider(item)
        if seeds:
            logger.info("Seeded %d LLM providers from environment variables.", len(seeds))
        return len(seeds)

    def list_providers(self) -> list[LLMProviderOut]:
        if self.sb.enabled:
            rows = self.sb.select("llm_providers", {"order": "priority.asc,created_at.asc"})
            return [self._row_to_out(r) for r in rows]
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM llm_providers ORDER BY priority ASC, created_at ASC"
            ).fetchall()
        return [self._row_to_out(r) for r in rows]

    def get_provider(self, provider_id: str) -> LLMProviderOut | None:
        if self.sb.enabled:
            row = self.sb.select_one("llm_providers", {"id": f"eq.{provider_id}"})
            return self._row_to_out(row) if row else None
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM llm_providers WHERE id = ?", (provider_id,)).fetchone()
        return self._row_to_out(row) if row else None

    def get_active_config(self, provider_id: str) -> ActiveProviderConfig | None:
        row: Any
        if self.sb.enabled:
            row = self.sb.select_one("llm_providers", {"id": f"eq.{provider_id}"})
        else:
            with self.db.connect() as conn:
                row = conn.execute("SELECT * FROM llm_providers WHERE id = ?", (provider_id,)).fetchone()
        if not row:
            return None
        return ActiveProviderConfig(
            id=str(row["id"]),
            name=str(row["name"]),
            provider_type=str(row["provider_type"]),
            base_url=str(row["base_url"]),
            model_name=str(row["model_name"]),
            api_key=self.cipher.decrypt(str(row["api_key_encrypted"])),
            priority=int(row["priority"]),
            timeout_seconds=float(row["timeout_seconds"]),
            status=str(row["status"]),
            consecutive_failures=int(row["consecutive_failures"]),
        )

    def get_candidate_chain(self, preferred_provider_id: str | None = None) -> list[ActiveProviderConfig]:
        now = datetime.now(timezone.utc)
        if self.sb.enabled:
            rows = self.sb.select(
                "llm_providers",
                {"is_enabled": "eq.true", "order": "priority.asc,created_at.asc"},
            )
        else:
            with self.db.connect() as conn:
                rows = conn.execute(
                    "SELECT * FROM llm_providers WHERE is_enabled = 1 ORDER BY priority ASC, created_at ASC"
                ).fetchall()

        healthy: list[ActiveProviderConfig] = []
        half_open: list[ActiveProviderConfig] = []
        in_cooldown: list[ActiveProviderConfig] = []

        for row in rows:
            status_val = str(row["status"])
            if status_val == "invalid":
                continue

            cfg = ActiveProviderConfig(
                id=str(row["id"]),
                name=str(row["name"]),
                provider_type=str(row["provider_type"]),
                base_url=str(row["base_url"]),
                model_name=str(row["model_name"]),
                api_key=self.cipher.decrypt(str(row["api_key_encrypted"])),
                priority=int(row["priority"]),
                timeout_seconds=float(row["timeout_seconds"]),
                status=status_val,
                consecutive_failures=int(row["consecutive_failures"]),
            )
            if status_val == "healthy":
                healthy.append(cfg)
            elif status_val == "cooldown":
                cd = _parse_iso(row["cooldown_until"])
                if cd is None or cd <= now:
                    half_open.append(cfg)
                else:
                    in_cooldown.append(cfg)

        chain = healthy + half_open + in_cooldown
        if preferred_provider_id:
            preferred = [p for p in chain if p.id == preferred_provider_id]
            others = [p for p in chain if p.id != preferred_provider_id]
            chain = preferred + others
        return chain

    def create_provider(self, data: LLMProviderCreate) -> LLMProviderOut:
        now = _now_iso()
        pid = f"prov_{uuid.uuid4().hex[:10]}"
        base_url = (data.base_url or "").strip() or DEFAULT_BASE_URLS.get(
            data.provider_type, DEFAULT_BASE_URLS["custom"]
        )
        raw_key = data.api_key.strip()
        if data.provider_type == "ollama" and not raw_key:
            raw_key = "ollama"

        encrypted = self.cipher.encrypt(raw_key)
        masked = mask_api_key(raw_key)
        status_val = "healthy" if data.is_enabled else "disabled"

        if self.sb.enabled:
            rows = self.sb.insert(
                "llm_providers",
                {
                    "id": pid,
                    "name": data.name.strip(),
                    "provider_type": data.provider_type,
                    "base_url": base_url,
                    "model_name": data.model_name.strip(),
                    "api_key_encrypted": encrypted,
                    "api_key_masked": masked,
                    "priority": data.priority,
                    "is_enabled": bool(data.is_enabled),
                    "timeout_seconds": data.timeout_seconds,
                    "status": status_val,
                    "created_at": now,
                    "updated_at": now,
                },
            )
            return self._row_to_out(rows[0])

        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO llm_providers (
                    id, name, provider_type, base_url, model_name,
                    api_key_encrypted, api_key_masked, priority, is_enabled,
                    timeout_seconds, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pid,
                    data.name.strip(),
                    data.provider_type,
                    base_url,
                    data.model_name.strip(),
                    encrypted,
                    masked,
                    data.priority,
                    1 if data.is_enabled else 0,
                    data.timeout_seconds,
                    status_val,
                    now,
                    now,
                ),
            )
        out = self.get_provider(pid)
        assert out is not None
        return out

    def update_provider(self, provider_id: str, data: LLMProviderUpdate) -> LLMProviderOut | None:
        row: Any
        if self.sb.enabled:
            row = self.sb.select_one("llm_providers", {"id": f"eq.{provider_id}"})
        else:
            with self.db.connect() as conn:
                row = conn.execute("SELECT * FROM llm_providers WHERE id = ?", (provider_id,)).fetchone()
        if not row:
            return None

        name = data.name.strip() if data.name is not None else str(row["name"])
        provider_type = data.provider_type if data.provider_type is not None else str(row["provider_type"])
        base_url = (
            data.base_url.strip()
            if data.base_url is not None and data.base_url.strip()
            else str(row["base_url"])
        )
        model_name = data.model_name.strip() if data.model_name is not None else str(row["model_name"])
        priority = data.priority if data.priority is not None else int(row["priority"])
        is_enabled_bool = data.is_enabled if data.is_enabled is not None else bool(row["is_enabled"])
        timeout_seconds = (
            data.timeout_seconds if data.timeout_seconds is not None else float(row["timeout_seconds"])
        )

        encrypted = str(row["api_key_encrypted"])
        masked = str(row["api_key_masked"])
        status_val = str(row["status"])
        cooldown_until = row["cooldown_until"]
        consecutive_failures = int(row["consecutive_failures"])
        last_error = row["last_error"]

        if data.api_key is not None and data.api_key.strip():
            encrypted = self.cipher.encrypt(data.api_key.strip())
            masked = mask_api_key(data.api_key.strip())
            status_val = "healthy" if is_enabled_bool else "disabled"
            cooldown_until = None
            consecutive_failures = 0
            last_error = None
        elif data.is_enabled is not None:
            if not data.is_enabled:
                status_val = "disabled"
            elif status_val == "disabled":
                status_val = "healthy"

        if self.sb.enabled:
            updated = self.sb.patch(
                "llm_providers",
                {"id": f"eq.{provider_id}"},
                {
                    "name": name,
                    "provider_type": provider_type,
                    "base_url": base_url,
                    "model_name": model_name,
                    "api_key_encrypted": encrypted,
                    "api_key_masked": masked,
                    "priority": priority,
                    "is_enabled": is_enabled_bool,
                    "timeout_seconds": timeout_seconds,
                    "status": status_val,
                    "cooldown_until": cooldown_until,
                    "consecutive_failures": consecutive_failures,
                    "last_error": last_error,
                    "updated_at": _now_iso(),
                },
            )
            return self._row_to_out(updated[0]) if updated else None

        with self.db.connect() as conn:
            conn.execute(
                """
                UPDATE llm_providers SET
                    name=?, provider_type=?, base_url=?, model_name=?,
                    api_key_encrypted=?, api_key_masked=?, priority=?, is_enabled=?,
                    timeout_seconds=?, status=?, cooldown_until=?, consecutive_failures=?,
                    last_error=?, updated_at=?
                WHERE id=?
                """,
                (
                    name,
                    provider_type,
                    base_url,
                    model_name,
                    encrypted,
                    masked,
                    priority,
                    1 if is_enabled_bool else 0,
                    timeout_seconds,
                    status_val,
                    cooldown_until,
                    consecutive_failures,
                    last_error,
                    _now_iso(),
                    provider_id,
                ),
            )
        return self.get_provider(provider_id)

    def delete_provider(self, provider_id: str) -> bool:
        if self.sb.enabled:
            deleted = self.sb.delete("llm_providers", {"id": f"eq.{provider_id}"}, returning=True)
            return len(deleted) > 0
        with self.db.connect() as conn:
            cur = conn.execute("DELETE FROM llm_providers WHERE id = ?", (provider_id,))
        return cur.rowcount > 0

    def reorder_priorities(self, items: list[PriorityReorderItem]) -> list[LLMProviderOut]:
        now = _now_iso()
        if self.sb.enabled:
            for item in items:
                self.sb.patch(
                    "llm_providers",
                    {"id": f"eq.{item.id}"},
                    {"priority": item.priority, "updated_at": now},
                    returning=False,
                )
            return self.list_providers()
        with self.db.connect() as conn:
            for item in items:
                conn.execute(
                    "UPDATE llm_providers SET priority = ?, updated_at = ? WHERE id = ?",
                    (item.priority, now, item.id),
                )
        return self.list_providers()

    def reset_health(self, provider_id: str) -> LLMProviderOut | None:
        if self.sb.enabled:
            row = self.sb.select_one("llm_providers", {"id": f"eq.{provider_id}"})
            if not row:
                return None
            new_status = "healthy" if row["is_enabled"] else "disabled"
            updated = self.sb.patch(
                "llm_providers",
                {"id": f"eq.{provider_id}"},
                {
                    "status": new_status,
                    "cooldown_until": None,
                    "consecutive_failures": 0,
                    "last_error": None,
                    "updated_at": _now_iso(),
                },
            )
            return self._row_to_out(updated[0]) if updated else None

        with self.db.connect() as conn:
            row = conn.execute("SELECT is_enabled FROM llm_providers WHERE id = ?", (provider_id,)).fetchone()
            if not row:
                return None
            new_status = "healthy" if row["is_enabled"] else "disabled"
            conn.execute(
                """
                UPDATE llm_providers SET
                    status = ?, cooldown_until = NULL, consecutive_failures = 0,
                    last_error = NULL, updated_at = ?
                WHERE id = ?
                """,
                (new_status, _now_iso(), provider_id),
            )
        return self.get_provider(provider_id)

    def record_success(self, provider_id: str, latency_ms: float) -> None:
        now = _now_iso()
        if self.sb.enabled:
            row = self.sb.select_one(
                "llm_providers",
                {"select": "total_requests,total_successes,avg_latency_ms", "id": f"eq.{provider_id}"},
            )
            if not row:
                return
            total_req = int(row["total_requests"]) + 1
            total_ok = int(row["total_successes"]) + 1
            prev_avg = float(row["avg_latency_ms"] or 0.0)
            new_avg = ((prev_avg * (total_ok - 1)) + latency_ms) / total_ok
            self.sb.patch(
                "llm_providers",
                {"id": f"eq.{provider_id}"},
                {
                    "status": "healthy",
                    "cooldown_until": None,
                    "consecutive_failures": 0,
                    "total_requests": total_req,
                    "total_successes": total_ok,
                    "avg_latency_ms": round(new_avg, 2),
                    "last_error": None,
                    "last_used_at": now,
                    "updated_at": now,
                },
                returning=False,
            )
            return

        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT total_requests, total_successes, avg_latency_ms FROM llm_providers WHERE id = ?",
                (provider_id,),
            ).fetchone()
            if not row:
                return
            total_req = int(row["total_requests"]) + 1
            total_ok = int(row["total_successes"]) + 1
            prev_avg = float(row["avg_latency_ms"] or 0.0)
            new_avg = ((prev_avg * (total_ok - 1)) + latency_ms) / total_ok
            conn.execute(
                """
                UPDATE llm_providers SET
                    status = 'healthy',
                    cooldown_until = NULL,
                    consecutive_failures = 0,
                    total_requests = ?,
                    total_successes = ?,
                    avg_latency_ms = ?,
                    last_error = NULL,
                    last_used_at = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (total_req, total_ok, round(new_avg, 2), now, now, provider_id),
            )

    def record_failure(
        self,
        provider_id: str,
        error_type: str,
        error_message: str,
        http_status: int | None = None,
    ) -> None:
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat()

        if self.sb.enabled:
            row = self.sb.select_one(
                "llm_providers",
                {"select": "consecutive_failures,total_requests,total_failures", "id": f"eq.{provider_id}"},
            )
            if not row:
                return
            consec = int(row["consecutive_failures"]) + 1
            total_req = int(row["total_requests"]) + 1
            total_fail = int(row["total_failures"]) + 1
            new_status, cooldown_until = self._classify_failure(now_dt, consec, error_type, http_status)
            self.sb.patch(
                "llm_providers",
                {"id": f"eq.{provider_id}"},
                {
                    "status": new_status,
                    "cooldown_until": cooldown_until,
                    "consecutive_failures": consec,
                    "total_requests": total_req,
                    "total_failures": total_fail,
                    "last_error": error_message[:500],
                    "last_used_at": now,
                    "updated_at": now,
                },
                returning=False,
            )
            return

        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT consecutive_failures, total_requests, total_failures FROM llm_providers WHERE id = ?",
                (provider_id,),
            ).fetchone()
            if not row:
                return
            consec = int(row["consecutive_failures"]) + 1
            total_req = int(row["total_requests"]) + 1
            total_fail = int(row["total_failures"]) + 1
            new_status, cooldown_until = self._classify_failure(now_dt, consec, error_type, http_status)
            conn.execute(
                """
                UPDATE llm_providers SET
                    status = ?,
                    cooldown_until = ?,
                    consecutive_failures = ?,
                    total_requests = ?,
                    total_failures = ?,
                    last_error = ?,
                    last_used_at = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    new_status,
                    cooldown_until,
                    consec,
                    total_req,
                    total_fail,
                    error_message[:500],
                    now,
                    now,
                    provider_id,
                ),
            )

    @staticmethod
    def _classify_failure(
        now_dt: datetime, consec: int, error_type: str, http_status: int | None
    ) -> tuple[str, str | None]:
        if http_status in (401, 403) or error_type == "auth_error":
            return "invalid", None
        if http_status == 402 or error_type == "quota_exhausted":
            return "cooldown", (now_dt + timedelta(minutes=30)).isoformat()
        if http_status == 429 or error_type == "rate_limit":
            wait_sec = min(1800, 60 * (2 ** min(consec - 1, 5)))
            return "cooldown", (now_dt + timedelta(seconds=wait_sec)).isoformat()
        wait_sec = min(600, 30 * (2 ** min(consec - 1, 4)))
        return "cooldown", (now_dt + timedelta(seconds=wait_sec)).isoformat()

    def log_failover_event(
        self,
        request_id: str,
        from_provider_id: str | None,
        from_provider_name: str | None,
        to_provider_id: str | None,
        to_provider_name: str | None,
        error_type: str,
        error_message: str,
        http_status: int | None = None,
    ) -> None:
        now = _now_iso()
        if self.sb.enabled:
            self.sb.insert(
                "failover_events",
                {
                    "request_id": request_id,
                    "from_provider_id": from_provider_id,
                    "from_provider_name": from_provider_name,
                    "to_provider_id": to_provider_id,
                    "to_provider_name": to_provider_name,
                    "error_type": error_type,
                    "error_message": error_message[:500],
                    "http_status": http_status,
                    "created_at": now,
                },
                returning=False,
            )
            return

        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO failover_events (
                    request_id, from_provider_id, from_provider_name,
                    to_provider_id, to_provider_name, error_type,
                    error_message, http_status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    request_id,
                    from_provider_id,
                    from_provider_name,
                    to_provider_id,
                    to_provider_name,
                    error_type,
                    error_message[:500],
                    http_status,
                    now,
                ),
            )

    def list_failover_events(self, limit: int = 50) -> list[FailoverEventOut]:
        if self.sb.enabled:
            rows = self.sb.select("failover_events", {"order": "id.desc", "limit": str(limit)})
        else:
            with self.db.connect() as conn:
                rows = conn.execute(
                    "SELECT * FROM failover_events ORDER BY id DESC LIMIT ?", (limit,)
                ).fetchall()
        return [
            FailoverEventOut(
                id=int(r["id"]),
                request_id=str(r["request_id"]),
                from_provider_id=r["from_provider_id"],
                from_provider_name=r["from_provider_name"],
                to_provider_id=r["to_provider_id"],
                to_provider_name=r["to_provider_name"],
                error_type=str(r["error_type"]),
                error_message=str(r["error_message"]),
                http_status=r["http_status"],
                created_at=str(r["created_at"]),
            )
            for r in rows
        ]
