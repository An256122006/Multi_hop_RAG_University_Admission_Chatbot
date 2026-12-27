"""Tests for Email+Phone+Password Registration, JWT (30m/7d) Rotation, Avatar Upload, RBAC, Replace Doc & Unanswered Queue."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

ROOT = Path(__file__).resolve().parents[2]

# Valid 1x1 transparent PNG bytes for avatar upload test
TINY_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
    b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _make_client(tmp_path: Path) -> TestClient:
    settings = Settings(
        admin_token="test-admin-fallback",
        app_secret_key="test-fernet-key-2026",
        jwt_secret_key="test-jwt-secret-key-2026",
        access_token_expire_minutes=30,
        refresh_token_expire_days=7,
        embedding_provider="hash_fallback",
        reranker_provider="heuristic",
        phoenix_enabled=False,
        supabase_url="",
        supabase_key="",
        supabase_service_role_key="",
        database_path=str(tmp_path / "auth_rbac.db"),
        data_raw_dir=str(ROOT / "data" / "raw"),
        data_processed_dir=str(tmp_path / "processed"),
        data_uploads_dir=str(tmp_path / "uploads"),
        golden_dataset_path=str(ROOT / "data" / "golden" / "ptit_golden_dataset.jsonl"),
    )
    return TestClient(create_app(settings))


def test_auth_jwt_rotation_avatar_rbac_and_admin_workflows(tmp_path: Path):
    with _make_client(tmp_path) as client:
        # 1. Register new Student account (email + phone + password)
        reg = client.post(
            "/api/auth/register",
            json={
                "full_name": "Nguyễn Minh Anh",
                "email": "minhanh@stu.ptit.edu.vn",
                "phone": "0912345678",
                "password": "Password@123",
            },
        )
        assert reg.status_code == 201
        rdata = reg.json()
        assert rdata["access_expires_in"] == 30 * 60
        assert rdata["refresh_expires_in"] == 7 * 86400
        assert rdata["user"]["role"] == "student"

        student_access = rdata["access_token"]
        student_refresh = rdata["refresh_token"]
        student_headers = {"Authorization": f"Bearer {student_access}"}

        # Duplicate email/phone blocked cleanly
        assert (
            client.post(
                "/api/auth/register",
                json={
                    "full_name": "Dup",
                    "email": "minhanh@stu.ptit.edu.vn",
                    "phone": "0988888888",
                    "password": "Password@123",
                },
            ).status_code
            == 409
        )

        # 2. Upload Avatar image & verify served URL
        av_bad = client.post(
            "/api/auth/avatar",
            headers=student_headers,
            files={"file": ("bad.txt", b"not an image", "text/plain")},
        )
        assert av_bad.status_code == 400

        av_ok = client.post(
            "/api/auth/avatar",
            headers=student_headers,
            files={"file": ("avatar.png", TINY_PNG, "image/png")},
        )
        assert av_ok.status_code == 200
        avatar_url = av_ok.json()["avatar_url"]
        assert avatar_url and avatar_url.startswith("/api/auth/avatars/")
        assert client.get(avatar_url).status_code == 200

        # 3. Strict RBAC: Student CANNOT access Admin API keys, documents, users, or analytics!
        assert client.get("/api/admin/providers", headers=student_headers).status_code == 403
        assert client.get("/api/admin/users", headers=student_headers).status_code == 403
        assert client.get("/api/admin/documents", headers=student_headers).status_code == 403
        assert client.get("/api/admin/analytics/unanswered", headers=student_headers).status_code == 403

        # 4. JWT Refresh Token Rotation + Old Token Replay Rejection
        refreshed = client.post("/api/auth/refresh", json={"refresh_token": student_refresh})
        assert refreshed.status_code == 200
        new_refresh = refreshed.json()["refresh_token"]
        assert new_refresh != student_refresh
        # Replaying rotated old refresh token fails with 401!
        assert client.post("/api/auth/refresh", json={"refresh_token": student_refresh}).status_code == 401

        # 5. Student asks an in-scope question + rates negatively & asks an out-of-scope question
        chat_ok = client.post(
            "/api/chat",
            headers=student_headers,
            json={"question": "Điểm chuẩn ngành CNTT năm 2025 là bao nhiêu?"},
        )
        assert chat_ok.status_code == 200
        chat_id = chat_ok.json()["chat_log_id"]

        fb_neg = client.post(
            "/api/feedback",
            headers=student_headers,
            json={"chat_log_id": chat_id, "rating": -1, "comment": "Thiếu điểm chuẩn cơ sở HCM"},
        )
        assert fb_neg.status_code == 200

        oos = client.post(
            "/api/chat",
            headers=student_headers,
            json={"question": "Hôm nay giá vàng SJC và thời tiết Hà Nội thế nào?"},
        )
        assert oos.status_code == 200
        assert oos.json()["route"] == "out_of_scope"

        # Student sees personal chat history
        hist = client.get("/api/auth/my-history", headers=student_headers)
        assert hist.status_code == 200
        assert len(hist.json()["items"]) == 2

        # 5b. Student fetches persisted grouped chat sessions (with citations, calculations & ratings) and deletes one
        sess_res = client.get("/api/auth/my-sessions", headers=student_headers)
        assert sess_res.status_code == 200
        sessions = sess_res.json()["sessions"]
        assert len(sessions) >= 1
        first_sess = sessions[0]
        assert first_sess["session_id"]
        assert len(first_sess["turns"]) >= 1
        assert any(t["rating"] == -1 for s in sessions for t in s["turns"])

        # Add a dedicated throwaway session to test deletion without affecting admin analytics assertions below
        throwaway_chat = client.post(
            "/api/chat",
            headers=student_headers,
            json={"question": "Điểm chuẩn ngành CNTT PTIT năm 2025 là bao nhiêu?", "session_id": "sess_to_delete", "use_cache": False},
        )
        assert throwaway_chat.status_code == 200
        del_res = client.delete("/api/auth/my-sessions/sess_to_delete", headers=student_headers)
        assert del_res.status_code == 200
        assert del_res.json()["deleted_count"] == 1
        after_sessions = client.get("/api/auth/my-sessions", headers=student_headers).json()["sessions"]
        assert all(s["session_id"] != "sess_to_delete" for s in after_sessions)

        # 6. Logout revokes active refresh token
        assert client.post("/api/auth/logout", json={"refresh_token": new_refresh}).status_code == 200
        assert client.post("/api/auth/refresh", json={"refresh_token": new_refresh}).status_code == 401

        # 7. Admin logs in via Email + Password & unlocks ALL Admin capabilities!
        admin_login = client.post(
            "/api/auth/login",
            json={"email": "admin@ptit.edu.vn", "password": "Admin@PTIT2026"},
        )
        assert admin_login.status_code == 200
        assert admin_login.json()["user"]["role"] == "admin"
        admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

        # Admin manages AI API Keys
        assert client.get("/api/admin/providers", headers=admin_headers).status_code == 200

        # Admin sees detailed feedback AND unanswered questions (both out_of_scope & negative_feedback!)
        fb_list = client.get("/api/admin/analytics/feedback", headers=admin_headers)
        assert fb_list.status_code == 200
        assert fb_list.json()["count"] == 1
        assert fb_list.json()["items"][0]["user_email"] == "minhanh@stu.ptit.edu.vn"

        unanswered = client.get("/api/admin/analytics/unanswered", headers=admin_headers)
        assert unanswered.status_code == 200
        u_items = unanswered.json()["items"]
        assert len(u_items) == 2
        reasons = {i["reason"] for i in u_items}
        assert reasons == {"out_of_scope", "negative_feedback"}

        # Admin marks first unanswered question as resolved
        resolved = client.patch(
            f"/api/admin/analytics/unanswered/{u_items[0]['id']}",
            headers=admin_headers,
            json={"status": "resolved", "admin_note": "Đã cập nhật văn bản"},
        )
        assert resolved.status_code == 200
        assert resolved.json()["status"] == "resolved"

        # Admin replaces an existing document in-place
        replaced = client.post(
            "/api/admin/documents/PTIT-FAQ-2025/replace",
            headers=admin_headers,
            files={
                "file": (
                    "faq_updated.md",
                    "# FAQ Cập nhật 2026\nThông tin mới về điểm chuẩn cơ sở TP.HCM.",
                    "text/markdown",
                )
            },
        )
        assert replaced.status_code == 200
        assert replaced.json()["documents_processed"] == 1

        # Admin lists users & promotes student -> admin cleanly
        users = client.get("/api/admin/users", headers=admin_headers).json()
        assert len(users) == 2
        student_id = rdata["user"]["id"]
        promoted = client.patch(
            f"/api/admin/users/{student_id}",
            headers=admin_headers,
            json={"role": "admin"},
        )
        assert promoted.status_code == 200
        assert promoted.json()["role"] == "admin"

        # Admin previews document chunks
        chunks_res = client.get("/api/admin/documents/PTIT-FAQ-2025/chunks", headers=admin_headers)
        assert chunks_res.status_code == 200
        assert chunks_res.json()["count"] >= 1

        # Admin provisions a new user & deletes it (cannot self-delete)
        created_u = client.post(
            "/api/admin/users",
            headers=admin_headers,
            json={
                "full_name": "Cán bộ Tuyển sinh",
                "email": "canbo@ptit.edu.vn",
                "phone": "0977665544",
                "password": "Password@123",
                "role": "student",
            },
        )
        assert created_u.status_code == 201
        created_id = created_u.json()["id"]

        admin_self_id = admin_login.json()["user"]["id"]
        assert client.delete(f"/api/admin/users/{admin_self_id}", headers=admin_headers).status_code == 400
        assert client.delete(f"/api/admin/users/{created_id}", headers=admin_headers).status_code == 200

        # Enriched Admin Overview Dashboard API
        ov = client.get("/api/admin/analytics/overview", headers=admin_headers)
        assert ov.status_code == 200
        ov_data = ov.json()
        assert ov_data["users"]["total"] == 2
        assert ov_data["users"]["admins"] == 2
        assert ov_data["unanswered"]["total"] == 2
        assert ov_data["unanswered"]["resolved"] == 1
        assert ov_data["unanswered"]["unresolved"] == 1
        assert len(ov_data["top_unanswered"]) == 2
        assert len(ov_data["recent_documents"]) >= 1
