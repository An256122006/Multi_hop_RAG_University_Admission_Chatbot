"""Security utilities: Fernet API-key encryption, PBKDF2 passwords, JWT (30m access / 7d refresh), and Admin token verification."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from cryptography.fernet import Fernet, InvalidToken


def _derive_fernet_key(secret: str) -> bytes:
    digest = hashlib.sha256(secret.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


class KeyCipher:
    """Encrypts/decrypts LLM API keys stored in SQLite so raw keys never sit in plaintext."""

    def __init__(self, secret_key: str) -> None:
        self._fernet = Fernet(_derive_fernet_key(secret_key))

    def encrypt(self, plaintext: str) -> str:
        if not plaintext:
            return ""
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")

    def decrypt(self, ciphertext: str) -> str:
        if not ciphertext:
            return ""
        try:
            return self._fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
        except InvalidToken:
            return ""


def mask_api_key(api_key: str) -> str:
    """Safely mask an API key for UI display (e.g., `sk-or-...a9f2`)."""
    if not api_key:
        return "(no key)"
    key = api_key.strip()
    if len(key) <= 8:
        return "*" * len(key)
    return f"{key[:6]}...{key[-4:]}"


def verify_admin_token(provided: str | None, expected: str) -> bool:
    if not provided or not expected:
        return False
    token = provided.strip()
    if token.lower().startswith("bearer "):
        token = token[7:].strip()
    return hmac.compare_digest(token, expected)


# --- Password Hashing (PBKDF2-HMAC-SHA256, 310,000 iterations) ---
PBKDF2_ITERATIONS = 310_000


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, iter_str, salt_hex, dk_hex = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(dk_hex)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def sha256_hex(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# --- JWT Access Token (30 min) & Refresh Token (7 days) ---
def create_access_token(
    *,
    user_id: str,
    email: str,
    role: str,
    secret_key: str,
    algorithm: str = "HS256",
    expire_minutes: int = 30,
) -> tuple[str, int]:
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=expire_minutes)
    payload = {
        "sub": user_id,
        "email": email,
        "role": role,
        "type": "access",
        "jti": uuid.uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(payload, secret_key, algorithm=algorithm)
    return token, expire_minutes * 60


def create_refresh_token(
    *,
    user_id: str,
    email: str,
    role: str,
    secret_key: str,
    algorithm: str = "HS256",
    expire_days: int = 7,
) -> tuple[str, str, str, int]:
    now = datetime.now(timezone.utc)
    exp = now + timedelta(days=expire_days)
    jti = uuid.uuid4().hex
    payload = {
        "sub": user_id,
        "email": email,
        "role": role,
        "type": "refresh",
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(payload, secret_key, algorithm=algorithm)
    return token, jti, exp.isoformat(), expire_days * 86400


def decode_jwt_token(
    token: str,
    secret_key: str,
    algorithm: str = "HS256",
    expected_type: str = "access",
) -> dict[str, Any]:
    payload = jwt.decode(token, secret_key, algorithms=[algorithm])
    if payload.get("type") != expected_type:
        raise jwt.InvalidTokenError(f"Expected token type '{expected_type}'")
    return payload
