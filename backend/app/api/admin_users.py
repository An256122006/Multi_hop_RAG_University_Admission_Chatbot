"""Admin-only User & Role (admin | student) Management Endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status

from app.api.deps import AppContainer, get_container, require_admin
from app.models.schemas import AdminUserCreate, AdminUserUpdate, UserOut

router = APIRouter(
    prefix="/api/admin/users",
    tags=["Admin — Users & RBAC"],
)


@router.get("", response_model=list[UserOut])
async def list_all_users(
    _admin: UserOut | None = Depends(require_admin),
    container: AppContainer = Depends(get_container),
) -> list[UserOut]:
    return container.auth_service.list_users()


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_user_as_admin(
    payload: AdminUserCreate,
    _admin: UserOut | None = Depends(require_admin),
    container: AppContainer = Depends(get_container),
) -> UserOut:
    return container.auth_service.admin_create_user(payload)


@router.patch("/{user_id}", response_model=UserOut)
async def update_user_role_or_status(
    user_id: str,
    payload: AdminUserUpdate,
    admin: UserOut | None = Depends(require_admin),
    container: AppContainer = Depends(get_container),
) -> UserOut:
    return container.auth_service.admin_update_user(
        target_user_id=user_id,
        actor_user_id=admin.id if admin else None,
        payload=payload,
    )


@router.delete("/{user_id}")
async def delete_user_as_admin(
    user_id: str,
    admin: UserOut | None = Depends(require_admin),
    container: AppContainer = Depends(get_container),
) -> dict[str, object]:
    return container.auth_service.admin_delete_user(
        target_user_id=user_id,
        actor_user_id=admin.id if admin else None,
    )
