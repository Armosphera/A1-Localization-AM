"""Fail-closed validation for A1's Armenian-first TTS candidate selection."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 2
MAX_SELECTION_BYTES = 256 * 1024
HEX40 = re.compile(r"[0-9a-f]{40}\Z")
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
LANGUAGES = ["hy", "ru", "ar", "en"]

EXPECTED_CANDIDATES = {
    "avoice-armenian-evaluation": {
        "artifacts": None,
        "dataset_license": "not_documented_in_model_card",
        "languages": ["hy"],
        "license": "GPL-2.0",
        "provider_kind": "local_model_pending",
        "repository": "Hak5/AVoice-TTS",
        "runtime": None,
        "runtime_commit": "3a66985f6d1fce958612535de6e24872f818eae6",
        "snapshot_sha": "57334fb2f041baad1a865c5ff441fc15508c94f3",
        "status": "development_evaluation_only",
    },
    "piper-gor-v3-evaluation": {
        "artifacts": {
            "config_path": "v3/hy_AM-gor-medium.onnx.json",
            "config_sha256": "955e32363a4636fa13ca6b0cf70d12ac2f2745470b026e0919cd33d5f82cb19c",
            "model_path": "v3/hy_AM-gor-medium.onnx",
            "model_sha256": "1c91fc33fecbbfc6b7921f9d11fd7487a859053a3a1987147f5c361155b89e7c",
        },
        "dataset_license": "model_card_gpl_2_0_dataset_lineage_not_documented",
        "languages": ["hy"],
        "license": "GPL-2.0",
        "provider_kind": "piper_local",
        "repository": "davit312/piper-TTS-Armenian",
        "runtime": {"license": "GPL-3.0-or-later", "package": "piper-tts", "version": "1.5.0"},
        "runtime_commit": None,
        "snapshot_sha": "9d44033fd58c903a3d21f6b3da7dc0a6b6e1df9f",
        "status": "development_evaluation_only",
    },
    "edmon-speecht5-hy-evaluation": {
        "artifacts": None,
        "dataset_license": "CC-BY-4.0",
        "languages": ["hy"],
        "license": "MIT",
        "provider_kind": "local_model_pending",
        "repository": "Edmon02/speecht5_finetuned_voxpopuli_hy",
        "runtime": None,
        "runtime_commit": None,
        "snapshot_sha": "a514db818fb546cfb4aecc3e4b603b796506c7a2",
        "status": "development_evaluation_only",
    },
    "edmon-tts-nb2-evaluation": {
        "artifacts": None,
        "dataset_license": "model_card_mixed_public_datasets",
        "languages": ["hy"],
        "license": "MIT",
        "provider_kind": "local_model_pending",
        "repository": "Edmon02/TTS_NB_2",
        "runtime": None,
        "runtime_commit": None,
        "snapshot_sha": "40dc4af445333d03c3654637c98e855a1f34dd4b",
        "status": "development_evaluation_only",
    },
    "chatterbox-v3-multilingual-evaluation": {
        "artifacts": None,
        "dataset_license": "provider_model_card",
        "languages": ["ru", "ar", "en"],
        "license": "MIT",
        "provider_kind": "local_model_pending",
        "repository": "ResembleAI/chatterbox",
        "runtime": None,
        "runtime_commit": None,
        "snapshot_sha": "5bb1f6ee58e50c3b8d408bc82a6d3740c2db6e18",
        "status": "development_evaluation_only",
    },
    "a1voice-armenian-evaluation": {
        "artifacts": {
            "voice_ref_path": "voices/samvel.wav",
            "voice_ref_sha256": "2cb1e1d13990d0bddea7a5f9961315830399f6c34fd920965a447c9c192fb23f",
        },
        "dataset_license": "not_documented_in_model_card",
        "languages": ["hy"],
        "license": "CC-BY-NC-4.0",
        "provider_kind": "a1voice_local",
        "repository": "k2-fsa/OmniVoice",
        "runtime": None,
        "runtime_commit": None,
        "snapshot_sha": "c5fdb5ccb189668d56333f77ba2629f4cd7535f4",
        "status": "development_evaluation_only",
    },
}

EXPECTED_MANAGED = {
    "azure-hy-am-neural-evaluation": {
        "commercial_terms": "customer_azure_subscription_and_provider_terms_required",
        "documentation": "https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support",
        "languages": ["hy"],
        "license": "Microsoft-provider-terms",
        "model_id": None,
        "provider_kind": "azure_speech",
        "status": "synthetic_evaluation_only",
        "voice_ids": ["hy-AM-AnahitNeural", "hy-AM-HaykNeural"],
        "zero_retention_query_required": None,
    },
    "eleven-v3-armenian-evaluation": {
        "commercial_terms": "paid_plan_required_for_commercial_output",
        "documentation": "https://elevenlabs.io/docs/overview/models",
        "languages": ["hy"],
        "license": "ElevenLabs-provider-terms",
        "model_id": "eleven_v3",
        "provider_kind": "elevenlabs",
        "status": "synthetic_evaluation_only",
        "voice_ids": None,
        "zero_retention_query_required": True,
    },
}

EXPECTED_BLOCKED = {
    "boson-higgs-tts-3-public-weights": {
        "license": "research-and-non-commercial",
        "repository": "bosonai/higgs-tts-3-4b",
        "snapshot_sha": "7556c17e05201fccd9c8cc120bc216dcc7b5d561",
    },
    "meta-mms-tts": {
        "license": "CC-BY-NC-4.0",
        "repository": "facebook/mms-tts",
        "snapshot_sha": "44cc7fb408064ef9ea6e7c59130d88cac1274671",
    },
}


class VoiceTTSError(ValueError):
    """Stable selection-contract failure."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise VoiceTTSError("selection_duplicate_key")
        result[key] = value
    return result


