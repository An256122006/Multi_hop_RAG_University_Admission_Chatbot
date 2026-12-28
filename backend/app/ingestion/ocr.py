"""Universal Vision OCR for scanned PDFs & images using ANY configured multimodal LLM provider.

Works with every OpenAI-compatible provider configured in Admin -> LLM Providers
(OpenRouter, Groq, OpenAI, Google Gemini, Ollama, Custom proxies) without any hardcoded
Gemini-only or model-name whitelist:
- Tries all enabled providers in configured priority order (or starting with a chosen provider).
- Automatically skips text-only models (HTTP 400/422 unsupported image input or text-only refusal)
  and fails over immediately to the next provider without altering chat health status.
- Compresses page images to compact JPEG and batches up to 5 pages per request; if a provider
  rejects multi-image batches or payload size (e.g. 4MB / 1-image cap), automatically switches
  to 1-image-per-request mode on that provider.
- Respects 429 Retry-After delays and fails fast on daily quota exhaustion.
"""

from __future__ import annotations

import base64
import io
import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import TYPE_CHECKING

from openai import (
    APIStatusError,
    AuthenticationError,
    BadRequestError,
    NotFoundError,
    OpenAI,
    PermissionDeniedError,
    RateLimitError,
    UnprocessableEntityError,
)
from PIL import Image

if TYPE_CHECKING:
    from app.llm.provider_store import ActiveProviderConfig, LLMProviderStore

logger = logging.getLogger(__name__)

SINGLE_OCR_PROMPT = (
    "Bạn là công cụ OCR. Hãy chép lại CHÍNH XÁC toàn bộ chữ trong ảnh trang tài liệu này "
    "(tiếng Việt có dấu đầy đủ), giữ nguyên thứ tự đọc.\n"
    "- Tiêu đề/chương/mục/điều dùng Markdown heading (#, ##, ###).\n"
    "- Bảng chuyển thành bảng Markdown (| cột | cột |), giữ đủ hàng và cột.\n"
    "- Danh sách giữ dạng gạch đầu dòng hoặc đánh số.\n"
    "- Bỏ qua con dấu, chữ ký, hình trang trí; không thêm lời giải thích, không tóm tắt.\n"
    "- Nếu trang không có chữ, trả về chuỗi rỗng.\n"
    "Chỉ trả về nội dung đã chép."
)

BATCH_OCR_PROMPT = (
    "Bạn là công cụ OCR. Dưới đây có {count} ảnh trang tài liệu được đánh số từ 1 đến {count}. "
    "Hãy chép lại CHÍNH XÁC toàn bộ chữ của TỪNG trang (tiếng Việt có dấu đầy đủ), giữ nguyên thứ tự đọc.\n"
    "- Bắt buộc mở đầu mỗi trang bằng đúng một dòng đánh dấu: `===PAGE_1===`, `===PAGE_2===`, ..., `===PAGE_{count}===`.\n"
    "- Tiêu đề/chương/mục/điều dùng Markdown heading (#, ##, ###).\n"
    "- Bảng chuyển thành bảng Markdown (| cột | cột |), giữ đủ hàng và cột.\n"
    "- Danh sách giữ dạng gạch đầu dòng hoặc đánh số.\n"
    "- Bỏ qua con dấu, chữ ký, hình trang trí; không thêm lời giải thích, không tóm tắt.\n"
    "- Nếu trang nào không có chữ, vẫn ghi dòng `===PAGE_k===` và để trống phía dưới.\n"
    "Chỉ trả về nội dung đã chép kèm các dòng `===PAGE_k===`."
)

_FENCE_RE = re.compile(r"^```(?:markdown|md)?\s*\n(.*?)\n```\s*$", re.DOTALL)
_PAGE_MARKER_RE = re.compile(r"(?m)^\s*===PAGE_(\d+)===\s*$")
_RETRY_DELAY_RE = re.compile(r"(?:retry in|retryDelay['\":\s]+)(\d+(?:\.\d+)?)\s*s", re.IGNORECASE)

_BATCH_LIMIT_HINTS = (
    "too many images",
    "max images",
    "maximum number of images",
    "maximum of 1 image",
    "at most 1 image",
    "only 1 image",
    "single image",
    "payload too large",
    "request entity too large",
    "body size",
    "exceeds the limit",
    "maximum context length",
    "too large",
    "max_images",
)

_NON_VISION_HINTS = (
    "does not support image",
    "not support image",
    "no endpoints found that support image",
    "image input is not supported",
    "image_url is not supported",
    "vision is not supported",
    "not a vision",
    "not multimodal",
    "only supports text",
    "text-only",
    "content must be a string",
    "expected a string",
    "unsupported content type",
    "cannot read image",
    "cannot process image",
)

