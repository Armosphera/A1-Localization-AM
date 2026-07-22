"""Signed, append-only production publication for reconciled hybrid trace candidates.

The SQL mirror remains the sole financial source. This module can publish only
the bounded REST-to-SQL trace keys already certified by the nonpublishing
candidate ledger. It never copies journal amounts, advances a source cursor,
or writes Armsoft or native Odoo accounting records.
"""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import os
import re
import sqlite3
import stat
import threading
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .canonical import canonical_json, date_text, digest, timestamp_text
from .errors import ContractError
from .hybrid_trace_projection import (
    DOCUMENT_TYPE_RE,
    HybridTraceCoveragePolicy,
    HybridTraceProjectionContract,
    HybridTraceProjectionRepository,
)
from .online_activation import OnlineActivationReceipt, OnlineConnectorBinding, OnlineReleaseBinding
from .online_api import AccountantApiContract, AccountantApiProfile
from .online_hybrid_reconciliation import HybridReconciliationContract

HYBRID_PUBLICATION_SCHEMA_VERSION = 1
MAX_ACTIVATION_BYTES = 256 * 1024
MAX_EVIDENCE_BYTES = 2 * 1024 * 1024
MAX_VALIDITY = dt.timedelta(days=31)
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
SAFE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")

GATE_ATTESTATIONS: dict[str, frozenset[str]] = {
    "ARMSOFT_HYBRID_CUSTOMER_POLICY": frozenset(
        {
            "customer_and_company_bound",
            "document_type_dispositions_reviewed",
            "no_model_training",
            "no_native_odoo_accounting",
            "reporting_scope_trace_only",
            "retention_approved",
        }
    ),
    "ARMSOFT_HYBRID_DUAL_SOURCE_RECONCILIATION": frozenset(
        {
            "candidate_hash_verified",
            "complete_transaction_multiset",
            "document_line_totals_reconciled",
            "no_duplicate_financial_projection",
            "sql_publication_current",
            "sql_reconciliation_gates_passed",
        }
    ),
    "ARMSOFT_HYBRID_RECOVERY": frozenset(
        {
            "append_only_audit_recovery",
            "backup_restore_passed",
            "cursor_rebuild_passed",
            "rollback_passed",
            "source_mutation_absent",
        }
    ),
    "ARMSOFT_HYBRID_OWNER_ACTIVATION": frozenset(
        {
            "candidate_identity_approved",
            "customer_identity_approved",
            "expiry_approved",
            "release_identity_approved",
            "trace_publication_approved",
        }
    ),
}
GATE_FILES = {
    "customer_policy_sha256": ("customer-policy.json", "ARMSOFT_HYBRID_CUSTOMER_POLICY"),
    "dual_source_reconciliation_sha256": (
        "dual-source-reconciliation.json",
        "ARMSOFT_HYBRID_DUAL_SOURCE_RECONCILIATION",
    ),
    "recovery_sha256": ("recovery.json", "ARMSOFT_HYBRID_RECOVERY"),
    "owner_activation_sha256": ("owner-activation.json", "ARMSOFT_HYBRID_OWNER_ACTIVATION"),
}
GATE_KEYS = frozenset(
    {
        "a1_release_tuple_sha256",
        "attestations",
        "candidate_id",
        "candidate_projection_sha256",
        "expires_at",
        "gate",
        "issued_at",
        "policy_sha256",
        "profile_id",
        "projection_contract_sha256",
        "schema_version",
        "source_company_code",
        "source_evidence_sha256",
        "sql_reconciliation_sha256",
        "sql_run_id",
        "sql_snapshot_sha256",
        "status",
        "transaction_reconciliation_sha256",
    }
)
BODY_KEYS = frozenset(
    {
        "a1_release",
        "activation_scope",
        "application_cycle_id",
        "application_cycle_sha256",
        "candidate_id",
        "candidate_projection_sha256",
        "connector",
        "document_count",
        "duplicate_financial_projection",
        "evidence",
        "exact_trace_count",
        "expires_at",
        "financial_source",
        "issued_at",
        "journal_only_count",
        "line_link_count",
        "native_odoo_accounting_writes",
        "online_activation_receipt_sha256",
        "online_projection",
        "policy_sha256",
        "production_cursor_enabled",
        "production_publication_enabled",
        "profile_id",
        "projection_contract_sha256",
        "schema_version",
        "source_company_code",
        "source_write_capability",
        "sql_activation_receipt_sha256",
        "sql_reconciliation_sha256",
        "sql_run_id",
        "sql_snapshot_sha256",
        "status",
        "transaction_reconciliation_sha256",
        "window_end",
        "window_start",
    }
)


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ContractError("Armsoft hybrid publication JSON contains a duplicate key")
        value[key] = item
    return value


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ContractError(message)


def _sha256(value: Any, *, field: str) -> str:
    _require(isinstance(value, str) and SHA256_RE.fullmatch(value) is not None, f"{field} is invalid")
    return value


def _safe_id(value: Any, *, field: str) -> str:
    _require(isinstance(value, str) and SAFE_ID_RE.fullmatch(value) is not None, f"{field} is invalid")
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


def _now_text(value: dt.datetime | str | None = None) -> str:
    return timestamp_text(value or dt.datetime.now(dt.timezone.utc), field="hybrid_publication_time") or ""


