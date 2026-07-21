#!/usr/bin/env python3
"""A1 TTS loopback sidecar backed by the governed voice-selection runtime."""

from __future__ import annotations

import json
import os
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from a1_voice_tts import TTSRuntime, VoiceTTSError

BIND_HOST = os.environ.get("A1_TTS_BIND", "127.0.0.1")
BIND_PORT = int(os.environ.get("A1_TTS_PORT", "8092"))
MAX_REQUEST_BYTES = 64 * 1024
LANGUAGES = {"hy", "ru", "ar", "en"}

_state_lock = threading.Lock()
_runtime: TTSRuntime | None = None
_runtime_error: str | None = None
_runtime_loaded = False


def _repo_selection(server_path: Path | None = None) -> tuple[Path, Path]:
    for root in (server_path or Path(__file__)).resolve().parents:
        selection = root / "packaging/voice_tts_linux/selection.json"
        checksum = root / "packaging/voice_tts_linux/selection.sha256"
        if selection.is_file() and checksum.is_file():
            return selection, checksum
    return Path("/app/selection.json"), Path("/app/selection.sha256")


def load_runtime_from_environment(source: dict[str, str] | None = None) -> TTSRuntime:
    values = os.environ if source is None else source
    default_selection, default_checksum = _repo_selection()
    selection_path = Path(values.get("A1_TTS_SELECTION_PATH", str(default_selection)))
    selection_checksum = Path(values.get("A1_TTS_SELECTION_CHECKSUM_PATH", str(default_checksum)))
    manifest_raw = values.get("A1_TTS_MANIFEST_PATH", "").strip()
    checksum_raw = values.get("A1_TTS_MANIFEST_CHECKSUM_PATH", "").strip()
    if not manifest_raw or not checksum_raw:
        raise VoiceTTSError("runtime_manifest_not_configured")
    return TTSRuntime.load(
        selection_path=selection_path,
        selection_checksum_path=selection_checksum,
        manifest_path=Path(manifest_raw),
        manifest_checksum_path=Path(checksum_raw),
    )


def runtime_state() -> tuple[TTSRuntime | None, str | None]:
    global _runtime, _runtime_error, _runtime_loaded
    with _state_lock:
        if not _runtime_loaded:
            try:
                _runtime = load_runtime_from_environment()
            except VoiceTTSError as exc:
                _runtime_error = exc.code
            _runtime_loaded = True
        return _runtime, _runtime_error


def reset_runtime_for_tests() -> None:
    global _runtime, _runtime_error, _runtime_loaded
    with _state_lock:
        _runtime = None
        _runtime_error = None
        _runtime_loaded = False


class Handler(BaseHTTPRequestHandler):
    server_version = "A1TTS/0.2.0"

    def _json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):  # noqa: ANN001, ANN201, ARG002
        print(f"{self.command} {self.path.split('?', 1)[0]}", flush=True)

    def do_GET(self):  # noqa: N802
        if self.path.split("?", 1)[0] != "/health":
            self._json(404, {"error": "not_found"})
            return
        runtime, error = runtime_state()
        if runtime is None:
            status = "disabled" if error == "runtime_manifest_not_configured" else "misconfigured"
            self._json(200 if status == "disabled" else 503, {"error": error, "status": status})
            return
        self._json(
            200,
            {
                "languages": runtime.languages,
                "manifest_sha256": runtime.manifest.sha256,
                "scope": runtime.manifest.scope,
                "selection_sha256": runtime.selection_sha256,
                "status": "evaluation_ready",
            },
        )

    def do_POST(self):  # noqa: N802
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path != "/speak":
            self._json(404, {"error": "not_found"})
            return
        try:
            query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
        except ValueError:
            self._json(400, {"error": "query_invalid"})
            return
        languages = query.get("lang", [])
        if len(languages) != 1 or languages[0] not in LANGUAGES:
            self._json(400, {"error": "language_unsupported"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if not 0 < length <= MAX_REQUEST_BYTES:
            self._json(413, {"error": "text_size_invalid"})
            return
        try:
            text = self.rfile.read(length).decode("utf-8", errors="strict")
        except UnicodeError:
            self._json(400, {"error": "text_encoding_invalid"})
            return
        runtime, error = runtime_state()
        if runtime is None:
            self._json(503, {"error": error or "runtime_unavailable"})
            return
        classification = self.headers.get("X-A1-Data-Class", "operational").strip().lower()
        try:
            result = runtime.synthesize(text, language=languages[0], classification=classification)
        except VoiceTTSError as exc:
            status = 403 if exc.code in {"managed_customer_text_forbidden", "production_not_certified"} else 503
            if exc.code in {
                "data_classification_invalid",
                "language_unsupported",
                "normalized_text_too_large",
                "tts_text_invalid",
            }:
                status = 400
            self._json(status, {"error": exc.code})
            return
        receipt = result.receipt
        self.send_response(200)
        self.send_header("Content-Type", receipt.content_type)
        self.send_header("Content-Length", str(len(result.audio)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-A1-TTS-Candidate", receipt.candidate_id)
        self.send_header("X-A1-TTS-Output-SHA256", receipt.output_sha256)
        self.send_header("X-A1-TTS-Scope", receipt.scope)
        self.end_headers()
        self.wfile.write(result.audio)


def main() -> None:
    runtime, error = runtime_state()
    state = "evaluation_ready" if runtime is not None else f"disabled:{error}"
    server = ThreadingHTTPServer((BIND_HOST, BIND_PORT), Handler)
    print(f"a1-tts: listening on {BIND_HOST}:{BIND_PORT} state={state}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
