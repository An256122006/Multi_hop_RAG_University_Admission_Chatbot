"""Knowledge Graph Explorer API for visualizing PTIT Ontology & Multi-hop paths."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import AppContainer, get_container

router = APIRouter(prefix="/api/graph", tags=["Knowledge Graph"])


@router.get("")
async def get_knowledge_graph(
    search: str = "",
    container: AppContainer = Depends(get_container),
) -> dict[str, object]:
    return container.graph_retriever.export_for_ui(search=search)


@router.get("/traverse")
async def preview_graph_traversal(
    query: str,
    max_hops: int = 2,
    container: AppContainer = Depends(get_container),
) -> dict[str, object]:
    chunks, paths, seeds = container.graph_retriever.traverse(query, max_hops=min(max_hops, 3))
    return {
        "query": query,
        "matched_entities": seeds,
        "paths": paths,
        "linked_parent_chunks": [
            {
                "parent_id": c.parent_id,
                "doc_id": c.doc_id,
                "doc_title": c.doc_title,
                "section_hierarchy": c.section_hierarchy,
                "page_number": c.page_number,
                "score": c.score,
            }
            for c in chunks
        ],
    }
