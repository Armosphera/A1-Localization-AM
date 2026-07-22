#!/usr/bin/env python3
"""Build, sign, validate, and restore deterministic optional-component bundles."""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import uuid
import zipfile
from collections.abc import Mapping, Sequence
from pathlib import Path, PurePosixPath
from typing import Any

import yaml
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from release_files import UnsafeReleasePath, normalized_relative_path  # noqa: E402
from release_time import release_datetime, release_epoch  # noqa: E402

PRODUCT = "A1 Suite, built on Odoo Community 19"
DEFAULT_POLICY = Path("data/governance/whatsapp_component_bundle_policy_v1.json")
MANIFEST_PATH = PurePosixPath("distribution/COMPONENT_MANIFEST.json")
CHECKSUM_PATH = PurePosixPath("distribution/CHECKSUMS.sha256")
SBOM_PATH = PurePosixPath("distribution/SBOM.cdx.json")
LICENSE_INVENTORY_PATH = PurePosixPath("distribution/LICENSE_INVENTORY.json")
NOTICE_PATH = PurePosixPath("distribution/INSTALLATION_AND_ACTIVATION_BOUNDARY.md")
PUBLIC_KEY_PATH = PurePosixPath("distribution/COMPONENT_RELEASE_PUBLIC_KEY.pem")
TUPLE_PATH = PurePosixPath("distribution/COMPONENT_RELEASE_TUPLE.json")
REQUIRED_METADATA = {
    CHECKSUM_PATH,
    LICENSE_INVENTORY_PATH,
    MANIFEST_PATH,
    NOTICE_PATH,
    PUBLIC_KEY_PATH,
    SBOM_PATH,
}
MAX_JSON_BYTES = 512 * 1024
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
REVISION_RE = re.compile(r"[0-9a-f]{40}\Z")
VERSION_RE = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?\Z")
EPHEMERAL_PARTS = {"__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache"}
EPHEMERAL_SUFFIXES = {".pyc", ".pyo"}
POLICY_KEYS = {
    "archive_top",
    "artifact_kind",
    "component",
    "component_licenses",
    "component_version",
    "customer_activation_holds",
    "installation",
    "license_texts",
    "maximum_archive_entries",
    "maximum_file_bytes",
    "maximum_uncompressed_bytes",
    "product",
    "required_source_paths",
    "runtime_evidence",
    "schema_version",
    "signing",
    "source_roots",
}
TUPLE_KEYS = {"body", "public_key_sha256", "signature_algorithm", "signature_base64"}
TUPLE_BODY_KEYS = {
    "api_contract_sha256",
    "approval_scope",
    "artifact_kind",
    "component",
    "component_distribution_approved",
    "component_version",
    "customer_activation_approved",
    "development_release_sha256",
    "expires_at",
    "issued_at",
    "linux_lock_sha256",
    "linux_matrix_receipt_sha256",
    "owner_authorization_sha256",
    "policy_sha256",
    "product",
    "production_runtime_enabled",
    "provider_enabled",
    "required_customer_holds",
    "schema_version",
    "source_file_count",
    "source_manifest_sha256",
    "source_revision",
    "source_state_kind",
    "status",
}
MANIFEST_KEYS = {
    "archive_top",
    "artifact_kind",
    "bundle_complete",
    "candidate_build",
    "component",
    "component_distribution_ready",
    "component_version",
    "customer_activation_approved",
    "customer_activation_holds",
    "generated_at",
    "git_status_sha256",
    "git_worktree_clean",
    "holds",
    "payload_count",
    "payloads",
    "policy_sha256",
    "product",
    "production_runtime_enabled",
    "provider_enabled",
    "release_status",
    "runtime_evidence",
    "schema_version",
    "signed_tuple_present",
    "signed_tuple_sha256",
    "source_file_count",
    "source_manifest_sha256",
    "source_revision",
    "source_state_kind",
}


