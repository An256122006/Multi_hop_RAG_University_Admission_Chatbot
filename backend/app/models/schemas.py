"""Pydantic v2 request/response models shared across Chat, Admin, Graph, and Eval APIs."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


# --- Chat & Citations ---
class ChatHistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    session_id: str = Field(default="default-session")
    history: list[ChatHistoryMessage] = Field(default_factory=list)
    use_cache: bool = True
    rag_mode: Literal["multihop_graph", "hybrid_rerank", "naive_dense"] = "multihop_graph"
    preferred_provider_id: str | None = None


class CitationItem(BaseModel):
    citation_id: str  # e.g. "C1", "C2"
    index: int        # 1, 2, ...
    chunk_id: str
    parent_id: str
    doc_id: str
    doc_title: str
    doc_type: str
    academic_year: str
    section_hierarchy: str
    page_number: int
    content_type: str
    source_url: str
    excerpt: str
    score: float = 0.0


class FailoverAttempt(BaseModel):
    provider_id: str
    provider_name: str
    model_name: str
    success: bool
    latency_ms: float
    error_type: str | None = None
    error_message: str | None = None
    http_status: int | None = None


class PipelineStepLog(BaseModel):
    step: str
    label: str
    status: Literal["done", "skipped", "fallback"] = "done"
    detail: str = ""
    latency_ms: float = 0.0


class ChatResponse(BaseModel):
    chat_log_id: str
    session_id: str
    question: str
    rewritten_question: str
    route: Literal["single_hop", "multi_hop", "out_of_scope"]
    sub_queries: list[str] = Field(default_factory=list)
    answer: str
    citations: list[CitationItem] = Field(default_factory=list)
    calculations: list[dict[str, Any]] = Field(default_factory=list)
    graph_paths: list[str] = Field(default_factory=list)
    pipeline_steps: list[PipelineStepLog] = Field(default_factory=list)
    provider_id: str | None = None
    provider_name: str = ""
    model_name: str = ""
    failover_triggered: bool = False
    failover_attempts: list[FailoverAttempt] = Field(default_factory=list)
    cache_hit: bool = False
    ttft_ms: float = 0.0
    total_latency_ms: float = 0.0
    prompt_version: str = "v1.0.0"


class FeedbackRequest(BaseModel):
    chat_log_id: str
    session_id: str = "default-session"
    rating: Literal[1, -1]
    comment: str | None = None


# --- Admin: LLM Provider & API Key Pool ---
ProviderType = Literal["openrouter", "groq", "gemini", "openai", "ollama", "custom"]


class LLMProviderCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    provider_type: ProviderType
    base_url: str | None = None
    model_name: str = Field(..., min_length=1, max_length=160)
    api_key: str = Field(default="")
    priority: int = Field(default=10, ge=1, le=999)
    is_enabled: bool = True
    timeout_seconds: float = Field(default=25.0, ge=3.0, le=120.0)


class LLMProviderUpdate(BaseModel):
    name: str | None = None
    provider_type: ProviderType | None = None
    base_url: str | None = None
    model_name: str | None = None
    api_key: str | None = None  # Omit or None to keep existing key
    priority: int | None = Field(default=None, ge=1, le=999)
    is_enabled: bool | None = None
    timeout_seconds: float | None = Field(default=None, ge=3.0, le=120.0)


class LLMProviderOut(BaseModel):
    id: str
    name: str
    provider_type: str
    base_url: str
    model_name: str
    api_key_masked: str
    priority: int
    is_enabled: bool
    timeout_seconds: float
    status: str
    cooldown_until: str | None = None
    consecutive_failures: int = 0
    total_requests: int = 0
    total_successes: int = 0
    total_failures: int = 0
    avg_latency_ms: float = 0.0
    last_error: str | None = None
    last_used_at: str | None = None
    created_at: str
    updated_at: str


class PriorityReorderItem(BaseModel):
    id: str
    priority: int = Field(..., ge=1, le=999)


class ProviderTestResult(BaseModel):
    provider_id: str
    provider_name: str
    model_name: str
    ok: bool
    latency_ms: float
    response_preview: str = ""
    error: str | None = None


class FailoverEventOut(BaseModel):
    id: int
    request_id: str
    from_provider_id: str | None
    from_provider_name: str | None
    to_provider_id: str | None
    to_provider_name: str | None
    error_type: str
    error_message: str
    http_status: int | None
    created_at: str


# --- Admin: Documents & Ingestion ---
class IndexedDocumentOut(BaseModel):
    doc_id: str
    doc_title: str
    doc_type: str
    academic_year: str
    source_path: str
    source_url: str | None = None
    checksum: str
    page_count: int
    parent_chunk_count: int
    child_chunk_count: int
    index_status: str = "indexed"
    error_message: str | None = None
    indexed_at: str


class IngestSummaryOut(BaseModel):
    documents_processed: int
    documents_skipped: int
    total_parent_chunks: int
    total_child_chunks: int
    graph_nodes: int
    graph_edges: int
    elapsed_ms: float
    # Per-document details (single-file upload / replace)
    doc_id: str | None = None
    page_count: int = 0
    extracted_chars: int = 0
    ocr_pages: int = 0
    ocr_provider: str | None = None
    ocr_model: str | None = None
    doc_parent_chunks: int = 0
    doc_child_chunks: int = 0


class DocumentInspectOut(BaseModel):
    filename: str
    extension: str
    file_kind: str
    page_count: int
    text_pages: int
    scan_pages: int
    native_chars: int
    ocr_mode: Literal["none", "optional", "required"]
    needs_ocr: bool
    summary: str


# --- Auth, RBAC (admin | student) & Profile ---
UserRole = Literal["admin", "student"]


class UserRegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    email: str = Field(..., min_length=5, max_length=254)
    phone: str = Field(..., min_length=9, max_length=20)
    password: str = Field(..., min_length=8, max_length=128)


class UserLoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=128)


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(..., min_length=10)


class UserOut(BaseModel):
    id: str
    email: str
    phone: str
    full_name: str
    role: UserRole
    avatar_url: str | None = None
    is_active: bool = True
    created_at: str
    updated_at: str


class AuthTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    access_expires_in: int
    refresh_expires_in: int
    user: UserOut


class UserProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=100)
    phone: str | None = Field(default=None, min_length=9, max_length=20)


class AdminUserCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    email: str = Field(..., min_length=5, max_length=254)
    phone: str = Field(..., min_length=9, max_length=20)
    password: str = Field(..., min_length=8, max_length=128)
    role: UserRole = "student"


class AdminUserUpdate(BaseModel):
    role: UserRole | None = None
    is_active: bool | None = None


class UnansweredStatusUpdate(BaseModel):
    status: Literal["unresolved", "resolved"]
    admin_note: str | None = None
