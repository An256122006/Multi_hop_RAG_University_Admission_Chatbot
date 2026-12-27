"""Analytics, KPI Observability, Feedback Stats, Unanswered Queue & CLO1 Reports (Supabase-first)."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import AppContainer, get_container, require_admin
from app.models.schemas import UnansweredStatusUpdate

router = APIRouter(
    prefix="/api/admin/analytics",
    tags=["Admin — Analytics, Feedback & Unanswered"],
    dependencies=[Depends(require_admin)],
)


def _load_eval_reports(container: AppContainer) -> tuple[dict | None, dict | None]:
    results_dir = container.settings.resolve_path(container.settings.eval_results_dir)
    clo1_report = None
    eval_gate_report = None
    if (results_dir / "clo1_benchmark_report.json").exists():
        try:
            clo1_report = json.loads(
                (results_dir / "clo1_benchmark_report.json").read_text(encoding="utf-8")
            )
        except Exception:
            pass
    if (results_dir / "ci_eval_report.json").exists():
        try:
            eval_gate_report = json.loads(
                (results_dir / "ci_eval_report.json").read_text(encoding="utf-8")
            )
        except Exception:
            pass
    return clo1_report, eval_gate_report


@router.get("/overview")
async def get_analytics_overview(
    container: AppContainer = Depends(get_container),
) -> dict[str, object]:
    providers = container.provider_store.list_providers()
    healthy_providers = sum(1 for p in providers if p.is_enabled and p.status == "healthy")
    clo1_report, eval_gate_report = _load_eval_reports(container)

    providers_preview = [
        {
            "id": p.id,
            "name": p.name,
            "provider_type": p.provider_type,
            "model_name": p.model_name,
            "priority": p.priority,
            "status": p.status,
            "is_enabled": p.is_enabled,
        }
        for p in providers[:6]
    ]

    if container.sb.enabled:
        summary = container.sb.rpc("get_admin_analytics_summary") or {}
        top_unanswered = container.sb.select(
            "unanswered_questions",
            {
                "select": "id,question,reason,user_email,status,created_at",
                "order": "status.desc,id.desc",
                "limit": "6",
            },
        )
        recent_docs = container.sb.select(
            "indexed_documents",
            {
                "select": "doc_id,doc_title,doc_type,academic_year,page_count,parent_chunk_count,child_chunk_count,index_status,indexed_at",
                "order": "indexed_at.desc",
                "limit": "6",
            },
        )
        recent_chats = container.sb.select(
            "chat_logs",
            {
                "select": "id,question,route,provider_name,model_name,failover_triggered,ttft_ms,total_latency_ms,cache_hit,created_at",
                "order": "created_at.desc",
                "limit": "20",
            },
        )
        return {
            "system": {
                "storage_mode": container.sb.storage_mode,
                "vector_store_mode": container.vector_store.mode,
                "vector_chunks": container.vector_store.count(),
                "parent_chunks": len(container.parent_store.list_all()),
                "documents_indexed": int(summary.get("documents_indexed") or 0),
                "graph_nodes": container.graph_retriever.graph.number_of_nodes(),
                "graph_edges": container.graph_retriever.graph.number_of_edges(),
                "providers_total": len(providers),
                "providers_healthy": healthy_providers,
                "phoenix_url": container.settings.phoenix_public_url,
                "embedding_model": f"{container.vector_store.dense_embedder.provider}:{container.vector_store.dense_embedder.model_name}",
            },
            "users": summary.get("users") or {"total": 0, "admins": 0, "students": 0, "active": 0},
            "unanswered": summary.get("unanswered") or {"total": 0, "unresolved": 0, "resolved": 0},
            "traffic": summary.get("traffic")
            or {
                "total_chats": 0,
                "avg_ttft_ms": 0.0,
                "avg_total_latency_ms": 0.0,
                "total_failovers": 0,
                "total_cache_hits": 0,
                "routes": {},
            },
            "feedback": summary.get("feedback") or {"total": 0, "thumbs_up": 0, "thumbs_down": 0},
            "top_unanswered": top_unanswered,
            "recent_documents": recent_docs,
            "providers_preview": providers_preview,
            "recent_chats": recent_chats,
            "clo1_benchmark": clo1_report,
            "eval_gate": eval_gate_report,
        }

    with container.db.connect() as conn:
        chat_stats = conn.execute(
            """
            SELECT
                COUNT(*) AS total_chats,
                AVG(ttft_ms) AS avg_ttft_ms,
                AVG(total_latency_ms) AS avg_total_latency_ms,
                SUM(failover_triggered) AS total_failovers,
                SUM(cache_hit) AS total_cache_hits
            FROM chat_logs
            """
        ).fetchone()
        route_rows = conn.execute(
            "SELECT route, COUNT(*) AS cnt FROM chat_logs GROUP BY route"
        ).fetchall()
        fb_rows = conn.execute(
            """
            SELECT
                COUNT(*) AS total_feedback,
                SUM(CASE WHEN rating = 1 THEN 1 ELSE 0 END) AS thumbs_up,
                SUM(CASE WHEN rating = -1 THEN 1 ELSE 0 END) AS thumbs_down
            FROM feedback
            """
        ).fetchone()
        recent_chats = conn.execute(
            """
            SELECT id, question, route, provider_name, model_name,
                   failover_triggered, ttft_ms, total_latency_ms, cache_hit, created_at
            FROM chat_logs ORDER BY created_at DESC LIMIT 20
            """
        ).fetchall()
        doc_count = conn.execute("SELECT COUNT(*) AS cnt FROM indexed_documents").fetchone()["cnt"]
        user_stats = conn.execute(
            """
            SELECT
                COUNT(*) AS total_users,
                SUM(CASE WHEN role = 'admin' THEN 1 ELSE 0 END) AS admin_count,
                SUM(CASE WHEN role = 'student' THEN 1 ELSE 0 END) AS student_count,
                SUM(CASE WHEN is_active = 1 THEN 1 ELSE 0 END) AS active_count
            FROM users
            """
        ).fetchone()
        unanswered_stats = conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN status = 'unresolved' THEN 1 ELSE 0 END) AS unresolved,
                SUM(CASE WHEN status = 'resolved' THEN 1 ELSE 0 END) AS resolved
            FROM unanswered_questions
            """
        ).fetchone()
        top_unanswered = conn.execute(
            """
            SELECT id, question, reason, user_email, status, created_at
            FROM unanswered_questions
            ORDER BY CASE WHEN status = 'unresolved' THEN 0 ELSE 1 END, id DESC
            LIMIT 6
            """
        ).fetchall()
        recent_docs = conn.execute(
            """
            SELECT doc_id, doc_title, doc_type, academic_year, page_count,
                   parent_chunk_count, child_chunk_count, index_status, indexed_at
            FROM indexed_documents
            ORDER BY indexed_at DESC
            LIMIT 6
            """
        ).fetchall()

    return {
        "system": {
            "storage_mode": container.sb.storage_mode,
            "vector_store_mode": container.vector_store.mode,
            "vector_chunks": container.vector_store.count(),
            "parent_chunks": len(container.parent_store.list_all()),
            "documents_indexed": int(doc_count),
            "graph_nodes": container.graph_retriever.graph.number_of_nodes(),
            "graph_edges": container.graph_retriever.graph.number_of_edges(),
            "providers_total": len(providers),
            "providers_healthy": healthy_providers,
            "phoenix_url": container.settings.phoenix_public_url,
            "embedding_model": f"{container.vector_store.dense_embedder.provider}:{container.vector_store.dense_embedder.model_name}",
        },
        "users": {
            "total": int(user_stats["total_users"] or 0),
            "admins": int(user_stats["admin_count"] or 0),
            "students": int(user_stats["student_count"] or 0),
            "active": int(user_stats["active_count"] or 0),
        },
        "unanswered": {
            "total": int(unanswered_stats["total"] or 0),
            "unresolved": int(unanswered_stats["unresolved"] or 0),
            "resolved": int(unanswered_stats["resolved"] or 0),
        },
        "traffic": {
            "total_chats": int(chat_stats["total_chats"] or 0),
            "avg_ttft_ms": round(float(chat_stats["avg_ttft_ms"] or 0.0), 1),
            "avg_total_latency_ms": round(float(chat_stats["avg_total_latency_ms"] or 0.0), 1),
            "total_failovers": int(chat_stats["total_failovers"] or 0),
            "total_cache_hits": int(chat_stats["total_cache_hits"] or 0),
            "routes": {r["route"]: int(r["cnt"]) for r in route_rows},
        },
        "feedback": {
            "total": int(fb_rows["total_feedback"] or 0),
            "thumbs_up": int(fb_rows["thumbs_up"] or 0),
            "thumbs_down": int(fb_rows["thumbs_down"] or 0),
        },
        "top_unanswered": [dict(r) for r in top_unanswered],
        "recent_documents": [dict(r) for r in recent_docs],
        "providers_preview": providers_preview,
        "recent_chats": [dict(r) for r in recent_chats],
        "clo1_benchmark": clo1_report,
        "eval_gate": eval_gate_report,
    }


