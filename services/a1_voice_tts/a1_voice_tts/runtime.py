"""Governed provider-neutral runtime for A1 text-to-speech."""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from .contract import VoiceTTSError, load_selection
from .normalization import normalize_for_speech
from .providers import (
    MAX_AUDIO_BYTES,
    A1VoiceProvider,
    AzureSpeechProvider,
    ElevenLabsProvider,
    PiperProvider,
)

MANIFEST_SCHEMA_VERSION = 1
MAX_MANIFEST_BYTES = 256 * 1024
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
LANGUAGES = {"hy", "ru", "ar", "en"}
SCOPES = {"local_evaluation", "synthetic_managed_evaluation", "production"}
LOCAL_PROVIDERS = {"piper_local", "a1voice_local"}
MANAGED_PROVIDERS = {"azure_speech", "elevenlabs"}
PROVIDERS = LOCAL_PROVIDERS | MANAGED_PROVIDERS


class Provider(Protocol):
    provider_id: str

    def synthesize(self, text: str) -> tuple[bytes, str]: ...


@dataclass(frozen=True)
class VoiceRoute:
    language: str
    candidate_id: str
    provider: str
    voice_id: str
    settings: dict[str, str]


@dataclass(frozen=True)
class RuntimeManifest:
    scope: str
    selection_sha256: str
    routes: dict[str, VoiceRoute]
    sha256: str


@dataclass(frozen=True)
class SynthesisReceipt:
    schema_version: int
    status: str
    scope: str
    language: str
    candidate_id: str
    provider: str
    voice_id: str
    input_sha256: str
    normalized_input_sha256: str
    output_sha256: str
    content_type: str
    audio_bytes: int
    latency_ms: int
    selection_sha256: str
    manifest_sha256: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "audio_bytes": self.audio_bytes,
            "candidate_id": self.candidate_id,
            "content_type": self.content_type,
            "input_sha256": self.input_sha256,
            "language": self.language,
            "latency_ms": self.latency_ms,
            "manifest_sha256": self.manifest_sha256,
            "normalized_input_sha256": self.normalized_input_sha256,
            "output_sha256": self.output_sha256,
            "provider": self.provider,
            "schema_version": self.schema_version,
            "scope": self.scope,
            "selection_sha256": self.selection_sha256,
            "status": self.status,
            "voice_id": self.voice_id,
        }


@dataclass(frozen=True)
class SynthesisResult:
    audio: bytes
    receipt: SynthesisReceipt


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise VoiceTTSError("runtime_manifest_duplicate_key")
        result[key] = value
    return result


def _read_checksummed_json(path: Path, checksum_path: Path) -> tuple[dict[str, Any], str]:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise VoiceTTSError("runtime_manifest_unreadable") from exc
    if not raw or len(raw) > MAX_MANIFEST_BYTES:
        raise VoiceTTSError("runtime_manifest_size_invalid")
    try:
        payload = json.loads(raw.decode("utf-8"), object_pairs_hook=_strict_object)
    except (UnicodeError, json.JSONDecodeError, VoiceTTSError) as exc:
        raise VoiceTTSError("runtime_manifest_json_invalid") from exc
    if not isinstance(payload, dict):
        raise VoiceTTSError("runtime_manifest_json_invalid")
    actual = hashlib.sha256(raw).hexdigest()
    try:
        checksum = checksum_path.read_text(encoding="ascii")
    except (OSError, UnicodeError) as exc:
        raise VoiceTTSError("runtime_manifest_checksum_unreadable") from exc
    expected = f"{actual}  {path.name}\n"
    if checksum != expected:
        raise VoiceTTSError("runtime_manifest_checksum_mismatch")
    return payload, actual


def _candidate_index(selection: dict[str, Any]) -> dict[str, dict[str, Any]]:
    candidates = selection["candidates"] + selection["managed_candidates"]
    return {candidate["candidate_id"]: candidate for candidate in candidates}


