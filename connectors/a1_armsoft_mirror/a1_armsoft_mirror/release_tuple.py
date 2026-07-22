"""Signed, customer-bound release tuples for the optional Armsoft mirror."""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import os
import re
import stat
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .canonical import canonical_json, digest
from .contract import MirrorContract
from .errors import ContractError
from .linux_certification import connector_tree_sha256, load_linux_certification_lock
from .principal import profile_binding_sha256
from .source import SqlSourceProfile

COMPONENT_TUPLE = MappingProxyType(
    {
        "addon": "a1_suite_armsoft_trace:19.0.0.1.0",
        "connector": "a1_armsoft_mirror:0.10.0",
        "service": "a1_armsoft_mcp:0.1.0",
    }
)
MAX_TUPLE_BYTES = 512 * 1024
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
REVISION_RE = re.compile(r"[0-9a-f]{40}\Z")
BODY_KEYS = frozenset(
    {
        "approval_scope",
        "component_tuple",
        "connector_tree_sha256",
        "distribution_file_count",
        "distribution_manifest_sha256",
        "expires_at",
        "h2_catalog_set_sha256",
        "h2_item_set_sha256",
        "issued_at",
        "linux_certification_lock_sha256",
        "mirror_contract_sha256",
        "odbc_driver_license_evidence_sha256",
        "odbc_driver_name",
        "odbc_driver_package_sha256",
        "odbc_driver_version",
        "production_release_approved",
        "profile_binding_sha256",
        "schema_version",
        "source_database_identity_sha256",
        "source_product",
        "source_revision",
        "source_schema_sha256",
        "source_version",
        "status",
    }
)
RUNTIME_ROOTS = (
    "connectors/a1_armsoft_mirror",
    "services/a1_armsoft_mcp",
    "addons_a1/a1_suite_armsoft_trace",
    "packaging/armsoft_linux_cert",
)
RUNTIME_FILES = (
    "packaging/systemd/a1-suite-armsoft-daily.service",
    "packaging/systemd/a1-suite-armsoft-daily.timer",
    "packaging/systemd/a1-suite-armsoft-gateway.service",
    "packaging/systemd/a1-suite-armsoft-mirror.env.example",
    "packaging/systemd/a1-suite-armsoft-online-enqueue.service",
    "packaging/systemd/a1-suite-armsoft-online-enqueue.timer",
    "packaging/systemd/a1-suite-armsoft-online-application-worker.service",
    "packaging/systemd/a1-suite-armsoft-online-application-worker.timer",
    "packaging/systemd/a1-suite-armsoft-online-profile.example.json",
    "packaging/systemd/a1-suite-armsoft-online-document-profile.example.json",
    "packaging/systemd/a1-suite-armsoft-hybrid-route-authority.example.json",
    "packaging/systemd/a1-suite-armsoft-hybrid-trace-policy.example.json",
    "packaging/systemd/a1-suite-armsoft-online-schedule.example.json",
    "packaging/systemd/a1-suite-armsoft-online-source-selection.example.json",
    "packaging/systemd/a1-suite-armsoft-online-worker.service",
    "packaging/systemd/a1-suite-armsoft-online-worker.timer",
    "packaging/systemd/a1-suite-armsoft-online.env.example",
    "packaging/systemd/a1-suite-armsoft-source-selection.example.json",
    "packaging/systemd/a1-suite-armsoft-worker.service",
    "packaging/systemd/a1-suite-armsoft-worker.timer",
    "release/armsoft_mirror_development.yml",
    "scripts/armsoft_gate_evidence.py",
    "scripts/armsoft_release_tuple.py",
    "scripts/armsoft_online_activation.py",
    "scripts/armsoft_hybrid_route_authority.py",
    "scripts/armsoft_hybrid_trace_policy.py",
    "scripts/armsoft_sql_principal.py",
    "scripts/armsoft_sync_activation.py",
    "scripts/build_armsoft_trace_h2_packet.py",
    "scripts/run_armsoft_linux_certification.py",
    "scripts/validate_armsoft_mirror.py",
    "scripts/validate_armsoft_online_api.py",
    "data/governance/armsoft_source_modes_v1.json",
    "data/review/armsoft_trace_h2_manifest.json",
    "data/review/armsoft_trace_h2_review.csv",
    "data/review/armsoft_trace_h2_signoff_template.json",
)


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("Armsoft release tuple contains a duplicate JSON key")
        result[key] = value
    return result


