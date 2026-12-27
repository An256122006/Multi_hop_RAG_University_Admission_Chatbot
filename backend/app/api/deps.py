"""FastAPI dependency container & JWT + RBAC (`admin` | `student`) authentication guards."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Header, HTTPException, Request, status

from app.core.config import Settings
from app.core.database import Database
from app.core.security import verify_admin_token
from app.core.supabase_client import SupabaseAdminClient
from app.ingestion.pipeline import IngestionPipeline
from app.llm.provider_store import LLMProviderStore
from app.llm.router import ResilientLLMRouter
from app.models.schemas import UserOut
from app.rag.graph_rag import GraphRAGRetriever
from app.rag.semantic_cache import SemanticCache
from app.rag.vector_store import HybridVectorStore, ParentDocumentStore
from app.rag.workflow import MultiHopRAGWorkflow
from app.services.auth_service import AuthService


@dataclass
class AppContainer:
    settings: Settings
    db: Database
    sb: SupabaseAdminClient
    auth_service: AuthService
    provider_store: LLMProviderStore
    llm_router: ResilientLLMRouter
    parent_store: ParentDocumentStore
    vector_store: HybridVectorStore
    graph_retriever: GraphRAGRetriever
    ingestion_pipeline: IngestionPipeline
    semantic_cache: SemanticCache
    workflow: MultiHopRAGWorkflow


def get_container(request: Request) -> AppContainer:
    return request.app.state.container


def _extract_bearer(authorization: str | None) -> str | None:
    if not authorization:
        return None
    val = authorization.strip()
    if val.lower().startswith("bearer "):
        return val[7:].strip() or None
    return None


def get_optional_user(
    request: Request,
    authorization: str | None = Header(default=None),
) -> UserOut | None:
    """Return authenticated user if a valid Bearer JWT access token is provided, else None."""
    token = _extract_bearer(authorization)
    if not token:
        return None
    container: AppContainer = request.app.state.container
    try:
        return container.auth_service.get_user_from_access_token(token)
    except HTTPException:
        return None


def require_authenticated_user(
    request: Request,
    authorization: str | None = Header(default=None),
) -> UserOut:
    """Require any valid logged-in account (`student` or `admin`)."""
    token = _extract_bearer(authorization)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Vui lòng đăng nhập để sử dụng chức năng này.",
        )
    container: AppContainer = request.app.state.container
    return container.auth_service.get_user_from_access_token(token)


def require_admin(
    request: Request,
    authorization: str | None = Header(default=None),
    x_admin_token: str | None = Header(default=None),
) -> UserOut | None:
    """Strictly enforce Admin role (`role == 'admin'`) for all `/api/admin/*` endpoints.

    - Primary auth: Bearer JWT Access Token with `role == 'admin'` (`student` gets 403 Forbidden!).
    - Ops/CI fallback: explicit `X-Admin-Token` header matching `ADMIN_TOKEN`.
    """
    container: AppContainer = request.app.state.container

    if x_admin_token and verify_admin_token(x_admin_token, container.settings.admin_token):
        return None

    token = _extract_bearer(authorization)
    if token:
        # Check legacy raw ADMIN_TOKEN passed as Bearer ONLY if it matches exactly
        if verify_admin_token(token, container.settings.admin_token):
            return None
        user = container.auth_service.get_user_from_access_token(token)
        if user.role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Bạn không có quyền truy cập. Chỉ Quản trị viên (Admin) mới được thực hiện thao tác này.",
            )
        return user

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Vui lòng đăng nhập tài khoản Quản trị viên (Admin).",
    )
