#!/usr/bin/env python3
"""A1 Dictation — loopback Whisper STT sidecar (v0.1.0).

Serves the A1 Suite dictation widget: the Odoo addon proxies browser audio
here, this service transcribes it with a LOCAL faster-whisper model and
returns text. Nothing leaves the machine.

Endpoints:
  GET  /health                    -> {status, model, loaded}
  POST /transcribe[?lang=hy]      -> {text, language, probability, seconds}
       body: raw audio bytes (webm/ogg/wav/m4a — anything PyAV decodes)

Two-model registry:
  hy               -> the Armenian fine-tune ($A1_DICTATION_MODEL_DIR); it
                      force-outputs Armenian, so it must NEVER see other
                      languages (verified: English audio comes back as
                      Armenian phonetic transliteration)
  ru / en / ar / … -> the generic multilingual model
                      ($A1_DICTATION_GENERIC_MODEL_DIR); any Whisper
                      language code works, "auto" autodetects
Armenian model resolution keeps the original fallback order; the generic
model is optional — without it, non-hy requests fail explicitly rather
than mis-transcribing through the Armenian fine-tune.

Binds 127.0.0.1 only. Single worker; requests are serialized — dictation
clips are short and the widget shows a busy state.
"""

from __future__ import annotations

import glob
import io
import json
import os
import re
import threading
import time
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

# Loopback by default (host-run dev). In the container set
# A1_DICTATION_BIND=0.0.0.0 — the port is exposed only to the compose network
# and host loopback (compose publishes 127.0.0.1:8091), never the LAN.
BIND_HOST = os.environ.get("A1_DICTATION_BIND", "127.0.0.1")
BIND_PORT = int(os.environ.get("A1_DICTATION_PORT", "8091"))
MAX_BODY = 16 * 1024 * 1024  # 16 MB ≈ several minutes of opus
LANG_RE = re.compile(r"^[a-z]{2,3}$")

# Greedy decoding (beam_size=1) mangles exactly the tokens that matter here —
# counterparty and product names. Whisper's own default is 5; on short
# dictation clips the extra cost is well under a second.
BEAM_SIZE = int(os.environ.get("A1_DICTATION_BEAM_SIZE", "5"))
# Domain vocabulary biases the decoder toward names it would otherwise
# invent ("Արմոսֆերա" came back as "արմոսհրայի"). One term per line; each
# install adds its own counterparties, so this is a mounted file, not a
# baked-in constant.
HOTWORDS_FILE = os.environ.get("A1_DICTATION_HOTWORDS_FILE", "")
# Generic multilingual model (ru/en/ar/auto). Optional by design.
GENERIC_MODEL_DIR = os.environ.get("A1_DICTATION_GENERIC_MODEL_DIR", "")

# --- Remote STT backend (optional, opt-in, non-Armenian only) ----------------
# An install may route non-Armenian voice to a cloud transcriber (e.g. Google
# Chirp 3 via OpenRouter) for higher ru/en/ar accuracy than the local CPU model
# gives. This is a PRIVACY BOUNDARY — the audio leaves the machine — so it is:
#   - off unless BOTH a URL and a readable key file are configured;
#   - never used for Armenian, enforced in code below and not merely by leaving
#     "hy" out of the configured set: Armenian is the most sensitive language
#     and its model is local, so the exclusion must survive a careless config;
#   - a best-effort accelerator: any failure falls back to the local model, so
#     the machine never depends on the network to transcribe at all.
# The Odoo dictation widget's audio never leaves the machine and must not send a
# remote language; the Telegram bridge — whose audio already transited Telegram
# before A1 saw it — is the intended caller. The OpenAI-compatible
# /audio/transcriptions shape is assumed (OpenRouter and OpenAI both use it).
REMOTE_STT_URL = os.environ.get("A1_DICTATION_REMOTE_STT_URL", "").rstrip("/")
REMOTE_STT_MODEL = os.environ.get(
    "A1_DICTATION_REMOTE_STT_MODEL", "google/chirp-3")
