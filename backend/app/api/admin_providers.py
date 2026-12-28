"""Admin API Key Pool & Resilient Multi-Provider Failover Management Endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import AppContainer, get_container, require_admin
from app.llm.provider_store import DEFAULT_BASE_URLS
from app.models.schemas import (
    FailoverEventOut,
    LLMProviderCreate,
    LLMProviderOut,
    LLMProviderUpdate,
    PriorityReorderItem,
    ProviderTestResult,
)

router = APIRouter(
    prefix="/api/admin/providers",
    tags=["Admin — AI Models & API Keys"],
    dependencies=[Depends(require_admin)],
)


@router.get("/presets")
async def get_provider_presets() -> dict[str, object]:
    """Quick presets for Admin UI dropdowns (OpenRouter, Groq, Gemini, OpenAI, Ollama)."""
    return {
        "presets": [
            {
                "provider_type": "openrouter",
                "label": "OpenRouter (Đa model Vision & Text: GPT, Claude, Gemini, Llama 4, Qwen VL, Mistral)",
                "base_url": DEFAULT_BASE_URLS["openrouter"],
                "recommended_models": [
                    "openai/gpt-4o-mini",
                    "meta-llama/llama-4-scout",
                    "qwen/qwen2.5-vl-72b-instruct",
                    "anthropic/claude-3.5-sonnet",
                    "mistralai/mistral-small-3.1-24b-instruct",
                    "google/gemini-2.5-flash",
                ],
            },
            {
                "provider_type": "groq",
                "label": "Groq (Siêu nhanh — Llama 4 Vision / Llama 3.3)",
                "base_url": DEFAULT_BASE_URLS["groq"],
                "recommended_models": [
                    "meta-llama/llama-4-scout-17b-16e-instruct",
                    "meta-llama/llama-4-maverick-17b-128e-instruct",
                    "llama-3.3-70b-versatile",
                    "llama-3.1-8b-instant",
                ],
            },
            {
                "provider_type": "gemini",
                "label": "Google Gemini Direct API",
                "base_url": DEFAULT_BASE_URLS["gemini"],
                "recommended_models": [
                    "gemini-3.5-flash",
                    "gemini-3.5-flash-lite",
                    "gemini-2.5-flash",
                ],
            },
            {
                "provider_type": "openai",
                "label": "OpenAI Direct API",
                "base_url": DEFAULT_BASE_URLS["openai"],
                "recommended_models": [
                    "gpt-4o-mini",
                    "gpt-4.1-mini",
                    "gpt-4o",
                ],
            },
            {
                "provider_type": "ollama",
                "label": "Ollama Self-Hosted (VPS / Local — hỗ trợ Vision & Text)",
                "base_url": DEFAULT_BASE_URLS["ollama"],
                "recommended_models": [
                    "gemma3:12b",
                    "qwen2.5vl:7b",
                    "llava:latest",
                    "llama3.1:8b",
                ],
            },
            {
                "provider_type": "custom",
                "label": "Custom OpenAI-Compatible API",
                "base_url": "",
                "recommended_models": [],
            },
        ]
    }


@router.get("", response_model=list[LLMProviderOut])
async def list_providers(
    container: AppContainer = Depends(get_container),
) -> list[LLMProviderOut]:
    return container.provider_store.list_providers()


@router.post("", response_model=LLMProviderOut, status_code=status.HTTP_201_CREATED)
async def create_provider(
    payload: LLMProviderCreate, container: AppContainer = Depends(get_container)
) -> LLMProviderOut:
    created = container.provider_store.create_provider(payload)
    container.semantic_cache.clear()
    return created


@router.patch("/{provider_id}", response_model=LLMProviderOut)
async def update_provider(
    provider_id: str,
    payload: LLMProviderUpdate,
    container: AppContainer = Depends(get_container),
) -> LLMProviderOut:
    updated = container.provider_store.update_provider(provider_id, payload)
    if not updated:
        raise HTTPException(status_code=404, detail="Provider not found")
    return updated


@router.delete("/{provider_id}")
async def delete_provider(
    provider_id: str, container: AppContainer = Depends(get_container)
) -> dict[str, object]:
    deleted = container.provider_store.delete_provider(provider_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Provider not found")
    return {"ok": True, "deleted_id": provider_id}


@router.post("/reorder", response_model=list[LLMProviderOut])
async def reorder_providers(
    items: list[PriorityReorderItem],
    container: AppContainer = Depends(get_container),
) -> list[LLMProviderOut]:
    return container.provider_store.reorder_priorities(items)


@router.post("/{provider_id}/test", response_model=ProviderTestResult)
async def test_provider_connection(
    provider_id: str, container: AppContainer = Depends(get_container)
) -> ProviderTestResult:
    return await container.llm_router.test_provider(provider_id)


@router.post("/{provider_id}/reset", response_model=LLMProviderOut)
async def reset_provider_health(
    provider_id: str, container: AppContainer = Depends(get_container)
) -> LLMProviderOut:
    out = container.provider_store.reset_health(provider_id)
    if not out:
        raise HTTPException(status_code=404, detail="Provider not found")
    return out


@router.get("/failover-events", response_model=list[FailoverEventOut])
async def get_failover_events(
    limit: int = 50, container: AppContainer = Depends(get_container)
) -> list[FailoverEventOut]:
    return container.provider_store.list_failover_events(limit=min(limit, 200))
