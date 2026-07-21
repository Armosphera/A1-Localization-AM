"""Signed, evidence-bound activation for read-only bank synchronization."""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .contract import BankApiContract
from .errors import BankActivationError, BankContractError, BankOnboardingError, BankSyncError
from .onboarding import RuntimeOnboardingProfile, canonical_json, load_onboarding_receipt, load_runtime_profile
from .repository import BankSyncRepository

PROVIDER = "ameriabank_business_api"
MAX_EVIDENCE_BYTES = 4 * 1024 * 1024
MAX_RECEIPT_BYTES = 256 * 1024
MAX_EVIDENCE_VALIDITY = dt.timedelta(days=366)
MAX_ACTIVATION_VALIDITY = dt.timedelta(days=31)
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
SAFE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
VERSION_RE = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?\Z")
REVISION_RE = re.compile(r"[0-9a-f]{40}\Z")

GATE_ATTESTATIONS: dict[str, frozenset[str]] = {
    "AMERIABANK_CONTRACT_AND_ENTITLEMENT": frozenset(
        {
            "exact_api_schema_confirmed",
            "exact_api_version_confirmed",
            "exact_product_entitlement_confirmed",
            "private_link_assigned",
            "read_only_scope_confirmed",
        }
    ),
    "AMERIABANK_READ_ONLY_CONFIRMATION": frozenset(
        {
            "account_reads_permitted",
            "get_only",
            "payment_writes_absent",
            "transaction_reads_permitted",
            "transfer_writes_absent",
        }
    ),
    "A1_BANK_PRODUCTION_H5": frozenset(
        {
            "access_approved",
            "no_model_training",
            "no_payment_initiation",
            "purpose_limited",
            "retention_approved",
        }
    ),
    "A1_BANK_SECRET_STORE": frozenset(
        {
            "no_cli_secret",
            "no_log_secret",
            "owner_only",
            "revocation_defined",
            "rotation_defined",
        }
    ),
    "AMERIABANK_NETWORK_ALLOWLIST": frozenset(
        {
            "egress_ip_allowlisted",
            "https_only",
            "inherited_proxy_disabled",
            "private_link_or_approved_origin",
            "redirects_disabled",
        }
    ),
    "AMERIABANK_SANDBOX_TIE_OUT": frozenset(
        {
            "account_count_reconciled",
            "debit_credit_reconciled",
            "opening_closing_reconciled",
            "transaction_count_reconciled",
            "write_operations_absent",
        }
    ),
    "A1_BANK_CUSTOMER_RECONCILIATION": frozenset(
        {
            "account_count_reconciled",
            "debit_credit_reconciled",
            "opening_closing_reconciled",
            "quarantine_path_proven",
            "source_to_a1_tie_out",
            "transaction_count_reconciled",
        }
    ),
    "A1_BANK_LINUX_AMD64": frozenset(
        {
            "cleanup_passed",
            "exact_launcher",
            "native_linux",
            "network_enabled",
            "read_only_calls_passed",
            "secrets_not_emitted",
            "writes_absent",
        }
    ),
    "A1_BANK_LINUX_ARM64": frozenset(
        {
            "cleanup_passed",
            "exact_launcher",
            "native_linux",
            "network_enabled",
            "read_only_calls_passed",
            "secrets_not_emitted",
            "writes_absent",
        }
    ),
    "A1_BANK_OWNER_ACTIVATION": frozenset(
        {
            "activation_approved",
            "incident_runbook_approved",
            "rollback_approved",
            "scheduler_approved",
        }
    ),
}

EVIDENCE_FILES = {
    "bank_contract_entitlement_sha256": (
        "bank-contract-entitlement.json",
        "AMERIABANK_CONTRACT_AND_ENTITLEMENT",
    ),
    "read_only_confirmation_sha256": (
        "read-only-confirmation.json",
        "AMERIABANK_READ_ONLY_CONFIRMATION",
    ),
    "production_h5_sha256": ("production-h5.json", "A1_BANK_PRODUCTION_H5"),
    "secret_store_sha256": ("secret-store.json", "A1_BANK_SECRET_STORE"),
    "network_allowlist_sha256": (
        "network-allowlist.json",
        "AMERIABANK_NETWORK_ALLOWLIST",
    ),
    "sandbox_tie_out_sha256": ("sandbox-tie-out.json", "AMERIABANK_SANDBOX_TIE_OUT"),
    "customer_reconciliation_sha256": (
        "customer-reconciliation.json",
        "A1_BANK_CUSTOMER_RECONCILIATION",
    ),
    "linux_amd64_sha256": ("linux-amd64.json", "A1_BANK_LINUX_AMD64"),
    "linux_arm64_sha256": ("linux-arm64.json", "A1_BANK_LINUX_ARM64"),
    "owner_activation_sha256": ("owner-activation.json", "A1_BANK_OWNER_ACTIVATION"),
}