_VISION_REFUSAL_HINTS = (
    "cannot view images",
    "can't view images",
    "cannot see images",
    "can't see images",
    "cannot see the image",
    "cannot view the image",
    "cannot process images",
    "unable to view images",
    "unable to see images",
    "don't have the ability to view",
    "do not have the ability to view",
    "as a text-only",
    "text-only model",
    "không thể xem ảnh",
    "không thể xem hình ảnh",
    "không thể đọc ảnh",
    "không thể đọc hình ảnh",
    "không hỗ trợ xem ảnh",
    "không hỗ trợ hình ảnh",
    "mô hình chỉ xử lý văn bản",
)


class OCRUnavailableError(RuntimeError):
    """Raised when no configured provider could transcribe the image(s)."""


@dataclass
class OCRBatchState:
    dead_ids: set[str]
    single_image_only_ids: set[str]
    lock: threading.Lock
    used_provider_name: str = ""
    used_model_name: str = ""


def _to_jpeg_data_url(img_bytes: bytes, max_side: int = 1600, quality: int = 82) -> str:
    """Convert raw image bytes to a compact RGB JPEG data URL compatible with all vision APIs."""
    try:
        with Image.open(io.BytesIO(img_bytes)) as im:
            rgb = im.convert("RGB")
            rgb.thumbnail((max_side, max_side))
            buf = io.BytesIO()
            rgb.save(buf, format="JPEG", quality=quality, optimize=True)
            payload = buf.getvalue()
        return "data:image/jpeg;base64," + base64.b64encode(payload).decode("ascii")
    except Exception:
        return "data:image/png;base64," + base64.b64encode(img_bytes).decode("ascii")


def _strip_fence(text: str) -> str:
    text = text.strip()
    m = _FENCE_RE.match(text)
    return m.group(1).strip() if m else text


def _is_daily_quota_error(exc: Exception) -> bool:
    msg = str(exc)
    if "PerDay" in msg or "per day" in msg.lower():
        return True
    m = _RETRY_DELAY_RE.search(msg)
    if m and float(m.group(1)) > 120.0:
        return True
    return False


def _is_batch_limit_error(exc: Exception) -> bool:
    if isinstance(exc, APIStatusError) and exc.status_code == 413:
        return True
    msg = str(exc).lower()
    return any(h in msg for h in _BATCH_LIMIT_HINTS)


def _is_non_vision_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(h in msg for h in _NON_VISION_HINTS)


def _looks_like_vision_refusal(text: str) -> bool:
    stripped = text.strip()
    if not stripped or len(stripped) > 450:
        return False
    lower = stripped.lower()
    return any(h in lower for h in _VISION_REFUSAL_HINTS)


def _extract_retry_seconds(exc: Exception, attempt: int) -> float:
    m = _RETRY_DELAY_RE.search(str(exc))
    if m:
        return min(max(float(m.group(1)) + 1.5, 2.0), 65.0)
    return min(10.0 * (attempt + 1), 60.0)


def _split_batch_response(raw: str, count: int) -> list[str] | None:
    text = _strip_fence(raw)
    matches = list(_PAGE_MARKER_RE.finditer(text))
    if not matches:
        return None
    extracted: dict[int, str] = {}
    for idx, match in enumerate(matches):
        page_num = int(match.group(1))
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        extracted[page_num] = text[start:end].strip()
    if all(i in extracted for i in range(1, count + 1)):
        return [extracted[i] for i in range(1, count + 1)]
    return None


class _RetrySingleImageError(Exception):
    """Internal signal that a provider supports images but rejected a multi-image batch."""


