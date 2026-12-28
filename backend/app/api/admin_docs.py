"""Admin Knowledge Base & Document Ingestion endpoints (Upload PDF/DOCX/MD/HTML + Replace + Re-index)."""

from __future__ import annotations

import re
import tempfile
import unicodedata
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from app.api.deps import AppContainer, get_container, require_admin
from app.ingestion.parsers import inspect_document_file
from app.ingestion.pipeline import DocumentExtractionError
from app.models.schemas import DocumentInspectOut, IndexedDocumentOut, IngestSummaryOut

router = APIRouter(
    prefix="/api/admin/documents",
    tags=["Admin — Knowledge Base & Ingestion"],
    dependencies=[Depends(require_admin)],
)

MAX_UPLOAD_BYTES = 100 * 1024 * 1024  # 100 MB


def _safe_filename(name: str) -> str:
    p = Path(name)
    trans = p.stem.replace("đ", "d").replace("Đ", "D")
    trans = unicodedata.normalize("NFKD", trans).encode("ascii", "ignore").decode("ascii")
    stem = re.sub(r"[^a-zA-Z0-9._-]+", "_", trans).strip("_") or "uploaded"
    ext = re.sub(r"[^a-zA-Z0-9.]", "", p.suffix.lower())
    return f"{stem}{ext}"


async def _ingest_upload(
    container: AppContainer,
    dest: Path,
    content: bytes,
    overrides: dict[str, str],
    content_type: str,
) -> IngestSummaryOut:
    """Run parsing (+ OCR) and indexing off the event loop; map extraction failures to HTTP 422."""
    dest.write_bytes(content)
    try:
        summary = await run_in_threadpool(
            container.ingestion_pipeline.ingest_single_file,
            dest,
            overrides=overrides,
            raw_bytes=content,
            content_type=content_type,
        )
    except DocumentExtractionError as exc:
        dest.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    container.semantic_cache.clear()
    return summary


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


@router.post("/inspect", response_model=DocumentInspectOut)
async def inspect_document_before_upload(
    file: UploadFile = File(...),
) -> DocumentInspectOut:
    """Inspect a file locally (0 AI calls) to detect whether OCR is required, optional, or not needed."""
    filename = Path(file.filename or "uploaded.txt").name
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="File tải lên rỗng.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Tệp vượt quá 100 MB.")

    suffix = Path(_safe_filename(filename)).suffix
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)

    try:
        info = await run_in_threadpool(inspect_document_file, tmp_path, filename)
    except DocumentExtractionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        tmp_path.unlink(missing_ok=True)

    return DocumentInspectOut(
        filename=info.filename,
        extension=info.extension,
        file_kind=info.file_kind,
        page_count=info.page_count,
        text_pages=info.text_pages,
        scan_pages=info.scan_pages,
        native_chars=info.native_chars,
        ocr_mode=info.ocr_mode,  # type: ignore[arg-type]
        needs_ocr=info.needs_ocr,
        summary=info.summary,
    )


@router.post("/upload", response_model=IngestSummaryOut)
async def upload_and_ingest_document(
    file: UploadFile = File(...),
    doc_id: str = Form(default=""),
    doc_title: str = Form(default=""),
    doc_type: str = Form(default="admission"),
    academic_year: str = Form(default="2025-2026"),
    source_url: str = Form(default=""),
    use_ocr: str = Form(default="auto"),
    ocr_provider_id: str = Form(default=""),
    container: AppContainer = Depends(get_container),
) -> IngestSummaryOut:
    filename = Path(file.filename or "uploaded.txt").name
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="File tải lên rỗng.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Tệp vượt quá 100 MB.")
    dest = container.ingestion_pipeline.uploads_dir / _safe_filename(filename)

    overrides = {
        "doc_id": doc_id.strip(),
        "doc_title": doc_title.strip(),
        "doc_type": doc_type.strip(),
        "academic_year": academic_year.strip(),
        "source_url": source_url.strip(),
        "use_ocr": use_ocr.strip() or "auto",
        "ocr_provider_id": ocr_provider_id.strip(),
    }
    return await _ingest_upload(
        container, dest, content, overrides, file.content_type or "application/octet-stream"
    )


@router.post("/{doc_id}/replace", response_model=IngestSummaryOut)
async def replace_existing_document(
    doc_id: str,
    file: UploadFile = File(...),
    doc_title: str = Form(default=""),
    doc_type: str = Form(default=""),
    academic_year: str = Form(default=""),
    source_url: str = Form(default=""),
    use_ocr: str = Form(default="auto"),
    ocr_provider_id: str = Form(default=""),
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
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="File thay thế rỗng.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Tệp vượt quá 100 MB.")
    dest = container.ingestion_pipeline.uploads_dir / _safe_filename(f"{doc_id}_{filename}")

    overrides = {
        "doc_id": doc_id,
        "doc_title": doc_title.strip() or str(existing["doc_title"]),
        "doc_type": doc_type.strip() or str(existing["doc_type"]),
        "academic_year": academic_year.strip() or str(existing["academic_year"]),
        "source_url": source_url.strip() or str(existing.get("source_url") or ""),
        "use_ocr": use_ocr.strip() or "auto",
        "ocr_provider_id": ocr_provider_id.strip(),
    }
    return await _ingest_upload(
        container, dest, content, overrides, file.content_type or "application/octet-stream"
    )


@router.post("/reindex", response_model=IngestSummaryOut)
async def trigger_reindex(
    force: bool = False,
    container: AppContainer = Depends(get_container),
) -> IngestSummaryOut:
    summary = await run_in_threadpool(container.ingestion_pipeline.ingest_all, force)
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