def _load_json(path: Path) -> tuple[dict[str, Any], bytes]:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise VoiceTTSError("selection_unreadable") from exc
    if not raw or len(raw) > MAX_SELECTION_BYTES:
        raise VoiceTTSError("selection_size_invalid")
    try:
        payload = json.loads(raw.decode("utf-8"), object_pairs_hook=_no_duplicates)
    except (UnicodeError, json.JSONDecodeError, VoiceTTSError) as exc:
        raise VoiceTTSError("selection_json_invalid") from exc
    if not isinstance(payload, dict):
        raise VoiceTTSError("selection_json_invalid")
    return payload, raw


def _validate_checksum(path: Path, checksum_path: Path, raw: bytes) -> str:
    try:
        checksum = checksum_path.read_text(encoding="ascii")
    except (OSError, UnicodeError) as exc:
        raise VoiceTTSError("selection_checksum_unreadable") from exc
    actual = hashlib.sha256(raw).hexdigest()
    match = re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9_.-]+)\n", checksum)
    if match is None or match.group(1) != actual or match.group(2) != path.name:
        raise VoiceTTSError("selection_checksum_mismatch")
    return actual


def _candidate_identity(item: Any) -> tuple[str, dict[str, Any]]:
    if not isinstance(item, dict) or not isinstance(item.get("candidate_id"), str):
        raise VoiceTTSError("candidate_invalid")
    candidate_id = item["candidate_id"]
    identity = {
        "artifacts": item.get("artifacts"),
        "dataset_license": item.get("dataset_license"),
        "languages": item.get("languages"),
        "license": item.get("license"),
        "provider_kind": item.get("provider_kind"),
        "repository": item.get("repository"),
        "runtime": item.get("runtime"),
        "runtime_commit": item.get("runtime_commit"),
        "snapshot_sha": item.get("snapshot_sha"),
        "status": item.get("status"),
    }
    if HEX40.fullmatch(str(identity["snapshot_sha"])) is None:
        raise VoiceTTSError("candidate_snapshot_invalid")
    return candidate_id, identity


