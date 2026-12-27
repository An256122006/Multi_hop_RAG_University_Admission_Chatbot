"""Pluggable Dense Embeddings & Vietnamese-aware BM25 Sparse Encoder for Hybrid Search."""

from __future__ import annotations

import hashlib
import logging
import math
import re
import unicodedata
from collections import Counter
from typing import Sequence

import numpy as np

logger = logging.getLogger(__name__)

TOKEN_RE = re.compile(r"[a-zA-Z0-9À-ỹ_]+(?:\.[0-9]+)?", re.UNICODE)
SPARSE_BUCKETS = 65536


def strip_vietnamese_accents(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def tokenize_vietnamese(text: str) -> list[str]:
    """Extract lowercase tokens + accent-folded mirrors + key bigrams (exact codes like BAS1157, 7480201)."""
    lower = text.lower()
    raw_tokens = TOKEN_RE.findall(lower)
    tokens: list[str] = []
    for tok in raw_tokens:
        if len(tok) == 1 and not tok.isdigit():
            continue
        tokens.append(tok)
        folded = strip_vietnamese_accents(tok)
        if folded != tok:
            tokens.append(folded)
    # Add short bigrams for multi-word Vietnamese terms (e.g. "hoc_phi", "tin_chi", "ielts_6.5")
    for i in range(len(raw_tokens) - 1):
        bg = f"{strip_vietnamese_accents(raw_tokens[i])}_{strip_vietnamese_accents(raw_tokens[i + 1])}"
        tokens.append(bg)
    return tokens


class BM25SparseEncoder:
    """Lightweight deterministic BM25 sparse vector encoder for local hybrid fallback & CLO1 benchmarks."""

    def __init__(self, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.avg_dl = 120.0
        self.idf_cache: dict[int, float] = {}

    @staticmethod
    def _term_hash(term: str) -> int:
        digest = hashlib.blake2b(term.encode("utf-8"), digest_size=4).digest()
        return int.from_bytes(digest, "little") % SPARSE_BUCKETS

    def fit(self, corpus: Sequence[str]) -> None:
        if not corpus:
            return
        df: Counter[int] = Counter()
        total_len = 0
        n_docs = len(corpus)
        for doc in corpus:
            toks = tokenize_vietnamese(doc)
            total_len += len(toks)
            for idx in set(self._term_hash(t) for t in toks):
                df[idx] += 1
        self.avg_dl = max(1.0, total_len / n_docs)
        self.idf_cache = {
            idx: math.log((n_docs - freq + 0.5) / (freq + 0.5) + 1.0)
            for idx, freq in df.items()
        }

    def encode_document(self, text: str) -> tuple[list[int], list[float]]:
        toks = tokenize_vietnamese(text)
        if not toks:
            return [0], [0.0]
        dl = len(toks)
        tf: Counter[int] = Counter(self._term_hash(t) for t in toks)
        indices: list[int] = []
        values: list[float] = []
        for idx, freq in sorted(tf.items()):
            idf = self.idf_cache.get(idx, 1.5)
            score = idf * (freq * (self.k1 + 1.0)) / (
                freq + self.k1 * (1.0 - self.b + self.b * (dl / self.avg_dl))
            )
            indices.append(idx)
            values.append(float(round(score, 5)))
        return indices, values

    def encode_query(self, query: str) -> tuple[list[int], list[float]]:
        toks = tokenize_vietnamese(query)
        if not toks:
            return [0], [0.0]
        tf: Counter[int] = Counter(self._term_hash(t) for t in toks)
        indices: list[int] = []
        values: list[float] = []
        for idx, freq in sorted(tf.items()):
            idf = self.idf_cache.get(idx, 1.5)
            # Boost exact numeric/code patterns naturally via higher IDF
            values.append(float(round(idf * (1.0 + math.log(freq)), 5)))
            indices.append(idx)
        return indices, values


class DenseEmbedder:
    """Unified Dense Embedder supporting FastEmbed (ONNX), OpenAI, SentenceTransformers, and Hash fallback."""

    def __init__(
        self,
        provider: str = "fastembed",
        model_name: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        api_key: str = "",
        base_url: str | None = None,
    ) -> None:
        self.provider = provider.lower()
        self.model_name = model_name
        self.api_key = api_key
        self.base_url = base_url
        self._model = None
        self._dim = 384

        if self.provider == "fastembed":
            try:
                from fastembed import TextEmbedding

                self._model = TextEmbedding(model_name=self.model_name)
                sample = next(iter(self._model.embed(["ptit"])))
                self._dim = int(len(sample))
                logger.info("Loaded FastEmbed model %s (dim=%d)", self.model_name, self._dim)
            except Exception as exc:
                logger.warning("FastEmbed init failed (%s); falling back to hash_fallback.", exc)
                self.provider = "hash_fallback"
                self._dim = 384
        elif self.provider == "sentence_transformers":
            try:
                from sentence_transformers import SentenceTransformer

                self._model = SentenceTransformer(self.model_name)
                self._dim = int(self._model.get_sentence_embedding_dimension())
                logger.info("Loaded SentenceTransformer %s (dim=%d)", self.model_name, self._dim)
            except Exception as exc:
                logger.warning("SentenceTransformer init failed (%s); using hash_fallback.", exc)
                self.provider = "hash_fallback"
                self._dim = 384
        elif self.provider == "openai":
            if not self.api_key:
                logger.warning("OPENAI_API_KEY missing for embeddings; using hash_fallback.")
                self.provider = "hash_fallback"
                self._dim = 384
            else:
                from openai import OpenAI

                self._model = OpenAI(api_key=self.api_key, base_url=self.base_url or None)
                self._dim = 1536 if "3-small" in self.model_name else 3072
        else:
            self.provider = "hash_fallback"
            self._dim = 384

    @property
    def dimension(self) -> int:
        return self._dim

    def _hash_embed(self, text: str) -> list[float]:
        """Deterministic L2-normalized dense projection of Vietnamese unigrams/bigrams & char 3-grams."""
        vec = np.zeros(self._dim, dtype=np.float32)
        toks = tokenize_vietnamese(text)
        folded = strip_vietnamese_accents(text.lower())
        char_grams = [folded[i : i + 3] for i in range(max(0, len(folded) - 2)) if folded[i : i + 3].strip()]

        for tok in toks:
            h = hashlib.md5(tok.encode("utf-8")).digest()
            idx = int.from_bytes(h[:4], "little") % self._dim
            sign = 1.0 if (h[4] & 1) == 0 else -1.0
            vec[idx] += sign * 2.0
        for cg in char_grams:
            h = hashlib.md5(cg.encode("utf-8")).digest()
            idx = int.from_bytes(h[:4], "little") % self._dim
            sign = 1.0 if (h[4] & 1) == 0 else -1.0
            vec[idx] += sign * 0.4

        norm = float(np.linalg.norm(vec))
        if norm > 1e-8:
            vec /= norm
        return vec.tolist()

    def _maybe_word_segment(self, text: str) -> str:
        """Apply Vietnamese word segmentation when evaluating PhoBERT-based encoders."""
        if "phobert" in self.model_name.lower() or "vietnamese-bi-encoder" in self.model_name.lower():
            try:
                from pyvi import ViTokenizer

                return ViTokenizer.tokenize(text)
            except ImportError:
                return text
        return text

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        if self.provider == "fastembed" and self._model is not None:
            prefixed = [
                f"passage: {t}" if "e5" in self.model_name.lower() else t
                for t in texts
            ]
            return [v.tolist() for v in self._model.embed(prefixed)]
        if self.provider == "sentence_transformers" and self._model is not None:
            prepped = [self._maybe_word_segment(t) for t in texts]
            arr = self._model.encode(prepped, normalize_embeddings=True, show_progress_bar=False)
            return [row.tolist() for row in arr]
        if self.provider == "openai" and self._model is not None:
            resp = self._model.embeddings.create(model=self.model_name, input=list(texts))
            return [d.embedding for d in resp.data]
        return [self._hash_embed(t) for t in texts]

    def embed_query(self, query: str) -> list[float]:
        if self.provider == "fastembed" and self._model is not None:
            q = f"query: {query}" if "e5" in self.model_name.lower() else query
            return next(iter(self._model.embed([q]))).tolist()
        if self.provider == "sentence_transformers" and self._model is not None:
            q = self._maybe_word_segment(query)
            arr = self._model.encode([q], normalize_embeddings=True, show_progress_bar=False)
            return arr[0].tolist()
        if self.provider == "openai" and self._model is not None:
            resp = self._model.embeddings.create(model=self.model_name, input=[query])
            return resp.data[0].embedding
        return self._hash_embed(query)
