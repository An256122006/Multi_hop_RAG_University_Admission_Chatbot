"""Authentication, RBAC (admin | student), JWT 30m/7d token lifecycle, and Supabase Storage Avatars.

Uses Supabase PostgreSQL (`app_users`, `app_refresh_tokens`) + Supabase Storage (`avatars`)
as the primary store whenever `SUPABASE_SERVICE_ROLE_KEY` is configured; falls back to
local SQLite only for offline pytest/local dev without a service_role key.
"""

from __future__ import annotations

import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any

import jwt
from fastapi import HTTPException, status

from app.core.config import Settings
from app.core.database import Database
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_jwt_token,
    hash_password,
    sha256_hex,
    verify_password,
)
from app.core.supabase_client import SupabaseAdminClient
from app.models.schemas import (
    AdminUserCreate,
    AdminUserUpdate,
    AuthTokenResponse,
    UserLoginRequest,
    UserOut,
    UserProfileUpdate,
    UserRegisterRequest,
)

logger = logging.getLogger(__name__)

EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$")
PHONE_RE = re.compile(r"^(?:\+84|84|0)(?:3|5|7|8|9)\d{8}$|^\d{9,15}$")
ALLOWED_AVATAR_MIMES = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/gif": "gif",
}
MAX_AVATAR_BYTES = 5 * 1024 * 1024


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_phone(raw: str) -> str:
    cleaned = re.sub(r"[\s.\-()]", "", raw.strip())
    if cleaned.startswith("+84"):
        cleaned = "0" + cleaned[3:]
    elif cleaned.startswith("84") and len(cleaned) == 11:
        cleaned = "0" + cleaned[2:]
    return cleaned


