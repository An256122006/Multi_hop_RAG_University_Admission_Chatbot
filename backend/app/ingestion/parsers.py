"""Universal structure-aware document parsers → Markdown text (with OCR for scanned pages & images).

Supported inputs (everything is normalised to Markdown pages before chunking):
- Text: .md .markdown .txt .rst .log (+ any unknown file that looks like plain text)
- PDF & e-books (PyMuPDF): .pdf .xps .oxps .epub .mobi .fb2 .cbz — scanned/image-only pages are OCR'd
- Images: .png .jpg .jpeg .jfif .webp .bmp .gif .tif .tiff — OCR'd (multi-page TIFF supported)
- Office: .docx .docm .pptx .pptm .xlsx .xlsm .xls (+ embedded scanned images are OCR'd)
- Legacy/OpenDocument via LibreOffice (if installed): .doc .dot .rtf(fallback) .odt .ppt .pps .odp .ods
- Data/Web: .csv .tsv .json .xml .html .htm .xhtml .rtf

Preserves administrative section hierarchy (`Chương -> Mục -> Điều -> Khoản`),
Markdown tables, and exact `page_number` metadata for reliable citation verification.
"""

from __future__ import annotations

import codecs
import csv
import hashlib
import io
import json
import logging
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

if TYPE_CHECKING:
    from app.ingestion.ocr import VisionOCR

logger = logging.getLogger(__name__)

PAGE_MARKER_RE = re.compile(r"<!--\s*PAGE\s*:\s*(\d+)\s*-->", re.IGNORECASE)
FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)

