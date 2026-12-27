"""Vision OCR for scanned PDFs & images using the configured multimodal LLM providers (Gemini/OpenAI/OpenRouter).

Reuses the admin-managed `llm_providers` chain (OpenAI-compatible API) so no extra OCR engine
(Tesseract/Paddle) needs to be installed.
- Compresses page images to compact JPEG and batches up to 5 pages per vision request so
  multi-page scanned PDFs stay fast and well within free-tier RPM limits (e.g. 5 RPM on Gemini).
- Automatically respects 429 Retry-After delays before failing over or aborting.
"""

from __future__ import annotations

import base64
import io
import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

from openai import (
    AuthenticationError,
    NotFoundError,
    OpenAI,
    PermissionDeniedError,
    RateLimitError,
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

# Models known to accept image input through the OpenAI-compatible chat API
_VISION_MODEL_HINTS = (
    "gemini",
    "gpt-4o",
    "gpt-4.1",
    "gpt-5",
    "claude",
    "llava",
    "vision",
    "pixtral",
    "qwen-vl",
    "qwen2.5-vl",
)
_FENCE_RE = re.compile(r"^```(?:markdown|md)?\s*\n(.*?)\n```\s*$", re.DOTALL)
_PAGE_MARKER_RE = re.compile(r"(?m)^\s*===PAGE_(\d+)===\s*$")
_RETRY_DELAY_RE = re.compile(r"(?:retry in|retryDelay['\":\s]+)(\d+(?:\.\d+)?)\s*s", re.IGNORECASE)


class OCRUnavailableError(RuntimeError):
    """Raised when no vision-capable provider could transcribe the image."""


def _is_vision_capable(cfg: ActiveProviderConfig) -> bool:
    if cfg.provider_type == "gemini":
        return True
    model = cfg.model_name.lower()
    return any(h in model for h in _VISION_MODEL_HINTS)


def _to_jpeg_data_url(img_bytes: bytes, max_side: int = 2000, quality: int = 85) -> str:
    """Convert raw image bytes to a compact RGB JPEG data URL for fast multimodal transfer."""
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


class VisionOCR:
    def __init__(
        self,
        provider_store: LLMProviderStore,
        max_workers: int = 2,
        pages_per_batch: int = 5,
    ) -> None:
        self.provider_store = provider_store
        self.max_workers = max_workers
        self.pages_per_batch = max(1, pages_per_batch)

    def _candidates(self) -> list[ActiveProviderConfig]:
        try:
            return [c for c in self.provider_store.get_candidate_chain() if _is_vision_capable(c)]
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
            max_retries=0,  # We manage 429 Retry-After delays explicitly below
            default_headers=headers or None,
        )

    def _call_vision(
        self,
        content_parts: list[dict[str, object]],
        candidates: list[ActiveProviderConfig],
        dead_ids: set[str],
        dead_lock: threading.Lock,
    ) -> str:
        errors: list[str] = []
        for cfg in candidates:
            with dead_lock:
                if cfg.id in dead_ids:
                    continue
            client = self._client(cfg)
            for attempt in range(4):
                try:
                    resp = client.chat.completions.create(
                        model=cfg.model_name,
                        temperature=0,
                        messages=[{"role": "user", "content": content_parts}],  # type: ignore[arg-type]
                    )
                    return _strip_fence(resp.choices[0].message.content or "")
                except (AuthenticationError, PermissionDeniedError, NotFoundError) as exc:
                    with dead_lock:
                        dead_ids.add(cfg.id)
                    errors.append(f"{cfg.name}: {exc}")
                    logger.warning(
                        "OCR via %s failed permanently, skipping for batch: %s", cfg.name, exc
                    )
                    break
                except RateLimitError as exc:
                    if _is_daily_quota_error(exc):
                        with dead_lock:
                            dead_ids.add(cfg.id)
                        errors.append(f"{cfg.name}: Hết hạn mức yêu cầu trong ngày (daily quota).")
                        logger.warning(
                            "OCR via %s hit daily quota, skipping for batch: %s", cfg.name, exc
                        )
                        break
                    if attempt < 3:
                        wait_s = _extract_retry_seconds(exc, attempt)
                        logger.info(
                            "OCR rate-limited on %s (attempt %d/4), sleeping %.1fs",
                            cfg.name,
                            attempt + 1,
                            wait_s,
                        )
                        time.sleep(wait_s)
                        continue
                    errors.append(f"{cfg.name}: {exc}")
                    logger.warning("OCR via %s exhausted retries on 429: %s", cfg.name, exc)
                except Exception as exc:
                    if attempt < 1:
                        time.sleep(2.0)
                        continue
                    errors.append(f"{cfg.name}: {exc}")
                    logger.warning("OCR via %s failed: %s", cfg.name, exc)
                    break
        raise OCRUnavailableError(
            "; ".join(errors) or "Không có nhà cung cấp AI hỗ trợ đọc ảnh."
        )

    def _transcribe_batch(
        self,
        batch: list[bytes],
        candidates: list[ActiveProviderConfig],
        dead_ids: set[str],
        dead_lock: threading.Lock,
    ) -> list[str]:
        if len(batch) == 1:
            parts: list[dict[str, object]] = [
                {"type": "text", "text": SINGLE_OCR_PROMPT},
                {"type": "image_url", "image_url": {"url": _to_jpeg_data_url(batch[0])}},
            ]
            return [self._call_vision(parts, candidates, dead_ids, dead_lock)]

        parts = [{"type": "text", "text": BATCH_OCR_PROMPT.format(count=len(batch))}]
        for idx, img in enumerate(batch, start=1):
            parts.append({"type": "text", "text": f"--- ẢNH TRANG {idx} ---"})
            parts.append({"type": "image_url", "image_url": {"url": _to_jpeg_data_url(img)}})

        raw = self._call_vision(parts, candidates, dead_ids, dead_lock)
        split = _split_batch_response(raw, len(batch))
        if split is not None:
            return split

        # Fallback: if model omitted markers on a multi-page batch, transcribe pages individually
        logger.warning(
            "Batch OCR response missed page markers for %d-page chunk; retrying individually",
            len(batch),
        )
        results: list[str] = []
        for img in batch:
            single_parts: list[dict[str, object]] = [
                {"type": "text", "text": SINGLE_OCR_PROMPT},
                {"type": "image_url", "image_url": {"url": _to_jpeg_data_url(img)}},
            ]
            results.append(self._call_vision(single_parts, candidates, dead_ids, dead_lock))
        return results

    def transcribe_images(self, images: list[bytes]) -> list[str]:
        """OCR a list of page images in multi-page batches, preserving exact page order."""
        if not images:
            return []
        candidates = self._candidates()
        if not candidates:
            raise OCRUnavailableError(
                "Chưa cấu hình nhà cung cấp AI hỗ trợ đọc ảnh (Gemini/GPT-4o) để nhận dạng chữ."
            )
        batches = [
            images[i : i + self.pages_per_batch]
            for i in range(0, len(images), self.pages_per_batch)
        ]
        dead_ids: set[str] = set()
        dead_lock = threading.Lock()
        workers = min(self.max_workers, len(batches))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            batch_results = list(
                pool.map(
                    lambda b: self._transcribe_batch(b, candidates, dead_ids, dead_lock),
                    batches,
                )
            )
        return [page_text for group in batch_results for page_text in group]
