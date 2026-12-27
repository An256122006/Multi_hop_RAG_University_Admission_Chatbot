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


def build_context_bundle(
    chunks: Sequence[RetrievedChunk],
) -> tuple[str, dict[str, CitationItem]]:
    """Format retrieved chunks as numbered `[C1]..[Ck]` context blocks + lookup map."""
    blocks: list[str] = []
    lookup: dict[str, CitationItem] = {}

    for idx, ch in enumerate(chunks, start=1):
        cid = f"C{idx}"
        excerpt = ch.parent_text.strip()
        if len(excerpt) > 1500:
            excerpt = excerpt[:1500].rstrip() + "..."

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