class ComponentReleaseError(ValueError):
    """The optional-component artifact or its trust evidence is invalid."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ComponentReleaseError(message)


def canonical_json(value: Any) -> bytes:
    try:
        return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()
    except (TypeError, ValueError) as exc:
        raise ComponentReleaseError("component release value is not canonically serializable") from exc


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        _require(key not in result, f"component release JSON contains duplicate key: {key}")
        result[key] = value
    return result


def strict_json_bytes(payload: bytes, *, label: str, maximum: int = MAX_JSON_BYTES) -> dict[str, Any]:
    _require(0 < len(payload) <= maximum, f"{label} size is invalid")
    try:
        value = json.loads(payload, object_pairs_hook=_strict_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ComponentReleaseError(f"{label} is not valid JSON") from exc
    _require(isinstance(value, dict), f"{label} must be a JSON object")
    _require(payload == canonical_json(value), f"{label} is not canonical JSON")
    return value


def _json_object_bytes(payload: bytes, *, label: str, maximum: int = MAX_JSON_BYTES) -> dict[str, Any]:
    _require(0 < len(payload) <= maximum, f"{label} size is invalid")
    try:
        value = json.loads(payload, object_pairs_hook=_strict_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ComponentReleaseError(f"{label} is not valid JSON") from exc
    _require(isinstance(value, dict), f"{label} must be a JSON object")
    return value


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _descriptor_payload(
    path: Path,
    *,
    maximum: int,
    label: str,
    allowed_modes: set[int],
) -> tuple[bytes, int]:
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ComponentReleaseError(f"{label} cannot be read") from exc
    try:
        with os.fdopen(descriptor, "rb") as stream:
            before = os.fstat(stream.fileno())
            payload = stream.read(maximum + 1)
            after = os.fstat(stream.fileno())
    except OSError as exc:
        raise ComponentReleaseError(f"{label} cannot be read") from exc
    mode = stat.S_IMODE(after.st_mode)
    _require(
        stat.S_ISREG(after.st_mode)
        and (before.st_dev, before.st_ino, before.st_mode, before.st_size, before.st_mtime_ns)
        == (after.st_dev, after.st_ino, after.st_mode, after.st_size, after.st_mtime_ns)
        and len(payload) == after.st_size
        and len(payload) <= maximum
        and mode in allowed_modes,
        f"{label} is unsafe, oversized, changed while read, or has an invalid mode",
    )
    return payload, mode


def _stable_payload(path: Path, *, maximum: int, label: str) -> tuple[bytes, int]:
    return _descriptor_payload(path, maximum=maximum, label=label, allowed_modes={0o644, 0o755})


def _stable_archive_payload(path: Path, *, maximum: int) -> bytes:
    payload, _mode = _descriptor_payload(
        path,
        maximum=maximum,
        label="component bundle archive",
        allowed_modes={0o400, 0o440, 0o444, 0o600, 0o640, 0o644},
    )
    return payload


def _path(value: object, *, label: str) -> PurePosixPath:
    _require(isinstance(value, str), f"{label} must be a path string")
    try:
        return normalized_relative_path(value)
    except UnsafeReleasePath as exc:
        raise ComponentReleaseError(f"{label} is unsafe: {value}") from exc


def _read_policy(root: Path, relative: Path = DEFAULT_POLICY) -> tuple[dict[str, Any], bytes, str]:
    policy_relative = _path(relative.as_posix(), label="component policy")
    policy_path = root / policy_relative
    payload, mode = _stable_payload(policy_path, maximum=MAX_JSON_BYTES, label="component bundle policy")
    _require(mode == 0o644, "component bundle policy mode must be 0644")
    policy = _json_object_bytes(payload, label="component bundle policy")
    _require(set(policy) == POLICY_KEYS, "component bundle policy fields drifted")
    component = policy.get("component")
    version = policy.get("component_version")
    _require(
        policy["schema_version"] == 1
        and policy["product"] == PRODUCT
        and policy["artifact_kind"] == "a1-optional-component-source-bundle"
        and isinstance(component, str)
        and re.fullmatch(r"a1_[a-z0-9_]+", component)
        and isinstance(version, str)
        and VERSION_RE.fullmatch(version)
        and policy["archive_top"] == f"{component.replace('_', '-')}-{version}-source",
        "component bundle policy identity is invalid",
    )
    for field in ("maximum_archive_entries", "maximum_file_bytes", "maximum_uncompressed_bytes"):
        _require(type(policy[field]) is int and policy[field] > 0, f"component bundle policy {field} is invalid")
    _require(
        policy["maximum_archive_entries"] <= 4096
        and policy["maximum_file_bytes"] <= 16 * 1024 * 1024
        and policy["maximum_uncompressed_bytes"] <= 256 * 1024 * 1024,
        "component bundle policy limits are too broad",
    )
    _require(isinstance(policy["source_roots"], list), "component source roots must be a list")
    _require(isinstance(policy["required_source_paths"], list), "component required source paths must be a list")
    source_roots = [_path(value, label="source root") for value in policy["source_roots"]]
    required = [_path(value, label="required source path") for value in policy["required_source_paths"]]
    _require(
        source_roots == sorted(source_roots, key=str)
        and len(source_roots) == len(set(source_roots))
        and required == sorted(required, key=str)
        and len(required) == len(set(required)),
        "component source paths must be unique and sorted",
    )
    for index, candidate in enumerate(source_roots):
        _require(
            not any(candidate in other.parents or other in candidate.parents for other in source_roots[index + 1 :]),
            "component source roots overlap",
        )
    holds = policy["customer_activation_holds"]
    _require(
        isinstance(holds, list)
        and len(holds) >= 4
        and holds == sorted(holds)
        and len(holds) == len(set(holds))
        and all(isinstance(item, str) and item for item in holds),
        "customer activation holds must be unique and sorted",
    )
    signing = policy["signing"]
    _require(
        isinstance(signing, dict)
        and set(signing)
        == {"algorithm", "maximum_validity_days", "public_key_path", "public_key_sha256", "tuple_path"}
        and signing["algorithm"] == "Ed25519"
        and signing["maximum_validity_days"] == 366,
        "component signing policy is invalid",
    )
    _path(signing["public_key_path"], label="component public key")
    _require(
        isinstance(signing["public_key_sha256"], str) and SHA256_RE.fullmatch(signing["public_key_sha256"]),
        "component trusted public-key hash is invalid",
    )
    _path(signing["tuple_path"], label="component tuple")
    installation = policy["installation"]
    _require(
        isinstance(installation, dict)
        and set(installation)
        == {
            "candidate_install_forbidden_at_default_root",
            "default_root",
            "maximum_installed_releases",
            "provider_activation_managed",
            "service_activation_managed",
            "state_schema_version",
        }
        and installation["candidate_install_forbidden_at_default_root"] is True
        and installation["default_root"] == "/opt/a1-suite/components/a1_whatsapp_bridge"
        and installation["maximum_installed_releases"] == 8
        and installation["provider_activation_managed"] is False
        and installation["service_activation_managed"] is False
        and installation["state_schema_version"] == 1,
        "component installation policy is invalid",
    )
    component_licenses = policy["component_licenses"]
    _require(
        isinstance(component_licenses, list)
        and len(component_licenses) >= 2
        and all(isinstance(item, dict) for item in component_licenses)
        and component_licenses == sorted(component_licenses, key=lambda item: item.get("name", ""))
        and len({item.get("name") for item in component_licenses}) == len(component_licenses),
        "component license declarations must be non-empty, unique, and sorted",
    )
    for record in component_licenses:
        _require(
            isinstance(record, dict)
            and set(record) == {"license_expression", "name", "source_path", "version"}
            and isinstance(record["name"], str)
            and re.fullmatch(r"a1_[a-z0-9_]+", record["name"])
            and isinstance(record["version"], str)
            and VERSION_RE.fullmatch(record["version"])
            and record["license_expression"] == "LGPL-3.0-only",
            "component license declaration is invalid",
        )
        _path(record["source_path"], label="component licensed source")
    license_texts = policy["license_texts"]
    _require(
        isinstance(license_texts, list)
        and all(isinstance(item, dict) for item in license_texts)
        and license_texts == sorted(license_texts, key=lambda item: item.get("path", ""))
        and len({item.get("path") for item in license_texts}) == len(license_texts),
        "component license-text declarations must be unique and sorted",
    )
    return policy, payload, sha256_bytes(payload)


def _is_ephemeral(path: PurePosixPath) -> bool:
    return (
        any(part in EPHEMERAL_PARTS for part in path.parts)
        or path.name == ".DS_Store"
        or Path(path.name).suffix in EPHEMERAL_SUFFIXES
    )


def source_payloads(root: Path, policy: Mapping[str, Any]) -> dict[PurePosixPath, tuple[bytes, int]]:
    base = root.resolve()
    maximum = policy["maximum_file_bytes"]
    selected: dict[PurePosixPath, tuple[bytes, int]] = {}
    for configured in policy["source_roots"]:
        relative_root = _path(configured, label="source root")
        candidate = base / relative_root
        try:
            info = os.lstat(candidate)
        except OSError as exc:
            raise ComponentReleaseError(f"component source root is missing: {relative_root}") from exc
        _require(not stat.S_ISLNK(info.st_mode), f"component source root is symbolic: {relative_root}")
        paths = [candidate] if stat.S_ISREG(info.st_mode) else sorted(candidate.rglob("*"))
        _require(stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode), f"component source root is special: {relative_root}")
        for path in paths:
            relative = PurePosixPath(path.relative_to(base).as_posix())
            if _is_ephemeral(relative):
                continue
            path_info = os.lstat(path)
            _require(not stat.S_ISLNK(path_info.st_mode), f"component source contains symlink: {relative}")
            if stat.S_ISDIR(path_info.st_mode):
                continue
            _require(stat.S_ISREG(path_info.st_mode), f"component source contains special file: {relative}")
            _require(relative not in selected, f"component source path is duplicated: {relative}")
            selected[relative] = _stable_payload(path, maximum=maximum, label=f"component source {relative}")
    required = {_path(value, label="required source path") for value in policy["required_source_paths"]}
    _require(required.issubset(selected), f"component required source is missing: {sorted(map(str, required - set(selected)))}")
    _require(selected and len(selected) <= policy["maximum_archive_entries"] - 8, "component source count is invalid")
    for record in policy["license_texts"]:
        _require(
            isinstance(record, dict)
            and set(record) == {"license_expression", "path", "sha256", "source"}
            and isinstance(record["source"], str)
            and record["source"].startswith("https://www.gnu.org/licenses/")
            and SHA256_RE.fullmatch(record["sha256"]),
            "component license-text policy is invalid",
        )
        license_path = _path(record["path"], label="license text")
        _require(
            license_path in selected and sha256_bytes(selected[license_path][0]) == record["sha256"],
            f"component license text differs: {license_path}",
        )
    _validate_component_license_sources(selected, policy)
    return dict(sorted(selected.items(), key=lambda item: item[0].as_posix()))


def _validate_component_license_sources(
    payloads: Mapping[PurePosixPath, tuple[bytes, int]], policy: Mapping[str, Any]
) -> None:
    for record in policy["component_licenses"]:
        source_path = _path(record["source_path"], label="component licensed source")
        version_path = source_path / "VERSION"
        license_path = source_path / "LICENSE.md"
        readme_path = source_path / "README.md"
        _require(
            version_path in payloads and license_path in payloads and readme_path in payloads,
            f"component license evidence is incomplete: {record['name']}",
        )
        try:
            version = payloads[version_path][0].decode("ascii").strip()
            license_text = payloads[license_path][0].decode("utf-8")
            readme_text = payloads[readme_path][0].decode("utf-8")
        except UnicodeError as exc:
            raise ComponentReleaseError(f"component license evidence is not text: {record['name']}") from exc
        _require(version == record["version"], f"component license version differs: {record['name']}")
        _require(
            f"SPDX-License-Identifier: {record['license_expression']}" in license_text
            and f"**License:** {record['license_expression']}" in readme_text,
            f"component source license declaration differs: {record['name']}",
        )


def source_records(payloads: Mapping[PurePosixPath, tuple[bytes, int]]) -> list[dict[str, Any]]:
    return [
        {
            "mode": f"{mode:04o}",
            "path": path.as_posix(),
            "sha256": sha256_bytes(payload),
            "size": len(payload),
        }
        for path, (payload, mode) in sorted(payloads.items(), key=lambda item: item[0].as_posix())
    ]


def manifest_sha256(records: Sequence[Mapping[str, Any]]) -> str:
    return sha256_bytes(canonical_json(list(records)))


def _git(root: Path, *arguments: str) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(root), *arguments],
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
            env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LC_ALL": "C"},
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ComponentReleaseError("component Git source identity cannot be resolved") from exc
    return result.stdout.strip()


def _git_state(root: Path, policy: Mapping[str, Any]) -> tuple[str, bool, str]:
    tuple_path = policy["signing"]["tuple_path"]
    lines: list[str] = []
    for line in _git(root, "status", "--porcelain=v1", "--untracked-files=all").splitlines():
        changed_path = line[3:].split(" -> ")[-1]
        if changed_path != tuple_path:
            lines.append(line)
    lines.sort()
    revision = _git(root, "rev-parse", "HEAD")
    _require(REVISION_RE.fullmatch(revision) is not None, "component source revision is invalid")
    payload = ("\n".join(lines) + ("\n" if lines else "")).encode()
    return sha256_bytes(payload), not lines, revision


class _UniqueKeyLoader(yaml.SafeLoader):
    pass


def _construct_unique_mapping(loader: _UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
    result: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        _require(key not in result, f"component release YAML contains duplicate key: {key}")
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


_UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping)


def _yaml_bytes(payload: bytes, *, label: str) -> dict[str, Any]:
    _require(0 < len(payload) <= MAX_JSON_BYTES, f"{label} size is invalid")
    try:
        value = yaml.load(payload.decode("utf-8"), Loader=_UniqueKeyLoader)
    except (UnicodeError, yaml.YAMLError) as exc:
        raise ComponentReleaseError(f"{label} is invalid YAML") from exc
    _require(isinstance(value, dict), f"{label} must be a mapping")
    return value


def runtime_evidence_from_payloads(
    payloads: Mapping[PurePosixPath, tuple[bytes, int]],
    policy: Mapping[str, Any],
) -> dict[str, Any]:
    configured = policy["runtime_evidence"]
    _require(
        isinstance(configured, dict)
        and set(configured)
        == {
            "api_contract_path",
            "component_bundle_policy_path",
            "development_release_path",
            "linux_lock_path",
            "linux_lock_sha256_path",
            "matrix_status",
            "production_enabled",
            "provider_enabled",
            "validator_kind",
        }
        and configured["provider_enabled"] is False
        and configured["production_enabled"] is False
        and configured["validator_kind"] == "whatsapp_provider_disabled_v1",
        "component runtime-evidence policy is invalid",
    )
    paths = {
        name: _path(configured[name], label=f"runtime evidence {name}")
        for name in (
            "api_contract_path",
            "component_bundle_policy_path",
            "development_release_path",
            "linux_lock_path",
            "linux_lock_sha256_path",
        )
    }
    _require(set(paths.values()).issubset(payloads), "component runtime evidence is missing from source payloads")
    contract_raw = payloads[paths["api_contract_path"]][0]
    policy_raw = payloads[paths["component_bundle_policy_path"]][0]
    release_raw = payloads[paths["development_release_path"]][0]
    lock_raw = payloads[paths["linux_lock_path"]][0]
    checksum_raw = payloads[paths["linux_lock_sha256_path"]][0]
    contract = _json_object_bytes(contract_raw, label="component API contract")
    embedded_policy = _json_object_bytes(policy_raw, label="component bundle policy")
    lock = _json_object_bytes(lock_raw, label="component Linux lock")
    release = _yaml_bytes(release_raw, label="component development release")
    policy_sha256 = sha256_bytes(policy_raw)
    try:
        lock_expected, lock_name = checksum_raw.decode("ascii").strip().split("  ", 1)
    except (UnicodeError, ValueError) as exc:
        raise ComponentReleaseError("component Linux lock checksum is invalid") from exc
    lock_sha256 = sha256_bytes(lock_raw)
    linux = release.get("linux_certification", {})
    runtime = release.get("runtime", {})
    boundary = release.get("release_boundary", {})
    bundle = release.get("component_bundle", {})
    expected_bundle = {
        "atomic_install_and_rollback_supported": True,
        "component_distribution_ready": False,
        "customer_activation_approved": False,
        "customer_activation_holds": policy["customer_activation_holds"],
        "cyclonedx_sbom_and_license_inventory_included": True,
        "exact_source_and_restore_supported": True,
        "independently_updatable": True,
        "policy": paths["component_bundle_policy_path"].as_posix(),
        "policy_sha256": policy_sha256,
        "production_runtime_enabled": False,
        "provider_enabled": False,
        "schema_version": 1,
        "signed_component_release_tuple_present": False,
        "status": "deterministic_unsigned_candidate",
    }
    _require(
        embedded_policy == dict(policy)
        and release.get("component") == policy["component"]
        and release.get("component_version") == policy["component_version"]
        and release.get("status") == "development_candidate_provider_disabled"
        and release.get("contract", {}).get("sha256") == sha256_bytes(contract_raw)
        and runtime.get("provider_enabled") is False
        and runtime.get("production_enabled") is False
        and boundary.get("production_approved") is False
        and bundle == expected_bundle
        and linux.get("status") == configured["matrix_status"]
        and linux.get("lock_sha256") == lock_sha256
        and linux.get("runtime_tree_sha256") == lock.get("runtime_tree_sha256")
        and linux.get("platforms") == ["linux/amd64", "linux/arm64"]
        and linux.get("provider_enabled") is False
        and linux.get("production_enabled") is False
        and isinstance(linux.get("matrix_receipt_sha256"), str)
        and SHA256_RE.fullmatch(linux["matrix_receipt_sha256"])
        and lock_expected == lock_sha256
        and lock_name == paths["linux_lock_path"].name
        and lock.get("provider_enabled") is False
        and lock.get("production_enabled") is False
        and contract.get("default_posture", {}).get("provider_enabled") is False,
        "component runtime evidence is incomplete, stale, or over-claimed",
    )
    return {
        "api_contract_sha256": sha256_bytes(contract_raw),
        "component_bundle_policy_sha256": policy_sha256,
        "development_release_sha256": sha256_bytes(release_raw),
        "linux_lock_sha256": lock_sha256,
        "linux_matrix_receipt_sha256": linux["matrix_receipt_sha256"],
        "platforms": ["linux/amd64", "linux/arm64"],
        "production_enabled": False,
        "provider_enabled": False,
        "status": configured["matrix_status"],
    }


def _canonical_timestamp(value: object, *, label: str) -> dt.datetime:
    _require(isinstance(value, str), f"component tuple {label} is invalid")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ComponentReleaseError(f"component tuple {label} is invalid") from exc
    _require(parsed.tzinfo is not None and parsed.utcoffset() is not None, f"component tuple {label} lacks timezone")
    normalized = parsed.astimezone(dt.timezone.utc).replace(microsecond=0)
    _require(value == normalized.isoformat().replace("+00:00", "Z"), f"component tuple {label} is not canonical UTC")
    return normalized


def build_tuple_body(
    *,
    policy: Mapping[str, Any],
    policy_sha256: str,
    records: Sequence[Mapping[str, Any]],
    runtime_evidence: Mapping[str, Any],
    source_revision: str,
    owner_authorization_sha256: str,
    issued_at: dt.datetime,
    expires_at: dt.datetime,
) -> dict[str, Any]:
    _require(
        isinstance(source_revision, str) and REVISION_RE.fullmatch(source_revision) is not None,
        "component tuple source revision is invalid",
    )
    _require(
        isinstance(owner_authorization_sha256, str) and SHA256_RE.fullmatch(owner_authorization_sha256) is not None,
        "component owner authorization hash is invalid",
    )
    issued = issued_at.astimezone(dt.timezone.utc).replace(microsecond=0)
    expires = expires_at.astimezone(dt.timezone.utc).replace(microsecond=0)
    _require(
        issued < expires <= issued + dt.timedelta(days=policy["signing"]["maximum_validity_days"]),
        "component tuple validity window is invalid",
    )
    return {
        "api_contract_sha256": runtime_evidence["api_contract_sha256"],
        "approval_scope": "owner_signed_provider_disabled_component_distribution",
        "artifact_kind": policy["artifact_kind"],
        "component": policy["component"],
        "component_distribution_approved": True,
        "component_version": policy["component_version"],
        "customer_activation_approved": False,
        "development_release_sha256": runtime_evidence["development_release_sha256"],
        "expires_at": expires.isoformat().replace("+00:00", "Z"),
        "issued_at": issued.isoformat().replace("+00:00", "Z"),
        "linux_lock_sha256": runtime_evidence["linux_lock_sha256"],
        "linux_matrix_receipt_sha256": runtime_evidence["linux_matrix_receipt_sha256"],
        "owner_authorization_sha256": owner_authorization_sha256,
        "policy_sha256": policy_sha256,
        "product": policy["product"],
        "production_runtime_enabled": False,
        "provider_enabled": False,
        "required_customer_holds": list(policy["customer_activation_holds"]),
        "schema_version": 1,
        "source_file_count": len(records),
        "source_manifest_sha256": manifest_sha256(records),
        "source_revision": source_revision,
        "source_state_kind": "exact_committed_component_content",
        "status": "SIGNED_PROVIDER_DISABLED_COMPONENT_RELEASE",
    }


def _public_key(payload: bytes) -> Ed25519PublicKey:
    try:
        key = serialization.load_pem_public_key(payload)
    except (TypeError, ValueError) as exc:
        raise ComponentReleaseError("component public key is invalid") from exc
    _require(isinstance(key, Ed25519PublicKey), "component public key is not Ed25519")
    return key


def _private_key(payload: bytes) -> Ed25519PrivateKey:
    try:
        key = serialization.load_pem_private_key(payload, password=None)
    except (TypeError, ValueError) as exc:
        raise ComponentReleaseError("component private key is invalid") from exc
    _require(isinstance(key, Ed25519PrivateKey), "component private key is not Ed25519")
    return key


def _validate_tuple_body(
    body: object,
    *,
    policy: Mapping[str, Any],
    policy_sha256: str,
    records: Sequence[Mapping[str, Any]],
    runtime_evidence: Mapping[str, Any],
    source_revision: str,
    now: dt.datetime | None,
) -> None:
    _require(isinstance(body, dict) and set(body) == TUPLE_BODY_KEYS, "component tuple body fields drifted")
    issued = _canonical_timestamp(body["issued_at"], label="issued_at")
    expires = _canonical_timestamp(body["expires_at"], label="expires_at")
    reference = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    _require(
        issued < expires
        and expires <= issued + dt.timedelta(days=policy["signing"]["maximum_validity_days"])
        and issued <= reference + dt.timedelta(minutes=5)
        and reference <= expires,
        "component tuple is expired or has an invalid validity window",
    )
    expected = build_tuple_body(
        policy=policy,
        policy_sha256=policy_sha256,
        records=records,
        runtime_evidence=runtime_evidence,
        source_revision=source_revision,
        owner_authorization_sha256=body["owner_authorization_sha256"],
        issued_at=issued,
        expires_at=expires,
    )
    _require(body == expected, "component tuple no longer matches exact source, policy, or runtime evidence")


def issue_tuple(body: dict[str, Any], *, private_key_payload: bytes, public_key_payload: bytes) -> dict[str, Any]:
    _require(
        set(body) == TUPLE_BODY_KEYS
        and body.get("status") == "SIGNED_PROVIDER_DISABLED_COMPONENT_RELEASE"
        and body.get("provider_enabled") is False
        and body.get("production_runtime_enabled") is False
        and body.get("customer_activation_approved") is False,
        "component tuple body is not eligible for signing",
    )
    private = _private_key(private_key_payload)
    expected_public = private.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    _require(expected_public == public_key_payload, "component private and public keys do not match")
    return {
        "body": body,
        "public_key_sha256": sha256_bytes(public_key_payload),
        "signature_algorithm": "Ed25519",
        "signature_base64": base64.b64encode(private.sign(canonical_json(body))).decode("ascii"),
    }


def verify_tuple(
    payload: bytes,
    public_key_payload: bytes,
    *,
    policy: Mapping[str, Any],
    policy_sha256: str,
    records: Sequence[Mapping[str, Any]],
    runtime_evidence: Mapping[str, Any],
    source_revision: str,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    _require(
        sha256_bytes(public_key_payload) == policy["signing"]["public_key_sha256"],
        "component public key differs from the policy trust root",
    )
    value = strict_json_bytes(payload, label="signed component tuple")
    _require(set(value) == TUPLE_KEYS, "signed component tuple fields drifted")
    _require(
        value["signature_algorithm"] == "Ed25519"
        and value["public_key_sha256"] == sha256_bytes(public_key_payload),
        "signed component tuple trust identity differs",
    )
    _validate_tuple_body(
        value["body"],
        policy=policy,
        policy_sha256=policy_sha256,
        records=records,
        runtime_evidence=runtime_evidence,
        source_revision=source_revision,
        now=now,
    )
    try:
        signature = base64.b64decode(value["signature_base64"], validate=True)
        _public_key(public_key_payload).verify(signature, canonical_json(value["body"]))
    except (ValueError, InvalidSignature) as exc:
        raise ComponentReleaseError("signed component tuple signature is invalid") from exc
    return value


def _read_regular(path: Path, *, label: str, maximum: int, required_mode: int | None = None) -> bytes:
    payload, mode = _stable_payload(path, maximum=maximum, label=label)
    if required_mode is not None:
        _require(mode == required_mode, f"{label} mode must be {required_mode:04o}")
    return payload


def _owner_file(path: Path, *, label: str, maximum: int = 1024 * 1024) -> bytes:
    candidate = path.expanduser().absolute()
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags)
    except OSError as exc:
        raise ComponentReleaseError(f"{label} cannot be opened") from exc
    try:
        info = os.fstat(descriptor)
        _require(
            stat.S_ISREG(info.st_mode)
            and info.st_uid == os.getuid()
            and stat.S_IMODE(info.st_mode) == 0o600
            and 0 < info.st_size <= maximum,
            f"{label} must be an owner-only mode 0600 regular file",
        )
        chunks: list[bytes] = []
        remaining = maximum + 1
        while remaining:
            chunk = os.read(descriptor, min(remaining, 64 * 1024))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        payload = b"".join(chunks)
        after = os.fstat(descriptor)
        _require(
            len(payload) == info.st_size
            and len(payload) <= maximum
            and (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
            == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns),
            f"{label} changed while read",
        )
        return payload
    finally:
        os.close(descriptor)


def _write_new(path: Path, payload: bytes, *, mode: int, owner_parent: bool, label: str) -> Path:
    candidate = path.expanduser().absolute()
    parent = candidate.parent
    parent.mkdir(parents=True, exist_ok=True, mode=0o700 if owner_parent else 0o755)
    parent_info = os.lstat(parent)
    _require(
        stat.S_ISDIR(parent_info.st_mode)
        and not stat.S_ISLNK(parent_info.st_mode)
        and parent_info.st_uid == os.getuid()
        and (not owner_parent or not stat.S_IMODE(parent_info.st_mode) & 0o077)
        and not candidate.exists()
        and not candidate.is_symlink(),
        f"{label} requires a new safe output path",
    )
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags, mode)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(candidate, mode)
    except OSError as exc:
        raise ComponentReleaseError(f"{label} cannot be written") from exc
    return candidate


def _component_sbom(
    policy: Mapping[str, Any],
    payloads: Mapping[PurePosixPath, tuple[bytes, int]],
    records: Sequence[Mapping[str, Any]],
    generated_at: str,
) -> dict[str, Any]:
    lock_path = _path(policy["runtime_evidence"]["linux_lock_path"], label="Linux lock")
    lock = _json_object_bytes(payloads[lock_path][0], label="component Linux lock")
    components = [
        {
            "licenses": [{"expression": item["license_expression"]}],
            "name": item["name"],
            "properties": [{"name": "a1:source_path", "value": item["source_path"]}],
            "type": "application" if item["name"] == policy["component"] else "library",
            "version": item["version"],
        }
        for item in policy["component_licenses"]
    ]
    for name, version in sorted(lock["dependency_versions"].items()):
        license_record = lock["dependency_licenses"][name]
        components.append(
            {
                "licenses": [{"expression": license_record["license_expression"]}],
                "name": name,
                "properties": [
                    {"name": "a1:distribution_state", "value": "hash_locked_container_dependency"},
                    {"name": "a1:license_files", "value": ",".join(license_record["license_files"])},
                    {"name": "a1:source_path", "value": lock_path.as_posix()},
                ],
                "purl": f"pkg:pypi/{name}@{version}",
                "type": "library",
                "version": version,
            }
        )
    components.sort(key=lambda item: (item["name"].casefold(), item["version"]))
    identity = manifest_sha256(records)
    return {
        "$schema": "https://cyclonedx.org/schema/bom-1.6.schema.json",
        "bomFormat": "CycloneDX",
        "components": components,
        "metadata": {
            "component": {
                "name": policy["component"],
                "type": "application",
                "version": policy["component_version"],
            },
            "timestamp": generated_at,
        },
        "serialNumber": f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, f'a1-component:{identity}')}",
        "specVersion": "1.6",
        "version": 1,
    }


def _license_inventory(policy: Mapping[str, Any], sbom: Mapping[str, Any]) -> dict[str, Any]:
    components = []
    for component in sbom["components"]:
        license_value = component["licenses"][0]["expression"]
        components.append(
            {
                "license_expression": license_value,
                "name": component["name"],
                "source_path": next(
                    (
                        item["value"]
                        for item in component.get("properties", [])
                        if item["name"] == "a1:source_path"
                    ),
                    "",
                ),
                "version": component["version"],
            }
        )
    _require(all(item["license_expression"] != "NOASSERTION" for item in components), "component license inventory is incomplete")
    return {
        "component": policy["component"],
        "components": components,
        "license_texts": policy["license_texts"],
        "product": policy["product"],
        "schema_version": 1,
    }


def _boundary_notice(policy: Mapping[str, Any], *, signed: bool, clean: bool) -> bytes:
    distribution = "signed provider-disabled release" if signed and clean else "unsigned candidate"
    holds = "\n".join(f"- `{item}`" for item in policy["customer_activation_holds"])
    return (
        "# A1 Optional Component Installation and Activation Boundary\n\n"
        f"Product: {policy['product']}\n\n"
        f"Component: `{policy['component']}` `{policy['component_version']}`\n\n"
        f"Distribution state: **{distribution}**\n\n"
        "This source bundle is independently updatable from the Odoo, OCA, and A1 addon layers. "
        "Installation does not authorize provider access or production messaging. The tracked runtime remains "
        "provider-disabled and opens no public listener.\n\n"
        "## Customer Activation Holds\n\n"
        f"{holds}\n\n"
        "All A1 Agent and A1 WhatsApp Bridge source is included under LGPL-3.0-only. Exact dependency licenses, "
        "the official GNU license texts, checksums, and the CycloneDX SBOM are included in this archive.\n"
    ).encode()


def _zip_info(name: str, epoch: int, mode: int, *, directory: bool = False) -> zipfile.ZipInfo:
    timestamp = dt.datetime.fromtimestamp(max(epoch, 315532800), tz=dt.timezone.utc)
    info = zipfile.ZipInfo(name, timestamp.timetuple()[:6])
    info.create_system = 3
    info.external_attr = (stat.S_IFDIR | mode if directory else stat.S_IFREG | mode) << 16
    info.compress_type = zipfile.ZIP_STORED if directory else zipfile.ZIP_DEFLATED
    return info


def build_bundle(
    root: Path,
    output: Path,
    *,
    policy_path: Path = DEFAULT_POLICY,
    candidate: bool = False,
    epoch: int | None = None,
) -> dict[str, Any]:
    root = root.resolve()
    policy, policy_raw, policy_sha256 = _read_policy(root, policy_path)
    source = source_payloads(root, policy)
    records = source_records(source)
    runtime = runtime_evidence_from_payloads(source, policy)
    git_status_sha256, clean, revision = _git_state(root, policy)
    public_relative = _path(policy["signing"]["public_key_path"], label="component public key")
    public_key_payload = source[public_relative][0]
    _public_key(public_key_payload)
    _require(
        sha256_bytes(public_key_payload) == policy["signing"]["public_key_sha256"],
        "component source public key differs from the policy trust root",
    )
    tuple_relative = _path(policy["signing"]["tuple_path"], label="component tuple")
    tuple_file = root / tuple_relative
    tuple_payload: bytes | None = None
    if tuple_file.exists() or tuple_file.is_symlink():
        tuple_payload = _read_regular(tuple_file, label="signed component tuple", maximum=MAX_JSON_BYTES, required_mode=0o644)
        verify_tuple(
            tuple_payload,
            public_key_payload,
            policy=policy,
            policy_sha256=policy_sha256,
            records=records,
            runtime_evidence=runtime,
            source_revision=revision,
        )
    holds = []
    if not clean:
        holds.append("working_tree_not_clean")
    if tuple_payload is None:
        holds.append("signed_component_release_tuple_missing")
    ready = clean and tuple_payload is not None
    if holds and not candidate:
        raise ComponentReleaseError(f"component release gates failed: {', '.join(holds)}; use --candidate")
    generated_at = release_datetime(root).isoformat().replace("+00:00", "Z")
    sbom = _component_sbom(policy, source, records, generated_at)
    inventory = _license_inventory(policy, sbom)
    payloads: dict[PurePosixPath, tuple[bytes, int]] = {
        PurePosixPath("source") / path: value for path, value in source.items()
    }
    payloads[SBOM_PATH] = (canonical_json(sbom), 0o644)
    payloads[LICENSE_INVENTORY_PATH] = (canonical_json(inventory), 0o644)
    payloads[NOTICE_PATH] = (_boundary_notice(policy, signed=tuple_payload is not None, clean=clean), 0o644)
    payloads[PUBLIC_KEY_PATH] = (public_key_payload, 0o644)
    if tuple_payload is not None:
        payloads[TUPLE_PATH] = (tuple_payload, 0o644)
    payload_records = [
        {
            "mode": f"{mode:04o}",
            "path": path.as_posix(),
            "sha256": sha256_bytes(payload),
            "size": len(payload),
        }
        for path, (payload, mode) in sorted(payloads.items(), key=lambda item: item[0].as_posix())
    ]
    manifest = {
        "archive_top": policy["archive_top"],
        "artifact_kind": policy["artifact_kind"],
        "bundle_complete": True,
        "candidate_build": not ready,
        "component": policy["component"],
        "component_distribution_ready": ready,
        "component_version": policy["component_version"],
        "customer_activation_approved": False,
        "customer_activation_holds": policy["customer_activation_holds"],
        "generated_at": generated_at,
        "git_status_sha256": git_status_sha256,
        "git_worktree_clean": clean,
        "holds": holds,
        "payload_count": len(payload_records),
        "payloads": payload_records,
        "policy_sha256": policy_sha256,
        "product": policy["product"],
        "production_runtime_enabled": False,
        "provider_enabled": False,
        "release_status": "signed_provider_disabled_release" if ready else "unsigned_candidate",
        "runtime_evidence": runtime,
        "schema_version": 1,
        "signed_tuple_present": tuple_payload is not None,
        "signed_tuple_sha256": sha256_bytes(tuple_payload) if tuple_payload is not None else None,
        "source_file_count": len(records),
        "source_manifest_sha256": manifest_sha256(records),
        "source_revision": revision,
        "source_state_kind": "exact_committed_component_content" if clean else "exact_worktree_component_content",
    }
    manifest_raw = canonical_json(manifest)
    checksummed = {**payloads, MANIFEST_PATH: (manifest_raw, 0o644)}
    checksums = "".join(
        f"{sha256_bytes(payload)}  {path.as_posix()}\n"
        for path, (payload, _mode) in sorted(checksummed.items(), key=lambda item: item[0].as_posix())
    ).encode()
    output = output.expanduser().absolute()
    try:
        output.relative_to(root)
    except ValueError:
        pass
    else:
        raise ComponentReleaseError("component bundle output must be outside the source tree")
    _require(not output.exists() and not output.is_symlink(), "component bundle output must be new")
    output.parent.mkdir(parents=True, exist_ok=True)
    parent_info = os.lstat(output.parent)
    _require(stat.S_ISDIR(parent_info.st_mode) and not stat.S_ISLNK(parent_info.st_mode), "component bundle parent is unsafe")
    temporary = output.with_name(f".{output.name}.tmp")
    _require(not temporary.exists() and not temporary.is_symlink(), "component bundle temporary path exists")
    bundle_epoch = release_epoch(root) if epoch is None else epoch
    try:
        with zipfile.ZipFile(temporary, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            archive.writestr(_zip_info(f"{policy['archive_top']}/", bundle_epoch, 0o755, directory=True), b"")
            for path, (payload, mode) in sorted(checksummed.items(), key=lambda item: item[0].as_posix()):
                archive.writestr(_zip_info(f"{policy['archive_top']}/{path.as_posix()}", bundle_epoch, mode), payload)
            archive.writestr(
                _zip_info(f"{policy['archive_top']}/{CHECKSUM_PATH.as_posix()}", bundle_epoch, 0o644),
                checksums,
            )
        temporary.replace(output)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return {
        "archive": str(output),
        "bundle_sha256": sha256_bytes(output.read_bytes()),
        "component_distribution_ready": ready,
        "customer_activation_approved": False,
        "holds": holds,
        "provider_enabled": False,
        "source_manifest_sha256": manifest["source_manifest_sha256"],
        "status": "PASS_COMPONENT_BUNDLE_BUILD",
    }


def _archive_member(name: str) -> PurePosixPath:
    _require(name.rstrip("/") not in {"", "."}, "component archive member is empty")
    _require("\\" not in name, f"component archive member contains backslash: {name}")
    try:
        return normalized_relative_path(name.rstrip("/"))
    except UnsafeReleasePath as exc:
        raise ComponentReleaseError(f"component archive member is unsafe: {name}") from exc


def _payload_record_map(manifest: Mapping[str, Any]) -> dict[PurePosixPath, dict[str, Any]]:
    records = manifest.get("payloads")
    _require(isinstance(records, list) and manifest.get("payload_count") == len(records), "component payload count is invalid")
    result: dict[PurePosixPath, dict[str, Any]] = {}
    for record in records:
        _require(
            isinstance(record, dict) and set(record) == {"mode", "path", "sha256", "size"},
            "component payload record shape is invalid",
        )
        path = _path(record["path"], label="component payload")
        _require(path not in result, f"component payload is duplicated: {path}")
        _require(
            isinstance(record["sha256"], str)
            and SHA256_RE.fullmatch(record["sha256"])
            and type(record["size"]) is int
            and record["size"] >= 0
            and record["mode"] in {"0644", "0755"},
            f"component payload metadata is invalid: {path}",
        )
        result[path] = record
    return result


def _read_archive(
    archive_path: Path,
    *,
    policy_path: Path,
    root: Path,
    require_signed_release: bool,
) -> tuple[dict[str, Any], dict[PurePosixPath, bytes], dict[PurePosixPath, int], str]:
    policy, policy_raw, policy_sha256 = _read_policy(root, policy_path)
    archive_path = archive_path.expanduser().absolute()
    try:
        archive_payload = _stable_archive_payload(
            archive_path,
            maximum=policy["maximum_uncompressed_bytes"] + 4 * 1024 * 1024,
        )
        archive = zipfile.ZipFile(io.BytesIO(archive_payload))
    except (OSError, zipfile.BadZipFile) as exc:
        raise ComponentReleaseError("component bundle is not a readable ZIP archive") from exc
    with archive:
        infos = archive.infolist()
        _require(len(infos) <= policy["maximum_archive_entries"], "component archive entry limit exceeded")
        _require(
            sum(info.file_size for info in infos) <= policy["maximum_uncompressed_bytes"],
            "component archive uncompressed-size limit exceeded",
        )
        _require(len({info.filename for info in infos}) == len(infos), "component archive has duplicate names")
        tops: set[str] = set()
        directories: set[str] = set()
        files: dict[PurePosixPath, bytes] = {}
        modes: dict[PurePosixPath, int] = {}
        for info in infos:
            member = _archive_member(info.filename)
            tops.add(member.parts[0])
            mode = info.external_attr >> 16
            _require(not info.flag_bits & 0x1, "component archive contains encrypted member")
            if info.is_dir():
                _require(stat.S_ISDIR(mode) and stat.S_IMODE(mode) == 0o755, "component archive directory mode is invalid")
                directories.add(info.filename)
                continue
            _require(
                stat.S_ISREG(mode)
                and stat.S_IMODE(mode) in {0o644, 0o755}
                and len(member.parts) >= 2
                and info.file_size <= policy["maximum_file_bytes"],
                f"component archive member type, mode, or size is invalid: {member}",
            )
            relative = PurePosixPath(*member.parts[1:])
            _require(relative not in files, f"component archive relative member is duplicated: {relative}")
            payload = archive.read(info)
            _require(len(payload) == info.file_size, f"component archive member size changed: {relative}")
            files[relative] = payload
            modes[relative] = stat.S_IMODE(mode)
    _require(tops == {policy["archive_top"]}, "component archive top-level identity is invalid")
    _require(directories == {f"{policy['archive_top']}/"}, "component archive directory set differs")
    _require(REQUIRED_METADATA.issubset(files), "component archive required metadata is missing")
    _require(
        all(modes[path] == 0o644 for path in REQUIRED_METADATA | {CHECKSUM_PATH}),
        "component archive metadata mode differs",
    )
    manifest = strict_json_bytes(files[MANIFEST_PATH], label="component manifest")
    _require(set(manifest) == MANIFEST_KEYS, "component manifest fields drifted")
    _require(
        manifest["schema_version"] == 1
        and manifest["product"] == policy["product"]
        and manifest["component"] == policy["component"]
        and manifest["component_version"] == policy["component_version"]
        and manifest["artifact_kind"] == policy["artifact_kind"]
        and manifest["archive_top"] == policy["archive_top"]
        and manifest["bundle_complete"] is True
        and manifest["policy_sha256"] == policy_sha256
        and manifest["provider_enabled"] is False
        and manifest["production_runtime_enabled"] is False
        and manifest["customer_activation_approved"] is False
        and manifest["customer_activation_holds"] == policy["customer_activation_holds"],
        "component manifest identity or activation boundary is invalid",
    )
    _canonical_timestamp(manifest["generated_at"], label="manifest generated_at")
    _require(
        isinstance(manifest["git_worktree_clean"], bool)
        and isinstance(manifest["candidate_build"], bool)
        and isinstance(manifest["component_distribution_ready"], bool)
        and isinstance(manifest["signed_tuple_present"], bool)
        and isinstance(manifest["source_revision"], str)
        and REVISION_RE.fullmatch(manifest["source_revision"])
        and isinstance(manifest["git_status_sha256"], str)
        and SHA256_RE.fullmatch(manifest["git_status_sha256"]),
        "component manifest source-state metadata is invalid",
    )
    empty_status_sha256 = sha256_bytes(b"")
    _require(
        (manifest["git_worktree_clean"] and manifest["git_status_sha256"] == empty_status_sha256)
        or (not manifest["git_worktree_clean"] and manifest["git_status_sha256"] != empty_status_sha256),
        "component manifest Git cleanliness evidence differs",
    )
    records = _payload_record_map(manifest)
    actual_payloads = set(files) - {MANIFEST_PATH, CHECKSUM_PATH}
    _require(set(records) == actual_payloads, "component manifest/archive payload set differs")
    for path, record in records.items():
        _require(
            len(files[path]) == record["size"]
            and sha256_bytes(files[path]) == record["sha256"]
            and modes[path] == int(record["mode"], 8),
            f"component payload hash, size, or mode differs: {path}",
        )
    checksum_records: dict[PurePosixPath, str] = {}
    try:
        checksum_lines = files[CHECKSUM_PATH].decode("utf-8").splitlines()
    except UnicodeError as exc:
        raise ComponentReleaseError("component checksum manifest is not UTF-8") from exc
    for line in checksum_lines:
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        _require(match is not None, "component checksum manifest line is invalid")
        path = _path(match.group(2), label="component checksum path")
        _require(path not in checksum_records, f"component checksum path is duplicated: {path}")
        checksum_records[path] = match.group(1)
    _require(set(checksum_records) == set(records) | {MANIFEST_PATH}, "component checksum path set differs")
    for path, digest in checksum_records.items():
        _require(sha256_bytes(files[path]) == digest, f"component checksum differs: {path}")
    source: dict[PurePosixPath, tuple[bytes, int]] = {}
    for path, payload in files.items():
        if path.parts and path.parts[0] == "source" and len(path.parts) > 1:
            source_path = PurePosixPath(*path.parts[1:])
            source[source_path] = (payload, modes[path])
    source_record_list = source_records(source)
    required = {_path(value, label="required source path") for value in policy["required_source_paths"]}
    _require(required.issubset(source), "component archive required source is missing")
    _require(
        manifest["source_file_count"] == len(source_record_list)
        and manifest["source_manifest_sha256"] == manifest_sha256(source_record_list)
        and source[_path(policy_path.as_posix(), label="embedded policy")][0] == policy_raw,
        "component source manifest or embedded policy differs",
    )
    allowed_roots = [_path(value, label="source root") for value in policy["source_roots"]]
    _require(
        all(any(path == root_path or root_path in path.parents for root_path in allowed_roots) for path in source)
        and not any(_is_ephemeral(path) for path in source),
        "component archive source path is outside the policy",
    )
    for record in policy["license_texts"]:
        license_path = _path(record["path"], label="license text")
        _require(
            license_path in source and sha256_bytes(source[license_path][0]) == record["sha256"],
            f"component archive license text differs: {license_path}",
        )
    _validate_component_license_sources(source, policy)
    runtime = runtime_evidence_from_payloads(source, policy)
    _require(manifest["runtime_evidence"] == runtime, "component manifest runtime evidence differs")
    sbom = strict_json_bytes(files[SBOM_PATH], label="component SBOM")
    inventory = strict_json_bytes(files[LICENSE_INVENTORY_PATH], label="component license inventory")
    expected_sbom = _component_sbom(policy, source, source_record_list, manifest["generated_at"])
    expected_inventory = _license_inventory(policy, expected_sbom)
    _require(
        files[SBOM_PATH] == canonical_json(expected_sbom)
        and files[LICENSE_INVENTORY_PATH] == canonical_json(expected_inventory)
        and sbom.get("bomFormat") == "CycloneDX"
        and sbom.get("specVersion") == "1.6"
        and sbom.get("metadata", {}).get("component", {}).get("name") == policy["component"]
        and inventory.get("product") == policy["product"]
        and inventory.get("component") == policy["component"]
        and all(item.get("license_expression") != "NOASSERTION" for item in inventory.get("components", [])),
        "component SBOM or license inventory is incomplete",
    )
    public_key_payload = files[PUBLIC_KEY_PATH]
    _public_key(public_key_payload)
    configured_public = _path(policy["signing"]["public_key_path"], label="component public key")
    _require(
        public_key_payload == source[configured_public][0]
        and sha256_bytes(public_key_payload) == policy["signing"]["public_key_sha256"],
        "component archive public key differs from the policy trust root",
    )
    tuple_present = TUPLE_PATH in files
    _require(manifest["signed_tuple_present"] is tuple_present, "component tuple presence differs")
    if tuple_present:
        _require(manifest["signed_tuple_sha256"] == sha256_bytes(files[TUPLE_PATH]), "component tuple hash differs")
        verify_tuple(
            files[TUPLE_PATH],
            public_key_payload,
            policy=policy,
            policy_sha256=policy_sha256,
            records=source_record_list,
            runtime_evidence=runtime,
            source_revision=manifest["source_revision"],
        )
    else:
        _require(manifest["signed_tuple_sha256"] is None, "component missing tuple has a hash")
    _require(
        files[NOTICE_PATH]
        == _boundary_notice(policy, signed=tuple_present, clean=manifest["git_worktree_clean"]),
        "component installation and activation boundary notice differs",
    )
    ready = tuple_present and manifest["git_worktree_clean"] is True
    _require(
        manifest["component_distribution_ready"] is ready
        and manifest["candidate_build"] is (not ready)
        and manifest["release_status"]
        == ("signed_provider_disabled_release" if ready else "unsigned_candidate")
        and manifest["source_state_kind"]
        == ("exact_committed_component_content" if manifest["git_worktree_clean"] else "exact_worktree_component_content"),
        "component release state is internally inconsistent",
    )
    expected_holds = []
    if manifest["git_worktree_clean"] is not True:
        expected_holds.append("working_tree_not_clean")
    if not tuple_present:
        expected_holds.append("signed_component_release_tuple_missing")
    _require(manifest["holds"] == expected_holds, "component release holds differ")
    if require_signed_release:
        _require(ready and not expected_holds, "component bundle is valid but not a signed release")
    return manifest, files, modes, sha256_bytes(archive_payload)


def validate_bundle(
    archive_path: Path,
    *,
    root: Path = ROOT,
    policy_path: Path = DEFAULT_POLICY,
    require_signed_release: bool = False,
) -> dict[str, Any]:
    manifest, files, _modes, bundle_sha256 = _read_archive(
        archive_path,
        policy_path=policy_path,
        root=root.resolve(),
        require_signed_release=require_signed_release,
    )
    return {
        "archive": str(archive_path.resolve()),
        "bundle_sha256": bundle_sha256,
        "component": manifest["component"],
        "component_distribution_ready": manifest["component_distribution_ready"],
        "component_version": manifest["component_version"],
        "customer_activation_approved": False,
        "file_count": len(files),
        "holds": manifest["holds"],
        "provider_enabled": False,
        "release_status": manifest["release_status"],
        "signed_tuple_sha256": manifest["signed_tuple_sha256"],
        "source_manifest_sha256": manifest["source_manifest_sha256"],
        "source_revision": manifest["source_revision"],
        "status": "PASS_COMPONENT_BUNDLE",
    }


def inspect_release_state(root: Path = ROOT, policy_path: Path = DEFAULT_POLICY) -> dict[str, Any]:
    root = root.resolve()
    policy, _policy_raw, policy_sha256 = _read_policy(root, policy_path)
    source = source_payloads(root, policy)
    records = source_records(source)
    runtime = runtime_evidence_from_payloads(source, policy)
    git_status_sha256, clean, revision = _git_state(root, policy)
    public_path = _path(policy["signing"]["public_key_path"], label="component public key")
    public_payload = source[public_path][0]
    _public_key(public_payload)
    _require(
        sha256_bytes(public_payload) == policy["signing"]["public_key_sha256"],
        "component source public key differs from the policy trust root",
    )
    tuple_path = root / _path(policy["signing"]["tuple_path"], label="component tuple")
    tuple_present = tuple_path.exists() or tuple_path.is_symlink()
    if tuple_present:
        tuple_payload = _read_regular(
            tuple_path,
            label="signed component tuple",
            maximum=MAX_JSON_BYTES,
            required_mode=0o644,
        )
        verify_tuple(
            tuple_payload,
            public_payload,
            policy=policy,
            policy_sha256=policy_sha256,
            records=records,
            runtime_evidence=runtime,
            source_revision=revision,
        )
    holds = []
    if not clean:
        holds.append("working_tree_not_clean")
    if not tuple_present:
        holds.append("signed_component_release_tuple_missing")
    return {
        "component": policy["component"],
        "component_distribution_ready": clean and tuple_present,
        "component_version": policy["component_version"],
        "customer_activation_approved": False,
        "git_status_sha256": git_status_sha256,
        "git_worktree_clean": clean,
        "holds": holds,
        "policy_sha256": policy_sha256,
        "production_runtime_enabled": False,
        "provider_enabled": False,
        "runtime_evidence": runtime,
        "signed_tuple_present": tuple_present,
        "source_file_count": len(records),
        "source_manifest_sha256": manifest_sha256(records),
        "source_revision": revision,
        "status": "PASS_COMPONENT_RELEASE_STATE",
    }


def restore_bundle(
    archive_path: Path,
    destination: Path,
    *,
    root: Path = ROOT,
    policy_path: Path = DEFAULT_POLICY,
    require_signed_release: bool = False,
) -> dict[str, Any]:
    manifest, files, modes, _bundle_sha256 = _read_archive(
        archive_path,
        policy_path=policy_path,
        root=root.resolve(),
        require_signed_release=require_signed_release,
    )
    _restore_payloads(destination, files=files, modes=modes)
    restored_records = source_records(
        {
            PurePosixPath(*path.parts[1:]): (files[path], modes[path])
            for path in files
            if path.parts and path.parts[0] == "source" and len(path.parts) > 1
        }
    )
    _require(
        manifest_sha256(restored_records) == manifest["source_manifest_sha256"],
        "component restored source manifest differs",
    )
    return {
        "component_distribution_ready": manifest["component_distribution_ready"],
        "destination": str(destination.expanduser().absolute()),
        "file_count": len(files),
        "source_manifest_sha256": manifest["source_manifest_sha256"],
        "status": "PASS_COMPONENT_BUNDLE_RESTORE",
    }


def _restore_payloads(
    destination: Path,
    *,
    files: Mapping[PurePosixPath, bytes],
    modes: Mapping[PurePosixPath, int],
) -> None:
    destination = destination.expanduser().absolute()
    _require(not destination.exists() and not destination.is_symlink(), "component restore destination must be new")
    parent = destination.parent
    parent_info = os.lstat(parent)
    _require(
        stat.S_ISDIR(parent_info.st_mode) and not stat.S_ISLNK(parent_info.st_mode) and parent_info.st_uid == os.getuid(),
        "component restore parent is unsafe",
    )
    temporary = destination.with_name(f".{destination.name}.restore-{os.getpid()}")
    _require(not temporary.exists() and not temporary.is_symlink(), "component restore temporary path exists")
    temporary.mkdir(mode=0o755)
    try:
        for path in sorted(files, key=str):
            target = temporary.joinpath(*path.parts)
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
            _write_new(target, files[path], mode=modes[path], owner_parent=False, label=f"component restore {path}")
        temporary.replace(destination)
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise


def generate_keypair(private_path: Path, public_path: Path) -> tuple[Path, Path]:
    key = Ed25519PrivateKey.generate()
    private_payload = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    public_payload = key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    private = _write_new(private_path, private_payload, mode=0o600, owner_parent=True, label="component private key")
    try:
        public = _write_new(public_path, public_payload, mode=0o644, owner_parent=False, label="component public key")
    except Exception:
        private.unlink(missing_ok=True)
        raise
    return private, public


def _timestamp(value: str) -> dt.datetime:
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("timestamp must be ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise argparse.ArgumentTypeError("timestamp must include timezone")
    return parsed


def _issue_from_files(args: argparse.Namespace) -> dict[str, Any]:
    root = args.root.resolve()
    policy, _raw, policy_sha256 = _read_policy(root, args.policy)
    source = source_payloads(root, policy)
    records = source_records(source)
    runtime = runtime_evidence_from_payloads(source, policy)
    _status_hash, clean, revision = _git_state(root, policy)
    _require(clean, "component tuple issuance requires a clean worktree")
    configured_public = root / _path(policy["signing"]["public_key_path"], label="component public key")
    configured_payload = _read_regular(
        configured_public,
        label="configured component public key",
        maximum=16 * 1024,
        required_mode=0o644,
    )
    supplied_public = _read_regular(
        args.public_key,
        label="component public key",
        maximum=16 * 1024,
        required_mode=0o644,
    )
    _require(supplied_public == configured_payload, "component public key does not match policy")
    _require(
        sha256_bytes(supplied_public) == policy["signing"]["public_key_sha256"],
        "component public key differs from the policy trust root",
    )
    authorization = _owner_file(args.authorization, label="component owner authorization")
    body = build_tuple_body(
        policy=policy,
        policy_sha256=policy_sha256,
        records=records,
        runtime_evidence=runtime,
        source_revision=revision,
        owner_authorization_sha256=sha256_bytes(authorization),
        issued_at=args.issued_at,
        expires_at=args.expires_at,
    )
    value = issue_tuple(
        body,
        private_key_payload=_owner_file(args.private_key, label="component private key", maximum=16 * 1024),
        public_key_payload=supplied_public,
    )
    output = _write_new(
        args.output,
        canonical_json(value),
        mode=0o644,
        owner_parent=False,
        label="signed component tuple",
    )
    verify_tuple(
        output.read_bytes(),
        supplied_public,
        policy=policy,
        policy_sha256=policy_sha256,
        records=records,
        runtime_evidence=runtime,
        source_revision=revision,
    )
    return {"output": str(output), "status": body["status"], "tuple_sha256": sha256_bytes(output.read_bytes())}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--policy", type=Path, default=DEFAULT_POLICY)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("inspect")
    build = commands.add_parser("build")
    build.add_argument("--output", type=Path, required=True)
    build.add_argument("--candidate", action="store_true")
    build.add_argument("--epoch", type=int)
    validate = commands.add_parser("validate")
    validate.add_argument("bundle", type=Path)
    validate.add_argument("--require-signed-release", action="store_true")
    restore = commands.add_parser("restore")
    restore.add_argument("bundle", type=Path)
    restore.add_argument("--destination", type=Path, required=True)
    restore.add_argument("--require-signed-release", action="store_true")
    keygen = commands.add_parser("keygen")
    keygen.add_argument("--private-key", type=Path, required=True)
    keygen.add_argument("--public-key", type=Path, required=True)
    issue = commands.add_parser("issue")
    issue.add_argument("--private-key", type=Path, required=True)
    issue.add_argument("--public-key", type=Path, required=True)
    issue.add_argument("--authorization", type=Path, required=True)
    issue.add_argument("--output", type=Path, required=True)
    issue.add_argument("--issued-at", type=_timestamp, required=True)
    issue.add_argument("--expires-at", type=_timestamp, required=True)
    issue.add_argument("--acknowledge-customer-activation-holds", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "inspect":
            result = inspect_release_state(args.root, args.policy)
        elif args.command == "build":
            result = build_bundle(
                args.root,
                args.output,
                policy_path=args.policy,
                candidate=args.candidate,
                epoch=args.epoch,
            )
        elif args.command == "validate":
            result = validate_bundle(
                args.bundle,
                root=args.root,
                policy_path=args.policy,
                require_signed_release=args.require_signed_release,
            )
        elif args.command == "restore":
            result = restore_bundle(
                args.bundle,
                args.destination,
                root=args.root,
                policy_path=args.policy,
                require_signed_release=args.require_signed_release,
            )
        elif args.command == "keygen":
            private, public = generate_keypair(args.private_key, args.public_key)
            result = {
                "private_key": str(private),
                "public_key": str(public),
                "public_key_sha256": sha256_bytes(public.read_bytes()),
                "status": "PASS_COMPONENT_KEYGEN",
            }
        else:
            _require(
                args.acknowledge_customer_activation_holds is True,
                "--acknowledge-customer-activation-holds is required",
            )
            result = _issue_from_files(args)
    except (ComponentReleaseError, OSError, zipfile.BadZipFile) as exc:
        print(f"[A1 component release] FAIL: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
