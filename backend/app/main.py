"""FastAPI application entrypoint & lifespan bootstrapper (100% Supabase-first)."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import admin_docs, admin_providers, admin_users, analytics, auth, chat, graph
from app.api.deps import AppContainer
from app.core.config import Settings, get_settings
from app.core.database import Database
from app.core.security import KeyCipher
from app.core.supabase_client import SupabaseAdminClient
from app.core.telemetry import init_telemetry
from app.ingestion.ocr import VisionOCR
from app.ingestion.pipeline import IngestionPipeline
from app.llm.provider_store import LLMProviderStore
from app.llm.router import ResilientLLMRouter
from app.rag.embeddings import BM25SparseEncoder, DenseEmbedder
from app.rag.graph_rag import GraphRAGRetriever
from app.rag.reranker import Reranker
from app.rag.semantic_cache import SemanticCache
from app.rag.vector_store import HybridVectorStore, ParentDocumentStore
from app.rag.workflow import MultiHopRAGWorkflow
from app.services.auth_service import AuthService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


def build_container(settings: Settings) -> AppContainer:
    sb = SupabaseAdminClient(
        supabase_url=settings.supabase_url,
        service_role_key=settings.supabase_service_role_key,
    )
    if sb.enabled:
        logger.info("Persistence Mode: 100%% SUPABASE CLOUD (%s)", sb.url)
    else:
        logger.warning(
            "Persistence Mode: LOCAL FALLBACK (set SUPABASE_SERVICE_ROLE_KEY in .env to persist 100%% data to Supabase Cloud)"
        )

    db = Database(settings.resolve_path(settings.database_path))
    cipher = KeyCipher(settings.app_secret_key)

    auth_service = AuthService(settings, db, sb=sb)
    auth_service.seed_default_admin()

    provider_store = LLMProviderStore(db, cipher, sb=sb)
    provider_store.seed_from_settings(settings)
    llm_router = ResilientLLMRouter(provider_store)

    processed_dir = settings.resolve_path(settings.data_processed_dir)
    parent_store = ParentDocumentStore(
        processed_dir / "parent_chunks.json",
        sb=sb,
        parent_table=settings.supabase_parent_table,
    )

    dense_embedder = DenseEmbedder(
        provider=settings.embedding_provider,
        model_name=settings.embedding_model,
        api_key=settings.openai_api_key,
    )
    sparse_encoder = BM25SparseEncoder()

    vector_store = HybridVectorStore(
        dense_embedder=dense_embedder,
        sparse_encoder=sparse_encoder,
        parent_store=parent_store,
        supabase_url=settings.supabase_url,
        supabase_key=settings.supabase_key,
        supabase_service_role_key=settings.supabase_service_role_key,
        parent_table=settings.supabase_parent_table,
        child_table=settings.supabase_child_table,
        vector_dim=settings.vector_dim,
    )

    graph_retriever = GraphRAGRetriever(
        graph_path=processed_dir / "ptit_knowledge_graph.json",
        parent_store=parent_store,
        sb=sb,
    )

    ingestion_pipeline = IngestionPipeline(
        db=db,
        vector_store=vector_store,
        parent_store=parent_store,
        graph_retriever=graph_retriever,
        raw_dir=settings.resolve_path(settings.data_raw_dir),
        uploads_dir=settings.resolve_path(settings.data_uploads_dir),
        processed_dir=processed_dir,
        sb=sb,
        documents_bucket=settings.supabase_documents_bucket,
        ocr=VisionOCR(provider_store),
    )

    reranker = Reranker(
        provider=settings.reranker_provider,
        cohere_api_key=settings.cohere_api_key,
        cohere_model=settings.cohere_rerank_model,
    )
    semantic_cache = SemanticCache(
        embedder=dense_embedder,
        ttl_seconds=settings.semantic_cache_ttl_seconds,
    )
    workflow = MultiHopRAGWorkflow(
        settings=settings,
        db=db,
        vector_store=vector_store,
        graph_retriever=graph_retriever,
        reranker=reranker,
        llm_router=llm_router,
        semantic_cache=semantic_cache,
        sb=sb,
    )

    return AppContainer(
        settings=settings,
        db=db,
        sb=sb,
        auth_service=auth_service,
        provider_store=provider_store,
        llm_router=llm_router,
        parent_store=parent_store,
        vector_store=vector_store,
        graph_retriever=graph_retriever,
        ingestion_pipeline=ingestion_pipeline,
        semantic_cache=semantic_cache,
        workflow=workflow,
    )


def create_app(custom_settings: Settings | None = None) -> FastAPI:
    settings = custom_settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_telemetry(
            service_name="ptit-multihop-rag",
            enabled=settings.phoenix_enabled,
            collector_endpoint=settings.phoenix_collector_endpoint,
        )
        container = build_container(settings)
        app.state.container = container

        summary = container.ingestion_pipeline.ingest_all(force=False)
        logger.info(
            "PTIT Knowledge Base ready [%s]: processed=%d, skipped=%d, parents=%d, children=%d, graph=%dn/%de (%.1fms)",
            container.sb.storage_mode,
            summary.documents_processed,
            summary.documents_skipped,
            summary.total_parent_chunks,
            summary.total_child_chunks,
            summary.graph_nodes,
            summary.graph_edges,
            summary.elapsed_ms,
        )
        yield

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Hệ thống Chatbot Tư vấn Tuyển sinh & Đào tạo PTIT sử dụng Multi-hop RAG, Hybrid Search, GraphRAG và Resilient Multi-Provider Failover (100% Supabase Persistence).",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth.router)
    app.include_router(chat.router)
    app.include_router(admin_providers.router)
    app.include_router(admin_docs.router)
    app.include_router(admin_users.router)
    app.include_router(graph.router)
    app.include_router(analytics.router)

    @app.get("/health", tags=["Health"])
    async def healthcheck() -> dict[str, object]:
        container: AppContainer = app.state.container
        providers = container.provider_store.list_providers()
        return {
            "status": "ok",
            "app": settings.app_name,
            "version": settings.app_version,
            "storage_mode": container.sb.storage_mode,
            "vector_store_mode": container.vector_store.mode,
            "indexed_chunks": container.vector_store.count(),
            "graph_nodes": container.graph_retriever.graph.number_of_nodes(),
            "healthy_llm_providers": sum(1 for p in providers if p.is_enabled and p.status == "healthy"),
        }

    return app


app = create_app()
