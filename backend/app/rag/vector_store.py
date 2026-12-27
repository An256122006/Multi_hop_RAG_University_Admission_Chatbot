"""Supabase PostgreSQL Vector Store (pgvector HNSW + GIN Full-Text Search + Native RRF RPC).

Uses Supabase PostgREST + RPC over HTTP/2 (`httpx`) for lightweight, zero-bloat cloud vector storage,
with a built-in deterministic NumPy + BM25 in-memory fallback for offline pytest / CI runs.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import numpy as np

from app.core.supabase_client import SupabaseAdminClient
from app.ingestion.chunker import ChunkRecord
from app.rag.embeddings import BM25SparseEncoder, DenseEmbedder, strip_vietnamese_accents

logger = logging.getLogger(__name__)

TSQUERY_TOKEN_RE = re.compile(r"[a-zA-Z0-9À-ỹ_]+", re.UNICODE)

VI_STOPWORDS = {
    "là", "gì", "của", "cho", "em", "hỏi", "có", "được", "không", "và", "các", "những",
    "thì", "nếu", "theo", "tại", "về", "như", "thế", "nào", "bao", "nhiêu", "ở", "trong",
    "la", "gi", "cua", "hoi", "co", "duoc", "khong", "va", "cac", "nhung", "thi", "neu",
    "tai", "ve", "nhu", "the", "nao", "bao", "nhieu", "o", "cho", "minh", "mình", "bạn",
}


def build_vietnamese_search_text(text: str) -> str:
    """Combine original Vietnamese text + accent-folded tokens for accent-insensitive GIN FTS."""
    folded = strip_vietnamese_accents(text)
    if folded == text:
        return text
    return f"{text}\n{folded}"


def build_pg_tsquery(query: str, max_terms: int = 18) -> str:
    """Convert a Vietnamese natural-language query into a safe OR-joined Postgres tsquery string."""
    raw = TSQUERY_TOKEN_RE.findall(query.lower())
    terms: list[str] = []
    seen: set[str] = set()
    for tok in raw:
        if len(tok) <= 1 and not tok.isdigit():
            continue
        if tok in VI_STOPWORDS:
            continue
        for candidate in (tok, strip_vietnamese_accents(tok)):
            clean = re.sub(r"[^a-zA-Z0-9À-ỹ_]", "", candidate)
            if clean and clean not in seen and clean not in VI_STOPWORDS:
                seen.add(clean)
                terms.append(clean)
        if len(terms) >= max_terms:
            break
    if not terms:
        fallback = [re.sub(r"[^a-zA-Z0-9À-ỹ_]", "", t) for t in raw if t]
        terms = [t for t in fallback if t][:6]
    return " | ".join(terms)


def format_pgvector(vec: list[float], target_dim: int | None = None) -> str:
    """Serialize float list into pgvector text literal `[v1,v2,...]`."""
    arr = list(vec)
    if target_dim is not None and len(arr) != target_dim:
        if len(arr) > target_dim:
            arr = arr[:target_dim]
        else:
            arr = arr + [0.0] * (target_dim - len(arr))
    return "[" + ",".join(f"{float(v):.6f}" for v in arr) + "]"


@dataclass
class RetrievedChunk:
    chunk_id: str
    parent_id: str
    text: str
    parent_text: str
    doc_id: str
    doc_title: str
    doc_type: str
    academic_year: str
    section_hierarchy: str
    page_number: int
    content_type: str
    source_url: str
    score: float
    source_channel: str = "hybrid"  # dense | sparse | hybrid | graph


class ParentDocumentStore:
    """In-memory Parent Chunk cache backed by Supabase `ptit_parent_chunks` (or local JSON fallback)."""

    def __init__(
        self,
        store_path: Path,
        sb: SupabaseAdminClient | None = None,
        parent_table: str = "ptit_parent_chunks",
    ) -> None:
        self.store_path = store_path
        self.sb = sb
        self.parent_table = parent_table
        if not (self.sb and self.sb.enabled):
            self.store_path.parent.mkdir(parents=True, exist_ok=True)
        self._parents: dict[str, dict[str, Any]] = {}
        self.load()

    def load(self) -> None:
        if self.sb and self.sb.enabled:
            try:
                rows = self.sb.select(self.parent_table, {"select": "*", "limit": "2000"})
                self._parents = {}
                for r in rows:
                    pid = str(r["parent_id"])
                    self._parents[pid] = {
                        "chunk_id": pid,
                        "parent_id": pid,
                        "level": "parent",
                        "text": str(r.get("content", "")),
                        "doc_id": str(r.get("doc_id", "")),
                        "doc_title": str(r.get("doc_title", "")),
                        "doc_type": str(r.get("doc_type", "")),
                        "academic_year": str(r.get("academic_year", "2025-2026")),
                        "section_hierarchy": str(r.get("section_hierarchy", "")),
                        "page_number": int(r.get("page_number", 1)),
                        "content_type": str(r.get("content_type", "text")),
                        "source_url": str(r.get("source_url", "")),
                        "metadata": r.get("metadata") or {},
                    }
                return
            except Exception as exc:
                logger.warning("Failed to hydrate ParentDocumentStore from Supabase: %s", exc)
        if self.store_path.exists():
            try:
                self._parents = json.loads(self.store_path.read_text(encoding="utf-8"))
            except Exception:
                self._parents = {}

    def save(self) -> None:
        # When Supabase is enabled, `ptit_parent_chunks` is the source of truth — do not write local JSON
        if self.sb and self.sb.enabled:
            return
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        self.store_path.write_text(
            json.dumps(self._parents, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def upsert_many(self, parents: list[ChunkRecord]) -> None:
        for p in parents:
            self._parents[p.parent_id] = p.to_dict()
        self.save()

    def delete_by_doc(self, doc_id: str) -> None:
        self._parents = {k: v for k, v in self._parents.items() if v.get("doc_id") != doc_id}
        self.save()

    def get(self, parent_id: str) -> dict[str, Any] | None:
        return self._parents.get(parent_id)

    def list_all(self) -> list[dict[str, Any]]:
        return list(self._parents.values())

    def list_by_doc(self, doc_id: str) -> list[dict[str, Any]]:
        return [v for v in self._parents.values() if v.get("doc_id") == doc_id]


class SupabaseVectorStore:
    """Hybrid Vector + Full-Text Store backed by Supabase PostgreSQL (`pgvector` + `tsvector` + RRF).

    Falls back seamlessly to an embedded in-memory NumPy + BM25 index when `supabase_url` is unset
    (for offline unit tests, CI, or local CLO1 multi-dimension embedding experiments).
    """

    def __init__(
        self,
        dense_embedder: DenseEmbedder,
        sparse_encoder: BM25SparseEncoder,
        parent_store: ParentDocumentStore,
        supabase_url: str = "",
        supabase_key: str = "",
        supabase_service_role_key: str = "",
        parent_table: str = "ptit_parent_chunks",
        child_table: str = "ptit_child_chunks",
        vector_dim: int = 384,
    ) -> None:
        self.dense_embedder = dense_embedder
        self.sparse_encoder = sparse_encoder
        self.parent_store = parent_store
        self.supabase_url = supabase_url.strip().rstrip("/")
        self.read_key = (supabase_service_role_key or supabase_key).strip()
        # Only attempt Supabase REST writes when a secret / service_role key is configured
        raw_write = (supabase_service_role_key or supabase_key).strip()
        self.write_key = "" if raw_write.startswith("sb_publishable_") else raw_write
        self.parent_table = parent_table
        self.child_table = child_table
        self.vector_dim = vector_dim

        # In-memory fallback store (used when SUPABASE_URL is empty or unreachable)
        self._mem_chunks: dict[str, dict[str, Any]] = {}
        self._mem_dense: dict[str, np.ndarray] = {}
        self._mem_sparse: dict[str, dict[int, float]] = {}

        self.use_supabase = False
        self._supabase_has_rows = False
        self.mode = "in_memory_fallback"
        self._http = httpx.Client(
            timeout=20.0,
            limits=httpx.Limits(max_keepalive_connections=10, max_connections=20),
        )

        if self.supabase_url and self.read_key:
            try:
                cnt = self._supabase_count()
                self.use_supabase = True
                self._supabase_has_rows = cnt > 0
                self.mode = f"supabase:{self.supabase_url}"
                logger.info("Connected to Supabase pgvector store (%s, rows=%d)", self.supabase_url, cnt)
            except Exception as exc:
                logger.warning(
                    "Cannot connect to Supabase at %s (%s); using in-memory hybrid fallback.",
                    self.supabase_url,
                    exc,
                )

    def _headers(self, key: str, extra: dict[str, str] | None = None) -> dict[str, str]:
        h = {
            "apikey": key,
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        }
        if extra:
            h.update(extra)
        return h

    def _supabase_count(self) -> int:
        resp = self._http.get(
            f"{self.supabase_url}/rest/v1/{self.child_table}",
            params={"select": "chunk_id", "limit": "1"},
            headers=self._headers(self.read_key, {"Prefer": "count=exact"}),
        )
        resp.raise_for_status()
        content_range = resp.headers.get("content-range", "*/0")
        total_part = content_range.split("/")[-1]
        return int(total_part) if total_part.isdigit() else 0

    def count(self) -> int:
        if self.use_supabase:
            try:
                return self._supabase_count()
            except Exception as exc:
                logger.warning("Supabase count failed (%s)", exc)
        return len(self._mem_chunks)

    def recreate_collection(self) -> None:
        self._mem_chunks.clear()
        self._mem_dense.clear()
        self._mem_sparse.clear()
        if self.use_supabase and self.write_key:
            try:
                with httpx.Client(timeout=20.0) as client:
                    resp = client.delete(
                        f"{self.supabase_url}/rest/v1/{self.parent_table}",
                        params={"parent_id": "not.is.null"},
                        headers=self._headers(self.write_key),
                    )
                    resp.raise_for_status()
            except Exception as exc:
                logger.warning(
                    "Supabase clear skipped (requires SUPABASE_SERVICE_ROLE_KEY for writes): %s", exc
                )

    def delete_by_doc(self, doc_id: str) -> None:
        for cid in [k for k, v in self._mem_chunks.items() if v.get("doc_id") == doc_id]:
            self._mem_chunks.pop(cid, None)
            self._mem_dense.pop(cid, None)
            self._mem_sparse.pop(cid, None)

        if self.use_supabase and self.write_key:
            try:
                with httpx.Client(timeout=15.0) as client:
                    resp = client.delete(
                        f"{self.supabase_url}/rest/v1/{self.parent_table}",
                        params={"doc_id": f"eq.{doc_id}"},
                        headers=self._headers(self.write_key),
                    )
                    resp.raise_for_status()
            except Exception as exc:
                logger.warning("Supabase delete_by_doc(%s) failed: %s", doc_id, exc)

    def upsert_parents(self, parents: list[ChunkRecord]) -> int:
        if not parents:
            return 0
        if not (self.use_supabase and self.write_key):
            return len(parents)

        rows = [
            {
                "parent_id": p.parent_id,
                "doc_id": p.doc_id,
                "doc_title": p.doc_title,
                "doc_type": p.doc_type,
                "academic_year": p.academic_year,
                "section_hierarchy": p.section_hierarchy,
                "page_number": p.page_number,
                "content_type": p.content_type,
                "source_url": p.source_url,
                "content": p.text,
                "metadata": p.metadata or {},
            }
            for p in parents
        ]
        try:
            with httpx.Client(timeout=30.0) as client:
                for start in range(0, len(rows), 50):
                    resp = client.post(
                        f"{self.supabase_url}/rest/v1/{self.parent_table}",
                        params={"on_conflict": "parent_id"},
                        headers=self._headers(self.write_key, {"Prefer": "resolution=merge-duplicates"}),
                        json=rows[start : start + 50],
                    )
                    resp.raise_for_status()
        except Exception as exc:
            logger.warning(
                "Supabase upsert_parents failed (ensure SUPABASE_SERVICE_ROLE_KEY is set): %s", exc
            )
        return len(rows)

    def upsert_children(self, children: list[ChunkRecord]) -> int:
        if not children:
            return 0
        texts = [c.text for c in children]
        dense_vecs = self.dense_embedder.embed_documents(texts)

        # Always keep local in-memory mirror synced when running offline/fallback
        supa_rows: list[dict[str, Any]] = []
        for chunk, dvec in zip(children, dense_vecs):
            arr = np.asarray(dvec, dtype=np.float32)
            norm = float(np.linalg.norm(arr))
            if norm > 1e-8:
                arr = arr / norm

            s_idx, s_val = self.sparse_encoder.encode_document(chunk.text)
            self._mem_chunks[chunk.chunk_id] = chunk.to_dict()
            self._mem_dense[chunk.chunk_id] = arr
            self._mem_sparse[chunk.chunk_id] = dict(zip(s_idx, s_val))

            supa_rows.append(
                {
                    "chunk_id": chunk.chunk_id,
                    "parent_id": chunk.parent_id,
                    "doc_id": chunk.doc_id,
                    "doc_title": chunk.doc_title,
                    "doc_type": chunk.doc_type,
                    "academic_year": chunk.academic_year,
                    "section_hierarchy": chunk.section_hierarchy,
                    "page_number": chunk.page_number,
                    "content_type": chunk.content_type,
                    "source_url": chunk.source_url,
                    "content": chunk.text,
                    "search_text": build_vietnamese_search_text(chunk.text),
                    "embedding": format_pgvector(arr.tolist(), target_dim=self.vector_dim),
                    "metadata": chunk.metadata or {},
                }
            )

        if self.use_supabase and self.write_key:
            try:
                with httpx.Client(timeout=30.0) as client:
                    for start in range(0, len(supa_rows), 40):
                        resp = client.post(
                            f"{self.supabase_url}/rest/v1/{self.child_table}",
                            params={"on_conflict": "chunk_id"},
                            headers=self._headers(self.write_key, {"Prefer": "resolution=merge-duplicates"}),
                            json=supa_rows[start : start + 40],
                        )
                        resp.raise_for_status()
                self._supabase_has_rows = True
            except Exception as exc:
                logger.warning(
                    "Supabase upsert_children failed (ensure SUPABASE_SERVICE_ROLE_KEY is set): %s",
                    exc,
                )
        return len(children)

    def _row_to_retrieved(self, row: dict[str, Any], channel: str) -> RetrievedChunk:
        parent_id = str(row.get("parent_id", ""))
        parent_text = str(row.get("parent_text") or "")
        if not parent_text:
            parent_doc = self.parent_store.get(parent_id) or {}
            parent_text = str(parent_doc.get("text") or row.get("content") or row.get("text", ""))
        return RetrievedChunk(
            chunk_id=str(row.get("chunk_id", "")),
            parent_id=parent_id,
            text=str(row.get("content") or row.get("text", "")),
            parent_text=parent_text,
            doc_id=str(row.get("doc_id", "")),
            doc_title=str(row.get("doc_title", "")),
            doc_type=str(row.get("doc_type", "")),
            academic_year=str(row.get("academic_year", "2025-2026")),
            section_hierarchy=str(row.get("section_hierarchy", "")),
            page_number=int(row.get("page_number", 1)),
            content_type=str(row.get("content_type", "text")),
            source_url=str(row.get("source_url", "")),
            score=round(float(row.get("score", 0.0)), 6),
            source_channel=channel,
        )

    @staticmethod
    def _filter_params(filters: dict[str, Any] | None) -> dict[str, Any]:
        if not filters:
            return {"filter_doc_type": None, "filter_academic_year": None, "filter_doc_id": None}
        return {
            "filter_doc_type": filters.get("doc_type") if isinstance(filters.get("doc_type"), str) else None,
            "filter_academic_year": filters.get("academic_year") if isinstance(filters.get("academic_year"), str) else None,
            "filter_doc_id": filters.get("doc_id") if isinstance(filters.get("doc_id"), str) else None,
        }

    def _mem_matches_filters(self, payload: dict[str, Any], filters: dict[str, Any] | None) -> bool:
        if not filters:
            return True
        for key in ("doc_type", "academic_year", "doc_id", "content_type"):
            val = filters.get(key)
            if not val:
                continue
            if isinstance(val, list):
                if payload.get(key) not in val:
                    return False
            elif str(payload.get(key)) != str(val):
                return False
        return True

    def _rpc(self, fn_name: str, payload: dict[str, Any]) -> list[dict[str, Any]]:
        resp = self._http.post(
            f"{self.supabase_url}/rest/v1/rpc/{fn_name}",
            headers=self._headers(self.read_key),
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()
        return data if isinstance(data, list) else []

    def search_dense(
        self, query: str, top_k: int = 10, filters: dict[str, Any] | None = None
    ) -> list[RetrievedChunk]:
        qvec = self.dense_embedder.embed_query(query)
        if self.use_supabase and self._supabase_has_rows:
            try:
                rows = self._rpc(
                    "match_ptit_chunks_dense",
                    {
                        "query_embedding": format_pgvector(qvec, target_dim=self.vector_dim),
                        "match_count": top_k,
                        **self._filter_params(filters),
                    },
                )
                return [self._row_to_retrieved(r, "dense") for r in rows]
            except Exception as exc:
                logger.warning("Supabase dense RPC failed (%s); falling back to local mirror.", exc)

        # In-memory cosine search fallback
        q_arr = np.asarray(qvec, dtype=np.float32)
        norm = float(np.linalg.norm(q_arr))
        if norm > 1e-8:
            q_arr = q_arr / norm

        scored: list[tuple[float, dict[str, Any]]] = []
        for cid, payload in self._mem_chunks.items():
            if not self._mem_matches_filters(payload, filters):
                continue
            dvec = self._mem_dense.get(cid)
            if dvec is None or dvec.shape != q_arr.shape:
                continue
            sim = float(np.dot(q_arr, dvec))
            scored.append((sim, payload))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [
            self._row_to_retrieved({**p, "score": s}, "dense")
            for s, p in scored[:top_k]
        ]

    def search_sparse(
        self, query: str, top_k: int = 10, filters: dict[str, Any] | None = None
    ) -> list[RetrievedChunk]:
        if self.use_supabase and self._supabase_has_rows:
            tsq = build_pg_tsquery(query)
            if tsq:
                try:
                    rows = self._rpc(
                        "search_ptit_chunks_fts",
                        {
                            "query_tsquery": tsq,
                            "match_count": top_k,
                            **self._filter_params(filters),
                        },
                    )
                    return [self._row_to_retrieved(r, "sparse") for r in rows]
                except Exception as exc:
                    logger.warning("Supabase FTS RPC failed (%s); falling back to local BM25.", exc)

        # In-memory BM25 sparse dot-product fallback
        q_idx, q_val = self.sparse_encoder.encode_query(query)
        q_map = dict(zip(q_idx, q_val))
        scored: list[tuple[float, dict[str, Any]]] = []
        for cid, payload in self._mem_chunks.items():
            if not self._mem_matches_filters(payload, filters):
                continue
            d_map = self._mem_sparse.get(cid, {})
            dot = sum(w * d_map[k] for k, w in q_map.items() if k in d_map)
            if dot > 0:
                scored.append((dot, payload))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [
            self._row_to_retrieved({**p, "score": s}, "sparse")
            for s, p in scored[:top_k]
        ]

    def search_hybrid(
        self, query: str, top_k: int = 12, filters: dict[str, Any] | None = None
    ) -> list[RetrievedChunk]:
        """Execute Native PostgreSQL Hybrid Search (pgvector HNSW + GIN FTS + RRF) in 1 RPC call."""
        if self.use_supabase and self._supabase_has_rows:
            try:
                qvec = self.dense_embedder.embed_query(query)
                tsq = build_pg_tsquery(query)
                rows = self._rpc(
                    "hybrid_search_ptit_chunks",
                    {
                        "query_tsquery": tsq,
                        "query_embedding": format_pgvector(qvec, target_dim=self.vector_dim),
                        "match_count": top_k,
                        "full_text_weight": 1.15,
                        "semantic_weight": 1.0,
                        "rrf_k": 60,
                        **self._filter_params(filters),
                    },
                )
                return [self._row_to_retrieved(r, "hybrid") for r in rows]
            except Exception as exc:
                logger.warning("Supabase hybrid RPC failed (%s); falling back to local RRF.", exc)

        # Local RRF fallback (identical scoring math to Postgres RPC!)
        fetch_k = max(top_k * 2, 16)
        dense_hits = self.search_dense(query, top_k=fetch_k, filters=filters)
        sparse_hits = self.search_sparse(query, top_k=fetch_k, filters=filters)

        rrf_k = 60.0
        scores: dict[str, float] = {}
        best_item: dict[str, RetrievedChunk] = {}

        for rank, hit in enumerate(dense_hits, start=1):
            key = hit.parent_id or hit.chunk_id
            scores[key] = scores.get(key, 0.0) + 1.0 / (rrf_k + rank)
            if key not in best_item:
                best_item[key] = hit

        for rank, hit in enumerate(sparse_hits, start=1):
            key = hit.parent_id or hit.chunk_id
            scores[key] = scores.get(key, 0.0) + 1.15 / (rrf_k + rank)
            if key not in best_item:
                best_item[key] = hit

        ranked_keys = sorted(scores.keys(), key=lambda k: scores[k], reverse=True)[:top_k]
        results: list[RetrievedChunk] = []
        for k in ranked_keys:
            item = best_item[k]
            item.score = round(scores[k], 6)
            item.source_channel = "hybrid"
            results.append(item)
        return results


# Backward-compatible alias used across workflow/pipeline/eval
HybridVectorStore = SupabaseVectorStore