GATE_KEYS = frozenset(
    {
        "attestations",
        "customer_profile_id",
        "expires_at",
        "gate",
        "issued_at",
        "profile_binding_sha256",
        "provider",
        "schema_version",
        "source_evidence_sha256",
        "status",
    }
)
RELEASE_KEYS = frozenset({"source_manifest_sha256", "source_revision", "tuple_sha256", "version"})
CONNECTOR_KEYS = frozenset({"linux_lock_sha256", "name", "tree_sha256", "version"})
BASELINE_KEYS = frozenset(
    {
        "account_count",
        "cursor_after",
        "manifest_sha256",
        "projection_sha256",
        "reconciliation_sha256",
        "run_id",
        "snapshot_sha256",
        "transaction_count",
    }
)
BODY_KEYS = frozenset(
    {
        "api_schema_sha256",
        "approval_scope",
        "baseline",
        "connector",
        "credential_values_embedded",
        "evidence",
        "exact_api_version",
        "expires_at",
        "issued_at",
        "native_odoo_accounting_writes",
        "production_enabled",
        "profile_binding_sha256",
        "provider",
        "release",
        "sandbox_contract_sha256",
        "scheduler_enabled",
        "schema_version",
        "source_write_capability",
        "status",
    }
)


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise BankActivationError("bank activation JSON contains a duplicate object key")
        result[key] = value
    return result


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise BankActivationError(message)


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
        raise BankActivationError(f"{field} must be canonical UTC") from exc
    _require(parsed.tzinfo is not None and parsed.utcoffset() is not None, f"{field} lacks a timezone")
    normalized = parsed.astimezone(dt.timezone.utc).replace(microsecond=0)
    _require(value == normalized.isoformat().replace("+00:00", "Z"), f"{field} must be canonical UTC")
    return normalized


def _read_owner_file(path: Path, *, label: str, maximum: int = MAX_EVIDENCE_BYTES) -> bytes:
    expanded = Path(path).expanduser()
    _require(expanded.is_absolute(), f"{label} path must be absolute")
    candidate = Path(os.path.abspath(str(expanded)))
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(candidate, flags)
    except OSError as exc:
        raise BankActivationError(f"{label} cannot be opened") from exc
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
        raise BankActivationError(f"{label} parent cannot be inspected") from exc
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
        raise BankActivationError(f"{label} cannot be written") from exc
    return candidate


