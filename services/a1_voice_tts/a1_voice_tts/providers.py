"""Bounded local and managed TTS provider adapters."""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import stat
import threading
import urllib.error
import urllib.parse
import urllib.request
import wave
from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit

from .contract import VoiceTTSError

MAX_SECRET_BYTES = 8 * 1024
MAX_AUDIO_BYTES = 50 * 1024 * 1024
VOICE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z")
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
HEX40_RE = re.compile(r"[0-9a-f]{40}\Z")
HF_REPO_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}/[A-Za-z0-9][A-Za-z0-9._-]{0,95}\Z")
AZURE_VOICES = {
    "hy": {"hy-AM-AnahitNeural", "hy-AM-HaykNeural"},
}
ELEVEN_BASE_URLS = {
    "https://api.elevenlabs.io",
    "https://api.eu.residency.elevenlabs.io",
}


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
    """TLS-validated transport pinned to exactly one origin and no redirects."""

    def __init__(self, *, allowed_base_url: str, timeout_seconds: float) -> None:
        if not 1 <= timeout_seconds <= 180:
            raise VoiceTTSError("transport_timeout_invalid")
        parsed = urlsplit(allowed_base_url)
        if (
            parsed.scheme != "https"
            or not parsed.netloc
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise VoiceTTSError("transport_origin_invalid")
        self.allowed_origin = (parsed.scheme, parsed.netloc)
        self.timeout_seconds = timeout_seconds
        self._opener = urllib.request.build_opener(_NoRedirect())

    def send(self, request: HttpRequest) -> HttpResponse:
        parsed = urlsplit(request.url)
        if (parsed.scheme, parsed.netloc) != self.allowed_origin:
            raise VoiceTTSError("transport_origin_mismatch")
        outgoing = urllib.request.Request(
            request.url,
            data=request.body,
            headers=request.headers,
            method=request.method,
        )
        try:
            with self._opener.open(outgoing, timeout=self.timeout_seconds) as response:
                body = response.read(MAX_AUDIO_BYTES + 1)
                return HttpResponse(response.status, dict(response.headers.items()), body)
        except urllib.error.HTTPError as exc:
            return HttpResponse(exc.code, dict(exc.headers.items()), exc.read(MAX_AUDIO_BYTES + 1))
        except (OSError, TimeoutError, urllib.error.URLError) as exc:
            raise VoiceTTSError("provider_unavailable") from exc


def read_secret(path: Path) -> str:
    """Read a regular owner-only file without following a symlink."""

    if not path.is_absolute():
        raise VoiceTTSError("secret_path_not_absolute")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise VoiceTTSError("secret_file_unreadable") from exc
    try:
        with os.fdopen(descriptor, "rb") as handle:
            metadata = os.fstat(handle.fileno())
            if not stat.S_ISREG(metadata.st_mode):
                raise VoiceTTSError("secret_file_type_invalid")
            if metadata.st_mode & 0o077:
                raise VoiceTTSError("secret_file_permissions_invalid")
            if not 0 < metadata.st_size <= MAX_SECRET_BYTES:
                raise VoiceTTSError("secret_file_size_invalid")
            raw = handle.read(MAX_SECRET_BYTES + 1)
            if len(raw) != metadata.st_size:
                raise VoiceTTSError("secret_file_changed_during_read")
    except VoiceTTSError:
        raise
    except OSError as exc:
        raise VoiceTTSError("secret_file_unreadable") from exc
    try:
        value = raw.decode("utf-8").strip()
    except UnicodeError as exc:
        raise VoiceTTSError("secret_file_unreadable") from exc
    if not value or len(value) > 4096 or any(character.isspace() for character in value):
        raise VoiceTTSError("secret_value_invalid")
    return value


def _content_type(headers: dict[str, str]) -> str:
    for key, value in headers.items():
        if key.lower() == "content-type":
            return value.split(";", 1)[0].strip().lower()
    return ""


def _checked_audio(response: HttpResponse, *, accepted_types: set[str]) -> tuple[bytes, str]:
    content_type = _content_type(response.headers)
    if response.status != 200:
        raise VoiceTTSError("provider_response_status_invalid")
    if not response.body or len(response.body) > MAX_AUDIO_BYTES:
        raise VoiceTTSError("provider_audio_size_invalid")
    if content_type not in accepted_types:
        raise VoiceTTSError("provider_content_type_invalid")
    return response.body, content_type


class PiperProvider:
    """Exact-file Piper provider; it never substitutes a different language."""

    provider_id = "piper_local"

    def __init__(
        self,
        *,
        model_path: Path,
        config_path: Path,
        model_sha256: str,
        config_sha256: str,
        language: str,
    ) -> None:
        if language != "hy":
            raise VoiceTTSError("piper_language_not_certified")
        if SHA256_RE.fullmatch(model_sha256) is None or SHA256_RE.fullmatch(config_sha256) is None:
            raise VoiceTTSError("voice_artifact_digest_invalid")
        self.model_path = _verified_regular_file(model_path, model_sha256, maximum_bytes=2 * 1024 * 1024 * 1024)
        self.config_path = _verified_regular_file(config_path, config_sha256, maximum_bytes=1024 * 1024)
        try:
            config = json.loads(self.config_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise VoiceTTSError("piper_config_invalid") from exc
        if (
            not isinstance(config, dict)
            or not isinstance(config.get("language"), dict)
            or config["language"].get("code") != language
            or not isinstance(config.get("audio"), dict)
            or not isinstance(config["audio"].get("sample_rate"), int)
        ):
            raise VoiceTTSError("piper_config_invalid")
        self.language = language
        self.sample_rate = config["audio"]["sample_rate"]
        self._voice = None
        self._lock = threading.Lock()

    def synthesize(self, text: str) -> tuple[bytes, str]:
        with self._lock:
            if self._voice is None:
                try:
                    from piper import PiperVoice
                except ImportError as exc:
                    raise VoiceTTSError("piper_runtime_unavailable") from exc
                try:
                    self._voice = PiperVoice.load(str(self.model_path), str(self.config_path))
                except Exception as exc:  # noqa: BLE001 - normalized provider failure
                    raise VoiceTTSError("piper_model_load_failed") from exc
            buffer = io.BytesIO()
            try:
                with wave.open(buffer, "wb") as wav_file:
                    self._voice.synthesize_wav(text, wav_file)
            except Exception as exc:  # noqa: BLE001 - normalized provider failure
                raise VoiceTTSError("piper_synthesis_failed") from exc
        audio = buffer.getvalue()
        if not audio or len(audio) > MAX_AUDIO_BYTES:
            raise VoiceTTSError("provider_audio_size_invalid")
        return audio, "audio/wav"


class AzureSpeechProvider:
    provider_id = "azure_speech"

    def __init__(
        self,
        *,
        endpoint: str,
        key_file: Path,
        voice_id: str,
        language: str,
        transport: Transport | None = None,
        timeout_seconds: float = 30.0,
    ) -> None:
        parsed = urlsplit(endpoint)
        hostname = parsed.hostname or ""
        if (
            parsed.scheme != "https"
            or parsed.path != "/cognitiveservices/v1"
            or parsed.query
            or parsed.fragment
            or parsed.username is not None
            or parsed.password is not None
            or not (
                hostname.endswith(".tts.speech.microsoft.com")
                or hostname.endswith(".cognitiveservices.azure.com")
            )
        ):
            raise VoiceTTSError("azure_endpoint_invalid")
        if language != "hy" or voice_id not in AZURE_VOICES[language]:
            raise VoiceTTSError("azure_voice_not_approved")
        self.endpoint = endpoint
        self.key_file = key_file
        self.voice_id = voice_id
        self.language = language
        self.transport = transport or HttpsTransport(
            allowed_base_url=f"{parsed.scheme}://{parsed.netloc}",
            timeout_seconds=timeout_seconds,
        )

    def synthesize(self, text: str) -> tuple[bytes, str]:
        body = (
            '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="hy-AM">'
            f'<voice name="{escape(self.voice_id, quote=True)}">{escape(text)}</voice></speak>'
        ).encode()
        response = self.transport.send(
            HttpRequest(
                method="POST",
                url=self.endpoint,
                headers={
                    "Content-Type": "application/ssml+xml",
                    "Ocp-Apim-Subscription-Key": read_secret(self.key_file),
                    "User-Agent": "A1-Suite-TTS/0.2",
                    "X-Microsoft-OutputFormat": "riff-24khz-16bit-mono-pcm",
                },
                body=body,
            )
        )
        return _checked_audio(response, accepted_types={"audio/wav", "audio/x-wav", "application/octet-stream"})


class ElevenLabsProvider:
    provider_id = "elevenlabs"

    def __init__(
        self,
        *,
        base_url: str,
        key_file: Path,
        voice_id: str,
        language: str,
        model_id: str,
        transport: Transport | None = None,
        timeout_seconds: float = 30.0,
    ) -> None:
        if base_url not in ELEVEN_BASE_URLS:
            raise VoiceTTSError("elevenlabs_base_url_invalid")
        if language != "hy" or model_id != "eleven_v3" or VOICE_ID_RE.fullmatch(voice_id) is None:
            raise VoiceTTSError("elevenlabs_route_invalid")
        self.base_url = base_url
        self.key_file = key_file
        self.voice_id = voice_id
        self.language = language
        self.model_id = model_id
        self.transport = transport or HttpsTransport(
            allowed_base_url=base_url,
            timeout_seconds=timeout_seconds,
        )

    def synthesize(self, text: str) -> tuple[bytes, str]:
        voice = urllib.parse.quote(self.voice_id, safe="")
        body = json.dumps(
            {"language_code": "hy", "model_id": self.model_id, "text": text},
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        response = self.transport.send(
            HttpRequest(
                method="POST",
                url=(
                    f"{self.base_url}/v1/text-to-speech/{voice}/stream"
                    "?output_format=pcm_24000&enable_logging=false"
                ),
                headers={
                    "Accept": "application/octet-stream",
                    "Content-Type": "application/json",
                    "User-Agent": "A1-Suite-TTS/0.2",
                    "xi-api-key": read_secret(self.key_file),
                },
                body=body,
            )
        )
        pcm, _ = _checked_audio(
            response,
            accepted_types={"application/octet-stream", "audio/pcm", "audio/raw"},
        )
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(24_000)
            wav_file.writeframes(pcm)
        return buffer.getvalue(), "audio/wav"


def _verified_regular_file(path: Path, expected_sha256: str, *, maximum_bytes: int) -> Path:
    if not path.is_absolute():
        raise VoiceTTSError("voice_artifact_path_not_absolute")
    try:
        metadata = path.lstat()
    except OSError as exc:
        raise VoiceTTSError("voice_artifact_unreadable") from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
        raise VoiceTTSError("voice_artifact_type_invalid")
    if not 0 < metadata.st_size <= maximum_bytes:
        raise VoiceTTSError("voice_artifact_size_invalid")
    digest = hashlib.sha256()
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
        with os.fdopen(descriptor, "rb") as handle:
            opened = os.fstat(handle.fileno())
            if not stat.S_ISREG(opened.st_mode) or opened.st_size != metadata.st_size:
                raise VoiceTTSError("voice_artifact_changed_during_verification")
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    except VoiceTTSError:
        raise
    except OSError as exc:
        raise VoiceTTSError("voice_artifact_unreadable") from exc
    if not os.path.samefile(path, path.resolve()) or digest.hexdigest() != expected_sha256:
        raise VoiceTTSError("voice_artifact_digest_mismatch")
    return path


class A1VoiceProvider:
    """In-process A1Voice zero-shot cloning TTS.

    A1Voice is A1 Suite's own name for its neural voice engine. It is currently
    backed by the k2-fsa/OmniVoice weights (CC-BY-NC-4.0 upstream — recorded on
    the candidate's ``repository``/``license``/``snapshot_sha`` fields, which stay
    factual so the licensing gate and the model loader keep pointing at the real
    source; commercial redistribution needs a separate grant). The loader package
    is Apache-2.0. The pinned model revision is loaded once and reused; the
    reference-voice clip is verified by exact digest before any synthesis.
    """

    provider_id = "a1voice_local"

    def __init__(
        self,
        *,
        repository: str,
        model_revision: str,
        voice_ref_path: Path,
        voice_ref_sha256: str,
        ref_text: str,
        language: str,
        num_step: int = 16,
    ) -> None:
        if language != "hy":
            raise VoiceTTSError("a1voice_language_not_certified")
        if HF_REPO_RE.fullmatch(repository) is None:
            raise VoiceTTSError("a1voice_repository_invalid")
        if HEX40_RE.fullmatch(model_revision) is None:
            raise VoiceTTSError("a1voice_revision_invalid")
        if SHA256_RE.fullmatch(voice_ref_sha256) is None:
            raise VoiceTTSError("voice_artifact_digest_invalid")
        reference = ref_text.strip()
        if not reference or len(reference) > 2048:
            raise VoiceTTSError("a1voice_ref_text_invalid")
        if not 1 <= num_step <= 128:
            raise VoiceTTSError("a1voice_num_step_invalid")
        self.voice_ref_path = _verified_regular_file(
            voice_ref_path, voice_ref_sha256, maximum_bytes=64 * 1024 * 1024
        )
        self.repository = repository
        self.model_revision = model_revision
        self.ref_text = reference
        self.language = language
        self.num_step = num_step
        self._model = None
        self._lock = threading.Lock()

    def synthesize(self, text: str) -> tuple[bytes, str]:
        try:
            import numpy as np
            import torch  # noqa: F401
            from omnivoice import OmniVoice
        except ImportError as exc:
            raise VoiceTTSError("a1voice_runtime_unavailable") from exc
        with self._lock:
            if self._model is None:
                try:
                    self._model = OmniVoice.from_pretrained(
                        self.repository, revision=self.model_revision
                    ).eval()
                except Exception as exc:  # noqa: BLE001 - normalized provider failure
                    raise VoiceTTSError("a1voice_model_load_failed") from exc
            try:
                audio = self._model.generate(
                    text,
                    language=self.language,
                    ref_audio=str(self.voice_ref_path),
                    ref_text=self.ref_text,
                )[0]
            except Exception as exc:  # noqa: BLE001 - normalized provider failure
                raise VoiceTTSError("a1voice_synthesis_failed") from exc
            sample_rate = int(getattr(self._model, "sample_rate", 0) or 24_000)
        samples = np.clip(np.asarray(audio, dtype="float64"), -1.0, 1.0)
        pcm = (samples * 32767.0).astype("int16").tobytes()
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(sample_rate)
            wav_file.writeframes(pcm)
        data = buffer.getvalue()
        if not data or len(data) > MAX_AUDIO_BYTES:
            raise VoiceTTSError("provider_audio_size_invalid")
        return data, "audio/wav"
