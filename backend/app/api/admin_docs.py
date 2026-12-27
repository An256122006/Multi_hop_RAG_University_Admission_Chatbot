"""Admin Knowledge Base & Document Ingestion endpoints (Upload PDF/DOCX/MD/HTML + Replace + Re-index)."""

from __future__ import annotations

import re
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.api.deps import AppContainer, get_container, require_admin
from app.ingestion.pipeline import SUPPORTED_EXTENSIONS
from app.models.schemas import IndexedDocumentOut, IngestSummaryOut

router = APIRouter(
    prefix="/api/admin/documents",
    tags=["Admin — Knowledge Base & Ingestion"],
    dependencies=[Depends(require_admin)],
)


@router.get("", response_model=list[IndexedDocumentOut])
async def list_documents(
    container: AppContainer = Depends(get_container),
) -> list[IndexedDocumentOut]:
    if container.sb.enabled:
        rows = container.sb.select("indexed_documents", {"order": "indexed_at.desc"})
        return [IndexedDocumentOut(**r) for r in rows]
    with container.db.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM indexed_documents ORDER BY indexed_at DESC"
        ).fetchall()
    return [IndexedDocumentOut(**dict(r)) for r in rows]


@router.post("/upload", response_model=IngestSummaryOut)
async def upload_and_ingest_document(
    file: UploadFile = File(...),
    doc_id: str = Form(default=""),
    doc_title: str = Form(default=""),
    doc_type: str = Form(default="admission"),
    academic_year: str = Form(default="2025-2026"),
    source_url: str = Form(default=""),
    container: AppContainer = Depends(get_container),
) -> IngestSummaryOut:
    filename = Path(file.filename or "uploaded.txt").name
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Định dạng '{ext}' chưa hỗ trợ. Chấp nhận: {sorted(SUPPORTED_EXTENSIONS)}",
        )

    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", filename)
    dest = container.ingestion_pipeline.uploads_dir / safe_name
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="File tải lên rỗng.")
    dest.write_bytes(content)

    overrides = {
        "doc_id": doc_id.strip(),
        "doc_title": doc_title.strip(),
        "doc_type": doc_type.strip(),
        "academic_year": academic_year.strip(),
        "source_url": source_url.strip(),
    }
    summary = container.ingestion_pipeline.ingest_single_file(
        dest,
        overrides=overrides,
        raw_bytes=content,
        content_type=file.content_type or "application/octet-stream",
    )
    container.semantic_cache.clear()
    return summary


@router.post("/{doc_id}/replace", response_model=IngestSummaryOut)
async def replace_existing_document(
    doc_id: str,
    file: UploadFile = File(...),
    doc_title: str = Form(default=""),
    doc_type: str = Form(default=""),
    academic_year: str = Form(default=""),
    source_url: str = Form(default=""),
    container: AppContainer = Depends(get_container),
) -> IngestSummaryOut:
    """Replace an existing document's file in-place and re-index its chunks into Supabase & GraphRAG."""
    existing: dict | None = None
    if container.sb.enabled:
        existing = container.sb.select_one("indexed_documents", {"doc_id": f"eq.{doc_id}"})
    else:
        with container.db.connect() as conn:
            r = conn.execute(
                "SELECT * FROM indexed_documents WHERE doc_id = ?", (doc_id,)
            ).fetchone()
            existing = dict(r) if r else None

    if not existing:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy văn bản mã '{doc_id}'.")

    filename = Path(file.filename or f"{doc_id}.md").name
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Định dạng '{ext}' chưa hỗ trợ. Chấp nhận: {sorted(SUPPORTED_EXTENSIONS)}",
        )

    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", f"{doc_id}_{filename}")
    dest = container.ingestion_pipeline.uploads_dir / safe_name
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="File thay thế rỗng.")
    dest.write_bytes(content)

    overrides = {
        "doc_id": doc_id,
        "doc_title": doc_title.strip() or str(existing["doc_title"]),
        "doc_type": doc_type.strip() or str(existing["doc_type"]),
        "academic_year": academic_year.strip() or str(existing["academic_year"]),
        "source_url": source_url.strip() or str(existing.get("source_url") or ""),
    }
    summary = container.ingestion_pipeline.ingest_single_file(
        dest,
        overrides=overrides,
        raw_bytes=content,
        content_type=file.content_type or "application/octet-stream",
    )
    container.semantic_cache.clear()
    return summary


@router.post("/reindex", response_model=IngestSummaryOut)
async def trigger_reindex(
    force: bool = False,
    container: AppContainer = Depends(get_container),
) -> IngestSummaryOut:
    summary = container.ingestion_pipeline.ingest_all(force=force)
    container.semantic_cache.clear()
    return summary


@router.get("/{doc_id}/chunks")
async def preview_document_chunks(
    doc_id: str,
    container: AppContainer = Depends(get_container),
) -> dict[str, object]:
    chunks = container.parent_store.list_by_doc(doc_id)
    if not chunks:
        raise HTTPException(status_code=404, detail="Document chunks not found")
    return {"doc_id": doc_id, "count": len(chunks), "parent_chunks": chunks}


@router.delete("/{doc_id}")
async def delete_document(
    doc_id: str,
    container: AppContainer = Depends(get_container),
) -> dict[str, object]:
    ok = container.ingestion_pipeline.delete_document(doc_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Document not found")
    container.semantic_cache.clear()
    return {"ok": True, "deleted_doc_id": doc_id}
