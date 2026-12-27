"""Authentication, JWT Refresh/Logout, Profile & Supabase Storage Avatar endpoints."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse

from app.api.deps import AppContainer, get_container, require_authenticated_user
from app.models.schemas import (
    AuthTokenResponse,
    RefreshTokenRequest,
    UserLoginRequest,
    UserOut,
    UserProfileUpdate,
    UserRegisterRequest,
)
from app.rag.calculator import compute_ptit_tuition_scenarios

router = APIRouter(prefix="/api/auth", tags=["Authentication & Profile"])


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: UserRegisterRequest,
    container: AppContainer = Depends(get_container),
) -> AuthTokenResponse:
    return container.auth_service.register(payload)


@router.post("/login", response_model=AuthTokenResponse)
async def login(
    payload: UserLoginRequest,
    container: AppContainer = Depends(get_container),
) -> AuthTokenResponse:
    return container.auth_service.login(payload)


@router.post("/refresh", response_model=AuthTokenResponse)
async def refresh_token(
    payload: RefreshTokenRequest,
    container: AppContainer = Depends(get_container),
) -> AuthTokenResponse:
    return container.auth_service.refresh(payload.refresh_token)


@router.post("/logout")
async def logout(
    payload: RefreshTokenRequest,
    container: AppContainer = Depends(get_container),
) -> dict[str, bool]:
    container.auth_service.logout(payload.refresh_token)
    return {"ok": True}


@router.get("/me", response_model=UserOut)
async def get_me(
    current_user: UserOut = Depends(require_authenticated_user),
) -> UserOut:
    return current_user


@router.patch("/me", response_model=UserOut)
async def update_me(
    payload: UserProfileUpdate,
    current_user: UserOut = Depends(require_authenticated_user),
    container: AppContainer = Depends(get_container),
) -> UserOut:
    return container.auth_service.update_profile(current_user.id, payload)


@router.post("/avatar")
async def upload_avatar(
    file: UploadFile = File(...),
    current_user: UserOut = Depends(require_authenticated_user),
    container: AppContainer = Depends(get_container),
) -> dict[str, object]:
    data = await file.read()
    updated_user, storage_backend = container.auth_service.upload_avatar(
        user_id=current_user.id,
        content_type=file.content_type or "image/jpeg",
        data=data,
    )
    return {
        "ok": True,
        "storage_backend": storage_backend,
        "avatar_url": updated_user.avatar_url,
        "user": updated_user.model_dump(),
    }


@router.get("/avatars/{filename}")
async def serve_local_avatar(
    filename: str,
    container: AppContainer = Depends(get_container),
) -> FileResponse:
    safe_name = Path(filename).name
    path = container.auth_service.local_avatars_dir / safe_name
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail="Avatar not found")
    return FileResponse(path)


@router.get("/my-history")
async def get_my_chat_history(
    limit: int = 30,
    current_user: UserOut = Depends(require_authenticated_user),
    container: AppContainer = Depends(get_container),
) -> dict[str, object]:
    safe_limit = min(limit, 100)
    if container.sb.enabled:
        rows = container.sb.select(
            "chat_logs",
            {
                "select": "id,session_id,question,route,answer,model_name,ttft_ms,created_at",
                "user_id": f"eq.{current_user.id}",
                "order": "created_at.desc",
                "limit": str(safe_limit),
            },
        )
        return {"items": rows}

    with container.db.connect() as conn:
        rows = conn.execute(
            """
            SELECT id, session_id, question, route, answer, model_name, ttft_ms, created_at
            FROM chat_logs
            WHERE user_id = ?
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (current_user.id, safe_limit),
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


def _parse_json_list(val: Any) -> list[Any]:
    if isinstance(val, list):
        return val
    if isinstance(val, str) and val.strip():
        try:
            parsed = json.loads(val)
            return parsed if isinstance(parsed, list) else []
        except json.JSONDecodeError:
            return []
    return []