def _canonical_timestamp(value: Any, *, field: str) -> dt.datetime:
    if not isinstance(value, str):
        raise ContractError(f"Armsoft release tuple {field} is invalid")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractError(f"Armsoft release tuple {field} is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ContractError(f"Armsoft release tuple {field} lacks a timezone")
    normalized = parsed.astimezone(dt.timezone.utc).replace(microsecond=0)
    if value != normalized.isoformat().replace("+00:00", "Z"):
        raise ContractError(f"Armsoft release tuple {field} is not canonical UTC")
    return normalized


def _distribution_root(path: Path) -> Path:
    expanded = path.expanduser()
    if not expanded.is_absolute():
        raise ContractError("Armsoft release distribution root must be absolute")
    candidate = Path(os.path.abspath(str(expanded)))
    try:
        info = os.lstat(candidate)
    except OSError as exc:
        raise ContractError("Armsoft release distribution root cannot be inspected") from exc
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
        raise ContractError("Armsoft release distribution root is invalid or symbolic")
    return candidate


def _safe_runtime_files(root: Path) -> list[Path]:
    base = _distribution_root(root)
    paths: list[Path] = []
    for relative in RUNTIME_ROOTS:
        candidate = base / relative
        try:
            info = os.lstat(candidate)
        except OSError as exc:
            raise ContractError(f"Armsoft release runtime root is missing: {relative}") from exc
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            raise ContractError(f"Armsoft release runtime root is missing or symbolic: {relative}")
        for path in candidate.rglob("*"):
            try:
                child = os.lstat(path)
            except OSError as exc:
                raise ContractError("Armsoft release runtime tree changed during inspection") from exc
            if stat.S_ISLNK(child.st_mode):
                raise ContractError("Armsoft release runtime tree contains a symbolic link")
            if stat.S_ISREG(child.st_mode):
                paths.append(path)
            elif not stat.S_ISDIR(child.st_mode):
                raise ContractError("Armsoft release runtime tree contains a non-regular file")
    for relative in RUNTIME_FILES:
        candidate = base / relative
        try:
            info = os.lstat(candidate)
        except OSError as exc:
            raise ContractError(f"Armsoft release runtime file is missing: {relative}") from exc
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
            raise ContractError(f"Armsoft release runtime file is missing or symbolic: {relative}")
        paths.append(candidate)
    filtered = {
        path for path in paths if "__pycache__" not in path.parts and path.suffix != ".pyc" and path.name != ".DS_Store"
    }
    return sorted(filtered, key=lambda path: path.relative_to(base).as_posix())


def _stable_file_record(path: Path, *, base: Path) -> dict[str, Any]:
    try:
        before = os.lstat(path)
        payload = path.read_bytes()
        after = os.lstat(path)
    except OSError as exc:
        raise ContractError("Armsoft release runtime file cannot be hashed") from exc
    identity_before = (
        before.st_dev,
        before.st_ino,
        before.st_mode,
        before.st_size,
        before.st_mtime_ns,
    )
    identity_after = (
        after.st_dev,
        after.st_ino,
        after.st_mode,
        after.st_size,
        after.st_mtime_ns,
    )
    if (
        stat.S_ISLNK(after.st_mode)
        or not stat.S_ISREG(after.st_mode)
        or identity_before != identity_after
        or len(payload) != after.st_size
    ):
        raise ContractError("Armsoft release runtime file changed while it was hashed")
    return {
        "path": path.relative_to(base).as_posix(),
        "sha256": hashlib.sha256(payload).hexdigest(),
        "size": len(payload),
    }


def distribution_manifest(root: Path) -> list[dict[str, Any]]:
    base = _distribution_root(root)
    return [_stable_file_record(path, base=base) for path in _safe_runtime_files(base)]


def distribution_manifest_sha256(root: Path) -> str:
    return digest(distribution_manifest(root))


def _h2_identity(root: Path) -> tuple[str, str]:
    path = root / "data/review/armsoft_trace_h2_manifest.json"
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_strict_object)
    except ContractError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ContractError("Armsoft H2 manifest cannot be loaded for release") from exc
    if (
        not isinstance(manifest, dict)
        or manifest.get("schema_version") != 1
        or manifest.get("status") != "PENDING_H2"
        or manifest.get("release_effect") != "HOLD"
        or manifest.get("module") != "a1_suite_armsoft_trace"
        or manifest.get("module_version") != "19.0.0.1.0"
        or manifest.get("item_count") != 252
        or manifest.get("language_counts") != {"hy": 126, "ru": 126}
    ):
        raise ContractError("Armsoft H2 release manifest identity is invalid")
    catalog_sha256 = manifest.get("catalog_set_sha256")
    item_sha256 = manifest.get("item_set_sha256")
    if not isinstance(catalog_sha256, str) or not SHA256_RE.fullmatch(catalog_sha256):
        raise ContractError("Armsoft H2 catalog identity is invalid")
    if not isinstance(item_sha256, str) or not SHA256_RE.fullmatch(item_sha256):
        raise ContractError("Armsoft H2 item identity is invalid")
    return catalog_sha256, item_sha256


