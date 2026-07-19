"""Schema-driven WAV.am STT/TTS client with an injectable HTTP transport."""

from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlsplit

from .contract import ApiContract, WavAmError, WavAmSettings, load_api_contract, read_token

MAX_AUDIO_BYTES = 25 * 1024 * 1024
MAX_TEXT_CHARS = 8_000
MAX_RESPONSE_BYTES = 50 * 1024 * 1024


@dataclass(frozen=True)
class HttpRequest:
    method: str
    url: str
    headers: dict[str, str]
    body: bytes


@dataclass(frozen=True)
class HttpResponse:
    status: int
    headers: dict[str, str]
    body: bytes


class Transport(Protocol):
    def send(self, request: HttpRequest) -> HttpResponse: ...


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001, ANN201, ARG002
        return None


class HttpsTransport:
    """TLS-validated, no-redirect transport bound to one approved origin."""

    def __init__(self, *, allowed_base_url: str, timeout_seconds: float = 30.0) -> None:
        if not 1 <= timeout_seconds <= 120:
            raise WavAmError("transport_timeout_invalid")
        parsed = urlsplit(allowed_base_url)
        if (
            parsed.scheme != "https"
            or not parsed.netloc
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise WavAmError("transport_origin_invalid")
        self.allowed_origin = (parsed.scheme, parsed.netloc)
        self.timeout_seconds = timeout_seconds
        self._opener = urllib.request.build_opener(_NoRedirect())

    def send(self, request: HttpRequest) -> HttpResponse:
        parsed = urlsplit(request.url)
        if (parsed.scheme, parsed.netloc) != self.allowed_origin:
            raise WavAmError("transport_origin_mismatch")
        outgoing = urllib.request.Request(
            request.url,
            data=request.body,
            headers=request.headers,
            method=request.method,
        )
        try:
            with self._opener.open(outgoing, timeout=self.timeout_seconds) as response:
                body = response.read(MAX_RESPONSE_BYTES + 1)
                return HttpResponse(status=response.status, headers=dict(response.headers.items()), body=body)
        except urllib.error.HTTPError as exc:
            body = exc.read(MAX_RESPONSE_BYTES + 1)
            return HttpResponse(status=exc.code, headers=dict(exc.headers.items()), body=body)
        except (OSError, TimeoutError, urllib.error.URLError) as exc:
            raise WavAmError("provider_unavailable") from exc


@dataclass(frozen=True)
class TranscriptResult:
    text: str
    language: str
    input_sha256: str


@dataclass(frozen=True)
class SpeechResult:
    audio: bytes
    voice_id: str
    output_sha256: str
    content_type: str


class WavAmClient:
    """Use only with a contract transcribed from WAV.am's official API documentation."""

    def __init__(self, *, settings: WavAmSettings, contract: ApiContract, transport: Transport) -> None:
        if not settings.enabled:
            raise WavAmError("provider_disabled")
        if settings.token_file is None:
            raise WavAmError("token_file_missing")
        if not settings.api_contract_sha256:
            raise WavAmError("api_contract_digest_missing")
        if settings.api_contract_sha256 != contract.sha256:
            raise WavAmError("api_contract_digest_mismatch")
        self.settings = settings
        self.contract = contract
        self.transport = transport

    @classmethod
    def from_settings(cls, settings: WavAmSettings, *, timeout_seconds: float = 30.0) -> WavAmClient:
        if settings.api_contract_path is None:
            raise WavAmError("api_contract_missing")
        contract = load_api_contract(settings.api_contract_path)
        return cls(
            settings=settings,
            contract=contract,
            transport=HttpsTransport(allowed_base_url=contract.base_url, timeout_seconds=timeout_seconds),
        )

    def _headers(self, content_type: str) -> dict[str, str]:
        token = read_token(self.settings.token_file)  # read at request time so rotation needs no restart
        return {
            self.contract.authentication_header: self.contract.authentication_prefix + token,
            "Accept": "application/json, audio/*",
            "Content-Type": content_type,
            "User-Agent": "A1-Suite-WAV-am-adapter/0.1",
        }

    def transcribe(self, audio: bytes, *, classification: str = "synthetic", language: str = "hy") -> TranscriptResult:
        self.settings.assert_data_allowed(classification)
        if language != "hy":
            raise WavAmError("language_unsupported")
        if not audio or len(audio) > MAX_AUDIO_BYTES:
            raise WavAmError("audio_size_invalid")
        operation = self.contract.stt
        boundary = "a1-" + hashlib.sha256(audio).hexdigest()[:24]
        body = _multipart(
            boundary,
            file_field=operation.input_field,
            file_bytes=audio,
            text_field=operation.language_or_voice_field,
            text_value=language,
        )
        response = self.transport.send(
            HttpRequest(
                method=operation.method,
                url=self.contract.base_url + operation.path,
                headers=self._headers(f"multipart/form-data; boundary={boundary}"),
                body=body,
            )
        )
        _assert_response(response, expected="application/json")
        try:
            payload = json.loads(response.body.decode("utf-8"), object_pairs_hook=_strict_object)
            text = _nested_value(payload, operation.result_field)
        except (UnicodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            raise WavAmError("stt_response_invalid") from exc
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT_CHARS:
            raise WavAmError("stt_response_invalid")
        return TranscriptResult(text=text.strip(), language=language, input_sha256=hashlib.sha256(audio).hexdigest())

    def synthesize(
        self,
        text: str,
        *,
        voice_id: str,
        classification: str = "synthetic",
    ) -> SpeechResult:
        self.settings.assert_data_allowed(classification)
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT_CHARS or "\x00" in text:
            raise WavAmError("tts_text_invalid")
        if not isinstance(voice_id, str) or not voice_id.strip() or len(voice_id) > 128:
            raise WavAmError("voice_id_invalid")
        operation = self.contract.tts
        body = json.dumps(
            {operation.input_field: text.strip(), operation.language_or_voice_field: voice_id.strip()},
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        response = self.transport.send(
            HttpRequest(
                method=operation.method,
                url=self.contract.base_url + operation.path,
                headers=self._headers("application/json"),
                body=body,
            )
        )
        _assert_response(response, expected="audio/")
        content_type = _content_type(response.headers)
        return SpeechResult(
            audio=response.body,
            voice_id=voice_id.strip(),
            output_sha256=hashlib.sha256(response.body).hexdigest(),
            content_type=content_type,
        )


def _multipart(
    boundary: str,
    *,
    file_field: str,
    file_bytes: bytes,
    text_field: str,
    text_value: str,
) -> bytes:
    marker = boundary.encode("ascii")
    return b"".join(
        [
            b"--" + marker + b"\r\n",
            f'Content-Disposition: form-data; name="{text_field}"\r\n\r\n{text_value}\r\n'.encode(),
            b"--" + marker + b"\r\n",
            f'Content-Disposition: form-data; name="{file_field}"; filename="audio.wav"\r\n'.encode("ascii"),
            b"Content-Type: audio/wav\r\n\r\n",
            file_bytes,
            b"\r\n--" + marker + b"--\r\n",
        ]
    )


def _strict_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate provider JSON key")
        result[key] = value
    return result


def _nested_value(payload: object, dotted_path: str) -> object:
    current = payload
    for component in dotted_path.split("."):
        if not isinstance(current, dict) or component not in current:
            raise KeyError(component)
        current = current[component]
    return current


def _content_type(headers: dict[str, str]) -> str:
    for key, value in headers.items():
        if key.lower() == "content-type":
            return value.split(";", 1)[0].strip().lower()
    return ""


def _assert_response(response: HttpResponse, *, expected: str) -> None:
    if not 200 <= response.status < 300:
        raise WavAmError("provider_request_failed")
    if not response.body or len(response.body) > MAX_RESPONSE_BYTES:
        raise WavAmError("provider_response_size_invalid")
    content_type = _content_type(response.headers)
    valid = content_type.startswith(expected) if expected.endswith("/") else content_type == expected
    if not valid:
        raise WavAmError("provider_response_type_invalid")
