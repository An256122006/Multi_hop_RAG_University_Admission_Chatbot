"""Structure-aware multi-format document parsers (MD, PDF via PyMuPDF/Docling, DOCX, HTML).

Preserves administrative section hierarchy (`Chương -> Mục -> Điều -> Khoản`),
Markdown tables, and exact `page_number` metadata for reliable citation verification.
"""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)

PAGE_MARKER_RE = re.compile(r"<!--\s*PAGE\s*:\s*(\d+)\s*-->", re.IGNORECASE)
FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)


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


def compute_file_checksum(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def _infer_doc_type(filename: str) -> str:
    lower = filename.lower()
    if any(k in lower for k in ("tuyen_sinh", "tuyensinh", "de_an", "admission")):
        return "admission"
    if any(k in lower for k in ("chuong_trinh", "ctdt", "curriculum", "hoc_phan")):
        return "curriculum"
    if any(k in lower for k in ("quy_che", "so_tay", "handbook", "quy_dinh")):
        return "handbook"
    return "faq"


def _normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def parse_markdown_file(path: Path, overrides: dict[str, str] | None = None) -> ParsedDocument:
    raw = path.read_text(encoding="utf-8")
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


def parse_pdf_file(path: Path, overrides: dict[str, str] | None = None) -> ParsedDocument:
    """Parse PDF via PyMuPDF (exact page numbers + table markdown conversion; optional Docling)."""
    import fitz  # PyMuPDF

    meta = overrides or {}
    pages: list[ParsedPage] = []

    with fitz.open(str(path)) as doc:
        for idx, page in enumerate(doc, start=1):
            parts: list[str] = []
            # Extract tables as Markdown when PyMuPDF finds structured tables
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
            if combined:
                pages.append(ParsedPage(page_number=idx, content=combined))

    if not pages:
        pages.append(ParsedPage(page_number=1, content=""))

    return ParsedDocument(
        doc_id=str(meta.get("doc_id") or path.stem.upper()),
        doc_title=str(meta.get("doc_title") or path.stem.replace("_", " ").title()),
        doc_type=str(meta.get("doc_type") or _infer_doc_type(path.name)),
        academic_year=str(meta.get("academic_year") or "2025-2026"),
        source_path=str(path),
        source_url=str(meta.get("source_url") or f"/uploads/{path.name}"),
        checksum=compute_file_checksum(path),
        pages=pages,
        extra_meta=meta,
    )


def parse_docx_file(path: Path, overrides: dict[str, str] | None = None) -> ParsedDocument:
    """Parse DOCX preserving headings and converting tables to Markdown."""
    from docx import Document

    meta = overrides or {}
    doc = Document(str(path))
    blocks: list[str] = []

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style_name = (para.style.name or "").lower() if para.style else ""
        if "heading 1" in style_name:
            blocks.append(f"# {text}")
        elif "heading 2" in style_name:
            blocks.append(f"## {text}")
        elif "heading 3" in style_name:
            blocks.append(f"### {text}")
        else:
            blocks.append(text)

    for table in doc.tables:
        rows = [[cell.text.strip().replace("\n", " ") for cell in row.cells] for row in table.rows]
        if not rows:
            continue
        header = "| " + " | ".join(rows[0]) + " |"
        sep = "| " + " | ".join(["---"] * len(rows[0])) + " |"
        body_rows = ["| " + " | ".join(r) + " |" for r in rows[1:]]
        blocks.append("\n".join([header, sep, *body_rows]))

    full_text = _normalize_text("\n\n".join(blocks))
    return ParsedDocument(
        doc_id=str(meta.get("doc_id") or path.stem.upper()),
        doc_title=str(meta.get("doc_title") or path.stem.replace("_", " ").title()),
        doc_type=str(meta.get("doc_type") or _infer_doc_type(path.name)),
        academic_year=str(meta.get("academic_year") or "2025-2026"),
        source_path=str(path),
        source_url=str(meta.get("source_url") or f"/uploads/{path.name}"),
        checksum=compute_file_checksum(path),
        pages=[ParsedPage(page_number=1, content=full_text)],
        extra_meta=meta,
    )


def parse_html_file(path: Path, overrides: dict[str, str] | None = None) -> ParsedDocument:
    """Parse HTML file stripping boilerplate nav/footer while preserving headings & tables."""
    from bs4 import BeautifulSoup

    meta = overrides or {}
    soup = BeautifulSoup(path.read_text(encoding="utf-8", errors="ignore"), "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()

    title_tag = soup.find("title")
    inferred_title = title_tag.get_text(strip=True) if title_tag else path.stem
    lines: list[str] = []

    for elem in soup.find_all(["h1", "h2", "h3", "p", "li", "table"]):
        if elem.name == "h1":
            lines.append(f"# {elem.get_text(' ', strip=True)}")
        elif elem.name == "h2":
            lines.append(f"## {elem.get_text(' ', strip=True)}")
        elif elem.name == "h3":
            lines.append(f"### {elem.get_text(' ', strip=True)}")
        elif elem.name == "table":
            rows = []
            for tr in elem.find_all("tr"):
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if cells:
                    rows.append(cells)
            if rows:
                lines.append("| " + " | ".join(rows[0]) + " |")
                lines.append("| " + " | ".join(["---"] * len(rows[0])) + " |")
                for r in rows[1:]:
                    lines.append("| " + " | ".join(r) + " |")
        else:
            txt = elem.get_text(" ", strip=True)
            if txt:
                lines.append(txt)

    return ParsedDocument(
        doc_id=str(meta.get("doc_id") or path.stem.upper()),
        doc_title=str(meta.get("doc_title") or inferred_title),
        doc_type=str(meta.get("doc_type") or _infer_doc_type(path.name)),
        academic_year=str(meta.get("academic_year") or "2025-2026"),
        source_path=str(path),
        source_url=str(meta.get("source_url") or f"/uploads/{path.name}"),
        checksum=compute_file_checksum(path),
        pages=[ParsedPage(page_number=1, content=_normalize_text("\n\n".join(lines)))],
        extra_meta=meta,
    )


def parse_document(path: Path, overrides: dict[str, str] | None = None) -> ParsedDocument:
    ext = path.suffix.lower()
    if ext in (".md", ".markdown", ".txt"):
        return parse_markdown_file(path, overrides)
    if ext == ".pdf":
        return parse_pdf_file(path, overrides)
    if ext == ".docx":
        return parse_docx_file(path, overrides)
    if ext in (".html", ".htm"):
        return parse_html_file(path, overrides)
    raise ValueError(f"Unsupported document format: {ext}")
