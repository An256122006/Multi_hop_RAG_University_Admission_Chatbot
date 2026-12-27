"""LangGraph Multi-hop RAG Workflow with Parallel Hybrid+Graph Retrieval, Calculator & SSE Streaming."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from app.core.config import Settings
from app.core.database import Database
from app.core.supabase_client import SupabaseAdminClient
from app.core.telemetry import traced_span
from app.llm.router import AllProvidersFailedError, ResilientLLMRouter
from app.models.schemas import (
    ChatRequest,
    ChatResponse,
    CitationItem,
    FailoverAttempt,
    PipelineStepLog,
)
from app.rag.calculator import compute_ptit_tuition_scenarios
from app.rag.citation_mapper import (
    build_context_bundle,
    strip_table_summary_prefix,
    trim_markdown_cleanly,
    verify_and_map_citations,
)
from app.rag.embeddings import strip_vietnamese_accents
from app.rag.graph_rag import GraphRAGRetriever
from app.rag.prompts import (
    GROUNDED_SYNTHESIS_SYSTEM_PROMPT,
    OUT_OF_SCOPE_RESPONSE,
    PROMPT_VERSION,
    QUERY_ANALYZER_SYSTEM_PROMPT,
)
from app.rag.reranker import Reranker
from app.rag.semantic_cache import SemanticCache
from app.rag.vector_store import HybridVectorStore, RetrievedChunk

logger = logging.getLogger(__name__)

# Domain keywords & explicit out-of-scope keywords for fast zero-latency routing guardrail
PTIT_DOMAIN_KEYWORDS = (
    "ptit", "bưu chính", "buu chinh", "tuyển sinh", "tuyen sinh", "điểm chuẩn", "diem chuan",
    "học phí", "hoc phi", "tín chỉ", "tin chi", "học phần", "hoc phan", "môn học", "mon hoc",
    "tiên quyết", "tien quyet", "miễn học", "mien hoc", "miễn thi", "mien thi", "ielts", "toeic",
    "toefl", "học bạ", "hoc ba", "xét tuyển", "xet tuyen", "chỉ tiêu", "chi tieu", "ngành", "nganh",
    "cntt", "attt", "khmt", "cnđpt", "cndpt", "công nghệ thông tin", "an toàn thông tin",
    "khoa học máy tính", "trí tuệ nhân tạo", "đa phương tiện", "kỹ thuật phần mềm",
    "chất lượng cao", "clc", "udu", "việt nhật", "viet nhat", "s-link", "slink", "học bổng",
    "hoc bong", "kkht", "cảnh báo học vụ", "canh bao hoc vu", "buộc thôi học", "bảo lưu", "bao luu",
    "chuyển ngành", "chuyen nganh", "tốt nghiệp", "tot nghiep", "chuẩn đầu ra", "chuan dau ra",
    "nhập học", "nhap hoc", "giáo vụ", "giao vu", "bas1", "int1", "mul1", "7480", "7329",
    "a00", "a01", "d01", "sat", "act", "đgnl", "dgnl", "đgtd", "dgtd", "hsa", "tsa",
    "đại trà", "dai tra", "kỳ 1", "hk1", "học kỳ", "hoc ky", "bvh", "bvs", "thang điểm", "gpa",
    "đtbctl", "đtbchk", "rèn luyện", "ren luyen", "quy chế", "quy che", "sổ tay", "so tay",
)

OUT_OF_SCOPE_HINTS = (
    "thời tiết", "thoi tiet", "giá vàng", "gia vang", "chứng khoán", "chung khoan", "bitcoin",
    "bóng đá", "bong da", "nấu ăn", "nau an", "công thức món", "phim hay", "ca sĩ", "du lịch",
    "đại học bách khoa học phí", "đại học fpt", "đại học quốc gia học phí", "harvard",
    "viết code python", "giải phương trình bậc", "dịch sang tiếng anh", "kể chuyện cười",
)


class RAGState(TypedDict, total=False):
    request_id: str
    question: str
    history: list[dict[str, str]]
    rag_mode: Literal["multihop_graph", "hybrid_rerank", "naive_dense"]
    preferred_provider_id: str | None

    rewritten_question: str
    route: Literal["single_hop", "multi_hop", "out_of_scope"]
    sub_queries: list[str]
    doc_types: list[str]

    candidates: list[RetrievedChunk]
    reranked_chunks: list[RetrievedChunk]
    graph_paths: list[str]
    matched_entities: list[str]
    calculations: list[dict[str, Any]]
    hop_iteration: int

    context_text: str
    citation_lookup: dict[str, CitationItem]
    answer: str
    citations: list[CitationItem]

    provider_id: str | None
    provider_name: str
    model_name: str
    failover_triggered: bool
    failover_attempts: list[FailoverAttempt]
    pipeline_steps: list[PipelineStepLog]
    ttft_ms: float


def heuristic_analyze_query(question: str, history: list[dict[str, str]]) -> dict[str, Any]:
    """Fast deterministic Vietnamese PTIT query rewriter, router, and multi-hop decomposer."""
    q = question.strip()
    lower = q.lower()
    folded = strip_vietnamese_accents(lower)

    # Lightweight pronoun resolution from last user turn if question is short follow-up
    rewritten = q
    follow_up_markers = ("ngành đó", "nganh do", "môn đó", "mon do", "hệ đó", "he do", "còn học phí", "con hoc phi", "vậy còn", "thế còn")
    if history and any(m in lower or m in folded for m in follow_up_markers):
        last_user = next((m["content"] for m in reversed(history) if m.get("role") == "user"), "")
        if last_user:
            rewritten = f"{q} (Ngữ cảnh câu hỏi trước: {last_user[:160]})"

    r_lower = rewritten.lower()
    r_folded = strip_vietnamese_accents(r_lower)

    has_ptit_signal = any(k in r_lower or k in r_folded for k in PTIT_DOMAIN_KEYWORDS)
    has_oos_signal = any(k in r_lower or k in r_folded for k in OUT_OF_SCOPE_HINTS)

    if (has_oos_signal and not has_ptit_signal) or (not has_ptit_signal and len(r_lower.split()) >= 3):
        return {
            "rewritten_question": rewritten,
            "route": "out_of_scope",
            "sub_queries": [],
            "doc_types": [],
        }

    # Detect Multi-hop signals across PTIT's 4 knowledge axes
    sub_queries: list[str] = []
    signals = 0

    has_english = any(k in r_folded for k in ("ielts", "toeic", "toefl", "mien hoc", "mien tieng anh", "bas1157"))
    has_tuition = any(k in r_folded for k in ("hoc phi", "don gia", "bao nhieu tien", "dong bao nhieu", "le phi"))
    has_curriculum = any(k in r_folded for k in ("hk1", "hoc ky 1", "tin chi", "khung chuong trinh", "mon tien quyet", "tien quyet"))
    has_admission = any(k in r_folded for k in ("hoc ba", "phuong thuc", "diem chuan", "xet tuyen", "to hop"))
    has_policy = any(k in r_folded for k in ("chuyen nganh", "chuyen he", "hoc bong", "canh bao", "tot nghiep", "bao luu"))

    for flag in (has_english, has_tuition, has_curriculum, has_admission, has_policy):
        if flag:
            signals += 1

    is_multihop = (
        signals >= 2
        or " và " in r_lower
        or " vừa " in r_lower
        or "so sánh" in r_lower
        or "tiên quyết" in r_lower
    )

    if is_multihop:
        if has_english:
            sub_queries.append(f"Quy định miễn học phần tiếng Anh BAS1157 bảng quy đổi IELTS TOEIC lệ phí miễn {rewritten[:80]}")
        if has_curriculum or (has_tuition and has_english):
            sub_queries.append(f"Khung chương trình đào tạo học kỳ 1 số tín chỉ môn tiên quyết {rewritten[:80]}")
        if has_tuition:
            sub_queries.append(f"Đề án tuyển sinh biểu mức học phí đơn giá tín chỉ 2025-2026 {rewritten[:80]}")
        if has_admission and not sub_queries:
            sub_queries.append(f"Phương thức xét tuyển điểm chuẩn PTIT 2025 {rewritten[:80]}")
        if has_policy:
            sub_queries.append(f"Quy chế đào tạo học bổng KKHT chuyển ngành cảnh báo học vụ tốt nghiệp {rewritten[:80]}")
        if rewritten not in sub_queries:
            sub_queries.insert(0, rewritten)
        sub_queries = sub_queries[:3]
    else:
        sub_queries = [rewritten]

    return {
        "rewritten_question": rewritten,
        "route": "multi_hop" if is_multihop else "single_hop",
        "sub_queries": sub_queries,
        "doc_types": [],
    }


def _short_section_title(item: CitationItem) -> str:
    """Extract the most specific human-readable heading from section_hierarchy."""
    raw = (item.section_hierarchy or "").strip()
    if raw:
        parts = [p.strip() for p in re.split(r"\s*[>›»]\s*", raw) if p.strip()]
        if parts:
            return parts[-1]
    return item.doc_title


def _clean_excerpt_for_answer(item: CitationItem, max_chars: int = 1200) -> str:
    """Format a retrieved parent chunk into clean editorial Markdown without internal markers."""
    cleaned = strip_table_summary_prefix(item.excerpt)
    lines = cleaned.splitlines()

    # Drop leading markdown heading lines that duplicate the section title we already display
    short_title = _short_section_title(item).lower()
    while lines:
        first = lines[0].strip()
        if not first:
            lines.pop(0)
            continue
        if first.startswith("#"):
            heading_body = first.lstrip("#").strip().lower()
            if heading_body == short_title or short_title in heading_body or heading_body in short_title:
                lines.pop(0)
                continue
            # Demote internal # / ## headings to #### so they fit nicely inside the section
            lines[0] = "#### " + first.lstrip("#").strip()
        break

    body = "\n".join(lines).strip()
    if not body:
        body = strip_table_summary_prefix(item.excerpt)
    return trim_markdown_cleanly(body, max_chars=max_chars)


def build_extractive_fallback_answer(
    question: str,
    citations_lookup: dict[str, CitationItem],
    calculations: list[dict[str, Any]],
    graph_paths: list[str],
    all_providers_failed: bool,
) -> str:
    """Deterministic zero-hallucination editorial answer synthesized cleanly from PTIT documents."""
    sections: list[str] = []

    if calculations:
        calc = calculations[0]
        first_cid = next(iter(citations_lookup.keys()), "C1")
        calc_lines = [
            f"### Kết quả tổng hợp [{first_cid}]",
            f"- **Áp dụng cho:** {calc['label']}.",
        ]
        if calc.get("exempt_courses"):
            calc_lines.append(
                f"- **Các học phần Tiếng Anh được miễn toàn khóa ({calc['total_exempt_credits_program']} tín chỉ):** "
                + ", ".join(calc["exempt_courses"])
                + f" [{first_cid}]."
            )
        calc_lines.append(
            f"- **Học phí tín chỉ thực học HK1 ({calc['payable_credits_hk1']} tín chỉ):** "
            f"**{calc['tuition_only_formatted']}** (tính theo công thức {calc['formula']})."
        )
        if calc.get("exemption_fee_hk1_only_vnd", 0) > 0:
            calc_lines.append(
                f"- **Tổng chi phí HK1 kèm lệ phí xét miễn:** **{calc['total_with_hk1_exemption_fee']}** "
                f"(miễn 1 học phần HK1 — 100.000 VNĐ) hoặc **{calc['total_with_all_exemption_fees']}** "
                f"(nếu nộp hồ sơ xét miễn đồng thời cả {len(calc['exempt_courses'])} học phần tiếng Anh)."
            )
        sections.append("\n".join(calc_lines))

    seen_sections: set[tuple[str, str]] = set()
    selected: list[tuple[str, CitationItem]] = []
    for cid, item in citations_lookup.items():
        key = (item.doc_id, _short_section_title(item))
        if key in seen_sections:
            continue
        seen_sections.add(key)
        selected.append((cid, item))
        if len(selected) >= 4:
            break

    for idx, (cid, item) in enumerate(selected):
        title = _short_section_title(item)
        # Give primary & multi-hop chunks clean room; trim_markdown_cleanly preserves started tables intact
        is_primary = idx == 0
        is_distinct_doc = idx > 0 and item.doc_id != selected[0][1].doc_id
        limit = 1400 if is_primary else (1150 if is_distinct_doc else 800)
        body = _clean_excerpt_for_answer(item, max_chars=limit)
        if not body:
            continue
        sections.append(f"### {title} [{cid}]\n\n{body}")

    return "\n\n".join(sections).strip()


class MultiHopRAGWorkflow:
    """LangGraph-powered Multi-hop RAG Orchestrator supporting Sync, Streaming SSE, and CLO1 Modes."""

    def __init__(
        self,
        settings: Settings,
        db: Database,
        vector_store: HybridVectorStore,
        graph_retriever: GraphRAGRetriever,
        reranker: Reranker,
        llm_router: ResilientLLMRouter,
        semantic_cache: SemanticCache,
        sb: SupabaseAdminClient | None = None,
    ) -> None:
        self.settings = settings
        self.db = db
        self.sb = sb or SupabaseAdminClient()
        self.vector_store = vector_store
        self.graph_retriever = graph_retriever
        self.reranker = reranker
        self.llm_router = llm_router
        self.semantic_cache = semantic_cache
        self.graph_app = self._compile_langgraph()

    def _compile_langgraph(self):
        builder = StateGraph(RAGState)
        builder.add_node("analyze_query", self._node_analyze_query)
        builder.add_node("retrieve_and_rerank", self._node_retrieve_and_rerank)
        builder.add_node("hop_two_expand", self._node_hop_two_expand)
        builder.add_node("prepare_grounding", self._node_prepare_grounding)

        builder.add_edge(START, "analyze_query")
        builder.add_conditional_edges(
            "analyze_query",
            self._route_after_analysis,
            {
                "out_of_scope": END,
                "retrieve": "retrieve_and_rerank",
            },
        )
        builder.add_conditional_edges(
            "retrieve_and_rerank",
            self._route_hop_check,
            {
                "hop_two": "hop_two_expand",
                "prepare": "prepare_grounding",
            },
        )
        builder.add_edge("hop_two_expand", "prepare_grounding")
        builder.add_edge("prepare_grounding", END)
        return builder.compile()

    @staticmethod
    def _route_after_analysis(state: RAGState) -> str:
        return "out_of_scope" if state.get("route") == "out_of_scope" else "retrieve"

    def _route_hop_check(self, state: RAGState) -> str:
        if state.get("rag_mode") != "multihop_graph":
            return "prepare"
        if state.get("route") != "multi_hop":
            return "prepare"
        if state.get("hop_iteration", 1) >= self.settings.max_multi_hop_iterations:
            return "prepare"
        chunks = state.get("reranked_chunks", [])
        # Trigger iterative Hop-2 expansion if distinct source docs < 2 or top confidence is moderate
        distinct_docs = {c.doc_id for c in chunks}
        top_score = chunks[0].score if chunks else 0.0
        if len(distinct_docs) < 2 or top_score < 0.45:
            return "hop_two"
        return "prepare"

    async def _node_analyze_query(self, state: RAGState) -> dict[str, Any]:
        t0 = time.perf_counter()
        question = state["question"]
        history = state.get("history", [])
        rag_mode = state.get("rag_mode", "multihop_graph")
        steps = list(state.get("pipeline_steps", []))

        # Heuristic runs first (<2ms) — super reliable for PTIT domain & handles offline/zero-key gracefully
        parsed = heuristic_analyze_query(question, history)

        # In full multihop_graph mode, optionally refine with 1 unified LLM call when history exists or ambiguous
        should_call_llm_router = (
            rag_mode == "multihop_graph"
            and self.llm_router.store.get_candidate_chain(state.get("preferred_provider_id"))
            and (bool(history) or parsed["route"] == "multi_hop")
        )

        if should_call_llm_router:
            try:
                hist_str = "\n".join(
                    f"{m['role']}: {m['content'][:220]}" for m in history[-4:]
                )
                user_msg = (
                    f"Lịch sử hội thoại gần nhất:\n{hist_str or '(Không có)'}\n\n"
                    f"Câu hỏi hiện tại: {question}"
                )
                with traced_span("rag.query_analyzer"):
                    llm_res = await self.llm_router.complete(
                        messages=[
                            {"role": "system", "content": QUERY_ANALYZER_SYSTEM_PROMPT},
                            {"role": "user", "content": user_msg},
                        ],
                        temperature=0.0,
                        max_tokens=320,
                        json_mode=True,
                        preferred_provider_id=state.get("preferred_provider_id"),
                        request_id=state.get("request_id"),
                    )
                raw_json = llm_res.content
                match = re.search(r"\{.*\}", raw_json, re.DOTALL)
                if match:
                    obj = json.loads(match.group(0))
                    route_val = obj.get("route")
                    if route_val in ("single_hop", "multi_hop", "out_of_scope"):
                        # Guardrail: never let LLM falsely mark explicit PTIT query as out_of_scope
                        if route_val == "out_of_scope" and parsed["route"] != "out_of_scope":
                            pass
                        else:
                            parsed["route"] = route_val
                    if obj.get("rewritten_question"):
                        parsed["rewritten_question"] = str(obj["rewritten_question"]).strip()
                    if isinstance(obj.get("sub_queries"), list) and obj["sub_queries"]:
                        parsed["sub_queries"] = [str(s).strip() for s in obj["sub_queries"][:3] if str(s).strip()]
                    if isinstance(obj.get("doc_types"), list):
                        valid = {"admission", "curriculum", "handbook", "faq"}
                        parsed["doc_types"] = [d for d in obj["doc_types"] if d in valid]
            except Exception as exc:
                logger.info("LLM query analyzer skipped/fell back to heuristic: %s", exc)

        latency = round((time.perf_counter() - t0) * 1000, 1)
        steps.append(
            PipelineStepLog(
                step="analyze_query",
                label="Phân tích, viết lại & định tuyến câu hỏi",
                status="done",
                detail=f"Luồng: {parsed['route']} | {len(parsed['sub_queries'])} truy vấn con",
                latency_ms=latency,
            )
        )
        return {
            "rewritten_question": parsed["rewritten_question"],
            "route": parsed["route"],
            "sub_queries": parsed["sub_queries"],
            "doc_types": parsed.get("doc_types", []),
            "pipeline_steps": steps,
            "hop_iteration": 1,
        }

    async def _node_retrieve_and_rerank(self, state: RAGState) -> dict[str, Any]:
        t0 = time.perf_counter()
        rag_mode = state.get("rag_mode", "multihop_graph")
        rewritten = state["rewritten_question"]
        sub_queries = state.get("sub_queries") or [rewritten]
        steps = list(state.get("pipeline_steps", []))
        top_k = self.settings.top_k_retrieval

        candidates: list[RetrievedChunk] = []
        graph_paths: list[str] = []
        matched_entities: list[str] = []

        with traced_span("rag.retrieve", {"rag_mode": rag_mode, "sub_queries": len(sub_queries)}):
            if rag_mode == "naive_dense":
                # CLO1 Baseline 1: Naive Dense Vector RAG only
                candidates = self.vector_store.search_dense(rewritten, top_k=self.settings.top_k_rerank)
                reranked = candidates[: self.settings.top_k_rerank]
            elif rag_mode == "hybrid_rerank":
                # CLO1 Baseline 2: Supabase Hybrid (pgvector + GIN FTS + RRF) + Reranking
                candidates = self.vector_store.search_hybrid(rewritten, top_k=top_k)
                reranked = await self.reranker.rerank(
                    rewritten, candidates, top_k=self.settings.top_k_rerank
                )
            else:
                # Full Multi-hop RAG: Parallel Sub-query Hybrid Search + NetworkX GraphRAG + Rerank
                def _run_hybrid(sq: str) -> list[RetrievedChunk]:
                    return self.vector_store.search_hybrid(sq, top_k=max(8, top_k // max(1, len(sub_queries)) + 4))

                hybrid_tasks = [asyncio.to_thread(_run_hybrid, sq) for sq in sub_queries]
                graph_task = asyncio.to_thread(self.graph_retriever.traverse, rewritten, 2, 8)
                results = await asyncio.gather(*hybrid_tasks, graph_task)

                for hit_list in results[:-1]:
                    candidates.extend(hit_list)
                g_chunks, graph_paths, matched_entities = results[-1]
                candidates.extend(g_chunks)

                # Rerank across rewritten + sub-queries so every hop stays represented in Top-K!
                per_hop_top: dict[str, RetrievedChunk] = {}
                main_ranked = await self.reranker.rerank(rewritten, candidates, top_k=self.settings.top_k_rerank + 4)
                for c in main_ranked:
                    per_hop_top[c.parent_id] = c

                if len(sub_queries) > 1:
                    for sq in sub_queries:
                        sq_top = await self.reranker.rerank(sq, candidates, top_k=3)
                        for c in sq_top:
                            if c.parent_id not in per_hop_top or c.score > per_hop_top[c.parent_id].score:
                                per_hop_top[c.parent_id] = c

                sorted_pool = sorted(per_hop_top.values(), key=lambda x: x.score, reverse=True)
                target_k = max(
                    self.settings.top_k_rerank,
                    6 if state.get("route") == "multi_hop" else self.settings.top_k_rerank,
                )

                # Cross-Document Diversity Selection for Multi-hop queries:
                # Guarantee highest-scoring evidence from each distinct document before taking duplicate docs.
                if state.get("route") == "multi_hop" and len(sorted_pool) > 1:
                    diverse: list[RetrievedChunk] = []
                    seen_docs: set[str] = set()
                    leftovers: list[RetrievedChunk] = []
                    for item in sorted_pool:
                        if item.doc_id not in seen_docs:
                            diverse.append(item)
                            seen_docs.add(item.doc_id)
                        else:
                            leftovers.append(item)
                    reranked = (diverse + leftovers)[:target_k]
                else:
                    reranked = sorted_pool[:target_k]

        latency = round((time.perf_counter() - t0) * 1000, 1)
        steps.append(
            PipelineStepLog(
                step="retrieve_and_rerank",
                label="Truy xuất Hybrid (Dense+BM25) + GraphRAG & Reranking",
                status="done",
                detail=(
                    f"Thu hồi {len(candidates)} đoạn → giữ Top-{len(reranked)} "
                    f"từ {len({c.doc_id for c in reranked})} văn bản"
                    + (f" | {len(graph_paths)} cạnh đồ thị" if graph_paths else "")
                ),
                latency_ms=latency,
            )
        )
        return {
            "candidates": candidates,
            "reranked_chunks": reranked,
            "graph_paths": graph_paths,
            "matched_entities": matched_entities,
            "pipeline_steps": steps,
        }

    async def _node_hop_two_expand(self, state: RAGState) -> dict[str, Any]:
        """Iterative Hop-2 retrieval when Hop-1 didn't bridge enough distinct documents."""
        t0 = time.perf_counter()
        existing = list(state.get("reranked_chunks", []))
        rewritten = state["rewritten_question"]
        steps = list(state.get("pipeline_steps", []))

        # Expand query with discovered graph entities & existing section titles
        extra_terms = " ".join(state.get("graph_paths", [])[:3])
        hop2_query = f"{rewritten} {extra_terms}".strip()
        extra_hits = self.vector_store.search_hybrid(hop2_query, top_k=8)
        combined = existing + extra_hits
        reranked = await self.reranker.rerank(rewritten, combined, top_k=6)

        steps.append(
            PipelineStepLog(
                step="hop_two_expand",
                label="Truy xuất mở rộng vòng 2 (Iterative Multi-hop)",
                status="done",
                detail=f"Mở rộng thêm {len(extra_hits)} đoạn → {len({c.doc_id for c in reranked})} văn bản",
                latency_ms=round((time.perf_counter() - t0) * 1000, 1),
            )
        )
        return {
            "reranked_chunks": reranked,
            "hop_iteration": 2,
            "pipeline_steps": steps,
        }

    async def _node_prepare_grounding(self, state: RAGState) -> dict[str, Any]:
        t0 = time.perf_counter()
        rewritten = state["rewritten_question"]
        chunks = state.get("reranked_chunks", [])
        steps = list(state.get("pipeline_steps", []))

        calculations = compute_ptit_tuition_scenarios(rewritten)
        context_text, citation_lookup = build_context_bundle(chunks)

        if calculations:
            steps.append(
                PipelineStepLog(
                    step="calculator",
                    label="Công cụ tính toán học phí / tín chỉ tất định",
                    status="done",
                    detail=f"{calculations[0]['formula']} = {calculations[0]['tuition_only_formatted']}",
                    latency_ms=round((time.perf_counter() - t0) * 1000, 1),
                )
            )

        return {
            "calculations": calculations,
            "context_text": context_text,
            "citation_lookup": citation_lookup,
            "pipeline_steps": steps,
        }

    def _build_synthesis_messages(self, state: RAGState) -> list[dict[str, str]]:
        parts = [f"### CÂU HỎI NGƯỜI DÙNG\n{state['rewritten_question']}"]
        if state.get("sub_queries") and len(state["sub_queries"]) > 1:
            parts.append(
                "### CÁC BƯỚC SUY LUẬN ĐA TẦNG (SUB-QUERIES)\n"
                + "\n".join(f"- Bước {i}: {sq}" for i, sq in enumerate(state["sub_queries"], 1))
            )
        if state.get("graph_paths"):
            parts.append(
                "### ĐƯỜNG DẪN ĐỒ THỊ TRI THỨC (PTIT GRAPHRAG)\n"
                + "\n".join(f"- {p}" for p in state["graph_paths"][:8])
            )
        if state.get("calculations"):
            parts.append(
                "### KẾT QUẢ TÍNH TOÁN KIỂM CHỨNG (DETERMINISTIC CALCULATOR)\n"
                + json.dumps(state["calculations"], ensure_ascii=False, indent=2)
            )
        parts.append(f"### NGỮ CẢNH TRUY XUẤT (BẮT BUỘC TRÍCH DẪN [C1], [C2]...)\n{state.get('context_text', '')}")

        return [
            {"role": "system", "content": GROUNDED_SYNTHESIS_SYSTEM_PROMPT},
            {"role": "user", "content": "\n\n".join(parts)},
        ]

    def _persist_chat_log(
        self,
        resp: ChatResponse,
        user_id: str | None = None,
        user_email: str | None = None,
        unanswered_reason: str | None = None,
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        try:
            if self.sb.enabled:
                self.sb.insert(
                    "chat_logs",
                    {
                        "id": resp.chat_log_id,
                        "session_id": resp.session_id,
                        "user_id": user_id,
                        "user_email": user_email,
                        "question": resp.question,
                        "rewritten_question": resp.rewritten_question,
                        "route": resp.route,
                        "sub_queries_json": resp.sub_queries,
                        "answer": resp.answer,
                        "citations_json": [c.model_dump() for c in resp.citations],
                        "provider_id": resp.provider_id,
                        "provider_name": resp.provider_name,
                        "model_name": resp.model_name,
                        "failover_triggered": bool(resp.failover_triggered),
                        "ttft_ms": resp.ttft_ms,
                        "total_latency_ms": resp.total_latency_ms,
                        "cache_hit": bool(resp.cache_hit),
                        "created_at": now,
                    },
                    returning=False,
                )
                if unanswered_reason:
                    self.sb.insert(
                        "unanswered_questions",
                        {
                            "chat_log_id": resp.chat_log_id,
                            "user_id": user_id,
                            "user_email": user_email,
                            "question": resp.question,
                            "reason": unanswered_reason,
                            "status": "unresolved",
                            "created_at": now,
                        },
                        returning=False,
                    )
                return

            with self.db.connect() as conn:
                conn.execute(
                    """
                    INSERT INTO chat_logs (
                        id, session_id, user_id, user_email, question, rewritten_question, route,
                        sub_queries_json, answer, citations_json, provider_id,
                        provider_name, model_name, failover_triggered,
                        ttft_ms, total_latency_ms, cache_hit, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        resp.chat_log_id,
                        resp.session_id,
                        user_id,
                        user_email,
                        resp.question,
                        resp.rewritten_question,
                        resp.route,
                        json.dumps(resp.sub_queries, ensure_ascii=False),
                        resp.answer,
                        json.dumps([c.model_dump() for c in resp.citations], ensure_ascii=False),
                        resp.provider_id,
                        resp.provider_name,
                        resp.model_name,
                        1 if resp.failover_triggered else 0,
                        resp.ttft_ms,
                        resp.total_latency_ms,
                        1 if resp.cache_hit else 0,
                        now,
                    ),
                )
                if unanswered_reason:
                    conn.execute(
                        """
                        INSERT INTO unanswered_questions (
                            chat_log_id, user_id, user_email, question, reason, status, created_at
                        ) VALUES (?, ?, ?, ?, ?, 'unresolved', ?)
                        """,
                        (
                            resp.chat_log_id,
                            user_id,
                            user_email,
                            resp.question,
                            unanswered_reason,
                            now,
                        ),
                    )
        except Exception as exc:
            logger.warning("Failed to persist chat log: %s", exc)

    def _should_abstain(self, state: RAGState) -> bool:
        if state.get("route") == "out_of_scope":
            return True
        chunks = state.get("reranked_chunks", [])
        if not chunks:
            return True
        top_score = chunks[0].score
        # Abstain only if no graph/calc signal and retrieval score below strict threshold
        if top_score < self.settings.rerank_abstention_threshold and not state.get("matched_entities") and not state.get("calculations"):
            return True
        return False

    async def run(
        self,
        req: ChatRequest,
        user_id: str | None = None,
        user_email: str | None = None,
    ) -> ChatResponse:
        """Execute full Multi-hop RAG pipeline synchronously and return verified ChatResponse."""
        t_start = time.perf_counter()
        chat_log_id = f"chat_{uuid.uuid4().hex[:12]}"

        # Semantic Cache lookup (only for stateless queries without active follow-up history)
        if req.use_cache and not req.history and not req.preferred_provider_id:
            cached = self.semantic_cache.get(req.question, rag_mode=req.rag_mode)
            if cached:
                cached["chat_log_id"] = chat_log_id
                cached["session_id"] = req.session_id
                cached["cache_hit"] = True
                cached["ttft_ms"] = round((time.perf_counter() - t_start) * 1000, 1)
                cached["total_latency_ms"] = cached["ttft_ms"]
                resp = ChatResponse(**cached)
                self._persist_chat_log(resp, user_id=user_id, user_email=user_email)
                return resp

        init_state: RAGState = {
            "request_id": chat_log_id,
            "question": req.question,
            "history": [m.model_dump() for m in req.history],
            "rag_mode": req.rag_mode,
            "preferred_provider_id": req.preferred_provider_id,
            "pipeline_steps": [],
        }

        with traced_span("rag.workflow.run", {"rag_mode": req.rag_mode}):
            state: RAGState = await self.graph_app.ainvoke(init_state)

        steps: list[PipelineStepLog] = list(state.get("pipeline_steps", []))
        if self._should_abstain(state):
            total_ms = round((time.perf_counter() - t_start) * 1000, 1)
            steps.append(
                PipelineStepLog(
                    step="abstention_gate",
                    label="Kiểm soát ngoài phạm vi (Anti-Hallucination Gate)",
                    status="done",
                    detail="Câu hỏi ngoài phạm vi văn bản PTIT → Từ chối an toàn",
                    latency_ms=1.0,
                )
            )
            resp = ChatResponse(
                chat_log_id=chat_log_id,
                session_id=req.session_id,
                question=req.question,
                rewritten_question=state.get("rewritten_question", req.question),
                route="out_of_scope",
                sub_queries=[],
                answer=OUT_OF_SCOPE_RESPONSE,
                citations=[],
                pipeline_steps=steps,
                provider_name="Abstention Guardrail",
                model_name="deterministic-gate",
                ttft_ms=total_ms,
                total_latency_ms=total_ms,
                prompt_version=PROMPT_VERSION,
            )
            reason = "out_of_scope" if state.get("route") == "out_of_scope" else "low_confidence"
            self._persist_chat_log(
                resp, user_id=user_id, user_email=user_email, unanswered_reason=reason
            )
            return resp

        messages = self._build_synthesis_messages(state)
        citation_lookup = state.get("citation_lookup", {})
        provider_id: str | None = None
        provider_name = ""
        model_name = ""
        failover_triggered = False
        failover_attempts: list[FailoverAttempt] = []

        t_gen = time.perf_counter()
        try:
            llm_res = await self.llm_router.complete(
                messages=messages,
                temperature=0.1,
                max_tokens=1400,
                preferred_provider_id=req.preferred_provider_id,
                request_id=chat_log_id,
            )
            raw_answer = llm_res.content
            provider_id = llm_res.provider_id
            provider_name = llm_res.provider_name
            model_name = llm_res.model_name
            failover_triggered = llm_res.failover_triggered
            failover_attempts = llm_res.attempts
            ttft_ms = round((time.perf_counter() - t_start) * 1000, 1)
        except AllProvidersFailedError as exc:
            failover_attempts = exc.attempts
            failover_triggered = len(exc.attempts) > 0
            provider_name = "Extractive Grounded Fallback"
            model_name = "ptit-deterministic-synthesizer"
            raw_answer = build_extractive_fallback_answer(
                req.question,
                citation_lookup,
                state.get("calculations", []),
                state.get("graph_paths", []),
                all_providers_failed=True,
            )
            ttft_ms = round((time.perf_counter() - t_start) * 1000, 1)

        cleaned_answer, verified_citations = verify_and_map_citations(raw_answer, citation_lookup)
        steps.append(
            PipelineStepLog(
                step="synthesis_and_citations",
                label="Sinh câu trả lời & Xác thực trích dẫn nguồn",
                status="fallback" if provider_id is None else "done",
                detail=f"Model: {model_name} | {len(verified_citations)} trích dẫn hợp lệ"
                + (" | Đã tự động failover" if failover_triggered else ""),
                latency_ms=round((time.perf_counter() - t_gen) * 1000, 1),
            )
        )

        total_ms = round((time.perf_counter() - t_start) * 1000, 1)
        resp = ChatResponse(
            chat_log_id=chat_log_id,
            session_id=req.session_id,
            question=req.question,
            rewritten_question=state.get("rewritten_question", req.question),
            route=state.get("route", "single_hop"),
            sub_queries=state.get("sub_queries", []),
            answer=cleaned_answer,
            citations=verified_citations,
            calculations=state.get("calculations", []),
            graph_paths=state.get("graph_paths", []),
            pipeline_steps=steps,
            provider_id=provider_id,
            provider_name=provider_name,
            model_name=model_name,
            failover_triggered=failover_triggered,
            failover_attempts=failover_attempts,
            cache_hit=False,
            ttft_ms=ttft_ms,
            total_latency_ms=total_ms,
            prompt_version=PROMPT_VERSION,
        )

        if req.use_cache and not req.history and provider_id is not None:
            self.semantic_cache.set(req.question, resp.model_dump(), rag_mode=req.rag_mode)

        self._persist_chat_log(resp, user_id=user_id, user_email=user_email)
        return resp

    async def run_stream(
        self,
        req: ChatRequest,
        user_id: str | None = None,
        user_email: str | None = None,
    ) -> AsyncIterator[str]:
        """Execute full Multi-hop RAG pipeline emitting Server-Sent Events (SSE) in real time."""
        t_start = time.perf_counter()
        chat_log_id = f"chat_{uuid.uuid4().hex[:12]}"

        def sse(event_type: str, data: dict[str, Any]) -> str:
            return f"event: {event_type}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

        # 1. Semantic Cache fast path (<20ms)
        if req.use_cache and not req.history and not req.preferred_provider_id:
            cached = self.semantic_cache.get(req.question, rag_mode=req.rag_mode)
            if cached:
                cached["chat_log_id"] = chat_log_id
                cached["session_id"] = req.session_id
                cached["cache_hit"] = True
                ttft = round((time.perf_counter() - t_start) * 1000, 1)
                cached["ttft_ms"] = ttft
                cached["total_latency_ms"] = ttft
                resp = ChatResponse(**cached)
                yield sse(
                    "step",
                    {
                        "step": "semantic_cache",
                        "label": "Semantic Cache Hit",
                        "status": "done",
                        "detail": f"Phản hồi tức thì từ bộ nhớ đệm ({ttft} ms)",
                        "latency_ms": ttft,
                    },
                )
                yield sse("token", {"text": resp.answer})
                self._persist_chat_log(resp, user_id=user_id, user_email=user_email)
                yield sse("done", resp.model_dump())
                return

        # 2. Run LangGraph retrieval/reasoning phases while streaming step updates!
        yield sse(
            "step",
            {
                "step": "analyze_query",
                "label": "Đang phân tích & định tuyến câu hỏi PTIT...",
                "status": "done",
                "detail": "Kiểm tra ngữ cảnh, phân rã đa bước & đồ thị tri thức",
                "latency_ms": 0,
            },
        )

        init_state: RAGState = {
            "request_id": chat_log_id,
            "question": req.question,
            "history": [m.model_dump() for m in req.history],
            "rag_mode": req.rag_mode,
            "preferred_provider_id": req.preferred_provider_id,
            "pipeline_steps": [],
        }
        state: RAGState = await self.graph_app.ainvoke(init_state)
        steps: list[PipelineStepLog] = list(state.get("pipeline_steps", []))
        for st in steps:
            yield sse("step", st.model_dump())

        # 3. Abstention / Out-of-scope Guardrail
        if self._should_abstain(state):
            total_ms = round((time.perf_counter() - t_start) * 1000, 1)
            resp = ChatResponse(
                chat_log_id=chat_log_id,
                session_id=req.session_id,
                question=req.question,
                rewritten_question=state.get("rewritten_question", req.question),
                route="out_of_scope",
                sub_queries=[],
                answer=OUT_OF_SCOPE_RESPONSE,
                citations=[],
                pipeline_steps=steps,
                provider_name="Abstention Guardrail",
                model_name="deterministic-gate",
                ttft_ms=total_ms,
                total_latency_ms=total_ms,
                prompt_version=PROMPT_VERSION,
            )
            yield sse("token", {"text": OUT_OF_SCOPE_RESPONSE})
            reason = "out_of_scope" if state.get("route") == "out_of_scope" else "low_confidence"
            self._persist_chat_log(
                resp, user_id=user_id, user_email=user_email, unanswered_reason=reason
            )
            yield sse("done", resp.model_dump())
            return

        # 4. Stream Grounded Synthesis via ResilientLLMRouter (with seamless multi-key failover!)
        messages = self._build_synthesis_messages(state)
        citation_lookup = state.get("citation_lookup", {})
        provider_id: str | None = None
        provider_name = ""
        model_name = ""
        failover_triggered = False
        failover_attempts: list[FailoverAttempt] = []
        full_tokens: list[str] = []
        ttft_ms = 0.0
        t_gen = time.perf_counter()

        try:
            active_cfg, attempts, token_iter = await self.llm_router.stream(
                messages=messages,
                temperature=0.1,
                max_tokens=1400,
                preferred_provider_id=req.preferred_provider_id,
                request_id=chat_log_id,
            )
            provider_id = active_cfg.id
            provider_name = active_cfg.name
            model_name = active_cfg.model_name
            failover_attempts = attempts
            failover_triggered = len(attempts) > 1

            yield sse(
                "model_info",
                {
                    "provider_id": provider_id,
                    "provider_name": provider_name,
                    "model_name": model_name,
                    "failover_triggered": failover_triggered,
                    "attempts": [a.model_dump() for a in failover_attempts],
                },
            )

            async for token in token_iter:
                if not full_tokens:
                    ttft_ms = round((time.perf_counter() - t_start) * 1000, 1)
                full_tokens.append(token)
                yield sse("token", {"text": token})
        except AllProvidersFailedError as exc:
            failover_attempts = exc.attempts
            failover_triggered = len(exc.attempts) > 0
            provider_name = "Extractive Grounded Fallback"
            model_name = "ptit-deterministic-synthesizer"
            yield sse(
                "model_info",
                {
                    "provider_id": None,
                    "provider_name": provider_name,
                    "model_name": model_name,
                    "failover_triggered": True,
                    "attempts": [a.model_dump() for a in failover_attempts],
                },
            )
            fallback_text = build_extractive_fallback_answer(
                req.question,
                citation_lookup,
                state.get("calculations", []),
                state.get("graph_paths", []),
                all_providers_failed=True,
            )
            ttft_ms = round((time.perf_counter() - t_start) * 1000, 1)
            full_tokens.append(fallback_text)
            yield sse("token", {"text": fallback_text})

        raw_answer = "".join(full_tokens)
        cleaned_answer, verified_citations = verify_and_map_citations(raw_answer, citation_lookup)
        steps.append(
            PipelineStepLog(
                step="synthesis_and_citations",
                label="Sinh câu trả lời & Xác thực trích dẫn nguồn",
                status="fallback" if provider_id is None else "done",
                detail=f"Model: {model_name} | {len(verified_citations)} trích dẫn hợp lệ",
                latency_ms=round((time.perf_counter() - t_gen) * 1000, 1),
            )
        )

        total_ms = round((time.perf_counter() - t_start) * 1000, 1)
        resp = ChatResponse(
            chat_log_id=chat_log_id,
            session_id=req.session_id,
            question=req.question,
            rewritten_question=state.get("rewritten_question", req.question),
            route=state.get("route", "single_hop"),
            sub_queries=state.get("sub_queries", []),
            answer=cleaned_answer,
            citations=verified_citations,
            calculations=state.get("calculations", []),
            graph_paths=state.get("graph_paths", []),
            pipeline_steps=steps,
            provider_id=provider_id,
            provider_name=provider_name,
            model_name=model_name,
            failover_triggered=failover_triggered,
            failover_attempts=failover_attempts,
            cache_hit=False,
            ttft_ms=ttft_ms or total_ms,
            total_latency_ms=total_ms,
            prompt_version=PROMPT_VERSION,
        )

        if req.use_cache and not req.history and provider_id is not None:
            self.semantic_cache.set(req.question, resp.model_dump(), rag_mode=req.rag_mode)

        self._persist_chat_log(resp, user_id=user_id, user_email=user_email)
        yield sse("done", resp.model_dump())