@router.get("/my-sessions")
async def get_my_chat_sessions(
    limit: int = 150,
    current_user: UserOut = Depends(require_authenticated_user),
    container: AppContainer = Depends(get_container),
) -> dict[str, object]:
    """Return the authenticated user's persisted chat sessions grouped by session_id."""
    safe_limit = max(1, min(limit, 300))

    if container.sb.enabled:
        rows = container.sb.select(
            "chat_logs",
            {
                "select": (
                    "id,session_id,question,rewritten_question,route,sub_queries_json,"
                    "answer,citations_json,provider_name,model_name,ttft_ms,"
                    "total_latency_ms,cache_hit,created_at"
                ),
                "user_id": f"eq.{current_user.id}",
                "order": "created_at.desc",
                "limit": str(safe_limit),
            },
        )
        fb_rows = container.sb.select(
            "feedback",
            {
                "select": "chat_log_id,rating",
                "user_id": f"eq.{current_user.id}",
                "order": "id.desc",
                "limit": str(safe_limit),
            },
        )
    else:
        with container.db.connect() as conn:
            raw_rows = conn.execute(
                """
                SELECT id, session_id, question, rewritten_question, route, sub_queries_json,
                       answer, citations_json, provider_name, model_name, ttft_ms,
                       total_latency_ms, cache_hit, created_at
                FROM chat_logs
                WHERE user_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (current_user.id, safe_limit),
            ).fetchall()
            rows = [dict(r) for r in raw_rows]
            fb_raw = conn.execute(
                """
                SELECT chat_log_id, rating
                FROM feedback
                WHERE user_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (current_user.id, safe_limit),
            ).fetchall()
            fb_rows = [dict(r) for r in fb_raw]

    rating_by_log: dict[str, int] = {}
    for fb in fb_rows:
        cid = str(fb.get("chat_log_id") or "")
        if cid and cid not in rating_by_log:
            r_val = fb.get("rating")
            if r_val in (1, -1):
                rating_by_log[cid] = int(r_val)

    # Group newest-first rows into sessions, keeping turns chronological inside each session
    sessions_map: dict[str, dict[str, Any]] = {}
    session_order: list[str] = []

    for row in rows:
        sid = str(row.get("session_id") or "").strip() or f"sess_{row.get('id', '')}"
        if sid not in sessions_map:
            session_order.append(sid)
            sessions_map[sid] = {
                "session_id": sid,
                "title": str(row.get("question") or ""),
                "updated_at": str(row.get("created_at") or ""),
                "turns": [],
            }

        question = str(row.get("question") or "")
        rewritten = str(row.get("rewritten_question") or question)
        route = str(row.get("route") or "single_hop")
        calcs = [] if route == "out_of_scope" else compute_ptit_tuition_scenarios(rewritten)
        log_id = str(row.get("id") or "")

        sessions_map[sid]["turns"].append(
            {
                "chat_log_id": log_id,
                "question": question,
                "rewritten_question": rewritten,
                "route": route,
                "sub_queries": _parse_json_list(row.get("sub_queries_json")),
                "answer": str(row.get("answer") or ""),
                "citations": _parse_json_list(row.get("citations_json")),
                "calculations": calcs,
                "provider_name": str(row.get("provider_name") or ""),
                "model_name": str(row.get("model_name") or ""),
                "ttft_ms": float(row.get("ttft_ms") or 0.0),
                "total_latency_ms": float(row.get("total_latency_ms") or 0.0),
                "cache_hit": bool(row.get("cache_hit")),
                "rating": rating_by_log.get(log_id),
                "created_at": str(row.get("created_at") or ""),
            }
        )

    sessions_out: list[dict[str, Any]] = []
    for sid in session_order:
        sess = sessions_map[sid]
        # Rows came DESC, so reverse to oldest -> newest inside the conversation
        sess["turns"].reverse()
        if sess["turns"]:
            sess["title"] = sess["turns"][0]["question"]
        sessions_out.append(sess)

    return {"sessions": sessions_out}


@router.delete("/my-sessions/{session_id}")
async def delete_my_chat_session(
    session_id: str,
    current_user: UserOut = Depends(require_authenticated_user),
    container: AppContainer = Depends(get_container),
) -> dict[str, object]:
    """Delete one of the authenticated user's own chat sessions."""
    clean_sid = session_id.strip()
    if not clean_sid:
        raise HTTPException(status_code=400, detail="session_id không hợp lệ")

    if container.sb.enabled:
        deleted = container.sb.delete(
            "chat_logs",
            {
                "user_id": f"eq.{current_user.id}",
                "session_id": f"eq.{clean_sid}",
            },
            returning=True,
        )
        return {"ok": True, "session_id": clean_sid, "deleted_count": len(deleted)}

    with container.db.connect() as conn:
        cur = conn.execute(
            "DELETE FROM chat_logs WHERE user_id = ? AND session_id = ?",
            (current_user.id, clean_sid),
        )
        deleted_count = cur.rowcount
    return {"ok": True, "session_id": clean_sid, "deleted_count": deleted_count}
