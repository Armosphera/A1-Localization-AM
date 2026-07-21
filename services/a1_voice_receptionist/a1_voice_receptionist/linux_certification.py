"""Value-free native-Linux certification for the A1 voice media plane."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import platform
import re
import stat
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .canonical import canonical_bytes, digest, strict_object
from .errors import AuthorizationError, ContractError
from .fake_provider import FakeVoiceProvider
from .media_adapter import EXPECTED_PACKAGES, PipecatLiveKitAdapter
from .orchestrator import ReceptionistOrchestrator

MAX_JSON_BYTES = 256 * 1024
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
EXPECTED_PLATFORMS = ["linux/amd64", "linux/arm64"]
EXPECTED_ARTIFACTS = {
    "livekit_agents": {
        "package_name": "livekit-agents",
        "source_commit": "e731eac7c2f2e6d94c5d473bfd66637881027647",
        "version": "1.6.6",
        "wheel_sha256": "c511553f6d4dd0e97c6b0953bdcc2471155ca0a72080d58518beabbbec1c5099",
    },
    "livekit_server": {
        "image": (
            "livekit/livekit-server:v1.13.1@sha256:"
            "2c6869d2d5ff6c9c0166f47be1c92dad6928bfecfa5e4060a6ece48db8accfa3"
        ),
        "image_index_sha256": "2c6869d2d5ff6c9c0166f47be1c92dad6928bfecfa5e4060a6ece48db8accfa3",
        "platform_manifests": {
            "linux/amd64": "4d1cc81b039b236b2b2580714cb5d89321a7313e604274f7131cf76f7a43ef80",
            "linux/arm64": "e1ba221e78aa2af97c6be6b78184b2943d21c8976f6348bea660a4c8f0278c98",
        },
        "platform_variants": {"linux/amd64": "", "linux/arm64": ""},
        "source_commit": "46c4309554d37d23ee8da88a8a7e02a68fba09c1",
        "version": "1.13.1",
    },
    "pipecat": {
        "package_name": "pipecat-ai",
        "source_commit": "f97595f9ccdec52ece7561ecf642c0eec63fdefe",
        "version": "1.5.0",
        "wheel_sha256": "6089ac7ec418b310975c9c16dd472c16f99838810aae707d669b4f6f5981cf8a",
    },
}
RUNTIME_KEYS = frozenset(
    {
        "architecture",
        "certified_at",
        "control_plane_self_test",
        "effective_gid",
        "effective_uid",
        "four_language_self_test",
        "media_frame_self_test",
        "model_operation_attempted",
        "network_operation_attempted",
        "package_versions",
        "platform",
        "private_data_emitted",
        "production_enabled",
        "provider_credentials_present",
        "provider_operation_attempted",
        "provider_tuple_signed",
        "python_implementation",
        "python_version",
        "schema_version",
        "selection_sha256",
        "service_tree_sha256",
        "service_version",
        "status",
    }
)
MATRIX_KEYS = frozenset(
    {
        "base_image",
        "base_image_index_sha256",
        "build_registry_accessed",
        "certification_version",
        "certified_at",
        "livekit_server_registry_metadata_verified",
        "lock_sha256",
        "model_operation_attempted",
        "platforms",
        "private_data_emitted",
        "production_enabled",
        "provider_operation_attempted",
        "provider_tuple_signed",
        "runtime_network_operation_attempted",
        "schema_version",
        "selection_sha256",
        "service_tree_sha256",
        "status",
    }
)
PLATFORM_KEYS = frozenset(
    {
        "base_manifest_sha256",
        "built_image_id",
        "container_controls",
        "platform",
        "runtime_receipt",
        "runtime_receipt_sha256",
    }
)


def _canonical_timestamp(value: Any, *, field: str) -> dt.datetime:
    if not isinstance(value, str):
        raise ContractError(f"voice_linux_{field}_invalid")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractError(f"voice_linux_{field}_invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ContractError(f"voice_linux_{field}_invalid")
    normalized = parsed.astimezone(dt.timezone.utc).replace(microsecond=0)
    if value != normalized.isoformat().replace("+00:00", "Z"):
        raise ContractError(f"voice_linux_{field}_invalid")
    return normalized


def parse_canonical_linux_json(raw: str | bytes, *, label: str) -> dict[str, Any]:
    payload = raw.encode("utf-8") if isinstance(raw, str) else raw
    if not isinstance(payload, bytes) or not 0 < len(payload) <= MAX_JSON_BYTES:
        raise ContractError("voice_linux_json_size_invalid")
    try:
        value = json.loads(payload.decode("utf-8"), object_pairs_hook=strict_object)
    except ContractError:
        raise
    except (UnicodeError, ValueError, json.JSONDecodeError) as exc:
        raise ContractError(f"voice_linux_{label}_json_invalid") from exc
    if not isinstance(value, dict) or payload != canonical_bytes(value):
        raise ContractError(f"voice_linux_{label}_not_canonical")
    return value


def _runtime_paths(root: Path) -> list[Path]:
    return [
        root / "VERSION",
        root / "bin/a1-voice-receptionist",
        *sorted((root / "a1_voice_receptionist").glob("*.py")),
    ]


def service_tree_manifest(root: Path) -> list[dict[str, Any]]:
    try:
        root_info = os.lstat(root)
    except OSError as exc:
        raise ContractError("voice_service_root_unreadable") from exc
    if not root.is_absolute() or stat.S_ISLNK(root_info.st_mode) or not stat.S_ISDIR(root_info.st_mode):
        raise ContractError("voice_service_root_unsafe")
    paths = _runtime_paths(root)
    if len(paths) < 10 or len(paths) != len(set(paths)):
        raise ContractError("voice_service_tree_incomplete")
    manifest: list[dict[str, Any]] = []
    for path in paths:
        try:
            info = os.lstat(path)
            payload = path.read_bytes()
        except OSError as exc:
            raise ContractError("voice_service_file_unreadable") from exc
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or len(payload) > 2 * 1024 * 1024:
            raise ContractError("voice_service_file_unsafe")
        relative = path.relative_to(root).as_posix()
        mode = stat.S_IMODE(info.st_mode)
        if relative == "bin/a1-voice-receptionist":
            if mode != 0o755:
                raise ContractError("voice_launcher_mode_invalid")
        elif mode & 0o022:
            raise ContractError("voice_service_file_mode_invalid")
        manifest.append(
            {
                "mode": f"{mode:04o}",
                "path": relative,
                "sha256": hashlib.sha256(payload).hexdigest(),
                "size": len(payload),
            }
        )
    return sorted(manifest, key=lambda item: item["path"])


def service_tree_sha256(root: Path) -> str:
    return digest(service_tree_manifest(root))


def load_linux_certification_lock(
    lock_path: Path,
    digest_path: Path,
    *,
    service_root: Path,
) -> tuple[dict[str, Any], str]:
    try:
        raw = lock_path.read_bytes()
        expected, filename = digest_path.read_text(encoding="ascii").strip().split("  ", 1)
        value = json.loads(raw, object_pairs_hook=strict_object)
    except ContractError:
        raise
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
        raise ContractError("voice_linux_lock_unreadable") from exc
    actual = hashlib.sha256(raw).hexdigest()
    if expected != actual or filename != lock_path.name or SHA256_RE.fullmatch(expected) is None:
        raise ContractError("voice_linux_lock_checksum_mismatch")
    keys = {
        "artifacts",
        "base_image",
        "base_image_index_sha256",
        "certification_version",
        "expected_platforms",
        "harness",
        "nonroot_user",
        "package_versions",
        "platform_manifests",
        "platform_variants",
        "production_enabled",
        "provider_tuple_signed",
        "python_version",
        "requirements_sha256",
        "runtime_controls",
        "schema_version",
        "selection_sha256",
        "service_tree_sha256",
        "service_version",
    }
    if not isinstance(value, dict) or set(value) != keys:
        raise ContractError("voice_linux_lock_shape_invalid")
    for field in ("artifacts", "harness", "package_versions", "platform_manifests", "platform_variants", "runtime_controls"):
        if not isinstance(value[field], dict):
            raise ContractError("voice_linux_lock_shape_invalid")
    expected_controls = {
        "cap_drop": "ALL",
        "memory_bytes": 1073741824,
        "nano_cpus": 1500000000,
        "network_mode": "none",
        "no_new_privileges": True,
        "pids_limit": 128,
        "read_only_rootfs": True,
        "tmpfs": "/tmp:rw,noexec,nosuid,nodev,size=67108864",
        "user": "10001:10001",
    }
    expected_base = (
        "python:3.12.11-slim-bookworm@sha256:"
        "519591d6871b7bc437060736b9f7456b8731f1499a57e22e6c285135ae657bf7"
    )
    version = (service_root / "VERSION").read_text(encoding="ascii").strip()
    harness = value["harness"]
    if set(harness) != {
        "dependency_locker_sha256",
        "dockerfile_sha256",
        "dockerignore_sha256",
        "requirements_input_sha256",
        "runner_sha256",
    } or any(not isinstance(item, str) or SHA256_RE.fullmatch(item) is None for item in harness.values()):
        raise ContractError("voice_linux_lock_harness_invalid")
    if (
        type(value["schema_version"]) is not int
        or value["schema_version"] != 1
        or value["certification_version"] != "0.2.0"
        or value["service_version"] != version
        or value["python_version"] != "3.12.11"
        or value["base_image"] != expected_base
        or value["base_image_index_sha256"] != expected_base.rsplit(":", 1)[1]
        or value["expected_platforms"] != EXPECTED_PLATFORMS
        or value["platform_variants"] != {"linux/amd64": "", "linux/arm64": "v8"}
        or value["platform_manifests"]
        != {
            "linux/amd64": "c00fc7b44d844b6da22861ec24af43968a5200eac4ec607b4725d585165d6b49",
            "linux/arm64": "9bb659dc6d5218917236f3711e866a5634bb4c2f208de9d4533aa4863f57c1d3",
        }
        or value["nonroot_user"] != "10001:10001"
        or value["runtime_controls"] != expected_controls
        or value["artifacts"] != EXPECTED_ARTIFACTS
        or value["package_versions"] != EXPECTED_PACKAGES
        or SHA256_RE.fullmatch(str(value["requirements_sha256"])) is None
        or SHA256_RE.fullmatch(str(value["selection_sha256"])) is None
        or value["production_enabled"] is not False
        or value["provider_tuple_signed"] is not False
        or value["service_tree_sha256"] != service_tree_sha256(service_root)
    ):
        raise ContractError("voice_linux_lock_identity_invalid")
    return value, actual


def _control_plane_self_test() -> bool:
    service = ReceptionistOrchestrator()
    for language in ("hy", "ru", "en", "ar"):
        session_id = f"linux-cert-{language}"
        opened = service.open_session(
            session_id=session_id,
            company_id=1,
            profile_id="model-off-certification",
            audience="external_receptionist",
            channel="web",
            actor_role="caller",
            language=language,
        )
        if opened["language"] != language:
            return False
    service.open_session(
        session_id="linux-cert-owner",
        company_id=1,
        profile_id="model-off-certification",
        audience="internal_assistant",
        channel="odoo",
        actor_role="owner",
        language="hy",
    )
    try:
        service.request_action(
            "linux-cert-owner",
            action_id="forbidden-finance-write",
            capability="account.move.create",
            idempotency_key="forbidden-finance-write",
            payload={},
            user_confirmed=True,
        )
    except AuthorizationError:
        pass
    else:
        return False
    audio = FakeVoiceProvider().synthesize(language="hy", text="A1 model-off certification")
    service.start_playback("linux-cert-hy", playback_id="playback-cert", audio_sha256=audio.audio_sha256)
    return service.interrupt("linux-cert-hy", playback_id="playback-cert")["cancelled"] is True


def _architecture() -> str:
    aliases = {"aarch64": "arm64", "arm64": "arm64", "x86_64": "amd64", "amd64": "amd64"}
    return aliases.get(platform.machine().casefold(), "")


def collect_linux_runtime_receipt(*, service_root: Path, lock: Mapping[str, Any]) -> dict[str, Any]:
    if platform.system() != "Linux" or os.name != "posix":
        raise ContractError("voice_linux_runtime_requires_linux")
    forbidden_prefixes = ("A1_VOICE_", "LIVEKIT_", "OPENAI_", "AZURE_", "ELEVENLABS_", "GOOGLE_")
    if any(key.startswith(forbidden_prefixes) for key in os.environ):
        raise ContractError("voice_linux_provider_environment_present")
    architecture = _architecture()
    media = PipecatLiveKitAdapter.model_off_self_test()
    receipt = {
        "architecture": architecture,
        "certified_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "control_plane_self_test": _control_plane_self_test(),
        "effective_gid": os.getegid(),
        "effective_uid": os.geteuid(),
        "four_language_self_test": media["four_language_frames"] == ["ar", "en", "hy", "ru"],
        "media_frame_self_test": media["interruption_frame"] == "InterruptionFrame" and media["terminal_frame"] == "EndFrame",
        "model_operation_attempted": False,
        "network_operation_attempted": False,
        "package_versions": media["package_versions"],
        "platform": "linux",
        "private_data_emitted": False,
        "production_enabled": False,
        "provider_credentials_present": False,
        "provider_operation_attempted": False,
        "provider_tuple_signed": False,
        "python_implementation": platform.python_implementation(),
        "python_version": platform.python_version(),
        "schema_version": 1,
        "selection_sha256": lock["selection_sha256"],
        "service_tree_sha256": service_tree_sha256(service_root),
        "service_version": lock["service_version"],
        "status": "PASS_MODEL_OFF_VOICE_MEDIA_NATIVE_LINUX_RUNTIME",
    }
    validate_linux_runtime_receipt(receipt, lock=lock)
    return receipt


def validate_linux_runtime_receipt(receipt: Mapping[str, Any], *, lock: Mapping[str, Any]) -> None:
    if not isinstance(receipt, dict) or set(receipt) != RUNTIME_KEYS:
        raise ContractError("voice_linux_runtime_shape_invalid")
    _canonical_timestamp(receipt["certified_at"], field="runtime_certified_at")
    architecture = receipt["architecture"]
    if (
        receipt["status"] != "PASS_MODEL_OFF_VOICE_MEDIA_NATIVE_LINUX_RUNTIME"
        or receipt["schema_version"] != 1
        or receipt["platform"] != "linux"
        or architecture not in {"amd64", "arm64"}
        or f"linux/{architecture}" not in lock["expected_platforms"]
        or receipt["python_implementation"] != "CPython"
        or receipt["python_version"] != lock["python_version"]
        or receipt["service_version"] != lock["service_version"]
        or receipt["service_tree_sha256"] != lock["service_tree_sha256"]
        or receipt["selection_sha256"] != lock["selection_sha256"]
        or receipt["package_versions"] != lock["package_versions"]
        or receipt["effective_uid"] != 10001
        or receipt["effective_gid"] != 10001
    ):
        raise ContractError("voice_linux_runtime_identity_invalid")
    for field in ("control_plane_self_test", "four_language_self_test", "media_frame_self_test"):
        if receipt[field] is not True:
            raise ContractError("voice_linux_runtime_self_test_failed")
    for field in (
        "model_operation_attempted",
        "network_operation_attempted",
        "private_data_emitted",
        "production_enabled",
        "provider_credentials_present",
        "provider_operation_attempted",
        "provider_tuple_signed",
    ):
        if receipt[field] is not False:
            raise ContractError("voice_linux_runtime_overclaim")


def validate_linux_matrix_receipt(receipt: Mapping[str, Any], *, lock: Mapping[str, Any], lock_sha256: str) -> None:
    if not isinstance(receipt, dict) or set(receipt) != MATRIX_KEYS:
        raise ContractError("voice_linux_matrix_shape_invalid")
    matrix_time = _canonical_timestamp(receipt["certified_at"], field="matrix_certified_at")
    if (
        receipt["status"] != "PASS_MODEL_OFF_VOICE_MEDIA_NATIVE_LINUX_MATRIX"
        or receipt["schema_version"] != 1
        or receipt["certification_version"] != lock["certification_version"]
        or receipt["base_image"] != lock["base_image"]
        or receipt["base_image_index_sha256"] != lock["base_image_index_sha256"]
        or receipt["lock_sha256"] != lock_sha256
        or receipt["selection_sha256"] != lock["selection_sha256"]
        or receipt["service_tree_sha256"] != lock["service_tree_sha256"]
        or receipt["build_registry_accessed"] is not True
        or receipt["livekit_server_registry_metadata_verified"] is not True
    ):
        raise ContractError("voice_linux_matrix_identity_invalid")
    for field in (
        "model_operation_attempted",
        "private_data_emitted",
        "production_enabled",
        "provider_operation_attempted",
        "provider_tuple_signed",
        "runtime_network_operation_attempted",
    ):
        if receipt[field] is not False:
            raise ContractError("voice_linux_matrix_overclaim")
    platforms = receipt["platforms"]
    if not isinstance(platforms, list) or [item.get("platform") for item in platforms if isinstance(item, dict)] != EXPECTED_PLATFORMS:
        raise ContractError("voice_linux_matrix_coverage_invalid")
    image_ids: set[str] = set()
    for item in platforms:
        if not isinstance(item, dict) or set(item) != PLATFORM_KEYS:
            raise ContractError("voice_linux_matrix_platform_shape_invalid")
        platform_name = item["platform"]
        if item["base_manifest_sha256"] != lock["platform_manifests"][platform_name]:
            raise ContractError("voice_linux_matrix_base_manifest_invalid")
        image_id = str(item["built_image_id"]).removeprefix("sha256:")
        if SHA256_RE.fullmatch(image_id) is None:
            raise ContractError("voice_linux_matrix_image_invalid")
        image_ids.add(image_id)
        runtime = item["runtime_receipt"]
        validate_linux_runtime_receipt(runtime, lock=lock)
        runtime_time = _canonical_timestamp(runtime["certified_at"], field="runtime_certified_at")
        if (
            runtime["architecture"] != platform_name.split("/", 1)[1]
            or item["runtime_receipt_sha256"] != digest(runtime)
            or item["container_controls"] != lock["runtime_controls"]
            or runtime_time > matrix_time
            or matrix_time - runtime_time > dt.timedelta(hours=6)
        ):
            raise ContractError("voice_linux_matrix_runtime_unbound")
    if len(image_ids) != len(platforms):
        raise ContractError("voice_linux_matrix_images_not_distinct")


def write_linux_matrix_receipt(
    path: Path,
    receipt: dict[str, Any],
    *,
    lock: Mapping[str, Any],
    lock_sha256: str,
) -> Path:
    validate_linux_matrix_receipt(receipt, lock=lock, lock_sha256=lock_sha256)
    expanded = path.expanduser()
    if not expanded.is_absolute():
        raise ContractError("voice_linux_receipt_path_not_absolute")
    candidate = Path(os.path.abspath(str(expanded)))
    try:
        parent = os.lstat(candidate.parent)
    except OSError as exc:
        raise ContractError("voice_linux_receipt_parent_unreadable") from exc
    if (
        candidate.exists()
        or candidate.is_symlink()
        or not stat.S_ISDIR(parent.st_mode)
        or stat.S_ISLNK(parent.st_mode)
        or parent.st_uid != os.getuid()
        or stat.S_IMODE(parent.st_mode) & 0o077
    ):
        raise ContractError("voice_linux_receipt_parent_not_owner_only")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(canonical_bytes(receipt))
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(candidate, 0o600)
    except OSError as exc:
        raise ContractError("voice_linux_receipt_write_failed") from exc
    return candidate


__all__ = [
    "collect_linux_runtime_receipt",
    "load_linux_certification_lock",
    "parse_canonical_linux_json",
    "service_tree_manifest",
    "service_tree_sha256",
    "validate_linux_matrix_receipt",
    "validate_linux_runtime_receipt",
    "write_linux_matrix_receipt",
]
