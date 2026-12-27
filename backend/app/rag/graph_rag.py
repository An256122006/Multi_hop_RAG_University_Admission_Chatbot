"""NetworkX Schema-Guided GraphRAG Retriever for Multi-hop PTIT Traversal."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import networkx as nx

from app.core.supabase_client import SupabaseAdminClient
from app.ingestion.graph_builder import (
    deserialize_graph,
    load_graph,
    match_entities_in_text,
    save_graph,
    serialize_graph,
)
from app.rag.vector_store import ParentDocumentStore, RetrievedChunk


class GraphRAGRetriever:
    """Traverses 1-2 hops across the PTIT Entity Ontology to pull cross-document evidence."""

    def __init__(
        self,
        graph_path: Path,
        parent_store: ParentDocumentStore,
        sb: SupabaseAdminClient | None = None,
    ) -> None:
        self.graph_path = graph_path
        self.parent_store = parent_store
        self.sb = sb
        self.graph: nx.DiGraph = nx.DiGraph()
        self.reload()

    def reload(self) -> None:
        if self.sb and self.sb.enabled:
            try:
                row = self.sb.select_one(
                    "knowledge_graph_snapshots", {"graph_key": "eq.ptit_main"}
                )
                if row and row.get("graph_json"):
                    self.graph = deserialize_graph(row["graph_json"])
                    return
            except Exception:
                pass
        self.graph = load_graph(self.graph_path)

    def persist_graph(self, graph: nx.DiGraph) -> None:
        self.graph = graph
        if self.sb and self.sb.enabled:
            self.sb.insert(
                "knowledge_graph_snapshots",
                {
                    "graph_key": "ptit_main",
                    "node_count": graph.number_of_nodes(),
                    "edge_count": graph.number_of_edges(),
                    "graph_json": serialize_graph(graph),
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                },
                upsert=True,
                on_conflict="graph_key",
                returning=False,
            )
            return
        save_graph(graph, self.graph_path)

    def has_persisted_graph(self) -> bool:
        if self.sb and self.sb.enabled:
            return self.graph.number_of_nodes() > 0
        return self.graph_path.exists()

    def set_graph(self, graph: nx.DiGraph) -> None:
        self.graph = graph

    def traverse(
        self, query: str, max_hops: int = 2, max_chunks: int = 8
    ) -> tuple[list[RetrievedChunk], list[str], list[str]]:
        """Return (linked_parent_chunks, human_readable_paths, matched_seed_entities)."""
        if self.graph.number_of_nodes() == 0:
            return [], [], []

        seeds = [e for e in match_entities_in_text(query) if e in self.graph]
        if not seeds:
            return [], [], []

        undirected = self.graph.to_undirected(as_view=True)
        visited: dict[str, int] = {s: 0 for s in seeds}
        queue: deque[tuple[str, int]] = deque((s, 0) for s in seeds)

        chunk_scores: dict[str, float] = {}
        paths: list[str] = []

        # Collect chunks directly on seed entities
        for s in seeds:
            for cid in self.graph.nodes[s].get("chunk_ids", []):
                chunk_scores[cid] = chunk_scores.get(cid, 0.0) + 1.0

        while queue:
            node, depth = queue.popleft()
            if depth >= max_hops:
                continue

            for nbr in undirected.neighbors(node):
                if self.graph.has_edge(node, nbr):
                    edge_data = self.graph.edges[node, nbr]
                    rel = edge_data.get("relation", "RELATED")
                    desc = edge_data.get("description", "")
                    src_label = self.graph.nodes[node].get("label", node)
                    dst_label = self.graph.nodes[nbr].get("label", nbr)
                    path_str = f"{src_label} —[{rel}]→ {dst_label}" + (f" ({desc})" if desc else "")
                else:
                    edge_data = self.graph.edges[nbr, node]
                    rel = edge_data.get("relation", "RELATED")
                    desc = edge_data.get("description", "")
                    src_label = self.graph.nodes[nbr].get("label", nbr)
                    dst_label = self.graph.nodes[node].get("label", node)
                    path_str = f"{src_label} —[{rel}]→ {dst_label}" + (f" ({desc})" if desc else "")

                if path_str not in paths and len(paths) < 12:
                    paths.append(path_str)

                weight = 0.85 if depth == 0 else 0.50
                # Prioritize edges that connect to another seed entity (true multi-hop bridge!)
                if nbr in seeds:
                    weight += 0.6

                for cid in edge_data.get("chunk_ids", []):
                    chunk_scores[cid] = chunk_scores.get(cid, 0.0) + weight
                for cid in self.graph.nodes[nbr].get("chunk_ids", []):
                    chunk_scores[cid] = chunk_scores.get(cid, 0.0) + weight * 0.7

                if nbr not in visited:
                    visited[nbr] = depth + 1
                    queue.append((nbr, depth + 1))

        ranked_parent_ids = sorted(chunk_scores.keys(), key=lambda k: chunk_scores[k], reverse=True)[
            :max_chunks
        ]
        chunks: list[RetrievedChunk] = []
        for pid in ranked_parent_ids:
            parent = self.parent_store.get(pid)
            if not parent:
                continue
            chunks.append(
                RetrievedChunk(
                    chunk_id=pid,
                    parent_id=pid,
                    text=str(parent.get("text", "")),
                    parent_text=str(parent.get("text", "")),
                    doc_id=str(parent.get("doc_id", "")),
                    doc_title=str(parent.get("doc_title", "")),
                    doc_type=str(parent.get("doc_type", "")),
                    academic_year=str(parent.get("academic_year", "2025-2026")),
                    section_hierarchy=str(parent.get("section_hierarchy", "")),
                    page_number=int(parent.get("page_number", 1)),
                    content_type=str(parent.get("content_type", "text")),
                    source_url=str(parent.get("source_url", "")),
                    score=round(chunk_scores[pid], 5),
                    source_channel="graph",
                )
            )

        return chunks, paths, seeds

    def export_for_ui(self, search: str = "") -> dict[str, Any]:
        """Serialize Knowledge Graph nodes & edges for Frontend interactive explorer."""
        q = search.strip().lower()
        nodes = []
        included_ids = set()
        for nid, attrs in self.graph.nodes(data=True):
            label = str(attrs.get("label", nid))
            etype = str(attrs.get("entity_type", "Entity"))
            if q and q not in label.lower() and q not in nid.lower() and q not in etype.lower():
                continue
            included_ids.add(nid)
            nodes.append(
                {
                    "id": nid,
                    "label": label,
                    "type": etype,
                    "chunk_count": len(attrs.get("chunk_ids", [])),
                    "doc_ids": attrs.get("doc_ids", []),
                    "attributes": attrs.get("attributes", {}),
                }
            )

        edges = []
        for u, v, attrs in self.graph.edges(data=True):
            if q and u not in included_ids and v not in included_ids:
                continue
            if q:
                # Include immediate neighbors of search hits
                for end_id in (u, v):
                    if end_id not in included_ids:
                        included_ids.add(end_id)
                        n_attrs = self.graph.nodes[end_id]
                        nodes.append(
                            {
                                "id": end_id,
                                "label": str(n_attrs.get("label", end_id)),
                                "type": str(n_attrs.get("entity_type", "Entity")),
                                "chunk_count": len(n_attrs.get("chunk_ids", [])),
                                "doc_ids": n_attrs.get("doc_ids", []),
                                "attributes": n_attrs.get("attributes", {}),
                            }
                        )
            edges.append(
                {
                    "source": u,
                    "target": v,
                    "relation": attrs.get("relation", "RELATED"),
                    "description": attrs.get("description", ""),
                    "chunk_ids": attrs.get("chunk_ids", []),
                }
            )

        return {
            "stats": {
                "node_count": self.graph.number_of_nodes(),
                "edge_count": self.graph.number_of_edges(),
                "filtered_nodes": len(nodes),
                "filtered_edges": len(edges),
            },
            "nodes": nodes,
            "edges": edges,
        }