def build_release_body(
    *,
    profile: SqlSourceProfile,
    distribution_root: Path,
    source_revision: str,
    odbc_driver_name: str,
    odbc_driver_version: str,
    odbc_driver_package_sha256: str,
    odbc_driver_license_evidence_sha256: str,
    issued_at: dt.datetime,
    expires_at: dt.datetime,
    contract: MirrorContract | None = None,
) -> dict[str, Any]:
    active_contract = contract or MirrorContract.load()
    if (
        issued_at.tzinfo is None
        or issued_at.utcoffset() is None
        or expires_at.tzinfo is None
        or expires_at.utcoffset() is None
    ):
        raise ContractError("Armsoft release tuple timestamps lack a timezone")
    issued = issued_at.astimezone(dt.timezone.utc).replace(microsecond=0)
    expires = expires_at.astimezone(dt.timezone.utc).replace(microsecond=0)
    if not issued < expires <= issued + dt.timedelta(days=366):
        raise ContractError("Armsoft release tuple validity window is invalid")
    if not REVISION_RE.fullmatch(source_revision):
        raise ContractError("Armsoft release tuple source revision is invalid")
    if (
        not isinstance(odbc_driver_name, str)
        or not 1 <= len(odbc_driver_name.strip()) <= 128
        or not isinstance(odbc_driver_version, str)
        or not 1 <= len(odbc_driver_version.strip()) <= 128
        or not isinstance(odbc_driver_package_sha256, str)
        or not SHA256_RE.fullmatch(odbc_driver_package_sha256)
        or not isinstance(odbc_driver_license_evidence_sha256, str)
        or not SHA256_RE.fullmatch(odbc_driver_license_evidence_sha256)
    ):
        raise ContractError("Armsoft release tuple ODBC driver identity is invalid")
    root = _distribution_root(distribution_root)
    manifest = distribution_manifest(root)
    catalog_sha256, item_sha256 = _h2_identity(root)
    _linux_lock, linux_lock_sha256 = load_linux_certification_lock(
        root / "packaging/armsoft_linux_cert/lock.json",
        root / "packaging/armsoft_linux_cert/lock.sha256",
    )
    body = {
        "schema_version": 1,
        "status": "APPROVED_CONNECTOR_RELEASE",
        "approval_scope": "customer_bound_read_only_armsoft_source_mirror",
        "production_release_approved": True,
        "issued_at": issued.isoformat().replace("+00:00", "Z"),
        "expires_at": expires.isoformat().replace("+00:00", "Z"),
        "source_revision": source_revision,
        "profile_binding_sha256": profile_binding_sha256(profile),
        "source_product": profile.source_product,
        "source_version": profile.source_version,
        "source_database_identity_sha256": profile.source_database_identity_sha256,
        "source_schema_sha256": profile.source_schema_sha256,
        "mirror_contract_sha256": active_contract.digest,
        "odbc_driver_name": odbc_driver_name.strip(),
        "odbc_driver_version": odbc_driver_version.strip(),
        "odbc_driver_package_sha256": odbc_driver_package_sha256,
        "odbc_driver_license_evidence_sha256": odbc_driver_license_evidence_sha256,
        "component_tuple": dict(COMPONENT_TUPLE),
        "connector_tree_sha256": connector_tree_sha256(root / "connectors/a1_armsoft_mirror"),
        "distribution_file_count": len(manifest),
        "distribution_manifest_sha256": digest(manifest),
        "h2_catalog_set_sha256": catalog_sha256,
        "h2_item_set_sha256": item_sha256,
        "linux_certification_lock_sha256": linux_lock_sha256,
    }
    validate_release_body(
        body,
        profile=profile,
        distribution_root=root,
        contract=active_contract,
        now=issued,
    )
    return body