def _read_owner_file(path: Path, *, label: str, maximum: int = MAX_EVIDENCE_BYTES) -> bytes:
    supplied = Path(path).expanduser()
    _require(supplied.is_absolute(), f"{label} path must be absolute")
    candidate = Path(os.path.abspath(str(supplied)))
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
        payload = os.read(descriptor, maximum + 1)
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
    supplied = Path(path).expanduser()
    _require(supplied.is_absolute(), f"{label} path must be absolute")
    candidate = Path(os.path.abspath(str(supplied)))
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
        text = raw.decode("utf-8")
        value = json.loads(text, object_pairs_hook=_strict_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ContractError(f"{label} cannot be parsed") from exc
    _require(isinstance(value, dict) and text == canonical_json(value) + "\n", f"{label} is not canonical JSON")
    return raw, value


@dataclass(frozen=True)
class HybridTracePublicationContract:
    version: str
    digest: str
    candidate_contract_sha256: str

    @classmethod
    def load(
        cls,
        path: Path | None = None,
        digest_path: Path | None = None,
        *,
        candidate_contract: HybridTraceProjectionContract | None = None,
    ) -> HybridTracePublicationContract:
        candidate = candidate_contract or HybridTraceProjectionContract.load()
        contract_path = path or Path(__file__).resolve().parents[1] / "hybrid_trace_publication_lock.json"
        checksum_path = digest_path or contract_path.with_suffix(".sha256")
        try:
            raw = contract_path.read_bytes()
            expected, filename = checksum_path.read_text(encoding="ascii").strip().split("  ", 1)
            value = json.loads(raw, object_pairs_hook=_strict_object)
        except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
            raise ContractError("Armsoft hybrid publication contract cannot be parsed") from exc
        actual = hashlib.sha256(raw).hexdigest()
        expected_controls = {
            "activation_receipt_required": True,
            "append_only_publication": True,
            "backdated_cursor_regression_permitted": False,
            "candidate_must_be_current_for_window": True,
            "duplicate_financial_projection_permitted": False,
            "financial_source": "authoritative_sql_mirror",
            "native_odoo_accounting_writes": False,
            "online_projection": "trace_only",
            "production_cursor_transactional": True,
            "source_writes": False,
        }
        _require(
            isinstance(value, dict)
            and set(value)
            == {"candidate_contract_sha256", "contract_version", "controls", "schema_version", "target_family"}
            and value["schema_version"] == 1
            and value["contract_version"] == "0.1.0"
            and value["target_family"] == "a1-armsoft-hybrid-trace-publication"
            and value["candidate_contract_sha256"] == candidate.digest
            and value["controls"] == expected_controls
            and filename == contract_path.name
            and expected == actual,
            "Armsoft hybrid publication contract is stale or unsafe",
        )
        return cls(value["contract_version"], actual, candidate.digest)


@dataclass(frozen=True)
class HybridPublicationEvidencePaths:
    root: Path
    gates: Mapping[str, Path]

    @classmethod
    def from_directory(cls, root: Path) -> HybridPublicationEvidencePaths:
        supplied = Path(root).expanduser()
        _require(supplied.is_absolute(), "Armsoft hybrid publication evidence directory must be absolute")
        candidate = Path(os.path.abspath(str(supplied)))
        try:
            info = os.lstat(candidate)
        except OSError as exc:
            raise ContractError("Armsoft hybrid publication evidence directory cannot be inspected") from exc
        _require(
            stat.S_ISDIR(info.st_mode)
            and not stat.S_ISLNK(info.st_mode)
            and info.st_uid == os.getuid()
            and stat.S_IMODE(info.st_mode) == 0o700,
            "Armsoft hybrid publication evidence directory must be owner-only mode 0700",
        )
        return cls(candidate, MappingProxyType({key: candidate / item[0] for key, item in GATE_FILES.items()}))


def _candidate_binding(candidate: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "application_cycle_id": candidate["application_cycle_id"],
        "application_cycle_sha256": candidate["application_cycle_sha256"],
        "candidate_id": candidate["candidate_id"],
        "candidate_projection_sha256": candidate["projection_sha256"],
        "document_count": candidate["document_count"],
        "exact_trace_count": candidate["exact_trace_count"],
        "journal_only_count": candidate["journal_only_count"],
        "line_link_count": candidate["line_link_count"],
        "policy_sha256": candidate["policy_sha256"],
        "profile_id": candidate["profile_id"],
        "projection_contract_sha256": candidate["projection_contract_sha256"],
        "source_company_code": candidate["source_company_code"],
        "sql_reconciliation_sha256": candidate["sql_reconciliation_sha256"],
        "sql_run_id": candidate["sql_run_id"],
        "sql_snapshot_sha256": candidate["sql_snapshot_sha256"],
        "transaction_reconciliation_sha256": candidate["transaction_reconciliation_sha256"],
        "window_end": candidate["window_end"],
        "window_start": candidate["window_start"],
    }


def validate_hybrid_publication_evidence(
    evidence: HybridPublicationEvidencePaths,
    *,
    candidate: Mapping[str, Any],
    release: OnlineReleaseBinding,
    now: dt.datetime,
) -> tuple[dict[str, str], dt.datetime]:
    binding = _candidate_binding(candidate)
    digests: dict[str, str] = {}
    source_hashes: set[str] = set()
    expiries: list[dt.datetime] = []
    for field, (_filename, gate) in GATE_FILES.items():
        raw, value = _canonical_owner_json(evidence.gates[field], label=f"Armsoft {gate} evidence")
        expected_attestations = GATE_ATTESTATIONS[gate]
        _require(isinstance(value, dict) and set(value) == GATE_KEYS, f"Armsoft {gate} evidence shape is invalid")
        _require(
            value["schema_version"] == 1
            and value["gate"] == gate
            and value["status"] == "APPROVED"
            and value["profile_id"] == binding["profile_id"]
            and value["source_company_code"] == binding["source_company_code"]
            and value["candidate_id"] == binding["candidate_id"]
            and value["candidate_projection_sha256"] == binding["candidate_projection_sha256"]
            and value["policy_sha256"] == binding["policy_sha256"]
            and value["projection_contract_sha256"] == binding["projection_contract_sha256"]
            and value["sql_run_id"] == binding["sql_run_id"]
            and value["sql_snapshot_sha256"] == binding["sql_snapshot_sha256"]
            and value["sql_reconciliation_sha256"] == binding["sql_reconciliation_sha256"]
            and value["transaction_reconciliation_sha256"] == binding["transaction_reconciliation_sha256"]
            and value["a1_release_tuple_sha256"] == release.tuple_sha256
            and isinstance(value["attestations"], dict)
            and set(value["attestations"]) == expected_attestations
            and all(item is True for item in value["attestations"].values()),
            f"Armsoft {gate} evidence identity is invalid",
        )
        source_hash = _sha256(value["source_evidence_sha256"], field=f"{gate}.source_evidence_sha256")
        _require(source_hash not in source_hashes, "Armsoft hybrid publication gates reuse source evidence")
        source_hashes.add(source_hash)
        issued = _timestamp(value["issued_at"], field=f"{gate}.issued_at")
        expires = _timestamp(value["expires_at"], field=f"{gate}.expires_at")
        _require(issued <= now < expires <= issued + dt.timedelta(days=120), f"Armsoft {gate} evidence expired")
        digests[field] = hashlib.sha256(raw).hexdigest()
        expiries.append(expires)
    _require(len(set(digests.values())) == len(digests), "Armsoft hybrid publication evidence files must be distinct")
    return digests, min(expiries)


def prepare_hybrid_publication_body(
    *,
    candidate_repository: HybridTraceProjectionRepository,
    candidate_id: str,
    profile: AccountantApiProfile,
    policy: HybridTraceCoveragePolicy,
    sql_activation_receipt: Mapping[str, Any],
    sql_activation_receipt_sha256: str,
    online_activation: OnlineActivationReceipt,
    release: OnlineReleaseBinding,
    connector: OnlineConnectorBinding,
    evidence: HybridPublicationEvidencePaths,
    issued_at: dt.datetime,
    expires_at: dt.datetime,
    publication_contract: HybridTracePublicationContract | None = None,
) -> dict[str, Any]:
    profile.validate(AccountantApiContract.load())
    contract = publication_contract or HybridTracePublicationContract.load()
    policy.validate(
        profile=profile,
        projection_contract=HybridTraceProjectionContract.load(),
        hybrid_contract=HybridReconciliationContract.load(),
    )
    candidate = candidate_repository.candidate(profile.profile_id, candidate_id)
    _require(candidate is not None, "Armsoft hybrid publication candidate is missing")
    _require(candidate["current_for_window"] is True, "Armsoft hybrid publication candidate was superseded")
    _require(
        candidate["profile_id"] == profile.profile_id
        and candidate["source_company_code"] == profile.source_company_code
        and candidate["policy_sha256"] == policy.digest
        and candidate["projection_contract_sha256"] == contract.candidate_contract_sha256,
        "Armsoft hybrid publication candidate differs from the exact profile or policy",
    )
    _require(
        candidate["production_publication_eligible"] == 0
        and candidate["production_cursor_advanced"] == 0
        and candidate["duplicate_financial_projection"] == 0
        and candidate["native_odoo_accounting_writes"] == 0,
        "Armsoft hybrid publication candidate safety boundary changed",
    )
    _sha256(sql_activation_receipt_sha256, field="sql activation receipt SHA-256")
    _require(
        isinstance(sql_activation_receipt, Mapping)
        and set(sql_activation_receipt) == {"body", "signature"}
        and isinstance(sql_activation_receipt["body"], Mapping),
        "Armsoft SQL activation receipt is invalid",
    )
    sql_body = sql_activation_receipt["body"]
    _require(
        sql_body.get("status") == "APPROVED_FOR_SCHEDULED_SYNC"
        and sql_body.get("approval_scope") == "daily_incremental_read_only_source_mirror"
        and sql_body.get("baseline_run_id") == candidate["sql_run_id"]
        and sql_body.get("baseline_snapshot_sha256") == candidate["sql_snapshot_sha256"]
        and sql_body.get("source_database_identity_sha256") == policy.source_database_identity_sha256,
        "Armsoft SQL activation differs from the trace candidate",
    )
    _require(
        online_activation.status == "APPROVED_FOR_NONPUBLISHING_ONLINE_ACQUISITION_AND_STAGING"
        and online_activation.mode == "hybrid"
        and online_activation.profile_sha256 == profile.digest
        and online_activation.release_tuple_sha256 == release.tuple_sha256
        and online_activation.production_enabled is False
        and online_activation.publication_eligible is False,
        "Armsoft online activation differs from the trace candidate",
    )
    _require(
        connector.online_contract_sha256 == profile.online_contract_sha256,
        "Armsoft hybrid publication connector contract differs",
    )
    _require(
        issued_at.tzinfo is not None
        and issued_at.utcoffset() is not None
        and expires_at.tzinfo is not None
        and expires_at.utcoffset() is not None,
        "Armsoft hybrid publication activation timestamps require timezones",
    )
    issued = issued_at.astimezone(dt.timezone.utc).replace(microsecond=0)
    expires = expires_at.astimezone(dt.timezone.utc).replace(microsecond=0)
    _require(issued < expires <= issued + MAX_VALIDITY, "Armsoft hybrid publication validity window is invalid")
    evidence_digests, evidence_valid_until = validate_hybrid_publication_evidence(
        evidence,
        candidate=candidate,
        release=release,
        now=issued,
    )
    _require(expires <= evidence_valid_until, "Armsoft hybrid publication outlives required evidence")
    body = {
        **_candidate_binding(candidate),
        "a1_release": release.value(),
        "activation_scope": "publish_reconciled_hybrid_trace_only",
        "connector": connector.value(),
        "duplicate_financial_projection": False,
        "evidence": evidence_digests,
        "expires_at": expires.isoformat().replace("+00:00", "Z"),
        "financial_source": "authoritative_sql_mirror",
        "issued_at": issued.isoformat().replace("+00:00", "Z"),
        "native_odoo_accounting_writes": False,
        "online_activation_receipt_sha256": online_activation.receipt_sha256,
        "online_projection": "trace_only",
        "production_cursor_enabled": True,
        "production_publication_enabled": True,
        "schema_version": 1,
        "source_write_capability": False,
        "sql_activation_receipt_sha256": sql_activation_receipt_sha256,
        "status": "APPROVED_FOR_HYBRID_TRACE_PUBLICATION",
    }
    validate_hybrid_publication_body(body, now=issued)
    return body


def validate_hybrid_publication_body(body: Any, *, now: dt.datetime | None = None) -> None:
    _require(isinstance(body, dict) and set(body) == BODY_KEYS, "Armsoft hybrid publication body shape is invalid")
    _require(
        body["schema_version"] == 1
        and body["status"] == "APPROVED_FOR_HYBRID_TRACE_PUBLICATION"
        and body["activation_scope"] == "publish_reconciled_hybrid_trace_only"
        and body["financial_source"] == "authoritative_sql_mirror"
        and body["online_projection"] == "trace_only"
        and body["production_publication_enabled"] is True
        and body["production_cursor_enabled"] is True
        and body["source_write_capability"] is False
        and body["duplicate_financial_projection"] is False
        and body["native_odoo_accounting_writes"] is False,
        "Armsoft hybrid publication safety boundary is invalid",
    )
    for field in (
        "application_cycle_sha256",
        "candidate_projection_sha256",
        "online_activation_receipt_sha256",
        "policy_sha256",
        "projection_contract_sha256",
        "sql_activation_receipt_sha256",
        "sql_reconciliation_sha256",
        "sql_snapshot_sha256",
        "transaction_reconciliation_sha256",
    ):
        _sha256(body[field], field=field)
    for field in ("application_cycle_id", "candidate_id", "profile_id", "source_company_code", "sql_run_id"):
        _safe_id(body[field], field=field)
    _require(
        date_text(body["window_start"], field="window_start") == body["window_start"]
        and date_text(body["window_end"], field="window_end") == body["window_end"]
        and body["window_start"] <= body["window_end"],
        "Armsoft hybrid publication window is invalid",
    )
    for field in ("document_count", "exact_trace_count", "journal_only_count", "line_link_count"):
        _require(type(body[field]) is int and body[field] >= 0, f"{field} is invalid")
    _require(
        body["document_count"] == body["exact_trace_count"] + body["journal_only_count"],
        "Armsoft hybrid publication document counts differ",
    )
    _require(isinstance(body["a1_release"], dict), "Armsoft hybrid publication release binding is invalid")
    _require(isinstance(body["connector"], dict), "Armsoft hybrid publication connector binding is invalid")
    OnlineReleaseBinding(**body["a1_release"])
    OnlineConnectorBinding(**body["connector"])
    evidence = body["evidence"]
    _require(
        isinstance(evidence, dict)
        and set(evidence) == set(GATE_FILES)
        and len(set(evidence.values())) == len(evidence)
        and all(isinstance(value, str) and SHA256_RE.fullmatch(value) for value in evidence.values()),
        "Armsoft hybrid publication evidence binding is invalid",
    )
    issued = _timestamp(body["issued_at"], field="issued_at")
    expires = _timestamp(body["expires_at"], field="expires_at")
    current = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    _require(issued <= current < expires <= issued + MAX_VALIDITY, "Armsoft hybrid publication activation expired")


def generate_hybrid_publication_keypair(private_key_path: Path, public_key_path: Path) -> tuple[Path, Path]:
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
    private_path = _write_new_owner_file(private_key_path, private_payload, label="hybrid publication private key")
    try:
        public_path = _write_new_owner_file(public_key_path, public_payload, label="hybrid publication public key")
    except Exception:
        private_path.unlink(missing_ok=True)
        raise
    return private_path, public_path


def issue_hybrid_publication_activation(body: dict[str, Any], *, private_key_path: Path) -> dict[str, Any]:
    validate_hybrid_publication_body(body, now=_timestamp(body["issued_at"], field="issued_at"))
    payload = _read_owner_file(private_key_path, label="hybrid publication private key", maximum=16 * 1024)
    try:
        private = serialization.load_pem_private_key(payload, password=None)
    except (TypeError, ValueError) as exc:
        raise ContractError("Armsoft hybrid publication private key is invalid") from exc
    _require(isinstance(private, Ed25519PrivateKey), "Armsoft hybrid publication key must be Ed25519")
    public_raw = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    signature = private.sign(canonical_json(body).encode("utf-8"))
    return {
        "body": body,
        "signature": {
            "algorithm": "Ed25519",
            "public_key_sha256": hashlib.sha256(public_raw).hexdigest(),
            "value": base64.b64encode(signature).decode("ascii"),
        },
    }


def write_hybrid_publication_activation(path: Path, receipt: Mapping[str, Any]) -> Path:
    return _write_new_owner_file(
        path,
        (canonical_json(receipt) + "\n").encode("utf-8"),
        label="hybrid publication activation receipt",
    )


@dataclass(frozen=True)
class HybridPublicationActivation:
    receipt_sha256: str
    body: Mapping[str, Any]

    def __post_init__(self) -> None:
        _sha256(self.receipt_sha256, field="hybrid publication receipt SHA-256")
        validate_hybrid_publication_body(
            dict(self.body),
            now=_timestamp(self.body.get("issued_at"), field="issued_at"),
        )


def load_hybrid_publication_activation(
    path: Path,
    *,
    public_key_path: Path,
    candidate_repository: HybridTraceProjectionRepository,
    profile: AccountantApiProfile,
    policy: HybridTraceCoveragePolicy,
    sql_activation_receipt: Mapping[str, Any],
    sql_activation_receipt_sha256: str,
    online_activation: OnlineActivationReceipt,
    release: OnlineReleaseBinding,
    connector: OnlineConnectorBinding,
    evidence: HybridPublicationEvidencePaths,
    now: dt.datetime | None = None,
) -> HybridPublicationActivation:
    raw = _read_owner_file(path, label="hybrid publication activation receipt", maximum=MAX_ACTIVATION_BYTES)
    try:
        text = raw.decode("utf-8")
        receipt = json.loads(text, object_pairs_hook=_strict_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ContractError("Armsoft hybrid publication activation cannot be parsed") from exc
    _require(
        isinstance(receipt, dict)
        and set(receipt) == {"body", "signature"}
        and text == canonical_json(receipt) + "\n",
        "Armsoft hybrid publication activation is not canonical",
    )
    body = receipt["body"]
    signature = receipt["signature"]
    validate_hybrid_publication_body(body, now=now)
    _require(
        isinstance(signature, dict)
        and set(signature) == {"algorithm", "public_key_sha256", "value"}
        and signature["algorithm"] == "Ed25519",
        "Armsoft hybrid publication signature shape is invalid",
    )
    public_payload = _read_owner_file(public_key_path, label="hybrid publication public key", maximum=16 * 1024)
    try:
        public = serialization.load_pem_public_key(public_payload)
    except (TypeError, ValueError) as exc:
        raise ContractError("Armsoft hybrid publication public key is invalid") from exc
    _require(isinstance(public, Ed25519PublicKey), "Armsoft hybrid publication public key must be Ed25519")
    public_raw = public.public_bytes(encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw)
    _require(
        signature["public_key_sha256"] == hashlib.sha256(public_raw).hexdigest(),
        "Armsoft hybrid publication activation is bound to another key",
    )
    try:
        public.verify(base64.b64decode(signature["value"], validate=True), canonical_json(body).encode("utf-8"))
    except (TypeError, ValueError, InvalidSignature) as exc:
        raise ContractError("Armsoft hybrid publication signature is invalid") from exc
    current = now or dt.datetime.now(dt.timezone.utc)
    expected = prepare_hybrid_publication_body(
        candidate_repository=candidate_repository,
        candidate_id=body["candidate_id"],
        profile=profile,
        policy=policy,
        sql_activation_receipt=sql_activation_receipt,
        sql_activation_receipt_sha256=sql_activation_receipt_sha256,
        online_activation=online_activation,
        release=release,
        connector=connector,
        evidence=evidence,
        issued_at=_timestamp(body["issued_at"], field="issued_at"),
        expires_at=_timestamp(body["expires_at"], field="expires_at"),
    )
    _require(body == expected, "Armsoft hybrid publication activation context changed after signing")
    validate_hybrid_publication_body(body, now=current)
    return HybridPublicationActivation(hashlib.sha256(raw).hexdigest(), MappingProxyType(dict(body)))


@dataclass(frozen=True)
class HybridPublicationReceipt:
    publication_id: str
    profile_id: str
    candidate_id: str
    cursor_date: str
    cursor_advanced: bool
    created: bool


class HybridTracePublicationRepository:
    """Append-only trace publication and monotonic cursor in the candidate DB."""

    def __init__(self, path: Path, *, create: bool = True) -> None:
        supplied = Path(path).expanduser()
        _require(supplied.is_absolute(), "Armsoft hybrid publication database path must be absolute")
        _require(not supplied.is_symlink() and not supplied.parent.is_symlink(), "Armsoft hybrid publication path is unsafe")
        self.path = supplied.resolve(strict=False)
        self._lock = threading.RLock()
        _require(self.path.exists(), "Armsoft hybrid publication requires an initialized candidate database")
        info = os.lstat(self.path)
        _require(
            stat.S_ISREG(info.st_mode)
            and info.st_uid == os.getuid()
            and stat.S_IMODE(info.st_mode) == 0o600,
            "Armsoft hybrid publication database must be owner-only mode 0600",
        )
        if create:
            self._initialize()
        else:
            self._verify_schema()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=5.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA trusted_schema=OFF")
        connection.execute("PRAGMA busy_timeout=5000")
        connection.execute("PRAGMA synchronous=FULL")
        return connection

    def _initialize(self) -> None:
        with self._lock, self._connect() as connection:
            tables = {row["name"] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            _require(
                {"hybrid_trace_candidates", "hybrid_trace_documents"} <= tables,
                "Armsoft hybrid publication candidate schema is missing",
            )
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS hybrid_publication_schema_metadata (
                    schema_version INTEGER PRIMARY KEY,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS hybrid_trace_publications (
                    publication_id TEXT PRIMARY KEY,
                    profile_id TEXT NOT NULL,
                    candidate_id TEXT NOT NULL UNIQUE REFERENCES hybrid_trace_candidates(candidate_id),
                    candidate_projection_sha256 TEXT NOT NULL,
                    activation_receipt_sha256 TEXT NOT NULL UNIQUE,
                    activation_body_json TEXT NOT NULL,
                    activation_body_sha256 TEXT NOT NULL,
                    window_start TEXT NOT NULL,
                    window_end TEXT NOT NULL,
                    previous_cursor_date TEXT,
                    cursor_date TEXT NOT NULL,
                    cursor_advanced INTEGER NOT NULL CHECK(cursor_advanced IN (0, 1)),
                    supersedes_publication_id TEXT REFERENCES hybrid_trace_publications(publication_id),
                    state TEXT NOT NULL CHECK(state = 'published_trace_only'),
                    financial_source TEXT NOT NULL CHECK(financial_source = 'authoritative_sql_mirror'),
                    online_projection TEXT NOT NULL CHECK(online_projection = 'trace_only'),
                    duplicate_financial_projection INTEGER NOT NULL CHECK(duplicate_financial_projection = 0),
                    native_odoo_accounting_writes INTEGER NOT NULL CHECK(native_odoo_accounting_writes = 0),
                    source_write_capability INTEGER NOT NULL CHECK(source_write_capability = 0),
                    document_count INTEGER NOT NULL CHECK(document_count >= 0),
                    documents_sha256 TEXT NOT NULL,
                    published_at TEXT NOT NULL,
                    actor TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS hybrid_trace_publication_documents (
                    publication_id TEXT NOT NULL REFERENCES hybrid_trace_publications(publication_id),
                    document_isn TEXT NOT NULL,
                    document_type TEXT NOT NULL,
                    disposition TEXT NOT NULL CHECK(disposition IN ('exact-trace-required', 'sql-journal-only')),
                    payload_json TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL,
                    PRIMARY KEY(publication_id, document_isn, document_type)
                );
                CREATE INDEX IF NOT EXISTS hybrid_trace_publication_document_lookup
                    ON hybrid_trace_publication_documents(document_isn, document_type, publication_id);
                CREATE TABLE IF NOT EXISTS hybrid_trace_cursor_events (
                    cursor_event_id TEXT PRIMARY KEY,
                    publication_id TEXT NOT NULL UNIQUE REFERENCES hybrid_trace_publications(publication_id),
                    profile_id TEXT NOT NULL,
                    previous_cursor_date TEXT,
                    cursor_date TEXT NOT NULL,
                    cursor_advanced INTEGER NOT NULL CHECK(cursor_advanced IN (0, 1)),
                    occurred_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS hybrid_trace_publication_audit_events (
                    event_id TEXT PRIMARY KEY,
                    occurred_at TEXT NOT NULL,
                    profile_id TEXT NOT NULL,
                    candidate_id TEXT NOT NULL,
                    publication_id TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    request_sha256 TEXT NOT NULL,
                    result_sha256 TEXT NOT NULL
                );
                """
            )
            for table in (
                "hybrid_trace_publications",
                "hybrid_trace_publication_documents",
                "hybrid_trace_cursor_events",
                "hybrid_trace_publication_audit_events",
            ):
                connection.executescript(
                    f"""
                    CREATE TRIGGER IF NOT EXISTS {table}_immutable_update
                    BEFORE UPDATE ON {table} BEGIN SELECT RAISE(ABORT, '{table} is append-only'); END;
                    CREATE TRIGGER IF NOT EXISTS {table}_immutable_delete
                    BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, '{table} is append-only'); END;
                    """
                )
            connection.execute(
                "INSERT OR IGNORE INTO hybrid_publication_schema_metadata(schema_version, created_at) VALUES (?, ?)",
                (HYBRID_PUBLICATION_SCHEMA_VERSION, _now_text()),
            )
        os.chmod(self.path, 0o600)
        self._verify_schema()

    def _verify_schema(self) -> None:
        required = {
            "hybrid_publication_schema_metadata",
            "hybrid_trace_candidates",
            "hybrid_trace_cursor_events",
            "hybrid_trace_documents",
            "hybrid_trace_publication_audit_events",
            "hybrid_trace_publication_documents",
            "hybrid_trace_publications",
        }
        with self._lock, self._connect() as connection:
            tables = {row["name"] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            metadata = connection.execute(
                "SELECT schema_version FROM hybrid_publication_schema_metadata"
            ).fetchone()
        _require(
            required <= tables
            and metadata is not None
            and metadata["schema_version"] == HYBRID_PUBLICATION_SCHEMA_VERSION,
            "Armsoft hybrid publication schema is not supported",
        )

    @staticmethod
    def _candidate(connection: sqlite3.Connection, profile_id: str, candidate_id: str) -> tuple[sqlite3.Row, list[sqlite3.Row]]:
        row = connection.execute(
            "SELECT * FROM hybrid_trace_candidates WHERE profile_id=? AND candidate_id=?",
            (profile_id, candidate_id),
        ).fetchone()
        _require(row is not None, "Armsoft hybrid publication candidate is missing")
        latest = connection.execute(
            """
            SELECT candidate_id FROM hybrid_trace_candidates WHERE profile_id=? AND window_end=?
            ORDER BY created_at DESC, rowid DESC LIMIT 1
            """,
            (profile_id, row["window_end"]),
        ).fetchone()
        _require(latest["candidate_id"] == candidate_id, "Armsoft hybrid publication candidate was superseded")
        documents = connection.execute(
            """
            SELECT document_isn, document_type, disposition, payload_json, payload_sha256
            FROM hybrid_trace_documents WHERE candidate_id=? ORDER BY document_isn, document_type
            """,
            (candidate_id,),
        ).fetchall()
        hashes = []
        for item in documents:
            try:
                payload = json.loads(item["payload_json"])
            except (TypeError, json.JSONDecodeError) as exc:
                raise ContractError("Armsoft hybrid candidate document cannot be parsed") from exc
            _require(digest(payload) == item["payload_sha256"], "Armsoft hybrid candidate document integrity failed")
            hashes.append(item["payload_sha256"])
        _require(
            len(documents) == row["document_count"] and digest(tuple(hashes)) == row["documents_sha256"],
            "Armsoft hybrid candidate document set integrity failed",
        )
        return row, documents

    @staticmethod
    def _verified_publication(connection: sqlite3.Connection, publication_id: str) -> sqlite3.Row | None:
        row = connection.execute(
            "SELECT * FROM hybrid_trace_publications WHERE publication_id=?", (publication_id,)
        ).fetchone()
        if row is None:
            return None
        try:
            body = json.loads(row["activation_body_json"])
        except (TypeError, json.JSONDecodeError) as exc:
            raise ContractError("Armsoft hybrid publication activation body is invalid") from exc
        _require(digest(body) == row["activation_body_sha256"], "Armsoft hybrid publication body integrity failed")
        documents = connection.execute(
            "SELECT payload_json, payload_sha256 FROM hybrid_trace_publication_documents WHERE publication_id=? ORDER BY document_isn, document_type",
            (publication_id,),
        ).fetchall()
        hashes: list[str] = []
        for item in documents:
            payload = json.loads(item["payload_json"])
            _require(digest(payload) == item["payload_sha256"], "Armsoft published trace document integrity failed")
            hashes.append(item["payload_sha256"])
        cursor = connection.execute(
            "SELECT * FROM hybrid_trace_cursor_events WHERE publication_id=?", (publication_id,)
        ).fetchone()
        _require(
            len(documents) == row["document_count"]
            and digest(tuple(hashes)) == row["documents_sha256"]
            and cursor is not None
            and cursor["previous_cursor_date"] == row["previous_cursor_date"]
            and cursor["cursor_date"] == row["cursor_date"]
            and cursor["cursor_advanced"] == row["cursor_advanced"]
            and row["state"] == "published_trace_only"
            and row["financial_source"] == "authoritative_sql_mirror"
            and row["online_projection"] == "trace_only"
            and row["duplicate_financial_projection"] == 0
            and row["native_odoo_accounting_writes"] == 0
            and row["source_write_capability"] == 0,
            "Armsoft hybrid publication integrity failed",
        )
        return row

    def publish(
        self,
        activation: HybridPublicationActivation,
        *,
        actor: str = "hybrid-trace-publisher",
        published_at: dt.datetime | str | None = None,
    ) -> HybridPublicationReceipt:
        body = dict(activation.body)
        validate_hybrid_publication_body(body)
        normalized_actor = _safe_id(actor, field="hybrid publication actor")
        normalized_time = _now_text(published_at)
        publication_id = f"hybrid-publication-{digest({'candidate_id': body['candidate_id'], 'activation': activation.receipt_sha256})[:48]}"
        request_sha256 = digest(
            {
                "activation_receipt_sha256": activation.receipt_sha256,
                "actor": normalized_actor,
                "candidate_id": body["candidate_id"],
                "profile_id": body["profile_id"],
            }
        )
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            candidate, documents = self._candidate(connection, body["profile_id"], body["candidate_id"])
            _require(
                _candidate_binding(candidate) == {key: body[key] for key in _candidate_binding(candidate)},
                "Armsoft hybrid publication activation differs from the candidate",
            )
            existing = connection.execute(
                "SELECT publication_id FROM hybrid_trace_publications WHERE candidate_id=?",
                (body["candidate_id"],),
            ).fetchone()
            if existing is not None:
                row = self._verified_publication(connection, existing["publication_id"])
                _require(
                    row is not None and row["activation_receipt_sha256"] == activation.receipt_sha256,
                    "Armsoft hybrid candidate was already published under another activation",
                )
                connection.rollback()
                return HybridPublicationReceipt(
                    row["publication_id"],
                    row["profile_id"],
                    row["candidate_id"],
                    row["cursor_date"],
                    bool(row["cursor_advanced"]),
                    False,
                )
            previous = connection.execute(
                """
                SELECT publication_id, cursor_date FROM hybrid_trace_publications
                WHERE profile_id=? ORDER BY rowid DESC LIMIT 1
                """,
                (body["profile_id"],),
            ).fetchone()
            previous_cursor = previous["cursor_date"] if previous is not None else None
            cursor_date = max(previous_cursor, body["window_end"]) if previous_cursor is not None else body["window_end"]
            cursor_advanced = previous_cursor is None or cursor_date > previous_cursor
            same_window = connection.execute(
                """
                SELECT publication_id FROM hybrid_trace_publications
                WHERE profile_id=? AND window_end=? ORDER BY rowid DESC LIMIT 1
                """,
                (body["profile_id"], body["window_end"]),
            ).fetchone()
            activation_body_sha256 = digest(body)
            document_hashes = tuple(item["payload_sha256"] for item in documents)
            documents_sha256 = digest(document_hashes)
            connection.execute(
                """
                INSERT INTO hybrid_trace_publications(
                    publication_id, profile_id, candidate_id, candidate_projection_sha256,
                    activation_receipt_sha256, activation_body_json, activation_body_sha256,
                    window_start, window_end, previous_cursor_date, cursor_date, cursor_advanced,
                    supersedes_publication_id, state, financial_source, online_projection,
                    duplicate_financial_projection, native_odoo_accounting_writes,
                    source_write_capability, document_count, documents_sha256, published_at, actor
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'published_trace_only',
                          'authoritative_sql_mirror', 'trace_only', 0, 0, 0, ?, ?, ?, ?)
                """,
                (
                    publication_id,
                    body["profile_id"],
                    body["candidate_id"],
                    body["candidate_projection_sha256"],
                    activation.receipt_sha256,
                    canonical_json(body),
                    activation_body_sha256,
                    body["window_start"],
                    body["window_end"],
                    previous_cursor,
                    cursor_date,
                    int(cursor_advanced),
                    same_window["publication_id"] if same_window is not None else None,
                    len(documents),
                    documents_sha256,
                    normalized_time,
                    normalized_actor,
                ),
            )
            for item in documents:
                connection.execute(
                    """
                    INSERT INTO hybrid_trace_publication_documents(
                        publication_id, document_isn, document_type, disposition, payload_json, payload_sha256
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        publication_id,
                        item["document_isn"],
                        item["document_type"],
                        item["disposition"],
                        item["payload_json"],
                        item["payload_sha256"],
                    ),
                )
            connection.execute(
                """
                INSERT INTO hybrid_trace_cursor_events(
                    cursor_event_id, publication_id, profile_id, previous_cursor_date,
                    cursor_date, cursor_advanced, occurred_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    f"cursor-{publication_id}",
                    publication_id,
                    body["profile_id"],
                    previous_cursor,
                    cursor_date,
                    int(cursor_advanced),
                    normalized_time,
                ),
            )
            connection.execute(
                """
                INSERT INTO hybrid_trace_publication_audit_events(
                    event_id, occurred_at, profile_id, candidate_id, publication_id,
                    actor, action, outcome, request_sha256, result_sha256
                ) VALUES (?, ?, ?, ?, ?, ?, 'publish_trace', 'published_trace_only', ?, ?)
                """,
                (
                    f"event-{uuid.uuid4().hex}",
                    normalized_time,
                    body["profile_id"],
                    body["candidate_id"],
                    publication_id,
                    normalized_actor,
                    request_sha256,
                    activation_body_sha256,
                ),
            )
            connection.commit()
            row = self._verified_publication(connection, publication_id)
            _require(row is not None, "Armsoft hybrid publication disappeared")
        return HybridPublicationReceipt(
            publication_id,
            body["profile_id"],
            body["candidate_id"],
            cursor_date,
            cursor_advanced,
            True,
        )

    def status(self, profile_id: str) -> dict[str, Any]:
        normalized_profile = _safe_id(profile_id, field="hybrid publication profile_id")
        with self._lock, self._connect() as connection:
            count = connection.execute(
                "SELECT COUNT(*) AS c FROM hybrid_trace_publications WHERE profile_id=?", (normalized_profile,)
            ).fetchone()["c"]
            latest = connection.execute(
                """
                SELECT publication_id FROM hybrid_trace_publications WHERE profile_id=?
                ORDER BY rowid DESC LIMIT 1
                """,
                (normalized_profile,),
            ).fetchone()
            row = self._verified_publication(connection, latest["publication_id"]) if latest else None
        return {
            "profile_id": normalized_profile,
            "publication_count": int(count),
            "latest_publication": dict(row) if row is not None else None,
            "production_trace_cursor": row["cursor_date"] if row is not None else None,
            "financial_source": "authoritative_sql_mirror",
            "online_projection": "trace_only",
            "native_odoo_accounting_writes": False,
        }

    def trace_document(
        self,
        profile_id: str,
        *,
        document_isn: str,
        document_type: str | None = None,
    ) -> dict[str, Any] | None:
        normalized_profile = _safe_id(profile_id, field="hybrid publication profile_id")
        try:
            normalized_isn = str(uuid.UUID(document_isn)).upper()
        except ValueError as exc:
            raise ContractError("Armsoft hybrid publication document_isn must be a UUID") from exc
        if document_type is not None:
            _require(DOCUMENT_TYPE_RE.fullmatch(document_type) is not None, "Armsoft hybrid document type is invalid")
        with self._lock, self._connect() as connection:
            query = """
                SELECT d.payload_json, d.payload_sha256, p.*
                FROM hybrid_trace_publication_documents d
                JOIN hybrid_trace_publications p ON p.publication_id=d.publication_id
                WHERE p.profile_id=? AND d.document_isn=?
            """
            parameters: list[Any] = [normalized_profile, normalized_isn]
            if document_type is not None:
                query += " AND d.document_type=?"
                parameters.append(document_type)
            query += " ORDER BY p.rowid DESC LIMIT 1"
            row = connection.execute(query, parameters).fetchone()
            if row is None:
                return None
            self._verified_publication(connection, row["publication_id"])
            payload = json.loads(row["payload_json"])
        return {
            **payload,
            "publication_id": row["publication_id"],
            "candidate_id": row["candidate_id"],
            "published_at": row["published_at"],
            "cursor_date": row["cursor_date"],
            "production_publication_eligible": True,
            "financial_source": "authoritative_sql_mirror",
            "online_projection": "trace_only",
        }


__all__ = [
    "GATE_ATTESTATIONS",
    "GATE_FILES",
    "HybridPublicationActivation",
    "HybridPublicationEvidencePaths",
    "HybridPublicationReceipt",
    "HybridTracePublicationContract",
    "HybridTracePublicationRepository",
    "generate_hybrid_publication_keypair",
    "issue_hybrid_publication_activation",
    "load_hybrid_publication_activation",
    "prepare_hybrid_publication_body",
    "validate_hybrid_publication_body",
    "validate_hybrid_publication_evidence",
    "write_hybrid_publication_activation",
]
