"""Signed, profile-bound activation receipts for scheduled synchronization."""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import os
import re
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .canonical import canonical_json, digest
from .contract import MirrorContract
from .errors import ContractError
from .gate_evidence import (
    evidence_sha256,
    parse_canonical_evidence,
    validate_h2_receipt,
    validate_native_linux_receipt,
    validate_profile_gate_receipt,
)
from .linux_certification import connector_tree_sha256
from .principal import load_principal_receipt, profile_binding_sha256
from .profile_admission import load_profile_admission_evidence
from .release_tuple import COMPONENT_TUPLE, load_release_tuple_bytes
from .repository import MirrorRepository
from .source import SqlSourceProfile
from .source_modes import (
    DATABASE_MIRROR,
    ResolvedSourceSelection,
    require_admitted_source_selection,
    source_selection_binding,
)

SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
SAFE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
MAX_EVIDENCE_BYTES = 4 * 1024 * 1024
MAX_RECEIPT_BYTES = 128 * 1024
MAX_VALIDITY = dt.timedelta(days=366)
EVIDENCE_KEYS = frozenset(
    {
        "approved_source_rights_sha256",
        "armenian_russian_h2_sha256",
        "connector_release_public_key_sha256",
        "native_linux_runtime_sha256",
        "profile_admission_receipt_file_sha256",
        "profile_admission_request_file_sha256",
        "production_h5_sha256",
        "read_only_principal_sha256",
        "signed_connector_tuple_sha256",
    }
)
BODY_KEYS = frozenset(
    {
        "approval_scope",
        "baseline_gate_count",
        "baseline_gate_set_sha256",
        "baseline_reconciliation_sha256",
        "baseline_run_id",
        "baseline_snapshot_sha256",
        "component_tuple",
        "evidence",
        "expires_at",
        "issued_at",
        "mirror_contract_sha256",
        "mirror_version",
        "profile_binding_sha256",
        "schema_version",
        "source_database_identity_sha256",
        "source_schema_sha256",
        "source_selection",
        "status",
    }
)


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("Armsoft activation JSON contains a duplicate object key")
        result[key] = value
    return result