TEXT_EXTENSIONS = {".md", ".markdown", ".txt", ".text", ".rst", ".log"}
FITZ_EXTENSIONS = {".pdf", ".xps", ".oxps", ".epub", ".mobi", ".fb2", ".cbz"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".jfif", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
WORD_EXTENSIONS = {".docx", ".docm"}
SLIDE_EXTENSIONS = {".pptx", ".pptm"}
SHEET_EXTENSIONS = {".xlsx", ".xlsm"}
LEGACY_SHEET_EXTENSIONS = {".xls"}
DELIMITED_EXTENSIONS = {".csv", ".tsv"}
HTML_EXTENSIONS = {".html", ".htm", ".xhtml"}
DATA_EXTENSIONS = {".json", ".xml"}
RTF_EXTENSIONS = {".rtf"}
# Formats converted to a modern Office format with LibreOffice (headless) before parsing
OFFICE_CONVERT_TARGETS = {
    ".doc": "docx",
    ".dot": "docx",
    ".odt": "docx",
    ".ppt": "pptx",
    ".pps": "pptx",
    ".odp": "pptx",
    ".ods": "xlsx",
}

SUPPORTED_EXTENSIONS = (
    TEXT_EXTENSIONS
    | FITZ_EXTENSIONS
    | IMAGE_EXTENSIONS
    | WORD_EXTENSIONS
    | SLIDE_EXTENSIONS
    | SHEET_EXTENSIONS
    | LEGACY_SHEET_EXTENSIONS
    | DELIMITED_EXTENSIONS
    | HTML_EXTENSIONS
    | DATA_EXTENSIONS
    | RTF_EXTENSIONS
    | set(OFFICE_CONVERT_TARGETS)
)

OCR_DPI = 200
MIN_PAGE_CHARS = 40  # pages with less extracted text than this (and visual content) are OCR'd
MIN_EMBEDDED_IMAGE_BYTES = 40_000  # skip logos/icons when OCR-ing images embedded in DOCX/PPTX
MAX_OCR_IMAGES = 300
TABLE_ROWS_PER_BLOCK = 40


class DocumentExtractionError(ValueError):
    """Raised when a file cannot be converted into usable text."""


@dataclass
class DocumentInspection:
    filename: str
    extension: str
    file_kind: str
    page_count: int
    text_pages: int
    scan_pages: int
    native_chars: int
    ocr_mode: str  # "none" | "optional" | "required"
    needs_ocr: bool
    summary: str


@dataclass
class ParsedPage:
    page_number: int
    content: str


@dataclass
class ParsedDocument:
    doc_id: str
    doc_title: str
    doc_type: str
    academic_year: str
    source_path: str
    source_url: str
    checksum: str
    pages: list[ParsedPage] = field(default_factory=list)
    extra_meta: dict[str, Any] = field(default_factory=dict)

    @property
    def total_chars(self) -> int:
        return sum(len(p.content.strip()) for p in self.pages)


# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------
def compute_file_checksum(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def _infer_doc_type(filename: str) -> str:
    lower = filename.lower()
    if any(k in lower for k in ("tuyen_sinh", "tuyensinh", "de_an", "admission", "tsdh")):
        return "admission"
    if any(k in lower for k in ("chuong_trinh", "ctdt", "curriculum", "hoc_phan")):
        return "curriculum"
    if any(k in lower for k in ("quy_che", "so_tay", "handbook", "quy_dinh")):
        return "handbook"
    return "faq"


def _normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _decode_bytes(raw: bytes) -> str:
    if raw.startswith(codecs.BOM_UTF8):
        return raw[len(codecs.BOM_UTF8) :].decode("utf-8", errors="replace")
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return raw.decode("utf-16", errors="replace")
    for enc in ("utf-8", "cp1258", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")


def _read_text(path: Path) -> str:
    return _decode_bytes(path.read_bytes())


def _looks_like_text(raw: bytes) -> bool:
    sample = raw[:8192]
    if not sample or b"\x00" in sample:
        return False
    try:
        sample.decode("utf-8")
        return True
    except UnicodeDecodeError:
        printable = sum(1 for b in sample if b >= 32 or b in (9, 10, 13))
        return printable / len(sample) > 0.95


def _cell_str(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).replace("\r", " ").replace("\n", " ").replace("|", "\\|").strip()


def _rows_to_markdown(rows: list[list[Any]], rows_per_block: int = TABLE_ROWS_PER_BLOCK) -> str:
    """Convert rows to Markdown table(s); long tables are split into blocks repeating the header."""
    clean = [[_cell_str(c) for c in r] for r in rows]
    clean = [r for r in clean if any(r)]
    if not clean:
        return ""
    width = max(max((i + 1 for i, c in enumerate(r) if c), default=0) for r in clean)
    if width == 0:
        return ""
    clean = [(r + [""] * width)[:width] for r in clean]
    header, body = clean[0], clean[1:]
    head_md = "| " + " | ".join(h or " " for h in header) + " |\n| " + " | ".join(["---"] * width) + " |"
    if not body:
        return head_md
    blocks = []
    for start in range(0, len(body), rows_per_block):
        part = body[start : start + rows_per_block]
        blocks.append(head_md + "\n" + "\n".join("| " + " | ".join(r) + " |" for r in part))
    return "\n\n".join(blocks)


def _build_doc(
    path: Path,
    meta: dict[str, Any] | None,
    pages: list[ParsedPage],
    *,
    inferred_title: str | None = None,
    extra: dict[str, Any] | None = None,
) -> ParsedDocument:
    meta = dict(meta or {})
    pages = [p for p in pages if p.content.strip()] or [ParsedPage(page_number=1, content="")]
    return ParsedDocument(
        doc_id=str(meta.get("doc_id") or path.stem.upper()),
        doc_title=str(meta.get("doc_title") or inferred_title or path.stem.replace("_", " ").title()),
        doc_type=str(meta.get("doc_type") or _infer_doc_type(path.name)),
        academic_year=str(meta.get("academic_year") or "2025-2026"),
        source_path=str(path),
        source_url=str(meta.get("source_url") or f"/uploads/{path.name}"),
        checksum=compute_file_checksum(path),
        pages=pages,
        extra_meta={**meta, **(extra or {})},
    )


def _image_bytes_to_pngs(data: bytes, max_frames: int = MAX_OCR_IMAGES) -> list[bytes]:
    """Convert any Pillow-readable image (incl. multi-page TIFF) into normalised PNG frames."""
    from PIL import Image, ImageSequence

    out: list[bytes] = []
    with Image.open(io.BytesIO(data)) as im:
        for frame in ImageSequence.Iterator(im):
            fr = frame.convert("RGB")
            fr.thumbnail((2400, 2400))
            buf = io.BytesIO()
            fr.save(buf, format="PNG")
            out.append(buf.getvalue())
            if len(out) >= max_frames:
                break
    return out


def _run_ocr(
    ocr: VisionOCR | None,
    images: list[bytes],
    filename: str,
    *,
    preferred_provider_id: str | None = None,
    ocr_meta: dict[str, Any] | None = None,
) -> list[str]:
    if not images:
        return []
    if len(images) > MAX_OCR_IMAGES:
        raise DocumentExtractionError(
            f"Tệp '{filename}' có {len(images)} trang ảnh cần nhận dạng chữ, vượt giới hạn {MAX_OCR_IMAGES}. "
            "Hãy tách nhỏ tệp rồi tải lên lại."
        )
    if ocr is None:
        raise DocumentExtractionError(
            f"Tệp '{filename}' là ảnh/bản scan nên cần nhận dạng chữ (OCR), nhưng OCR chưa được bật."
        )
    from app.ingestion.ocr import OCRUnavailableError

    try:
        if hasattr(ocr, "transcribe_images_with_meta"):
            texts, prov_name, model_name = ocr.transcribe_images_with_meta(
                images, preferred_provider_id=preferred_provider_id or None
            )
            if ocr_meta is not None:
                if prov_name:
                    ocr_meta["ocr_provider"] = prov_name
                if model_name:
                    ocr_meta["ocr_model"] = model_name
            return texts
        return ocr.transcribe_images(images)
    except OCRUnavailableError as exc:
        raise DocumentExtractionError(
            f"Không nhận dạng được chữ trong '{filename}': {exc}. "
            "Hãy kiểm tra hoặc bật ít nhất một model hỗ trợ đọc ảnh (Vision/Multimodal) "
            "trong mục Quản trị → Nhà cung cấp LLM."
        ) from exc


# ----------------------------------------------------------------------------
# Text / Markdown
# ----------------------------------------------------------------------------
def parse_markdown_file(path: Path, overrides: dict[str, str] | None = None) -> ParsedDocument:
    raw = _read_text(path)
    meta: dict[str, Any] = {}
    body = raw

    fm = FRONTMATTER_RE.match(raw)
    if fm:
        try:
            loaded = yaml.safe_load(fm.group(1))
            if isinstance(loaded, dict):
                meta = loaded
        except yaml.YAMLError:
            logger.warning("Invalid YAML frontmatter in %s", path.name)
        body = raw[fm.end() :]

    if overrides:
        meta.update({k: v for k, v in overrides.items() if v})

    doc_id = str(meta.get("doc_id") or path.stem.upper())
    doc_title = str(meta.get("doc_title") or path.stem.replace("_", " ").title())
    doc_type = str(meta.get("doc_type") or _infer_doc_type(path.name))
    academic_year = str(meta.get("academic_year") or "2025-2026")
    source_url = str(meta.get("source_url") or f"https://ptit.edu.vn/docs/{path.name}")

    # Split into explicit pages by `<!-- PAGE: N -->` markers
    matches = list(PAGE_MARKER_RE.finditer(body))
    pages: list[ParsedPage] = []
    if not matches:
        pages.append(ParsedPage(page_number=1, content=_normalize_text(body)))
    else:
        for i, m in enumerate(matches):
            page_num = int(m.group(1))
            start = m.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(body)
            content = _normalize_text(body[start:end])
            if content:
                pages.append(ParsedPage(page_number=page_num, content=content))

    return ParsedDocument(
        doc_id=doc_id,
        doc_title=doc_title,
        doc_type=doc_type,
        academic_year=academic_year,
        source_path=str(path),
        source_url=source_url,
        checksum=compute_file_checksum(path),
        pages=pages,
        extra_meta=meta,
    )


# ----------------------------------------------------------------------------
# PDF / XPS / EPUB / MOBI / FB2 / CBZ (PyMuPDF) with smart OCR detection
# ----------------------------------------------------------------------------
def _page_is_scanned_image(page: Any) -> bool:
    """Return True only when a low-text page holds a large raster scan/photo (ignore logos & lines)."""
    try:
        rect = page.rect
        page_area = max(float(rect.width * rect.height), 1.0)
        infos = page.get_image_info(xrefs=False)
        if infos:
            for info in infos:
                w = int(info.get("width") or 0)
                h = int(info.get("height") or 0)
                bbox = info.get("bbox")
                coverage = 0.0
                if bbox and len(bbox) == 4:
                    bw = max(0.0, float(bbox[2]) - float(bbox[0]))
                    bh = max(0.0, float(bbox[3]) - float(bbox[1]))
                    coverage = (bw * bh) / page_area
                if coverage >= 0.15 or (w >= 300 and h >= 300):
                    return True
            return False
        return bool(page.get_images(full=False))
    except Exception:
        return bool(page.get_images(full=False))


def _resolve_use_ocr(overrides: dict[str, str] | None) -> str:
    val = ((overrides or {}).get("use_ocr") or "auto").strip().lower()
    return val if val in ("auto", "on", "off") else "auto"


def parse_pdf_file(
    path: Path, overrides: dict[str, str] | None = None, ocr: VisionOCR | None = None
) -> ParsedDocument:
    """Parse PDF-like documents via PyMuPDF; run OCR only on true scanned pages when needed."""
    import fitz  # PyMuPDF

    page_texts: list[list[Any]] = []  # [page_number, content]
    ocr_targets: list[int] = []
    ocr_images: list[bytes] = []
    text_pages = 0

    try:
        doc = fitz.open(str(path))
    except Exception as exc:
        raise DocumentExtractionError(f"Không mở được tệp '{path.name}': {exc}") from exc

    with doc:
        if doc.needs_pass:
            raise DocumentExtractionError(
                f"Tệp '{path.name}' được đặt mật khẩu, hãy gỡ mật khẩu rồi tải lên lại."
            )
        for idx, page in enumerate(doc, start=1):
            parts: list[str] = []
            try:
                tables = page.find_tables()
                if tables and tables.tables:
                    for t in tables.tables:
                        md = t.to_markdown()
                        if md and md.strip():
                            parts.append(md.strip())
            except Exception:
                pass

            plain = _normalize_text(page.get_text("text"))
            if plain:
                parts.insert(0, plain)

            combined = _normalize_text("\n\n".join(parts))
            if len(combined) >= MIN_PAGE_CHARS:
                text_pages += 1
            elif _page_is_scanned_image(page):
                ocr_targets.append(len(page_texts))
                ocr_images.append(page.get_pixmap(dpi=OCR_DPI).tobytes("png"))
            page_texts.append([idx, combined])

    native_chars = sum(len(c) for _, c in page_texts)
    scan_pages = len(ocr_images)
    use_ocr = _resolve_use_ocr(overrides)
    preferred_ocr = (overrides or {}).get("ocr_provider_id") or None

    if scan_pages == 0:
        detected_mode = "none"
    elif text_pages == 0 or native_chars < 20:
        detected_mode = "required"
    else:
        detected_mode = "optional"

    ocr_meta: dict[str, Any] = {"ocr_pages": 0, "ocr_mode": detected_mode}
    should_run_ocr = False
    ocr_is_strict = False
    if detected_mode == "required":
        if use_ocr == "off":
            raise DocumentExtractionError(
                f"Tệp '{path.name}' là bản scan ({scan_pages} trang ảnh, không có chữ gốc) nên bắt buộc cần bật OCR."
            )
        should_run_ocr = True
        ocr_is_strict = True
    elif detected_mode == "optional":
        if use_ocr == "on" or (use_ocr == "auto" and scan_pages >= text_pages):
            should_run_ocr = True
            ocr_is_strict = False

    if should_run_ocr and ocr_images:
        logger.info(
            "OCR %d scanned page(s) of %s (mode=%s, strict=%s)",
            len(ocr_images),
            path.name,
            detected_mode,
            ocr_is_strict,
        )
        try:
            ocr_texts = _run_ocr(
                ocr,
                ocr_images,
                path.name,
                preferred_provider_id=preferred_ocr,
                ocr_meta=ocr_meta,
            )
            ocr_meta["ocr_pages"] = len(ocr_images)
            for target, text in zip(ocr_targets, ocr_texts):
                text = _normalize_text(text)
                if len(text) > len(page_texts[target][1]):
                    page_texts[target][1] = text
        except DocumentExtractionError as exc:
            if ocr_is_strict:
                raise
            logger.warning(
                "Optional OCR skipped for mixed PDF %s (%d native text pages kept): %s",
                path.name,
                text_pages,
                exc,
            )

    pages = [ParsedPage(page_number=n, content=c) for n, c in page_texts]
    return _build_doc(path, overrides, pages, extra=ocr_meta)


# ----------------------------------------------------------------------------
# Images (OCR)
# ----------------------------------------------------------------------------
def parse_image_file(
    path: Path, overrides: dict[str, str] | None = None, ocr: VisionOCR | None = None
) -> ParsedDocument:
    if _resolve_use_ocr(overrides) == "off":
        raise DocumentExtractionError(
            f"Tệp '{path.name}' là tệp ảnh nên bắt buộc cần bật OCR để trích xuất chữ."
        )
    try:
        frames = _image_bytes_to_pngs(path.read_bytes(), max_frames=MAX_OCR_IMAGES + 1)
    except Exception as exc:
        raise DocumentExtractionError(f"Không đọc được ảnh '{path.name}': {exc}") from exc
    ocr_meta: dict[str, Any] = {"ocr_pages": len(frames), "ocr_mode": "required"}
    preferred_ocr = (overrides or {}).get("ocr_provider_id") or None
    texts = _run_ocr(
        ocr,
        frames,
        path.name,
        preferred_provider_id=preferred_ocr,
        ocr_meta=ocr_meta,
    )
    pages = [ParsedPage(page_number=i, content=_normalize_text(t)) for i, t in enumerate(texts, start=1)]
    return _build_doc(path, overrides, pages, extra=ocr_meta)


# ----------------------------------------------------------------------------
# Word (DOCX) — document order preserved, embedded scans OCR'd only when needed
# ----------------------------------------------------------------------------
def _extract_large_image_frames(blobs: list[bytes]) -> list[bytes]:
    images: list[bytes] = []
    for blob in blobs:
        if len(blob) < MIN_EMBEDDED_IMAGE_BYTES:
            continue
        try:
            images.extend(_image_bytes_to_pngs(blob, max_frames=5))
        except Exception:
            continue  # EMF/WMF or unsupported vector images
    return images


def _ocr_embedded_images(
    blobs: list[bytes],
    ocr: VisionOCR | None,
    filename: str,
    *,
    strict: bool = False,
    preferred_provider_id: str | None = None,
    ocr_meta: dict[str, Any] | None = None,
) -> list[str]:
    images = _extract_large_image_frames(blobs)
    if not images:
        return []
    if ocr is None or not ocr.available:
        if strict:
            raise DocumentExtractionError(
                f"Tệp '{filename}' chỉ chứa ảnh chụp (không có chữ gốc) nên cần model hỗ trợ OCR."
            )
        logger.warning("Skipping OCR of %d embedded image(s) in %s (no LLM provider enabled)", len(images), filename)
        return []
    try:
        return [
            t
            for t in _run_ocr(
                ocr,
                images,
                filename,
                preferred_provider_id=preferred_provider_id,
                ocr_meta=ocr_meta,
            )
            if t.strip()
        ]
    except DocumentExtractionError as exc:
        if strict:
            raise
        logger.warning("Embedded image OCR failed for %s: %s", filename, exc)
        return []


def parse_docx_file(
    path: Path, overrides: dict[str, str] | None = None, ocr: VisionOCR | None = None
) -> ParsedDocument:
    """Parse DOCX preserving headings, document order and tables (as Markdown)."""
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        doc = Document(str(path))
    except Exception as exc:
        raise DocumentExtractionError(f"Không mở được tệp Word '{path.name}': {exc}") from exc

    blocks: list[str] = []
    for child in doc.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            para = Paragraph(child, doc)
            text = para.text.strip()
            if not text:
                continue
            style_name = (para.style.name or "").lower() if para.style is not None else ""
            if "title" in style_name or "heading 1" in style_name:
                blocks.append(f"# {text}")
            elif "heading 2" in style_name:
                blocks.append(f"## {text}")
            elif "heading 3" in style_name:
                blocks.append(f"### {text}")
            else:
                blocks.append(text)
        elif tag == "tbl":
            table = Table(child, doc)
            rows = [[cell.text for cell in row.cells] for row in table.rows]
            md = _rows_to_markdown(rows)
            if md:
                blocks.append(md)

    image_blobs = [
        rel.target_part.blob
        for rel in doc.part.rels.values()
        if "image" in rel.reltype and not rel.is_external
    ]
    native_text = _normalize_text("\n\n".join(blocks))
    use_ocr = _resolve_use_ocr(overrides)
    ocr_meta: dict[str, Any] = {}
    preferred_ocr = (overrides or {}).get("ocr_provider_id") or None
    ocr_texts: list[str] = []
    # Only run OCR on embedded DOCX images when there is no native text OR user opted in
    if image_blobs and use_ocr != "off" and (len(native_text) < 20 or use_ocr == "on"):
        ocr_texts = _ocr_embedded_images(
            image_blobs,
            ocr,
            path.name,
            strict=len(native_text) < 20,
            preferred_provider_id=preferred_ocr,
            ocr_meta=ocr_meta,
        )
        if ocr_texts:
            blocks.append("## Nội dung từ hình ảnh trong tài liệu\n\n" + "\n\n".join(ocr_texts))

    full_text = _normalize_text("\n\n".join(blocks))
    return _build_doc(
        path,
        overrides,
        [ParsedPage(page_number=1, content=full_text)],
        extra={"ocr_pages": len(ocr_texts), **ocr_meta},
    )


# ----------------------------------------------------------------------------
# PowerPoint (PPTX) — one page per slide
# ----------------------------------------------------------------------------
def _iter_shapes(shapes: Any):
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    for shape in shapes:
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from _iter_shapes(shape.shapes)
        else:
            yield shape


def parse_pptx_file(
    path: Path, overrides: dict[str, str] | None = None, ocr: VisionOCR | None = None
) -> ParsedDocument:
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    try:
        prs = Presentation(str(path))
    except Exception as exc:
        raise DocumentExtractionError(f"Không mở được tệp PowerPoint '{path.name}': {exc}") from exc

    pages: list[ParsedPage] = []
    inferred_title: str | None = None
    ocr_count = 0
    ocr_meta: dict[str, Any] = {}
    preferred_ocr = (overrides or {}).get("ocr_provider_id") or None
    for idx, slide in enumerate(prs.slides, start=1):
        parts: list[str] = []
        title_shape = slide.shapes.title
        title_id = title_shape.shape_id if title_shape is not None else None
        if title_shape is not None and title_shape.has_text_frame and title_shape.text_frame.text.strip():
            title_text = title_shape.text_frame.text.strip().replace("\n", " ")
            parts.append(f"# {title_text}")
            inferred_title = inferred_title or title_text

        pictures: list[bytes] = []
        for shape in _iter_shapes(slide.shapes):
            if shape.shape_id == title_id:
                continue
            if getattr(shape, "has_table", False) and shape.has_table:
                rows = [[cell.text for cell in row.cells] for row in shape.table.rows]
                md = _rows_to_markdown(rows)
                if md:
                    parts.append(md)
            elif getattr(shape, "has_text_frame", False) and shape.has_text_frame:
                text = shape.text_frame.text.strip()
                if text:
                    parts.append(text)
            elif shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                try:
                    pictures.append(shape.image.blob)
                except Exception:
                    pass

        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text.strip() if slide.notes_slide.notes_text_frame else ""
            if notes:
                parts.append(f"Ghi chú: {notes}")

        use_ocr = _resolve_use_ocr(overrides)
        slide_native_len = sum(len(p) for p in parts)
        if pictures and use_ocr != "off" and (slide_native_len < MIN_PAGE_CHARS or use_ocr == "on"):
            ocr_texts = _ocr_embedded_images(
                pictures,
                ocr,
                path.name,
                strict=False,
                preferred_provider_id=preferred_ocr,
                ocr_meta=ocr_meta,
            )
            ocr_count += len(ocr_texts)
            parts.extend(ocr_texts)
        pages.append(ParsedPage(page_number=idx, content=_normalize_text("\n\n".join(parts))))

    return _build_doc(
        path, overrides, pages, inferred_title=inferred_title, extra={"ocr_pages": ocr_count, **ocr_meta}
    )


# ----------------------------------------------------------------------------
# Spreadsheets (XLSX / XLS / CSV / TSV) — one page per sheet
# ----------------------------------------------------------------------------
def parse_xlsx_file(path: Path, overrides: dict[str, str] | None = None) -> ParsedDocument:
    import openpyxl

    try:
        wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    except Exception as exc:
        raise DocumentExtractionError(f"Không mở được tệp Excel '{path.name}': {exc}") from exc
    pages: list[ParsedPage] = []
    try:
        for idx, ws in enumerate(wb.worksheets, start=1):
            rows = [list(r) for r in ws.iter_rows(values_only=True)]
            md = _rows_to_markdown(rows)
            if md:
                pages.append(ParsedPage(page_number=idx, content=f"## Trang tính: {ws.title}\n\n{md}"))
    finally:
        wb.close()
    return _build_doc(path, overrides, pages)


def parse_xls_file(path: Path, overrides: dict[str, str] | None = None) -> ParsedDocument:
    import xlrd

    try:
        book = xlrd.open_workbook(str(path))
    except Exception as exc:
        raise DocumentExtractionError(f"Không mở được tệp Excel '{path.name}': {exc}") from exc
    pages: list[ParsedPage] = []
    for idx, sheet in enumerate(book.sheets(), start=1):
        rows = [sheet.row_values(r) for r in range(sheet.nrows)]
        md = _rows_to_markdown(rows)
        if md:
            pages.append(ParsedPage(page_number=idx, content=f"## Trang tính: {sheet.name}\n\n{md}"))
    return _build_doc(path, overrides, pages)


def parse_delimited_file(path: Path, overrides: dict[str, str] | None = None) -> ParsedDocument:
    text = _read_text(path)
    delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
    if delimiter == ",":
        try:
            delimiter = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|").delimiter
        except csv.Error:
            pass
    rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    return _build_doc(path, overrides, [ParsedPage(page_number=1, content=_rows_to_markdown(rows))])


# ----------------------------------------------------------------------------
# HTML / JSON / XML / RTF
# ----------------------------------------------------------------------------
def parse_html_file(path: Path, overrides: dict[str, str] | None = None) -> ParsedDocument:
    """Parse HTML file stripping boilerplate nav/footer while preserving headings & tables."""
    from bs4 import BeautifulSoup

    meta = overrides or {}
    soup = BeautifulSoup(_read_text(path), "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript"]):
        tag.decompose()

    title_tag = soup.find("title")
    inferred_title = title_tag.get_text(strip=True) if title_tag else path.stem
    lines: list[str] = []

    for elem in soup.find_all(["h1", "h2", "h3", "h4", "p", "li", "table", "pre", "blockquote"]):
        if elem.find_parent("table") is not None and elem.name != "table":
            continue
        if elem.name == "h1":
            lines.append(f"# {elem.get_text(' ', strip=True)}")
        elif elem.name == "h2":
            lines.append(f"## {elem.get_text(' ', strip=True)}")
        elif elem.name in ("h3", "h4"):
            lines.append(f"### {elem.get_text(' ', strip=True)}")
        elif elem.name == "table":
            rows = []
            for tr in elem.find_all("tr"):
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if cells:
                    rows.append(cells)
            md = _rows_to_markdown(rows)
            if md:
                lines.append(md)
        else:
            txt = elem.get_text(" ", strip=True)
            if txt:
                lines.append(txt)

    if not lines:  # Fallback for div-based layouts without semantic tags
        body_text = soup.get_text("\n", strip=True)
        if body_text:
            lines.append(body_text)

    return _build_doc(
        path,
        meta,
        [ParsedPage(page_number=1, content=_normalize_text("\n\n".join(lines)))],
        inferred_title=inferred_title,
    )


def parse_json_file(path: Path, overrides: dict[str, str] | None = None) -> ParsedDocument:
    raw = _read_text(path)
    try:
        content = json.dumps(json.loads(raw), ensure_ascii=False, indent=2)
    except json.JSONDecodeError:
        content = raw
    return _build_doc(path, overrides, [ParsedPage(page_number=1, content=_normalize_text(content))])


def parse_xml_file(path: Path, overrides: dict[str, str] | None = None) -> ParsedDocument:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(_read_text(path), "html.parser")
    return _build_doc(path, overrides, [ParsedPage(page_number=1, content=_normalize_text(soup.get_text("\n", strip=True)))])


def parse_rtf_file(path: Path, overrides: dict[str, str] | None = None) -> ParsedDocument:
    from striprtf.striprtf import rtf_to_text

    text = rtf_to_text(_read_text(path), errors="ignore")
    return _build_doc(path, overrides, [ParsedPage(page_number=1, content=_normalize_text(text))])


# ----------------------------------------------------------------------------
# Legacy / OpenDocument via LibreOffice
# ----------------------------------------------------------------------------
def _find_soffice() -> str | None:
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found
    for candidate in (
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
        "/usr/bin/soffice",
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    ):
        if Path(candidate).exists():
            return candidate
    return None


def parse_with_libreoffice(
    path: Path, overrides: dict[str, str] | None = None, ocr: VisionOCR | None = None
) -> ParsedDocument:
    ext = path.suffix.lower()
    target = OFFICE_CONVERT_TARGETS[ext]
    soffice = _find_soffice()
    if not soffice:
        raise DocumentExtractionError(
            f"Định dạng '{ext}' cần LibreOffice để chuyển đổi nhưng máy chủ chưa cài. "
            f"Hãy mở tệp và lưu lại dưới dạng .{target} hoặc .pdf rồi tải lên."
        )
    workdir = Path(tempfile.mkdtemp(prefix="lo_convert_"))
    try:
        subprocess.run(
            [
                soffice,
                "--headless",
                "--norestore",
                f"-env:UserInstallation={(workdir / 'profile').as_uri()}",
                "--convert-to",
                target,
                "--outdir",
                str(workdir),
                str(path),
            ],
            check=True,
            capture_output=True,
            timeout=240,
        )
        converted = workdir / f"{path.stem}.{target}"
        if not converted.exists():
            raise DocumentExtractionError(f"LibreOffice không chuyển đổi được '{path.name}'.")
        parsed = parse_document(converted, overrides=overrides, ocr=ocr)
    except subprocess.SubprocessError as exc:
        raise DocumentExtractionError(f"LibreOffice không chuyển đổi được '{path.name}': {exc}") from exc
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    meta = overrides or {}
    parsed.doc_id = str(meta.get("doc_id") or path.stem.upper())
    parsed.doc_title = str(meta.get("doc_title") or path.stem.replace("_", " ").title())
    parsed.doc_type = str(meta.get("doc_type") or _infer_doc_type(path.name))
    parsed.source_path = str(path)
    parsed.source_url = str(meta.get("source_url") or f"/uploads/{path.name}")
    parsed.checksum = compute_file_checksum(path)
    return parsed


# ----------------------------------------------------------------------------
# Dispatcher
# ----------------------------------------------------------------------------
def parse_document(
    path: Path, overrides: dict[str, str] | None = None, ocr: VisionOCR | None = None
) -> ParsedDocument:
    ext = path.suffix.lower()
    if ext in TEXT_EXTENSIONS:
        return parse_markdown_file(path, overrides)
    if ext in FITZ_EXTENSIONS:
        return parse_pdf_file(path, overrides, ocr)
    if ext in IMAGE_EXTENSIONS:
        return parse_image_file(path, overrides, ocr)
    if ext in WORD_EXTENSIONS:
        return parse_docx_file(path, overrides, ocr)
    if ext in SLIDE_EXTENSIONS:
        return parse_pptx_file(path, overrides, ocr)
    if ext in SHEET_EXTENSIONS:
        return parse_xlsx_file(path, overrides)
    if ext in LEGACY_SHEET_EXTENSIONS:
        return parse_xls_file(path, overrides)
    if ext in DELIMITED_EXTENSIONS:
        return parse_delimited_file(path, overrides)
    if ext in HTML_EXTENSIONS:
        return parse_html_file(path, overrides)
    if ext == ".json":
        return parse_json_file(path, overrides)
    if ext == ".xml":
        return parse_xml_file(path, overrides)
    if ext in RTF_EXTENSIONS:
        return parse_rtf_file(path, overrides)
    if ext in OFFICE_CONVERT_TARGETS:
        return parse_with_libreoffice(path, overrides, ocr)

    # Unknown extension: best-effort detection (plain text → PyMuPDF → image)
    raw = path.read_bytes()
    if _looks_like_text(raw):
        return parse_markdown_file(path, overrides)
    try:
        import fitz

        with fitz.open(str(path)) as probe:
            if probe.page_count:
                return parse_pdf_file(path, overrides, ocr)
    except Exception:
        pass
    try:
        from PIL import Image

        with Image.open(io.BytesIO(raw)):
            pass
        return parse_image_file(path, overrides, ocr)
    except Exception:
        pass
    raise DocumentExtractionError(
        f"Không nhận diện được định dạng '{ext or path.name}'. "
        "Hãy chuyển sang PDF, Word, Excel, PowerPoint, ảnh hoặc văn bản thuần rồi tải lên."
    )


# ----------------------------------------------------------------------------
# Lightweight pre-upload inspection (determines whether OCR is needed — 0 AI calls)
# ----------------------------------------------------------------------------
def inspect_document_file(path: Path, display_name: str | None = None) -> DocumentInspection:
    """Fast local inspection classifying a file into `none` | `optional` | `required` OCR mode."""
    filename = display_name or path.name
    ext = path.suffix.lower()

    # 1. Pure text / markup / spreadsheet / structured data — NEVER need OCR
    if ext in TEXT_EXTENSIONS:
        chars = len(_normalize_text(_read_text(path)))
        return DocumentInspection(
            filename=filename,
            extension=ext,
            file_kind="text",
            page_count=1,
            text_pages=1 if chars > 0 else 0,
            scan_pages=0,
            native_chars=chars,
            ocr_mode="none",
            needs_ocr=False,
            summary="Tệp văn bản thuần — đọc trực tiếp, không cần OCR",
        )

    if ext in SHEET_EXTENSIONS or ext in LEGACY_SHEET_EXTENSIONS or ext in DELIMITED_EXTENSIONS:
        parsed = parse_document(path)
        chars = parsed.total_chars
        return DocumentInspection(
            filename=filename,
            extension=ext,
            file_kind="spreadsheet",
            page_count=len(parsed.pages),
            text_pages=len(parsed.pages),
            scan_pages=0,
            native_chars=chars,
            ocr_mode="none",
            needs_ocr=False,
            summary=f"Bảng tính ({len(parsed.pages)} trang tính) — đọc trực tiếp, không cần OCR",
        )

    if ext in HTML_EXTENSIONS or ext in DATA_EXTENSIONS or ext in RTF_EXTENSIONS:
        parsed = parse_document(path)
        chars = parsed.total_chars
        return DocumentInspection(
            filename=filename,
            extension=ext,
            file_kind="html" if ext in HTML_EXTENSIONS else "data",
            page_count=len(parsed.pages),
            text_pages=1 if chars > 0 else 0,
            scan_pages=0,
            native_chars=chars,
            ocr_mode="none",
            needs_ocr=False,
            summary="Tệp văn bản có cấu trúc — đọc trực tiếp, không cần OCR",
        )

    # 2. Pure images — ALWAYS require OCR
    if ext in IMAGE_EXTENSIONS:
        try:
            frames = _image_bytes_to_pngs(path.read_bytes(), max_frames=MAX_OCR_IMAGES + 1)
            n = len(frames)
        except Exception as exc:
            raise DocumentExtractionError(f"Không đọc được ảnh '{filename}': {exc}") from exc
        return DocumentInspection(
            filename=filename,
            extension=ext,
            file_kind="image",
            page_count=n,
            text_pages=0,
            scan_pages=n,
            native_chars=0,
            ocr_mode="required",
            needs_ocr=True,
            summary=f"Tệp ảnh ({n} trang) — cần dùng Model OCR",
        )

    # 3. PDF / XPS / EPUB — inspect native text layer vs scanned pages
    if ext in FITZ_EXTENSIONS:
        import fitz

        try:
            doc = fitz.open(str(path))
        except Exception as exc:
            raise DocumentExtractionError(f"Không mở được tệp '{filename}': {exc}") from exc
        text_pages = 0
        scan_pages = 0
        native_chars = 0
        with doc:
            if doc.needs_pass:
                raise DocumentExtractionError(
                    f"Tệp '{filename}' được đặt mật khẩu, hãy gỡ mật khẩu rồi tải lên lại."
                )
            total_pages = doc.page_count
            for page in doc:
                plain = _normalize_text(page.get_text("text"))
                native_chars += len(plain)
                if len(plain) >= MIN_PAGE_CHARS:
                    text_pages += 1
                elif _page_is_scanned_image(page):
                    scan_pages += 1

        if scan_pages == 0:
            mode = "none"
            needs = False
            summary = f"PDF văn bản gốc ({total_pages} trang) — đọc trực tiếp, không cần OCR"
        elif text_pages == 0 or native_chars < 20:
            mode = "required"
            needs = True
            summary = f"PDF bản scan ({scan_pages}/{total_pages} trang không có chữ gốc) — cần dùng Model OCR"
        else:
            mode = "optional"
            needs = scan_pages >= text_pages
            summary = (
                f"PDF hỗn hợp ({text_pages} trang chữ gốc, {scan_pages} trang ảnh) — "
                + ("khuyên bật OCR cho trang ảnh" if needs else "có thể đọc trực tiếp không cần OCR")
            )
        return DocumentInspection(
            filename=filename,
            extension=ext,
            file_kind="pdf",
            page_count=total_pages,
            text_pages=text_pages,
            scan_pages=scan_pages,
            native_chars=native_chars,
            ocr_mode=mode,
            needs_ocr=needs,
            summary=summary,
        )

    # 4. Word (DOCX)
    if ext in WORD_EXTENSIONS:
        from docx import Document

        try:
            doc = Document(str(path))
        except Exception as exc:
            raise DocumentExtractionError(f"Không mở được tệp Word '{filename}': {exc}") from exc
        para_chars = sum(len(p.text.strip()) for p in doc.paragraphs)
        tbl_chars = sum(
            len(cell.text.strip())
            for tbl in doc.tables
            for row in tbl.rows
            for cell in row.cells
        )
        native_chars = para_chars + tbl_chars
        large_imgs = sum(
            1
            for rel in doc.part.rels.values()
            if "image" in rel.reltype
            and not rel.is_external
            and len(rel.target_part.blob) >= MIN_EMBEDDED_IMAGE_BYTES
        )
        if large_imgs == 0:
            mode, needs = "none", False
            summary = "Tệp Word có chữ gốc — đọc trực tiếp, không cần OCR"
        elif native_chars < 20:
            mode, needs = "required", True
            summary = f"Tệp Word chỉ chứa ảnh ({large_imgs} ảnh) — cần dùng Model OCR"
        else:
            mode, needs = "optional", False
            summary = f"Tệp Word có chữ gốc (+ {large_imgs} ảnh nhúng) — không cần OCR"
        return DocumentInspection(
            filename=filename,
            extension=ext,
            file_kind="word",
            page_count=1,
            text_pages=1 if native_chars >= 20 else 0,
            scan_pages=large_imgs,
            native_chars=native_chars,
            ocr_mode=mode,
            needs_ocr=needs,
            summary=summary,
        )

    # 5. PowerPoint (PPTX)
    if ext in SLIDE_EXTENSIONS:
        from pptx import Presentation
        from pptx.enum.shapes import MSO_SHAPE_TYPE

        try:
            prs = Presentation(str(path))
        except Exception as exc:
            raise DocumentExtractionError(f"Không mở được tệp PowerPoint '{filename}': {exc}") from exc
        total_slides = len(prs.slides)
        text_slides = 0
        img_slides = 0
        native_chars = 0
        for slide in prs.slides:
            s_chars = 0
            has_large_pic = False
            for shape in _iter_shapes(slide.shapes):
                if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
                    s_chars += len(shape.text_frame.text.strip())
                elif getattr(shape, "has_table", False) and shape.has_table:
                    s_chars += sum(len(c.text.strip()) for r in shape.table.rows for c in r.cells)
                elif shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                    try:
                        if len(shape.image.blob) >= MIN_EMBEDDED_IMAGE_BYTES:
                            has_large_pic = True
                    except Exception:
                        pass
            native_chars += s_chars
            if s_chars >= MIN_PAGE_CHARS:
                text_slides += 1
            elif has_large_pic:
                img_slides += 1

        if img_slides == 0:
            mode, needs = "none", False
            summary = f"PowerPoint ({total_slides} slide chữ gốc) — đọc trực tiếp, không cần OCR"
        elif text_slides == 0 or native_chars < 20:
            mode, needs = "required", True
            summary = f"PowerPoint dạng ảnh ({img_slides} slide) — cần dùng Model OCR"
        else:
            mode, needs = "optional", False
            summary = f"PowerPoint ({text_slides}/{total_slides} slide chữ gốc, {img_slides} slide ảnh) — không bắt buộc OCR"
        return DocumentInspection(
            filename=filename,
            extension=ext,
            file_kind="slide",
            page_count=total_slides,
            text_pages=text_slides,
            scan_pages=img_slides,
            native_chars=native_chars,
            ocr_mode=mode,
            needs_ocr=needs,
            summary=summary,
        )

    # 6. Legacy Office formats
    if ext in OFFICE_CONVERT_TARGETS:
        return DocumentInspection(
            filename=filename,
            extension=ext,
            file_kind="legacy_office",
            page_count=1,
            text_pages=1,
            scan_pages=0,
            native_chars=0,
            ocr_mode="none",
            needs_ocr=False,
            summary=f"Tệp Office cũ ({ext}) — chuyển đổi sang văn bản trực tiếp",
        )

    # 7. Unknown extension probe
    raw = path.read_bytes()
    if _looks_like_text(raw):
        chars = len(_normalize_text(_decode_bytes(raw)))
        return DocumentInspection(
            filename=filename,
            extension=ext,
            file_kind="text",
            page_count=1,
            text_pages=1 if chars > 0 else 0,
            scan_pages=0,
            native_chars=chars,
            ocr_mode="none",
            needs_ocr=False,
            summary="Tệp văn bản — đọc trực tiếp, không cần OCR",
        )
    try:
        from PIL import Image

        with Image.open(io.BytesIO(raw)):
            pass
        return DocumentInspection(
            filename=filename,
            extension=ext,
            file_kind="image",
            page_count=1,
            text_pages=0,
            scan_pages=1,
            native_chars=0,
            ocr_mode="required",
            needs_ocr=True,
            summary="Tệp ảnh — cần dùng Model OCR",
        )
    except Exception:
        pass
    raise DocumentExtractionError(
        f"Không nhận diện được định dạng '{ext or filename}'. "
        "Hãy chuyển sang PDF, Word, Excel, PowerPoint, ảnh hoặc văn bản thuần."
    )
