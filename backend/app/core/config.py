"""Centralized application settings loaded from environment / .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App & Security
    app_name: str = "PTIT Multi-hop RAG Admission Chatbot"
    app_version: str = "1.0.0"
    app_env: str = "development"
    app_secret_key: str = "ptit-dev-secret-key-please-change-in-production-2026"
    admin_token: str = "ptit-admin-2026-change-me"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # JWT Auth & RBAC (Access Token 30m, Refresh Token 7d)
    jwt_secret_key: str = "ptit-jwt-secret-key-please-change-in-production-2026"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    supabase_avatar_bucket: str = "avatars"
    supabase_documents_bucket: str = "documents"

    # Default Seeded Admin Account (can also be updated via Admin UI)
    default_admin_email: str = "admin@ptit.edu.vn"
    default_admin_phone: str = "0900000001"
    default_admin_name: str = "Quản trị viên PTIT"
    default_admin_password: str = "Admin@PTIT2026"

    # Initial optional LLM provider env seeds (also editable live in Admin UI)
    openrouter_api_key: str = ""
    openrouter_model: str = "google/gemini-2.5-flash"
    openrouter_fallback_model: str = "openai/gpt-4o-mini"

    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    ollama_base_url: str = ""
    ollama_model: str = "llama3.1:8b"

    # Embeddings & Reranking
    embedding_provider: str = "fastembed"  # fastembed | openai | sentence_transformers | hash_fallback
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    reranker_provider: str = "heuristic"  # cohere | cross_encoder | heuristic
    cohere_api_key: str = ""
    cohere_rerank_model: str = "rerank-v3.5"

    # Vector DB (Supabase PostgreSQL + pgvector + FTS Hybrid RRF)
    supabase_url: str = ""
    supabase_key: str = ""  # Publishable/Anon key (read) or Secret/Service Role key (read+write)
    supabase_service_role_key: str = ""  # Preferred for backend writes/ingestion (bypasses RLS)
    supabase_parent_table: str = "ptit_parent_chunks"
    supabase_child_table: str = "ptit_child_chunks"
    vector_dim: int = 384

    # Paths
    database_path: str = "../data/app.db"
    data_raw_dir: str = "../data/raw"
    data_processed_dir: str = "../data/processed"
    data_uploads_dir: str = "../data/uploads"
    golden_dataset_path: str = "../data/golden/ptit_golden_dataset.jsonl"
    eval_results_dir: str = "../eval/results"

    # RAG Hyperparameters
    top_k_retrieval: int = 12
    top_k_rerank: int = 5
    rerank_abstention_threshold: float = 0.16
    semantic_cache_ttl_seconds: int = 3600
    max_multi_hop_iterations: int = 2
    llm_default_timeout_seconds: float = 25.0

    # Observability (Arize Phoenix / OpenTelemetry)
    phoenix_enabled: bool = True
    phoenix_collector_endpoint: str = "http://localhost:6006/v1/traces"
    phoenix_public_url: str = "http://localhost:6006"

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def resolve_path(self, raw_path: str) -> Path:
        p = Path(raw_path)
        if p.is_absolute():
            return p
        base = Path(__file__).resolve().parents[2]  # backend/
        return (base / p).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()