REMOTE_STT_KEY_FILE = os.environ.get("A1_DICTATION_REMOTE_STT_KEY_FILE", "")
REMOTE_STT_TIMEOUT = float(os.environ.get("A1_DICTATION_REMOTE_STT_TIMEOUT", "30"))
# Configured eligible languages. Armenian and unknown-language audio are filtered
# out unconditionally: an "auto" clip may be Armenian, so it cannot cross the
# privacy boundary before local language detection.
REMOTE_LANGS = frozenset(
    token.strip()
    for token in os.environ.get("A1_DICTATION_REMOTE_LANGS", "").lower().split(",")
    if token.strip() and token.strip() not in {"hy", "auto"})


def load_hotwords() -> str:
    """Space-joined domain terms, or '' when no vocabulary is configured."""
    if not HOTWORDS_FILE:
        return ""
    try:
        lines = Path(HOTWORDS_FILE).read_text(encoding="utf-8").splitlines()
    except OSError:
        return ""  # a missing vocabulary must degrade, never break dictation
    return " ".join(line.strip() for line in lines
                    if line.strip() and not line.startswith("#"))

_lock = threading.Lock()
_model = None
_model_dir: str | None = None
_generic_model = None
_generic_error = ""
_hotwords = ""  # set in main(); read once, not per request
_remote_key = ""  # set in main() from the key file; never logged


def load_remote_key() -> str:
    """The cloud transcriber key, read from its file; '' when unset/unreadable."""
    if not REMOTE_STT_KEY_FILE:
        return ""
    try:
        return Path(REMOTE_STT_KEY_FILE).read_text(encoding="utf-8").strip()
    except OSError:
        return ""  # a missing key disables remote, it must never break dictation


def remote_eligible(lang: str) -> bool:
    """Whether this request may use the cloud transcriber.

    Armenian and unknown-language audio are refused here in code, not only by
    being absent from the configured set. "auto" cannot be sent remotely because
    it may contain Armenian speech that has not yet been identified locally.
    """
    return bool(REMOTE_STT_URL and _remote_key
                and lang not in {"hy", "auto"} and lang in REMOTE_LANGS)


def use_remote(backend: str, lang: str) -> bool:
    """Whether to call the cloud backend for this engine choice and language.

    "local" always stays on the machine; "remote"/"auto" use the cloud only
    for an explicit eligible non-Armenian language. Unknown-language requests
    stay local because they may contain Armenian. An unconfigured "remote" is
    therefore not an error — it simply resolves to local.
    """
    return backend in ("auto", "remote") and remote_eligible(lang)


def _multipart(audio: bytes, fields: dict) -> tuple[bytes, str]:
    """Encode an OpenAI-style /audio/transcriptions multipart/form-data body."""
    boundary = "----a1dictation" + uuid.uuid4().hex
    parts = []
    for name, value in fields.items():
        parts.append(f"--{boundary}\r\n".encode())
        parts.append(
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode())
        parts.append(str(value).encode("utf-8") + b"\r\n")
    parts.append(f"--{boundary}\r\n".encode())
    parts.append(
        b'Content-Disposition: form-data; name="file"; filename="clip.ogg"\r\n')
    parts.append(b"Content-Type: application/octet-stream\r\n\r\n")
    parts.append(audio + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), boundary


