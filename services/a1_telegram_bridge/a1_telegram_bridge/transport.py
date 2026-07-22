"""Minimal Telegram Bot API transport (stdlib only) and update filtering.

Long-polling only: the bridge makes outbound HTTPS calls and never binds a
port, so no inbound webhook has to be exposed from an on-premise host.
"""

from __future__ import annotations

import hashlib
import json
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import PurePosixPath

from .secure_state import SecureStateError, strict_json_loads

API_ROOT = "https://api.telegram.org"
MAX_MESSAGE_CHARS = 3_500
MAX_INPUT_MESSAGE_CHARS = 32_000
MAX_API_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_VOICE_BYTES = 20 * 1024 * 1024
MAX_OUTBOUND_AUDIO_BYTES = 20 * 1024 * 1024
MAX_UPDATES = 100
POLL_TIMEOUT = 25
TOKEN_RE = re.compile(r"[1-9][0-9]{5,15}:[A-Za-z0-9_-]{20,128}\Z")
FILE_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,512}\Z")
METHODS = frozenset({"getFile", "getUpdates", "sendAudio", "sendMessage", "sendVoice"})


class TransportError(RuntimeError):
    """A Telegram API call failed in a way the caller must handle."""


@dataclass(frozen=True)
class Incoming:
    """One accepted private-chat message: text, or a voice note to fetch."""

    update_id: int
    chat_id: int
    text: str
    voice_file_id: str = ""
    voice_file_size: int = 0

    @property
    def is_voice(self) -> bool:
        return bool(self.voice_file_id)


def accept_update(update: dict) -> Incoming | None:
    """Return the message to serve, or None if it must be ignored.

    DM-ONLY INGESTION. Anything whose chat.type is not "private" is dropped
    before it is parsed, logged, or audited: a bot added to a group receives
    every message in that group, which is not a boundary this bridge is
    willing to hold. Edited messages, captions, and non-text payloads are also
    ignored — the agent contract is text in, text out.
    """
    if not isinstance(update, dict):
        return None
    update_id = update.get("update_id")
    if isinstance(update_id, bool) or not isinstance(update_id, int) or update_id < 0:
        return None
    message = update.get("message")
    if not isinstance(message, dict):
        return None
    chat = message.get("chat")
    if not isinstance(chat, dict) or chat.get("type") != "private":
        return None
    chat_id = chat.get("id")
    if isinstance(chat_id, bool) or not isinstance(chat_id, int) or chat_id <= 0:
        return None
    voice = message.get("voice")
    if isinstance(voice, dict):
        file_id = voice.get("file_id")
        file_size = voice.get("file_size", 0)
        if (
            not isinstance(file_id, str)
            or FILE_ID_RE.fullmatch(file_id) is None
            or isinstance(file_size, bool)
            or not isinstance(file_size, int)
            or not 0 <= file_size <= MAX_VOICE_BYTES
        ):
            return None
        return Incoming(update_id=update_id, chat_id=chat_id, text="",
                        voice_file_id=file_id,
                        voice_file_size=file_size)
    text = message.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_INPUT_MESSAGE_CHARS:
        return None
    return Incoming(update_id=update_id, chat_id=chat_id, text=text.strip())


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001, ANN201
        return None


