"""Value-free native-Linux runtime and container-matrix certification."""

from __future__ import annotations

import argparse
import ctypes
import datetime as dt
import hashlib
import importlib.metadata
import json
import os
import platform
import re
import stat
import struct
import subprocess
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .canonical import canonical_json, digest
from .contract import MirrorContract
from .errors import ContractError
from .version import LINUX_CERTIFICATION_VERSION, __version__

SHA256_RE = re.compile(r"(?:sha256:)?[0-9a-f]{64}\Z")
MAX_JSON_BYTES = 128 * 1024
RUNTIME_KEYS = frozenset(
    {
        "architecture",
        "certified_at",
        "connector_tree_sha256",
        "connector_version",
        "cffi_version",
        "contract_sha256",
        "cryptography_version",
        "customer_profile_bound",
        "ed25519_self_test",
        "effective_gid",
        "effective_uid",
        "expected_odbc_driver",
        "libodbc_loaded",
        "network_operation_attempted",
        "odbc_driver_names",
        "platform",
        "pointer_bits",
        "private_data_emitted",
        "production_customer_certified",
        "pyodbc_version",
        "pycparser_version",
        "python_implementation",
        "python_version",
        "schema_version",
        "source_connection_attempted",
        "status",
        "tdsodbc_package_version",
        "unixodbc_package_version",
    }
)
MATRIX_KEYS = frozenset(
    {
        "base_image",
        "base_image_index_sha256",
        "certification_version",
        "certified_at",
        "connector_tree_sha256",
        "live_sql_connection_tested",
        "lock_sha256",
        "microsoft_odbc_driver_certified",
        "platforms",
        "private_data_emitted",
        "production_customer_certified",
        "schema_version",
        "source_connection_attempted",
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
            raise ContractError("Armsoft Linux certification JSON contains a duplicate key")
        result[key] = value
    return result


def _canonical_timestamp(value: str, *, field: str) -> dt.datetime:
    if not isinstance(value, str):
        raise ContractError(f"Armsoft Linux {field} is invalid")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractError(f"Armsoft Linux {field} is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ContractError(f"Armsoft Linux {field} lacks a timezone")
    normalized = parsed.astimezone(dt.timezone.utc).replace(microsecond=0)
    if value != normalized.isoformat().replace("+00:00", "Z"):
        raise ContractError(f"Armsoft Linux {field} is not canonical UTC")
    return normalized


def parse_canonical_linux_json(raw: str | bytes, *, label: str) -> dict[str, Any]:
    if isinstance(raw, str):
        payload = raw.encode("utf-8")
    elif isinstance(raw, bytes):
        payload = raw
    else:
        raise ContractError(f"Armsoft Linux {label} is not JSON text")
    if not 0 < len(payload) <= MAX_JSON_BYTES:
        raise ContractError(f"Armsoft Linux {label} size is invalid")
    try:
        text = payload.decode("utf-8")
        parsed = json.loads(text, object_pairs_hook=_strict_object)
    except ContractError:
        raise
    except (UnicodeError, ValueError, json.JSONDecodeError) as exc:
        raise ContractError(f"Armsoft Linux {label} is invalid JSON") from exc
    if not isinstance(parsed, dict) or text != canonical_json(parsed) + "\n":
        raise ContractError(f"Armsoft Linux {label} is not canonical JSON")
    return parsed


def load_linux_certification_lock(lock_path: Path, digest_path: Path) -> tuple[dict[str, Any], str]:
    try:
        raw = lock_path.read_bytes()
        expected, filename = digest_path.read_text(encoding="ascii").strip().split("  ", 1)
        payload = json.loads(raw, object_pairs_hook=_strict_object)
    except ContractError:
        raise
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
        raise ContractError("Armsoft Linux certification lock cannot be loaded") from exc
    actual = hashlib.sha256(raw).hexdigest()
    if filename != lock_path.name or expected != actual or not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ContractError("Armsoft Linux certification lock checksum differs")
    expected_keys = {
        "base_image",
        "base_image_index_sha256",
        "certification_version",
        "connector_version",
        "contract_sha256",
        "expected_odbc_driver",
        "expected_platforms",
        "harness",
        "linux_packages",
        "nonroot_user",
        "platform_manifests",
        "platform_variants",
        "python_packages",
        "python_version",
        "runtime_controls",
        "schema_version",
    }
    if not isinstance(payload, dict) or set(payload) != expected_keys:
        raise ContractError("Armsoft Linux certification lock shape is invalid")
    expected_runtime_controls = {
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
    nested_shapes_valid = (
        isinstance(payload["python_packages"], dict)
        and isinstance(payload["linux_packages"], dict)
        and isinstance(payload["harness"], dict)
        and isinstance(payload["platform_manifests"], dict)
        and isinstance(payload["platform_variants"], dict)
        and isinstance(payload["runtime_controls"], dict)
        and isinstance(payload["expected_platforms"], list)
        and all(isinstance(value, str) for value in payload["expected_platforms"])
    )
    if not nested_shapes_valid:
        raise ContractError("Armsoft Linux certification lock nested shape is invalid")
    if set(payload["harness"]) != {
        "dockerfile_sha256",
        "dockerignore_sha256",
        "requirements_sha256",
        "runner_sha256",
    } or any(
        not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value)
        for value in payload["harness"].values()
    ):
        raise ContractError("Armsoft Linux certification harness identity is invalid")
    if (
        type(payload["schema_version"]) is not int
        or payload["schema_version"] != 1
        or payload["certification_version"] != LINUX_CERTIFICATION_VERSION
        or payload["connector_version"] != __version__
        or payload["contract_sha256"] != MirrorContract.load().digest
        or payload["python_version"] != "3.12.11"
        or payload["python_packages"]
        != {"cffi": "2.1.0", "cryptography": "49.0.0", "pycparser": "3.0", "pyodbc": "5.3.0"}
        or payload["linux_packages"]
        != {"tdsodbc": "1.3.17+ds-2", "unixodbc": "2.3.11-2+deb12u1"}
        or payload["expected_odbc_driver"] != "FreeTDS"
        or payload["nonroot_user"] != "10001:10001"
        or payload["expected_platforms"] != ["linux/amd64", "linux/arm64"]
        or payload["platform_variants"] != {"linux/amd64": "", "linux/arm64": "v8"}
    ):
        raise ContractError("Armsoft Linux certification lock identity is invalid")
    if payload["base_image"] != (
        "python:3.12.11-slim-bookworm@sha256:"
        + payload["base_image_index_sha256"]
    ) or not re.fullmatch(r"[0-9a-f]{64}", payload["base_image_index_sha256"]):
        raise ContractError("Armsoft Linux base image identity is invalid")
    if set(payload["platform_manifests"]) != set(payload["expected_platforms"]) or any(
        not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value)
        for value in payload["platform_manifests"].values()
    ):
        raise ContractError("Armsoft Linux platform manifest identity is invalid")
    if payload["runtime_controls"] != expected_runtime_controls:
        raise ContractError("Armsoft Linux runtime controls are invalid")
    return payload, actual


def connector_tree_manifest(root: Path) -> list[dict[str, Any]]:
    expanded = Path(root).expanduser()
    if expanded.is_symlink():
        raise ContractError("Armsoft connector root cannot be a symbolic link")
    base = expanded.resolve()
    package = base / "a1_armsoft_mirror"
    if package.is_symlink() or not package.is_dir():
        raise ContractError("Armsoft connector package is incomplete or symbolic")
    candidates = [
        base / "VERSION",
        *sorted(base.glob("*_lock.json")),
        *sorted(base.glob("*_lock.sha256")),
        base / "requirements.lock",
        base / "requirements.txt",
        *sorted((base / "a1_armsoft_mirror").glob("*.py")),
    ]
    if any(not path.is_file() or path.is_symlink() for path in candidates):
        raise ContractError("Armsoft connector tree is incomplete or contains a symbolic link")
    result = []
    for path in candidates:
        raw = path.read_bytes()
        result.append(
            {
                "path": path.relative_to(base).as_posix(),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "size": len(raw),
            }
        )
    return sorted(result, key=lambda item: item["path"])


def connector_tree_sha256(root: Path) -> str:
    return digest(connector_tree_manifest(root))


def _package_version(name: str) -> str:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError as exc:
        raise ContractError(f"Armsoft Linux runtime package is missing: {name}") from exc


def _debian_package_version(name: str) -> str:
    try:
        result = subprocess.run(
            ["dpkg-query", "-W", "-f=${Version}", name],
            check=True,
            capture_output=True,
            text=True,
            timeout=10,
            env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"},
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ContractError(f"Armsoft Linux package cannot be inspected: {name}") from exc
    return result.stdout.strip()


def _architecture() -> str:
    machine = platform.machine().casefold()
    aliases = {"aarch64": "arm64", "arm64": "arm64", "x86_64": "amd64", "amd64": "amd64"}
    if machine not in aliases:
        raise ContractError("Armsoft Linux architecture is outside the certified matrix")
    return aliases[machine]


def collect_linux_runtime_receipt(
    *,
    connector_root: Path,
    lock: Mapping[str, Any],
    certified_at: dt.datetime | None = None,
) -> dict[str, Any]:
    if platform.system() != "Linux" or os.name != "posix":
        raise ContractError("Armsoft native runtime certification requires Linux")
    architecture = _architecture()
    expected_platform = f"linux/{architecture}"
    if expected_platform not in lock["expected_platforms"]:
        raise ContractError("Armsoft Linux runtime architecture is not locked")
    try:
        ctypes.CDLL("libodbc.so.2")
        import pyodbc
    except (ImportError, OSError) as exc:
        raise ContractError("Armsoft Linux ODBC runtime cannot be loaded") from exc
    driver_names = sorted(set(pyodbc.drivers()))
    if lock["expected_odbc_driver"] not in driver_names:
        raise ContractError("Armsoft Linux expected ODBC driver is not registered")
    private_key = Ed25519PrivateKey.generate()
    challenge = b"a1-armsoft-linux-certification-v1"
    signature = private_key.sign(challenge)
    try:
        private_key.public_key().verify(signature, challenge)
    except InvalidSignature as exc:
        raise ContractError("Armsoft Linux Ed25519 self-test failed") from exc
    current = certified_at or dt.datetime.now(dt.timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ContractError("Armsoft Linux certification timestamp lacks a timezone")
    current_text = (
        current.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    )
    receipt = {
        "schema_version": 1,
        "status": "PASS_NATIVE_LINUX_RUNTIME",
        "certified_at": current_text,
        "platform": "linux",
        "architecture": architecture,
        "pointer_bits": struct.calcsize("P") * 8,
        "python_implementation": platform.python_implementation(),
        "python_version": platform.python_version(),
        "connector_version": (connector_root / "VERSION").read_text(encoding="ascii").strip(),
        "connector_tree_sha256": connector_tree_sha256(connector_root),
        "contract_sha256": MirrorContract.load(
            connector_root / "contract_lock.json",
            connector_root / "contract_lock.sha256",
        ).digest,
        "cffi_version": _package_version("cffi"),
        "cryptography_version": _package_version("cryptography"),
        "pyodbc_version": _package_version("pyodbc"),
        "pycparser_version": _package_version("pycparser"),
        "unixodbc_package_version": _debian_package_version("unixodbc"),
        "tdsodbc_package_version": _debian_package_version("tdsodbc"),
        "expected_odbc_driver": lock["expected_odbc_driver"],
        "odbc_driver_names": driver_names,
        "effective_uid": os.geteuid(),
        "effective_gid": os.getegid(),
        "libodbc_loaded": True,
        "ed25519_self_test": True,
        "network_operation_attempted": False,
        "source_connection_attempted": False,
        "private_data_emitted": False,
        "customer_profile_bound": False,
        "production_customer_certified": False,
    }
    validate_linux_runtime_receipt(receipt, lock=lock)
    return receipt


def validate_linux_runtime_receipt(receipt: dict[str, Any], *, lock: Mapping[str, Any]) -> None:
    if not isinstance(receipt, dict) or set(receipt) != RUNTIME_KEYS:
        raise ContractError("Armsoft Linux runtime receipt shape is invalid")
    architecture = receipt["architecture"]
    if (
        type(receipt["schema_version"]) is not int
        or receipt["schema_version"] != 1
        or receipt["status"] != "PASS_NATIVE_LINUX_RUNTIME"
        or receipt["platform"] != "linux"
        or architecture not in {"amd64", "arm64"}
        or f"linux/{architecture}" not in lock["expected_platforms"]
        or type(receipt["pointer_bits"]) is not int
        or receipt["pointer_bits"] != 64
        or receipt["python_implementation"] != "CPython"
        or receipt["python_version"] != lock["python_version"]
        or receipt["connector_version"] != lock["connector_version"]
        or receipt["contract_sha256"] != lock["contract_sha256"]
        or receipt["cryptography_version"] != lock["python_packages"]["cryptography"]
        or receipt["cffi_version"] != lock["python_packages"]["cffi"]
        or receipt["pyodbc_version"] != lock["python_packages"]["pyodbc"]
        or receipt["pycparser_version"] != lock["python_packages"]["pycparser"]
        or receipt["unixodbc_package_version"] != lock["linux_packages"]["unixodbc"]
        or receipt["tdsodbc_package_version"] != lock["linux_packages"]["tdsodbc"]
        or receipt["expected_odbc_driver"] != lock["expected_odbc_driver"]
        or type(receipt["effective_uid"]) is not int
        or type(receipt["effective_gid"]) is not int
        or receipt["effective_uid"] != 10001
        or receipt["effective_gid"] != 10001
    ):
        raise ContractError("Armsoft Linux runtime receipt identity is invalid")
    if not isinstance(receipt["connector_tree_sha256"], str) or not re.fullmatch(
        r"[0-9a-f]{64}", receipt["connector_tree_sha256"]
    ):
        raise ContractError("Armsoft Linux connector tree digest is invalid")
    drivers = receipt["odbc_driver_names"]
    if (
        not isinstance(drivers, list)
        or drivers != sorted(set(drivers))
        or lock["expected_odbc_driver"] not in drivers
        or any(not isinstance(item, str) or not 1 <= len(item) <= 128 for item in drivers)
    ):
        raise ContractError("Armsoft Linux ODBC driver inventory is invalid")
    required_true = ("libodbc_loaded", "ed25519_self_test")
    required_false = (
        "network_operation_attempted",
        "source_connection_attempted",
        "private_data_emitted",
        "customer_profile_bound",
        "production_customer_certified",
    )
    if any(receipt[field] is not True for field in required_true) or any(
        receipt[field] is not False for field in required_false
    ):
        raise ContractError("Armsoft Linux runtime receipt weakens the certification boundary")
    _canonical_timestamp(receipt["certified_at"], field="runtime certified_at")


def validate_linux_matrix_receipt(
    receipt: dict[str, Any],
    *,
    lock: Mapping[str, Any],
    lock_sha256: str,
) -> None:
    if not isinstance(receipt, dict) or set(receipt) != MATRIX_KEYS:
        raise ContractError("Armsoft Linux matrix receipt shape is invalid")
    if (
        type(receipt["schema_version"]) is not int
        or receipt["schema_version"] != 1
        or receipt["status"] != "PASS_NATIVE_LINUX_MATRIX"
        or receipt["certification_version"] != lock["certification_version"]
        or receipt["base_image"] != lock["base_image"]
        or receipt["base_image_index_sha256"] != lock["base_image_index_sha256"]
        or receipt["lock_sha256"] != lock_sha256
    ):
        raise ContractError("Armsoft Linux matrix receipt identity is invalid")
    for field in (
        "private_data_emitted",
        "source_connection_attempted",
        "live_sql_connection_tested",
        "microsoft_odbc_driver_certified",
        "production_customer_certified",
    ):
        if receipt[field] is not False:
            raise ContractError("Armsoft Linux matrix receipt overclaims production evidence")
    tree_sha256 = receipt["connector_tree_sha256"]
    if not isinstance(tree_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", tree_sha256):
        raise ContractError("Armsoft Linux matrix connector digest is invalid")
    platforms = receipt["platforms"]
    if (
        not isinstance(platforms, list)
        or any(not isinstance(item, dict) for item in platforms)
        or [item.get("platform") for item in platforms] != lock["expected_platforms"]
    ):
        raise ContractError("Armsoft Linux matrix platform coverage is incomplete")
    matrix_timestamp = _canonical_timestamp(receipt["certified_at"], field="matrix certified_at")
    image_ids: set[str] = set()
    for item in platforms:
        if not isinstance(item, dict) or set(item) != PLATFORM_KEYS:
            raise ContractError("Armsoft Linux matrix platform shape is invalid")
        platform_name = item["platform"]
        if platform_name not in lock["platform_manifests"]:
            raise ContractError("Armsoft Linux platform is outside the locked matrix")
        if item["base_manifest_sha256"] != lock["platform_manifests"][platform_name]:
            raise ContractError("Armsoft Linux base platform manifest differs")
        image_id = item["built_image_id"]
        if not isinstance(image_id, str) or not SHA256_RE.fullmatch(image_id):
            raise ContractError("Armsoft Linux built image identity is invalid")
        image_ids.add(image_id)
        runtime = item["runtime_receipt"]
        validate_linux_runtime_receipt(runtime, lock=lock)
        runtime_timestamp = _canonical_timestamp(runtime["certified_at"], field="runtime certified_at")
        if (
            runtime["architecture"] != platform_name.split("/", 1)[1]
            or runtime["connector_tree_sha256"] != tree_sha256
            or item["runtime_receipt_sha256"] != digest(runtime)
            or item["container_controls"] != lock["runtime_controls"]
            or runtime_timestamp > matrix_timestamp
            or matrix_timestamp - runtime_timestamp > dt.timedelta(hours=6)
        ):
            raise ContractError("Armsoft Linux runtime is not bound to its container platform")
    if len(image_ids) != len(platforms):
        raise ContractError("Armsoft Linux platform images must have distinct identities")


def write_linux_matrix_receipt(
    path: Path,
    receipt: dict[str, Any],
    *,
    lock: Mapping[str, Any],
    lock_sha256: str,
) -> Path:
    validate_linux_matrix_receipt(receipt, lock=lock, lock_sha256=lock_sha256)
    expanded = Path(path).expanduser()
    if not expanded.is_absolute():
        raise ContractError("Armsoft Linux matrix receipt path must be absolute")
    candidate = Path(os.path.abspath(str(expanded)))
    try:
        parent = os.lstat(candidate.parent)
    except OSError as exc:
        raise ContractError("Armsoft Linux receipt parent cannot be inspected") from exc
    if (
        candidate.exists()
        or candidate.is_symlink()
        or not stat.S_ISDIR(parent.st_mode)
        or stat.S_ISLNK(parent.st_mode)
        or parent.st_uid != os.getuid()
        or stat.S_IMODE(parent.st_mode) & 0o077
    ):
        raise ContractError("Armsoft Linux receipt requires a new file in an owner-only directory")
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
        raise ContractError("Armsoft Linux matrix receipt cannot be written") from exc
    return candidate


def _runtime_main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emit-runtime-receipt", action="store_true", required=True)
    parser.add_argument("--connector-root", type=Path, default=Path("/opt/a1/connector"))
    parser.add_argument("--lock", type=Path, default=Path("/opt/a1/linux-cert/lock.json"))
    parser.add_argument("--lock-digest", type=Path, default=Path("/opt/a1/linux-cert/lock.sha256"))
    arguments = parser.parse_args(argv)
    lock, _lock_sha256 = load_linux_certification_lock(arguments.lock, arguments.lock_digest)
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
