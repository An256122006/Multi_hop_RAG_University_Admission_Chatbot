"""One-command CLI to ingest all PTIT 2025-2026 documents into Supabase pgvector + FTS.

Usage:
    # Ensure SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are set in .env
    python backend/scripts/seed_supabase.py --force
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import Settings  # noqa: E402
from app.main import build_container  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed PTIT Knowledge Base into Supabase pgvector")
    parser.add_argument("--force", action="store_true", help="Clear and re-index all documents")
    args = parser.parse_args()

    settings = Settings()
    if not settings.supabase_url or not settings.supabase_service_role_key:
        print(
            "ERROR: Please set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in .env "
            "(Supabase Dashboard -> Project Settings -> API -> secret / service_role key)."
        )
        sys.exit(1)

    container = build_container(settings)
    summary = container.ingestion_pipeline.ingest_all(force=args.force)
    print("Supabase pgvector ingestion complete:")
    print(summary.model_dump_json(indent=2))

    # Smoke-test live Hybrid Search RPC
    hits = container.vector_store.search_hybrid(
        "Học phí ngành Công nghệ thông tin 7480201 và miễn tiếng Anh IELTS 6.5", top_k=3
    )
    print(f"\nLive Supabase Hybrid RPC returned {len(hits)} hits:")
    for h in hits:
        print(f"  - [{h.doc_id} Tr.{h.page_number}] {h.section_hierarchy} (rrf={h.score})")


if __name__ == "__main__":
    main()