@router.get("/feedback")
async def list_detailed_feedback(
    rating: int | None = None,
    limit: int = 100,
    container: AppContainer = Depends(get_container),
) -> dict[str, object]:
    safe_limit = min(limit, 200)
    if container.sb.enabled:
        params: dict[str, str] = {
            "select": "id,chat_log_id,session_id,rating,comment,user_email,created_at,chat_logs(question,answer,route,model_name,user_email)",
            "order": "id.desc",
            "limit": str(safe_limit),
        }
        if rating in (1, -1):
            params["rating"] = f"eq.{rating}"
        rows = container.sb.select("feedback", params)
        items = []
        for r in rows:
            chat = r.get("chat_logs") or {}
            items.append(
                {
                    "id": r["id"],
                    "chat_log_id": r["chat_log_id"],
                    "session_id": r["session_id"],
                    "rating": r["rating"],
                    "comment": r.get("comment"),
                    "user_email": r.get("user_email") or chat.get("user_email"),
                    "question": chat.get("question"),
                    "answer": chat.get("answer"),
                    "route": chat.get("route"),
                    "model_name": chat.get("model_name"),
                    "created_at": r["created_at"],
                }
            )
        return {"count": len(items), "items": items}

    sql = """
        SELECT
            f.id, f.chat_log_id, f.session_id, f.rating, f.comment,
            COALESCE(f.user_email, c.user_email) AS user_email,
            c.question, c.answer, c.route, c.model_name, f.created_at
        FROM feedback f
        LEFT JOIN chat_logs c ON c.id = f.chat_log_id
    """
    params_sql: list[object] = []
    if rating in (1, -1):
        sql += " WHERE f.rating = ?"
        params_sql.append(rating)
    sql += " ORDER BY f.id DESC LIMIT ?"
    params_sql.append(safe_limit)

    with container.db.connect() as conn:
        rows = conn.execute(sql, params_sql).fetchall()
    return {"count": len(rows), "items": [dict(r) for r in rows]}


