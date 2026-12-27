"""Tests for PTIT Document Parsing, Parent-Child Chunking, and NetworkX GraphRAG Traversal."""

from __future__ import annotations

from pathlib import Path

from app.ingestion.chunker import chunk_document
from app.ingestion.graph_builder import build_knowledge_graph, save_graph
from app.ingestion.parsers import parse_document
from app.rag.graph_rag import GraphRAGRetriever
from app.rag.vector_store import ParentDocumentStore

ROOT = Path(__file__).resolve().parents[2]


def test_parse_chunk_and_graph_multihop_ptit_corpus(tmp_path: Path):
    raw_dir = ROOT / "data" / "raw"
    all_parents = []
    all_children = []

    for md_file in sorted(raw_dir.glob("*.md")):
        parsed = parse_document(md_file)
        assert parsed.pages, f"{md_file.name} should have parsed pages"
        parents, children = chunk_document(parsed)
        assert len(parents) >= 2
        assert len(children) >= len(parents)
        all_parents.extend(parents)
        all_children.extend(children)

    # Check explicit page numbers & table summary enrichment preserved
    pages_seen = {p.page_number for p in all_parents}
    assert {1, 2, 3}.issubset(pages_seen)
    assert any("[Tóm tắt bảng" in p.text for p in all_parents)

    # Build Knowledge Graph & test Multi-hop traversal bridging IELTS 6.5 -> BAS1157 -> CNTT -> Tuition
    parent_store = ParentDocumentStore(tmp_path / "parents.json")
    parent_store.upsert_many(all_parents)

    graph = build_knowledge_graph(all_parents)
    graph_path = tmp_path / "graph.json"
    save_graph(graph, graph_path)

    retriever = GraphRAGRetriever(graph_path, parent_store)
    chunks, paths, seeds = retriever.traverse(
        "IELTS 6.5 ngành Công nghệ thông tin miễn học phần nào và học phí HK1 bao nhiêu?",
        max_hops=2,
    )

    assert "cert:IELTS_6.5" in seeds
    assert "major:7480201" in seeds
    assert len(paths) >= 3
    doc_ids = {c.doc_id for c in chunks}
    # Must pull across multiple independent PTIT documents!
    assert len(doc_ids) >= 2
