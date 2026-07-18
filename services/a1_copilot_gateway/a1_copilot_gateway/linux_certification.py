"""Value-free native-Linux certification for the A1 Copilot gateway."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import platform
import re
import stat
import struct
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .audit import NullAuditSink
from .canonical import canonical_json, digest
from .errors import ContractError
from .policy import RuntimePolicy
from .providers import UnavailableArmsoftProvider, UnavailableLegalProvider
from .service import CopilotService

MAX_JSON_BYTES = 128 * 1024
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
RUNTIME_KEYS = frozenset(
    {
        "architecture",
        "armsoft_provider_configured",
        "certified_at",
        "effective_gid",
        "effective_uid",
        "external_channels_enabled",
        "gateway_version",
        "legal_provider_configured",
        "model_off_self_test",
        "model_required",
        "model_used",
        "network_operation_attempted",
        "platform",
        "private_data_emitted",
        "production_enabled",
        "provider_operation_attempted",
        "provider_tuple_signed",
        "python_implementation",
        "python_version",
        "schema_version",
        "service_tree_sha256",
        "status",
    }
)
MATRIX_KEYS = frozenset(
    {
        "base_image",
        "base_image_index_sha256",
        "certification_version",
        "certified_at",
        "lock_sha256",
        "model_operation_attempted",
        "network_operation_attempted",
        "platforms",
        "private_data_emitted",
        "production_enabled",
        "provider_operation_attempted",
        "provider_tuple_signed",
        "schema_version",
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


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("Copilot Linux JSON contains a duplicate key")
        result[key] = value
    return result


def _canonical_timestamp(value: Any, *, field: str) -> dt.datetime:
    if not isinstance(value, str):
        raise ContractError(f"Copilot Linux {field} is invalid")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractError(f"Copilot Linux {field} is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ContractError(f"Copilot Linux {field} lacks a timezone")
    normalized = parsed.astimezone(dt.timezone.utc).replace(microsecond=0)
    if value != normalized.isoformat().replace("+00:00", "Z"):
        raise ContractError(f"Copilot Linux {field} is not canonical UTC")
    return normalized


def parse_canonical_linux_json(raw: str | bytes, *, label: str) -> dict[str, Any]:
    payload = raw.encode("utf-8") if isinstance(raw, str) else raw
    if not isinstance(payload, bytes) or not 0 < len(payload) <= MAX_JSON_BYTES:
        raise ContractError(f"Copilot Linux {label} size is invalid")
    try:
        parsed = json.loads(payload.decode("utf-8"), object_pairs_hook=_strict_object)
    except ContractError:
        raise
    except (UnicodeError, ValueError, json.JSONDecodeError) as exc:
        raise ContractError(f"Copilot Linux {label} is invalid JSON") from exc
    if not isinstance(parsed, dict) or payload != canonical_json(parsed):
        raise ContractError(f"Copilot Linux {label} is not canonical JSON")
    return parsed


def _runtime_paths(root: Path) -> list[Path]:
    return [
        root / "VERSION",
        root / "requirements.txt",
        root / "bin/a1-copilot-gateway",
        *sorted((root / "a1_copilot_gateway").glob("*.py")),
    ]


def service_tree_manifest(root: Path) -> list[dict[str, Any]]:
    try:
        root_info = os.lstat(root)
    except OSError as exc:
        raise ContractError("Copilot service root cannot be inspected") from exc
    if not root.is_absolute() or stat.S_ISLNK(root_info.st_mode) or not stat.S_ISDIR(root_info.st_mode):
        raise ContractError("Copilot service root is unsafe")
    manifest: list[dict[str, Any]] = []
    paths = _runtime_paths(root)
    if len(paths) < 8 or len(paths) != len(set(paths)):
        raise ContractError("Copilot service tree is incomplete")
    for path in paths:
        try:
            info = os.lstat(path)
            payload = path.read_bytes()
        except OSError as exc:
            raise ContractError(f"Copilot runtime file cannot be inspected: {path.name}") from exc
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or len(payload) > 2 * 1024 * 1024:
            raise ContractError(f"Copilot runtime file is unsafe: {path.name}")
        relative = path.relative_to(root).as_posix()
        mode = stat.S_IMODE(info.st_mode)
        if relative == "bin/a1-copilot-gateway":
            if mode != 0o755:
                raise ContractError("Copilot launcher mode is invalid")
        elif mode & 0o022:
            raise ContractError(f"Copilot runtime file is writable outside its owner: {relative}")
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
        payload = json.loads(raw, object_pairs_hook=_strict_object)
    except ContractError:
        raise
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
        raise ContractError("Copilot Linux certification lock cannot be loaded") from exc
    actual = hashlib.sha256(raw).hexdigest()
    if filename != lock_path.name or expected != actual or not SHA256_RE.fullmatch(expected):
        raise ContractError("Copilot Linux certification lock checksum differs")
    expected_keys = {
        "base_image",
        "base_image_index_sha256",
        "certification_version",
        "deployment",
        "expected_platforms",
        "gateway_version",
        "harness",
        "nonroot_user",
        "platform_manifests",
        "platform_variants",
        "production_enabled",
        "provider_tuple_signed",
        "python_version",
        "runtime_controls",
        "schema_version",
        "service_tree_sha256",
    }
    if not isinstance(payload, dict) or set(payload) != expected_keys:
        raise ContractError("Copilot Linux certification lock shape is invalid")
    nested = ("deployment", "harness", "platform_manifests", "platform_variants", "runtime_controls")
    if any(not isinstance(payload[field], dict) for field in nested) or not isinstance(
        payload["expected_platforms"], list
    ):
        raise ContractError("Copilot Linux certification lock nested shape is invalid")
    if set(payload["harness"]) != {"dockerfile_sha256", "dockerignore_sha256", "runner_sha256"} or set(
        payload["deployment"]
    ) != {"environment_sha256", "systemd_unit_sha256"}:
        raise ContractError("Copilot Linux certification support-file identity is invalid")
    if any(
        not isinstance(value, str) or not SHA256_RE.fullmatch(value)
        for group in (payload["harness"], payload["deployment"])
        for value in group.values()
    ):
        raise ContractError("Copilot Linux certification support-file digest is invalid")
    expected_controls = {
        "cap_drop": "ALL",
        "memory_bytes": 268435456,
        "nano_cpus": 1000000000,
        "network_mode": "none",
        "no_new_privileges": True,
        "pids_limit": 64,
        "read_only_rootfs": True,
        "tmpfs": "/tmp:rw,noexec,nosuid,nodev,size=16777216",
        "user": "10001:10001",
    }
    expected_base = (
        "python:3.12.11-slim-bookworm@sha256:"
        "519591d6871b7bc437060736b9f7456b8731f1499a57e22e6c285135ae657bf7"
    )
    try:
        version = (service_root / "VERSION").read_text(encoding="ascii").strip()
    except OSError as exc:
        raise ContractError("Copilot gateway version cannot be read") from exc
    if (
        type(payload["schema_version"]) is not int
        or payload["schema_version"] != 1
        or payload["certification_version"] != "0.1.0"
        or payload["gateway_version"] != version
        or payload["python_version"] != "3.12.11"
        or payload["base_image"] != expected_base
        or payload["base_image_index_sha256"] != expected_base.rsplit(":", 1)[1]
        or payload["expected_platforms"] != ["linux/amd64", "linux/arm64"]
        or payload["platform_variants"] != {"linux/amd64": "", "linux/arm64": "v8"}
        or payload["platform_manifests"]
        != {
            "linux/amd64": "c00fc7b44d844b6da22861ec24af43968a5200eac4ec607b4725d585165d6b49",
            "linux/arm64": "9bb659dc6d5218917236f3711e866a5634bb4c2f208de9d4533aa4863f57c1d3",
        }
        or payload["nonroot_user"] != "10001:10001"
        or payload["runtime_controls"] != expected_controls
        or payload["provider_tuple_signed"] is not False
        or payload["production_enabled"] is not False
        or payload["service_tree_sha256"] != service_tree_sha256(service_root)
    ):
        raise ContractError("Copilot Linux certification lock identity is invalid")
    return payload, actual


def _model_off_self_test() -> bool:
    policy = RuntimePolicy(
        allowed_company_ids=frozenset({1}),
        allowed_user_ids=frozenset({1}),
        owner_user_ids=frozenset({1}),
        peer_uids=frozenset({10001}),
    )
    service = CopilotService(
        policy=policy,
        legal=UnavailableLegalProvider(),
        armsoft=UnavailableArmsoftProvider(),
        audit=NullAuditSink(),
    )
    result = service.handle(
        request_id="linux-certification",
        actor_id=1,
        company_id=1,
        role="owner",
        channel="odoo",
        capability="copilot.status",
        payload={},
        peer_uid=10001,
    )
    data = result["data"]
    return bool(
        result["model_used"] is False
        and data["model_required"] is False
        and data["legal_available"] is False
        and data["armsoft_available"] is False
        and not data["external_channels"]
    )


def _architecture() -> str:
    machine = platform.machine().lower()
    aliases = {"aarch64": "arm64", "x86_64": "amd64"}
    return aliases.get(machine, machine)


def collect_linux_runtime_receipt(*, service_root: Path, lock: Mapping[str, Any]) -> dict[str, Any]:
    architecture = _architecture()
    certified_at = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    receipt = {
        "architecture": architecture,
        "armsoft_provider_configured": False,
        "certified_at": certified_at,
        "effective_gid": os.getegid(),
        "effective_uid": os.geteuid(),
        "external_channels_enabled": False,
        "gateway_version": lock["gateway_version"],
        "legal_provider_configured": False,
        "model_off_self_test": _model_off_self_test(),
        "model_required": False,
        "model_used": False,
        "network_operation_attempted": False,
        "platform": "linux",
        "private_data_emitted": False,
        "production_enabled": False,
        "provider_operation_attempted": False,
        "provider_tuple_signed": False,
        "python_implementation": platform.python_implementation(),
        "python_version": platform.python_version(),
        "schema_version": 1,
        "service_tree_sha256": service_tree_sha256(service_root),
        "status": "PASS_MODEL_OFF_NATIVE_LINUX_RUNTIME",
    }
    validate_linux_runtime_receipt(receipt, lock=lock)
    return receipt


def validate_linux_runtime_receipt(receipt: Mapping[str, Any], *, lock: Mapping[str, Any]) -> None:
    if not isinstance(receipt, dict) or set(receipt) != RUNTIME_KEYS:
        raise ContractError("Copilot Linux runtime receipt shape is invalid")
    _canonical_timestamp(receipt["certified_at"], field="runtime certified_at")
    architecture = receipt["architecture"]
    if (
        receipt["status"] != "PASS_MODEL_OFF_NATIVE_LINUX_RUNTIME"
        or receipt["schema_version"] != 1
        or receipt["platform"] != "linux"
        or architecture not in {"amd64", "arm64"}
        or f"linux/{architecture}" not in lock["expected_platforms"]
        or receipt["python_implementation"] != "CPython"
        or receipt["python_version"] != lock["python_version"]
        or receipt["gateway_version"] != lock["gateway_version"]
        or receipt["service_tree_sha256"] != lock["service_tree_sha256"]
        or receipt["effective_uid"] != 10001
        or receipt["effective_gid"] != 10001
        or receipt["model_off_self_test"] is not True
    ):
        raise ContractError("Copilot Linux runtime receipt identity is invalid")
    for field in (
        "armsoft_provider_configured",
        "external_channels_enabled",
        "legal_provider_configured",
        "model_required",
        "model_used",
        "network_operation_attempted",
        "private_data_emitted",
        "production_enabled",
        "provider_operation_attempted",
        "provider_tuple_signed",
    ):
        if receipt[field] is not False:
            raise ContractError("Copilot Linux runtime receipt overclaims provider or production evidence")


def validate_linux_matrix_receipt(
    receipt: Mapping[str, Any],
    *,
    lock: Mapping[str, Any],
    lock_sha256: str,
) -> None:
    if not isinstance(receipt, dict) or set(receipt) != MATRIX_KEYS:
        raise ContractError("Copilot Linux matrix receipt shape is invalid")
    matrix_time = _canonical_timestamp(receipt["certified_at"], field="matrix certified_at")
    if (
        receipt["status"] != "PASS_MODEL_OFF_NATIVE_LINUX_MATRIX"
        or receipt["schema_version"] != 1
        or receipt["certification_version"] != lock["certification_version"]
        or receipt["base_image"] != lock["base_image"]
        or receipt["base_image_index_sha256"] != lock["base_image_index_sha256"]
        or receipt["lock_sha256"] != lock_sha256
        or receipt["service_tree_sha256"] != lock["service_tree_sha256"]
    ):
        raise ContractError("Copilot Linux matrix receipt identity is invalid")
    for field in (
        "model_operation_attempted",
        "network_operation_attempted",
        "private_data_emitted",
        "production_enabled",
        "provider_operation_attempted",
        "provider_tuple_signed",
    ):
        if receipt[field] is not False:
            raise ContractError("Copilot Linux matrix receipt overclaims provider or production evidence")
    platforms = receipt["platforms"]
    if (
        not isinstance(platforms, list)
        or any(not isinstance(item, dict) for item in platforms)
        or [item.get("platform") for item in platforms] != lock["expected_platforms"]
    ):
        raise ContractError("Copilot Linux matrix platform coverage is incomplete")
    image_ids: set[str] = set()
    for item in platforms:
        if set(item) != PLATFORM_KEYS:
            raise ContractError("Copilot Linux matrix platform shape is invalid")
        platform_name = item["platform"]
        if item["base_manifest_sha256"] != lock["platform_manifests"][platform_name]:
            raise ContractError("Copilot Linux base platform manifest differs")
        image_id = str(item["built_image_id"]).removeprefix("sha256:")
        if not SHA256_RE.fullmatch(image_id):
            raise ContractError("Copilot Linux built image identity is invalid")
        image_ids.add(image_id)
        runtime = item["runtime_receipt"]
        validate_linux_runtime_receipt(runtime, lock=lock)
        runtime_time = _canonical_timestamp(runtime["certified_at"], field="runtime certified_at")
        if (
            runtime["architecture"] != platform_name.split("/", 1)[1]
            or item["runtime_receipt_sha256"] != digest(runtime)
            or item["container_controls"] != lock["runtime_controls"]
            or runtime_time > matrix_time
            or matrix_time - runtime_time > dt.timedelta(hours=6)
        ):
            raise ContractError("Copilot Linux runtime is not bound to its container platform")
    if len(image_ids) != len(platforms):
        raise ContractError("Copilot Linux platform images must have distinct identities")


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
        raise ContractError("Copilot Linux matrix receipt path must be absolute")
    candidate = Path(os.path.abspath(str(expanded)))
    try:
        parent = os.lstat(candidate.parent)
    except OSError as exc:
        raise ContractError("Copilot Linux receipt parent cannot be inspected") from exc
    if (
        candidate.exists()
        or candidate.is_symlink()
        or not stat.S_ISDIR(parent.st_mode)
        or stat.S_ISLNK(parent.st_mode)
        or parent.st_uid != os.getuid()
        or stat.S_IMODE(parent.st_mode) & 0o077
    ):
        raise ContractError("Copilot Linux receipt requires a new file in an owner-only directory")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(canonical_json(receipt))
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(candidate, 0o600)
    except OSError as exc:
        raise ContractError("Copilot Linux matrix receipt cannot be written") from exc
    return candidate


def pointer_bits() -> int:
    return struct.calcsize("P") * 8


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