class AuthService:
    """Manages user registration, email/password login, JWT rotation, RBAC, and Supabase Storage avatars."""

    def __init__(
        self,
        settings: Settings,
        db: Database,
        sb: SupabaseAdminClient | None = None,
    ) -> None:
        self.settings = settings
        self.db = db
        self.sb = sb or SupabaseAdminClient(
            settings.supabase_url, settings.supabase_service_role_key
        )
        self.local_avatars_dir = settings.resolve_path(settings.data_uploads_dir) / "avatars"
        if not self.sb.enabled:
            self.local_avatars_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _row_to_user_out(row: Any) -> UserOut:
        return UserOut(
            id=str(row["id"]),
            email=str(row["email"]),
            phone=str(row["phone"]),
            full_name=str(row["full_name"]),
            role=row["role"],
            avatar_url=row.get("avatar_url") if isinstance(row, dict) else row["avatar_url"],
            is_active=bool(row["is_active"]),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    def seed_default_admin(self) -> None:
        """Ensure at least one Admin account exists so the portal is usable out of the box."""
        email = self.settings.default_admin_email.strip().lower()
        phone = normalize_phone(self.settings.default_admin_phone)
        pw_hash = hash_password(self.settings.default_admin_password)
        now = _now_iso()

        if self.sb.enabled:
            existing = self.sb.select("app_users", {"select": "id", "role": "eq.admin", "limit": "1"})
            if existing:
                return
            admin_id = str(uuid.uuid4())
            self.sb.insert(
                "app_users",
                {
                    "id": admin_id,
                    "email": email,
                    "phone": phone,
                    "full_name": self.settings.default_admin_name,
                    "password_hash": pw_hash,
                    "role": "admin",
                    "avatar_url": None,
                    "is_active": True,
                    "created_at": now,
                    "updated_at": now,
                },
                upsert=True,
                on_conflict="email",
            )
            logger.info("Seeded default Admin account in Supabase: %s", email)
            return

        with self.db.connect() as conn:
            existing = conn.execute("SELECT id FROM users WHERE role = 'admin' LIMIT 1").fetchone()
            if existing:
                return
            admin_id = str(uuid.uuid4())
            conn.execute(
                """
                INSERT INTO users (
                    id, email, phone, full_name, password_hash, role,
                    avatar_url, is_active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 'admin', NULL, 1, ?, ?)
                """,
                (admin_id, email, phone, self.settings.default_admin_name, pw_hash, now, now),
            )
            logger.info("Seeded default Admin account in local SQLite: %s", email)

    def _issue_token_pair(self, user_row: dict[str, Any]) -> AuthTokenResponse:
        access_token, access_expires_in = create_access_token(
            user_id=str(user_row["id"]),
            email=str(user_row["email"]),
            role=str(user_row["role"]),
            secret_key=self.settings.jwt_secret_key,
            algorithm=self.settings.jwt_algorithm,
            expire_minutes=self.settings.access_token_expire_minutes,
        )
        refresh_token, jti, exp_iso, refresh_expires_in = create_refresh_token(
            user_id=str(user_row["id"]),
            email=str(user_row["email"]),
            role=str(user_row["role"]),
            secret_key=self.settings.jwt_secret_key,
            algorithm=self.settings.jwt_algorithm,
            expire_days=self.settings.refresh_token_expire_days,
        )
        token_hash = sha256_hex(refresh_token)
        now = _now_iso()

        if self.sb.enabled:
            self.sb.insert(
                "app_refresh_tokens",
                {
                    "jti": jti,
                    "user_id": str(user_row["id"]),
                    "token_hash": token_hash,
                    "expires_at": exp_iso,
                    "revoked": False,
                    "created_at": now,
                },
                returning=False,
            )
        else:
            with self.db.connect() as conn:
                conn.execute(
                    """
                    INSERT INTO refresh_tokens (jti, user_id, token_hash, expires_at, revoked, created_at)
                    VALUES (?, ?, ?, ?, 0, ?)
                    """,
                    (jti, str(user_row["id"]), token_hash, exp_iso, now),
                )

        return AuthTokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            token_type="bearer",
            access_expires_in=access_expires_in,
            refresh_expires_in=refresh_expires_in,
            user=self._row_to_user_out(user_row),
        )

    def _validate_email_phone(self, email_raw: str, phone_raw: str) -> tuple[str, str]:
        email = email_raw.strip().lower()
        phone = normalize_phone(phone_raw)
        if not EMAIL_RE.match(email):
            raise HTTPException(status_code=400, detail="Email không đúng định dạng.")
        if not PHONE_RE.match(phone):
            raise HTTPException(
                status_code=400, detail="Số điện thoại không hợp lệ (ví dụ: 0912345678)."
            )
        return email, phone

    def register(self, payload: UserRegisterRequest) -> AuthTokenResponse:
        email, phone = self._validate_email_phone(payload.email, payload.phone)
        full_name = payload.full_name.strip()
        now = _now_iso()
        user_id = str(uuid.uuid4())
        pw_hash = hash_password(payload.password)

        if self.sb.enabled:
            if self.sb.select_one("app_users", {"select": "id", "email": f"eq.{email}"}):
                raise HTTPException(status_code=409, detail="Email này đã được đăng ký.")
            if self.sb.select_one("app_users", {"select": "id", "phone": f"eq.{phone}"}):
                raise HTTPException(status_code=409, detail="Số điện thoại này đã được đăng ký.")
            inserted = self.sb.insert(
                "app_users",
                {
                    "id": user_id,
                    "email": email,
                    "phone": phone,
                    "full_name": full_name,
                    "password_hash": pw_hash,
                    "role": "student",
                    "avatar_url": None,
                    "is_active": True,
                    "created_at": now,
                    "updated_at": now,
                },
            )
            return self._issue_token_pair(inserted[0])

        with self.db.connect() as conn:
            if conn.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
                raise HTTPException(status_code=409, detail="Email này đã được đăng ký.")
            if conn.execute("SELECT 1 FROM users WHERE phone = ?", (phone,)).fetchone():
                raise HTTPException(status_code=409, detail="Số điện thoại này đã được đăng ký.")
            conn.execute(
                """
                INSERT INTO users (
                    id, email, phone, full_name, password_hash, role,
                    avatar_url, is_active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 'student', NULL, 1, ?, ?)
                """,
                (user_id, email, phone, full_name, pw_hash, now, now),
            )
            row = dict(conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone())
        return self._issue_token_pair(row)

    def login(self, payload: UserLoginRequest) -> AuthTokenResponse:
        identifier = payload.email.strip().lower()
        phone_candidate = normalize_phone(identifier)

        row: dict[str, Any] | None = None
        if self.sb.enabled:
            row = self.sb.select_one("app_users", {"email": f"eq.{identifier}"})
            if not row and phone_candidate:
                row = self.sb.select_one("app_users", {"phone": f"eq.{phone_candidate}"})
        else:
            with self.db.connect() as conn:
                r = conn.execute(
                    "SELECT * FROM users WHERE lower(email) = ? OR phone = ?",
                    (identifier, phone_candidate),
                ).fetchone()
                row = dict(r) if r else None

        if not row or not verify_password(payload.password, str(row["password_hash"])):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Email/SĐT hoặc mật khẩu không chính xác.",
            )
        if not row["is_active"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Tài khoản này đang bị tạm khóa. Vui lòng liên hệ Quản trị viên.",
            )

        return self._issue_token_pair(row)

    def refresh(self, refresh_token: str) -> AuthTokenResponse:
        try:
            claims = decode_jwt_token(
                refresh_token,
                self.settings.jwt_secret_key,
                self.settings.jwt_algorithm,
                expected_type="refresh",
            )
        except jwt.ExpiredSignatureError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token đã hết hạn. Vui lòng đăng nhập lại.",
            )
        except jwt.InvalidTokenError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token không hợp lệ.",
            )

        jti = str(claims.get("jti", ""))
        user_id = str(claims.get("sub", ""))
        token_hash = sha256_hex(refresh_token)

        if self.sb.enabled:
            rt_row = self.sb.select_one(
                "app_refresh_tokens", {"jti": f"eq.{jti}", "user_id": f"eq.{user_id}"}
            )
            if not rt_row or rt_row["revoked"] or rt_row["token_hash"] != token_hash:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Refresh token đã bị thu hồi hoặc không tồn tại.",
                )
            user_row = self.sb.select_one("app_users", {"id": f"eq.{user_id}"})
            if not user_row or not user_row["is_active"]:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Tài khoản không tồn tại hoặc đã bị khóa.",
                )
            self.sb.patch(
                "app_refresh_tokens",
                {"jti": f"eq.{jti}"},
                {"revoked": True},
                returning=False,
            )
            return self._issue_token_pair(user_row)

        with self.db.connect() as conn:
            rt_row = conn.execute(
                "SELECT * FROM refresh_tokens WHERE jti = ? AND user_id = ?",
                (jti, user_id),
            ).fetchone()
            if not rt_row or rt_row["revoked"] or rt_row["token_hash"] != token_hash:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Refresh token đã bị thu hồi hoặc không tồn tại.",
                )
            user_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            if not user_row or not user_row["is_active"]:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Tài khoản không tồn tại hoặc đã bị khóa.",
                )
            conn.execute("UPDATE refresh_tokens SET revoked = 1 WHERE jti = ?", (jti,))
            user_dict = dict(user_row)
        return self._issue_token_pair(user_dict)

    def logout(self, refresh_token: str) -> None:
        try:
            claims = decode_jwt_token(
                refresh_token,
                self.settings.jwt_secret_key,
                self.settings.jwt_algorithm,
                expected_type="refresh",
            )
            jti = str(claims.get("jti", ""))
            if self.sb.enabled:
                self.sb.patch(
                    "app_refresh_tokens",
                    {"jti": f"eq.{jti}"},
                    {"revoked": True},
                    returning=False,
                )
            else:
                with self.db.connect() as conn:
                    conn.execute("UPDATE refresh_tokens SET revoked = 1 WHERE jti = ?", (jti,))
        except Exception:
            pass

    def get_user_by_id(self, user_id: str) -> UserOut | None:
        if self.sb.enabled:
            row = self.sb.select_one("app_users", {"id": f"eq.{user_id}"})
            return self._row_to_user_out(row) if row else None
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return self._row_to_user_out(row) if row else None

    def get_user_from_access_token(self, token: str) -> UserOut:
        try:
            claims = decode_jwt_token(
                token,
                self.settings.jwt_secret_key,
                self.settings.jwt_algorithm,
                expected_type="access",
            )
        except jwt.ExpiredSignatureError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Access token đã hết hạn (30 phút). Đang làm mới phiên...",
            )
        except jwt.InvalidTokenError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Access token không hợp lệ.",
            )

        user = self.get_user_by_id(str(claims.get("sub", "")))
        if not user or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Tài khoản không còn hiệu lực.",
            )
        return user

    def update_profile(self, user_id: str, payload: UserProfileUpdate) -> UserOut:
        now = _now_iso()
        if self.sb.enabled:
            row = self.sb.select_one("app_users", {"id": f"eq.{user_id}"})
            if not row:
                raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản.")
            full_name = payload.full_name.strip() if payload.full_name else row["full_name"]
            phone = row["phone"]
            if payload.phone is not None:
                phone = normalize_phone(payload.phone)
                if not PHONE_RE.match(phone):
                    raise HTTPException(status_code=400, detail="Số điện thoại không hợp lệ.")
                dup = self.sb.select_one(
                    "app_users", {"select": "id", "phone": f"eq.{phone}", "id": f"neq.{user_id}"}
                )
                if dup:
                    raise HTTPException(status_code=409, detail="Số điện thoại đã được sử dụng.")
            updated = self.sb.patch(
                "app_users",
                {"id": f"eq.{user_id}"},
                {"full_name": full_name, "phone": phone, "updated_at": now},
            )
            return self._row_to_user_out(updated[0])

        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản.")
            full_name = payload.full_name.strip() if payload.full_name else row["full_name"]
            phone = row["phone"]
            if payload.phone is not None:
                phone = normalize_phone(payload.phone)
                if not PHONE_RE.match(phone):
                    raise HTTPException(status_code=400, detail="Số điện thoại không hợp lệ.")
                dup = conn.execute(
                    "SELECT 1 FROM users WHERE phone = ? AND id != ?", (phone, user_id)
                ).fetchone()
                if dup:
                    raise HTTPException(status_code=409, detail="Số điện thoại đã được sử dụng.")
            conn.execute(
                "UPDATE users SET full_name = ?, phone = ?, updated_at = ? WHERE id = ?",
                (full_name, phone, now, user_id),
            )
            updated_row = dict(conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone())
        return self._row_to_user_out(updated_row)

    def upload_avatar(self, user_id: str, content_type: str, data: bytes) -> tuple[UserOut, str]:
        """Upload user avatar to Supabase Storage bucket `avatars` (with offline local fallback)."""
        mime = (content_type or "").split(";")[0].strip().lower()
        if mime not in ALLOWED_AVATAR_MIMES:
            raise HTTPException(
                status_code=400,
                detail="Định dạng ảnh không hỗ trợ. Chỉ chấp nhận JPG, PNG, WEBP, GIF.",
            )
        if not data or len(data) > MAX_AVATAR_BYTES:
            raise HTTPException(
                status_code=400, detail="Dung lượng ảnh phải lớn hơn 0 và nhỏ hơn 5MB."
            )

        ext = ALLOWED_AVATAR_MIMES[mime]
        bucket = self.settings.supabase_avatar_bucket
        now = _now_iso()

        if self.sb.enabled:
            object_key = f"{user_id}/{uuid.uuid4().hex[:12]}.{ext}"
            self.sb.upload_file(bucket, object_key, data, content_type=mime, upsert=True)
            avatar_url = self.sb.public_url(bucket, object_key)
            updated = self.sb.patch(
                "app_users",
                {"id": f"eq.{user_id}"},
                {"avatar_url": avatar_url, "updated_at": now},
            )
            return self._row_to_user_out(updated[0]), "supabase_storage"

        self.local_avatars_dir.mkdir(parents=True, exist_ok=True)
        local_name = f"{user_id}_{uuid.uuid4().hex[:10]}.{ext}"
        (self.local_avatars_dir / local_name).write_bytes(data)
        avatar_url = f"/api/auth/avatars/{local_name}"

        with self.db.connect() as conn:
            conn.execute(
                "UPDATE users SET avatar_url = ?, updated_at = ? WHERE id = ?",
                (avatar_url, now, user_id),
            )
            updated_row = dict(conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone())
        return self._row_to_user_out(updated_row), "local_fallback"

    def list_users(self) -> list[UserOut]:
        if self.sb.enabled:
            rows = self.sb.select("app_users", {"order": "created_at.desc"})
            return [self._row_to_user_out(r) for r in rows]
        with self.db.connect() as conn:
            rows = conn.execute("SELECT * FROM users ORDER BY created_at DESC").fetchall()
        return [self._row_to_user_out(r) for r in rows]

    def admin_create_user(self, payload: AdminUserCreate) -> UserOut:
        """Allow an Admin to provision a new student or admin account directly."""
        email, phone = self._validate_email_phone(payload.email, payload.phone)
        full_name = payload.full_name.strip()
        now = _now_iso()
        user_id = str(uuid.uuid4())
        pw_hash = hash_password(payload.password)

        if self.sb.enabled:
            if self.sb.select_one("app_users", {"select": "id", "email": f"eq.{email}"}):
                raise HTTPException(status_code=409, detail="Email này đã được đăng ký.")
            if self.sb.select_one("app_users", {"select": "id", "phone": f"eq.{phone}"}):
                raise HTTPException(status_code=409, detail="Số điện thoại này đã được đăng ký.")
            inserted = self.sb.insert(
                "app_users",
                {
                    "id": user_id,
                    "email": email,
                    "phone": phone,
                    "full_name": full_name,
                    "password_hash": pw_hash,
                    "role": payload.role,
                    "avatar_url": None,
                    "is_active": True,
                    "created_at": now,
                    "updated_at": now,
                },
            )
            return self._row_to_user_out(inserted[0])

        with self.db.connect() as conn:
            if conn.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
                raise HTTPException(status_code=409, detail="Email này đã được đăng ký.")
            if conn.execute("SELECT 1 FROM users WHERE phone = ?", (phone,)).fetchone():
                raise HTTPException(status_code=409, detail="Số điện thoại này đã được đăng ký.")
            conn.execute(
                """
                INSERT INTO users (
                    id, email, phone, full_name, password_hash, role,
                    avatar_url, is_active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, NULL, 1, ?, ?)
                """,
                (user_id, email, phone, full_name, pw_hash, payload.role, now, now),
            )
            row = dict(conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone())
        return self._row_to_user_out(row)

    def admin_update_user(
        self, target_user_id: str, actor_user_id: str | None, payload: AdminUserUpdate
    ) -> UserOut:
        now = _now_iso()
        if self.sb.enabled:
            row = self.sb.select_one("app_users", {"id": f"eq.{target_user_id}"})
            if not row:
                raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")
            new_role = payload.role if payload.role is not None else row["role"]
            new_active = payload.is_active if payload.is_active is not None else bool(row["is_active"])
            if row["role"] == "admin" and (new_role != "admin" or not new_active):
                other_admins = self.sb.select(
                    "app_users",
                    {
                        "select": "id",
                        "role": "eq.admin",
                        "is_active": "eq.true",
                        "id": f"neq.{target_user_id}",
                    },
                )
                if not other_admins:
                    raise HTTPException(
                        status_code=400,
                        detail="Không thể hạ quyền hoặc khóa tài khoản Quản trị viên duy nhất.",
                    )
            updated = self.sb.patch(
                "app_users",
                {"id": f"eq.{target_user_id}"},
                {"role": new_role, "is_active": new_active, "updated_at": now},
            )
            if not new_active:
                self.sb.patch(
                    "app_refresh_tokens",
                    {"user_id": f"eq.{target_user_id}"},
                    {"revoked": True},
                    returning=False,
                )
            return self._row_to_user_out(updated[0])

        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (target_user_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")
            new_role = payload.role if payload.role is not None else row["role"]
            new_active = int(payload.is_active) if payload.is_active is not None else int(row["is_active"])
            if row["role"] == "admin" and (new_role != "admin" or new_active == 0):
                other_admins = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM users WHERE role = 'admin' AND is_active = 1 AND id != ?",
                    (target_user_id,),
                ).fetchone()["cnt"]
                if other_admins == 0:
                    raise HTTPException(
                        status_code=400,
                        detail="Không thể hạ quyền hoặc khóa tài khoản Quản trị viên duy nhất.",
                    )
            conn.execute(
                "UPDATE users SET role = ?, is_active = ?, updated_at = ? WHERE id = ?",
                (new_role, new_active, now, target_user_id),
            )
            if new_active == 0:
                conn.execute("UPDATE refresh_tokens SET revoked = 1 WHERE user_id = ?", (target_user_id,))
            updated_row = dict(conn.execute("SELECT * FROM users WHERE id = ?", (target_user_id,)).fetchone())
        return self._row_to_user_out(updated_row)

    def admin_delete_user(
        self, target_user_id: str, actor_user_id: str | None
    ) -> dict[str, object]:
        """Safely delete a user account (prevents self-delete or deleting the last active admin)."""
        if actor_user_id and target_user_id == actor_user_id:
            raise HTTPException(
                status_code=400,
                detail="Không thể tự xóa tài khoản Quản trị viên đang đăng nhập.",
            )

        if self.sb.enabled:
            row = self.sb.select_one("app_users", {"id": f"eq.{target_user_id}"})
            if not row:
                raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")
            if row["role"] == "admin":
                other_admins = self.sb.select(
                    "app_users",
                    {
                        "select": "id",
                        "role": "eq.admin",
                        "is_active": "eq.true",
                        "id": f"neq.{target_user_id}",
                    },
                )
                if not other_admins:
                    raise HTTPException(
                        status_code=400,
                        detail="Không thể xóa tài khoản Quản trị viên duy nhất của hệ thống.",
                    )
            self.sb.delete("app_users", {"id": f"eq.{target_user_id}"})
            return {"ok": True, "deleted_user_id": target_user_id}

        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (target_user_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")
            if row["role"] == "admin":
                other_admins = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM users WHERE role = 'admin' AND is_active = 1 AND id != ?",
                    (target_user_id,),
                ).fetchone()["cnt"]
                if other_admins == 0:
                    raise HTTPException(
                        status_code=400,
                        detail="Không thể xóa tài khoản Quản trị viên duy nhất của hệ thống.",
                    )
            conn.execute("DELETE FROM refresh_tokens WHERE user_id = ?", (target_user_id,))
            conn.execute("DELETE FROM users WHERE id = ?", (target_user_id,))
        return {"ok": True, "deleted_user_id": target_user_id}