def _route_from_payload(
    payload: Any,
    *,
    candidates: dict[str, dict[str, Any]],
) -> VoiceRoute:
    if not isinstance(payload, dict):
        raise VoiceTTSError("runtime_route_invalid")
    language = payload.get("language")
    candidate_id = payload.get("candidate_id")
    provider = payload.get("provider")
    voice_id = payload.get("voice_id")
    if (
        language not in LANGUAGES
        or not isinstance(candidate_id, str)
        or provider not in PROVIDERS
        or not isinstance(voice_id, str)
        or not voice_id
        or len(voice_id) > 128
    ):
        raise VoiceTTSError("runtime_route_invalid")
    candidate = candidates.get(candidate_id)
    if (
        candidate is None
        or provider != candidate.get("provider_kind")
        or language not in candidate.get("languages", [])
        or candidate.get("production_eligible") is not False
    ):
        raise VoiceTTSError("runtime_candidate_not_approved")

    common = {"candidate_id", "language", "provider", "voice_id"}
    provider_fields = {
        "piper_local": {"config_path", "config_sha256", "model_path", "model_sha256"},
        "a1voice_local": {"model_id", "model_revision", "voice_ref_path", "voice_ref_sha256", "ref_text"},
        "azure_speech": {"endpoint", "key_file"},
        "elevenlabs": {"base_url", "key_file", "model_id"},
    }[provider]
    if set(payload) != common | provider_fields:
        raise VoiceTTSError("runtime_route_fields_invalid")
    settings: dict[str, str] = {}
    for field in provider_fields:
        value = payload.get(field)
        if not isinstance(value, str) or not value:
            raise VoiceTTSError("runtime_route_fields_invalid")
        settings[field] = value
    if provider == "piper_local":
        expected = candidate.get("artifacts") or {}
        if (
            settings["model_sha256"] != expected.get("model_sha256")
            or settings["config_sha256"] != expected.get("config_sha256")
        ):
            raise VoiceTTSError("runtime_voice_artifact_not_approved")
    if provider == "a1voice_local":
        expected = candidate.get("artifacts") or {}
        if (
            settings["model_id"] != candidate.get("repository")
            or settings["model_revision"] != candidate.get("snapshot_sha")
            or settings["voice_ref_sha256"] != expected.get("voice_ref_sha256")
        ):
            raise VoiceTTSError("runtime_voice_artifact_not_approved")
    if provider == "azure_speech" and voice_id not in candidate.get("voice_ids", []):
        raise VoiceTTSError("runtime_voice_id_not_approved")
    if provider == "elevenlabs" and settings["model_id"] != candidate.get("model_id"):
        raise VoiceTTSError("runtime_model_id_not_approved")
    return VoiceRoute(language, candidate_id, provider, voice_id, settings)


def load_runtime_manifest(
    path: Path,
    checksum_path: Path,
    *,
    selection: dict[str, Any],
    selection_sha256: str,
) -> RuntimeManifest:
    payload, manifest_sha256 = _read_checksummed_json(path, checksum_path)
    if (
        payload.get("schema_version") != MANIFEST_SCHEMA_VERSION
        or payload.get("service") != "a1_voice_tts_runtime"
        or payload.get("selection_sha256") != selection_sha256
        or payload.get("scope") not in SCOPES
        or set(payload) != {"routes", "schema_version", "scope", "selection_sha256", "service"}
    ):
        raise VoiceTTSError("runtime_manifest_contract_invalid")
    scope = payload["scope"]
    if scope == "production":
        if selection.get("customer_production_enabled") is not True:
            raise VoiceTTSError("production_not_certified")
        raise VoiceTTSError("production_activation_receipt_required")
    routes_payload = payload.get("routes")
    if not isinstance(routes_payload, list) or not routes_payload:
        raise VoiceTTSError("runtime_routes_invalid")
    candidates = _candidate_index(selection)
    routes: dict[str, VoiceRoute] = {}
    for route_payload in routes_payload:
        route = _route_from_payload(route_payload, candidates=candidates)
        if route.language in routes:
            raise VoiceTTSError("runtime_route_duplicate_language")
        if scope == "local_evaluation" and route.provider not in LOCAL_PROVIDERS:
            raise VoiceTTSError("managed_provider_scope_invalid")
        if scope == "synthetic_managed_evaluation" and route.provider in LOCAL_PROVIDERS:
            raise VoiceTTSError("local_provider_scope_invalid")
        routes[route.language] = route
    return RuntimeManifest(scope, selection_sha256, routes, manifest_sha256)


