"""Resilient Multi-Provider LLM Router with Automatic Circuit Breaker & Zero-Downtime Failover.

Supports OpenRouter, Groq, Google Gemini (OpenAI-compatible endpoint), OpenAI, Ollama, and Custom APIs.
If ANY API key or model fails (401/402/403/429/5xx/timeout), the router automatically switches to the
next healthy model/key in priority order — both for standard completion AND streaming SSE!
"""

from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Callable

import httpx
from openai import APIConnectionError, APIStatusError, APITimeoutError, AsyncOpenAI

from app.llm.provider_store import ActiveProviderConfig, LLMProviderStore
from app.models.schemas import FailoverAttempt, ProviderTestResult

logger = logging.getLogger(__name__)


@dataclass
class LLMCallResult:
    content: str
    provider_id: str | None
    provider_name: str
    model_name: str
    failover_triggered: bool = False
    attempts: list[FailoverAttempt] = field(default_factory=list)
    latency_ms: float = 0.0
    used_extractive_fallback: bool = False


class AllProvidersFailedError(RuntimeError):
    def __init__(self, message: str, attempts: list[FailoverAttempt]) -> None:
        super().__init__(message)
        self.attempts = attempts


def classify_error(exc: Exception) -> tuple[str, int | None, str]:
    """Classify OpenAI/HTTP/network failures for accurate circuit-breaker handling."""
    if isinstance(exc, APITimeoutError) or isinstance(exc, httpx.TimeoutException):
        return "timeout", 408, f"Request timed out: {exc}"
    if isinstance(exc, APIConnectionError) or isinstance(exc, httpx.ConnectError):
        return "connection_error", 503, f"Connection error: {exc}"
    if isinstance(exc, APIStatusError):
        code = getattr(exc, "status_code", None)
        msg = str(exc)
        lower = msg.lower()
        if code in (401, 403):
            return "auth_error", code, msg
        if code == 402 or "insufficient" in lower or "credit" in lower or "billing" in lower:
            return "quota_exhausted", code or 402, msg
        if code == 429 or "rate limit" in lower or "quota" in lower:
            return "rate_limit", 429, msg
        if code and code >= 500:
            return "upstream_5xx", code, msg
        return "api_status_error", code, msg

    # Custom/mocked errors in tests
    code = getattr(exc, "status_code", None)
    msg = str(exc)
    if code in (401, 403):
        return "auth_error", code, msg
    if code == 402:
        return "quota_exhausted", 402, msg
    if code == 429:
        return "rate_limit", 429, msg
    if code and int(code) >= 500:
        return "upstream_5xx", int(code), msg
    return "unknown_error", code, msg


