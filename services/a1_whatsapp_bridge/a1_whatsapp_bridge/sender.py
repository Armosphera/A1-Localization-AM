"""Bounded, version-pinned WhatsApp Cloud API text sender."""

from __future__ import annotations

import json
import ssl
import urllib.error
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .contracts import MAX_TEXT_CHARS, MESSAGE_ID, PROVIDER_ID, WA_ID
from .registry import RegistryError, read_private_file
from .strict import StrictJSONError, strict_json_loads

GRAPH_API_VERSION = "v25.0"
GRAPH_API_ORIGIN = "https://graph.facebook.com"
MAX_RESPONSE_BYTES = 128 * 1024
MAX_TOKEN_BYTES = 16 * 1024


class SendError(RuntimeError):
    """Base class for outbound WhatsApp delivery failures."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class RetryableSendError(SendError):
    """The provider explicitly refused this attempt before accepting it."""

    def __init__(self, code: str, retry_after: int) -> None:
        super().__init__(code)
        self.retry_after = retry_after


class PermanentSendError(SendError):
    """The request is definitively invalid and must not be retried."""


class DeliveryUnknownError(SendError):
    """The request may have reached Meta; an automatic retry could duplicate it."""


@dataclass(frozen=True)
class HTTPResponse:
    status: int
    headers: Mapping[str, str]
    body: bytes


@dataclass(frozen=True)
class SendResult:
    provider_message_id: str


class Transport(Protocol):
    def __call__(self, url: str, body: bytes, headers: dict[str, str], timeout: float) -> HTTPResponse: ...


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001, ANN201
        return None


def _read_bounded(stream) -> bytes:  # noqa: ANN001
    payload = stream.read(MAX_RESPONSE_BYTES + 1)
    if len(payload) > MAX_RESPONSE_BYTES:
        raise DeliveryUnknownError("provider_response_too_large")
    return payload


def default_transport(url: str, body: bytes, headers: dict[str, str], timeout: float) -> HTTPResponse:
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=ssl.create_default_context()),
        _NoRedirect(),
    )
    try:
        with opener.open(request, timeout=timeout) as response:
            return HTTPResponse(response.status, dict(response.headers.items()), _read_bounded(response))
    except urllib.error.HTTPError as exc:
        try:
            payload = _read_bounded(exc)
        finally:
            exc.close()
        return HTTPResponse(exc.code, dict(exc.headers.items()), payload)
    except DeliveryUnknownError:
        raise
    except (OSError, TimeoutError, urllib.error.URLError) as exc:
        raise DeliveryUnknownError("provider_transport_uncertain") from exc


def load_access_token(path: Path) -> str:
    try:
        payload = read_private_file(Path(path), label="WhatsApp access token", maximum_bytes=MAX_TOKEN_BYTES)
    except RegistryError as exc:
        raise PermanentSendError("access_token_unavailable") from exc
    value = payload.rstrip(b"\r\n")
    try:
        token = value.decode("ascii")
    except UnicodeDecodeError as exc:
        raise PermanentSendError("access_token_invalid") from exc
    if not 20 <= len(token) <= 8_192 or any(character.isspace() or ord(character) < 33 for character in token):
        raise PermanentSendError("access_token_invalid")
    return token


def _retry_after(headers: Mapping[str, str]) -> int:
    value = next((item for key, item in headers.items() if key.lower() == "retry-after"), "")
    if isinstance(value, str) and value.isdigit() and 1 <= int(value) <= 3_600:
        return int(value)
    return 60


class CloudAPISender:
    def __init__(
        self,
        *,
        phone_number_id: str,
        access_token: str,
        timeout: float = 20.0,
        transport: Transport = default_transport,
    ) -> None:
        if not isinstance(phone_number_id, str) or PROVIDER_ID.fullmatch(phone_number_id) is None:
            raise PermanentSendError("phone_number_id_invalid")
        if (
            not isinstance(access_token, str)
            or not 20 <= len(access_token) <= 8_192
            or any(character.isspace() or ord(character) < 33 for character in access_token)
        ):
            raise PermanentSendError("access_token_invalid")
        if not 1.0 <= timeout <= 60.0:
            raise PermanentSendError("provider_timeout_invalid")
        self.phone_number_id = phone_number_id
        self._access_token = access_token
        self.timeout = timeout
        self.transport = transport

    @property
    def endpoint(self) -> str:
        return f"{GRAPH_API_ORIGIN}/{GRAPH_API_VERSION}/{self.phone_number_id}/messages"

    def send_text(self, recipient_wa_id: str, text: str) -> SendResult:
        if not isinstance(recipient_wa_id, str) or WA_ID.fullmatch(recipient_wa_id) is None:
            raise PermanentSendError("recipient_invalid")
        if not isinstance(text, str) or not text.strip() or "\x00" in text or len(text) > MAX_TEXT_CHARS:
            raise PermanentSendError("message_text_invalid")
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient_wa_id,
            "type": "text",
            "text": {"body": text, "preview_url": False},
        }
        body = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        response = self.transport(
            self.endpoint,
            body,
            {
                "Authorization": f"Bearer {self._access_token}",
                "Content-Type": "application/json",
                "User-Agent": "A1-Suite-WhatsApp-Bridge/0.1",
            },
            self.timeout,
        )
        if response.status == 429:
            raise RetryableSendError("provider_rate_limited", _retry_after(response.headers))
        if response.status >= 500:
            raise DeliveryUnknownError("provider_server_response_uncertain")
        if not 200 <= response.status < 300:
            raise PermanentSendError("provider_request_rejected")
        try:
            value = strict_json_loads(response.body)
        except StrictJSONError as exc:
            raise DeliveryUnknownError("provider_response_invalid") from exc
        if not isinstance(value, dict):
            raise DeliveryUnknownError("provider_response_invalid")
        messages = value.get("messages")
        if not isinstance(messages, list) or len(messages) != 1 or not isinstance(messages[0], dict):
            raise DeliveryUnknownError("provider_response_identity_missing")
        provider_message_id = messages[0].get("id")
        if not isinstance(provider_message_id, str) or MESSAGE_ID.fullmatch(provider_message_id) is None:
            raise DeliveryUnknownError("provider_response_identity_invalid")
        return SendResult(provider_message_id=provider_message_id)