def _default_provider(route: VoiceRoute) -> Provider:
    if route.provider == "piper_local":
        return PiperProvider(
            model_path=Path(route.settings["model_path"]),
            config_path=Path(route.settings["config_path"]),
            model_sha256=route.settings["model_sha256"],
            config_sha256=route.settings["config_sha256"],
            language=route.language,
        )
    if route.provider == "a1voice_local":
        return A1VoiceProvider(
            repository=route.settings["model_id"],
            model_revision=route.settings["model_revision"],
            voice_ref_path=Path(route.settings["voice_ref_path"]),
            voice_ref_sha256=route.settings["voice_ref_sha256"],
            ref_text=route.settings["ref_text"],
            language=route.language,
        )
    if route.provider == "azure_speech":
        return AzureSpeechProvider(
            endpoint=route.settings["endpoint"],
            key_file=Path(route.settings["key_file"]),
            voice_id=route.voice_id,
            language=route.language,
        )
    if route.provider == "elevenlabs":
        return ElevenLabsProvider(
            base_url=route.settings["base_url"],
            key_file=Path(route.settings["key_file"]),
            voice_id=route.voice_id,
            language=route.language,
            model_id=route.settings["model_id"],
        )
    raise VoiceTTSError("runtime_provider_invalid")


class TTSRuntime:
    """Route exact languages and emit value-free, hash-bound receipts."""

    def __init__(
        self,
        *,
        selection: dict[str, Any],
        selection_sha256: str,
        manifest: RuntimeManifest,
        provider_factory: Callable[[VoiceRoute], Provider] = _default_provider,
    ) -> None:
        if manifest.selection_sha256 != selection_sha256:
            raise VoiceTTSError("runtime_selection_mismatch")
        self.selection = selection
        self.selection_sha256 = selection_sha256
        self.manifest = manifest
        self.provider_factory = provider_factory
        self._providers: dict[str, Provider] = {}
        self._provider_lock = threading.Lock()

    @classmethod
    def load(
        cls,
        *,
        selection_path: Path,
        selection_checksum_path: Path,
        manifest_path: Path,
        manifest_checksum_path: Path,
    ) -> TTSRuntime:
        selection, selection_sha256 = load_selection(selection_path, selection_checksum_path)
        manifest = load_runtime_manifest(
            manifest_path,
            manifest_checksum_path,
            selection=selection,
            selection_sha256=selection_sha256,
        )
        return cls(selection=selection, selection_sha256=selection_sha256, manifest=manifest)

    @property
    def languages(self) -> list[str]:
        return sorted(self.manifest.routes)

    def synthesize(self, text: str, *, language: str, classification: str = "operational") -> SynthesisResult:
        if language not in LANGUAGES:
            raise VoiceTTSError("language_unsupported")
        route = self.manifest.routes.get(language)
        if route is None:
            raise VoiceTTSError("language_route_missing")
        if self.manifest.scope == "synthetic_managed_evaluation" and classification != "synthetic":
            raise VoiceTTSError("managed_customer_text_forbidden")
        if classification not in {"synthetic", "demo", "operational"}:
            raise VoiceTTSError("data_classification_invalid")
        maximum_chars = self.selection["runtime_controls"]["maximum_text_characters"]
        if not isinstance(text, str) or len(text) > maximum_chars:
            raise VoiceTTSError("tts_text_invalid")
        normalized = normalize_for_speech(text, language)
        if len(normalized) > maximum_chars * 4:
            raise VoiceTTSError("normalized_text_too_large")
        with self._provider_lock:
            provider = self._providers.get(language)
            if provider is None:
                provider = self.provider_factory(route)
                if provider.provider_id != route.provider:
                    raise VoiceTTSError("provider_identity_mismatch")
                self._providers[language] = provider
        started = time.monotonic_ns()
        audio, content_type = provider.synthesize(normalized)
        latency_ms = max(0, (time.monotonic_ns() - started) // 1_000_000)
        if not audio or len(audio) > MAX_AUDIO_BYTES or content_type != "audio/wav":
            raise VoiceTTSError("runtime_audio_invalid")
        receipt = SynthesisReceipt(
            schema_version=1,
            status="evaluation_complete",
            scope=self.manifest.scope,
            language=language,
            candidate_id=route.candidate_id,
            provider=route.provider,
            voice_id=route.voice_id,
            input_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
            normalized_input_sha256=hashlib.sha256(normalized.encode("utf-8")).hexdigest(),
            output_sha256=hashlib.sha256(audio).hexdigest(),
            content_type=content_type,
            audio_bytes=len(audio),
            latency_ms=latency_ms,
            selection_sha256=self.selection_sha256,
            manifest_sha256=self.manifest.sha256,
        )
        return SynthesisResult(audio=audio, receipt=receipt)
