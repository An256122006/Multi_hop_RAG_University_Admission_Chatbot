"""Hierarchical Parent-Child Chunking with Table Summary Enrichment.

- Parent Chunks (~700-1200 words / full Điều or Table): preserved intact for grounded LLM synthesis.
- Child Chunks (~160-240 words, ~15% overlap): sized safely for both BGE-M3 (8192) and PhoBERT (256)!
- Tables receive an automatic semantic summary prefix so dense/lexical search matches column headers & values.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.ingestion.parsers import ParsedDocument

HEADING_RE = re.compile(r"^(#{1,3})\s+(.+)$")
TABLE_LINE_RE = re.compile(r"^\s*\|.*\|\s*$")


@dataclass
class ChunkRecord:
    chunk_id: str
    parent_id: str
    level: str  # "parent" | "child"
    text: str
    doc_id: str
    doc_title: str
    doc_type: str
    academic_year: str
    section_hierarchy: str
    page_number: int
    content_type: str  # "text" | "table" | "faq_pair"
    source_url: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "parent_id": self.parent_id,
            "level": self.level,
            "text": self.text,
            "doc_id": self.doc_id,
            "doc_title": self.doc_title,
            "doc_type": self.doc_type,
            "academic_year": self.academic_year,
            "section_hierarchy": self.section_hierarchy,
            "page_number": self.page_number,
            "content_type": self.content_type,
            "source_url": self.source_url,
            "metadata": self.metadata,
        }


def _enrich_table_summary(table_text: str, section_hierarchy: str) -> str:
    """Create a concise searchable natural-language summary of a Markdown table."""
    lines = [ln.strip() for ln in table_text.splitlines() if TABLE_LINE_RE.match(ln)]
    if len(lines) < 3:
        return table_text
    headers = [c.strip() for c in lines[0].strip("|").split("|")]
    row_keys = []
    for row_line in lines[2:]:
        cells = [c.strip() for c in row_line.strip("|").split("|")]
        if cells:
            row_keys.append(" - ".join(cells[:2]))
    summary = (
        f"[Tóm tắt bảng — {section_hierarchy}] "
        f"Các cột: {', '.join(headers)}. "
        f"Dữ liệu gồm {len(row_keys)} dòng: {'; '.join(row_keys[:10])}."
    )
    return f"{summary}\n{table_text}"


def _detect_content_type(text: str, doc_type: str) -> str:
    table_lines = [ln for ln in text.splitlines() if TABLE_LINE_RE.match(ln)]
    if len(table_lines) >= 3:
        return "table"
    if doc_type == "faq" or "**Câu hỏi" in text:
        return "faq_pair"
    return "text"


def _split_child_windows(text: str, max_words: int = 190, overlap_words: int = 30) -> list[str]:
    """Split text into child chunks while keeping Markdown table rows unbroken."""
    lines = text.splitlines()
    blocks: list[str] = []
    cur: list[str] = []
    in_table = False

    for line in lines:
        is_tbl = bool(TABLE_LINE_RE.match(line))
        if is_tbl and not in_table:
            if cur:
                blocks.append("\n".join(cur).strip())
                cur = []
            in_table = True
            cur.append(line)
        elif not is_tbl and in_table:
            blocks.append("\n".join(cur).strip())
            cur = [line]
            in_table = False
        else:
            cur.append(line)
    if cur:
        blocks.append("\n".join(cur).strip())

    children: list[str] = []
    for block in blocks:
        if not block:
            continue
        # Keep Markdown table rows with header attached when splitting large tables
        if len([ln for ln in block.splitlines() if TABLE_LINE_RE.match(ln)]) >= 3:
            tbl_lines = [ln for ln in block.splitlines() if ln.strip()]
            if len(block.split()) <= max_words + 60:
                children.append(block)
            else:
                header = tbl_lines[:2]
                data_rows = tbl_lines[2:]
                batch: list[str] = []
                batch_words = len(" ".join(header).split())
                for r in data_rows:
                    rw = len(r.split())
                    if batch and batch_words + rw > max_words:
                        children.append("\n".join(header + batch))
                        batch = [r]
                        batch_words = len(" ".join(header).split()) + rw
                    else:
                        batch.append(r)
                        batch_words += rw
                if batch:
                    children.append("\n".join(header + batch))
            continue

        words = block.split()
        if len(words) <= max_words:
            children.append(block)
            continue

        step = max(1, max_words - overlap_words)
        for start in range(0, len(words), step):
            window = " ".join(words[start : start + max_words]).strip()
            if window:
                children.append(window)
            if start + max_words >= len(words):
                break

    return [c for c in children if c.strip()]


def chunk_document(doc: ParsedDocument) -> tuple[list[ChunkRecord], list[ChunkRecord]]:
    """Produce (parent_chunks, child_chunks) preserving Chương -> Mục -> Điều hierarchy & page."""
    parents: list[ChunkRecord] = []
    children: list[ChunkRecord] = []

    h1 = ""
    h2 = ""
    h3 = ""
    parent_seq = 0

    for page in doc.pages:
        sections: list[tuple[str, str]] = []
        current_lines: list[str] = []
        current_hierarchy = doc.doc_title

        def flush_section() -> None:
            nonlocal current_lines
            body = "\n".join(current_lines).strip()
            if body:
                sections.append((current_hierarchy, body))
            current_lines = []

        for line in page.content.splitlines():
            m = HEADING_RE.match(line.strip())
            if m:
                level = len(m.group(1))
                title = m.group(2).strip()
                if level == 1:
                    flush_section()
                    h1, h2, h3 = title, "", ""
                elif level == 2:
                    flush_section()
                    h2, h3 = title, ""
                else:
                    flush_section()
                    h3 = title
                parts = [p for p in (h1, h2, h3) if p]
                current_hierarchy = " → ".join(parts) if parts else doc.doc_title
                current_lines.append(title)
            else:
                current_lines.append(line)
        flush_section()

        for hierarchy, section_text in sections:
            parent_seq += 1
            content_type = _detect_content_type(section_text, doc.doc_type)
            enriched_parent_text = (
                _enrich_table_summary(section_text, hierarchy)
                if content_type == "table"
                else section_text
            )
            parent_id = f"{doc.doc_id}::P{parent_seq:03d}"
            parent_rec = ChunkRecord(
                chunk_id=parent_id,
                parent_id=parent_id,
                level="parent",
                text=enriched_parent_text,
                doc_id=doc.doc_id,
                doc_title=doc.doc_title,
                doc_type=doc.doc_type,
                academic_year=doc.academic_year,
                section_hierarchy=hierarchy,
                page_number=page.page_number,
                content_type=content_type,
                source_url=doc.source_url,
            )
            parents.append(parent_rec)

            # Produce child chunks prefixed with context header for sharper retrieval
            child_texts = _split_child_windows(section_text)
            for idx, ctext in enumerate(child_texts, start=1):
                child_id = f"{parent_id}::C{idx:02d}"
                contextualized = f"[{doc.doc_title} | {hierarchy} | Trang {page.page_number}]\n{ctext}"
                if content_type == "table":
                    contextualized = _enrich_table_summary(ctext, hierarchy) + "\n" + contextualized
                children.append(
                    ChunkRecord(
                        chunk_id=child_id,
                        parent_id=parent_id,
                        level="child",
                        text=contextualized,
                        doc_id=doc.doc_id,
                        doc_title=doc.doc_title,
                        doc_type=doc.doc_type,
                        academic_year=doc.academic_year,
                        section_hierarchy=hierarchy,
                        page_number=page.page_number,
                        content_type=content_type,
                        source_url=doc.source_url,
                    )
                )

    return parents, children
