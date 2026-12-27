"""Pluggable Cross-Encoder Reranker (Cohere API / BGE-Reranker / Zero-latency Heuristic)."""

from __future__ import annotations

import logging
import re
from typing import Sequence

import httpx

from app.rag.embeddings import strip_vietnamese_accents, tokenize_vietnamese
from app.rag.vector_store import RetrievedChunk

logger = logging.getLogger(__name__)

EXACT_CODE_RE = re.compile(r"\b(?:7\d{6}(?:_[a-zA-Z]+)?|(?:BAS|INT|MUL|ELE)\d{4}|ielts\s*\d(?:\.\d)?|toeic\s*\d{3}|pt[1-5]|a0[01]|d01)\b", re.IGNORECASE)


class Reranker:
    """Reranks candidate Parent Chunks for maximum Context Precision & Abstention gating."""

    def __init__(
        self,
        provider: str = "heuristic",
        cohere_api_key: str = "",
        cohere_model: str = "rerank-v3.5",
        local_model: str = "BAAI/bge-reranker-v2-m3",
    ) -> None:
        self.provider = provider.lower()
        self.cohere_api_key = cohere_api_key
        self.cohere_model = cohere_model
        self._cross_encoder = None

        if self.provider == "cohere" and not self.cohere_api_key:
            logger.info("COHERE_API_KEY not set; using heuristic reranker.")
            self.provider = "heuristic"
        elif self.provider == "cross_encoder":
            try:
                from sentence_transformers import CrossEncoder

                self._cross_encoder = CrossEncoder(local_model)
                logger.info("Loaded local CrossEncoder %s", local_model)
            except Exception as exc:
                logger.warning("CrossEncoder init failed (%s); using heuristic reranker.", exc)
                self.provider = "heuristic"

    async def rerank(
        self, query: str, candidates: Sequence[RetrievedChunk], top_k: int = 5
    ) -> list[RetrievedChunk]:
        if not candidates:
            return []

        # Deduplicate candidates by parent_id first
        deduped: dict[str, RetrievedChunk] = {}
        for c in candidates:
            key = c.parent_id or c.chunk_id
            if key not in deduped or c.score > deduped[key].score:
                deduped[key] = c
        unique = list(deduped.values())

        if self.provider == "cohere" and self.cohere_api_key:
            try:
                return await self._rerank_cohere(query, unique, top_k)
            except Exception as exc:
                logger.warning("Cohere rerank failed (%s); falling back to heuristic.", exc)

        if self.provider == "cross_encoder" and self._cross_encoder is not None:
            pairs = [(query, c.parent_text[:1800]) for c in unique]
            scores = self._cross_encoder.predict(pairs)
            scored = []
            for c, s in zip(unique, scores):
                # Sigmoid normalize raw logits if outside [0, 1]
                val = float(s)
                if val < 0.0 or val > 1.0:
                    import math

                    val = 1.0 / (1.0 + math.exp(-val))
                c.score = round(val, 5)
                scored.append(c)
            scored.sort(key=lambda x: x.score, reverse=True)
            return scored[:top_k]

        return self._rerank_heuristic(query, unique, top_k)

    async def _rerank_cohere(
        self, query: str, candidates: list[RetrievedChunk], top_k: int
    ) -> list[RetrievedChunk]:
        docs = [c.parent_text[:2500] for c in candidates]
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(
                "https://api.cohere.com/v2/rerank",
                headers={
                    "Authorization": f"Bearer {self.cohere_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.cohere_model,
                    "query": query,
                    "documents": docs,
                    "top_n": min(top_k, len(docs)),
                },
            )
            resp.raise_for_status()
            data = resp.json()

        results: list[RetrievedChunk] = []
        for item in data.get("results", []):
            idx = int(item["index"])
            chunk = candidates[idx]
            chunk.score = round(float(item.get("relevance_score", 0.0)), 5)
            results.append(chunk)
        return results

    def _rerank_heuristic(
        self, query: str, candidates: list[RetrievedChunk], top_k: int
    ) -> list[RetrievedChunk]:
        """Fast Vietnamese overlap + exact PTIT identifier + multi-channel bonus scorer (0..1)."""
        q_tokens = set(tokenize_vietnamese(query))
        q_codes = set(c.lower().replace(" ", "") for c in EXACT_CODE_RE.findall(query))

        # Remove ultra-common Vietnamese stop tokens from denominator
        stop = {
            "la", "gi", "bao", "nhieu", "cua", "cho", "em", "hoi", "co", "duoc", "khong",
            "va", "cac", "nhung", "thi", "neu", "theo", "nam", "tai", "ve", "nhu", "the", "nao",
            "là", "gì", "của", "hỏi", "có", "được", "không", "và", "các", "những", "thì", "nếu",
        }
        core_q_tokens = {t for t in q_tokens if t not in stop and "_" not in t}
        core_bigrams = {t for t in q_tokens if "_" in t}

        scored: list[RetrievedChunk] = []
        for c in candidates:
            haystack = f"{c.doc_title}\n{c.section_hierarchy}\n{c.parent_text}"
            d_tokens = set(tokenize_vietnamese(haystack))
            d_folded = strip_vietnamese_accents(haystack.lower())

            unigram_cov = (
                len(core_q_tokens & d_tokens) / max(1, len(core_q_tokens))
                if core_q_tokens
                else 0.0
            )
            bigram_cov = (
                len(core_bigrams & d_tokens) / max(1, len(core_bigrams))
                if core_bigrams
                else 0.0
            )

            # Exact domain code match (major code, course code, IELTS score)
            code_bonus = 0.0
            if q_codes:
                d_compact = d_folded.replace(" ", "")
                matched_codes = sum(1 for code in q_codes if code in d_compact)
                code_bonus = 0.25 * (matched_codes / len(q_codes))

            # Section header alignment bonus
            sec_tokens = set(tokenize_vietnamese(c.section_hierarchy))
            sec_bonus = 0.12 * (len(core_q_tokens & sec_tokens) / max(1, len(core_q_tokens)))

            # Preserve retrieval channel prior
            prior = min(0.18, float(c.score) * 2.5) if c.source_channel == "hybrid" else min(0.15, float(c.score) * 0.12)
            graph_bonus = 0.10 if c.source_channel == "graph" else 0.0

            final_score = min(
                0.99,
                0.48 * unigram_cov + 0.24 * bigram_cov + code_bonus + sec_bonus + prior + graph_bonus,
            )
            c.score = round(final_score, 5)
            scored.append(c)

        scored.sort(key=lambda x: x.score, reverse=True)
        return scored[:top_k]
