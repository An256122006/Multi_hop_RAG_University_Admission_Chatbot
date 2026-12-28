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


class _FakeOCR:
    available = True

    def __init__(self, reply: str = "# Quyết định tuyển sinh 2026\nChỉ tiêu ngành CNTT là 700 sinh viên."):
        self.reply = reply
        self.calls = 0

    def transcribe_images(self, images: list[bytes]) -> list[str]:
        self.calls += len(images)
        return [self.reply for _ in images]


def test_universal_parsers_and_ocr(tmp_path: Path):
    import fitz
    import openpyxl
    import pytest
    from docx import Document
    from PIL import Image
    from pptx import Presentation

    from app.ingestion.parsers import DocumentExtractionError

    # 1. DOCX
    docx_p = tmp_path / "thong_bao.docx"
    d = Document()
    d.add_heading("Quy định học phí 2026", level=1)
    d.add_paragraph("Học phí tín chỉ dự kiến 1.100.000 đồng.")
    t = d.add_table(rows=2, cols=2)
    t.cell(0, 0).text = "Ngành"
    t.cell(0, 1).text = "Chỉ tiêu"
    t.cell(1, 0).text = "CNTT"
    t.cell(1, 1).text = "700"
    d.save(str(docx_p))
    parsed_docx = parse_document(docx_p)
    assert "Quy định học phí 2026" in parsed_docx.pages[0].content
    assert "| CNTT | 700 |" in parsed_docx.pages[0].content

    # 2. PPTX
    pptx_p = tmp_path / "gioi_thieu.pptx"
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = "Giới thiệu PTIT"
    slide.placeholders[1].text = "Học viện Công nghệ Bưu chính Viễn thông."
    prs.save(str(pptx_p))
    parsed_pptx = parse_document(pptx_p)
    assert "Giới thiệu PTIT" in parsed_pptx.pages[0].content
    assert "Bưu chính Viễn thông" in parsed_pptx.pages[0].content

    # 3. XLSX
    xlsx_p = tmp_path / "diem_chuan.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "2025"
    ws.append(["Ngành", "Điểm chuẩn"])
    ws.append(["Khoa học máy tính", 26.5])
    wb.save(str(xlsx_p))
    parsed_xlsx = parse_document(xlsx_p)
    assert "Trang tính: 2025" in parsed_xlsx.pages[0].content
    assert "| Khoa học máy tính | 26.5 |" in parsed_xlsx.pages[0].content

    # 4. CSV, JSON, RTF, unknown text extension
    csv_p = tmp_path / "hoc_bong.csv"
    csv_p.write_text("Loại,Mức hỗ trợ\nXuất sắc,100%\n", encoding="utf-8")
    assert "| Xuất sắc | 100% |" in parse_document(csv_p).pages[0].content

    json_p = tmp_path / "info.json"
    json_p.write_text('{"truong": "PTIT", "nam": 2026}', encoding="utf-8")
    assert '"truong": "PTIT"' in parse_document(json_p).pages[0].content

    rtf_p = tmp_path / "note.rtf"
    rtf_p.write_text(r"{\rtf1\ansi Thong bao xet tuyen 2026}", encoding="utf-8")
    assert "Thong bao xet tuyen 2026" in parse_document(rtf_p).pages[0].content

    unknown_txt = tmp_path / "notes.customext"
    unknown_txt.write_text("Thông tin học vụ PTIT năm 2026.", encoding="utf-8")
    assert "Thông tin học vụ" in parse_document(unknown_txt).pages[0].content

    # 5. Image OCR
    img_p = tmp_path / "scan_page.png"
    Image.new("RGB", (200, 100), color="white").save(str(img_p))
    ocr = _FakeOCR()
    parsed_img = parse_document(img_p, ocr=ocr)
    assert ocr.calls == 1
    assert "Chỉ tiêu ngành CNTT" in parsed_img.pages[0].content
    assert parsed_img.extra_meta["ocr_pages"] == 1

    # 6. Scanned (image-only) PDF triggers OCR; without OCR it fails cleanly
    scanned_pdf = tmp_path / "scanned.pdf"
    pdf = fitz.open()
    page = pdf.new_page(width=200, height=200)
    page.insert_image(fitz.Rect(10, 10, 190, 190), filename=str(img_p))
    pdf.save(str(scanned_pdf))
    pdf.close()

    ocr2 = _FakeOCR()
    parsed_scan = parse_document(scanned_pdf, ocr=ocr2)
    assert ocr2.calls == 1
    assert parsed_scan.total_chars > 30
    parents, children = chunk_document(parsed_scan)
    assert len(parents) >= 1 and len(children) >= 1

    with pytest.raises(DocumentExtractionError):
        parse_document(scanned_pdf, ocr=None)

    # 7. Batch OCR marker splitting & 429 Retry-After / daily-quota detection
    from app.ingestion.ocr import _extract_retry_seconds, _is_daily_quota_error, _split_batch_response

    split = _split_batch_response("===PAGE_1===\nTrang mot\n===PAGE_2===\nTrang hai\n", 2)
    assert split == ["Trang mot", "Trang hai"]
    assert _split_batch_response("No markers here", 2) is None
    assert _extract_retry_seconds(RuntimeError("Please retry in 5.5s."), 0) >= 6.5
    assert _is_daily_quota_error(RuntimeError("GenerateRequestsPerDayPerProjectPerModel retryDelay: '52523s'"))
    assert not _is_daily_quota_error(RuntimeError("Please retry in 5.5s."))