@router.get("/unanswered")
async def list_unanswered_questions(
    status_filter: str | None = None,
    limit: int = 100,
    container: AppContainer = Depends(get_container),
) -> dict[str, object]:
    safe_limit = min(limit, 200)
    if container.sb.enabled:
        params: dict[str, str] = {"order": "id.desc", "limit": str(safe_limit)}
        if status_filter in ("unresolved", "resolved"):
            params["status"] = f"eq.{status_filter}"
        items = container.sb.select("unanswered_questions", params)
        summary = container.sb.rpc("get_admin_analytics_summary") or {}
        stats = summary.get("unanswered") or {"total": 0, "unresolved": 0, "resolved": 0}
        return {"stats": stats, "items": items}

    sql = "SELECT * FROM unanswered_questions"
    params_sql: list[object] = []
    if status_filter in ("unresolved", "resolved"):
        sql += " WHERE status = ?"
        params_sql.append(status_filter)
    sql += " ORDER BY id DESC LIMIT ?"
    params_sql.append(safe_limit)

    with container.db.connect() as conn:
        rows = conn.execute(sql, params_sql).fetchall()
        counts = conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN status = 'unresolved' THEN 1 ELSE 0 END) AS unresolved,
                SUM(CASE WHEN status = 'resolved' THEN 1 ELSE 0 END) AS resolved
            FROM unanswered_questions
            """
        ).fetchone()
    return {
        "stats": {
            "total": int(counts["total"] or 0),
            "unresolved": int(counts["unresolved"] or 0),
            "resolved": int(counts["resolved"] or 0),
        },
        "items": [dict(r) for r in rows],
    }


@router.patch("/unanswered/{item_id}")
async def update_unanswered_status(
    item_id: int,
    payload: UnansweredStatusUpdate,
    container: AppContainer = Depends(get_container),
) -> dict[str, object]:
    now = datetime.now(timezone.utc).isoformat()
    resolved_at = now if payload.status == "resolved" else None

    if container.sb.enabled:
        existing = container.sb.select_one("unanswered_questions", {"id": f"eq.{item_id}"})
        if not existing:
            raise HTTPException(status_code=404, detail="Không tìm thấy câu hỏi.")
        patch_data: dict[str, object] = {
            "status": payload.status,
            "resolved_at": resolved_at,
        }
        if payload.admin_note is not None:
            patch_data["admin_note"] = payload.admin_note
        updated = container.sb.patch("unanswered_questions", {"id": f"eq.{item_id}"}, patch_data)
        return updated[0]

    with container.db.connect() as conn:
        row = conn.execute("SELECT id FROM unanswered_questions WHERE id = ?", (item_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy câu hỏi.")
        conn.execute(
            """
            UPDATE unanswered_questions
            SET status = ?, admin_note = COALESCE(?, admin_note), resolved_at = ?
            WHERE id = ?
            """,
            (payload.status, payload.admin_note, resolved_at, item_id),
        )
        updated_row = conn.execute(
            "SELECT * FROM unanswered_questions WHERE id = ?", (item_id,)
        ).fetchone()
    return dict(updated_row)


@router.post("/verify-auth")
async def verify_admin_auth() -> dict[str, bool]:
    """Protected endpoint used by Admin UI to validate Admin JWT / Token."""
    return {"authenticated": True}