def _utc_timestamp(value: str, *, field: str) -> dt.datetime:
    if not isinstance(value, str):
        raise ContractError(f"Armsoft activation {field} is invalid")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractError(f"Armsoft activation {field} is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ContractError(f"Armsoft activation {field} lacks a timezone")
    normalized = parsed.astimezone(dt.timezone.utc).replace(microsecond=0)
    if value != normalized.isoformat().replace("+00:00", "Z"):
        raise ContractError(f"Armsoft activation {field} is not canonical UTC")
    return normalized


def _read_owner_file(path: Path, *, label: str, maximum: int) -> bytes:
    expanded = Path(path).expanduser()
    if not expanded.is_absolute():
        raise ContractError(f"{label} path must be absolute")
    candidate = Path(os.path.abspath(str(expanded)))
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(candidate, flags)
    except OSError as exc:
        raise ContractError(f"{label} cannot be opened") from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != os.getuid()
            or stat.S_IMODE(before.st_mode) != 0o600
            or not 0 < before.st_size <= maximum
        ):
            raise ContractError(f"{label} must be an owner-only mode 0600 regular file")
        chunks: list[bytes] = []
        remaining = maximum + 1
        while remaining:
            chunk = os.read(descriptor, min(64 * 1024, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        payload = b"".join(chunks)
        after = os.fstat(descriptor)
        if len(payload) > maximum or (
            before.st_dev,
            before.st_ino,
            before.st_size,
            before.st_mtime_ns,
        ) != (
            after.st_dev,
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
        ):
            raise ContractError(f"{label} changed while it was read")
        return payload
    finally:
        os.close(descriptor)


def _write_new_owner_file(path: Path, payload: bytes, *, label: str) -> Path:
    expanded = Path(path).expanduser()
    if not expanded.is_absolute():
        raise ContractError(f"{label} path must be absolute")
    candidate = Path(os.path.abspath(str(expanded)))
    try:
        parent = os.lstat(candidate.parent)
    except OSError as exc:
        raise ContractError(f"{label} parent cannot be inspected") from exc
    if (
        candidate.exists()
        or candidate.is_symlink()
        or stat.S_ISLNK(parent.st_mode)
        or not stat.S_ISDIR(parent.st_mode)
        or parent.st_uid != os.getuid()
        or stat.S_IMODE(parent.st_mode) & 0o077
    ):
        raise ContractError(f"{label} must be a new file in an owner-only directory")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(candidate, flags, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(candidate, 0o600)
    except OSError as exc:
        raise ContractError(f"{label} cannot be written") from exc
    return candidate


def _file_sha256(path: Path, *, label: str) -> str:
    return hashlib.sha256(_read_owner_file(path, label=label, maximum=MAX_EVIDENCE_BYTES)).hexdigest()


@dataclass(frozen=True)
class ActivationEvidencePaths:
    approved_source_rights: Path
    production_h5: Path
    read_only_principal: Path
    native_linux_runtime: Path
    signed_connector_tuple: Path
    connector_release_public_key: Path
    armenian_russian_h2: Path
    profile_admission_request: Path
    profile_admission_receipt: Path
    distribution_root: Path

    @classmethod
    def from_env(cls, environment: Mapping[str, str]) -> ActivationEvidencePaths:
        variables = {
            "approved_source_rights": "A1_ARMSOFT_SOURCE_RIGHTS_EVIDENCE",
            "production_h5": "A1_ARMSOFT_PRODUCTION_H5_EVIDENCE",
            "read_only_principal": "A1_ARMSOFT_PRINCIPAL_RECEIPT",
            "native_linux_runtime": "A1_ARMSOFT_NATIVE_LINUX_EVIDENCE",
            "signed_connector_tuple": "A1_ARMSOFT_SIGNED_TUPLE_EVIDENCE",
            "connector_release_public_key": "A1_ARMSOFT_RELEASE_PUBLIC_KEY",
            "armenian_russian_h2": "A1_ARMSOFT_H2_EVIDENCE",
            "profile_admission_request": "A1_ARMSOFT_PROFILE_ADMISSION_REQUEST",
            "profile_admission_receipt": "A1_ARMSOFT_PROFILE_ADMISSION_RECEIPT",
            "distribution_root": "A1_ARMSOFT_DISTRIBUTION_ROOT",
        }
        values = {field: environment.get(variable, "").strip() for field, variable in variables.items()}
        if any(not value for value in values.values()):
            raise ContractError("Armsoft activation evidence environment is incomplete")
        return cls(**{field: Path(value) for field, value in values.items()})

    def digests(self) -> dict[str, str]:
        result = {
            "approved_source_rights_sha256": _file_sha256(
                self.approved_source_rights, label="Armsoft source-rights evidence"
            ),
            "production_h5_sha256": _file_sha256(
                self.production_h5, label="Armsoft production H5 evidence"
            ),
            "read_only_principal_sha256": _file_sha256(
                self.read_only_principal, label="Armsoft SQL principal receipt"
            ),
            "native_linux_runtime_sha256": _file_sha256(
                self.native_linux_runtime, label="Armsoft native Linux evidence"
            ),
            "signed_connector_tuple_sha256": _file_sha256(
                self.signed_connector_tuple, label="Armsoft signed connector tuple"
            ),
            "connector_release_public_key_sha256": _file_sha256(
                self.connector_release_public_key, label="Armsoft connector release public key"
            ),
            "armenian_russian_h2_sha256": _file_sha256(
                self.armenian_russian_h2, label="Armsoft Armenian/Russian H2 evidence"
            ),
            "profile_admission_request_file_sha256": _file_sha256(
                self.profile_admission_request, label="Armsoft profile admission request"
            ),
            "profile_admission_receipt_file_sha256": _file_sha256(
                self.profile_admission_receipt, label="Armsoft profile admission receipt"
            ),
        }
        if len(set(result.values())) != len(result):
            raise ContractError("Armsoft activation requires distinct evidence for every gate")
        return result


def validate_activation_evidence(
    *,
    profile: SqlSourceProfile,
    selection: ResolvedSourceSelection,
    evidence: ActivationEvidencePaths,
    contract: MirrorContract | None = None,
    now: dt.datetime | None = None,
) -> tuple[dict[str, str], dt.datetime]:
    """Semantically validate every gate and return digests plus earliest expiry."""

    active_contract = contract or MirrorContract.load()
    require_admitted_source_selection(selection)
    if (
        selection.mode != DATABASE_MIRROR
        or selection.profile_id != profile.profile_id
    ):
        raise ContractError("Armsoft SQL activation source selection differs from the exact profile")
    admission = load_profile_admission_evidence(
        evidence.profile_admission_request,
        evidence.profile_admission_receipt,
        selection=selection,
        now=now,
    )
    if (
        admission.request.source_product != profile.source_product
        or admission.request.source_version != profile.source_version
    ):
        raise ContractError("Armsoft SQL activation admission identity differs from the source profile")
    supplied_root = evidence.distribution_root.expanduser()
    if not supplied_root.is_absolute():
        raise ContractError("Armsoft activation distribution root must be absolute")
    root = Path(os.path.abspath(str(supplied_root)))
    try:
        root_info = os.lstat(root)
    except OSError as exc:
        raise ContractError("Armsoft activation distribution root cannot be inspected") from exc
    if stat.S_ISLNK(root_info.st_mode) or not stat.S_ISDIR(root_info.st_mode):
        raise ContractError("Armsoft activation distribution root is invalid")
    principal_before = _file_sha256(
        evidence.read_only_principal, label="Armsoft SQL principal receipt"
    )
    load_principal_receipt(evidence.read_only_principal, profile=profile, contract=active_contract)
    principal_after = _file_sha256(
        evidence.read_only_principal, label="Armsoft SQL principal receipt"
    )
    if principal_before != principal_after:
        raise ContractError("Armsoft SQL principal receipt changed during validation")
    tuple_payload = _read_owner_file(
        evidence.signed_connector_tuple,
        label="Armsoft signed connector tuple",
        maximum=MAX_EVIDENCE_BYTES,
    )
    release_key_payload = _read_owner_file(
        evidence.connector_release_public_key,
        label="Armsoft connector release public key",
        maximum=16 * 1024,
    )
    release_receipt = load_release_tuple_bytes(
        tuple_payload,
        public_key_payload=release_key_payload,
        profile=profile,
        distribution_root=root,
        contract=active_contract,
        now=now,
    )
    source_rights_payload = _read_owner_file(
        evidence.approved_source_rights,
        label="Armsoft source-rights evidence",
        maximum=MAX_EVIDENCE_BYTES,
    )
    source_rights = parse_canonical_evidence(
        source_rights_payload, label="Armsoft source-rights evidence"
    )
    validate_profile_gate_receipt(
        source_rights,
        gate="ARMSOFT_SOURCE_RIGHTS",
        profile=profile,
        now=now,
    )
    h5_payload = _read_owner_file(
        evidence.production_h5,
        label="Armsoft production H5 evidence",
        maximum=MAX_EVIDENCE_BYTES,
    )
    h5 = parse_canonical_evidence(h5_payload, label="Armsoft production H5 evidence")
    validate_profile_gate_receipt(
        h5,
        gate="H5_PRODUCTION_DATA",
        profile=profile,
        now=now,
    )
    h2_payload = _read_owner_file(
        evidence.armenian_russian_h2,
        label="Armsoft Armenian/Russian H2 evidence",
        maximum=MAX_EVIDENCE_BYTES,
    )
    h2 = parse_canonical_evidence(h2_payload, label="Armsoft Armenian/Russian H2 evidence")
    review_time = now or dt.datetime.now(dt.timezone.utc)
    if review_time.tzinfo is None or review_time.utcoffset() is None:
        raise ContractError("Armsoft H2 evidence validation time lacks a timezone")
    validate_h2_receipt(
        h2,
        release_body=release_receipt["body"],
        today=review_time.astimezone(dt.timezone.utc).date(),
    )
    native_payload = _read_owner_file(
        evidence.native_linux_runtime,
        label="Armsoft native Linux evidence",
        maximum=MAX_EVIDENCE_BYTES,
    )
    native = parse_canonical_evidence(native_payload, label="Armsoft native Linux evidence")
    validate_native_linux_receipt(
        native,
        profile=profile,
        contract=active_contract,
        connector_tree_sha256=connector_tree_sha256(root / "connectors/a1_armsoft_mirror"),
        release_tuple_sha256=evidence_sha256(tuple_payload),
        release_body=release_receipt["body"],
        principal_receipt_sha256=principal_before,
        now=now,
    )
    result = {
        "approved_source_rights_sha256": evidence_sha256(source_rights_payload),
        "production_h5_sha256": evidence_sha256(h5_payload),
        "read_only_principal_sha256": principal_before,
        "native_linux_runtime_sha256": evidence_sha256(native_payload),
        "signed_connector_tuple_sha256": evidence_sha256(tuple_payload),
        "connector_release_public_key_sha256": evidence_sha256(release_key_payload),
        "armenian_russian_h2_sha256": evidence_sha256(h2_payload),
        "profile_admission_request_file_sha256": admission.request_file_sha256,
        "profile_admission_receipt_file_sha256": admission.receipt_sha256,
    }
    if len(set(result.values())) != len(result):
        raise ContractError("Armsoft activation requires distinct evidence for every gate")
    return result, admission.valid_until


def _reconciliation_controls(repository: MirrorRepository, run_id: str) -> dict[str, Any]:
    records = repository.reconciliations(run_id)
    if not records or any(record["passed"] is not True for record in records):
        raise ContractError("Armsoft activation requires a fully reconciled publication")
    gate_names = [record["gate"] for record in records]
    if gate_names != sorted(gate_names) or len(gate_names) != len(set(gate_names)):
        raise ContractError("Armsoft reconciliation gate identities are not canonical")
    return {
        "baseline_gate_count": len(records),
        "baseline_gate_set_sha256": digest(gate_names),
        "baseline_reconciliation_sha256": digest(records),
    }


def _assert_full_baseline(
    repository: MirrorRepository,
    profile: SqlSourceProfile,
    contract: MirrorContract,
) -> None:
    missing = []
    for name, table in contract.tables.items():
        if not table.imports_rows:
            continue
        cursor = repository.cursor(profile.profile_id, name)
        if cursor is None or cursor.last_full_at is None:
            missing.append(name)
    missing.sort()
    if missing:
        raise ContractError("Armsoft activation requires a full baseline for every imported table")


def prepare_activation_body(
    *,
    profile: SqlSourceProfile,
    selection: ResolvedSourceSelection,
    repository: MirrorRepository,
    evidence: ActivationEvidencePaths,
    issued_at: dt.datetime,
    expires_at: dt.datetime,
    contract: MirrorContract | None = None,
) -> dict[str, Any]:
    active_contract = contract or MirrorContract.load()
    if profile.allow_privileged_restore_lab:
        raise ContractError("Armsoft restore-lab profiles cannot be activated for scheduled synchronization")
    if issued_at.tzinfo is None or issued_at.utcoffset() is None:
        raise ContractError("Armsoft activation issued_at lacks a timezone")
    if expires_at.tzinfo is None or expires_at.utcoffset() is None:
        raise ContractError("Armsoft activation expires_at lacks a timezone")
    issued = issued_at.astimezone(dt.timezone.utc).replace(microsecond=0)
    expires = expires_at.astimezone(dt.timezone.utc).replace(microsecond=0)
    if not issued < expires <= issued + MAX_VALIDITY:
        raise ContractError("Armsoft activation validity window is invalid")
    evidence_digests, evidence_valid_until = validate_activation_evidence(
        profile=profile,
        selection=selection,
        evidence=evidence,
        contract=active_contract,
        now=issued,
    )
    if expires > evidence_valid_until:
        raise ContractError("Armsoft activation outlives profile admission evidence")
    status = repository.status(profile.profile_id)
    latest = status["latest_run"]
    publication = status["latest_publication"]
    if (
        latest is None
        or publication is None
        or latest["run_id"] != publication["run_id"]
        or latest["state"] != "published"
    ):
        raise ContractError("Armsoft activation requires the latest run to be a publication")
    if (
        publication["contract_sha256"] != active_contract.digest
        or publication["source_product"] != profile.source_product
        or publication["source_version"] != profile.source_version
        or publication["source_database_identity_sha256"] != profile.source_database_identity_sha256
    ):
        raise ContractError("Armsoft activation publication is bound to another source tuple")
    _assert_full_baseline(repository, profile, active_contract)
    controls = _reconciliation_controls(repository, publication["run_id"])
    body = {
        "schema_version": 3,
        "status": "APPROVED_FOR_SCHEDULED_SYNC",
        "approval_scope": "daily_incremental_read_only_source_mirror",
        "issued_at": issued.isoformat().replace("+00:00", "Z"),
        "expires_at": expires.isoformat().replace("+00:00", "Z"),
        "profile_binding_sha256": profile_binding_sha256(profile),
        "source_database_identity_sha256": profile.source_database_identity_sha256,
        "source_schema_sha256": profile.source_schema_sha256,
        "source_selection": source_selection_binding(selection),
        "mirror_version": active_contract.version,
        "mirror_contract_sha256": active_contract.digest,
        "component_tuple": dict(COMPONENT_TUPLE),
        "baseline_run_id": publication["run_id"],
        "baseline_snapshot_sha256": publication["snapshot_sha256"],
        **controls,
        "evidence": evidence_digests,
    }
    validate_activation_body(
        body,
        profile=profile,
        selection=selection,
        contract=active_contract,
        now=issued,
    )
    return body


def validate_activation_body(
    body: dict[str, Any],
    *,
    profile: SqlSourceProfile,
    selection: ResolvedSourceSelection,
    contract: MirrorContract | None = None,
    now: dt.datetime | None = None,
) -> None:
    active_contract = contract or MirrorContract.load()
    if not isinstance(body, dict) or set(body) != BODY_KEYS:
        raise ContractError("Armsoft activation receipt body shape is invalid")
    if (
        type(body["schema_version"]) is not int
        or body["schema_version"] != 3
        or body["status"] != "APPROVED_FOR_SCHEDULED_SYNC"
        or body["approval_scope"] != "daily_incremental_read_only_source_mirror"
        or body["mirror_version"] != active_contract.version
        or body["mirror_contract_sha256"] != active_contract.digest
        or body["component_tuple"] != dict(COMPONENT_TUPLE)
        or body["profile_binding_sha256"] != profile_binding_sha256(profile)
        or body["source_database_identity_sha256"] != profile.source_database_identity_sha256
        or body["source_schema_sha256"] != profile.source_schema_sha256
        or body["source_selection"] != source_selection_binding(selection)
    ):
        raise ContractError("Armsoft activation receipt identity is invalid")
    for field in (
        "profile_binding_sha256",
        "source_database_identity_sha256",
        "source_schema_sha256",
        "mirror_contract_sha256",
        "baseline_snapshot_sha256",
        "baseline_gate_set_sha256",
        "baseline_reconciliation_sha256",
    ):
        if not isinstance(body[field], str) or not SHA256_RE.fullmatch(body[field]):
            raise ContractError("Armsoft activation receipt contains an invalid digest")
    if not isinstance(body["baseline_run_id"], str) or not SAFE_ID_RE.fullmatch(body["baseline_run_id"]):
        raise ContractError("Armsoft activation baseline run identity is invalid")
    if (
        isinstance(body["baseline_gate_count"], bool)
        or not isinstance(body["baseline_gate_count"], int)
        or body["baseline_gate_count"] <= 0
    ):
        raise ContractError("Armsoft activation reconciliation gate count is invalid")
    if not isinstance(body["evidence"], dict) or set(body["evidence"]) != EVIDENCE_KEYS:
        raise ContractError("Armsoft activation evidence shape is invalid")
    if any(not isinstance(value, str) or not SHA256_RE.fullmatch(value) for value in body["evidence"].values()):
        raise ContractError("Armsoft activation evidence contains an invalid digest")
    if len(set(body["evidence"].values())) != len(body["evidence"]):
        raise ContractError("Armsoft activation evidence digests must be distinct")
    issued = _utc_timestamp(body["issued_at"], field="issued_at")
    expires = _utc_timestamp(body["expires_at"], field="expires_at")
    current_value = now or dt.datetime.now(dt.timezone.utc)
    if current_value.tzinfo is None or current_value.utcoffset() is None:
        raise ContractError("Armsoft activation validation time lacks a timezone")
    current = current_value.astimezone(dt.timezone.utc)
    if not issued < expires <= issued + MAX_VALIDITY or current < issued or current >= expires:
        raise ContractError("Armsoft activation receipt is outside its validity window")


def generate_activation_keypair(private_key_path: Path, public_key_path: Path) -> tuple[Path, Path]:
    private_key = Ed25519PrivateKey.generate()
    private_bytes = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_bytes = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    private_result = _write_new_owner_file(
        private_key_path, private_bytes, label="Armsoft activation private key"
    )
    try:
        public_result = _write_new_owner_file(
            public_key_path, public_bytes, label="Armsoft activation public key"
        )
    except Exception:
        private_result.unlink(missing_ok=True)
        raise
    return private_result, public_result


def issue_activation_receipt(
    body: dict[str, Any],
    private_key_path: Path,
    *,
    profile: SqlSourceProfile,
    selection: ResolvedSourceSelection,
    contract: MirrorContract | None = None,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    validate_activation_body(body, profile=profile, selection=selection, contract=contract, now=now)
    private_payload = _read_owner_file(
        private_key_path, label="Armsoft activation private key", maximum=16 * 1024
    )
    try:
        private_key = serialization.load_pem_private_key(private_payload, password=None)
    except (TypeError, ValueError) as exc:
        raise ContractError("Armsoft activation private key is invalid") from exc
    if not isinstance(private_key, Ed25519PrivateKey):
        raise ContractError("Armsoft activation key must be Ed25519")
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


def write_activation_receipt(path: Path, receipt: dict[str, Any]) -> Path:
    payload = (canonical_json(receipt) + "\n").encode("utf-8")
    return _write_new_owner_file(path, payload, label="Armsoft activation receipt")


def activation_receipt_sha256(path: Path) -> str:
    return hashlib.sha256(
        _read_owner_file(path, label="Armsoft activation receipt", maximum=MAX_RECEIPT_BYTES)
    ).hexdigest()


def load_activation_receipt(
    path: Path,
    *,
    public_key_path: Path,
    profile: SqlSourceProfile,
    selection: ResolvedSourceSelection,
    repository: MirrorRepository,
    evidence: ActivationEvidencePaths,
    contract: MirrorContract | None = None,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    active_contract = contract or MirrorContract.load()
    raw = _read_owner_file(path, label="Armsoft activation receipt", maximum=MAX_RECEIPT_BYTES)
    try:
        text = raw.decode("utf-8")
        receipt = json.loads(text, object_pairs_hook=_strict_object)
    except ContractError:
        raise
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ContractError("Armsoft activation receipt cannot be parsed") from exc
    if not isinstance(receipt, dict) or set(receipt) != {"body", "signature"}:
        raise ContractError("Armsoft activation receipt shape is invalid")
    body = receipt["body"]
    signature = receipt["signature"]
    if not isinstance(body, dict) or not isinstance(signature, dict) or set(signature) != {
        "algorithm",
        "public_key_sha256",
        "value",
    }:
        raise ContractError("Armsoft activation receipt signature shape is invalid")
    validate_activation_body(
        body,
        profile=profile,
        selection=selection,
        contract=active_contract,
        now=now,
    )
    public_payload = _read_owner_file(
        public_key_path, label="Armsoft activation public key", maximum=16 * 1024
    )
    try:
        public_key = serialization.load_pem_public_key(public_payload)
    except (TypeError, ValueError) as exc:
        raise ContractError("Armsoft activation public key is invalid") from exc
    if not isinstance(public_key, Ed25519PublicKey) or signature["algorithm"] != "Ed25519":
        raise ContractError("Armsoft activation signature algorithm is invalid")
    public_raw = public_key.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    if signature["public_key_sha256"] != hashlib.sha256(public_raw).hexdigest():
        raise ContractError("Armsoft activation receipt is bound to another public key")
    try:
        signature_bytes = base64.b64decode(signature["value"], validate=True)
        public_key.verify(signature_bytes, canonical_json(body).encode("utf-8"))
    except (TypeError, ValueError, InvalidSignature) as exc:
        raise ContractError("Armsoft activation receipt signature is invalid") from exc
    if text != canonical_json(receipt) + "\n":
        raise ContractError("Armsoft activation receipt is not canonical JSON")
    evidence_digests, evidence_valid_until = validate_activation_evidence(
        profile=profile,
        selection=selection,
        evidence=evidence,
        contract=active_contract,
        now=now,
    )
    if evidence_digests != body["evidence"]:
        raise ContractError("Armsoft activation evidence changed after approval")
    if _utc_timestamp(body["expires_at"], field="expires_at") > evidence_valid_until:
        raise ContractError("Armsoft activation outlives current profile admission evidence")
    baseline = repository.publication(profile.profile_id, body["baseline_run_id"])
    if (
        baseline is None
        or baseline["snapshot_sha256"] != body["baseline_snapshot_sha256"]
        or baseline["contract_sha256"] != active_contract.digest
        or baseline["source_product"] != profile.source_product
        or baseline["source_version"] != profile.source_version
        or baseline["source_database_identity_sha256"] != profile.source_database_identity_sha256
    ):
        raise ContractError("Armsoft activation baseline publication is missing or changed")
    baseline_controls = _reconciliation_controls(repository, body["baseline_run_id"])
    if any(body[field] != value for field, value in baseline_controls.items()):
        raise ContractError("Armsoft activation baseline reconciliation changed")
    _assert_full_baseline(repository, profile, active_contract)
    status = repository.status(profile.profile_id)
    latest = status["latest_run"]
    publication = status["latest_publication"]
    if (
        latest is None
        or publication is None
        or latest["run_id"] != publication["run_id"]
        or latest["state"] != "published"
        or publication["contract_sha256"] != active_contract.digest
        or publication["source_product"] != profile.source_product
        or publication["source_version"] != profile.source_version
        or publication["source_database_identity_sha256"] != profile.source_database_identity_sha256
    ):
        raise ContractError("Armsoft scheduled sync requires a current reconciled publication")
    latest_controls = _reconciliation_controls(repository, publication["run_id"])
    if (
        latest_controls["baseline_gate_count"] != body["baseline_gate_count"]
        or latest_controls["baseline_gate_set_sha256"] != body["baseline_gate_set_sha256"]
    ):
        raise ContractError("Armsoft current reconciliation gate set differs from the signed baseline")
    return receipt


__all__ = [
    "ActivationEvidencePaths",
    "activation_receipt_sha256",
    "generate_activation_keypair",
    "issue_activation_receipt",
    "load_activation_receipt",
    "prepare_activation_body",
    "validate_activation_evidence",
    "validate_activation_body",
    "write_activation_receipt",
]
