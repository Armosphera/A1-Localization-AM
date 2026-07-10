#!/usr/bin/env python3
"""Local stdlib-only mock for Odoo 19 JSON-2 endpoints used by A1 tests.

The server accepts POST /json/2/{model}/{method}. It is not Odoo; it only
validates request shape, authorization header presence and A1 accounting
blocklist rules.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ACCOUNTING_MODELS = {"account.move", "account.move.line", "account.account", "account.journal", "account.tax"}
PATH_RE = re.compile(r"^/json/2/([^/]+)/([^/]+)$")

@dataclass
class RecordedCall:
    model: str
    method: str
    body: dict[str, Any]
    database: str | None

class MockOdooState:
    def __init__(self) -> None:
        self.calls: list[RecordedCall] = []

    def to_json(self) -> dict[str, Any]:
        return {"calls": [asdict(c) for c in self.calls]}

class MockOdooJson2Handler(BaseHTTPRequestHandler):
    server_version = "A1MockOdooJson2/0.7"

    def log_message(self, fmt: str, *args: Any) -> None:  # quiet by default
        if getattr(self.server, "verbose", False):
            super().log_message(fmt, *args)

    @property
    def state(self) -> MockOdooState:
        return self.server.state  # type: ignore[attr-defined]

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        if self.path == "/health":
            return self._send_json(200, {"ok": True, "service": "a1-mock-odoo-json2"})
        if self.path == "/calls":
            return self._send_json(200, self.state.to_json())
        return self._send_json(404, {"ok": False, "error": "not_found"})

    def do_POST(self) -> None:
        m = PATH_RE.match(self.path)
        if not m:
            return self._send_json(404, {"ok": False, "error": "invalid_json2_path"})
        model, method = m.group(1), m.group(2)
        auth = self.headers.get("Authorization", "")
        if not auth.lower().startswith("bearer "):
            return self._send_json(401, {"ok": False, "error": "missing_bearer_auth"})
        if model in ACCOUNTING_MODELS or model.startswith("account."):
            return self._send_json(403, {"ok": False, "error": "accounting_model_blocked", "model": model})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8") if length else "{}"
            body = json.loads(raw or "{}")
            if not isinstance(body, dict):
                raise ValueError("body must be object")
        except Exception as exc:
            return self._send_json(400, {"ok": False, "error": f"bad_json: {exc}"})
        self.state.calls.append(RecordedCall(model=model, method=method, body=body, database=self.headers.get("X-Odoo-Database")))
        if model == "a1.legacy.bridge" and method == "json2_stage_records":
            records = body.get("records", [])
            if not isinstance(records, list):
                return self._send_json(400, {"ok": False, "error": "records_must_be_array"})
            return self._send_json(200, {"ok": True, "batch_id": "MOCK-STAGE-0001", "records": len(records), "mode": "preview"})
        return self._send_json(200, {"ok": True, "model": model, "method": method})

def make_server(host: str, port: int, verbose: bool = False) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), MockOdooJson2Handler)
    server.state = MockOdooState()  # type: ignore[attr-defined]
    server.verbose = verbose  # type: ignore[attr-defined]
    return server

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run local mock Odoo JSON-2 server for A1 offline E2E tests.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8069)
    parser.add_argument("--calls-out", help="Optional path to write recorded calls on shutdown.")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)
    server = make_server(args.host, args.port, args.verbose)
    print(json.dumps({"ok": True, "url": f"http://{args.host}:{args.port}/json/2"}, indent=2))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if args.calls_out:
            Path(args.calls_out).write_text(json.dumps(server.state.to_json(), indent=2), encoding="utf-8")  # type: ignore[attr-defined]
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
