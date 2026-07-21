"""Signed customer activation for Armsoft online and hybrid acquisition.

The current public Accountant 9 REST contract cannot publish a normalized
finance mirror because it omits exact journal and line identities.  This module
therefore signs only non-publishing acquisition and application-staging
approvals today, while exposing deterministic production blockers for a future
certified contract. It never turns human approval into technical evidence.
"""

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
from types import MappingProxyType
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .canonical import canonical_json, digest
from .errors import ContractError
from .online_api import AccountantApiContract, AccountantApiProfile
from .online_inbox import ImmutableApiInbox
from .online_staging import OnlineMirrorMappingContract
from .online_sync import OnlineSyncStateRepository
from .online_worker import OnlineAcquisitionSchedule
from .profile_admission import load_profile_admission_evidence
from .source_modes import (
    HYBRID,
    ONLINE_API,
    ResolvedSourceSelection,
    require_admitted_source_selection,
    source_selection_binding,
)

MAX_EVIDENCE_BYTES = 4 * 1024 * 1024
MAX_RECEIPT_BYTES = 256 * 1024
MAX_EVIDENCE_VALIDITY = dt.timedelta(days=366)
MAX_ACTIVATION_VALIDITY = dt.timedelta(days=31)
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
REVISION_RE = re.compile(r"[0-9a-f]{40}\Z")
VERSION_RE = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?\Z")
SAFE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
ACQUISITION_SCOPE = "signed_inbox_acquisition_and_nonpublishing_application_staging"
PRODUCTION_SCOPE = "normalized_finance_mirror"

GATE_ATTESTATIONS: dict[str, frozenset[str]] = {
    "ARMSOFT_ONLINE_CONTRACT_AND_ENTITLEMENT": frozenset(
        {
            "customer_company_confirmed",
            "exact_api_contract_confirmed",
            "exact_product_edition_version_build_confirmed",
            "licensed_interface_confirmed",
            "read_only_access_entitled",
        }
    ),
    "ARMSOFT_ONLINE_READ_ONLY_PRINCIPAL": frozenset(
        {
            "dedicated_principal",
            "read_methods_allowlisted",
            "source_writes_absent",
            "unrestricted_admin_not_used",
            "write_methods_denied",
        }
    ),
    "A1_ARMSOFT_ONLINE_PRODUCTION_H5": frozenset(
        {
            "access_approved",
            "data_minimization_approved",
            "no_model_training",
            "purpose_limited",
            "retention_and_deletion_approved",
        }
    ),
    "A1_ARMSOFT_ONLINE_SECRET_STORE": frozenset(
        {
            "no_cli_secret",
            "no_log_secret",
            "owner_only",
            "revocation_defined",
            "rotation_defined",
        }
    ),
    "A1_ARMSOFT_ONLINE_NATIVE_LINUX": frozenset(
        {
            "backdated_refresh_passed",
            "bounded_retry_passed",
            "exact_launcher_passed",
            "native_linux_passed",
            "restart_passed",
            "secrets_not_emitted",
            "signed_inbox_passed",
        }
    ),
    "A1_ARMSOFT_ONLINE_OWNER_ACTIVATION": frozenset(
        {
            "acquisition_approved",
            "application_staging_approved",
            "incident_runbook_approved",
            "mode_approved",
            "rollback_approved",
            "scheduler_approved",
        }
    ),
    "A1_ARMSOFT_HYBRID_CONTROL": frozenset(
        {
            "control_source_independent",
            "exact_control_keys",
            "mismatch_blocks_publication",
            "no_row_coalescing",
            "same_company_and_window",
        }
    ),
}

BASE_GATE_FILES = {
    "contract_entitlement_sha256": (
        "contract-entitlement.json",
        "ARMSOFT_ONLINE_CONTRACT_AND_ENTITLEMENT",
    ),
    "read_only_principal_sha256": (
        "read-only-principal.json",
        "ARMSOFT_ONLINE_READ_ONLY_PRINCIPAL",
    ),
    "production_h5_sha256": (
        "production-h5.json",
        "A1_ARMSOFT_ONLINE_PRODUCTION_H5",
    ),
    "secret_store_sha256": (
        "secret-store.json",
        "A1_ARMSOFT_ONLINE_SECRET_STORE",
    ),
    "native_linux_sha256": (
        "native-linux.json",
        "A1_ARMSOFT_ONLINE_NATIVE_LINUX",
    ),
    "owner_activation_sha256": (
        "owner-activation.json",
        "A1_ARMSOFT_ONLINE_OWNER_ACTIVATION",
    ),
}
HYBRID_GATE_FILE = {
    "hybrid_control_sha256": ("hybrid-control.json", "A1_ARMSOFT_HYBRID_CONTROL")
}
ADMISSION_EVIDENCE_FILES = {
    "profile_admission_request_file_sha256": "profile-admission-request.json",
    "profile_admission_receipt_file_sha256": "profile-admission-receipt.json",
}

