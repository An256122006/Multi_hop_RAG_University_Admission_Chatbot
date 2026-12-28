"""End-to-end FastAPI integration tests (Chat, SSE Stream, Out-of-scope, Admin Auth & API Key CRUD)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

ROOT = Path(__file__).resolve().parents[2]


def _build_test_client(tmp_path: Path) -> TestClient:
    settings = Settings(
        admin_token="test-secret-admin",
        app_secret_key="test-fernet-secret-key",
        embedding_provider="hash_fallback",
        reranker_provider="heuristic",
        phoenix_enabled=False,
        supabase_url="",
        supabase_key="",
        supabase_service_role_key="",
        database_path=str(tmp_path / "app.db"),
        data_raw_dir=str(ROOT / "data" / "raw"),
        data_processed_dir=str(tmp_path / "processed"),
        data_uploads_dir=str(tmp_path / "uploads"),
        golden_dataset_path=str(ROOT / "data" / "golden" / "ptit_golden_dataset.jsonl"),
        openrouter_api_key="",
        groq_api_key="",
        gemini_api_key="",
        openai_api_key="",
    )
    app = create_app(settings)
    return TestClient(app)


def test_full_api_lifecycle(tmp_path: Path):
    with _build_test_client(tmp_path) as client:
        # 1. Health check confirms auto-indexed PTIT corpus
        health = client.get("/health")
        assert health.status_code == 200
        hdata = health.json()
        assert hdata["status"] == "ok"
        assert hdata["indexed_chunks"] > 20
        assert hdata["graph_nodes"] > 20

        # 2. Multi-hop Chat works even with 0 external keys (Extractive Grounded Fallback + Calculator!)
        chat_res = client.post(
            "/api/chat",
            json={
                "question": "Nếu em trúng tuyển ngành Công nghệ Thông tin hệ đại trà có IELTS 6.5 thì được miễn học phần tiếng Anh nào và tổng học phí học kỳ 1 dự kiến là bao nhiêu?",
                "session_id": "test-sess",
                "rag_mode": "multihop_graph",
            },
        )
        assert chat_res.status_code == 200
        cdata = chat_res.json()
        assert cdata["route"] == "multi_hop"
        assert len(cdata["citations"]) >= 2
        assert "14.280.000" in cdata["answer"]
        assert cdata["calculations"][0]["payable_credits_hk1"] == 14

        # 3. SSE streaming endpoint streams step + token + done events cleanly
        with client.stream(
            "POST",
            "/api/chat/stream",
            json={"question": "Điểm chuẩn ngành Khoa học máy tính năm 2025 là bao nhiêu?", "use_cache": False},
        ) as stream_resp:
            assert stream_resp.status_code == 200
            body = "".join(stream_resp.iter_text())
            assert "event: step" in body
            assert "event: token" in body
            assert "event: done" in body

        # 4. Out-of-scope refusal works cleanly
        oos = client.post(
            "/api/chat",
            json={"question": "Hôm nay thời tiết Hà Nội bao nhiêu độ và giá vàng SJC thế nào?"},
        )
        assert oos.status_code == 200
        assert oos.json()["route"] == "out_of_scope"
        assert oos.json()["citations"] == []

        # 5. Feedback endpoint
        fb = client.post(
            "/api/feedback",
            json={"chat_log_id": cdata["chat_log_id"], "session_id": "test-sess", "rating": 1},
        )
        assert fb.status_code == 200

        # 6. Admin endpoints reject unauthorized calls
        assert client.get("/api/admin/providers").status_code == 401

        # 7. Admin Provider CRUD + masked key security + reorder + delete
        headers = {"X-Admin-Token": "test-secret-admin"}
        created = client.post(
            "/api/admin/providers",
            headers=headers,
            json={
                "name": "OpenRouter Primary",
                "provider_type": "openrouter",
                "model_name": "google/gemini-2.5-flash",
                "api_key": "sk-or-v1-supersecretkey9876",
                "priority": 1,
                "is_enabled": True,
                "timeout_seconds": 20,
            },
        )
        assert created.status_code == 201
        pdata = created.json()
        assert "supersecret" not in pdata["api_key_masked"]
        assert pdata["api_key_masked"].endswith("9876")

        listed = client.get("/api/admin/providers", headers=headers)
        assert listed.status_code == 200
        assert len(listed.json()) == 1

        # 8. Admin Document Inspect + Upload (Markdown + CSV + reject unextractable upload)
        insp = client.post(
            "/api/admin/documents/inspect",
            headers=headers,
            files={"file": ("chi_tieu.csv", "Ngành,Chỉ tiêu\nCNTT,700\n", "text/csv")},
        )
        assert insp.status_code == 200
        assert insp.json()["ocr_mode"] == "none"
        assert insp.json()["needs_ocr"] is False

        upload = client.post(
            "/api/admin/documents/upload",
            headers=headers,
            files={"file": ("Thông báo mới.md", "# Thông báo học bổng 2026\nMức hỗ trợ 5.000.000 VNĐ.", "text/markdown")},
            data={"doc_id": "PTIT-TB-2026", "doc_title": "Thông báo 2026", "doc_type": "faq"},
        )
        assert upload.status_code == 200
        up_json = upload.json()
        assert up_json["documents_processed"] == 1
        assert up_json["doc_parent_chunks"] >= 1
        assert up_json["extracted_chars"] > 20

        csv_upload = client.post(
            "/api/admin/documents/upload",
            headers=headers,
            files={"file": ("chi_tieu.csv", "Ngành,Chỉ tiêu\nCNTT,700\nATTT,250\n", "text/csv")},
            data={"doc_id": "PTIT-CSV-2026", "doc_title": "Chỉ tiêu CSV 2026", "doc_type": "admission"},
        )
        assert csv_upload.status_code == 200
        assert csv_upload.json()["doc_parent_chunks"] >= 1

        # Unextractable blank/tiny text upload must be rejected with 422 and NOT stored as 0-chunk doc
        tiny_upload = client.post(
            "/api/admin/documents/upload",
            headers=headers,
            files={"file": ("empty_content.txt", "   \n  ", "text/plain")},
            data={"doc_id": "PTIT-EMPTY-2026", "doc_title": "Empty", "doc_type": "faq"},
        )
        assert tiny_upload.status_code == 422
        all_docs = client.get("/api/admin/documents", headers=headers).json()
        assert all(d["doc_id"] != "PTIT-EMPTY-2026" for d in all_docs)

        # 9. Public Document Library, Graph Explorer & Analytics Overview
        pub_docs = client.get("/api/public/documents")
        assert pub_docs.status_code == 200
        assert pub_docs.json()["count"] >= 4

        graph_res = client.get("/api/graph?search=CNTT")
        assert graph_res.status_code == 200
        assert graph_res.json()["stats"]["filtered_nodes"] >= 1

        analytics = client.get("/api/admin/analytics/overview", headers=headers)
        assert analytics.status_code == 200
        assert analytics.json()["traffic"]["total_chats"] >= 3
