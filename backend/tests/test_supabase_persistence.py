"""Unit tests verifying 100% Supabase Cloud persistence code paths (PostgREST + RPC + Storage)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.core.database import Database
from app.core.security import KeyCipher
from app.core.supabase_client import SupabaseAdminClient
from app.llm.provider_store import LLMProviderStore
from app.models.schemas import AdminUserCreate, LLMProviderCreate, UserRegisterRequest
from app.services.auth_service import AuthService


class FakeSupabaseClient(SupabaseAdminClient):
    """In-memory mock of Supabase PostgREST + RPC + Storage to test full Supabase code paths offline."""

    def __init__(self) -> None:
        self.url = "https://mock.supabase.co"
        self.key = "sb_secret_test_key"
        self.enabled = True
        self.tables: dict[str, list[dict[str, Any]]] = {
            "app_users": [],
            "app_refresh_tokens": [],
            "llm_providers": [],
            "failover_events": [],
            "indexed_documents": [],
            "chat_logs": [],
            "feedback": [],
            "unanswered_questions": [],
            "knowledge_graph_snapshots": [],
        }
        self.storage: dict[str, bytes] = {}
        self._id_seq = 1

    @staticmethod
    def _match(row: dict[str, Any], filters: dict[str, Any]) -> bool:
        for col, expr in filters.items():
            if col in ("select", "order", "limit"):
                continue
            s = str(expr)
            val = row.get(col)
            if s.startswith("eq."):
                target = s[3:]
                if isinstance(val, bool):
                    if str(val).lower() != target.lower():
                        return False
                elif str(val) != target:
                    return False
            elif s.startswith("neq."):
                if str(val) == s[4:]:
                    return False
        return True

    def select(self, table: str, params: dict[str, Any] | list[tuple[str, Any]] | None = None) -> list[dict[str, Any]]:
        flt = dict(params or {})
        rows = [dict(r) for r in self.tables.get(table, []) if self._match(r, flt)]
        if "limit" in flt:
            rows = rows[: int(flt["limit"])]
        return rows

    def insert(
        self,
        table: str,
        payload: dict[str, Any] | list[dict[str, Any]],
        *,
        upsert: bool = False,
        on_conflict: str | None = None,
        returning: bool = True,
    ) -> list[dict[str, Any]]:
        items = payload if isinstance(payload, list) else [payload]
        out = []
        for raw in items:
            row = dict(raw)
            if table in ("failover_events", "feedback", "unanswered_questions") and "id" not in row:
                row["id"] = self._id_seq
                self._id_seq += 1
            if table == "llm_providers":
                row.setdefault("cooldown_until", None)
                row.setdefault("consecutive_failures", 0)
                row.setdefault("total_requests", 0)
                row.setdefault("total_successes", 0)
                row.setdefault("total_failures", 0)
                row.setdefault("avg_latency_ms", 0.0)
                row.setdefault("last_error", None)
                row.setdefault("last_used_at", None)
            if upsert and on_conflict:
                self.tables[table] = [
                    r for r in self.tables[table] if r.get(on_conflict) != row.get(on_conflict)
                ]
            self.tables[table].append(row)
            out.append(dict(row))
        return out if returning else []

    def patch(
        self,
        table: str,
        filters: dict[str, Any],
        payload: dict[str, Any],
        *,
        returning: bool = True,
    ) -> list[dict[str, Any]]:
        updated = []
        for row in self.tables.get(table, []):
            if self._match(row, filters):
                row.update(payload)
                updated.append(dict(row))
        return updated if returning else []

    def delete(self, table: str, filters: dict[str, Any], *, returning: bool = False) -> list[dict[str, Any]]:
        kept, removed = [], []
        for row in self.tables.get(table, []):
            if self._match(row, filters):
                removed.append(dict(row))
            else:
                kept.append(row)
        self.tables[table] = kept
        return removed if returning else []

    def upload_file(
        self,
        bucket: str,
        object_path: str,
        data: bytes,
        content_type: str = "application/octet-stream",
        *,
        upsert: bool = True,
    ) -> str:
        clean = object_path.lstrip("/")
        self.storage[f"{bucket}/{clean}"] = data
        return clean

    def delete_file(self, bucket: str, object_path: str) -> None:
        self.storage.pop(f"{bucket}/{object_path.lstrip('/')}", None)


def test_supabase_cloud_mode_auth_avatar_and_providers(tmp_path: Path):
    sb = FakeSupabaseClient()
    settings = Settings(
        supabase_url="https://mock.supabase.co",
        supabase_service_role_key="sb_secret_test_key",
        database_path=str(tmp_path / "unused_sqlite.db"),
    )
    db = Database(tmp_path / "unused_sqlite.db")

    # 1. AuthService writes 100% to Supabase (ZERO rows in SQLite!)
    auth = AuthService(settings, db, sb=sb)
    auth.seed_default_admin()
    assert len(sb.tables["app_users"]) == 1
    assert sb.tables["app_users"][0]["role"] == "admin"

    reg = auth.register(
        UserRegisterRequest(
            full_name="Sinh viên Supabase",
            email="sv@ptit.edu.vn",
            phone="0912345000",
            password="Password@123",
        )
    )
    assert reg.user.role == "student"
    assert len(sb.tables["app_users"]) == 2
    assert len(sb.tables["app_refresh_tokens"]) == 1

    # Avatar uploads straight to Supabase Storage `avatars` bucket
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    updated_user, backend_name = auth.upload_avatar(reg.user.id, "image/png", png_bytes)
    assert backend_name == "supabase_storage"
    assert updated_user.avatar_url is not None
    assert updated_user.avatar_url.startswith("https://mock.supabase.co/storage/v1/object/public/avatars/")
    assert len(sb.storage) == 1

    # Refresh token rotation happens in Supabase
    refreshed = auth.refresh(reg.refresh_token)
    assert refreshed.refresh_token != reg.refresh_token
    assert sum(1 for r in sb.tables["app_refresh_tokens"] if r["revoked"]) == 1

    # Admin creates and deletes a user in Supabase
    created = auth.admin_create_user(
        AdminUserCreate(
            full_name="Admin 2",
            email="admin2@ptit.edu.vn",
            phone="0988776655",
            password="Password@123",
            role="admin",
        )
    )
    assert created.role == "admin"
    assert len(sb.tables["app_users"]) == 3
    auth.admin_delete_user(created.id, actor_user_id=sb.tables["app_users"][0]["id"])
    assert len(sb.tables["app_users"]) == 2

    # Verify SQLite users table stayed completely empty!
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0

    # 2. LLMProviderStore writes 100% to Supabase (ZERO rows in SQLite!)
    pstore = LLMProviderStore(db, KeyCipher("secret-test-key"), sb=sb)
    prov = pstore.create_provider(
        LLMProviderCreate(
            name="Groq Supabase Key",
            provider_type="groq",
            model_name="llama-3.3-70b-versatile",
            api_key="gsk_test_1234567890",
            priority=1,
        )
    )
    assert len(sb.tables["llm_providers"]) == 1
    pstore.record_success(prov.id, 180.0)
    pstore.log_failover_event("req_1", prov.id, prov.name, None, None, "rate_limit", "429", 429)
    assert len(sb.tables["failover_events"]) == 1
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM llm_providers").fetchone()[0] == 0