GATE_KEYS = frozenset(
    {
        "attestations",
        "expires_at",
        "gate",
        "issued_at",
        "mapping_contract_sha256",
        "mode",
        "online_contract_sha256",
        "profile_generation",
        "profile_id",
        "profile_sha256",
        "schedule_sha256",
        "schema_version",
        "selection_sha256",
        "source_build",
        "source_edition",
        "source_evidence_sha256",
        "source_product",
        "source_version",
        "status",
    }
)
RELEASE_KEYS = frozenset({"source_manifest_sha256", "source_revision", "tuple_sha256", "version"})
CONNECTOR_KEYS = frozenset(
    {
        "linux_lock_sha256",
        "mapping_contract_sha256",
        "name",
        "online_contract_sha256",
        "tree_sha256",
        "version",
    }
)
BODY_KEYS = frozenset(
    {
        "acquisition_baseline",
        "approval_scope",
        "connector",
        "credential_values_embedded",
        "enabled_dataset_set_sha256",
        "evidence",
        "expires_at",
        "inbox_public_key_sha256",
        "issued_at",
        "mapping_contract_sha256",
        "mirror_projection_present",
        "mode",
        "native_odoo_accounting_writes",
        "online_contract_sha256",
        "profile_generation",
        "profile_sha256",
        "production_cursor_present",
        "production_enabled",
        "publication_eligible",
        "release",
        "schedule_sha256",
        "scheduler_enabled",
        "schema_version",
        "selection_sha256",
        "source_identity_sha256",
        "source_selection",
        "source_write_capability",
        "status",
    }
)
SOURCE_SELECTION_KEYS = frozenset(
    {
        "adapter_id",
        "mode",
        "profile_admission_policy_sha256",
        "profile_admission_receipt_sha256",
        "profile_admission_request_sha256",
        "profile_admission_source_identity_sha256",
        "profile_generation",
        "profile_id",
        "schema_version",
        "selection_id",
        "selection_sha256",
        "source_profile_sha256",
    }
)


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("Armsoft online activation JSON contains a duplicate object key")
        result[key] = value
    return result


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ContractError(message)


def _sha256(value: Any, *, field: str) -> str:
    _require(isinstance(value, str) and SHA256_RE.fullmatch(value) is not None, f"{field} is invalid")
    return value


def _timestamp(value: Any, *, field: str) -> dt.datetime:
    _require(isinstance(value, str), f"{field} must be canonical UTC")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractError(f"{field} must be canonical UTC") from exc
    _require(parsed.tzinfo is not None and parsed.utcoffset() is not None, f"{field} lacks a timezone")
    normalized = parsed.astimezone(dt.timezone.utc).replace(microsecond=0)
    _require(value == normalized.isoformat().replace("+00:00", "Z"), f"{field} must be canonical UTC")
    return normalized


def _read_owner_file(path: Path, *, label: str, maximum: int = MAX_EVIDENCE_BYTES) -> bytes:
    expanded = Path(path).expanduser()
    _require(expanded.is_absolute(), f"{label} path must be absolute")
    candidate = Path(os.path.abspath(str(expanded)))
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags)
    except OSError as exc:
        raise ContractError(f"{label} cannot be opened") from exc
    try:
        before = os.fstat(descriptor)
        _require(
            stat.S_ISREG(before.st_mode)
            and before.st_uid == os.getuid()
            and stat.S_IMODE(before.st_mode) == 0o600
            and 0 < before.st_size <= maximum,
            f"{label} must be an owner-only mode 0600 regular file",
        )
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
        _require(
            len(payload) <= maximum
            and (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
            == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns),
            f"{label} changed while it was read",
        )
        return payload
    finally:
        os.close(descriptor)


def _write_new_owner_file(path: Path, payload: bytes, *, label: str) -> Path:
    expanded = Path(path).expanduser()
    _require(expanded.is_absolute(), f"{label} path must be absolute")
    candidate = Path(os.path.abspath(str(expanded)))
    try:
        parent = os.lstat(candidate.parent)
    except OSError as exc:
        raise ContractError(f"{label} parent cannot be inspected") from exc
    _require(
        not candidate.exists()
        and not candidate.is_symlink()
        and stat.S_ISDIR(parent.st_mode)
        and not stat.S_ISLNK(parent.st_mode)
        and parent.st_uid == os.getuid()
        and stat.S_IMODE(parent.st_mode) & 0o077 == 0,
        f"{label} must be new and inside an owner-only directory",
    )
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
        raise ContractError(f"{label} cannot be written") from exc
    return candidate