def test_vision_ocr_supports_any_multimodal_model_and_failover():
    import io
    from types import SimpleNamespace

    import httpx
    from openai import BadRequestError
    from PIL import Image

    from app.ingestion.ocr import VisionOCR
    from app.llm.provider_store import ActiveProviderConfig

    def _make_png() -> bytes:
        buf = io.BytesIO()
        Image.new("RGB", (60, 40), color="white").save(buf, format="PNG")
        return buf.getvalue()

    text_only_cfg = ActiveProviderConfig(
        id="p-text",
        name="Groq Text Only",
        provider_type="groq",
        base_url="https://api.groq.com/openai/v1",
        model_name="llama-3.3-70b-versatile",
        api_key="k1",
        priority=1,
        timeout_seconds=30.0,
        status="healthy",
        consecutive_failures=0,
    )
    refusal_cfg = ActiveProviderConfig(
        id="p-refuse",
        name="Custom Proxy Text",
        provider_type="custom",
        base_url="https://custom.local/v1",
        model_name="some-gateway-model",
        api_key="k2",
        priority=2,
        timeout_seconds=30.0,
        status="healthy",
        consecutive_failures=0,
    )
    llama4_vision_cfg = ActiveProviderConfig(
        id="p-llama4",
        name="Groq Llama 4 Scout",
        provider_type="groq",
        base_url="https://api.groq.com/openai/v1",
        model_name="meta-llama/llama-4-scout-17b-16e-instruct",
        api_key="k3",
        priority=3,
        timeout_seconds=30.0,
        status="healthy",
        consecutive_failures=0,
    )

    class _StubProviderStore:
        def get_candidate_chain(self, preferred_provider_id: str | None = None):
            chain = [text_only_cfg, refusal_cfg, llama4_vision_cfg]
            if preferred_provider_id:
                chain = [c for c in chain if c.id == preferred_provider_id] + [
                    c for c in chain if c.id != preferred_provider_id
                ]
            return chain

    calls: list[tuple[str, int]] = []

    class _FakeCompletions:
        def __init__(self, cfg: ActiveProviderConfig) -> None:
            self.cfg = cfg

        def create(self, *, model: str, messages: list[dict], **kwargs):
            n_imgs = sum(1 for part in messages[0]["content"] if part.get("type") == "image_url")
            calls.append((self.cfg.id, n_imgs))
            if self.cfg.id == "p-text":
                req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
                resp = httpx.Response(400, request=req, json={"error": {"message": "This model does not support image input"}})
                raise BadRequestError("This model does not support image input", response=resp, body=None)
            if self.cfg.id == "p-refuse":
                return SimpleNamespace(
                    choices=[SimpleNamespace(message=SimpleNamespace(content="Xin lỗi, tôi không thể xem hình ảnh."))]
                )
            # Simulate a vision model that only accepts 1 image per call
            if n_imgs > 1:
                req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
                resp = httpx.Response(400, request=req, json={"error": {"message": "Maximum of 1 image allowed per request"}})
                raise BadRequestError("Maximum of 1 image allowed per request", response=resp, body=None)
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=f"Trang đọc bởi {model}"))]
            )

    ocr = VisionOCR(_StubProviderStore(), max_workers=1, pages_per_batch=3)  # type: ignore[arg-type]
    ocr._client = lambda cfg: SimpleNamespace(chat=SimpleNamespace(completions=_FakeCompletions(cfg)))  # type: ignore[method-assign]

    # All 3 providers are candidates (none filtered out by Gemini whitelist)
    assert [c.id for c in ocr._candidates()] == ["p-text", "p-refuse", "p-llama4"]

    # Transcribe 2 images: skips p-text (400), skips p-refuse (refusal text), falls back to 1-image mode on p-llama4!
    texts, prov_name, model_name = ocr.transcribe_images_with_meta([_make_png(), _make_png()])
    assert texts == [
        "Trang đọc bởi meta-llama/llama-4-scout-17b-16e-instruct",
        "Trang đọc bởi meta-llama/llama-4-scout-17b-16e-instruct",
    ]
    assert prov_name == "Groq Llama 4 Scout"
    assert model_name == "meta-llama/llama-4-scout-17b-16e-instruct"
    # p-text and p-refuse were each tried only once, never retried after being marked non-vision
    assert sum(1 for cid, _ in calls if cid == "p-text") == 1
    assert sum(1 for cid, _ in calls if cid == "p-refuse") == 1

    # Preferred provider selection puts chosen provider first
    calls.clear()
    texts2, prov_name2, _ = ocr.transcribe_images_with_meta([_make_png()], preferred_provider_id="p-llama4")
    assert len(texts2) == 1
    assert prov_name2 == "Groq Llama 4 Scout"
    assert calls == [("p-llama4", 1)]