def validate_selection(selection: dict[str, Any]) -> None:
    if selection.get("schema_version") != SCHEMA_VERSION or selection.get("service") != "a1_voice_tts":
        raise VoiceTTSError("selection_schema_invalid")
    if selection.get("supported_languages") != LANGUAGES:
        raise VoiceTTSError("language_matrix_invalid")
    if selection.get("customer_production_enabled") is not False:
        raise VoiceTTSError("production_must_remain_disabled")
    if selection.get("production_defaults") != dict.fromkeys(LANGUAGES):
        raise VoiceTTSError("production_default_forbidden")

    policy = selection.get("quality_policy")
    expected_policy = {
        "armenian_locale": "hy-AM-eastern",
        "armenian_release_blocking": True,
        "automated_quality_only_can_promote": False,
        "maximum_critical_number_errors": 0,
        "maximum_p95_first_audio_ms": 3000,
        "minimum_finance_pronunciation_accuracy": 0.98,
        "minimum_native_listener_mean_score": 4.25,
        "native_listening_required": True,
        "noncommercial_models_prohibited": False,
        "robotic_fallback_allowed": False,
        "weekly_watch_may_activate": False,
    }
    if policy != expected_policy:
        raise VoiceTTSError("quality_policy_invalid")

    if selection.get("runtime_controls") != {
        "allow_cross_language_fallback": False,
        "audit_payload": "digest_only",
        "managed_provider_requires_synthetic_scope": True,
        "maximum_audio_bytes": 52_428_800,
        "maximum_text_characters": 4_000,
        "secret_source": "mode_0600_regular_file_only",
        "timeout_seconds": 30,
    }:
        raise VoiceTTSError("runtime_controls_invalid")
    if selection.get("evaluation_priority") != {
        "managed": ["azure-hy-am-neural-evaluation", "eleven-v3-armenian-evaluation"],
        "sovereign": [
            "a1voice-armenian-evaluation",
            "avoice-armenian-evaluation",
            "piper-gor-v3-evaluation",
            "edmon-tts-nb2-evaluation",
            "edmon-speecht5-hy-evaluation",
        ],
    }:
        raise VoiceTTSError("evaluation_priority_invalid")
    if selection.get("research_checked_at") != "2026-07-22":
        raise VoiceTTSError("research_evidence_invalid")

    candidates = selection.get("candidates")
    if not isinstance(candidates, list) or len(candidates) != len(EXPECTED_CANDIDATES):
        raise VoiceTTSError("candidate_set_invalid")
    observed: dict[str, dict[str, Any]] = {}
    for item in candidates:
        candidate_id, identity = _candidate_identity(item)
        if candidate_id in observed:
            raise VoiceTTSError("candidate_duplicate")
        if item.get("production_eligible") is not False:
            raise VoiceTTSError("uncertified_candidate_promoted")
        blockers = item.get("promotion_blockers")
        if not isinstance(blockers, list) or not blockers or any(not isinstance(value, str) or not value for value in blockers):
            raise VoiceTTSError("candidate_blockers_invalid")
        observed[candidate_id] = identity
    if observed != EXPECTED_CANDIDATES:
        raise VoiceTTSError("candidate_identity_not_approved")

    managed = selection.get("managed_candidates")
    if not isinstance(managed, list) or len(managed) != len(EXPECTED_MANAGED):
        raise VoiceTTSError("managed_candidate_set_invalid")
    managed_observed: dict[str, dict[str, Any]] = {}
    for item in managed:
        if not isinstance(item, dict) or not isinstance(item.get("candidate_id"), str):
            raise VoiceTTSError("managed_candidate_invalid")
        candidate_id = item["candidate_id"]
        if candidate_id in managed_observed or item.get("production_eligible") is not False:
            raise VoiceTTSError("managed_candidate_invalid")
        blockers = item.get("promotion_blockers")
        if not isinstance(blockers, list) or not blockers or any(not isinstance(value, str) or not value for value in blockers):
            raise VoiceTTSError("managed_candidate_invalid")
        managed_observed[candidate_id] = {
            key: item.get(key)
            for key in (
                "commercial_terms",
                "documentation",
                "languages",
                "license",
                "model_id",
                "provider_kind",
                "status",
                "voice_ids",
                "zero_retention_query_required",
            )
        }
    if managed_observed != EXPECTED_MANAGED:
        raise VoiceTTSError("managed_candidate_identity_not_approved")

    blocked = selection.get("commercially_blocked_models")
    if not isinstance(blocked, list) or len(blocked) != len(EXPECTED_BLOCKED):
        raise VoiceTTSError("blocked_model_set_invalid")
    blocked_observed: dict[str, dict[str, Any]] = {}
    for item in blocked:
        if not isinstance(item, dict) or not isinstance(item.get("model_id"), str):
            raise VoiceTTSError("blocked_model_invalid")
        identity = {key: item.get(key) for key in ("license", "repository", "snapshot_sha")}
        if HEX40.fullmatch(str(identity["snapshot_sha"])) is None or item.get("commercial_default_allowed") is not False:
            raise VoiceTTSError("blocked_model_invalid")
        if not isinstance(item.get("reason"), str) or not item["reason"]:
            raise VoiceTTSError("blocked_model_invalid")
        blocked_observed[item["model_id"]] = identity
    if blocked_observed != EXPECTED_BLOCKED:
        raise VoiceTTSError("blocked_model_identity_not_approved")

    requirements = selection.get("production_promotion_requires")
    if requirements != [
        "exact_artifact_and_runtime_hashes",
        "commercial_redistribution_or_provider_rights_evidence",
        "native_eastern_armenian_blind_listening_test",
        "armenian_finance_and_number_pronunciation_gate",
        "four_language_latency_and_regression_evidence",
        "linux_amd64_and_arm64_certification_for_local_routes",
        "customer_privacy_region_and_retention_approval_for_managed_routes",
        "signed_customer_provider_activation",
        "owner_signed_exact_successor_tuple",
    ]:
        raise VoiceTTSError("promotion_requirements_invalid")


def load_selection(path: Path, checksum_path: Path) -> tuple[dict[str, Any], str]:
    selection, raw = _load_json(path)
    checksum = _validate_checksum(path, checksum_path, raw)
    validate_selection(selection)
    return selection, checksum
