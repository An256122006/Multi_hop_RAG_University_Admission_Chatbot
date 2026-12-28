"""Incremental Offline Ingestion Pipeline (Docs -> Parent-Child Chunks -> Supabase pgvector + Storage + Graph)."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from pathlib import Path

from app.core.database import Database
from app.core.supabase_client import SupabaseAdminClient
from app.ingestion.chunker import ChunkRecord, chunk_document
from app.ingestion.graph_builder import build_knowledge_graph
from app.ingestion.ocr import VisionOCR
from app.ingestion.parsers import (
    SUPPORTED_EXTENSIONS,
    DocumentExtractionError,
    compute_file_checksum,
    parse_document,
)
from app.models.schemas import IngestSummaryOut
from app.rag.graph_rag import GraphRAGRetriever
from app.rag.vector_store import HybridVectorStore, ParentDocumentStore

logger = logging.getLogger(__name__)

__all__ = ["SUPPORTED_EXTENSIONS", "DocumentExtractionError", "IngestionPipeline"]

MIN_DOCUMENT_CHARS = 20


class IngestionPipeline:
    """Runs full or checksum-based incremental indexing with 100% Supabase persistence when configured."""

    def __init__(
        self,
        db: Database,
        vector_store: HybridVectorStore,
        parent_store: ParentDocumentStore,
        graph_retriever: GraphRAGRetriever,
        raw_dir: Path,
        uploads_dir: Path,
        processed_dir: Path,
        sb: SupabaseAdminClient | None = None,
        documents_bucket: str = "documents",
        ocr: VisionOCR | None = None,
    ) -> None:
        self.db = db
        self.ocr = ocr
        self.sb = sb or SupabaseAdminClient()
        self.documents_bucket = documents_bucket
        self.vector_store = vector_store
        self.parent_store = parent_store
        self.graph_retriever = graph_retriever
        self.raw_dir = raw_dir
        self.uploads_dir = uploads_dir
        self.processed_dir = processed_dir
        self.graph_path = processed_dir / "ptit_knowledge_graph.json"

        self.raw_dir.mkdir(parents=True, exist_ok=True)
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        if not self.sb.enabled:
            self.processed_dir.mkdir(parents=True, exist_ok=True)

    def _discover_files(self) -> list[Path]:
        files: list[Path] = []
        for directory in (self.raw_dir, self.uploads_dir):
            if not directory.exists():
                continue
            for p in sorted(directory.iterdir()):
                if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS:
                    files.append(p)
        return files

    def _get_existing_checksums(self) -> dict[str, str]:
        if self.sb.enabled:
            rows = self.sb.select("indexed_documents", {"select": "source_path,checksum"})
            return {str(r["source_path"]): str(r["checksum"]) for r in rows}
        with self.db.connect() as conn:
            rows = conn.execute("SELECT source_path, checksum FROM indexed_documents").fetchall()
        return {str(r["source_path"]): str(r["checksum"]) for r in rows}

    def _upsert_document_record(
        self,
        *,
        doc_id: str,
        doc_title: str,
        doc_type: str,
        academic_year: str,
        source_path: str,
        storage_path: str | None,
        source_url: str,
        checksum: str,
        page_count: int,
        parent_chunk_count: int,
        child_chunk_count: int,
        indexed_at: str,
    ) -> None:
        if self.sb.enabled:
            self.sb.insert(
                "indexed_documents",
                {
                    "doc_id": doc_id,
                    "doc_title": doc_title,
                    "doc_type": doc_type,
                    "academic_year": academic_year,
                    "source_path": source_path,
                    "storage_path": storage_path,
                    "source_url": source_url or None,
                    "checksum": checksum,
                    "page_count": page_count,
                    "parent_chunk_count": parent_chunk_count,
                    "child_chunk_count": child_chunk_count,
                    "index_status": "indexed",
                    "error_message": None,
                    "indexed_at": indexed_at,
                },
                upsert=True,
                on_conflict="doc_id",
                returning=False,
            )
            return

        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO indexed_documents (
                    doc_id, doc_title, doc_type, academic_year,
                    source_path, source_url, checksum, page_count,
                    parent_chunk_count, child_chunk_count, index_status, error_message, indexed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'indexed', NULL, ?)
                ON CONFLICT(doc_id) DO UPDATE SET
                    doc_title=excluded.doc_title,
                    doc_type=excluded.doc_type,
                    academic_year=excluded.academic_year,
                    source_path=excluded.source_path,
                    source_url=excluded.source_url,
                    checksum=excluded.checksum,
                    page_count=excluded.page_count,
                    parent_chunk_count=excluded.parent_chunk_count,
                    child_chunk_count=excluded.child_chunk_count,
                    index_status='indexed',
                    error_message=NULL,
                    indexed_at=excluded.indexed_at
                """,
                (
                    doc_id,
                    doc_title,
                    doc_type,
                    academic_year,
                    source_path,
                    source_url,
                    checksum,
                    page_count,
                    parent_chunk_count,
                    child_chunk_count,
                    indexed_at,
                ),
            )

    def _rebuild_and_persist_graph(self) -> None:
        parent_records = [
            ChunkRecord(
                chunk_id=p["chunk_id"],
                parent_id=p["parent_id"],
                level="parent",
                text=p["text"],
                doc_id=p["doc_id"],
                doc_title=p["doc_title"],
                doc_type=p["doc_type"],
                academic_year=p["academic_year"],
                section_hierarchy=p["section_hierarchy"],
                page_number=p["page_number"],
                content_type=p["content_type"],
                source_url=p["source_url"],
            )
            for p in self.parent_store.list_all()
        ]
        graph = build_knowledge_graph(parent_records)
        self.graph_retriever.persist_graph(graph)

    def ingest_all(self, force: bool = False) -> IngestSummaryOut:
        t0 = time.perf_counter()
        files = self._discover_files()
        existing = {} if force else self._get_existing_checksums()

        if force:
            self.vector_store.recreate_collection()
            self.parent_store._parents = {}
            self.parent_store.save()
            if self.sb.enabled:
                self.sb.delete("indexed_documents", {"doc_id": "not.is.null"})
            else:
                with self.db.connect() as conn:
                    conn.execute("DELETE FROM indexed_documents")

        all_parsed = []
        processed = 0
        skipped = 0

        store_empty = self.vector_store.count() == 0
        for path in files:
            checksum = compute_file_checksum(path)
            if not force and not store_empty and existing.get(str(path)) == checksum:
                skipped += 1
                continue
            try:
                parsed = parse_document(path, ocr=self.ocr)
                if parsed.total_chars < MIN_DOCUMENT_CHARS:
                    logger.warning("Skipping %s: no extractable text", path.name)
                    continue
                all_parsed.append(parsed)
                processed += 1
            except Exception as exc:
                logger.error("Failed to parse %s: %s", path.name, exc)

        all_children: list[ChunkRecord] = []
        all_parents_new: list[ChunkRecord] = []
        per_doc_counts: dict[str, tuple[int, int]] = {}

        for doc in all_parsed:
            parents, children = chunk_document(doc)
            per_doc_counts[doc.doc_id] = (len(parents), len(children))
            all_parents_new.extend(parents)
            all_children.extend(children)

        if all_children:
            corpus_texts = [p.get("text", "") for p in self.parent_store.list_all()] + [
                c.text for c in all_children
            ]
            self.vector_store.sparse_encoder.fit(corpus_texts)

            for doc in all_parsed:
                self.vector_store.delete_by_doc(doc.doc_id)
                self.parent_store.delete_by_doc(doc.doc_id)

            self.parent_store.upsert_many(all_parents_new)
            self.vector_store.upsert_parents(all_parents_new)
            self.vector_store.upsert_children(all_children)

            now = datetime.now(timezone.utc).isoformat()
            for doc in all_parsed:
                p_cnt, c_cnt = per_doc_counts[doc.doc_id]
                self._upsert_document_record(
                    doc_id=doc.doc_id,
                    doc_title=doc.doc_title,
                    doc_type=doc.doc_type,
                    academic_year=doc.academic_year,
                    source_path=doc.source_path,
                    storage_path=None,
                    source_url=doc.source_url,
                    checksum=doc.checksum,
                    page_count=len(doc.pages),
                    parent_chunk_count=p_cnt,
                    child_chunk_count=c_cnt,
                    indexed_at=now,
                )
        else:
            existing_texts = [p.get("text", "") for p in self.parent_store.list_all()]
            if existing_texts:
                self.vector_store.sparse_encoder.fit(existing_texts)

        if processed > 0 or not self.graph_retriever.has_persisted_graph():
            self._rebuild_and_persist_graph()
        else:
            self.graph_retriever.reload()

        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        return IngestSummaryOut(
            documents_processed=processed,
            documents_skipped=skipped,
            total_parent_chunks=len(self.parent_store.list_all()),
            total_child_chunks=self.vector_store.count(),
            graph_nodes=self.graph_retriever.graph.number_of_nodes(),
            graph_edges=self.graph_retriever.graph.number_of_edges(),
            elapsed_ms=elapsed_ms,
        )

    def ingest_single_file(
        self,
        path: Path,
        overrides: dict[str, str] | None = None,
        *,
        raw_bytes: bytes | None = None,
        content_type: str = "application/octet-stream",
    ) -> IngestSummaryOut:
        t0 = time.perf_counter()
        parsed = parse_document(path, overrides=overrides, ocr=self.ocr)
        parents, children = chunk_document(parsed)
        if parsed.total_chars < MIN_DOCUMENT_CHARS or not children:
            raise DocumentExtractionError(
                f"Không trích xuất được nội dung chữ từ tệp '{path.name}'. "
                "Tệp có thể rỗng, bị hỏng hoặc chỉ chứa hình ảnh không đọc được."
            )

        # Persist uploaded/replaced source file into Supabase Storage `documents` bucket
        storage_path: str | None = None
        if self.sb.enabled:
            try:
                file_bytes = raw_bytes if raw_bytes is not None else path.read_bytes()
                object_key = f"{parsed.doc_id}/{path.name}"
                storage_path = self.sb.upload_file(
                    self.documents_bucket,
                    object_key,
                    file_bytes,
                    content_type=content_type or "application/octet-stream",
                    upsert=True,
                )
            except Exception as exc:
                logger.warning("Supabase Storage upload for %s failed: %s", parsed.doc_id, exc)

        self.vector_store.delete_by_doc(parsed.doc_id)
        self.parent_store.delete_by_doc(parsed.doc_id)

        corpus_texts = [p.get("text", "") for p in self.parent_store.list_all()] + [
            c.text for c in children
        ]
        self.vector_store.sparse_encoder.fit(corpus_texts)
        self.parent_store.upsert_many(parents)
        self.vector_store.upsert_parents(parents)
        self.vector_store.upsert_children(children)

        now = datetime.now(timezone.utc).isoformat()
        self._upsert_document_record(
            doc_id=parsed.doc_id,
            doc_title=parsed.doc_title,
            doc_type=parsed.doc_type,
            academic_year=parsed.academic_year,
            source_path=f"supabase://{self.documents_bucket}/{storage_path}" if storage_path else parsed.source_path,
            storage_path=storage_path,
            source_url=parsed.source_url,
            checksum=parsed.checksum,
            page_count=len(parsed.pages),
            parent_chunk_count=len(parents),
            child_chunk_count=len(children),
            indexed_at=now,
        )

        # Clean temporary local copy once persisted in Supabase Storage
        if storage_path and self.uploads_dir.resolve() in path.resolve().parents:
            try:
                path.unlink(missing_ok=True)
            except Exception:
                pass

        self._rebuild_and_persist_graph()

        return IngestSummaryOut(
            documents_processed=1,
            documents_skipped=0,
            total_parent_chunks=len(self.parent_store.list_all()),
            total_child_chunks=self.vector_store.count(),
            graph_nodes=self.graph_retriever.graph.number_of_nodes(),
            graph_edges=self.graph_retriever.graph.number_of_edges(),
            elapsed_ms=round((time.perf_counter() - t0) * 1000, 1),
            doc_id=parsed.doc_id,
            page_count=len(parsed.pages),
            extracted_chars=parsed.total_chars,
            ocr_pages=int(parsed.extra_meta.get("ocr_pages", 0) or 0),
            ocr_provider=parsed.extra_meta.get("ocr_provider") or None,
            ocr_model=parsed.extra_meta.get("ocr_model") or None,
            doc_parent_chunks=len(parents),
            doc_child_chunks=len(children),
        )

    def delete_document(self, doc_id: str) -> bool:
        storage_path: str | None = None
        source_path: str | None = None

        if self.sb.enabled:
            row = self.sb.select_one(
                "indexed_documents", {"select": "source_path,storage_path", "doc_id": f"eq.{doc_id}"}
            )
            if not row:
                return False
            storage_path = row.get("storage_path")
            source_path = row.get("source_path")
            self.sb.delete("indexed_documents", {"doc_id": f"eq.{doc_id}"})
            if storage_path:
                self.sb.delete_file(self.documents_bucket, storage_path)
        else:
            with self.db.connect() as conn:
                row = conn.execute(
                    "SELECT source_path FROM indexed_documents WHERE doc_id = ?", (doc_id,)
                ).fetchone()
                if not row:
                    return False
                source_path = str(row["source_path"])
                conn.execute("DELETE FROM indexed_documents WHERE doc_id = ?", (doc_id,))

        self.vector_store.delete_by_doc(doc_id)
        self.parent_store.delete_by_doc(doc_id)

        if source_path and not source_path.startswith("supabase://"):
            src = Path(source_path)
            try:
                if src.exists() and self.uploads_dir.resolve() in src.resolve().parents:
                    src.unlink()
            except Exception:
                pass

        self._rebuild_and_persist_graph()
        return True