def _canonical_owner_json(path: Path, *, label: str) -> tuple[bytes, dict[str, Any]]:
    raw = _read_owner_file(path, label=label)
    try:
        payload = json.loads(raw, object_pairs_hook=_strict_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise BankActivationError(f"{label} is not valid UTF-8 JSON") from exc
    _require(isinstance(payload, dict), f"{label} must contain a JSON object")
    _require(raw == (canonical_json(payload) + "\n").encode("utf-8"), f"{label} is not canonical JSON")
    return raw, payload


@dataclass(frozen=True)
class ReleaseBinding:
    tuple_sha256: str
    version: str
    source_manifest_sha256: str
    source_revision: str

    def value(self) -> dict[str, str]:
        return {
            "source_manifest_sha256": self.source_manifest_sha256,
            "source_revision": self.source_revision,
            "tuple_sha256": self.tuple_sha256,
            "version": self.version,
        }


@dataclass(frozen=True)
class ConnectorBinding:
    version: str
    tree_sha256: str
    linux_lock_sha256: str
    name: str = "a1_bank_readonly"

    def value(self) -> dict[str, str]:
        return {
            "linux_lock_sha256": self.linux_lock_sha256,
            "name": self.name,
            "tree_sha256": self.tree_sha256,
            "version": self.version,
        }


@dataclass(frozen=True)
class ActivationEvidencePaths:
    root: Path
    onboarding: Path
    contract: Path
    gates: dict[str, Path]

    @classmethod
    def from_directory(cls, root: Path) -> ActivationEvidencePaths:
        supplied = Path(root).expanduser()
        _require(supplied.is_absolute(), "bank activation evidence directory must be absolute")
        candidate = Path(os.path.abspath(str(supplied)))
        try:
            info = os.lstat(candidate)
        except OSError as exc:
            raise BankActivationError("bank activation evidence directory cannot be inspected") from exc
        _require(
            stat.S_ISDIR(info.st_mode)
            and not stat.S_ISLNK(info.st_mode)
            and info.st_uid == os.getuid()
            and stat.S_IMODE(info.st_mode) == 0o700,
            "bank activation evidence directory must be owner-only mode 0700",
        )
        gates = {field: candidate / filename for field, (filename, _gate) in EVIDENCE_FILES.items()}
        return cls(
            root=candidate,
            onboarding=candidate / "sandbox-onboarding.json",
            contract=candidate / "sandbox-contract.json",
            gates=gates,
        )


@dataclass(frozen=True)
class ValidatedActivationEvidence:
    profile: RuntimeOnboardingProfile
    contract: BankApiContract
    digests: dict[str, str]
    valid_until: dt.datetime


@dataclass(frozen=True)
class BankActivationReceipt:
    receipt_sha256: str
    profile_binding_sha256: str
    release_tuple_sha256: str
    baseline_snapshot_sha256: str
    expires_at: str
    status: str = "APPROVED_FOR_READ_ONLY_PRODUCTION_SYNC"
    provider: str = PROVIDER
    production_enabled: bool = True
    scheduler_enabled: bool = True
    credential_values_embedded: bool = False

    def value_free_summary(self) -> dict[str, Any]:
        return {
            "baseline_snapshot_sha256": self.baseline_snapshot_sha256,
            "credential_values_embedded": self.credential_values_embedded,
            "expires_at": self.expires_at,
            "production_enabled": self.production_enabled,
            "profile_binding_sha256": self.profile_binding_sha256,
            "provider": self.provider,
            "receipt_sha256": self.receipt_sha256,
            "release_tuple_sha256": self.release_tuple_sha256,
            "scheduler_enabled": self.scheduler_enabled,
            "status": self.status,
        }


def _validate_gate(
    path: Path,
    *,
    gate: str,
    profile: RuntimeOnboardingProfile,
    now: dt.datetime,
) -> tuple[str, dt.datetime, str]:
    raw, payload = _canonical_owner_json(path, label=f"bank activation gate {gate}")
    _require(set(payload) == GATE_KEYS, f"bank activation gate {gate} has an invalid shape")
    _require(
        payload["schema_version"] == 1
        and payload["gate"] == gate
        and payload["status"] == "APPROVED"
        and payload["provider"] == PROVIDER
        and payload["customer_profile_id"] == profile.customer_profile_id
        and payload["profile_binding_sha256"] == profile.profile_binding_sha256,
        f"bank activation gate {gate} identity differs",
    )
    _sha256(payload["profile_binding_sha256"], field=f"{gate}.profile_binding_sha256")
    _sha256(payload["source_evidence_sha256"], field=f"{gate}.source_evidence_sha256")
    attestations = payload["attestations"]
    expected = GATE_ATTESTATIONS[gate]
    _require(
        isinstance(attestations, dict)
        and set(attestations) == expected
        and all(value is True for value in attestations.values()),
        f"bank activation gate {gate} has incomplete attestations",
    )
    issued = _timestamp(payload["issued_at"], field=f"{gate}.issued_at")
    expires = _timestamp(payload["expires_at"], field=f"{gate}.expires_at")
    _require(
        issued <= now < expires <= issued + MAX_EVIDENCE_VALIDITY,
        f"bank activation gate {gate} is outside its validity window",
    )
    return hashlib.sha256(raw).hexdigest(), expires, payload["source_evidence_sha256"]


def validate_activation_evidence(
    evidence: ActivationEvidencePaths,
    *,
    now: dt.datetime,
) -> ValidatedActivationEvidence:
    _require(now.tzinfo is not None and now.utcoffset() is not None, "bank activation time lacks a timezone")
    current = now.astimezone(dt.timezone.utc).replace(microsecond=0)
    try:
        onboarding = load_onboarding_receipt(evidence.onboarding, now=current)
        profile = load_runtime_profile(evidence.onboarding, now=current)
        contract = BankApiContract.load(evidence.contract, profile=profile)
    except (BankOnboardingError, BankContractError) as exc:
        raise BankActivationError(str(exc)) from exc
    digests = {
        "sandbox_onboarding_sha256": onboarding.receipt_sha256,
        "sandbox_contract_sha256": contract.digest,
    }
    expiries = [_timestamp(onboarding.expires_at, field="sandbox_onboarding.expires_at")]
    source_evidence_hashes: set[str] = set()
    for field, path in evidence.gates.items():
        _filename, gate = EVIDENCE_FILES[field]
        gate_digest, gate_expiry, source_hash = _validate_gate(path, gate=gate, profile=profile, now=current)
        _require(source_hash not in source_evidence_hashes, "bank activation gates reuse source evidence")
        source_evidence_hashes.add(source_hash)
        digests[field] = gate_digest
        expiries.append(gate_expiry)
    _require(len(set(digests.values())) == len(digests), "bank activation evidence files must be distinct")
    return ValidatedActivationEvidence(
        profile=profile,
        contract=contract,
        digests=digests,
        valid_until=min(expiries),
    )


def _baseline(repository: BankSyncRepository, *, profile_binding_sha256: str) -> dict[str, Any]:
    try:
        summary = repository.summary(profile_binding_sha256=profile_binding_sha256)
    except BankSyncError as exc:
        raise BankActivationError(str(exc)) from exc
    last = summary.get("last_run")
    _require(
        isinstance(last, dict)
        and last.get("status") == "complete"
        and isinstance(last.get("projection_sha256"), str)
        and isinstance(last.get("reconciliation_sha256"), str)
        and isinstance(last.get("manifest_sha256"), str)
        and isinstance(last.get("cursor_after"), str),
        "bank activation requires the latest run to be complete, reconciled, and projected",
    )
    for field in ("manifest_sha256", "projection_sha256", "reconciliation_sha256"):
        _sha256(last[field], field=f"baseline.{field}")
    run_id = _safe_id(last.get("run_id"), field="baseline.run_id")
    try:
        snapshot = repository.projection_snapshot(run_id=run_id)
    except BankSyncError as exc:
        raise BankActivationError(str(exc)) from exc
    run = snapshot.get("run", {})
    _require(
        run.get("profile_binding_sha256") == profile_binding_sha256
        and run.get("reconciliation_sha256") == last["reconciliation_sha256"]
        and run.get("raw_manifest_sha256") == last["manifest_sha256"]
        and run.get("run_status") == "complete",
        "bank activation baseline identity differs from the normalized projection",
    )
    account_count = summary.get("account_count")
    transaction_count = summary.get("transaction_count")
    _require(
        isinstance(account_count, int)
        and not isinstance(account_count, bool)
        and account_count > 0
        and isinstance(transaction_count, int)
        and not isinstance(transaction_count, bool)
        and transaction_count >= 0,
        "bank activation baseline counts are invalid",
    )
    return {
        "account_count": account_count,
        "cursor_after": last["cursor_after"],
        "manifest_sha256": last["manifest_sha256"],
        "projection_sha256": last["projection_sha256"],
        "reconciliation_sha256": last["reconciliation_sha256"],
        "run_id": run_id,
        "snapshot_sha256": hashlib.sha256(canonical_json(snapshot).encode("utf-8")).hexdigest(),
        "transaction_count": transaction_count,
    }


def _validate_release(value: Any) -> dict[str, str]:
    _require(isinstance(value, dict) and set(value) == RELEASE_KEYS, "bank activation release binding is invalid")
    for field in ("source_manifest_sha256", "tuple_sha256"):
        _sha256(value[field], field=f"release.{field}")
    _require(isinstance(value["version"], str) and VERSION_RE.fullmatch(value["version"]), "release.version is invalid")
    _require(
        isinstance(value["source_revision"], str) and REVISION_RE.fullmatch(value["source_revision"]),
        "release.source_revision is invalid",
    )
    return value


def _validate_connector(value: Any) -> dict[str, str]:
    _require(
        isinstance(value, dict) and set(value) == CONNECTOR_KEYS and value["name"] == "a1_bank_readonly",
        "bank activation connector binding is invalid",
    )
    _require(
        isinstance(value["version"], str) and VERSION_RE.fullmatch(value["version"]), "connector.version is invalid"
    )
    _sha256(value["tree_sha256"], field="connector.tree_sha256")
    _sha256(value["linux_lock_sha256"], field="connector.linux_lock_sha256")
    return value


def validate_activation_body(body: Any, *, now: dt.datetime | None = None) -> None:
    _require(isinstance(body, dict) and set(body) == BODY_KEYS, "bank activation body shape is invalid")
    _require(
        body["schema_version"] == 1
        and body["status"] == "APPROVED_FOR_READ_ONLY_PRODUCTION_SYNC"
        and body["approval_scope"] == "ameriabank_accounts_and_transactions_get_only"
        and body["provider"] == PROVIDER
        and body["production_enabled"] is True
        and body["scheduler_enabled"] is True
        and body["credential_values_embedded"] is False
        and body["source_write_capability"] is False
        and body["native_odoo_accounting_writes"] is False,
        "bank activation safety boundary is invalid",
    )
    _sha256(body["profile_binding_sha256"], field="profile_binding_sha256")
    _sha256(body["api_schema_sha256"], field="api_schema_sha256")
    _sha256(body["sandbox_contract_sha256"], field="sandbox_contract_sha256")
    _safe_id(body["exact_api_version"], field="exact_api_version")
    _validate_release(body["release"])
    _validate_connector(body["connector"])
    evidence_keys = frozenset({"sandbox_onboarding_sha256", "sandbox_contract_sha256", *EVIDENCE_FILES})
    _require(
        isinstance(body["evidence"], dict)
        and set(body["evidence"]) == evidence_keys
        and all(isinstance(value, str) and SHA256_RE.fullmatch(value) for value in body["evidence"].values())
        and len(set(body["evidence"].values())) == len(body["evidence"]),
        "bank activation evidence binding is invalid",
    )
    baseline = body["baseline"]
    _require(isinstance(baseline, dict) and set(baseline) == BASELINE_KEYS, "bank activation baseline is invalid")
    _safe_id(baseline["run_id"], field="baseline.run_id")
    _safe_id(baseline["cursor_after"], field="baseline.cursor_after")
    for field in ("manifest_sha256", "projection_sha256", "reconciliation_sha256", "snapshot_sha256"):
        _sha256(baseline[field], field=f"baseline.{field}")
    _require(
        isinstance(baseline["account_count"], int)
        and not isinstance(baseline["account_count"], bool)
        and baseline["account_count"] > 0
        and isinstance(baseline["transaction_count"], int)
        and not isinstance(baseline["transaction_count"], bool)
        and baseline["transaction_count"] >= 0,
        "bank activation baseline counts are invalid",
    )
    issued = _timestamp(body["issued_at"], field="issued_at")
    expires = _timestamp(body["expires_at"], field="expires_at")
    current_value = now or dt.datetime.now(dt.timezone.utc)
    _require(
        current_value.tzinfo is not None and current_value.utcoffset() is not None,
        "bank activation time lacks a timezone",
    )
    current = current_value.astimezone(dt.timezone.utc)
    _require(
        issued <= current < expires <= issued + MAX_ACTIVATION_VALIDITY,
        "bank activation receipt is outside its validity window",
    )


def prepare_activation_body(
    *,
    evidence: ActivationEvidencePaths,
    repository: BankSyncRepository,
    release: ReleaseBinding,
    connector: ConnectorBinding,
    issued_at: dt.datetime,
    expires_at: dt.datetime,
) -> dict[str, Any]:
    _require(issued_at.tzinfo is not None and issued_at.utcoffset() is not None, "issued_at lacks a timezone")
    _require(expires_at.tzinfo is not None and expires_at.utcoffset() is not None, "expires_at lacks a timezone")
    issued = issued_at.astimezone(dt.timezone.utc).replace(microsecond=0)
    expires = expires_at.astimezone(dt.timezone.utc).replace(microsecond=0)
    validated = validate_activation_evidence(evidence, now=issued)
    _require(expires <= validated.valid_until, "bank activation outlives required evidence")
    body = {
        "api_schema_sha256": validated.profile.api_schema_sha256,
        "approval_scope": "ameriabank_accounts_and_transactions_get_only",
        "baseline": _baseline(repository, profile_binding_sha256=validated.profile.profile_binding_sha256),
        "connector": connector.value(),
        "credential_values_embedded": False,
        "evidence": validated.digests,
        "exact_api_version": validated.profile.exact_api_version,
        "expires_at": expires.isoformat().replace("+00:00", "Z"),
        "issued_at": issued.isoformat().replace("+00:00", "Z"),
        "native_odoo_accounting_writes": False,
        "production_enabled": True,
        "profile_binding_sha256": validated.profile.profile_binding_sha256,
        "provider": PROVIDER,
        "release": release.value(),
        "sandbox_contract_sha256": validated.contract.digest,
        "scheduler_enabled": True,
        "schema_version": 1,
        "source_write_capability": False,
        "status": "APPROVED_FOR_READ_ONLY_PRODUCTION_SYNC",
    }
    validate_activation_body(body, now=issued)
    return body


def generate_activation_keypair(private_path: Path, public_path: Path) -> tuple[Path, Path]:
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
    private_result = _write_new_owner_file(private_path, private_payload, label="bank activation private key")
    try:
        public_result = _write_new_owner_file(public_path, public_payload, label="bank activation public key")
    except Exception:
        private_result.unlink(missing_ok=True)
        raise
    return private_result, public_result


def issue_activation_receipt(body: dict[str, Any], *, private_key_path: Path) -> dict[str, Any]:
    issued = _timestamp(body.get("issued_at"), field="issued_at")
    validate_activation_body(body, now=issued)
    private_payload = _read_owner_file(private_key_path, label="bank activation private key", maximum=16 * 1024)
    try:
        private = serialization.load_pem_private_key(private_payload, password=None)
    except (TypeError, ValueError) as exc:
        raise BankActivationError("bank activation private key is invalid") from exc
    _require(isinstance(private, Ed25519PrivateKey), "bank activation key must be Ed25519")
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


def write_activation_receipt(path: Path, receipt: dict[str, Any]) -> Path:
    return _write_new_owner_file(
        path,
        (canonical_json(receipt) + "\n").encode("utf-8"),
        label="bank activation receipt",
    )


def load_activation_receipt(
    path: Path,
    *,
    public_key_path: Path,
    evidence: ActivationEvidencePaths,
    repository: BankSyncRepository,
    release: ReleaseBinding,
    connector: ConnectorBinding,
    now: dt.datetime | None = None,
) -> BankActivationReceipt:
    raw, receipt = _canonical_owner_json(path, label="bank activation receipt")
    _require(set(receipt) == {"body", "signature"}, "bank activation receipt shape is invalid")
    body = receipt["body"]
    signature = receipt["signature"]
    _require(
        isinstance(signature, dict)
        and set(signature) == {"algorithm", "public_key_sha256", "value"}
        and signature["algorithm"] == "Ed25519",
        "bank activation signature shape is invalid",
    )
    validate_activation_body(body, now=now)
    public_payload = _read_owner_file(public_key_path, label="bank activation public key", maximum=16 * 1024)
    try:
        public = serialization.load_pem_public_key(public_payload)
    except (TypeError, ValueError) as exc:
        raise BankActivationError("bank activation public key is invalid") from exc
    _require(isinstance(public, Ed25519PublicKey), "bank activation public key must be Ed25519")
    public_raw = public.public_bytes(encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw)
    _require(
        signature["public_key_sha256"] == hashlib.sha256(public_raw).hexdigest(),
        "bank activation receipt is bound to another public key",
    )
    try:
        public.verify(base64.b64decode(signature["value"], validate=True), canonical_json(body).encode("utf-8"))
    except (TypeError, ValueError, InvalidSignature) as exc:
        raise BankActivationError("bank activation signature is invalid") from exc
    current_value = now or dt.datetime.now(dt.timezone.utc)
    validated = validate_activation_evidence(evidence, now=current_value)
    _require(body["evidence"] == validated.digests, "bank activation evidence changed after approval")
    _require(body["release"] == release.value(), "bank activation release binding changed")
    _require(body["connector"] == connector.value(), "bank activation connector binding changed")
    _require(
        body["profile_binding_sha256"] == validated.profile.profile_binding_sha256
        and body["api_schema_sha256"] == validated.profile.api_schema_sha256
        and body["exact_api_version"] == validated.profile.exact_api_version
        and body["sandbox_contract_sha256"] == validated.contract.digest,
        "bank activation API identity changed",
    )
    current_baseline = _baseline(repository, profile_binding_sha256=validated.profile.profile_binding_sha256)
    _require(body["baseline"] == current_baseline, "bank activation reconciliation baseline changed")
    return BankActivationReceipt(
        receipt_sha256=hashlib.sha256(raw).hexdigest(),
        profile_binding_sha256=body["profile_binding_sha256"],
        release_tuple_sha256=body["release"]["tuple_sha256"],
        baseline_snapshot_sha256=body["baseline"]["snapshot_sha256"],
        expires_at=body["expires_at"],
    )


__all__ = [
    "ActivationEvidencePaths",
    "BankActivationReceipt",
    "ConnectorBinding",
    "ReleaseBinding",
    "generate_activation_keypair",
    "issue_activation_receipt",
    "load_activation_receipt",
    "prepare_activation_body",
    "validate_activation_body",
    "validate_activation_evidence",
    "write_activation_receipt",
]
