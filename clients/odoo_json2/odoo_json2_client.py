"""Small stdlib-only Odoo 19 JSON-2 client for A1 integration tests.

It is deliberately minimal: one transaction per model method call, bearer API
key auth, optional X-Odoo-Database header, no XML-RPC/legacy JSON-RPC fallback.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Mapping

@dataclass(frozen=True)
class OdooJson2Config:
    base_url: str
    api_key: str
    database: str | None = None
    timeout_seconds: int = 30

class OdooJson2Error(RuntimeError):
    pass

class OdooJson2Client:
    def __init__(self, config: OdooJson2Config):
        self.config = config
        self.base_url = config.base_url.rstrip("/")
        if not self.base_url.endswith("/json/2"):
            self.base_url = self.base_url + "/json/2"

    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"bearer {self.config.api_key}",
            "User-Agent": "A1-Suite-Odoo-JSON2/0.3",
        }
        if self.config.database:
            headers["X-Odoo-Database"] = self.config.database
        return headers

    def call(self, model: str, method: str, payload: Mapping[str, Any] | None = None) -> Any:
        if not model or "/" in model or ".." in model:
            raise ValueError("Invalid Odoo model name.")
        if not method or "/" in method or ".." in method:
            raise ValueError("Invalid Odoo method name.")
        body = json.dumps(dict(payload or {})).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/{model}/{method}",
            data=body,
            headers=self._headers(),
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.config.timeout_seconds) as res:
                raw = res.read().decode("utf-8")
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise OdooJson2Error(f"Odoo JSON-2 call failed: HTTP {exc.code}: {detail[:1000]}") from exc
        except urllib.error.URLError as exc:
            raise OdooJson2Error(f"Odoo JSON-2 connection failed: {exc}") from exc

    def search(self, model: str, domain: list[Any], *, context: dict[str, Any] | None = None) -> list[int]:
        return self.call(model, "search", {"domain": domain, "context": context or {}})

    def read(self, model: str, ids: list[int], fields: list[str], *, context: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        return self.call(model, "read", {"ids": ids, "fields": fields, "context": context or {}})

    def search_read(self, model: str, domain: list[Any], fields: list[str], *, limit: int | None = None, context: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        payload: dict[str, Any] = {"domain": domain, "fields": fields, "context": context or {}}
        if limit is not None:
            payload["limit"] = limit
        return self.call(model, "search_read", payload)