def test_inspect_and_selective_ocr_routing(tmp_path: Path):
    import fitz
    from PIL import Image

    from app.ingestion.parsers import inspect_document_file

    # 1. Pure text PDF -> ocr_mode="none", NEVER invokes OCR
    text_pdf = tmp_path / "text_only.pdf"
    doc = fitz.open()
    p1 = doc.new_page()
    p1.insert_text((72, 72), "Quy che dao tao dai hoc he chinh quy PTIT nam 2026 ap dung cho moi sinh vien.")
    doc.save(str(text_pdf))
    doc.close()

    info_text = inspect_document_file(text_pdf)
    assert info_text.ocr_mode == "none"
    assert info_text.needs_ocr is False
    assert info_text.text_pages == 1 and info_text.scan_pages == 0

    spy_ocr = _FakeOCR()
    parsed_text = parse_document(text_pdf, ocr=spy_ocr)
    assert spy_ocr.calls == 0
    assert parsed_text.extra_meta["ocr_pages"] == 0
    assert "Quy che dao tao" in parsed_text.pages[0].content

    # 2. Mixed PDF (2 text pages + 1 scanned cover image) -> ocr_mode="optional", succeeds even WITHOUT OCR!
    img_p = tmp_path / "cover.png"
    Image.new("RGB", (200, 200), color="white").save(str(img_p))
    mixed_pdf = tmp_path / "mixed.pdf"
    doc2 = fitz.open()
    pg1 = doc2.new_page(width=200, height=200)
    pg1.insert_image(fitz.Rect(10, 10, 190, 190), filename=str(img_p))
    pg2 = doc2.new_page()
    pg2.insert_text((72, 72), "Dieu 1: Pham vi dieu chinh va doi tuong ap dung quy dinh dao tao tu xa PTIT.")
    pg3 = doc2.new_page()
    pg3.insert_text((72, 72), "Dieu 2: Chuong trinh dao tao tin chi va dieu kien tot nghiep dai hoc.")
    doc2.save(str(mixed_pdf))
    doc2.close()

    info_mixed = inspect_document_file(mixed_pdf)
    assert info_mixed.ocr_mode == "optional"
    assert info_mixed.text_pages == 2 and info_mixed.scan_pages == 1
    assert info_mixed.needs_ocr is False

    # Auto mode skips OCR when majority is native text (does NOT fail even when ocr=None!)
    parsed_mixed_auto = parse_document(mixed_pdf, overrides={"use_ocr": "auto"}, ocr=None)
    assert parsed_mixed_auto.extra_meta["ocr_pages"] == 0
    by_page = {p.page_number: p.content for p in parsed_mixed_auto.pages}
    assert "Dieu 1" in by_page[2]
    assert "Dieu 2" in by_page[3]

    # Explicit use_ocr="on" on mixed PDF is best-effort: keeps native text even if ocr=None
    parsed_mixed_best_effort = parse_document(mixed_pdf, overrides={"use_ocr": "on"}, ocr=None)
    by_page_be = {p.page_number: p.content for p in parsed_mixed_best_effort.pages}
    assert "Dieu 2" in by_page_be[3]

    # Explicit use_ocr="on" with a working OCR enriches the scanned page too
    spy_ocr2 = _FakeOCR("# Trang bia quy dinh dao tao tu xa")
    parsed_mixed_with_ocr = parse_document(mixed_pdf, overrides={"use_ocr": "on"}, ocr=spy_ocr2)
    assert spy_ocr2.calls == 1
    assert parsed_mixed_with_ocr.extra_meta["ocr_pages"] == 1
    by_page_ocr = {p.page_number: p.content for p in parsed_mixed_with_ocr.pages}
    assert "Trang bia" in by_page_ocr[1]

    # 3. Pure scanned PDF & Image -> ocr_mode="required"
    scan_pdf = tmp_path / "pure_scan.pdf"
    doc3 = fitz.open()
    pg = doc3.new_page(width=200, height=200)
    pg.insert_image(fitz.Rect(10, 10, 190, 190), filename=str(img_p))
    doc3.save(str(scan_pdf))
    doc3.close()

    info_scan = inspect_document_file(scan_pdf)
    assert info_scan.ocr_mode == "required" and info_scan.needs_ocr is True

    info_img = inspect_document_file(img_p)
    assert info_img.ocr_mode == "required" and info_img.needs_ocr is True

    # 4. Plain markdown / CSV -> ocr_mode="none"
    md_p = tmp_path / "plain.md"
    md_p.write_text("# Thong bao\nNoi dung chinh thuc PTIT.", encoding="utf-8")
    info_md = inspect_document_file(md_p)
    assert info_md.ocr_mode == "none" and info_md.needs_ocr is False