class VisionOCR:
    """Multimodal OCR backed by ALL enabled vision-capable LLM providers in `provider_store`."""

    def __init__(
        self,
        provider_store: LLMProviderStore,
        max_workers: int = 2,
        pages_per_batch: int = 5,
    ) -> None:
        self.provider_store = provider_store
        self.max_workers = max_workers
        self.pages_per_batch = max(1, pages_per_batch)
        self.last_provider_name: str = ""
        self.last_model_name: str = ""

    def _candidates(self, preferred_provider_id: str | None = None) -> list[ActiveProviderConfig]:
        """Return ALL enabled providers (no model-name whitelist) so any vision model can run OCR."""
        try:
            return self.provider_store.get_candidate_chain(
                preferred_provider_id=preferred_provider_id or None
            )
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("Cannot load LLM providers for OCR: %s", exc)
            return []

    @property
    def available(self) -> bool:
        return bool(self._candidates())

    @staticmethod
    def _client(cfg: ActiveProviderConfig) -> OpenAI:
        headers: dict[str, str] = {}
        if cfg.provider_type == "openrouter":
            headers["HTTP-Referer"] = "https://ptit-admission-rag.local"
            headers["X-Title"] = "PTIT Multi-hop RAG Chatbot"
        return OpenAI(
            api_key=cfg.api_key or "no-key",
            base_url=cfg.base_url,
            timeout=max(cfg.timeout_seconds, 180.0),
            max_retries=0,  # Retry-After & failover handled explicitly below
            default_headers=headers or None,
        )

    def _call_single_provider(
        self,
        cfg: ActiveProviderConfig,
        content_parts: list[dict[str, object]],
        *,
        is_batch: bool,
        has_fallback: bool,
        state: OCRBatchState,
    ) -> str:
        """Invoke one provider on `content_parts`; raises on failure or marks dead if unusable."""
        client = self._client(cfg)
        for attempt in range(4):
            try:
                resp = client.chat.completions.create(
                    model=cfg.model_name,
                    temperature=0,
                    messages=[{"role": "user", "content": content_parts}],  # type: ignore[arg-type]
                )
                text = _strip_fence(resp.choices[0].message.content or "")
                if _looks_like_vision_refusal(text):
                    with state.lock:
                        state.dead_ids.add(cfg.id)
                    raise RuntimeError(f"{cfg.name} ({cfg.model_name}) không hỗ trợ đọc ảnh")
                with state.lock:
                    state.used_provider_name = cfg.name
                    state.used_model_name = cfg.model_name
                return text
            except (AuthenticationError, PermissionDeniedError, NotFoundError) as exc:
                with state.lock:
                    state.dead_ids.add(cfg.id)
                logger.warning(
                    "OCR via %s (%s) failed permanently, skipping: %s",
                    cfg.name,
                    cfg.model_name,
                    exc,
                )
                raise
            except (BadRequestError, UnprocessableEntityError) as exc:
                if is_batch and (not _is_non_vision_error(exc) or _is_batch_limit_error(exc)):
                    with state.lock:
                        state.single_image_only_ids.add(cfg.id)
                    logger.info(
                        "OCR provider %s (%s) rejected multi-image batch, trying 1-image mode",
                        cfg.name,
                        cfg.model_name,
                    )
                    raise _RetrySingleImageError(str(exc)) from exc
                with state.lock:
                    state.dead_ids.add(cfg.id)
                logger.info(
                    "OCR skipping %s (%s) — model does not accept image input: %s",
                    cfg.name,
                    cfg.model_name,
                    exc,
                )
                raise
            except RateLimitError as exc:
                if _is_daily_quota_error(exc):
                    with state.lock:
                        state.dead_ids.add(cfg.id)
                    logger.warning(
                        "OCR via %s (%s) hit daily quota, failing over: %s",
                        cfg.name,
                        cfg.model_name,
                        exc,
                    )
                    raise RuntimeError(f"{cfg.name}: Hết hạn mức yêu cầu trong ngày (daily quota).") from exc
                wait_s = _extract_retry_seconds(exc, attempt)
                # If another live provider is available and wait is long, fail over immediately
                if has_fallback and wait_s > 15.0:
                    logger.info(
                        "OCR rate-limited on %s (wait %.1fs), failing over to next provider",
                        cfg.name,
                        wait_s,
                    )
                    raise
                if attempt < 3:
                    logger.info(
                        "OCR rate-limited on %s (attempt %d/4), sleeping %.1fs",
                        cfg.name,
                        attempt + 1,
                        wait_s,
                    )
                    time.sleep(wait_s)
                    continue
                logger.warning("OCR via %s exhausted retries on 429: %s", cfg.name, exc)
                raise
            except APIStatusError as exc:
                if is_batch and _is_batch_limit_error(exc):
                    with state.lock:
                        state.single_image_only_ids.add(cfg.id)
                    raise _RetrySingleImageError(str(exc)) from exc
                if attempt < 1:
                    time.sleep(2.0)
                    continue
                logger.warning("OCR via %s (%s) failed: %s", cfg.name, cfg.model_name, exc)
                raise
            except Exception as exc:
                if attempt < 1 and "không hỗ trợ đọc ảnh" not in str(exc):
                    time.sleep(2.0)
                    continue
                logger.warning("OCR via %s (%s) failed: %s", cfg.name, cfg.model_name, exc)
                raise
        raise RuntimeError(f"{cfg.name}: failed after retries")

    def _transcribe_single_image(
        self,
        img: bytes,
        candidates: list[ActiveProviderConfig],
        state: OCRBatchState,
    ) -> str:
        parts: list[dict[str, object]] = [
            {"type": "text", "text": SINGLE_OCR_PROMPT},
            {"type": "image_url", "image_url": {"url": _to_jpeg_data_url(img)}},
        ]
        errors: list[str] = []
        for idx, cfg in enumerate(candidates):
            with state.lock:
                if cfg.id in state.dead_ids:
                    continue
                has_fallback = any(c.id not in state.dead_ids for c in candidates[idx + 1 :])
            try:
                return self._call_single_provider(
                    cfg,
                    parts,
                    is_batch=False,
                    has_fallback=has_fallback,
                    state=state,
                )
            except Exception as exc:
                errors.append(f"{cfg.name} ({cfg.model_name}): {exc}")
        raise OCRUnavailableError(
            "; ".join(errors) or "Không có nhà cung cấp AI nào đọc được ảnh."
        )

    def _transcribe_batch(
        self,
        batch: list[bytes],
        candidates: list[ActiveProviderConfig],
        state: OCRBatchState,
    ) -> list[str]:
        if len(batch) == 1:
            return [self._transcribe_single_image(batch[0], candidates, state)]

        parts: list[dict[str, object]] = [
            {"type": "text", "text": BATCH_OCR_PROMPT.format(count=len(batch))}
        ]
        for idx, img in enumerate(batch, start=1):
            parts.append({"type": "text", "text": f"--- ẢNH TRANG {idx} ---"})
            parts.append({"type": "image_url", "image_url": {"url": _to_jpeg_data_url(img)}})

        errors: list[str] = []
        for idx, cfg in enumerate(candidates):
            with state.lock:
                if cfg.id in state.dead_ids:
                    continue
                single_only = cfg.id in state.single_image_only_ids
                has_fallback = any(c.id not in state.dead_ids for c in candidates[idx + 1 :])

            if single_only:
                try:
                    return [
                        self._transcribe_single_image(img, [cfg, *candidates[idx + 1 :]], state)
                        for img in batch
                    ]
                except Exception as exc:
                    errors.append(f"{cfg.name} ({cfg.model_name}): {exc}")
                    continue

            try:
                raw = self._call_single_provider(
                    cfg,
                    parts,
                    is_batch=True,
                    has_fallback=has_fallback,
                    state=state,
                )
                split = _split_batch_response(raw, len(batch))
                if split is not None:
                    return split

                # Model succeeded on images but omitted markers -> transcribe each image individually
                logger.warning(
                    "Batch OCR from %s missed page markers for %d-page chunk; retrying individually",
                    cfg.name,
                    len(batch),
                )
                return [
                    self._transcribe_single_image(img, [cfg, *candidates[idx + 1 :]], state)
                    for img in batch
                ]
            except _RetrySingleImageError:
                try:
                    return [
                        self._transcribe_single_image(img, [cfg, *candidates[idx + 1 :]], state)
                        for img in batch
                    ]
                except Exception as exc:
                    errors.append(f"{cfg.name} ({cfg.model_name}): {exc}")
            except Exception as exc:
                errors.append(f"{cfg.name} ({cfg.model_name}): {exc}")

        raise OCRUnavailableError(
            "; ".join(errors) or "Không có nhà cung cấp AI nào đọc được ảnh."
        )

    def transcribe_images_with_meta(
        self,
        images: list[bytes],
        *,
        preferred_provider_id: str | None = None,
    ) -> tuple[list[str], str, str]:
        """OCR page images using any vision-capable configured provider; returns (texts, provider, model)."""
        if not images:
            return [], "", ""
        candidates = self._candidates(preferred_provider_id=preferred_provider_id)
        if not candidates:
            raise OCRUnavailableError(
                "Chưa có nhà cung cấp AI nào đang bật. Hãy thêm ít nhất một model hỗ trợ đọc ảnh "
                "(Vision/Multimodal) trong mục Quản trị → Nhà cung cấp LLM."
            )
        batches = [
            images[i : i + self.pages_per_batch]
            for i in range(0, len(images), self.pages_per_batch)
        ]
        state = OCRBatchState(
            dead_ids=set(),
            single_image_only_ids=set(),
            lock=threading.Lock(),
        )
        workers = min(self.max_workers, len(batches))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            batch_results = list(
                pool.map(
                    lambda b: self._transcribe_batch(b, candidates, state),
                    batches,
                )
            )
        self.last_provider_name = state.used_provider_name
        self.last_model_name = state.used_model_name
        texts = [page_text for group in batch_results for page_text in group]
        return texts, state.used_provider_name, state.used_model_name

    def transcribe_images(
        self,
        images: list[bytes],
        *,
        preferred_provider_id: str | None = None,
    ) -> list[str]:
        """OCR a list of page images using any vision-capable configured LLM provider."""
        texts, _, _ = self.transcribe_images_with_meta(
            images, preferred_provider_id=preferred_provider_id
        )
        return texts