class ResilientLLMRouter:
    """Routes LLM calls across all configured providers with instant automatic failover."""

    def __init__(
        self,
        store: LLMProviderStore,
        client_factory: Callable[[ActiveProviderConfig], Any] | None = None,
    ) -> None:
        self.store = store
        self._client_factory = client_factory or self._default_client_factory

    @staticmethod
    def _default_client_factory(cfg: ActiveProviderConfig) -> AsyncOpenAI:
        headers: dict[str, str] = {}
        if cfg.provider_type == "openrouter":
            headers["HTTP-Referer"] = "https://ptit-admission-rag.local"
            headers["X-Title"] = "PTIT Multi-hop RAG Chatbot"

        return AsyncOpenAI(
            api_key=cfg.api_key or "no-key",
            base_url=cfg.base_url,
            timeout=cfg.timeout_seconds,
            max_retries=0,  # Router handles multi-provider failover immediately without stalling
            default_headers=headers or None,
        )

    async def complete(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.1,
        max_tokens: int = 1200,
        json_mode: bool = False,
        preferred_provider_id: str | None = None,
        request_id: str | None = None,
    ) -> LLMCallResult:
        """Call the highest-priority healthy model; seamlessly failover on ANY error."""
        req_id = request_id or uuid.uuid4().hex[:12]
        candidates = self.store.get_candidate_chain(preferred_provider_id)
        if not candidates:
            raise AllProvidersFailedError("No enabled AI providers configured.", [])

        attempts: list[FailoverAttempt] = []
        failed_prev: tuple[ActiveProviderConfig, str, int | None, str] | None = None

        for cfg in candidates:
            t0 = time.perf_counter()
            try:
                client = self._client_factory(cfg)
                kwargs: dict[str, Any] = {
                    "model": cfg.model_name,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                }
                if json_mode and cfg.provider_type in ("openai", "groq", "openrouter", "gemini"):
                    kwargs["response_format"] = {"type": "json_object"}

                resp = await client.chat.completions.create(**kwargs)
                content = (resp.choices[0].message.content or "").strip()
                if not content:
                    raise RuntimeError("Empty response content from provider")

                latency_ms = round((time.perf_counter() - t0) * 1000, 1)
                self.store.record_success(cfg.id, latency_ms)

                attempts.append(
                    FailoverAttempt(
                        provider_id=cfg.id,
                        provider_name=cfg.name,
                        model_name=cfg.model_name,
                        success=True,
                        latency_ms=latency_ms,
                    )
                )

                # If a previous provider failed on this request, log the successful failover transition!
                if failed_prev is not None:
                    prev_cfg, err_type, http_code, err_msg = failed_prev
                    self.store.log_failover_event(
                        request_id=req_id,
                        from_provider_id=prev_cfg.id,
                        from_provider_name=f"{prev_cfg.name} ({prev_cfg.model_name})",
                        to_provider_id=cfg.id,
                        to_provider_name=f"{cfg.name} ({cfg.model_name})",
                        error_type=err_type,
                        error_message=err_msg,
                        http_status=http_code,
                    )

                return LLMCallResult(
                    content=content,
                    provider_id=cfg.id,
                    provider_name=cfg.name,
                    model_name=cfg.model_name,
                    failover_triggered=len(attempts) > 1,
                    attempts=attempts,
                    latency_ms=latency_ms,
                )
            except Exception as exc:
                latency_ms = round((time.perf_counter() - t0) * 1000, 1)
                err_type, http_code, err_msg = classify_error(exc)
                logger.warning(
                    "LLM provider [%s | %s] failed (%s, http=%s): %s -> failing over...",
                    cfg.name,
                    cfg.model_name,
                    err_type,
                    http_code,
                    err_msg[:200],
                )
                self.store.record_failure(cfg.id, err_type, err_msg, http_code)
                attempts.append(
                    FailoverAttempt(
                        provider_id=cfg.id,
                        provider_name=cfg.name,
                        model_name=cfg.model_name,
                        success=False,
                        latency_ms=latency_ms,
                        error_type=err_type,
                        error_message=err_msg[:240],
                        http_status=http_code,
                    )
                )
                failed_prev = (cfg, err_type, http_code, err_msg)

        if failed_prev is not None:
            prev_cfg, err_type, http_code, err_msg = failed_prev
            self.store.log_failover_event(
                request_id=req_id,
                from_provider_id=prev_cfg.id,
                from_provider_name=f"{prev_cfg.name} ({prev_cfg.model_name})",
                to_provider_id="extractive_fallback",
                to_provider_name="Extractive Grounded Fallback",
                error_type=err_type,
                error_message=err_msg,
                http_status=http_code,
            )

        raise AllProvidersFailedError("All configured LLM providers failed.", attempts)

    async def stream(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.1,
        max_tokens: int = 1400,
        preferred_provider_id: str | None = None,
        request_id: str | None = None,
    ) -> tuple[ActiveProviderConfig, list[FailoverAttempt], AsyncIterator[str]]:
        """Open a streaming response with pre-first-token failover protection.

        Awaits the VERY FIRST valid token chunk before returning the stream iterator to the caller;
        if Provider #1 fails during handshake or before emitting token #1, Provider #2 transparently takes over!
        """
        req_id = request_id or uuid.uuid4().hex[:12]
        candidates = self.store.get_candidate_chain(preferred_provider_id)
        if not candidates:
            raise AllProvidersFailedError("No enabled AI providers configured.", [])

        attempts: list[FailoverAttempt] = []
        failed_prev: tuple[ActiveProviderConfig, str, int | None, str] | None = None

        for cfg in candidates:
            t0 = time.perf_counter()
            try:
                client = self._client_factory(cfg)
                raw_stream = await client.chat.completions.create(
                    model=cfg.model_name,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    stream=True,
                )

                # Probe until the very first non-empty token arrives before committing to this provider
                aiter = raw_stream.__aiter__()
                first_token = ""
                while True:
                    try:
                        chunk = await aiter.__anext__()
                    except StopAsyncIteration:
                        break
                    delta = chunk.choices[0].delta.content if chunk.choices else None
                    if delta:
                        first_token = delta
                        break

                if not first_token:
                    raise RuntimeError("Provider stream closed without emitting any token.")

                ttft_ms = round((time.perf_counter() - t0) * 1000, 1)
                attempts.append(
                    FailoverAttempt(
                        provider_id=cfg.id,
                        provider_name=cfg.name,
                        model_name=cfg.model_name,
                        success=True,
                        latency_ms=ttft_ms,
                    )
                )

                if failed_prev is not None:
                    prev_cfg, err_type, http_code, err_msg = failed_prev
                    self.store.log_failover_event(
                        request_id=req_id,
                        from_provider_id=prev_cfg.id,
                        from_provider_name=f"{prev_cfg.name} ({prev_cfg.model_name})",
                        to_provider_id=cfg.id,
                        to_provider_name=f"{cfg.name} ({cfg.model_name})",
                        error_type=err_type,
                        error_message=err_msg,
                        http_status=http_code,
                    )

                async def _token_generator(
                    first: str = first_token,
                    rest: Any = aiter,
                    active_cfg: ActiveProviderConfig = cfg,
                    start_t: float = t0,
                ) -> AsyncIterator[str]:
                    yield first
                    try:
                        async for ch in rest:
                            delta_txt = ch.choices[0].delta.content if ch.choices else None
                            if delta_txt:
                                yield delta_txt
                        self.store.record_success(
                            active_cfg.id, round((time.perf_counter() - start_t) * 1000, 1)
                        )
                    except Exception as stream_exc:
                        et, hc, em = classify_error(stream_exc)
                        self.store.record_failure(active_cfg.id, et, em, hc)
                        raise

                return cfg, attempts, _token_generator()
            except Exception as exc:
                latency_ms = round((time.perf_counter() - t0) * 1000, 1)
                err_type, http_code, err_msg = classify_error(exc)
                logger.warning(
                    "Stream provider [%s | %s] failed before token #1 (%s): %s -> failing over...",
                    cfg.name,
                    cfg.model_name,
                    err_type,
                    err_msg[:200],
                )
                self.store.record_failure(cfg.id, err_type, err_msg, http_code)
                attempts.append(
                    FailoverAttempt(
                        provider_id=cfg.id,
                        provider_name=cfg.name,
                        model_name=cfg.model_name,
                        success=False,
                        latency_ms=latency_ms,
                        error_type=err_type,
                        error_message=err_msg[:240],
                        http_status=http_code,
                    )
                )
                failed_prev = (cfg, err_type, http_code, err_msg)

        raise AllProvidersFailedError("All configured LLM providers failed during streaming.", attempts)

    async def test_provider(self, provider_id: str) -> ProviderTestResult:
        """Directly ping a single configured provider from Admin UI and update its health."""
        cfg = self.store.get_active_config(provider_id)
        if not cfg:
            return ProviderTestResult(
                provider_id=provider_id,
                provider_name="Unknown",
                model_name="",
                ok=False,
                latency_ms=0.0,
                error="Provider not found.",
            )
        t0 = time.perf_counter()
        try:
            client = self._client_factory(cfg)
            resp = await client.chat.completions.create(
                model=cfg.model_name,
                messages=[{"role": "user", "content": "Trả lời đúng 2 từ: PTIT OK"}],
                temperature=0.0,
                max_tokens=20,
            )
            preview = (resp.choices[0].message.content or "").strip()
            latency_ms = round((time.perf_counter() - t0) * 1000, 1)
            self.store.record_success(cfg.id, latency_ms)
            return ProviderTestResult(
                provider_id=cfg.id,
                provider_name=cfg.name,
                model_name=cfg.model_name,
                ok=True,
                latency_ms=latency_ms,
                response_preview=preview[:120],
            )
        except Exception as exc:
            latency_ms = round((time.perf_counter() - t0) * 1000, 1)
            err_type, http_code, err_msg = classify_error(exc)
            self.store.record_failure(cfg.id, err_type, err_msg, http_code)
            return ProviderTestResult(
                provider_id=cfg.id,
                provider_name=cfg.name,
                model_name=cfg.model_name,
                ok=False,
                latency_ms=latency_ms,
                error=f"[{err_type}] {err_msg[:260]}",
            )
