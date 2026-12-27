"""Public Chat (Sync & SSE Streaming) + User Feedback endpoints."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.api.deps import AppContainer, get_container, get_optional_user
from app.models.schemas import ChatRequest, ChatResponse, FeedbackRequest, UserOut

router = APIRouter(prefix="/api", tags=["Chat & Feedback"])


@router.post("/chat", response_model=ChatResponse)
async def chat_sync(
    req: ChatRequest,
    user: UserOut | None = Depends(get_optional_user),
    container: AppContainer = Depends(get_container),
) -> ChatResponse:
    return await container.workflow.run(
        req,
        user_id=user.id if user else None,
        user_email=user.email if user else None,
    )


@router.post("/chat/stream")
async def chat_stream(
    req: ChatRequest,
    user: UserOut | None = Depends(get_optional_user),
    container: AppContainer = Depends(get_container),
) -> StreamingResponse:
    return StreamingResponse(
        container.workflow.run_stream(
            req,
            user_id=user.id if user else None,
            user_email=user.email if user else None,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/feedback")
async def submit_feedback(
    req: FeedbackRequest,
    user: UserOut | None = Depends(get_optional_user),
    container: AppContainer = Depends(get_container),
) -> dict[str, object]:
    now = datetime.now(timezone.utc).isoformat()
    clean_comment = (req.comment or "").strip() or None

    if container.sb.enabled:
        container.sb.insert(
            "feedback",
            {
                "chat_log_id": req.chat_log_id,
                "session_id": req.session_id,
                "user_id": user.id if user else None,
                "user_email": user.email if user else None,
                "rating": req.rating,
                "comment": clean_comment,
                "created_at": now,
            },
            returning=False,
        )
        if req.rating == -1:
            chat_row = container.sb.select_one(
                "chat_logs",
                {"select": "question,user_id,user_email", "id": f"eq.{req.chat_log_id}"},
            )
            if chat_row:
                container.sb.insert(
                    "unanswered_questions",
                    {
                        "chat_log_id": req.chat_log_id,
                        "user_id": (user.id if user else None) or chat_row.get("user_id"),
                        "user_email": (user.email if user else None) or chat_row.get("user_email"),
                        "question": chat_row["question"],
                        "reason": "negative_feedback",
                        "status": "unresolved",
                        "admin_note": clean_comment or "Người dùng đánh giá chưa hữu ích",
                        "created_at": now,
                    },
                    returning=False,
                )
        return {"ok": True, "chat_log_id": req.chat_log_id, "rating": req.rating}

    with container.db.connect() as conn:
        conn.execute(
            """
            INSERT INTO feedback (chat_log_id, session_id, user_id, user_email, rating, comment, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                req.chat_log_id,
                req.session_id,
                user.id if user else None,
                user.email if user else None,
                req.rating,
                clean_comment,
                now,
            ),
        )
        if req.rating == -1:
            chat_row = conn.execute(
                "SELECT question, user_id, user_email FROM chat_logs WHERE id = ?",
                (req.chat_log_id,),
            ).fetchone()
            if chat_row:
                conn.execute(
                    """
                    INSERT INTO unanswered_questions (
                        chat_log_id, user_id, user_email, question, reason, status, admin_note, created_at
                    ) VALUES (?, ?, ?, ?, 'negative_feedback', 'unresolved', ?, ?)
                    """,
                    (
                        req.chat_log_id,
                        (user.id if user else None) or chat_row["user_id"],
                        (user.email if user else None) or chat_row["user_email"],
                        chat_row["question"],
                        clean_comment or "Người dùng đánh giá chưa hữu ích",
                        now,
                    ),
                )
    return {"ok": True, "chat_log_id": req.chat_log_id, "rating": req.rating}


@router.get("/public/models")
async def list_public_model_status(
    container: AppContainer = Depends(get_container),
) -> dict[str, object]:
    """Expose non-sensitive failover chain summary for the Chat UI badge."""
    providers = container.provider_store.list_providers()
    active_chain = [
        {
            "id": p.id,
            "name": p.name,
            "provider_type": p.provider_type,
            "model_name": p.model_name,
            "priority": p.priority,
            "status": p.status,
            "is_enabled": p.is_enabled,
        }
        for p in providers
        if p.is_enabled
    ]
    return {
        "active_count": len([p for p in active_chain if p["status"] == "healthy"]),
        "total_configured": len(active_chain),
        "chain": active_chain,
    }


@router.get("/public/documents")
async def list_public_library_sources(
    category: str | None = None,
    container: AppContainer = Depends(get_container),
) -> dict[str, object]:
    """Expose public PTIT reference parent chunks for the EduGuide 'Kho tài liệu' view."""
    parents = container.parent_store.list_all()
    sources = []
    for p in parents:
        doc_type = str(p.get("doc_type", "faq"))
        # Map internal doc_type to EduGuide UI categories while preserving exact filters
        if category and category != "all":
            cat_match = (
                (category == "admission" and doc_type == "admission")
                or (category == "tuition" and ("học phí" in str(p.get("section_hierarchy", "")).lower() or "học bổng" in str(p.get("section_hierarchy", "")).lower()))
                or (category == "curriculum" and doc_type == "curriculum")
                or (category == "student" and doc_type in ("handbook", "faq"))
            )
            if not cat_match:
                continue

        ui_cat = doc_type
        sec_lower = str(p.get("section_hierarchy", "")).lower()
        if "học phí" in sec_lower or "học bổng" in sec_lower:
            ui_cat = "tuition"
        elif doc_type in ("handbook", "faq"):
            ui_cat = "student"

        sources.append(
            {
                "id": p.get("parent_id"),
                "doc_id": p.get("doc_id"),
                "title": p.get("doc_title"),
                "category": ui_cat,
                "doc_type": doc_type,
                "academicYear": p.get("academic_year", "2025-2026"),
                "section": p.get("section_hierarchy", ""),
                "page": p.get("page_number", 1),
                "excerpt": str(p.get("text", "")),
                "url": p.get("source_url", ""),
            }
        )
    return {"count": len(sources), "sources": sources}
