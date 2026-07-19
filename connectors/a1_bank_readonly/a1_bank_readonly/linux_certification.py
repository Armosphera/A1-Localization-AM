"""Provider-off native-Linux certification for the read-only bank connector."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.metadata
import json
import os
import platform
import re
import stat
import struct
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .client import UrllibGetTransport
from .errors import BankContractError
from .onboarding import canonical_json

MAX_JSON_BYTES = 128 * 1024
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
RUNTIME_KEYS = frozenset(
    {
        "architecture",
        "certified_at",
        "cffi_version",
        "connector_tree_sha256",
        "connector_version",
        "credential_material_loaded",
        "cryptography_version",
        "ed25519_self_test",
        "effective_gid",
        "effective_uid",
        "get_only_transport_packaged",
        "network_operation_attempted",
        "platform",
        "pointer_bits",
        "private_data_emitted",
        "production_enabled",
        "provider_operation_attempted",
        "provider_tuple_signed",
        "pycparser_version",
        "python_implementation",
        "python_version",
        "schema_version",
        "source_write_capability_present",
        "status",
    }
)
MATRIX_KEYS = frozenset(
    {
        "base_image",
        "base_image_index_sha256",
        "certification_version",
        "certified_at",
        "connector_tree_sha256",
        "credential_material_loaded",
        "lock_sha256",
        "network_operation_attempted",
        "platforms",
        "private_data_emitted",
        "production_enabled",
        "provider_operation_attempted",
        "provider_tuple_signed",
        "schema_version",
        "source_write_capability_present",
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
            raise BankContractError("bank Linux certification JSON contains a duplicate key")
        result[key] = value
    return result


def _digest(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def _canonical_timestamp(value: Any, *, field: str) -> dt.datetime:
    if not isinstance(value, str):
        raise BankContractError(f"bank Linux {field} is invalid")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise BankContractError(f"bank Linux {field} is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise BankContractError(f"bank Linux {field} lacks a timezone")
    normalized = parsed.astimezone(dt.timezone.utc).replace(microsecond=0)
    if value != normalized.isoformat().replace("+00:00", "Z"):
        raise BankContractError(f"bank Linux {field} is not canonical UTC")
    return normalized


def parse_canonical_linux_json(raw: str | bytes, *, label: str) -> dict[str, Any]:
    payload = raw.encode("utf-8") if isinstance(raw, str) else raw
    if not isinstance(payload, bytes) or not 0 < len(payload) <= MAX_JSON_BYTES:
        raise BankContractError(f"bank Linux {label} size is invalid")
    try:
        text = payload.decode("utf-8")
        parsed = json.loads(text, object_pairs_hook=_strict_object)
    except BankContractError:
        raise
    except (UnicodeError, ValueError, json.JSONDecodeError) as exc:
        raise BankContractError(f"bank Linux {label} is invalid JSON") from exc
    if not isinstance(parsed, dict) or text != canonical_json(parsed) + "\n":
        raise BankContractError(f"bank Linux {label} is not canonical JSON")
    return parsed


def connector_tree_manifest(root: Path) -> list[dict[str, Any]]:
    expanded = root.expanduser()
    if not expanded.is_absolute() or expanded.is_symlink():
        raise BankContractError("bank connector root is unsafe")
    package = expanded / "a1_bank_readonly"
    if package.is_symlink() or not package.is_dir():
        raise BankContractError("bank connector package is incomplete or symbolic")
    candidates = [
        expanded / "VERSION",
        expanded / "requirements.txt",
        *sorted(package.glob("*.py")),
    ]
    if len(candidates) < 10 or len(candidates) != len(set(candidates)):
        raise BankContractError("bank connector tree is incomplete")
    result: list[dict[str, Any]] = []
    for path in candidates:
        try:
            info = os.lstat(path)
            raw = path.read_bytes()
        except OSError as exc:
            raise BankContractError(f"bank connector file cannot be inspected: {path.name}") from exc
        mode = stat.S_IMODE(info.st_mode)
        if (
            stat.S_ISLNK(info.st_mode)
            or not stat.S_ISREG(info.st_mode)
            or mode & 0o022
            or len(raw) > 2 * 1024 * 1024
        ):
            raise BankContractError(f"bank connector file is unsafe: {path.name}")
        result.append(
            {
                "mode": f"{mode:04o}",
                "path": path.relative_to(expanded).as_posix(),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "size": len(raw),
            }
        )
    return sorted(result, key=lambda item: item["path"])


def connector_tree_sha256(root: Path) -> str:
    return _digest(connector_tree_manifest(root))


def load_linux_certification_lock(
    lock_path: Path,
    digest_path: Path,
    *,
    connector_root: Path,
) -> tuple[dict[str, Any], str]:
    try:
        raw = lock_path.read_bytes()
        expected, filename = digest_path.read_text(encoding="ascii").strip().split("  ", 1)
        payload = json.loads(raw, object_pairs_hook=_strict_object)
    except BankContractError:
        raise
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
        raise BankContractError("bank Linux certification lock cannot be loaded") from exc
    actual = hashlib.sha256(raw).hexdigest()
    if filename != lock_path.name or expected != actual or not SHA256_RE.fullmatch(expected):
        raise BankContractError("bank Linux certification lock checksum differs")
    expected_keys = {
        "base_image",
        "base_image_index_sha256",
        "certification_version",
        "connector_tree_sha256",
        "connector_version",
        "expected_platforms",
        "harness",
        "nonroot_user",
        "platform_manifests",
        "platform_variants",
        "production_enabled",
        "provider_tuple_signed",
        "python_packages",
        "python_version",
        "runtime_controls",
        "schema_version",
    }
    if not isinstance(payload, dict) or set(payload) != expected_keys:
        raise BankContractError("bank Linux certification lock shape is invalid")
    nested = ("harness", "platform_manifests", "platform_variants", "python_packages", "runtime_controls")
    if any(not isinstance(payload[field], dict) for field in nested) or not isinstance(
        payload["expected_platforms"], list
    ):
        raise BankContractError("bank Linux certification lock nested shape is invalid")
    if set(payload["harness"]) != {
        "dockerfile_sha256",
        "dockerignore_sha256",
        "requirements_sha256",
        "runner_sha256",
    } or any(not isinstance(value, str) or not SHA256_RE.fullmatch(value) for value in payload["harness"].values()):
        raise BankContractError("bank Linux certification harness identity is invalid")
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
        version = (connector_root / "VERSION").read_text(encoding="ascii").strip()
    except OSError as exc:
        raise BankContractError("bank connector version cannot be read") from exc
    if (
        type(payload["schema_version"]) is not int
        or payload["schema_version"] != 1
        or payload["certification_version"] != "0.1.0"
        or payload["connector_version"] != version
        or payload["python_version"] != "3.12.11"
        or payload["python_packages"]
        != {"cffi": "2.1.0", "cryptography": "49.0.0", "pycparser": "3.0"}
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
        or payload["connector_tree_sha256"] != connector_tree_sha256(connector_root)
    ):
        raise BankContractError("bank Linux certification lock identity is invalid")
    return payload, actual


def _package_version(name: str) -> str:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError as exc:
        raise BankContractError(f"bank Linux runtime package is missing: {name}") from exc


def _architecture() -> str:
    machine = platform.machine().casefold()
    aliases = {"aarch64": "arm64", "arm64": "arm64", "x86_64": "amd64", "amd64": "amd64"}
    if machine not in aliases:
        raise BankContractError("bank Linux architecture is outside the certified matrix")
    return aliases[machine]


def _get_only_transport_self_test() -> bool:
    transport = UrllibGetTransport()
    write_names = ("post", "put", "patch", "delete", "transfer", "pay")
    return callable(getattr(transport, "get", None)) and not any(
        callable(getattr(transport, name, None)) for name in write_names
    )


def collect_linux_runtime_receipt(
    *,
    connector_root: Path,
    lock: Mapping[str, Any],
    certified_at: dt.datetime | None = None,
) -> dict[str, Any]:
    if platform.system() != "Linux" or os.name != "posix":
        raise BankContractError("bank native runtime certification requires Linux")
    architecture = _architecture()
    if f"linux/{architecture}" not in lock["expected_platforms"]:
        raise BankContractError("bank Linux runtime architecture is not locked")
    private_key = Ed25519PrivateKey.generate()
    challenge = b"a1-bank-provider-off-linux-certification-v1"
    signature = private_key.sign(challenge)
    try:
        private_key.public_key().verify(signature, challenge)
    except InvalidSignature as exc:
        raise BankContractError("bank Linux Ed25519 self-test failed") from exc
    current = certified_at or dt.datetime.now(dt.timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise BankContractError("bank Linux certification timestamp lacks a timezone")
    current_text = current.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    receipt = {
        "architecture": architecture,
        "certified_at": current_text,
        "cffi_version": _package_version("cffi"),
        "connector_tree_sha256": connector_tree_sha256(connector_root),
        "connector_version": (connector_root / "VERSION").read_text(encoding="ascii").strip(),
        "credential_material_loaded": False,
        "cryptography_version": _package_version("cryptography"),
        "ed25519_self_test": True,
        "effective_gid": os.getegid(),
        "effective_uid": os.geteuid(),
        "get_only_transport_packaged": _get_only_transport_self_test(),
        "network_operation_attempted": False,
        "platform": "linux",
        "pointer_bits": struct.calcsize("P") * 8,
        "private_data_emitted": False,
        "production_enabled": False,
        "provider_operation_attempted": False,
        "provider_tuple_signed": False,
        "pycparser_version": _package_version("pycparser"),
        "python_implementation": platform.python_implementation(),
        "python_version": platform.python_version(),
        "schema_version": 1,
        "source_write_capability_present": False,
        "status": "PASS_PROVIDER_OFF_NATIVE_LINUX_RUNTIME",
    }
    validate_linux_runtime_receipt(receipt, lock=lock)
    return receipt


def validate_linux_runtime_receipt(receipt: Mapping[str, Any], *, lock: Mapping[str, Any]) -> None:
    if not isinstance(receipt, dict) or set(receipt) != RUNTIME_KEYS:
        raise BankContractError("bank Linux runtime receipt shape is invalid")
    _canonical_timestamp(receipt["certified_at"], field="runtime certified_at")
    architecture = receipt["architecture"]
    if (
        type(receipt["schema_version"]) is not int
        or receipt["schema_version"] != 1
        or receipt["status"] != "PASS_PROVIDER_OFF_NATIVE_LINUX_RUNTIME"
        or receipt["platform"] != "linux"
        or architecture not in {"amd64", "arm64"}
        or f"linux/{architecture}" not in lock["expected_platforms"]
        or receipt["pointer_bits"] != 64
        or receipt["python_implementation"] != "CPython"
        or receipt["python_version"] != lock["python_version"]
        or receipt["connector_version"] != lock["connector_version"]
        or receipt["connector_tree_sha256"] != lock["connector_tree_sha256"]
        or receipt["cffi_version"] != lock["python_packages"]["cffi"]
        or receipt["cryptography_version"] != lock["python_packages"]["cryptography"]
        or receipt["pycparser_version"] != lock["python_packages"]["pycparser"]
        or receipt["effective_uid"] != 10001
        or receipt["effective_gid"] != 10001
        or receipt["ed25519_self_test"] is not True
        or receipt["get_only_transport_packaged"] is not True
    ):
        raise BankContractError("bank Linux runtime receipt identity is invalid")
    for field in (
        "credential_material_loaded",
        "network_operation_attempted",
        "private_data_emitted",
        "production_enabled",
        "provider_operation_attempted",
        "provider_tuple_signed",
        "source_write_capability_present",
    ):
        if receipt[field] is not False:
            raise BankContractError("bank Linux runtime receipt overclaims provider or production evidence")


def validate_linux_matrix_receipt(
    receipt: Mapping[str, Any],
    *,
    lock: Mapping[str, Any],
    lock_sha256: str,
) -> None:
    if not isinstance(receipt, dict) or set(receipt) != MATRIX_KEYS:
        raise BankContractError("bank Linux matrix receipt shape is invalid")
    matrix_time = _canonical_timestamp(receipt["certified_at"], field="matrix certified_at")
    if (
        type(receipt["schema_version"]) is not int
        or receipt["schema_version"] != 1
        or receipt["status"] != "PASS_PROVIDER_OFF_NATIVE_LINUX_MATRIX"
        or receipt["certification_version"] != lock["certification_version"]
        or receipt["base_image"] != lock["base_image"]
        or receipt["base_image_index_sha256"] != lock["base_image_index_sha256"]
        or receipt["lock_sha256"] != lock_sha256
        or receipt["connector_tree_sha256"] != lock["connector_tree_sha256"]
    ):
        raise BankContractError("bank Linux matrix receipt identity is invalid")
    for field in (
        "credential_material_loaded",
        "network_operation_attempted",
        "private_data_emitted",
        "production_enabled",
        "provider_operation_attempted",
        "provider_tuple_signed",
        "source_write_capability_present",
    ):
        if receipt[field] is not False:
            raise BankContractError("bank Linux matrix receipt overclaims provider or production evidence")
    platforms = receipt["platforms"]
    if (
        not isinstance(platforms, list)
        or any(not isinstance(item, dict) for item in platforms)
        or [item.get("platform") for item in platforms] != lock["expected_platforms"]
    ):
        raise BankContractError("bank Linux matrix platform coverage is incomplete")
    image_ids: set[str] = set()
    for item in platforms:
        if set(item) != PLATFORM_KEYS:
            raise BankContractError("bank Linux matrix platform shape is invalid")
        platform_name = item["platform"]
        if item["base_manifest_sha256"] != lock["platform_manifests"][platform_name]:
            raise BankContractError("bank Linux base platform manifest differs")
        image_id = str(item["built_image_id"])
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", image_id):
            raise BankContractError("bank Linux built image identity is invalid")
        image_ids.add(image_id)
        runtime = item["runtime_receipt"]
        validate_linux_runtime_receipt(runtime, lock=lock)
        runtime_time = _canonical_timestamp(runtime["certified_at"], field="runtime certified_at")
        if (
            runtime["architecture"] != platform_name.split("/", 1)[1]
            or item["runtime_receipt_sha256"] != _digest(runtime)
            or item["container_controls"] != lock["runtime_controls"]
            or runtime_time > matrix_time
            or matrix_time - runtime_time > dt.timedelta(hours=6)
        ):
            raise BankContractError("bank Linux runtime is not bound to its container platform")
    if len(image_ids) != len(platforms):
        raise BankContractError("bank Linux platform images must have distinct identities")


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
        raise BankContractError("bank Linux matrix receipt path must be absolute")
    candidate = Path(os.path.abspath(str(expanded)))
    try:
        parent = os.lstat(candidate.parent)
    except OSError as exc:
        raise BankContractError("bank Linux receipt parent cannot be inspected") from exc
    if (
        candidate.exists()
        or candidate.is_symlink()
        or not stat.S_ISDIR(parent.st_mode)
        or stat.S_ISLNK(parent.st_mode)
        or parent.st_uid != os.getuid()
        or stat.S_IMODE(parent.st_mode) & 0o077
    ):
        raise BankContractError("bank Linux receipt requires a new file in an owner-only directory")
    payload = (canonical_json(receipt) + "\n").encode("utf-8")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(candidate, 0o600)
    except OSError as exc:
        raise BankContractError("bank Linux matrix receipt cannot be written") from exc
    return candidate


def _runtime_main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emit-runtime-receipt", action="store_true", required=True)
    parser.add_argument("--connector-root", type=Path, default=Path("/opt/a1/connector"))
    parser.add_argument("--lock", type=Path, default=Path("/opt/a1/linux-cert/lock.json"))
    parser.add_argument("--lock-digest", type=Path, default=Path("/opt/a1/linux-cert/lock.sha256"))
    arguments = parser.parse_args(argv)
    lock, _lock_sha256 = load_linux_certification_lock(
        arguments.lock,
        arguments.lock_digest,
        connector_root=arguments.connector_root,
    )
    receipt = collect_linux_runtime_receipt(connector_root=arguments.connector_root, lock=lock)
    print(canonical_json(receipt))
    return 0


if __name__ == "__main__":
    raise SystemExit(_runtime_main())


__all__ = [
    "collect_linux_runtime_receipt",
    "connector_tree_manifest",
    "connector_tree_sha256",
    "load_linux_certification_lock",
    "parse_canonical_linux_json",
    "validate_linux_matrix_receipt",
    "validate_linux_runtime_receipt",
    "write_linux_matrix_receipt",
]
