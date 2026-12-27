"""Strict Grounding Citation Mapper & Post-Generation Verifier.

Binds retrieved Parent Chunks to compact tags `[C1]`, `[C2]`, ...,
verifies every inline tag emitted by the LLM against real retrieved chunks (anti-hallucination),
and returns structured `CitationItem` objects for interactive UI source drawers.
"""

from __future__ import annotations

import re
from typing import Sequence

from app.models.schemas import CitationItem
from app.rag.vector_store import RetrievedChunk

CITATION_TAG_RE = re.compile(r"\[C(\d+)\]")
TABLE_SUMMARY_LINE_RE = re.compile(r"^\[Tóm tắt bảng\s*[—–-].*$")


def strip_table_summary_prefix(text: str) -> str:
    """Remove synthetic `[Tóm tắt bảng — ...]` indexing prefix while preserving real content."""
    lines = text.strip().splitlines()
    if not lines:
        return ""
    if TABLE_SUMMARY_LINE_RE.match(lines[0].strip()) and len(lines) > 1:
        cleaned = "\n".join(lines[1:]).strip()
        if cleaned:
            return cleaned
    return text.strip()


TABLE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
TABLE_SEP_RE = re.compile(r"^\s*\|[\s:|-]+\|\s*$")


def trim_markdown_cleanly(text: str, max_chars: int = 1800) -> str:
    """Trim Markdown cleanly at line boundaries without leaving empty/broken tables."""
    text = text.strip()
    if len(text) <= max_chars:
        return text

    lines = text.splitlines()
    out: list[str] = []
    total = 0
    in_table = False
    table_data_rows = 0
    # Allow extending slightly to complete an already-started Markdown table cleanly
    table_grace_limit = max_chars + 900

    for line in lines:
        is_tbl = bool(TABLE_ROW_RE.match(line))
        is_sep = bool(TABLE_SEP_RE.match(line))
        add_len = len(line) + (1 if out else 0)

        if is_tbl and not in_table:
            # Starting a new table: only begin if there's enough room (including grace) for header + rows
            if total > max_chars - 80 and out:
                break
            in_table = True
            table_data_rows = 0
            out.append(line)
            total += add_len
            continue

        if in_table:
            if is_tbl:
                if total + add_len > table_grace_limit and table_data_rows >= 3:
                    break
                out.append(line)
                total += add_len
                if not is_sep and len(out) >= 3 and TABLE_SEP_RE.match(out[-2]):
                    table_data_rows += 1
                elif not is_sep and table_data_rows > 0:
                    table_data_rows += 1
                continue
            in_table = False

        if out and total + add_len > max_chars:
            break
        out.append(line)
        total += add_len

    # Guardrail: never end with an orphan table header + separator (0 data rows)
    while len(out) >= 2 and TABLE_SEP_RE.match(out[-1]) and TABLE_ROW_RE.match(out[-2]):
        out.pop()
        out.pop()
    if out and TABLE_ROW_RE.match(out[-1]) and (len(out) < 2 or not TABLE_ROW_RE.match(out[-2])):
        out.pop()
    while out and not out[-1].strip():
        out.pop()

    return "\n".join(out).rstrip()


def build_context_bundle(
    chunks: Sequence[RetrievedChunk],
) -> tuple[str, dict[str, CitationItem]]:
    """Format retrieved chunks as numbered `[C1]..[Ck]` context blocks + lookup map."""
    blocks: list[str] = []
    lookup: dict[str, CitationItem] = {}

    for idx, ch in enumerate(chunks, start=1):
        cid = f"C{idx}"
        excerpt = trim_markdown_cleanly(strip_table_summary_prefix(ch.parent_text), max_chars=2200)

        item = CitationItem(
            citation_id=cid,
            index=idx,
            chunk_id=ch.chunk_id,
            parent_id=ch.parent_id,
            doc_id=ch.doc_id,
            doc_title=ch.doc_title,
            doc_type=ch.doc_type,
            academic_year=ch.academic_year,
            section_hierarchy=ch.section_hierarchy,
            page_number=ch.page_number,
            content_type=ch.content_type,
            source_url=ch.source_url,
            excerpt=excerpt,
            score=ch.score,
        )
        lookup[cid] = item

        header = (
            f"[{cid}] Tài liệu: {ch.doc_title} (Mã: {ch.doc_id}) | "
            f"Mục/Điều: {ch.section_hierarchy} | Trang: {ch.page_number} | Năm học: {ch.academic_year}"
        )
        blocks.append(f"{header}\n{ch.parent_text.strip()}")

    return "\n\n---\n\n".join(blocks), lookup


def verify_and_map_citations(
    answer: str,
    lookup: dict[str, CitationItem],
    include_all_if_none_cited: bool = True,
) -> tuple[str, list[CitationItem]]:
    """Strip hallucinated citation IDs not in `lookup` and return verified cited `CitationItem`s."""
    used_ids: list[str] = []

    def _replace(match: re.Match[str]) -> str:
        cid = f"C{match.group(1)}"
        if cid in lookup:
            if cid not in used_ids:
                used_ids.append(cid)
            return f"[{cid}]"
        # Strip fabricated citation tag!
        return ""

    cleaned_answer = CITATION_TAG_RE.sub(_replace, answer)
    cleaned_answer = re.sub(r"  +", " ", cleaned_answer).strip()

    if used_ids:
        verified = [lookup[cid] for cid in used_ids]
    elif include_all_if_none_cited and lookup:
        # Preserve top-3 retrieved sources if model forgot inline tags so UI stays verifiable
        verified = list(lookup.values())[:3]
    else:
        verified = []

    return cleaned_answer, verified