def _canonical_owner_json(path: Path, *, label: str) -> tuple[bytes, dict[str, Any]]:
    raw = _read_owner_file(path, label=label)
    try:
        value = json.loads(raw, object_pairs_hook=_strict_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ContractError(f"{label} is not valid UTF-8 JSON") from exc
    _require(isinstance(value, dict), f"{label} must contain a JSON object")
    _require(raw == (canonical_json(value) + "\n").encode(), f"{label} is not canonical JSON")
    return raw, value


def _inbox_public_key_sha256(path: Path) -> str:
    payload = _read_owner_file(path, label="Armsoft online inbox public key", maximum=16 * 1024)
    try:
        public = serialization.load_pem_public_key(payload)
    except (TypeError, ValueError) as exc:
        raise ContractError("Armsoft online inbox public key is invalid") from exc
    _require(isinstance(public, Ed25519PublicKey), "Armsoft online inbox public key must be Ed25519")
    raw = public.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return hashlib.sha256(raw).hexdigest()


@dataclass(frozen=True)
class OnlineReleaseBinding:
    tuple_sha256: str
    version: str
    source_manifest_sha256: str
    source_revision: str

    def __post_init__(self) -> None:
        _sha256(self.tuple_sha256, field="release.tuple_sha256")
        _sha256(self.source_manifest_sha256, field="release.source_manifest_sha256")
        _require(VERSION_RE.fullmatch(self.version) is not None, "release.version is invalid")
        _require(REVISION_RE.fullmatch(self.source_revision) is not None, "release.source_revision is invalid")

    def value(self) -> dict[str, str]:
        return {
            "source_manifest_sha256": self.source_manifest_sha256,
            "source_revision": self.source_revision,
            "tuple_sha256": self.tuple_sha256,
            "version": self.version,
        }


@dataclass(frozen=True)
class OnlineConnectorBinding:
    version: str
    tree_sha256: str
    linux_lock_sha256: str
    online_contract_sha256: str
    mapping_contract_sha256: str
    name: str = "a1_armsoft_mirror"

    def __post_init__(self) -> None:
        _require(self.name == "a1_armsoft_mirror", "online connector name is invalid")
        _require(VERSION_RE.fullmatch(self.version) is not None, "online connector version is invalid")
        for field in (
            "tree_sha256",
            "linux_lock_sha256",
            "online_contract_sha256",
            "mapping_contract_sha256",
        ):
            _sha256(getattr(self, field), field=f"connector.{field}")

    def value(self) -> dict[str, str]:
        return {
            "linux_lock_sha256": self.linux_lock_sha256,
            "mapping_contract_sha256": self.mapping_contract_sha256,
            "name": self.name,
            "online_contract_sha256": self.online_contract_sha256,
            "tree_sha256": self.tree_sha256,
            "version": self.version,
        }


@dataclass(frozen=True)
class OnlineActivationEvidencePaths:
    root: Path
    gates: Mapping[str, Path]
    profile_admission_request: Path
    profile_admission_receipt: Path

    @classmethod
    def from_directory(cls, root: Path, *, mode: str) -> OnlineActivationEvidencePaths:
        supplied = Path(root).expanduser()
        _require(supplied.is_absolute(), "Armsoft online activation evidence directory must be absolute")
        candidate = Path(os.path.abspath(str(supplied)))
        try:
            info = os.lstat(candidate)
        except OSError as exc:
            raise ContractError("Armsoft online activation evidence directory cannot be inspected") from exc
        _require(
            stat.S_ISDIR(info.st_mode)
            and not stat.S_ISLNK(info.st_mode)
            and info.st_uid == os.getuid()
            and stat.S_IMODE(info.st_mode) == 0o700,
            "Armsoft online activation evidence directory must be owner-only mode 0700",
        )
        _require(mode in {ONLINE_API, HYBRID}, "Armsoft online activation mode is invalid")
        files = dict(BASE_GATE_FILES)
        if mode == HYBRID:
            files.update(HYBRID_GATE_FILE)
        return cls(
            root=candidate,
            gates=MappingProxyType({field: candidate / value[0] for field, value in files.items()}),
            profile_admission_request=candidate / ADMISSION_EVIDENCE_FILES["profile_admission_request_file_sha256"],
            profile_admission_receipt=candidate / ADMISSION_EVIDENCE_FILES["profile_admission_receipt_file_sha256"],
        )


@dataclass(frozen=True)
class OnlineActivationReceipt:
    receipt_sha256: str
    profile_sha256: str
    release_tuple_sha256: str
    baseline_sha256: str
    mode: str
    expires_at: str
    status: str = "APPROVED_FOR_NONPUBLISHING_ONLINE_ACQUISITION_AND_STAGING"
    production_enabled: bool = False
    publication_eligible: bool = False

    def value_free_summary(self) -> dict[str, Any]:
        return {
            "baseline_sha256": self.baseline_sha256,
            "expires_at": self.expires_at,
            "mode": self.mode,
            "production_enabled": self.production_enabled,
            "profile_sha256": self.profile_sha256,
            "publication_eligible": self.publication_eligible,
            "receipt_sha256": self.receipt_sha256,
            "release_tuple_sha256": self.release_tuple_sha256,
            "status": self.status,
        }


def online_production_blockers(
    *,
    profile: AccountantApiProfile,
    mapping: OnlineMirrorMappingContract,
) -> tuple[str, ...]:
    """Return stable blocker codes for normalized online finance publication."""

    blockers = {
        "MAPPING_CONTRACT_PROHIBITS_PRODUCTION",
        "NORMALIZED_MIRROR_PROJECTION_ABSENT",
        "PRODUCTION_CURSOR_REPOSITORY_ABSENT",
        "SOURCE_TO_A1_RECONCILIATION_PUBLICATION_ABSENT",
    }
    for dataset in sorted(profile.enabled_datasets):
        item = mapping.datasets[dataset]
        if item.disposition == "requires-review":
            keys = ",".join(item.missing_exact_linkage_keys)
            blockers.add(f"DATASET_EXACT_LINKAGE_UNRESOLVED:{dataset}:{keys}")
    for table, item in sorted(mapping.target_tables.items()):
        if item.disposition in {"excluded", "requires-review"}:
            blockers.add(f"TARGET_TABLE_{item.disposition.upper().replace('-', '_')}:{table}")
    return tuple(sorted(blockers))


def online_activation_readiness(
    *,
    profile: AccountantApiProfile,
    selection: ResolvedSourceSelection,
    schedule: OnlineAcquisitionSchedule,
    repository: OnlineSyncStateRepository,
    inbox: ImmutableApiInbox,
    inbox_public_key_path: Path,
    mapping: OnlineMirrorMappingContract | None = None,
) -> dict[str, Any]:
    active_mapping = mapping or OnlineMirrorMappingContract.load()
    acquisition_blockers: list[str] = []
    try:
        require_admitted_source_selection(selection)
    except ContractError:
        acquisition_blockers.append("SOURCE_SELECTION_NOT_PROFILE_ADMISSION_BOUND")
    if selection.mode not in {ONLINE_API, HYBRID}:
        acquisition_blockers.append("SOURCE_MODE_NOT_ONLINE_OR_HYBRID")
    if selection.profile_id != profile.profile_id or selection.profile_generation != profile.profile_generation:
        acquisition_blockers.append("SOURCE_SELECTION_PROFILE_MISMATCH")
    if schedule.profile_sha256 != profile.digest or tuple(schedule.datasets) != profile.enabled_datasets:
        acquisition_blockers.append("SCHEDULE_PROFILE_MISMATCH")
    try:
        baseline = dict(
            repository.acquisition_activation_baseline(
                profile=profile,
                datasets=profile.enabled_datasets,
                inbox=inbox,
                inbox_public_key_path=inbox_public_key_path,
            )
        )
    except ContractError as exc:
        baseline = None
        acquisition_blockers.append(f"FULL_SIGNED_BASELINE_MISSING:{digest(str(exc))}")
    production_blockers = list(online_production_blockers(profile=profile, mapping=active_mapping))
    if acquisition_blockers:
        production_blockers.extend(acquisition_blockers)
    return {
        "acquisition_baseline": baseline,
        "acquisition_ready": not acquisition_blockers,
        "acquisition_blockers": sorted(acquisition_blockers),
        "mapping_contract_sha256": active_mapping.digest,
        "mode": selection.mode,
        "production_ready": not production_blockers,
        "production_blockers": sorted(set(production_blockers)),
        "profile_sha256": profile.digest,
        "schema_version": 1,
    }


def _source_identity(profile: AccountantApiProfile) -> str:
    return digest(
        {
            "source_build": profile.source_build,
            "source_company_code": profile.source_company_code,
            "source_edition": profile.source_edition,
            "source_product": profile.source_product,
            "source_version": profile.source_version,
        }
    )


def _validate_gate(
    path: Path,
    *,
    gate: str,
    profile: AccountantApiProfile,
    selection: ResolvedSourceSelection,
    selection_sha256: str,
    schedule: OnlineAcquisitionSchedule,
    mapping: OnlineMirrorMappingContract,
    now: dt.datetime,
) -> tuple[str, dt.datetime, str]:
    raw, value = _canonical_owner_json(path, label=f"Armsoft online activation gate {gate}")
    _require(set(value) == GATE_KEYS, f"Armsoft online activation gate {gate} shape is invalid")
    _require(
        type(value["schema_version"]) is int
        and value["schema_version"] == 1
        and value["gate"] == gate
        and value["status"] == "APPROVED"
        and value["mode"] == selection.mode
        and value["profile_id"] == profile.profile_id
        and type(value["profile_generation"]) is int
        and value["profile_generation"] == profile.profile_generation
        and value["profile_sha256"] == profile.digest
        and value["selection_sha256"] == selection_sha256
        and value["schedule_sha256"] == schedule.digest
        and value["online_contract_sha256"] == profile.online_contract_sha256
        and value["mapping_contract_sha256"] == mapping.digest
        and value["source_product"] == profile.source_product
        and value["source_edition"] == profile.source_edition
        and value["source_version"] == profile.source_version
        and value["source_build"] == profile.source_build,
        f"Armsoft online activation gate {gate} identity differs",
    )
    _sha256(value["profile_sha256"], field=f"{gate}.profile_sha256")
    _sha256(value["selection_sha256"], field=f"{gate}.selection_sha256")
    _sha256(value["schedule_sha256"], field=f"{gate}.schedule_sha256")
    _sha256(value["source_evidence_sha256"], field=f"{gate}.source_evidence_sha256")
    expected = GATE_ATTESTATIONS[gate]
    attestations = value["attestations"]
    _require(
        isinstance(attestations, dict)
        and set(attestations) == expected
        and all(item is True for item in attestations.values()),
        f"Armsoft online activation gate {gate} has incomplete attestations",
    )
    issued = _timestamp(value["issued_at"], field=f"{gate}.issued_at")
    expires = _timestamp(value["expires_at"], field=f"{gate}.expires_at")
    _require(
        issued <= now < expires <= issued + MAX_EVIDENCE_VALIDITY,
        f"Armsoft online activation gate {gate} is outside its validity window",
    )
    return hashlib.sha256(raw).hexdigest(), expires, value["source_evidence_sha256"]


def validate_online_activation_evidence(
    evidence: OnlineActivationEvidencePaths,
    *,
    profile: AccountantApiProfile,
    selection: ResolvedSourceSelection,
    selection_sha256: str,
    schedule: OnlineAcquisitionSchedule,
    mapping: OnlineMirrorMappingContract,
    now: dt.datetime,
) -> tuple[dict[str, str], dt.datetime]:
    _require(now.tzinfo is not None and now.utcoffset() is not None, "online activation time lacks a timezone")
    current = now.astimezone(dt.timezone.utc).replace(microsecond=0)
    require_admitted_source_selection(selection)
    expected_files = dict(BASE_GATE_FILES)
    if selection.mode == HYBRID:
        expected_files.update(HYBRID_GATE_FILE)
    _require(set(evidence.gates) == set(expected_files), "online activation evidence set differs")
    digests: dict[str, str] = {}
    expiries: list[dt.datetime] = []
    source_hashes: set[str] = set()
    for field, path in evidence.gates.items():
        _filename, gate = expected_files[field]
        gate_digest, expiry, source_hash = _validate_gate(
            path,
            gate=gate,
            profile=profile,
            selection=selection,
            selection_sha256=selection_sha256,
            schedule=schedule,
            mapping=mapping,
            now=current,
        )
        _require(source_hash not in source_hashes, "online activation gates reuse source evidence")
        source_hashes.add(source_hash)
        digests[field] = gate_digest
        expiries.append(expiry)
    admission = load_profile_admission_evidence(
        evidence.profile_admission_request,
        evidence.profile_admission_receipt,
        selection=selection,
        now=current,
    )
    if (
        admission.request.source_product != profile.source_product
        or admission.request.source_edition != profile.source_edition
        or admission.request.source_version != profile.source_version
        or admission.request.source_build != profile.source_build
    ):
        raise ContractError("Armsoft online activation admission identity differs from the API profile")
    digests.update(
        {
            "profile_admission_request_file_sha256": admission.request_file_sha256,
            "profile_admission_receipt_file_sha256": admission.receipt_sha256,
        }
    )
    expiries.append(admission.valid_until)
    _require(len(set(digests.values())) == len(digests), "online activation evidence files must be distinct")
    return digests, min(expiries)


def prepare_online_activation_body(
    *,
    profile: AccountantApiProfile,
    selection: ResolvedSourceSelection,
    selection_sha256: str,
    schedule: OnlineAcquisitionSchedule,
    repository: OnlineSyncStateRepository,
    inbox: ImmutableApiInbox,
    inbox_public_key_path: Path,
    evidence: OnlineActivationEvidencePaths,
    release: OnlineReleaseBinding,
    connector: OnlineConnectorBinding,
    issued_at: dt.datetime,
    expires_at: dt.datetime,
    approval_scope: str = ACQUISITION_SCOPE,
    mapping: OnlineMirrorMappingContract | None = None,
) -> dict[str, Any]:
    contract = AccountantApiContract.load()
    profile.validate(contract)
    active_mapping = mapping or OnlineMirrorMappingContract.load(online_contract=contract)
    _require(selection.mode in {ONLINE_API, HYBRID}, "online activation requires online_api or hybrid mode")
    require_admitted_source_selection(selection)
    _require(selection.profile_id == profile.profile_id, "online activation source selection differs")
    _require(selection.profile_generation == profile.profile_generation, "online activation generation differs")
    _require(schedule.profile_sha256 == profile.digest, "online activation schedule differs")
    _sha256(selection_sha256, field="selection_sha256")
    _require(selection_sha256 == selection.selection_sha256, "online activation selection file binding differs")
    _require(
        connector.online_contract_sha256 == contract.digest
        and connector.mapping_contract_sha256 == active_mapping.digest,
        "online activation connector contract binding differs",
    )
    _require(
        issued_at.tzinfo is not None
        and issued_at.utcoffset() is not None
        and expires_at.tzinfo is not None
        and expires_at.utcoffset() is not None,
        "online activation validity timestamps require timezones",
    )
    issued = issued_at.astimezone(dt.timezone.utc).replace(microsecond=0)
    expires = expires_at.astimezone(dt.timezone.utc).replace(microsecond=0)
    _require(issued < expires <= issued + MAX_ACTIVATION_VALIDITY, "online activation validity window is invalid")
    readiness = online_activation_readiness(
        profile=profile,
        selection=selection,
        schedule=schedule,
        repository=repository,
        inbox=inbox,
        inbox_public_key_path=inbox_public_key_path,
        mapping=active_mapping,
    )
    if approval_scope == PRODUCTION_SCOPE:
        raise ContractError(
            "Armsoft online production activation remains blocked: "
            + ";".join(readiness["production_blockers"])
        )
    _require(approval_scope == ACQUISITION_SCOPE, "online activation approval scope is invalid")
    _require(readiness["acquisition_ready"] is True, "online activation full signed baseline is incomplete")
    _require(
        all(
            record.get("connector_version") == connector.version
            for record in readiness["acquisition_baseline"]["records"]
        ),
        "online activation signed baseline connector version differs",
    )
    evidence_digests, evidence_valid_until = validate_online_activation_evidence(
        evidence,
        profile=profile,
        selection=selection,
        selection_sha256=selection_sha256,
        schedule=schedule,
        mapping=active_mapping,
        now=issued,
    )
    _require(expires <= evidence_valid_until, "online activation outlives required evidence")
    body = {
        "acquisition_baseline": readiness["acquisition_baseline"],
        "approval_scope": ACQUISITION_SCOPE,
        "connector": connector.value(),
        "credential_values_embedded": False,
        "enabled_dataset_set_sha256": digest(tuple(sorted(profile.enabled_datasets))),
        "evidence": evidence_digests,
        "expires_at": expires.isoformat().replace("+00:00", "Z"),
        "inbox_public_key_sha256": _inbox_public_key_sha256(inbox_public_key_path),
        "issued_at": issued.isoformat().replace("+00:00", "Z"),
        "mapping_contract_sha256": active_mapping.digest,
        "mirror_projection_present": False,
        "mode": selection.mode,
        "native_odoo_accounting_writes": False,
        "online_contract_sha256": contract.digest,
        "profile_generation": profile.profile_generation,
        "profile_sha256": profile.digest,
        "production_cursor_present": False,
        "production_enabled": False,
        "publication_eligible": False,
        "release": release.value(),
        "schedule_sha256": schedule.digest,
        "scheduler_enabled": True,
        "schema_version": 2,
        "selection_sha256": selection_sha256,
        "source_selection": source_selection_binding(selection),
        "source_identity_sha256": _source_identity(profile),
        "source_write_capability": False,
        "status": "APPROVED_FOR_NONPUBLISHING_ONLINE_ACQUISITION_AND_STAGING",
    }
    validate_online_activation_body(body, now=issued)
    return body


def validate_online_activation_body(body: Any, *, now: dt.datetime | None = None) -> None:
    _require(isinstance(body, dict) and set(body) == BODY_KEYS, "online activation body shape is invalid")
    _require(
        type(body["schema_version"]) is int
        and body["schema_version"] == 2
        and body["status"] == "APPROVED_FOR_NONPUBLISHING_ONLINE_ACQUISITION_AND_STAGING"
        and body["approval_scope"] == ACQUISITION_SCOPE
        and body["mode"] in {ONLINE_API, HYBRID}
        and body["scheduler_enabled"] is True
        and body["production_enabled"] is False
        and body["publication_eligible"] is False
        and body["production_cursor_present"] is False
        and body["mirror_projection_present"] is False
        and body["source_write_capability"] is False
        and body["native_odoo_accounting_writes"] is False
        and body["credential_values_embedded"] is False,
        "online activation safety boundary is invalid",
    )
    for field in (
        "enabled_dataset_set_sha256",
        "inbox_public_key_sha256",
        "mapping_contract_sha256",
        "online_contract_sha256",
        "profile_sha256",
        "schedule_sha256",
        "selection_sha256",
        "source_identity_sha256",
    ):
        _sha256(body[field], field=field)
    _require(
        type(body["profile_generation"]) is int and 1 <= body["profile_generation"] <= 1_000_000,
        "online activation profile generation is invalid",
    )
    _require(isinstance(body["release"], dict) and set(body["release"]) == RELEASE_KEYS, "release binding shape is invalid")
    _require(
        isinstance(body["connector"], dict) and set(body["connector"]) == CONNECTOR_KEYS,
        "connector binding shape is invalid",
    )
    OnlineReleaseBinding(**body["release"])
    OnlineConnectorBinding(**body["connector"])
    source_selection = body["source_selection"]
    _require(
        isinstance(source_selection, dict)
        and set(source_selection) == SOURCE_SELECTION_KEYS
        and source_selection["schema_version"] == 2
        and source_selection["mode"] == body["mode"]
        and source_selection["profile_generation"] == body["profile_generation"]
        and source_selection["selection_sha256"] == body["selection_sha256"],
        "online activation source selection binding is invalid",
    )
    for field in (
        "profile_admission_policy_sha256",
        "profile_admission_receipt_sha256",
        "profile_admission_request_sha256",
        "profile_admission_source_identity_sha256",
        "selection_sha256",
        "source_profile_sha256",
    ):
        _sha256(source_selection[field], field=f"source_selection.{field}")
    evidence = body["evidence"]
    expected_evidence = set(BASE_GATE_FILES) | set(ADMISSION_EVIDENCE_FILES)
    if body["mode"] == HYBRID:
        expected_evidence.update(HYBRID_GATE_FILE)
    _require(
        isinstance(evidence, dict)
        and set(evidence) == expected_evidence
        and all(isinstance(value, str) and SHA256_RE.fullmatch(value) for value in evidence.values())
        and len(set(evidence.values())) == len(evidence),
        "online activation evidence shape is invalid",
    )
    baseline = body["acquisition_baseline"]
    _require(
        isinstance(baseline, dict)
        and set(baseline) == {"dataset_count", "dataset_set_sha256", "records", "records_sha256"}
        and isinstance(baseline["records"], list)
        and type(baseline["dataset_count"]) is int
        and baseline["dataset_count"] == len(baseline["records"])
        and baseline["dataset_count"] > 0
        and baseline["records_sha256"] == digest(baseline["records"]),
        "online activation acquisition baseline is invalid",
    )
    expected_record_keys = {
        "api_bundle_content_sha256",
        "checksums_sha256",
        "connector_version",
        "cursor_kind",
        "cursor_sha256",
        "dataset",
        "generation",
        "inbox_bundle_id",
        "last_full_at",
        "manifest_sha256",
        "page_count",
        "request_id",
        "row_count",
        "signature_sha256",
    }
    datasets: list[str] = []
    for record in baseline["records"]:
        _require(
            isinstance(record, dict)
            and set(record) == expected_record_keys
            and isinstance(record["dataset"], str)
            and SAFE_ID_RE.fullmatch(record["dataset"]) is not None
            and isinstance(record["request_id"], str)
            and SAFE_ID_RE.fullmatch(record["request_id"]) is not None
            and isinstance(record["inbox_bundle_id"], str)
            and SAFE_ID_RE.fullmatch(record["inbox_bundle_id"]) is not None
            and record["cursor_kind"] in {"date", "snapshot_timestamp", "timestamp"}
            and VERSION_RE.fullmatch(record["connector_version"]) is not None
            and type(record["generation"]) is int
            and record["generation"] > 0
            and type(record["page_count"]) is int
            and record["page_count"] > 0
            and type(record["row_count"]) is int
            and record["row_count"] >= 0,
            "online activation acquisition baseline record is invalid",
        )
        for field in (
            "api_bundle_content_sha256",
            "checksums_sha256",
            "cursor_sha256",
            "manifest_sha256",
            "signature_sha256",
        ):
            _sha256(record[field], field=f"acquisition_baseline.{field}")
        _timestamp(record["last_full_at"], field="acquisition_baseline.last_full_at")
        datasets.append(record["dataset"])
        _require(
            record["connector_version"] == body["connector"]["version"],
            "online activation acquisition baseline connector version differs",
        )
    _require(
        datasets == sorted(datasets)
        and len(set(datasets)) == len(datasets)
        and baseline["dataset_set_sha256"] == digest(tuple(datasets))
        and body["enabled_dataset_set_sha256"] == baseline["dataset_set_sha256"],
        "online activation acquisition baseline dataset set is invalid",
    )
    issued = _timestamp(body["issued_at"], field="issued_at")
    expires = _timestamp(body["expires_at"], field="expires_at")
    current = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    _require(issued <= current < expires <= issued + MAX_ACTIVATION_VALIDITY, "online activation is outside its validity window")


def generate_online_activation_keypair(private_key_path: Path, public_key_path: Path) -> tuple[Path, Path]:
    private = Ed25519PrivateKey.generate()
    private_payload = private.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_payload = private.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    private_result = _write_new_owner_file(
        private_key_path, private_payload, label="Armsoft online activation private key"
    )
    try:
        public_result = _write_new_owner_file(
            public_key_path, public_payload, label="Armsoft online activation public key"
        )
    except Exception:
        private_result.unlink(missing_ok=True)
        raise
    return private_result, public_result


def issue_online_activation_receipt(body: dict[str, Any], *, private_key_path: Path) -> dict[str, Any]:
    validate_online_activation_body(body, now=_timestamp(body["issued_at"], field="issued_at"))
    private_payload = _read_owner_file(
        private_key_path, label="Armsoft online activation private key", maximum=16 * 1024
    )
    try:
        private = serialization.load_pem_private_key(private_payload, password=None)
    except (TypeError, ValueError) as exc:
        raise ContractError("Armsoft online activation private key is invalid") from exc
    _require(isinstance(private, Ed25519PrivateKey), "Armsoft online activation key must be Ed25519")
    public_raw = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return {
        "body": body,
        "signature": {
            "algorithm": "Ed25519",
            "public_key_sha256": hashlib.sha256(public_raw).hexdigest(),
            "value": base64.b64encode(private.sign(canonical_json(body).encode())).decode("ascii"),
        },
    }


def write_online_activation_receipt(path: Path, receipt: Mapping[str, Any]) -> Path:
    return _write_new_owner_file(
        path,
        (canonical_json(dict(receipt)) + "\n").encode(),
        label="Armsoft online activation receipt",
    )


def online_activation_receipt_sha256(path: Path) -> str:
    return hashlib.sha256(
        _read_owner_file(path, label="Armsoft online activation receipt", maximum=MAX_RECEIPT_BYTES)
    ).hexdigest()


def load_online_activation_receipt(
    path: Path,
    *,
    public_key_path: Path,
    profile: AccountantApiProfile,
    selection: ResolvedSourceSelection,
    selection_sha256: str,
    schedule: OnlineAcquisitionSchedule,
    repository: OnlineSyncStateRepository,
    inbox: ImmutableApiInbox,
    inbox_public_key_path: Path,
    evidence: OnlineActivationEvidencePaths,
    release: OnlineReleaseBinding,
    connector: OnlineConnectorBinding,
    mapping: OnlineMirrorMappingContract | None = None,
    now: dt.datetime | None = None,
) -> OnlineActivationReceipt:
    active_mapping = mapping or OnlineMirrorMappingContract.load()
    raw = _read_owner_file(path, label="Armsoft online activation receipt", maximum=MAX_RECEIPT_BYTES)
    try:
        text = raw.decode()
        receipt = json.loads(text, object_pairs_hook=_strict_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ContractError("Armsoft online activation receipt cannot be parsed") from exc
    _require(isinstance(receipt, dict) and set(receipt) == {"body", "signature"}, "online activation receipt shape is invalid")
    body = receipt["body"]
    signature = receipt["signature"]
    _require(
        isinstance(signature, dict)
        and set(signature) == {"algorithm", "public_key_sha256", "value"}
        and signature["algorithm"] == "Ed25519",
        "online activation signature shape is invalid",
    )
    validate_online_activation_body(body, now=now)
    _require(text == canonical_json(receipt) + "\n", "online activation receipt is not canonical JSON")
    public_payload = _read_owner_file(
        public_key_path, label="Armsoft online activation public key", maximum=16 * 1024
    )
    try:
        public = serialization.load_pem_public_key(public_payload)
    except (TypeError, ValueError) as exc:
        raise ContractError("Armsoft online activation public key is invalid") from exc
    _require(isinstance(public, Ed25519PublicKey), "Armsoft online activation public key must be Ed25519")
    public_raw = public.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    _require(
        signature["public_key_sha256"] == hashlib.sha256(public_raw).hexdigest(),
        "online activation receipt is bound to another public key",
    )
    try:
        public.verify(base64.b64decode(signature["value"], validate=True), canonical_json(body).encode())
    except (TypeError, ValueError, InvalidSignature) as exc:
        raise ContractError("Armsoft online activation signature is invalid") from exc
    current = now or dt.datetime.now(dt.timezone.utc)
    evidence_digests, valid_until = validate_online_activation_evidence(
        evidence,
        profile=profile,
        selection=selection,
        selection_sha256=selection_sha256,
        schedule=schedule,
        mapping=active_mapping,
        now=current,
    )
    _require(body["evidence"] == evidence_digests, "online activation evidence changed after approval")
    _require(
        _timestamp(body["expires_at"], field="expires_at") <= valid_until,
        "online activation outlives current evidence",
    )
    _require(body["release"] == release.value(), "online activation release binding changed")
    _require(body["connector"] == connector.value(), "online activation connector binding changed")
    _require(
        body["profile_sha256"] == profile.digest
        and body["profile_generation"] == profile.profile_generation
        and body["selection_sha256"] == selection_sha256
        and body["schedule_sha256"] == schedule.digest
        and body["source_identity_sha256"] == _source_identity(profile)
        and body["online_contract_sha256"] == profile.online_contract_sha256
        and body["mapping_contract_sha256"] == active_mapping.digest,
        "online activation customer or contract identity changed",
    )
    _require(
        body["source_selection"] == source_selection_binding(selection),
        "online activation source selection changed after approval",
    )
    _require(
        body["inbox_public_key_sha256"] == _inbox_public_key_sha256(inbox_public_key_path),
        "online activation inbox signing key changed",
    )
    repository.validate_acquisition_activation_baseline(
        profile=profile,
        baseline=body["acquisition_baseline"],
        inbox=inbox,
        inbox_public_key_path=inbox_public_key_path,
    )
    return OnlineActivationReceipt(
        receipt_sha256=hashlib.sha256(raw).hexdigest(),
        profile_sha256=profile.digest,
        release_tuple_sha256=release.tuple_sha256,
        baseline_sha256=body["acquisition_baseline"]["records_sha256"],
        mode=selection.mode,
        expires_at=body["expires_at"],
    )


__all__ = [
    "ACQUISITION_SCOPE",
    "ADMISSION_EVIDENCE_FILES",
    "BASE_GATE_FILES",
    "GATE_ATTESTATIONS",
    "HYBRID_GATE_FILE",
    "OnlineActivationEvidencePaths",
    "OnlineActivationReceipt",
    "OnlineConnectorBinding",
    "OnlineReleaseBinding",
    "generate_online_activation_keypair",
    "issue_online_activation_receipt",
    "load_online_activation_receipt",
    "online_activation_readiness",
    "online_activation_receipt_sha256",
    "online_production_blockers",
    "prepare_online_activation_body",
    "validate_online_activation_body",
    "validate_online_activation_evidence",
    "write_online_activation_receipt",
]
