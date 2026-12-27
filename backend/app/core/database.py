"""SQLite persistence layer for users, JWT refresh tokens, LLM providers, chats, feedback, unanswered queries, and documents."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    phone TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'student' CHECK (role IN ('admin', 'student')),
    avatar_url TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS refresh_tokens (
    jti TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    revoked INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_refresh_tokens_user_id ON refresh_tokens(user_id);

CREATE TABLE IF NOT EXISTS llm_providers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    provider_type TEXT NOT NULL,
    base_url TEXT NOT NULL,
    model_name TEXT NOT NULL,
    api_key_encrypted TEXT NOT NULL,
    api_key_masked TEXT NOT NULL,
    priority INTEGER NOT NULL DEFAULT 10,
    is_enabled INTEGER NOT NULL DEFAULT 1,
    timeout_seconds REAL NOT NULL DEFAULT 25.0,
    status TEXT NOT NULL DEFAULT 'healthy',
    cooldown_until TEXT,
    consecutive_failures INTEGER NOT NULL DEFAULT 0,
    total_requests INTEGER NOT NULL DEFAULT 0,
    total_successes INTEGER NOT NULL DEFAULT 0,
    total_failures INTEGER NOT NULL DEFAULT 0,
    avg_latency_ms REAL NOT NULL DEFAULT 0.0,
    last_error TEXT,
    last_used_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS failover_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id TEXT NOT NULL,
    from_provider_id TEXT,
    from_provider_name TEXT,
    to_provider_id TEXT,
    to_provider_name TEXT,
    error_type TEXT NOT NULL,
    error_message TEXT NOT NULL,
    http_status INTEGER,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chat_logs (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    user_id TEXT,
    user_email TEXT,
    question TEXT NOT NULL,
    rewritten_question TEXT,
    route TEXT NOT NULL,
    sub_queries_json TEXT,
    answer TEXT NOT NULL,
    citations_json TEXT,
    provider_id TEXT,
    provider_name TEXT,
    model_name TEXT,
    failover_triggered INTEGER NOT NULL DEFAULT 0,
    ttft_ms REAL,
    total_latency_ms REAL,
    cache_hit INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_log_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    user_id TEXT,
    user_email TEXT,
    rating INTEGER NOT NULL,
    comment TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS unanswered_questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_log_id TEXT,
    user_id TEXT,
    user_email TEXT,
    question TEXT NOT NULL,
    reason TEXT NOT NULL,          -- out_of_scope | low_confidence | negative_feedback
    status TEXT NOT NULL DEFAULT 'unresolved', -- unresolved | resolved
    admin_note TEXT,
    created_at TEXT NOT NULL,
    resolved_at TEXT
);

CREATE TABLE IF NOT EXISTS indexed_documents (
    doc_id TEXT PRIMARY KEY,
    doc_title TEXT NOT NULL,
    doc_type TEXT NOT NULL,
    academic_year TEXT NOT NULL,
    source_path TEXT NOT NULL,
    source_url TEXT,
    checksum TEXT NOT NULL,
    page_count INTEGER NOT NULL DEFAULT 1,
    parent_chunk_count INTEGER NOT NULL DEFAULT 0,
    child_chunk_count INTEGER NOT NULL DEFAULT 0,
    index_status TEXT NOT NULL DEFAULT 'indexed',
    error_message TEXT,
    indexed_at TEXT NOT NULL
);
"""

MIGRATION_COLUMNS: list[tuple[str, str, str]] = [
    ("chat_logs", "user_id", "TEXT"),
    ("chat_logs", "user_email", "TEXT"),
    ("feedback", "user_id", "TEXT"),
    ("feedback", "user_email", "TEXT"),
    ("indexed_documents", "index_status", "TEXT NOT NULL DEFAULT 'indexed'"),
    ("indexed_documents", "error_message", "TEXT"),
]


class Database:
    """Thread-safe lightweight SQLite helper with safe additive column migrations."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA_SQL)
            for table, col, col_def in MIGRATION_COLUMNS:
                existing = {
                    r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()
                }
                if col not in existing:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_def}")

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
