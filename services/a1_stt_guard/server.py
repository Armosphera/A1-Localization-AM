#!/usr/bin/env python3
"""Loopback-only HTTP service for the A1 transcript guard."""

from __future__ import annotations

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

try:
    from .guard import TranscriptGuard, build_guard_from_env, unavailable_result
except ImportError:  # Running as ``python server.py`` inside the image.
    from guard import TranscriptGuard, build_guard_from_env, unavailable_result

BIND_HOST = os.environ.get("A1_STT_GUARD_BIND", "127.0.0.1")
BIND_PORT = int(os.environ.get("A1_STT_GUARD_PORT", "8093"))
MAX_BODY = 64 * 1024

_lock = threading.Lock()
_guard: TranscriptGuard | None = None
_load_error = ""


def get_guard() -> TranscriptGuard | None:
    global _guard, _load_error
    with _lock:
        if _guard is None and not _load_error:
            try:
                _guard = build_guard_from_env()
            except Exception as error:  # noqa: BLE001 — keep the service alive
                _load_error = type(error).__name__
        return _guard


def preload() -> None:
    get_guard()


class Handler(BaseHTTPRequestHandler):
    server_version = "A1SttGuard/0.1.0"

    def _json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):  # value-free logging
        print(f"{self.command} {self.path.split('?')[0]}", flush=True)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path not in {"/health", "/ready"}:
            self._json(404, {"error": "not found"})
            return
        guard = get_guard()
        ready = guard is not None and guard.model_loaded and not _load_error
        payload = {
            "status": "ok" if ready else "degraded",
            "ready": ready,
            "load_error": _load_error,
        }
        if guard is not None:
            payload.update(guard.metadata())
        if path == "/ready" and not ready:
            self._json(503, payload)
        else:
            self._json(200, payload)

    def do_POST(self):
        if self.path.split("?", 1)[0] != "/validate":
            self._json(404, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0 or length > MAX_BODY:
            self._json(413, {"error": "request size out of bounds"})
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._json(400, {"error": "invalid_json"})
            return
        if not isinstance(payload, dict) or not isinstance(payload.get("text"), str):
            self._json(400, {"error": "text is required"})
            return
        guard = get_guard()
        result = (guard.evaluate(payload["text"], str(payload.get("language", "")))
                  if guard is not None else unavailable_result(
                      "model_load_error" if _load_error else "model_unavailable"))
        self._json(200, result.as_dict())


def main() -> None:
    if os.environ.get("A1_STT_GUARD_PRELOAD", "1") == "1":
        threading.Thread(target=preload, daemon=True).start()
    server = HTTPServer((BIND_HOST, BIND_PORT), Handler)
    print(f"a1-stt-guard: listening on {BIND_HOST}:{BIND_PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
