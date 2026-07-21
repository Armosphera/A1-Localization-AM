"""Exact source, model, approval, and runtime contract validation."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import stat
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .errors import VoiceSTTError

SCHEMA_VERSION = 1
MAX_JSON_BYTES = 1024 * 1024
MAX_RUNTIME_CERTIFICATION_TIMEOUT_SECONDS = 3600
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
HEX40 = re.compile(r"[0-9a-f]{40}\Z")
EXPECTED_RUNTIME_SOURCE = {
    "archive_sha256": "c8b0de473e9ec47a74bdf6104425c709261beeada8d6d7c1fec7432be701d032",
    "archive_size": 8_846_418,
    "archive_url": "https://github.com/ggml-org/whisper.cpp/archive/23ee03506a91ac3d3f0071b40e66a430eebdfa1d.tar.gz",
    "commit": "23ee03506a91ac3d3f0071b40e66a430eebdfa1d",
    "repository": "ggml-org/whisper.cpp",
    "tag": "v1.8.6",
}
EXPECTED_PROFILE_IDENTITIES = (
    {
        "language": "hy",
        "license": "Apache-2.0",
        "profile_id": "armenian-whisper-large-v3-turbo-44df5fa4-f16",
        "repository": "Chillarmo/whisper-large-v3-turbo-armenian",
        "role": "primary",
        "runtime_sha256": "381e511b099560f3eeb0c988ad4658a7fe0d169fb78421ec381b2043fb01c793",
        "runtime_size": 1_624_555_275,
        "snapshot_sha": "44df5fa4c1f349ac68505fb17dc1933cfc465180",
    },
    {
        "language": "auto",
        "license": "MIT",
        "profile_id": "whisper-large-v3-5359861c-f16",
        "repository": "ggerganov/whisper.cpp",
        "role": "fallback",
        "runtime_sha256": "64d182b440b98d5203c4f9bd541544d84c605196c4f7b845dfa11fb23594d1e2",
        "runtime_size": 3_095_033_483,
        "snapshot_sha": "5359861c739e955e79d9a303bcbc70fb988958b1",
    },
)
EXPECTED_PRIMARY_CONVERSION = {
    "converter_path": "models/convert-h5-to-ggml.py",
    "converter_sha256": "9cc282dfcd9a24da03ffa1b4123b5508ee935e19e369c33520b1a73f89440094",
    "converter_size": 7_891,
    "numpy_version": "1.26.4",
    "openai_whisper_archive_sha256": "7d02b5dfe1d70d41cef35e6934af14118d6fef44674d01775362902ead7ff966",
    "openai_whisper_archive_size": 7_263_025,
    "openai_whisper_commit": "31243bad24cc746f07d4c8bfdd2d974872cb1803",
    "openai_whisper_mel_filters_sha256": "7450ae70723a5ef9d341e3cee628c7cb0177f36ce42c44b7ed2bf3325f0f6d4c",
    "safetensors_version": "0.4.3",
    "torch_version": "2.3.1",
    "transformers_version": "4.43.0",
}
EXPECTED_PRIMARY_SOURCE_FILES = {
    "added_tokens.json",
    "config.json",
    "generation_config.json",
    "merges.txt",
    "model.safetensors",
    "normalizer.json",
    "preprocessor_config.json",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "vocab.json",
}


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(4 * 1024 * 1024), b""):
                digest.update(block)
    except OSError as exc:
        raise VoiceSTTError("artifact_unreadable") from exc
    return digest.hexdigest()


def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise VoiceSTTError("json_duplicate_key")
        result[key] = value
    return result


def parse_json_object(raw: bytes, *, code: str) -> dict[str, Any]:
    if not raw or len(raw) > MAX_JSON_BYTES:
        raise VoiceSTTError(code)
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_no_duplicates)
    except (UnicodeError, json.JSONDecodeError, VoiceSTTError) as exc:
        raise VoiceSTTError(code) from exc
    if not isinstance(value, dict):
        raise VoiceSTTError(code)
    return value


def _regular_file(path: Path, *, code: str) -> os.stat_result:
    try:
        metadata = path.lstat()
    except OSError as exc:
        raise VoiceSTTError(code) from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
        raise VoiceSTTError(code)
    return metadata


def _read_bounded(path: Path, *, code: str) -> bytes:
    metadata = _regular_file(path, code=code)
    if not 0 < metadata.st_size <= MAX_JSON_BYTES:
        raise VoiceSTTError(code)
    try:
        return path.read_bytes()
    except OSError as exc:
        raise VoiceSTTError(code) from exc


def _positive_int(value: Any, *, code: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise VoiceSTTError(code)
    return value


def _sha(value: Any, *, code: str) -> str:
    if not isinstance(value, str) or HEX64.fullmatch(value) is None:
        raise VoiceSTTError(code)
    return value


def _git_sha(value: Any, *, code: str) -> str:
    if not isinstance(value, str) or HEX40.fullmatch(value) is None:
        raise VoiceSTTError(code)
    return value


def platform_name() -> str:
    machine = platform.machine().casefold()
    architecture = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}.get(machine)
    if sys.platform != "linux" or architecture is None:
        raise VoiceSTTError("linux_platform_required")
    return f"linux/{architecture}"


def load_lock(lock_path: Path, checksum_path: Path) -> tuple[dict[str, Any], str]:
    raw = _read_bounded(lock_path, code="lock_unreadable")
    checksum_raw = _read_bounded(checksum_path, code="lock_checksum_unreadable")
    try:
        checksum_text = checksum_raw.decode("ascii")
    except UnicodeError as exc:
        raise VoiceSTTError("lock_checksum_invalid") from exc
    match = re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9_.-]+)\n", checksum_text)
    actual = hashlib.sha256(raw).hexdigest()
    if match is None or match.group(2) != lock_path.name or match.group(1) != actual:
        raise VoiceSTTError("lock_checksum_mismatch")
    lock = parse_json_object(raw, code="lock_invalid")
    validate_lock(lock)
    return lock, actual


def validate_lock(lock: dict[str, Any]) -> None:
    if lock.get("schema_version") != SCHEMA_VERSION or lock.get("service") != "a1_voice_stt":
        raise VoiceSTTError("lock_schema_invalid")
    if lock.get("runtime_engine", {}).get("version") != "1.8.6":
        raise VoiceSTTError("runtime_version_not_pinned")
    source = lock.get("runtime_engine", {}).get("source")
    if not isinstance(source, dict):
        raise VoiceSTTError("runtime_source_invalid")
    _git_sha(source.get("commit"), code="runtime_source_invalid")
    _sha(source.get("archive_sha256"), code="runtime_source_invalid")
    _positive_int(source.get("archive_size"), code="runtime_source_invalid")
    if {key: source.get(key) for key in EXPECTED_RUNTIME_SOURCE} != EXPECTED_RUNTIME_SOURCE:
        raise VoiceSTTError("runtime_source_not_approved")
    if lock["runtime_engine"].get("license") != "MIT" or lock["runtime_engine"].get("build_contract") != {
        "BUILD_SHARED_LIBS": False,
        "GGML_BLAS": False,
        "GGML_CUDA": False,
        "GGML_METAL": False,
        "GGML_NATIVE": False,
        "WHISPER_FFMPEG": False,
    }:
        raise VoiceSTTError("runtime_build_contract_invalid")
    runtime_certification = lock.get("runtime_certification")
    if not isinstance(runtime_certification, dict):
        raise VoiceSTTError("runtime_certification_contract_invalid")
    require_exact_keys(
        runtime_certification,
        ("certifier_sha256", "receipt_schema_version", "smoke_audio"),
        code="runtime_certification_contract_invalid",
    )
    _sha(runtime_certification.get("certifier_sha256"), code="runtime_certification_contract_invalid")
    if runtime_certification.get("receipt_schema_version") != 1:
        raise VoiceSTTError("runtime_certification_contract_invalid")
    smoke_audio = runtime_certification.get("smoke_audio")
    if smoke_audio != {
        "corpus_id": "google-fleurs-hy-am-dev-70bb2e84",
        "license": "CC-BY-4.0",
        "sha256": "80fc7d9d1b4888e892c895c759ca3c1e741bf5a4fe174a03df67789dc1b0387b",
        "size": 376378,
    }:
        raise VoiceSTTError("runtime_certification_contract_invalid")

    profiles = lock.get("model_profiles")
    chain = lock.get("provider_chain")
    if not isinstance(profiles, list) or len(profiles) != 2 or not isinstance(chain, list) or len(chain) != 2:
        raise VoiceSTTError("provider_chain_invalid")
    indexed: dict[str, dict[str, Any]] = {}
    for index, profile in enumerate(profiles):
        if not isinstance(profile, dict) or not isinstance(profile.get("profile_id"), str):
            raise VoiceSTTError("model_profile_invalid")
        profile_id = profile["profile_id"]
        if profile_id in indexed:
            raise VoiceSTTError("model_profile_duplicate")
        _sha(profile.get("runtime_sha256"), code="model_profile_invalid")
        _positive_int(profile.get("runtime_size"), code="model_profile_invalid")
        model_source = profile.get("source")
        if not isinstance(model_source, dict):
            raise VoiceSTTError("model_profile_invalid")
        _git_sha(model_source.get("snapshot_sha"), code="model_profile_invalid")
        if profile.get("language") not in {"hy", "auto"} or profile.get("translate") is not False:
            raise VoiceSTTError("model_language_policy_invalid")
        if profile.get("role") not in {"primary", "fallback"}:
            raise VoiceSTTError("model_role_invalid")
        acceptance = profile.get("acceptance")
        if not isinstance(acceptance, dict):
            raise VoiceSTTError("model_acceptance_invalid")
        probability = acceptance.get("minimum_mean_token_probability")
        ratio = acceptance.get("maximum_non_armenian_letter_ratio")
        letters = acceptance.get("minimum_armenian_letters")
        if (
            isinstance(probability, bool)
            or not isinstance(probability, (int, float))
            or not 0.0 <= float(probability) <= 1.0
            or isinstance(ratio, bool)
            or not isinstance(ratio, (int, float))
            or not 0.0 <= float(ratio) <= 1.0
            or isinstance(letters, bool)
            or not isinstance(letters, int)
            or letters < 0
        ):
            raise VoiceSTTError("model_acceptance_invalid")
        expected_identity = EXPECTED_PROFILE_IDENTITIES[index]
        observed_identity = {
            "language": profile.get("language"),
            "license": profile.get("license"),
            "profile_id": profile.get("profile_id"),
            "repository": model_source.get("repository"),
            "role": profile.get("role"),
            "runtime_sha256": profile.get("runtime_sha256"),
            "runtime_size": profile.get("runtime_size"),
            "snapshot_sha": model_source.get("snapshot_sha"),
        }
        if observed_identity != expected_identity:
            raise VoiceSTTError("model_identity_not_approved")
        source_files = model_source.get("files")
        if profile["role"] == "primary":
            if profile.get("conversion") != EXPECTED_PRIMARY_CONVERSION:
                raise VoiceSTTError("model_conversion_not_approved")
            if not isinstance(source_files, list) or not source_files:
                raise VoiceSTTError("model_source_files_invalid")
            source_paths: set[str] = set()
            for source_file in source_files:
                if not isinstance(source_file, dict) or set(source_file) != {"path", "sha256", "size"}:
                    raise VoiceSTTError("model_source_files_invalid")
                source_path = source_file.get("path")
                if (
                    not isinstance(source_path, str)
                    or not source_path
                    or Path(source_path).is_absolute()
                    or ".." in Path(source_path).parts
                    or source_path in source_paths
                ):
                    raise VoiceSTTError("model_source_files_invalid")
                _sha(source_file.get("sha256"), code="model_source_files_invalid")
                _positive_int(source_file.get("size"), code="model_source_files_invalid")
                source_paths.add(source_path)
            if source_paths != EXPECTED_PRIMARY_SOURCE_FILES:
                raise VoiceSTTError("model_source_file_set_invalid")
        elif model_source.get("file") != "ggml-large-v3.bin":
            raise VoiceSTTError("fallback_model_file_invalid")
        indexed[profile_id] = profile
    if chain != [profile["profile_id"] for profile in profiles]:
        raise VoiceSTTError("provider_chain_order_invalid")
    if profiles[0]["role"] != "primary" or profiles[0]["language"] != "hy":
        raise VoiceSTTError("armenian_primary_missing")
    if profiles[1]["role"] != "fallback" or profiles[1]["language"] != "auto":
        raise VoiceSTTError("multilingual_fallback_missing")

    controls = lock.get("runtime_controls")
    if not isinstance(controls, dict):
        raise VoiceSTTError("runtime_controls_invalid")
    for field in ("min_audio_bytes", "max_audio_bytes", "max_output_bytes", "max_transcript_chars", "timeout_seconds"):
        _positive_int(controls.get(field), code="runtime_controls_invalid")
    extensions = controls.get("allowed_extensions")
    if extensions != [".flac", ".mp3", ".oga", ".ogg", ".opus", ".wav"]:
        raise VoiceSTTError("audio_extensions_invalid")
    if controls.get("extension_aliases") != {
        ".flac": ".flac",
        ".mp3": ".mp3",
        ".oga": ".ogg",
        ".ogg": ".ogg",
        ".opus": ".ogg",
        ".wav": ".wav",
    }:
        raise VoiceSTTError("audio_extension_aliases_invalid")
    if controls.get("allowed_result_languages") != ["hy", "ru", "ar", "en"]:
        raise VoiceSTTError("result_languages_invalid")

    platforms = lock.get("supported_platforms")
    if platforms != ["linux/amd64", "linux/arm64"]:
        raise VoiceSTTError("platform_matrix_invalid")
    certifications = lock.get("architecture_certifications")
    if not isinstance(certifications, list):
        raise VoiceSTTError("architecture_certifications_invalid")
    seen: set[str] = set()
    for item in certifications:
        if not isinstance(item, dict) or item.get("platform") not in platforms or item["platform"] in seen:
            raise VoiceSTTError("architecture_certifications_invalid")
        _sha(item.get("binary_sha256"), code="architecture_certifications_invalid")
        _positive_int(item.get("binary_size"), code="architecture_certifications_invalid")
        if item.get("status") != "certified":
            raise VoiceSTTError("architecture_certifications_invalid")
        seen.add(item["platform"])
    if lock.get("customer_production_enabled") is True and seen != set(platforms):
        raise VoiceSTTError("production_platform_matrix_incomplete")
    if lock.get("openclaw_contract") != {
        "config_path": "tools.media",
        "integration": "explicit_cli",
        "template_sha256": "7a9f5bd384494955aee97b1f1e80ede90e0b485c322510366170f60a13250dfa",
        "tested_version": "2026.7.1",
    }:
        raise VoiceSTTError("openclaw_contract_invalid")


def profile_map(lock: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {item["profile_id"]: item for item in lock["model_profiles"]}


def parse_utc(value: Any, *, code: str) -> datetime:
    if not isinstance(value, str):
        raise VoiceSTTError(code)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise VoiceSTTError(code) from exc
    if parsed.tzinfo is None:
        raise VoiceSTTError(code)
    return parsed.astimezone(timezone.utc)


@dataclass(frozen=True)
class ArtifactIdentity:
    path: Path
    sha256: str
    size: int
    device: int
    inode: int
    mtime_ns: int
    ctime_ns: int


@dataclass(frozen=True)
class RuntimeApproval:
    scope: str
    binary: ArtifactIdentity
    models: dict[str, ArtifactIdentity]
    media_roots: tuple[Path, ...]
    audit_log: Path | None


def _identity(value: Any, *, code: str) -> ArtifactIdentity:
    if not isinstance(value, dict):
        raise VoiceSTTError(code)
    path_value = value.get("path")
    if not isinstance(path_value, str):
        raise VoiceSTTError(code)
    path = Path(path_value)
    if not path.is_absolute():
        raise VoiceSTTError(code)
    return ArtifactIdentity(
        path=path,
        sha256=_sha(value.get("sha256"), code=code),
        size=_positive_int(value.get("size"), code=code),
        device=_positive_int(value.get("device"), code=code),
        inode=_positive_int(value.get("inode"), code=code),
        mtime_ns=_positive_int(value.get("mtime_ns"), code=code),
        ctime_ns=_positive_int(value.get("ctime_ns"), code=code),
    )


def _validate_artifact_stat(identity: ArtifactIdentity, *, production: bool, executable: bool) -> None:
    metadata = _regular_file(identity.path, code="approved_artifact_invalid")
    observed = (metadata.st_size, metadata.st_dev, metadata.st_ino, metadata.st_mtime_ns, metadata.st_ctime_ns)
    expected = (identity.size, identity.device, identity.inode, identity.mtime_ns, identity.ctime_ns)
    if observed != expected or stat.S_IMODE(metadata.st_mode) & 0o022:
        raise VoiceSTTError("approved_artifact_changed")
    if executable and not metadata.st_mode & stat.S_IXUSR:
        raise VoiceSTTError("approved_binary_not_executable")
    if production and (metadata.st_uid != 0 or os.geteuid() == 0):
        raise VoiceSTTError("production_artifact_ownership_invalid")


def _paths(values: Any, *, code: str) -> tuple[Path, ...]:
    if not isinstance(values, list) or not values or len(values) > 8:
        raise VoiceSTTError(code)
    paths: list[Path] = []
    for value in values:
        if not isinstance(value, str):
            raise VoiceSTTError(code)
        path = Path(value)
        if not path.is_absolute() or path.is_symlink():
            raise VoiceSTTError(code)
        try:
            resolved = path.resolve(strict=True)
        except OSError as exc:
            raise VoiceSTTError(code) from exc
        if not resolved.is_dir():
            raise VoiceSTTError(code)
        paths.append(resolved)
    if len(set(paths)) != len(paths):
        raise VoiceSTTError(code)
    return tuple(paths)


def load_approval(
    approval_path: Path,
    *,
    lock: dict[str, Any],
    lock_sha256: str,
    required_scope: str,
    now: datetime | None = None,
) -> RuntimeApproval:
    production = required_scope == "customer-production"
    if not production and required_scope != "local-evaluation":
        raise VoiceSTTError("approval_scope_invalid")
    if not approval_path.is_absolute():
        raise VoiceSTTError("approval_path_not_absolute")
    metadata = _regular_file(approval_path, code="approval_unreadable")
    if metadata.st_uid not in {0, os.geteuid()} or stat.S_IMODE(metadata.st_mode) & 0o022:
        raise VoiceSTTError("approval_permissions_invalid")
    if production:
        try:
            parent_metadata = approval_path.parent.lstat()
        except OSError as exc:
            raise VoiceSTTError("production_approval_parent_invalid") from exc
        if (
            metadata.st_uid != 0
            or stat.S_ISLNK(parent_metadata.st_mode)
            or not stat.S_ISDIR(parent_metadata.st_mode)
            or parent_metadata.st_uid != 0
            or stat.S_IMODE(parent_metadata.st_mode) & 0o022
        ):
            raise VoiceSTTError("production_approval_ownership_invalid")
    approval = parse_json_object(_read_bounded(approval_path, code="approval_unreadable"), code="approval_invalid")
    require_exact_keys(
        approval,
        (
            "approved",
            "audit_log",
            "binary",
            "created_at",
            "expires_at",
            "lock_sha256",
            "media_roots",
            "models",
            "platform",
            "purpose",
            "schema_version",
            "scope",
        ),
        code="approval_fields_invalid",
    )
    if (
        approval.get("schema_version") != SCHEMA_VERSION
        or approval.get("purpose") != "a1-voice-stt-linux"
        or approval.get("approved") is not True
        or approval.get("scope") != required_scope
        or approval.get("lock_sha256") != lock_sha256
    ):
        raise VoiceSTTError("approval_binding_invalid")
    current = now or datetime.now(timezone.utc)
    created = parse_utc(approval.get("created_at"), code="approval_created_at_invalid")
    expires = parse_utc(approval.get("expires_at"), code="approval_expiry_invalid")
    if expires <= current:
        raise VoiceSTTError("approval_expired")
    if created > current + timedelta(minutes=5) or expires > created + timedelta(days=31):
        raise VoiceSTTError("approval_lifetime_invalid")
    current_platform = platform_name()
    if approval.get("platform") != current_platform:
        raise VoiceSTTError("approval_platform_mismatch")
    if production and lock.get("customer_production_enabled") is not True:
        raise VoiceSTTError("production_not_certified")

    binary = _identity(approval.get("binary"), code="approval_binary_invalid")
    _validate_artifact_stat(binary, production=production, executable=True)
    if sha256_file(binary.path) != binary.sha256:
        raise VoiceSTTError("approved_binary_changed")
    if production:
        matches = [
            item
            for item in lock["architecture_certifications"]
            if item["platform"] == approval.get("platform")
        ]
        if len(matches) != 1 or (matches[0]["binary_sha256"], matches[0]["binary_size"]) != (
            binary.sha256,
            binary.size,
        ):
            raise VoiceSTTError("production_binary_not_certified")

    raw_models = approval.get("models")
    if not isinstance(raw_models, dict) or set(raw_models) != set(lock["provider_chain"]):
        raise VoiceSTTError("approval_models_invalid")
    models: dict[str, ArtifactIdentity] = {}
    profiles = profile_map(lock)
    for profile_id in lock["provider_chain"]:
        identity = _identity(raw_models[profile_id], code="approval_model_invalid")
        expected = profiles[profile_id]
        if (identity.sha256, identity.size) != (expected["runtime_sha256"], expected["runtime_size"]):
            raise VoiceSTTError("approval_model_mismatch")
        _validate_artifact_stat(identity, production=production, executable=False)
        models[profile_id] = identity

    roots = _paths(approval.get("media_roots"), code="approval_media_roots_invalid")
    audit_value = approval.get("audit_log")
    audit_log = None
    if audit_value is not None:
        if not isinstance(audit_value, str) or not Path(audit_value).is_absolute():
            raise VoiceSTTError("approval_audit_invalid")
        audit_log = Path(audit_value)
    return RuntimeApproval(
        scope=required_scope,
        binary=binary,
        models=models,
        media_roots=roots,
        audit_log=audit_log,
    )


def identity_payload(path: Path) -> dict[str, Any]:
    metadata = _regular_file(path, code="artifact_unreadable")
    return {
        "ctime_ns": metadata.st_ctime_ns,
        "device": metadata.st_dev,
        "inode": metadata.st_ino,
        "mtime_ns": metadata.st_mtime_ns,
        "path": str(path.resolve(strict=True)),
        "sha256": sha256_file(path),
        "size": metadata.st_size,
    }


def write_private_json(path: Path, payload: dict[str, Any]) -> None:
    parent = path.parent
    try:
        parent_meta = parent.lstat()
    except OSError as exc:
        raise VoiceSTTError("private_output_parent_invalid") from exc
    if stat.S_ISLNK(parent_meta.st_mode) or not stat.S_ISDIR(parent_meta.st_mode) or stat.S_IMODE(parent_meta.st_mode) & 0o077:
        raise VoiceSTTError("private_output_parent_invalid")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    created = False
    try:
        descriptor = os.open(path, flags, 0o600)
        created = True
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(canonical_json(payload))
    except OSError as exc:
        if created:
            try:
                path.unlink()
            except OSError as cleanup_exc:
                raise VoiceSTTError("private_output_cleanup_failed") from cleanup_exc
        raise VoiceSTTError("private_output_write_failed") from exc


def require_exact_keys(value: dict[str, Any], keys: Iterable[str], *, code: str) -> None:
    if set(value) != set(keys):
        raise VoiceSTTError(code)


def _bounded_text(value: Any, *, code: str, maximum: int = 256) -> str:
    if not isinstance(value, str) or not value or len(value) > maximum or any(character in value for character in "\r\n\x00"):
        raise VoiceSTTError(code)
    return value


def _positive_number(value: Any, *, code: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or float(value) <= 0:
        raise VoiceSTTError(code)
    return float(value)


def validate_runtime_certification_receipt(
    receipt: dict[str, Any],
    *,
    lock: dict[str, Any],
    lock_sha256: str,
) -> None:
    """Validate value-free native-Linux model-load evidence without promoting it."""

    require_exact_keys(
        receipt,
        (
            "audio_or_transcript_emitted",
            "binary",
            "certifier_sha256",
            "created_at",
            "customer_production_certified",
            "host",
            "lock_sha256",
            "models",
            "production_gate_satisfied",
            "quality_gate_satisfied",
            "release_effect",
            "runtime",
            "schema_version",
            "smoke_audio",
            "source_network_used",
            "status",
        ),
        code="runtime_certification_fields_invalid",
    )
    if (
        receipt.get("schema_version") != SCHEMA_VERSION
        or receipt.get("lock_sha256") != lock_sha256
        or receipt.get("certifier_sha256") != lock["runtime_certification"]["certifier_sha256"]
        or receipt.get("status") != "PASS_NATIVE_LINUX_RUNTIME_CANDIDATE"
        or receipt.get("release_effect") != "none"
        or receipt.get("audio_or_transcript_emitted") is not False
        or receipt.get("customer_production_certified") is not False
        or receipt.get("production_gate_satisfied") is not False
        or receipt.get("quality_gate_satisfied") is not False
        or receipt.get("source_network_used") is not False
    ):
        raise VoiceSTTError("runtime_certification_boundary_invalid")

    created = parse_utc(receipt.get("created_at"), code="runtime_certification_timestamp_invalid")
    canonical_created = created.replace(microsecond=0).isoformat().replace("+00:00", "Z")
    if receipt.get("created_at") != canonical_created:
        raise VoiceSTTError("runtime_certification_timestamp_invalid")

    host = receipt.get("host")
    if not isinstance(host, dict):
        raise VoiceSTTError("runtime_certification_host_invalid")
    require_exact_keys(
        host,
        ("execution_environment", "kernel_release", "os_id", "os_version_id", "platform", "virtualization"),
        code="runtime_certification_host_invalid",
    )
    if host.get("execution_environment") != "native_linux_host" or host.get("platform") not in lock["supported_platforms"]:
        raise VoiceSTTError("runtime_certification_host_invalid")
    for field in ("kernel_release", "os_id", "os_version_id", "platform", "virtualization"):
        _bounded_text(host.get(field), code="runtime_certification_host_invalid")

    binary = receipt.get("binary")
    if not isinstance(binary, dict):
        raise VoiceSTTError("runtime_certification_binary_invalid")
    require_exact_keys(binary, ("sha256", "size"), code="runtime_certification_binary_invalid")
    _sha(binary.get("sha256"), code="runtime_certification_binary_invalid")
    _positive_int(binary.get("size"), code="runtime_certification_binary_invalid")

    smoke_audio = receipt.get("smoke_audio")
    if not isinstance(smoke_audio, dict):
        raise VoiceSTTError("runtime_certification_audio_invalid")
    require_exact_keys(smoke_audio, ("sha256", "size"), code="runtime_certification_audio_invalid")
    _sha(smoke_audio.get("sha256"), code="runtime_certification_audio_invalid")
    audio_size = _positive_int(smoke_audio.get("size"), code="runtime_certification_audio_invalid")
    controls = lock["runtime_controls"]
    expected_audio = lock["runtime_certification"]["smoke_audio"]
    if (
        (smoke_audio.get("sha256"), audio_size) != (expected_audio["sha256"], expected_audio["size"])
        or not controls["min_audio_bytes"] <= audio_size <= controls["max_audio_bytes"]
    ):
        raise VoiceSTTError("runtime_certification_audio_invalid")

    runtime = receipt.get("runtime")
    if not isinstance(runtime, dict):
        raise VoiceSTTError("runtime_certification_runtime_invalid")
    require_exact_keys(runtime, ("threads", "timeout_seconds"), code="runtime_certification_runtime_invalid")
    threads = _positive_int(runtime.get("threads"), code="runtime_certification_runtime_invalid")
    timeout_seconds = _positive_int(runtime.get("timeout_seconds"), code="runtime_certification_runtime_invalid")
    if threads > 64 or not 30 <= timeout_seconds <= MAX_RUNTIME_CERTIFICATION_TIMEOUT_SECONDS:
        raise VoiceSTTError("runtime_certification_runtime_invalid")

    models = receipt.get("models")
    if not isinstance(models, dict) or list(models) != lock["provider_chain"]:
        raise VoiceSTTError("runtime_certification_models_invalid")
    profiles = profile_map(lock)
    for profile_id in lock["provider_chain"]:
        model = models.get(profile_id)
        if not isinstance(model, dict):
            raise VoiceSTTError("runtime_certification_model_invalid")
        require_exact_keys(model, ("sha256", "size", "smoke"), code="runtime_certification_model_invalid")
        profile = profiles[profile_id]
        if (model.get("sha256"), model.get("size")) != (profile["runtime_sha256"], profile["runtime_size"]):
            raise VoiceSTTError("runtime_certification_model_mismatch")
        smoke = model.get("smoke")
        if not isinstance(smoke, dict):
            raise VoiceSTTError("runtime_certification_smoke_invalid")
        require_exact_keys(
            smoke,
            ("detected_language", "elapsed_seconds", "output_sha256", "output_size", "status"),
            code="runtime_certification_smoke_invalid",
        )
        if smoke.get("status") != "PASS_MODEL_LOAD" or smoke.get("detected_language") not in controls[
            "allowed_result_languages"
        ]:
            raise VoiceSTTError("runtime_certification_smoke_invalid")
        elapsed = _positive_number(smoke.get("elapsed_seconds"), code="runtime_certification_smoke_invalid")
        output_size = _positive_int(smoke.get("output_size"), code="runtime_certification_smoke_invalid")
        _sha(smoke.get("output_sha256"), code="runtime_certification_smoke_invalid")
        if elapsed > timeout_seconds or output_size > controls["max_output_bytes"]:
            raise VoiceSTTError("runtime_certification_smoke_invalid")


def load_runtime_certification_receipt(
    receipt_path: Path,
    *,
    lock: dict[str, Any],
    lock_sha256: str,
) -> dict[str, Any]:
    metadata = _regular_file(receipt_path, code="runtime_certification_receipt_unreadable")
    if metadata.st_uid not in {0, os.geteuid()} or stat.S_IMODE(metadata.st_mode) & 0o077:
        raise VoiceSTTError("runtime_certification_receipt_permissions_invalid")
    receipt = parse_json_object(
        _read_bounded(receipt_path, code="runtime_certification_receipt_unreadable"),
        code="runtime_certification_receipt_invalid",
    )
    validate_runtime_certification_receipt(receipt, lock=lock, lock_sha256=lock_sha256)
    return receipt
