"""Authentication, JWT Refresh/Logout, Profile & Supabase Storage Avatar endpoints."""

from __future__ import annotations

from pathlib import Path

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
