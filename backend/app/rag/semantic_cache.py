"""Lightweight TTL + Semantic Similarity Cache for popular PTIT FAQ queries."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import numpy as np

from app.rag.embeddings import DenseEmbedder, strip_vietnamese_accents


@dataclass
class CacheEntry:
    normalized_query: str
    embedding: np.ndarray
    payload: dict[str, Any]
    expires_at: float


class SemanticCache:
    """In-memory semantic cache with exact + high-cosine-similarity lookup."""

    def __init__(
        self,
        embedder: DenseEmbedder,
        ttl_seconds: int = 3600,
        similarity_threshold: float = 0.94,
        max_entries: int = 512,
    ) -> None:
        self.embedder = embedder
        self.ttl_seconds = ttl_seconds
        self.similarity_threshold = similarity_threshold
        self.max_entries = max_entries
        self._entries: list[CacheEntry] = []

    @staticmethod
    def _normalize(query: str) -> str:
        return " ".join(strip_vietnamese_accents(query.lower().strip()).split())

    def _evict_expired(self) -> None:
        now = time.time()
        self._entries = [e for e in self._entries if e.expires_at > now]

    def get(self, query: str, rag_mode: str = "multihop_graph") -> dict[str, Any] | None:
        self._evict_expired()
        if not self._entries:
            return None
        key = f"{rag_mode}::{self._normalize(query)}"

        # Fast exact normalized match
        for e in self._entries:
            if e.normalized_query == key:
                return dict(e.payload)

        # Semantic cosine match
        q_vec = np.asarray(self.embedder.embed_query(query), dtype=np.float32)
        q_norm = float(np.linalg.norm(q_vec))
        if q_norm < 1e-8:
            return None
        q_vec = q_vec / q_norm

        best_score = 0.0
        best_entry: CacheEntry | None = None
        for e in self._entries:
            if not e.normalized_query.startswith(f"{rag_mode}::"):
                continue
            if e.embedding.shape != q_vec.shape:
                continue
            sim = float(np.dot(q_vec, e.embedding))
            if sim > best_score:
                best_score = sim
                best_entry = e

        if best_entry is not None and best_score >= self.similarity_threshold:
            return dict(best_entry.payload)
        return None

    def set(self, query: str, payload: dict[str, Any], rag_mode: str = "multihop_graph") -> None:
        self._evict_expired()
        key = f"{rag_mode}::{self._normalize(query)}"
        vec = np.asarray(self.embedder.embed_query(query), dtype=np.float32)
        norm = float(np.linalg.norm(vec))
        if norm > 1e-8:
            vec = vec / norm

        # Replace existing key if present
        self._entries = [e for e in self._entries if e.normalized_query != key]
        if len(self._entries) >= self.max_entries:
            self._entries.pop(0)

        self._entries.append(
            CacheEntry(
                normalized_query=key,
                embedding=vec,
                payload=dict(payload),
                expires_at=time.time() + self.ttl_seconds,
            )
        )

    def clear(self) -> None:
        self._entries.clear()
