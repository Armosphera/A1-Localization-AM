"""Fail-closed release selection for the multilingual receptionist."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .canonical import strict_object
from .errors import ContractError

SCHEMA_VERSION = 1
MAX_SELECTION_BYTES = 256 * 1024
HEX40 = re.compile(r"[0-9a-f]{40}\Z")
SUPPORTED_LANGUAGES = ["hy", "ru", "en", "ar"]

EXPECTED_TRANSPORTS = {
    "livekit-self-hosted": ("1.13.1", "Apache-2.0", "release_candidate"),
    "livekit-agents": ("1.5.12", "Apache-2.0", "release_candidate"),
    "pipecat": ("1.0.0", "BSD-2-Clause", "integration_candidate"),
}

EXPECTED_PROVIDERS = {
    "a1-sovereign-cascade": {
        "languages": SUPPORTED_LANGUAGES,
        "mode": "cascaded",
        "status": "development_hold",
    },
    "gemini-live-native-audio": {
        "languages": SUPPORTED_LANGUAGES,
        "mode": "native_audio_to_audio",
        "status": "evaluation_only",
    },
    "elevenlabs-managed-cascade": {
        "languages": SUPPORTED_LANGUAGES,
        "mode": "managed_cascade",
        "status": "evaluation_only",
    },
    "azure-speech-cascade": {
        "languages": SUPPORTED_LANGUAGES,
        "mode": "managed_cascade",
        "status": "evaluation_only",
    },
    "newo-managed": {
        "languages": ["ru", "en", "ar"],
        "mode": "vendor_managed",
        "status": "not_eligible",
    },
    "deepgram-managed": {
        "languages": ["ru", "en", "ar"],
        "mode": "managed_cascade_component",
        "status": "not_eligible",
    },
}


@dataclass(frozen=True)
class ReceptionistSelection:
    sha256: str
    payload: dict[str, Any]

    @property
    def production_enabled(self) -> bool:
        return self.payload["customer_production_enabled"] is True

    def provider(self, provider_id: str) -> dict[str, Any]:
        for provider in self.payload["providers"]:
            if provider["provider_id"] == provider_id:
                return provider
        raise ContractError("provider_unknown")

    def assert_activatable(self, provider_id: str, language: str) -> None:
        provider = self.provider(provider_id)
        if not self.production_enabled or provider.get("production_eligible") is not True:
            raise ContractError("provider_not_certified")
        if language not in provider["languages"]:
            raise ContractError("provider_language_unsupported")


def _load_json(path: Path) -> tuple[dict[str, Any], bytes]:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ContractError("selection_unreadable") from exc
    if not raw or len(raw) > MAX_SELECTION_BYTES:
        raise ContractError("selection_size_invalid")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=strict_object)
    except (UnicodeError, json.JSONDecodeError, ContractError) as exc:
        raise ContractError("selection_json_invalid") from exc
    if not isinstance(value, dict):
        raise ContractError("selection_json_invalid")
    return value, raw


def _validate_checksum(path: Path, checksum_path: Path, raw: bytes) -> str:
    try:
        line = checksum_path.read_text(encoding="ascii")
    except (OSError, UnicodeError) as exc:
        raise ContractError("selection_checksum_unreadable") from exc
    actual = hashlib.sha256(raw).hexdigest()
    match = re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9_.-]+)\n", line)
    if match is None or match.group(1) != actual or match.group(2) != path.name:
        raise ContractError("selection_checksum_mismatch")
    return actual


def _validate_transports(value: Any) -> None:
    if not isinstance(value, list) or len(value) != len(EXPECTED_TRANSPORTS):
        raise ContractError("transport_set_invalid")
    observed: dict[str, tuple[Any, Any, Any]] = {}
    for item in value:
        if not isinstance(item, dict) or not isinstance(item.get("transport_id"), str):
            raise ContractError("transport_invalid")
        if item.get("production_eligible") is not False or not item.get("promotion_blockers"):
            raise ContractError("transport_uncertified")
        observed[item["transport_id"]] = (item.get("version"), item.get("license"), item.get("status"))
    if observed != EXPECTED_TRANSPORTS:
        raise ContractError("transport_identity_invalid")


def _validate_providers(value: Any) -> None:
    if not isinstance(value, list) or len(value) != len(EXPECTED_PROVIDERS):
        raise ContractError("provider_set_invalid")
    observed: dict[str, dict[str, Any]] = {}
    for item in value:
        if not isinstance(item, dict) or not isinstance(item.get("provider_id"), str):
            raise ContractError("provider_invalid")
        if item.get("production_eligible") is not False:
            raise ContractError("provider_uncertified")
        blockers = item.get("promotion_blockers")
        if not isinstance(blockers, list) or not blockers or any(not isinstance(v, str) or not v for v in blockers):
            raise ContractError("provider_blockers_invalid")
        languages = item.get("languages")
        if not isinstance(languages, list) or not languages or len(languages) != len(set(languages)):
            raise ContractError("provider_languages_invalid")
        if any(language not in SUPPORTED_LANGUAGES for language in languages):
            raise ContractError("provider_languages_invalid")
        observed[item["provider_id"]] = {
            "languages": languages,
            "mode": item.get("mode"),
            "status": item.get("status"),
        }
    if observed != EXPECTED_PROVIDERS:
        raise ContractError("provider_identity_invalid")


def _validate_local_tts(value: Any) -> None:
    if not isinstance(value, list) or len(value) != 2:
        raise ContractError("local_tts_set_invalid")
    expected = {
        "avoice-armenian-evaluation": (
            "Hak5/AVoice-TTS",
            "57334fb2f041baad1a865c5ff441fc15508c94f3",
            "GPL-2.0",
        ),
        "edmon-tts-nb2-evaluation": (
            "Edmon02/TTS_NB_2",
            "40dc4af445333d03c3654637c98e855a1f34dd4b",
            "MIT",
        ),
    }
    observed: dict[str, tuple[Any, Any, Any]] = {}
    for item in value:
        if not isinstance(item, dict) or not isinstance(item.get("candidate_id"), str):
            raise ContractError("local_tts_invalid")
        if item.get("production_eligible") is not False or item.get("language") != "hy":
            raise ContractError("local_tts_uncertified")
        if HEX40.fullmatch(str(item.get("snapshot_sha"))) is None or not item.get("promotion_blockers"):
            raise ContractError("local_tts_invalid")
        observed[item["candidate_id"]] = (item.get("repository"), item.get("snapshot_sha"), item.get("license"))
    if observed != expected:
        raise ContractError("local_tts_identity_invalid")


def validate_selection(value: dict[str, Any]) -> None:
    if value.get("schema_version") != SCHEMA_VERSION or value.get("service") != "a1_voice_receptionist":
        raise ContractError("selection_schema_invalid")
    if value.get("supported_languages") != SUPPORTED_LANGUAGES:
        raise ContractError("language_matrix_invalid")
    if value.get("customer_production_enabled") is not False or value.get("production_default") is not None:
        raise ContractError("production_must_remain_disabled")
    if value.get("model_off_full_pipeline_required") is not True:
        raise ContractError("model_off_gate_missing")
    if value.get("raw_audio_retained_by_default") is not False:
        raise ContractError("audio_retention_default_invalid")

    quality = value.get("quality_policy")
    if quality != {
        "armenian_locale": "hy-AM-eastern",
        "armenian_release_blocking": True,
        "maximum_critical_number_errors": 0,
        "maximum_p95_first_audio_ms": 1500,
        "maximum_p95_barge_in_cancel_ms": 250,
        "minimum_finance_pronunciation_accuracy": 0.98,
        "minimum_native_listener_mean_score": 4.25,
        "native_listening_required": True,
        "weekly_watch_may_activate": False,
    }:
        raise ContractError("quality_policy_invalid")

    _validate_transports(value.get("transports"))
    _validate_providers(value.get("providers"))
    _validate_local_tts(value.get("local_armenian_tts_candidates"))

    requirements = value.get("production_promotion_requires")
    if requirements != [
        "exact_transport_provider_model_and_container_locks",
        "commercial_rights_and_data_processing_terms",
        "native_eastern_armenian_blind_listening_and_business_corpus",
        "four_language_stt_tts_turn_and_tool_benchmarks",
        "privacy_retention_disclosure_and_human_transfer_approval",
        "linux_amd64_and_arm64_runtime_certification",
        "signed_successor_release_tuple",
    ]:
        raise ContractError("promotion_requirements_invalid")


def load_selection(path: Path, checksum_path: Path) -> ReceptionistSelection:
    value, raw = _load_json(path)
    checksum = _validate_checksum(path, checksum_path, raw)
    validate_selection(value)
    return ReceptionistSelection(sha256=checksum, payload=value)