def validate_release_body(
    body: Mapping[str, Any],
    *,
    profile: SqlSourceProfile,
    distribution_root: Path,
    contract: MirrorContract | None = None,
    now: dt.datetime | None = None,
) -> None:
    active_contract = contract or MirrorContract.load()
    if not isinstance(body, Mapping) or set(body) != BODY_KEYS:
        raise ContractError("Armsoft release tuple body shape is invalid")
    root = _distribution_root(distribution_root)
    manifest = distribution_manifest(root)
    catalog_sha256, item_sha256 = _h2_identity(root)
    _linux_lock, linux_lock_sha256 = load_linux_certification_lock(
        root / "packaging/armsoft_linux_cert/lock.json",
        root / "packaging/armsoft_linux_cert/lock.sha256",
    )
    if (
        type(body["schema_version"]) is not int
        or body["schema_version"] != 1
        or body["status"] != "APPROVED_CONNECTOR_RELEASE"
        or body["approval_scope"] != "customer_bound_read_only_armsoft_source_mirror"
        or body["production_release_approved"] is not True
        or body["component_tuple"] != dict(COMPONENT_TUPLE)
        or body["profile_binding_sha256"] != profile_binding_sha256(profile)
        or body["source_product"] != profile.source_product
        or body["source_version"] != profile.source_version
        or body["source_database_identity_sha256"] != profile.source_database_identity_sha256
        or body["source_schema_sha256"] != profile.source_schema_sha256
        or body["mirror_contract_sha256"] != active_contract.digest
        or body["connector_tree_sha256"] != connector_tree_sha256(root / "connectors/a1_armsoft_mirror")
        or body["distribution_file_count"] != len(manifest)
        or body["distribution_manifest_sha256"] != digest(manifest)
        or body["h2_catalog_set_sha256"] != catalog_sha256
        or body["h2_item_set_sha256"] != item_sha256
        or body["linux_certification_lock_sha256"] != linux_lock_sha256
        or not isinstance(body["odbc_driver_name"], str)
        or not 1 <= len(body["odbc_driver_name"].strip()) <= 128
        or body["odbc_driver_name"] != body["odbc_driver_name"].strip()
        or not isinstance(body["odbc_driver_version"], str)
        or not 1 <= len(body["odbc_driver_version"].strip()) <= 128
        or body["odbc_driver_version"] != body["odbc_driver_version"].strip()
        or not isinstance(body["source_revision"], str)
        or not REVISION_RE.fullmatch(body["source_revision"])
    ):
        raise ContractError("Armsoft release tuple identity is invalid")
    for field in (
        "profile_binding_sha256",
        "source_database_identity_sha256",
        "source_schema_sha256",
        "mirror_contract_sha256",
        "connector_tree_sha256",
        "distribution_manifest_sha256",
        "h2_catalog_set_sha256",
        "h2_item_set_sha256",
        "linux_certification_lock_sha256",
        "odbc_driver_package_sha256",
        "odbc_driver_license_evidence_sha256",
    ):
        if not isinstance(body[field], str) or not SHA256_RE.fullmatch(body[field]):
            raise ContractError("Armsoft release tuple contains an invalid digest")
    if (
        isinstance(body["distribution_file_count"], bool)
        or not isinstance(body["distribution_file_count"], int)
        or body["distribution_file_count"] <= 0
    ):
        raise ContractError("Armsoft release tuple file count is invalid")
    issued = _canonical_timestamp(body["issued_at"], field="issued_at")
    expires = _canonical_timestamp(body["expires_at"], field="expires_at")
    current = now or dt.datetime.now(dt.timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ContractError("Armsoft release tuple validation time lacks a timezone")
    current = current.astimezone(dt.timezone.utc)
    if not issued <= current < expires <= issued + dt.timedelta(days=366):
        raise ContractError("Armsoft release tuple is outside its validity window")


def issue_release_tuple(
    body: dict[str, Any],
    private_key_payload: bytes,
    *,
    profile: SqlSourceProfile,
    distribution_root: Path,
    contract: MirrorContract | None = None,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    validate_release_body(
        body,
        profile=profile,
        distribution_root=distribution_root,
        contract=contract,
        now=now,
    )
    try:
        private_key = serialization.load_pem_private_key(private_key_payload, password=None)
    except (TypeError, ValueError) as exc:
        raise ContractError("Armsoft release private key is invalid") from exc
    if not isinstance(private_key, Ed25519PrivateKey):
        raise ContractError("Armsoft release key must be Ed25519")
    public_raw = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    signature = private_key.sign(canonical_json(body).encode("utf-8"))
    return {
        "body": body,
        "signature": {
            "algorithm": "Ed25519",
            "public_key_sha256": hashlib.sha256(public_raw).hexdigest(),
            "value": base64.b64encode(signature).decode("ascii"),
        },
    }


def load_release_tuple_bytes(
    payload: bytes,
    *,
    public_key_payload: bytes,
    profile: SqlSourceProfile,
    distribution_root: Path,
    contract: MirrorContract | None = None,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    if not 0 < len(payload) <= MAX_TUPLE_BYTES:
        raise ContractError("Armsoft release tuple size is invalid")
    try:
        text = payload.decode("utf-8")
        receipt = json.loads(text, object_pairs_hook=_strict_object)
    except ContractError:
        raise
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ContractError("Armsoft release tuple cannot be parsed") from exc
    if not isinstance(receipt, dict) or set(receipt) != {"body", "signature"}:
        raise ContractError("Armsoft release tuple shape is invalid")
    body = receipt["body"]
    signature = receipt["signature"]
    if not isinstance(signature, dict) or set(signature) != {"algorithm", "public_key_sha256", "value"}:
        raise ContractError("Armsoft release tuple signature shape is invalid")
    validate_release_body(
        body,
        profile=profile,
        distribution_root=distribution_root,
        contract=contract,
        now=now,
    )
    try:
        public_key = serialization.load_pem_public_key(public_key_payload)
    except (TypeError, ValueError) as exc:
        raise ContractError("Armsoft release public key is invalid") from exc
    if not isinstance(public_key, Ed25519PublicKey) or signature["algorithm"] != "Ed25519":
        raise ContractError("Armsoft release signature algorithm is invalid")
    public_raw = public_key.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    if signature["public_key_sha256"] != hashlib.sha256(public_raw).hexdigest():
        raise ContractError("Armsoft release tuple is bound to another public key")
    try:
        signature_bytes = base64.b64decode(signature["value"], validate=True)
        public_key.verify(signature_bytes, canonical_json(body).encode("utf-8"))
    except (TypeError, ValueError, InvalidSignature) as exc:
        raise ContractError("Armsoft release tuple signature is invalid") from exc
    if text != canonical_json(receipt) + "\n":
        raise ContractError("Armsoft release tuple is not canonical JSON")
    return receipt


def generate_release_keypair() -> tuple[bytes, bytes]:
    private_key = Ed25519PrivateKey.generate()
    return (
        private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ),
        private_key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ),
    )


def tuple_sha256(receipt: Mapping[str, Any]) -> str:
    return hashlib.sha256((canonical_json(receipt) + "\n").encode("utf-8")).hexdigest()


__all__ = [
    "COMPONENT_TUPLE",
    "build_release_body",
    "distribution_manifest",
    "distribution_manifest_sha256",
    "generate_release_keypair",
    "issue_release_tuple",
    "load_release_tuple_bytes",
    "tuple_sha256",
    "validate_release_body",
]
