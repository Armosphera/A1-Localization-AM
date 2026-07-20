"""Minimal Telegram Bot API transport (stdlib only) and update filtering.

Long-polling only: the bridge makes outbound HTTPS calls and never binds a
port, so no inbound webhook has to be exposed from an on-premise host.
"""

from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

API_ROOT = "https://api.telegram.org"
MAX_MESSAGE_CHARS = 3_500
POLL_TIMEOUT = 25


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
    if not isinstance(update_id, int):
        return None
    message = update.get("message")
    if not isinstance(message, dict):
        return None
    chat = message.get("chat")
    if not isinstance(chat, dict) or chat.get("type") != "private":
        return None
    chat_id = chat.get("id")
    if not isinstance(chat_id, int):
        return None
    voice = message.get("voice")
    if isinstance(voice, dict) and isinstance(voice.get("file_id"), str):
        return Incoming(update_id=update_id, chat_id=chat_id, text="",
                        voice_file_id=voice["file_id"],
                        voice_file_size=int(voice.get("file_size") or 0))
    text = message.get("text")
    if not isinstance(text, str) or not text.strip():
        return None
    return Incoming(update_id=update_id, chat_id=chat_id, text=text.strip())


class TelegramTransport:
    def __init__(self, token: str, *, timeout: float = 30.0) -> None:
        if not token or "/" in token or "\n" in token:
            raise TransportError("telegram bot token is missing or malformed")
        self._base = f"{API_ROOT}/bot{token}"
        self._timeout = timeout

    def _call(self, method: str, payload: dict, *, timeout: float | None = None) -> dict:
        request = urllib.request.Request(
            f"{self._base}/{method}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout or self._timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
            raise TransportError(f"telegram {method} failed") from exc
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
        return result if isinstance(result, list) else []

    def file_bytes(self, file_id: str, limit: int = 20 * 1024 * 1024) -> bytes:
        """Download one Telegram file (voice notes are a few hundred KB)."""
        info = self._call("getFile", {"file_id": file_id})
        path = (info.get("result") or {}).get("file_path")
        if not path or ".." in path:
            raise TransportError("telegram getFile returned no usable path")
        url = f"{API_ROOT}/file/bot{self._base.rsplit('/bot', 1)[1]}/{path}"
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                payload = response.read(limit + 1)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise TransportError("telegram file download failed") from exc
        if len(payload) > limit:
            raise TransportError("telegram file exceeds the size limit")
        return payload

    def send_voice(self, chat_id: int, payload: bytes, method: str,
                   mime: str) -> None:
        """Send a spoken reply (multipart; stdlib only)."""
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
            with urllib.request.urlopen(request, timeout=60) as response:
                body = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, OSError,
                json.JSONDecodeError) as exc:
            raise TransportError(f"telegram {method} failed") from exc
        if not isinstance(body, dict) or not body.get("ok"):
            raise TransportError(f"telegram {method} rejected the request")

    def send_message(self, chat_id: int, text: str) -> None:
        # Telegram rejects oversized payloads; truncate rather than fail the turn.
        trimmed = text if len(text) <= MAX_MESSAGE_CHARS else text[: MAX_MESSAGE_CHARS - 1] + "…"
        self._call("sendMessage", {"chat_id": chat_id, "text": trimmed})