def remote_transcribe(audio: bytes, lang: str) -> tuple[str, str] | None:
    """Transcribe via the cloud backend; None on any failure so the caller falls
    back to the local model. Never raises: the local model is the safety net, so
    a network or provider fault degrades to local transcription, not an error.
    """
    fields = {"model": REMOTE_STT_MODEL, "response_format": "json"}
    if lang != "auto":
        fields["language"] = lang
    body, boundary = _multipart(audio, fields)
    request = urllib.request.Request(
        REMOTE_STT_URL, data=body, headers={
            "Authorization": f"Bearer {_remote_key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(request, timeout=REMOTE_STT_TIMEOUT) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except Exception:  # noqa: BLE001 — any failure means "use the local model"
        return None
    text = str(payload.get("text", "")).strip()
    if not text:
        return None
    detected = str(payload.get("language") or lang or "").strip() or lang
    return text, detected


def resolve_model_dir() -> str:
    explicit = os.environ.get("A1_DICTATION_MODEL_DIR", "")
    if explicit:
        return explicit
    converted = Path.home() / ".cache" / "a1_dictation" / "ct2-armenian-turbo"
    if (converted / "model.bin").exists():
        return str(converted)
    snaps = glob.glob(str(Path.home() / ".cache/huggingface/hub"
                          "/models--Systran--faster-whisper-large-v3/snapshots/*"))
    if snaps:
        return snaps[0]
    raise SystemExit("no local STT model found; set A1_DICTATION_MODEL_DIR")


def get_model():
    global _model, _model_dir
    with _lock:
        if _model is None:
            if os.environ.get("A1_DICTATION_FAKE") == "1":
                _model_dir = "FAKE"

                class _Fake:
                    def transcribe(self, path, **kw):
                        class Info:
                            language = kw.get("language") or "hy"
                            language_probability = 1.0
                        class Seg:
                            text = "ՓՈՐՁՆԱԿԱՆ"
                        return iter([Seg()]), Info()

                _model = _Fake()
            else:
                from faster_whisper import WhisperModel

                _model_dir = resolve_model_dir()
                _model = WhisperModel(_model_dir, device="cpu",
                                      compute_type="int8")
        return _model


def get_generic_model():
    """Lazy-load the multilingual model; remember a load failure once."""
    global _generic_model, _generic_error
    with _lock:
        if _generic_model is None and not _generic_error:
            if not GENERIC_MODEL_DIR:
                _generic_error = "not configured"
            elif os.environ.get("A1_DICTATION_FAKE") == "1":
                _generic_model = get_model()
            else:
                try:
                    from faster_whisper import WhisperModel

                    _generic_model = WhisperModel(
                        GENERIC_MODEL_DIR, device="cpu", compute_type="int8")
                except Exception as error:  # noqa: BLE001 — report, never crash
                    _generic_error = type(error).__name__
        return _generic_model


def sanitize_lang(raw: str) -> str | None:
    """'' or 'auto' -> None (autodetect); otherwise a short ISO code."""
    value = (raw or "").strip().lower()
    if value in ("", "auto"):
        return None
    return value if LANG_RE.fullmatch(value) else None


class Handler(BaseHTTPRequestHandler):
    server_version = "A1Dictation/0.1.0"

    def _json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):  # value-free logging
        print(f"{self.command} {self.path.split('?')[0]} {args[-1] if args else ''}",
              flush=True)

    def do_GET(self):
        if self.path.split("?")[0] == "/health":
            self._json(200, {"status": "ok",
                             "loaded": _model is not None,
                             "model": _model_dir or "(lazy)",
                             "generic_loaded": _generic_model is not None,
                             "generic_dir": GENERIC_MODEL_DIR or "(absent)",
                             "generic_error": _generic_error,
                             "languages": (["hy", "ru", "en", "ar", "auto"]
                                           if GENERIC_MODEL_DIR else ["hy"]),
                             "beam_size": BEAM_SIZE,
                             "hotwords": len(_hotwords.split()) if _hotwords else 0,
                             # Cloud backend status — never the key itself.
                             "remote_stt": {
                                 "enabled": bool(REMOTE_STT_URL and _remote_key),
                                 "model": (REMOTE_STT_MODEL if REMOTE_STT_URL
                                           else "(disabled)"),
                                 "languages": sorted(REMOTE_LANGS),
                                 "armenian_excluded": True,
                             }})
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        if self.path.split("?")[0] != "/transcribe":
            self._json(404, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0 or length > MAX_BODY:
            self._json(413, {"error": "audio size out of bounds"})
            return
        audio = self.rfile.read(length)
        query = self.path.partition("?")[2]
        raw_lang = ""
        backend = "auto"  # auto | local | remote — the caller's engine choice
        for pair in query.split("&"):
            if pair.startswith("lang="):
                raw_lang = pair[5:].strip().lower()
            elif pair.startswith("backend="):
                candidate = pair[8:].strip().lower()
                if candidate in ("auto", "local", "remote"):
                    backend = candidate
        # Route by language. The Armenian fine-tune answers ONLY hy — it
        # transliterates foreign speech into Armenian letters instead of
        # transcribing it — so everything else, including auto, goes to the
        # generic model. An absent lang keeps the historical meaning: every
        # existing caller (the Odoo dictation widget) means Armenian by it.
        if raw_lang in ("", "hy"):
            lang, use_armenian = "hy", True
        elif raw_lang == "auto" or LANG_RE.fullmatch(raw_lang):
            lang, use_armenian = raw_lang, False
        else:
            self._json(400, {"error": "unsupported lang parameter"})
            return
        started = time.time()
        try:
            if use_armenian:
                model = get_model()
                decode_lang = "hy"
                hotwords = _hotwords or None
            else:
                # The caller picks the engine: "local" forces the local Whisper,
                # "remote" and "auto" use the cloud transcriber when eligible.
                # Explicit Armenian never reaches here, and "auto" remains local
                # because unidentified audio may be Armenian. An unconfigured
                # "remote" also falls to local.
                remote = (remote_transcribe(audio, lang)
                          if use_remote(backend, lang) else None)
                if remote is not None:
                    remote_text, remote_lang = remote
                    self._json(200, {
                        "text": remote_text,
                        "language": remote_lang,
                        "probability": 0.0,
                        "seconds": round(time.time() - started, 2),
                        "backend": "remote",
                        "model": REMOTE_STT_MODEL,
                    })
                    return
                model = get_generic_model()
                if model is None:
                    self._json(503, {"error": "generic model unavailable",
                                     "detail": _generic_error,
                                     "supported_now": ["hy"]})
                    return
                decode_lang = None if lang == "auto" else lang
                hotwords = None
            with _lock:
                # In-memory stream — no tempfile, so the container can run as
                # an unprivileged user with a read-only root filesystem.
                segments, info = model.transcribe(
                    io.BytesIO(audio), language=decode_lang, vad_filter=True,
                    beam_size=BEAM_SIZE, hotwords=hotwords,
                    # Each clip is an independent utterance; carrying context
                    # across them lets one bad decode poison the next.
                    condition_on_previous_text=False)
                text = " ".join(s.text.strip() for s in segments).strip()
        except Exception as error:  # noqa: BLE001 — report, never crash
            self._json(500, {"error": type(error).__name__})
            return
        self._json(200, {
            "text": text,
            "language": getattr(info, "language", lang or ""),
            "probability": round(getattr(info, "language_probability", 0.0), 3),
            "seconds": round(time.time() - started, 2),
            "backend": "local",
            "model": _model_dir if use_armenian else "generic",
        })


def main() -> None:
    global _hotwords, _remote_key
    _hotwords = load_hotwords()
    _remote_key = load_remote_key()
    if REMOTE_STT_URL and _remote_key:
        print(f"a1-dictation: remote STT enabled ({REMOTE_STT_MODEL}, "
              f"langs={sorted(REMOTE_LANGS)}, Armenian excluded)", flush=True)
    elif REMOTE_STT_URL:
        print("a1-dictation: remote STT configured but key file unreadable; "
              "staying fully local", flush=True)
    server = HTTPServer((BIND_HOST, BIND_PORT), Handler)
    print(f"a1-dictation: listening on {BIND_HOST}:{BIND_PORT}", flush=True)
    if os.environ.get("A1_DICTATION_PRELOAD", "1") == "1":
        threading.Thread(target=get_model, daemon=True).start()
    server.serve_forever()


if __name__ == "__main__":
    main()