class TelegramTransport:
    def __init__(self, token: str, *, timeout: float = 30.0) -> None:
        if not isinstance(token, str) or TOKEN_RE.fullmatch(token) is None:
            raise TransportError("telegram bot token is missing or malformed")
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 1 <= timeout <= 120:
            raise TransportError("telegram transport timeout is invalid")
        self._base = f"{API_ROOT}/bot{token}"
        self._timeout = timeout
        context = ssl.create_default_context()
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        self._opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPSHandler(context=context),
            _NoRedirect(),
        )

    def _call(self, method: str, payload: dict, *, timeout: float | None = None) -> dict:
        if method not in METHODS:
            raise TransportError("telegram method is outside the exact allowlist")
        if not isinstance(payload, dict):
            raise TransportError("telegram request payload must be an object")
        try:
            encoded = json.dumps(payload, allow_nan=False, separators=(",", ":")).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise TransportError("telegram request payload is not strict JSON") from exc
        request = urllib.request.Request(
            f"{self._base}/{method}",
            data=encoded,
            headers={"Content-Type": "application/json"},
        )
        try:
            with self._opener.open(request, timeout=timeout or self._timeout) as response:
                raw = response.read(MAX_API_RESPONSE_BYTES + 1)
                if len(raw) > MAX_API_RESPONSE_BYTES:
                    raise TransportError("telegram API response exceeds the bounded size")
                body = strict_json_loads(raw, label="Telegram API response")
        except (urllib.error.URLError, TimeoutError, OSError, SecureStateError):
            raise TransportError(f"telegram {method} failed") from None
        if not isinstance(body, dict) or not body.get("ok"):
            raise TransportError(f"telegram {method} rejected the request")
        return body

    def get_updates(self, offset: int) -> list[dict]:
        body = self._call(
            "getUpdates",
            {"offset": offset, "timeout": POLL_TIMEOUT, "allowed_updates": ["message"]},
            timeout=POLL_TIMEOUT + 10,
        )
        result = body.get("result")
        if not isinstance(result, list) or len(result) > MAX_UPDATES or any(not isinstance(item, dict) for item in result):
            raise TransportError("telegram update batch is malformed or exceeds its bound")
        return result

    def file_bytes(self, file_id: str, limit: int = MAX_VOICE_BYTES) -> bytes:
        """Download one Telegram file (voice notes are a few hundred KB)."""
        if (
            not isinstance(file_id, str)
            or FILE_ID_RE.fullmatch(file_id) is None
            or isinstance(limit, bool)
            or not isinstance(limit, int)
            or not 1 <= limit <= MAX_VOICE_BYTES
        ):
            raise TransportError("telegram file request is malformed")
        info = self._call("getFile", {"file_id": file_id})
        path = (info.get("result") or {}).get("file_path")
        if not isinstance(path, str) or not 1 <= len(path) <= 1024:
            raise TransportError("telegram getFile returned no usable path")
        parsed_path = PurePosixPath(path)
        if (
            parsed_path.is_absolute()
            or any(part in {"", ".", ".."} for part in parsed_path.parts)
            or "//" in path
            or "\\" in path
            or any(ord(character) < 32 or ord(character) == 127 for character in path)
        ):
            raise TransportError("telegram getFile returned no usable path")
        safe_path = urllib.parse.quote(path, safe="/._-")
        url = f"{API_ROOT}/file/bot{self._base.rsplit('/bot', 1)[1]}/{safe_path}"
        try:
            with self._opener.open(url, timeout=60) as response:
                payload = response.read(limit + 1)
        except (urllib.error.URLError, TimeoutError, OSError):
            raise TransportError("telegram file download failed") from None
        if len(payload) > limit:
            raise TransportError("telegram file exceeds the size limit")
        return payload

    def send_voice(self, chat_id: int, payload: bytes, method: str,
                   mime: str) -> None:
        """Send a spoken reply (multipart; stdlib only)."""
        expected_mime = {"sendVoice": "audio/ogg", "sendAudio": "audio/wav"}
        if (
            isinstance(chat_id, bool)
            or not isinstance(chat_id, int)
            or chat_id <= 0
            or not isinstance(payload, bytes)
            or not 1 <= len(payload) <= MAX_OUTBOUND_AUDIO_BYTES
            or method not in expected_mime
            or mime != expected_mime.get(method)
        ):
            raise TransportError("telegram voice reply is malformed or outside its bound")
        field = "voice" if method == "sendVoice" else "audio"
        name = "reply.ogg" if method == "sendVoice" else "reply.wav"
        boundary = "----a1voice" + hashlib.sha256(payload[:64]).hexdigest()[:16]
        out = bytearray()
        out += (f"--{boundary}\r\nContent-Disposition: form-data; "
                f'name="chat_id"\r\n\r\n{chat_id}\r\n').encode()
        out += (f"--{boundary}\r\nContent-Disposition: form-data; "
                f'name="{field}"; filename="{name}"\r\n'
                f"Content-Type: {mime}\r\n\r\n").encode()
        out += payload
        out += f"\r\n--{boundary}--\r\n".encode()
        request = urllib.request.Request(
            f"{self._base}/{method}", data=bytes(out),
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        try:
            with self._opener.open(request, timeout=60) as response:
                raw = response.read(MAX_API_RESPONSE_BYTES + 1)
                if len(raw) > MAX_API_RESPONSE_BYTES:
                    raise TransportError("telegram API response exceeds the bounded size")
                body = strict_json_loads(raw, label="Telegram API response")
        except (urllib.error.URLError, TimeoutError, OSError, SecureStateError):
            raise TransportError(f"telegram {method} failed") from None
        if not isinstance(body, dict) or not body.get("ok"):
            raise TransportError(f"telegram {method} rejected the request")

    def send_message(self, chat_id: int, text: str) -> None:
        # Telegram rejects oversized payloads; truncate rather than fail the turn.
        if (
            isinstance(chat_id, bool)
            or not isinstance(chat_id, int)
            or chat_id <= 0
            or not isinstance(text, str)
            or not text
        ):
            raise TransportError("telegram message reply is malformed")
        trimmed = text if len(text) <= MAX_MESSAGE_CHARS else text[: MAX_MESSAGE_CHARS - 1] + "…"
        self._call("sendMessage", {"chat_id": chat_id, "text": trimmed})
