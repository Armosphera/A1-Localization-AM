#!/usr/bin/env python3
"""A1 TTS — loopback Piper text-to-speech sidecar (v0.1.0).

Mirror of the a1_dictation STT sidecar, for voice-conversation mode. The
gateway/addon posts text here, this service synthesizes it with a LOCAL
Piper voice and returns wav. Nothing leaves the machine.

Endpoints:
  GET  /health                 -> {status, voices, loaded}
  POST /speak?lang=hy          -> audio/wav
       body: UTF-8 text (<= MAX_TEXT chars)

Voice resolution: A1_TTS_VOICE_DIR (default the mounted /voices) holds
`<code>-*.onnx` + `.onnx.json` pairs. lang -> the first voice whose file
starts with the Piper locale for that language (hy->hy_AM, ru->ru_RU,
ar->ar_JO, en->en_US); unknown language falls back to en, then to any voice.

Binds loopback by default (A1_TTS_BIND=0.0.0.0 in the container, where the
port is exposed only to the compose network + host loopback).
"""

from __future__ import annotations

import glob
import io
import json
import os
import re
import threading
import wave
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

BIND_HOST = os.environ.get("A1_TTS_BIND", "127.0.0.1")
BIND_PORT = int(os.environ.get("A1_TTS_PORT", "8092"))
VOICE_DIR = os.environ.get("A1_TTS_VOICE_DIR",
                           str(Path.home() / ".cache/a1_dictation/piper-voices"))
MAX_TEXT = 4000
LANG_RE = re.compile(r"^[a-z]{2,3}$")
LOCALE = {"hy": "hy_AM", "ru": "ru_RU", "ar": "ar_JO", "en": "en_US"}

_lock = threading.Lock()
_voices: dict[str, object] = {}
_index: dict[str, str] | None = None


def voice_index() -> dict[str, str]:
    """Map Piper locale prefix -> onnx path, from the voice directory."""
    global _index
    if _index is None:
        found: dict[str, str] = {}
        for onnx in sorted(glob.glob(os.path.join(VOICE_DIR, "*.onnx"))):
            name = os.path.basename(onnx)
            locale = name.split("-")[0]  # e.g. hy_AM-gor-medium.onnx -> hy_AM
            found.setdefault(locale, onnx)
        _index = found
    return _index


def resolve_voice_path(lang: str | None) -> str | None:
    index = voice_index()
    if not index:
        return None
    locale = LOCALE.get(lang or "", "")
    return index.get(locale) or index.get("en_US") or next(iter(index.values()))


def get_voice(path: str):
    with _lock:
        if path not in _voices:
            if os.environ.get("A1_TTS_FAKE") == "1":
                class _Fake:
                    def synthesize_wav(self, text, wf):
                        wf.setnchannels(1)
                        wf.setsampwidth(2)
                        wf.setframerate(22050)
                        wf.writeframes(b"\x00\x00" * 2205)  # 0.1 s silence
                _voices[path] = _Fake()
            else:
                from piper import PiperVoice

                _voices[path] = PiperVoice.load(path, path + ".json")
        return _voices[path]


def sanitize_lang(raw: str) -> str | None:
    value = (raw or "").strip().lower()
    return value if LANG_RE.fullmatch(value) else None


class Handler(BaseHTTPRequestHandler):
    server_version = "A1TTS/0.1.0"

    def _json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):  # value-free
        print(f"{self.command} {self.path.split('?')[0]}", flush=True)

    def do_GET(self):
        if self.path.split("?")[0] == "/health":
            self._json(200, {"status": "ok",
                             "voices": sorted(voice_index().keys()),
                             "loaded": sorted(os.path.basename(p) for p in _voices)})
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        if self.path.split("?")[0] != "/speak":
            self._json(404, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0 or length > MAX_TEXT * 4:
            self._json(413, {"error": "text size out of bounds"})
            return
        text = self.rfile.read(length).decode("utf-8", errors="replace").strip()
        if not text:
            self._json(400, {"error": "empty text"})
            return
        lang = None
        for pair in self.path.partition("?")[2].split("&"):
            if pair.startswith("lang="):
                lang = sanitize_lang(pair[5:])
        path = resolve_voice_path(lang)
        if not path:
            self._json(503, {"error": "no voice available"})
            return
        try:
            voice = get_voice(path)
            buffer = io.BytesIO()
            with _lock, wave.open(buffer, "wb") as wav:
                voice.synthesize_wav(text[:MAX_TEXT], wav)
            audio = buffer.getvalue()
        except Exception as error:  # noqa: BLE001 — report, never crash
            self._json(500, {"error": type(error).__name__})
            return
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Content-Length", str(len(audio)))
        self.send_header("X-A1-Voice", os.path.basename(path))
        self.end_headers()
        self.wfile.write(audio)


def main() -> None:
    server = HTTPServer((BIND_HOST, BIND_PORT), Handler)
    print(f"a1-tts: listening on {BIND_HOST}:{BIND_PORT} "
          f"voices={sorted(voice_index().keys())}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
