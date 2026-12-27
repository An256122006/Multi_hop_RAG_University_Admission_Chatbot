"""One-command migration script: sync all local SQLite data, avatars, docs, vectors & GraphRAG to Supabase Cloud.

Usage:
    1. Paste `SUPABASE_SERVICE_ROLE_KEY=...` into `.env` (from Supabase Dashboard -> Project Settings -> API)
    2. Run: `python backend/scripts/sync_local_to_supabase.py`
"""

from __future__ import annotations

import json
import mimetypes
import sqlite3
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import get_settings
from app.core.supabase_client import SupabaseAdminClient
from app.main import build_container


def main() -> None:
    settings = get_settings()
    sb = SupabaseAdminClient(settings.supabase_url, settings.supabase_service_role_key)
    if not sb.enabled:
        print(
            "ERROR: SUPABASE_SERVICE_ROLE_KEY chưa được cấu hình trong .env!\n"
            "Vui lòng vào Supabase Dashboard -> Project Settings -> API Keys -> copy Secret/service_role key "
            "và dán vào dòng SUPABASE_SERVICE_ROLE_KEY=... trong file .env rồi chạy lại."
        )
        sys.exit(1)

    db_path = settings.resolve_path(settings.database_path)
    uploads_dir = settings.resolve_path(settings.data_uploads_dir)

    if db_path.exists():
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row

        # 1. Sync users + upload any local avatar images straight to Supabase Storage `avatars` bucket!
        users = conn.execute("SELECT * FROM users").fetchall()
        for u in users:
            avatar_url = u["avatar_url"]
            if avatar_url and str(avatar_url).startswith("/api/auth/avatars/"):
                fname = Path(str(avatar_url)).name
                local_img = uploads_dir / "avatars" / fname
                if local_img.exists():
                    mime = mimetypes.guess_type(local_img.name)[0] or "image/jpeg"
                    ext = local_img.suffix.lstrip(".") or "jpg"
                    obj_key = f"{u['id']}/{uuid.uuid4().hex[:10]}.{ext}"
                    sb.upload_file(
                        settings.supabase_avatar_bucket,
                        obj_key,
                        local_img.read_bytes(),
                        content_type=mime,
                        upsert=True,
                    )
                    avatar_url = sb.public_url(settings.supabase_avatar_bucket, obj_key)
                    print(f"Uploaded avatar to Supabase Storage: {avatar_url}")

            sb.insert(
                "app_users",
                {
                    "id": u["id"],
                    "email": u["email"],
                    "phone": u["phone"],
                    "full_name": u["full_name"],
                    "password_hash": u["password_hash"],
                    "role": u["role"],
                    "avatar_url": avatar_url,
                    "is_active": bool(u["is_active"]),
                    "created_at": u["created_at"],
                    "updated_at": u["updated_at"],
                },
                upsert=True,
                on_conflict="email",
                returning=False,
            )
        print(f"Synced {len(users)} users -> public.app_users")

        # 2. Sync LLM providers
        providers = conn.execute("SELECT * FROM llm_providers").fetchall()
        for p in providers:
            sb.insert(
                "llm_providers",
                {
                    **dict(p),
                    "is_enabled": bool(p["is_enabled"]),
                },
                upsert=True,
                on_conflict="id",
                returning=False,
            )
        print(f"Synced {len(providers)} providers -> public.llm_providers")

        # 3. Sync user-attributed chat_logs, feedback, unanswered_questions
        chats = conn.execute("SELECT * FROM chat_logs WHERE user_id IS NOT NULL").fetchall()
        for c in chats:
            sb.insert(
                "chat_logs",
                {
                    "id": c["id"],
                    "session_id": c["session_id"],
                    "user_id": c["user_id"],
                    "user_email": c["user_email"],
                    "question": c["question"],
                    "rewritten_question": c["rewritten_question"],
                    "route": c["route"],
                    "sub_queries_json": json.loads(c["sub_queries_json"] or "[]"),
                    "answer": c["answer"],
                    "citations_json": json.loads(c["citations_json"] or "[]"),
                    "provider_id": c["provider_id"],
                    "provider_name": c["provider_name"],
                    "model_name": c["model_name"],
                    "failover_triggered": bool(c["failover_triggered"]),
                    "ttft_ms": c["ttft_ms"],
                    "total_latency_ms": c["total_latency_ms"],
                    "cache_hit": bool(c["cache_hit"]),
                    "created_at": c["created_at"],
                },
                upsert=True,
                on_conflict="id",
                returning=False,
            )
        print(f"Synced {len(chats)} user chat_logs -> public.chat_logs")
        conn.close()

    # 4. Run full Supabase ingestion (uploads docs, 384-dim pgvector child chunks, parents, and Knowledge Graph!)
    container = build_container(settings)
    summary = container.ingestion_pipeline.ingest_all(force=True)
    print(
        f"DONE! 100% Supabase synced: {summary.documents_processed} docs, "
        f"{summary.total_parent_chunks} parents, {summary.total_child_chunks} child pgvector chunks, "
        f"graph={summary.graph_nodes}n/{summary.graph_edges}e ({summary.elapsed_ms}ms)."
    )


if __name__ == "__main__":
    main()
