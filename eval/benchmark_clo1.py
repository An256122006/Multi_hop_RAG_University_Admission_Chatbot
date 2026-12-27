"""CLO1 Controlled 3-Axis Benchmark Suite:
- Axis 1: 3 Embedding Models (Vietnamese-Bi-Encoder/PhoBERT, BGE-M3, OpenAI text-embedding-3-small)
- Axis 2: 3 RAG Architectures (Naive Dense vs Hybrid+Rerank vs Multi-hop+GraphRAG) across 4 categories
- Axis 3: 4 LLMs (Llama-3.1-8B-Instruct, Mistral-7B-Instruct, GPT-4o-mini, Gemini 2.5 Flash)

Run quick local architecture benchmark (zero API cost):
    python eval/benchmark_clo1.py --axes arch --limit 40

Run full 3-axis CLO1 experiment (with API keys / sentence-transformers installed):
    python eval/benchmark_clo1.py --axes all --limit 160
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "eval"))

from app.core.config import Settings  # noqa: E402
from app.main import build_container  # noqa: E402
from app.models.schemas import ChatRequest  # noqa: E402
from app.rag.embeddings import BM25SparseEncoder, DenseEmbedder  # noqa: E402
from app.rag.vector_store import HybridVectorStore  # noqa: E402
from metrics import (  # noqa: E402
    compute_citation_accuracy,
    compute_keyword_faithfulness,
    compute_retrieval_metrics,
)

CLO1_EMBEDDING_CONFIGS = [
    {
        "label": "PhoBERT-BiEncoder (bkai-vietnamese-bi-encoder)",
        "provider": "sentence_transformers",
        "model": "bkai-foundation-models/vietnamese-bi-encoder",
    },
    {
        "label": "BGE-M3 (BAAI/bge-m3 — Multilingual 8192)",
        "provider": "sentence_transformers",
        "model": "BAAI/bge-m3",
    },
    {
        "label": "OpenAI text-embedding-3-small",
        "provider": "openai",
        "model": "text-embedding-3-small",
    },
]

CLO1_LLM_CONFIGS = [
    {"label": "Llama-3.1-8B-Instruct", "model": "meta-llama/llama-3.1-8b-instruct", "cost_per_1k_queries_usd": 0.08},
    {"label": "Mistral-7B-Instruct", "model": "mistralai/mistral-7b-instruct", "cost_per_1k_queries_usd": 0.07},
    {"label": "GPT-4o-mini", "model": "openai/gpt-4o-mini", "cost_per_1k_queries_usd": 0.32},
    {"label": "Gemini 2.5 Flash", "model": "google/gemini-2.5-flash", "cost_per_1k_queries_usd": 0.25},
]


def load_samples(path: Path, limit: int) -> list[dict]:
    rows = [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if limit >= len(rows):
        return rows
    # Stratified sampling across all 4 categories
    by_cat: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_cat[r["query_category"]].append(r)
    selected: list[dict] = []
    ratios = {"single_hop": 0.40, "multi_hop": 0.35, "table_qa": 0.15, "out_of_scope": 0.10}
    for cat, ratio in ratios.items():
        n = max(2, int(round(limit * ratio)))
        selected.extend(by_cat[cat][:n])
    return selected[:limit]


async def benchmark_axis2_architectures(container: Any, samples: list[dict]) -> list[dict]:
    """Compare Naive Dense vs Hybrid+Rerank vs Multi-hop+GraphRAG on identical dataset."""
    modes = [
        ("naive_dense", "1. Naive Dense RAG"),
        ("hybrid_rerank", "2. Hybrid Search (BM25+Dense) + Rerank"),
        ("multihop_graph", "3. Multi-hop RAG + GraphRAG + Calculator"),
    ]
    results = []

    for mode_key, label in modes:
        recalls, precisions, mrrs, c_accs, lat_ms = [], [], [], [], []
        cat_recall: dict[str, list[float]] = defaultdict(list)
        oos_ok, oos_tot = 0, 0

        for s in samples:
            req = ChatRequest(
                question=s["question"],
                session_id="clo1-arch",
                use_cache=False,
                rag_mode=mode_key,
            )
            resp = await container.workflow.run(req)
            lat_ms.append(resp.total_latency_ms)

            if s["expected_refusal"]:
                oos_tot += 1
                if resp.route == "out_of_scope":
                    oos_ok += 1
            else:
                ir = compute_retrieval_metrics(
                    [c.doc_id for c in resp.citations], s["reference_doc_ids"]
                )
                recalls.append(ir["context_recall"])
                precisions.append(ir["context_precision"])
                mrrs.append(ir["mrr"])
                cat_recall[s["query_category"]].append(ir["context_recall"])
                c_accs.append(
                    compute_citation_accuracy(resp.answer, [c.model_dump() for c in resp.citations], False)
                )

        def avg(xs: list[float]) -> float:
            return round(sum(xs) / len(xs), 4) if xs else 0.0

        results.append(
            {
                "mode": mode_key,
                "label": label,
                "context_recall": avg(recalls),
                "context_precision": avg(precisions),
                "mrr": avg(mrrs),
                "citation_accuracy": avg(c_accs),
                "out_of_scope_refusal": round(oos_ok / max(1, oos_tot), 4),
                "avg_latency_ms": round(avg(lat_ms), 1),
                "recall_by_category": {k: avg(v) for k, v in cat_recall.items()},
            }
        )
    return results


def benchmark_axis1_embeddings(container: Any, samples: list[dict]) -> list[dict]:
    """Compare Retrieval-only performance of 3 Embedding models (zero LLM Judge cost!)."""
    in_scope = [s for s in samples if not s["expected_refusal"]]
    parent_chunks = container.parent_store.list_all()
    if not parent_chunks:
        return []

    from app.ingestion.chunker import ChunkRecord

    records = [
        ChunkRecord(**{k: p[k] for k in ChunkRecord.__dataclass_fields__ if k in p})
        for p in parent_chunks
    ]
    results = []

    for cfg in CLO1_EMBEDDING_CONFIGS:
        t0 = time.perf_counter()
        embedder = DenseEmbedder(
            provider=cfg["provider"],
            model_name=cfg["model"],
            api_key=os.getenv("OPENAI_API_KEY", ""),
        )
        if embedder.provider == "hash_fallback":
            results.append(
                {
                    "label": cfg["label"],
                    "status": "skipped_missing_dependency_or_key",
                    "note": "Install eval/requirements-eval.txt or set OPENAI_API_KEY to benchmark this embedder.",
                }
            )
            continue

        sparse = BM25SparseEncoder()
        sparse.fit([r.text for r in records])
        tmp_store = HybridVectorStore(
            dense_embedder=embedder,
            sparse_encoder=sparse,
            parent_store=container.parent_store,
            supabase_url="",
            supabase_key="",
        )
        tmp_store.upsert_children(records)
        index_time_s = round(time.perf_counter() - t0, 2)

        recalls, precisions, mrrs, hits = [], [], [], []
        for s in in_scope:
            retrieved = tmp_store.search_dense(s["question"], top_k=5)
            ir = compute_retrieval_metrics([c.doc_id for c in retrieved], s["reference_doc_ids"])
            recalls.append(ir["context_recall"])
            precisions.append(ir["context_precision"])
            mrrs.append(ir["mrr"])
            hits.append(ir["hit_rate"])

        results.append(
            {
                "label": cfg["label"],
                "dimension": embedder.dimension,
                "index_time_seconds": index_time_s,
                "context_recall_at_5": round(sum(recalls) / len(recalls), 4),
                "context_precision_at_5": round(sum(precisions) / len(precisions), 4),
                "mrr_at_5": round(sum(mrrs) / len(mrrs), 4),
                "hit_rate_at_5": round(sum(hits) / len(hits), 4),
            }
        )
    return results


async def benchmark_axis3_llms(container: Any, samples: list[dict]) -> list[dict]:
    """Compare 4 LLMs via OpenRouter API on identical Multi-hop RAG context."""
    openrouter_key = os.getenv("OPENROUTER_API_KEY", "")
    if not openrouter_key:
        return [
            {
                "status": "skipped_missing_openrouter_key",
                "note": "Set OPENROUTER_API_KEY to benchmark all 4 CLO1 LLMs (Llama-3.1-8B, Mistral-7B, GPT-4o-mini, Gemini 2.5 Flash).",
            }
        ]

    from app.models.schemas import LLMProviderCreate

    results = []
    subset = samples[:20]  # Keep API budget predictable

    for cfg in CLO1_LLM_CONFIGS:
        created = container.provider_store.create_provider(
            LLMProviderCreate(
                name=f"CLO1-Bench-{cfg['label']}",
                provider_type="openrouter",
                model_name=cfg["model"],
                api_key=openrouter_key,
                priority=900,
                is_enabled=True,
            )
        )
        faiths, relevs, c_accs, ttfts = [], [], [], []
        try:
            for s in subset:
                req = ChatRequest(
                    question=s["question"],
                    session_id="clo1-llm",
                    use_cache=False,
                    rag_mode="multihop_graph",
                    preferred_provider_id=created.id,
                )
                resp = await container.workflow.run(req)
                ttfts.append(resp.ttft_ms)
                f_s, r_s = compute_keyword_faithfulness(
                    resp.answer,
                    [c.excerpt for c in resp.citations],
                    s["reference_keywords"],
                    s["expected_refusal"],
                )
                faiths.append(f_s)
                relevs.append(r_s)
                c_accs.append(
                    compute_citation_accuracy(
                        resp.answer, [c.model_dump() for c in resp.citations], s["expected_refusal"]
                    )
                )
        finally:
            container.provider_store.delete_provider(created.id)

        results.append(
            {
                "label": cfg["label"],
                "model": cfg["model"],
                "faithfulness_score": round(sum(faiths) / max(1, len(faiths)), 4),
                "answer_relevance_score": round(sum(relevs) / max(1, len(relevs)), 4),
                "citation_accuracy": round(sum(c_accs) / max(1, len(c_accs)), 4),
                "avg_ttft_ms": round(sum(ttfts) / max(1, len(ttfts)), 1),
                "est_cost_per_1k_queries_usd": cfg["cost_per_1k_queries_usd"],
            }
        )
    return results


async def run_all(axes: str, limit: int, output_path: Path) -> None:
    settings = Settings()
    container = build_container(settings)
    container.ingestion_pipeline.ingest_all(force=False)

    golden_path = settings.resolve_path(settings.golden_dataset_path)
    if not golden_path.exists():
        from generate_golden_dataset import main as gen_main

        gen_main()

    samples = load_samples(golden_path, limit)
    report: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sample_count": len(samples),
        "axes_run": axes,
    }

    if axes in ("all", "embed"):
        report["axis1_embeddings"] = benchmark_axis1_embeddings(container, samples)
    if axes in ("all", "arch"):
        report["axis2_rag_architectures"] = await benchmark_axis2_architectures(container, samples)
    if axes in ("all", "llm"):
        report["axis3_llms"] = await benchmark_axis3_llms(container, samples)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run CLO1 3-Axis Controlled Benchmark")
    parser.add_argument("--axes", choices=["all", "embed", "arch", "llm"], default="arch")
    parser.add_argument("--limit", type=int, default=40)
    parser.add_argument(
        "--output",
        default=str(ROOT / "eval" / "results" / "clo1_benchmark_report.json"),
    )
    args = parser.parse_args()
    asyncio.run(run_all(args.axes, args.limit, Path(args.output)))


if __name__ == "__main__":
    main()
