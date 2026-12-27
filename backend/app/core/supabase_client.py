"""Unified Supabase REST + RPC + Storage Admin Client (service_role backend persistence).

When `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` (secret key) are configured in `.env`,
ALL application data (users, refresh tokens, avatars, LLM providers, failover logs,
documents, pgvector chunks, Knowledge Graph, chat logs, feedback, unanswered questions)
are stored 100% in Supabase PostgreSQL + Supabase Storage.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class SupabaseAdminClient:
    """Thread-safe PostgREST + RPC + Storage client authenticated with `service_role`."""

    def __init__(self, supabase_url: str = "", service_role_key: str = "") -> None:
        self.url = supabase_url.strip().rstrip("/")
        key = service_role_key.strip()
        self.key = "" if key.startswith("sb_publishable_") else key
        self.enabled = bool(self.url and self.key)
        self._http = httpx.Client(
            timeout=25.0,
            limits=httpx.Limits(max_keepalive_connections=15, max_connections=30),
        )

    @property
    def storage_mode(self) -> str:
        return "supabase_cloud" if self.enabled else "local_fallback"

    def _headers(
        self,
        content_type: str = "application/json",
        extra: dict[str, str] | None = None,
    ) -> dict[str, str]:
        h = {
            "apikey": self.key,
            "Authorization": f"Bearer {self.key}",
            "Content-Type": content_type,
        }
        if extra:
            h.update(extra)
        return h

    def select(
        self, table: str, params: dict[str, Any] | list[tuple[str, Any]] | None = None
    ) -> list[dict[str, Any]]:
        resp = self._http.get(
            f"{self.url}/rest/v1/{table}",
            params=params,
            headers=self._headers(),
        )
        resp.raise_for_status()
        data = resp.json()
        return data if isinstance(data, list) else []

    def select_one(
        self, table: str, params: dict[str, Any] | list[tuple[str, Any]] | None = None
    ) -> dict[str, Any] | None:
        rows = self.select(table, params=params)
        return rows[0] if rows else None

    def insert(
        self,
        table: str,
        payload: dict[str, Any] | list[dict[str, Any]],
        *,
        upsert: bool = False,
        on_conflict: str | None = None,
        returning: bool = True,
    ) -> list[dict[str, Any]]:
        prefer_parts: list[str] = []
        if upsert:
            prefer_parts.append("resolution=merge-duplicates")
        prefer_parts.append("return=representation" if returning else "return=minimal")
        params = {"on_conflict": on_conflict} if on_conflict else None
        resp = self._http.post(
            f"{self.url}/rest/v1/{table}",
            params=params,
            headers=self._headers(extra={"Prefer": ",".join(prefer_parts)}),
            json=payload,
        )
        resp.raise_for_status()
        if not returning or not resp.content:
            return []
        data = resp.json()
        return data if isinstance(data, list) else [data]

    def patch(
        self,
        table: str,
        filters: dict[str, Any],
        payload: dict[str, Any],
        *,
        returning: bool = True,
    ) -> list[dict[str, Any]]:
        resp = self._http.patch(
            f"{self.url}/rest/v1/{table}",
            params=filters,
            headers=self._headers(
                extra={"Prefer": "return=representation" if returning else "return=minimal"}
            ),
            json=payload,
        )
        resp.raise_for_status()
        if not returning or not resp.content:
            return []
        data = resp.json()
        return data if isinstance(data, list) else [data]

    def delete(
        self,
        table: str,
        filters: dict[str, Any],
        *,
        returning: bool = False,
    ) -> list[dict[str, Any]]:
        resp = self._http.delete(
            f"{self.url}/rest/v1/{table}",
            params=filters,
            headers=self._headers(
                extra={"Prefer": "return=representation" if returning else "return=minimal"}
            ),
        )
        resp.raise_for_status()
        if not returning or not resp.content:
            return []
        data = resp.json()
        return data if isinstance(data, list) else [data]

    def rpc(self, fn_name: str, payload: dict[str, Any] | None = None) -> Any:
        resp = self._http.post(
            f"{self.url}/rest/v1/rpc/{fn_name}",
            headers=self._headers(),
            json=payload or {},
        )
        resp.raise_for_status()
        return resp.json() if resp.content else None

    def upload_file(
        self,
        bucket: str,
        object_path: str,
        data: bytes,
        content_type: str = "application/octet-stream",
        *,
        upsert: bool = True,
    ) -> str:
        clean_path = object_path.lstrip("/")
        resp = self._http.post(
            f"{self.url}/storage/v1/object/{bucket}/{clean_path}",
            headers=self._headers(
                content_type=content_type,
                extra={"x-upsert": "true" if upsert else "false"},
            ),
            content=data,
        )
        resp.raise_for_status()
        return clean_path

    def delete_file(self, bucket: str, object_path: str) -> None:
        clean_path = object_path.lstrip("/")
        try:
            resp = self._http.request(
                "DELETE",
                f"{self.url}/storage/v1/object/{bucket}",
                headers=self._headers(),
                json={"prefixes": [clean_path]},
            )
            resp.raise_for_status()
        except Exception as exc:
            logger.warning("Supabase storage delete %s/%s skipped: %s", bucket, clean_path, exc)

    def public_url(self, bucket: str, object_path: str) -> str:
        return f"{self.url}/storage/v1/object/public/{bucket}/{object_path.lstrip('/')}"
