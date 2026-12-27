"""2-Tier Automated RAG Evaluation Gate for GitHub Actions CI/CD (CLO2).

- Tier 1 (`tier1_pr`): Fast stratified 24-sample gate on every Pull Request (~seconds).
- Tier 2 (`tier2_full`): Full 160-sample Golden Dataset gate before release / merge to main.

Fails with exit code 1 if KPI thresholds regress below committed SLA!
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "eval"))

from app.core.config import Settings  # noqa: E402
from app.main import build_container  # noqa: E402
from app.models.schemas import ChatRequest  # noqa: E402
from metrics import (  # noqa: E402
    compute_citation_accuracy,
    compute_keyword_faithfulness,
    compute_retrieval_metrics,
    maybe_run_ragas,
)

TIER1_QUOTAS = {
    "single_hop": 8,
    "multi_hop": 8,
    "table_qa": 4,
    "out_of_scope": 4,
}

KPI_THRESHOLDS = {
    "context_recall": 0.80,
    "context_precision": 0.80,
    "citation_accuracy": 0.95,
    "out_of_scope_refusal": 0.95,
    "faithfulness_proxy": 0.85,
    "avg_ttft_ms": 2500.0,
}


def load_golden(path: Path, tier: str) -> list[dict]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if tier == "tier2_full":
        return rows

    by_cat: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_cat[r["query_category"]].append(r)

    selected: list[dict] = []
    for cat, quota in TIER1_QUOTAS.items():
        selected.extend(by_cat[cat][:quota])
    return selected


async def run_gate(tier: str, output_path: Path, use_ragas: bool = False) -> int:
    # Always run evaluation gate in isolated offline mode (never write synthetic eval rows to prod Supabase)
    settings = Settings(
        supabase_url="",
        supabase_key="",
        supabase_service_role_key="",
        phoenix_enabled=False,
        embedding_provider="hash_fallback",
        reranker_provider="heuristic",
        database_path=str(output_path.parent / ".eval_gate.db"),
        data_processed_dir=str(output_path.parent / ".eval_processed"),
    )
    container = build_container(settings)
    container.ingestion_pipeline.ingest_all(force=False)

    golden_path = settings.resolve_path(settings.golden_dataset_path)
    if not golden_path.exists():
        from generate_golden_dataset import main as gen_main

        gen_main()

    samples = load_golden(golden_path, tier)
    records: list[dict] = []

    recalls, precisions, mrrs, citations_acc, faiths, relevs, ttfts = [], [], [], [], [], [], []
    oos_total, oos_correct = 0, 0
    per_cat: dict[str, list[float]] = defaultdict(list)

    for sample in samples:
        req = ChatRequest(
            question=sample["question"],
            session_id="eval-gate",
            use_cache=False,
            rag_mode="multihop_graph",
        )
        resp = await container.workflow.run(req)
        ttfts.append(resp.ttft_ms)

        retrieved_doc_ids = [c.doc_id for c in resp.citations]
        contexts = [c.excerpt for c in resp.citations]

        if sample["expected_refusal"]:
            oos_total += 1
            if resp.route == "out_of_scope":
                oos_correct += 1
            per_cat["out_of_scope"].append(1.0 if resp.route == "out_of_scope" else 0.0)
        else:
            ir = compute_retrieval_metrics(retrieved_doc_ids, sample["reference_doc_ids"])
            recalls.append(ir["context_recall"])
            precisions.append(ir["context_precision"])
            mrrs.append(ir["mrr"])
            c_acc = compute_citation_accuracy(
                resp.answer, [c.model_dump() for c in resp.citations], False
            )
            citations_acc.append(c_acc)
            calc_evidence = [json.dumps(c, ensure_ascii=False) for c in resp.calculations]
            f_score, r_score = compute_keyword_faithfulness(
                resp.answer, contexts + calc_evidence, sample["reference_keywords"], False
            )
            faiths.append(f_score)
            relevs.append(r_score)
            per_cat[sample["query_category"]].append(ir["context_recall"])

        records.append(
            {
                "id": sample["id"],
                "category": sample["query_category"],
                "question": sample["question"],
                "ground_truth_answer": sample["ground_truth_answer"],
                "answer": resp.answer,
                "contexts": contexts,
                "route": resp.route,
                "expected_refusal": sample["expected_refusal"],
                "ttft_ms": resp.ttft_ms,
            }
        )

    def avg(xs: list[float]) -> float:
        return round(sum(xs) / len(xs), 4) if xs else 0.0

    summary = {
        "tier": tier,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "sample_count": len(samples),
        "metrics": {
            "context_recall": avg(recalls),
            "context_precision": avg(precisions),
            "mrr": avg(mrrs),
            "citation_accuracy": avg(citations_acc),
            "out_of_scope_refusal": round(oos_correct / max(1, oos_total), 4),
            "faithfulness_proxy": avg(faiths),
            "answer_relevance_proxy": avg(relevs),
            "avg_ttft_ms": round(avg(ttfts), 1),
        },
        "per_category_recall": {k: avg(v) for k, v in per_cat.items()},
        "thresholds": KPI_THRESHOLDS,
    }

    if use_ragas:
        ragas_scores = maybe_run_ragas(records)
        if ragas_scores:
            summary["ragas"] = ragas_scores

    # Check KPI Gate Pass / Fail
    failures: list[str] = []
    m = summary["metrics"]
    for key in ("context_recall", "context_precision", "citation_accuracy", "out_of_scope_refusal", "faithfulness_proxy"):
        if m[key] < KPI_THRESHOLDS[key]:
            failures.append(f"{key}={m[key]} < threshold {KPI_THRESHOLDS[key]}")
    if m["avg_ttft_ms"] > KPI_THRESHOLDS["avg_ttft_ms"]:
        failures.append(f"avg_ttft_ms={m['avg_ttft_ms']} > threshold {KPI_THRESHOLDS['avg_ttft_ms']}")

    summary["passed"] = len(failures) == 0
    summary["failures"] = failures

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["passed"] else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Run 2-Tier RAG Evaluation Gate")
    parser.add_argument("--tier", choices=["tier1_pr", "tier2_full"], default="tier1_pr")
    parser.add_argument("--output", default=str(ROOT / "eval" / "results" / "ci_eval_report.json"))
    parser.add_argument("--use-ragas", action="store_true")
    args = parser.parse_args()

    code = asyncio.run(run_gate(args.tier, Path(args.output), args.use_ragas))
    sys.exit(code)


if __name__ == "__main__":
    main()
