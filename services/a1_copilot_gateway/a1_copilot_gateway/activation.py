"""Signed customer, corpus, and provider activation for production Copilot use."""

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

from .canonical import canonical_json, digest, strict_object
from .errors import ContractError

SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
SAFE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
VERSION_RE = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?\Z")
REVISION_RE = re.compile(r"[0-9a-f]{40}\Z")
MAX_TRUSTED_BYTES = 4 * 1024 * 1024
MAX_ARTIFACT_BYTES = 8 * 1024 * 1024 * 1024
MAX_RECEIPT_BYTES = 256 * 1024
MAX_EVIDENCE_VALIDITY = dt.timedelta(days=366)
MAX_ACTIVATION_VALIDITY = dt.timedelta(days=31)
RETRIEVAL_MODES = frozenset({"lexical", "semantic_ate2"})
CHANNELS = frozenset({"odoo", "telegram", "whatsapp"})

EVIDENCE_GATES: dict[str, tuple[str, str, frozenset[str]]] = {
    "armenian_h2": (
        "armenian-h2.json",
        "COPILOT_ARMENIAN_H2",
        frozenset({"critical_armenian_strings_reviewed", "review_packet_exact"}),
    ),
    "commercial_corpus_rights": (
        "commercial-corpus-rights.json",
        "COPILOT_COMMERCIAL_CORPUS_RIGHTS",
        frozenset({"commercial_use_permitted", "redistribution_boundary_recorded", "source_terms_current"}),
    ),
    "customer_policy": (
        "customer-identity-retention.json",
        "COPILOT_CUSTOMER_IDENTITY_RETENTION",
        frozenset(
            {
                "allowed_companies_users_roles_bound",
                "customer_identity_bound",
                "external_channels_separately_gated",
                "retention_deletion_policy_approved",
            }
        ),
    ),
    "expert_review": (
        "expert-accounting-tax-review.json",
        "COPILOT_EXPERT_ACCOUNTING_TAX_REVIEW",
        frozenset({"accounting_tax_labels_reviewed", "high_impact_answers_reviewed"}),
    ),
    "legal_answer_evaluation": (
        "legal-answer-evaluation.json",
        "COPILOT_LEGAL_ANSWER_EVALUATION",
        frozenset(
            {
                "citation_and_refusal_thresholds_passed",
                "production_case_set_passed",
                "results_bound_to_corpus",
            }
        ),
    ),
    "native_linux_site": (
        "native-linux-site.json",
        "COPILOT_NATIVE_LINUX_SITE",
        frozenset({"actual_customer_site", "native_architecture", "runtime_controls_passed"}),
    ),
    "owner_activation": (
        "owner-activation.json",
        "COPILOT_OWNER_ACTIVATION",
        frozenset({"go_live_window_approved", "receipt_expiry_accepted", "rollback_runbook_accepted"}),
    ),
    "production_corpus_review": (
        "production-corpus-review.json",
        "COPILOT_PRODUCTION_CORPUS_REVIEW",
        frozenset(
            {
                "official_source_precedence_verified",
                "production_manifest_reviewed",
                "temporal_conflict_refusal_verified",
            }
        ),
    ),
    "provider_tuple": (
        "provider-tuple.json",
        "COPILOT_PROVIDER_TUPLE",
        frozenset(
            {
                "exact_provider_route_bound",
                "no_silent_provider_substitution",
                "ranker_only_boundary_confirmed",
            }
        ),
    ),
}

ROOT_KEYS = frozenset({"body", "public_key_sha256", "signature_algorithm", "signature_base64"})
BODY_KEYS = frozenset(
    {
        "schema_version",
        "status",
        "customer_profile_id",
        "retrieval_mode",
        "runtime_identity_sha256",
        "customer_policy_sha256",
        "release",
        "corpus",
        "provider",
        "evidence",
        "issued_at",
        "expires_at",
    }
)
RELEASE_KEYS = frozenset({"source_manifest_sha256", "source_revision", "tuple_sha256", "version"})
CORPUS_KEYS = frozenset(
    {
        "corpus_sha256",
        "index_sha256",
        "manifest_sha256",
        "production_approved",
        "source_policy_content_sha256",
        "source_policy_file_sha256",
    }
)
LEXICAL_PROVIDER_KEYS = frozenset({"kind", "production_evaluation_sha256", "provider_tuple_sha256"})
SEMANTIC_PROVIDER_KEYS = frozenset(
    {
        "kind",
        "model_id",
        "model_revision",
        "model_lock_sha256",
        "model_snapshot_tree_sha256",
        "semantic_index_sha256",
        "native_platform",
        "native_runtime_evidence_sha256",
        "production_evaluation_sha256",
        "provider_tuple_sha256",
    }
)
CUSTOMER_POLICY_KEYS = frozenset(
    {
        "schema_version",
        "status",
        "policy_id",
        "customer_profile_id",
        "allowed_company_ids",
        "allowed_user_ids",
        "owner_user_ids",
        "peer_uids",
        "enabled_channels",
        "content_retention_days",
        "audit_digest_retention_days",
        "personal_data_training_allowed",
        "external_channel_activation_required",
        "issued_at",
        "expires_at",
    }
)
GATE_KEYS = frozenset(
    {
        "schema_version",
        "gate",
        "status",
        "customer_profile_id",
        "retrieval_mode",
        "corpus_sha256",
        "release_tuple_sha256",
        "source_evidence_sha256",
        "attestations",
        "issued_at",
        "expires_at",
    }
)


class ActivationError(ContractError):
    """Production activation is absent, stale, malformed, or out of scope."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ActivationError(message)


def _sha256(value: Any, *, field: str) -> str:
    _require(isinstance(value, str) and SHA256_RE.fullmatch(value) is not None, f"{field} is invalid")
    _require(value != "0" * 64, f"{field} must be populated")
    return value


def _safe_id(value: Any, *, field: str) -> str:
    _require(isinstance(value, str) and SAFE_ID_RE.fullmatch(value) is not None, f"{field} is invalid")
    return value


def _timestamp(value: Any, *, field: str) -> dt.datetime:
    _require(isinstance(value, str), f"{field} is invalid")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ActivationError(f"{field} is invalid") from exc
    _require(parsed.tzinfo is not None and parsed.utcoffset() is not None, f"{field} lacks a timezone")
    normalized = parsed.astimezone(dt.timezone.utc).replace(microsecond=0)
    _require(value == normalized.isoformat().replace("+00:00", "Z"), f"{field} is not canonical UTC")
    return normalized


def _exact(value: Any, expected: frozenset[str], *, label: str) -> dict[str, Any]:
    _require(isinstance(value, dict) and set(value) == expected, f"{label} fields differ")
    return value


def _read_file(
    path: Path,
    *,
    label: str,
    maximum: int = MAX_TRUSTED_BYTES,
    owner_only: bool = False,
    confidential: bool = False,
) -> bytes:
    candidate = Path(path).expanduser()
    _require(candidate.is_absolute() and not candidate.is_symlink(), f"{label} path is unsafe")
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags)
    except OSError as exc:
        raise ActivationError(f"{label} is unavailable") from exc
    try:
        before = os.fstat(descriptor)
        mode = stat.S_IMODE(before.st_mode)
        allowed_owner = before.st_uid == os.geteuid() if owner_only else before.st_uid in {0, os.geteuid()}
        allowed_mode = mode == 0o600 if owner_only else mode & (0o027 if confidential else 0o022) == 0
        _require(
            stat.S_ISREG(before.st_mode)
            and allowed_owner
            and allowed_mode
            and 0 < before.st_size <= maximum,
            f"{label} ownership, permissions, or size are unsafe",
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
            and (before.st_dev, before.st_ino, before.st_mode, before.st_size, before.st_mtime_ns)
            == (after.st_dev, after.st_ino, after.st_mode, after.st_size, after.st_mtime_ns),
            f"{label} changed while it was read",
        )
        return payload
    finally:
        os.close(descriptor)


def _json_bytes(payload: bytes, *, label: str, canonical: bool = True) -> dict[str, Any]:
    try:
        value = json.loads(payload.decode("utf-8"), object_pairs_hook=strict_object)
    except (UnicodeError, ValueError, json.JSONDecodeError) as exc:
        raise ActivationError(f"{label} is not valid strict JSON") from exc
    _require(isinstance(value, dict), f"{label} must be a JSON object")
    if canonical:
        _require(payload == canonical_json(value), f"{label} is not canonical JSON")
    return value


def _json_file(
    path: Path,
    *,
    label: str,
    maximum: int = MAX_TRUSTED_BYTES,
    owner_only: bool = False,
    confidential: bool = False,
    canonical: bool = True,
) -> tuple[dict[str, Any], bytes]:
    raw = _read_file(
        path,
        label=label,
        maximum=maximum,
        owner_only=owner_only,
        confidential=confidential,
    )
    return _json_bytes(raw, label=label, canonical=canonical), raw


def trusted_file_sha256(
    path: Path,
    *,
    label: str,
    maximum: int = MAX_ARTIFACT_BYTES,
    owner_only: bool = False,
    confidential: bool = False,
) -> str:
    candidate = Path(path).expanduser()
    _require(candidate.is_absolute() and not candidate.is_symlink(), f"{label} path is unsafe")
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags)
    except OSError as exc:
        raise ActivationError(f"{label} is unavailable") from exc
    try:
        before = os.fstat(descriptor)
        mode = stat.S_IMODE(before.st_mode)
        allowed_owner = before.st_uid == os.geteuid() if owner_only else before.st_uid in {0, os.geteuid()}
        allowed_mode = mode == 0o600 if owner_only else mode & (0o027 if confidential else 0o022) == 0
        _require(
            stat.S_ISREG(before.st_mode)
            and allowed_owner
            and allowed_mode
            and 0 < before.st_size <= maximum,
            f"{label} ownership, permissions, or size are unsafe",
        )
        hasher = hashlib.sha256()
        observed = 0
        while observed <= maximum:
            chunk = os.read(descriptor, min(1024 * 1024, maximum + 1 - observed))
            if not chunk:
                break
            observed += len(chunk)
            hasher.update(chunk)
        after = os.fstat(descriptor)
        _require(
            observed == before.st_size
            and (before.st_dev, before.st_ino, before.st_mode, before.st_size, before.st_mtime_ns)
            == (after.st_dev, after.st_ino, after.st_mode, after.st_size, after.st_mtime_ns),
            f"{label} changed while it was hashed",
        )
        return hasher.hexdigest()
    finally:
        os.close(descriptor)


def _write_new(path: Path, payload: bytes, *, mode: int, label: str) -> Path:
    candidate = Path(path).expanduser()
    _require(candidate.is_absolute() and not candidate.exists() and not candidate.is_symlink(), f"{label} path is unsafe")
    try:
        parent = os.lstat(candidate.parent)
    except OSError as exc:
        raise ActivationError(f"{label} parent cannot be inspected") from exc
    _require(
        stat.S_ISDIR(parent.st_mode)
        and not stat.S_ISLNK(parent.st_mode)
        and parent.st_uid == os.geteuid()
        and stat.S_IMODE(parent.st_mode) & 0o077 == 0,
        f"{label} parent must be owner-only",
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
        candidate.unlink(missing_ok=True)
        raise ActivationError(f"{label} cannot be written") from exc
    return candidate


def _positive_ids(value: Any, *, field: str) -> tuple[int, ...]:
    _require(isinstance(value, list) and value, f"{field} must not be empty")
    _require(
        all(isinstance(item, int) and not isinstance(item, bool) and item > 0 for item in value),
        f"{field} contains an invalid identity",
    )
    normalized = tuple(sorted(set(value)))
    _require(list(normalized) == value, f"{field} must be sorted and unique")
    return normalized


def runtime_identity_sha256(
    *,
    allowed_company_ids: frozenset[int],
    allowed_user_ids: frozenset[int],
    owner_user_ids: frozenset[int],
    peer_uids: frozenset[int],
    enabled_channels: frozenset[str],
) -> str:
    _require(owner_user_ids <= allowed_user_ids, "owner users must be included in allowed users")
    _require(enabled_channels and enabled_channels <= CHANNELS, "enabled channels are invalid")
    return digest(
        {
            "allowed_company_ids": sorted(allowed_company_ids),
            "allowed_user_ids": sorted(allowed_user_ids),
            "enabled_channels": sorted(enabled_channels),
            "owner_user_ids": sorted(owner_user_ids),
            "peer_uids": sorted(peer_uids),
        }
    )


@dataclass(frozen=True)
class CustomerPolicy:
    customer_profile_id: str
    runtime_identity_sha256: str
    content_retention_days: int
    audit_digest_retention_days: int
    issued_at: dt.datetime
    expires_at: dt.datetime
    file_sha256: str


def load_customer_policy(
    path: Path,
    *,
    allowed_company_ids: frozenset[int] | None = None,
    allowed_user_ids: frozenset[int] | None = None,
    owner_user_ids: frozenset[int] | None = None,
    peer_uids: frozenset[int] | None = None,
    enabled_channels: frozenset[str] | None = None,
    expected_customer_profile_id: str = "",
    now: dt.datetime | None = None,
) -> CustomerPolicy:
    value, raw = _json_file(path, label="Copilot customer policy", confidential=True)
    body = _exact(value, CUSTOMER_POLICY_KEYS, label="Copilot customer policy")
    customer = _safe_id(body["customer_profile_id"], field="customer_profile_id")
    if expected_customer_profile_id:
        _require(customer == expected_customer_profile_id, "customer policy profile differs")
    _safe_id(body["policy_id"], field="customer policy_id")
    companies = frozenset(_positive_ids(body["allowed_company_ids"], field="allowed_company_ids"))
    users = frozenset(_positive_ids(body["allowed_user_ids"], field="allowed_user_ids"))
    owners = frozenset(_positive_ids(body["owner_user_ids"], field="owner_user_ids"))
    peers = frozenset(_positive_ids(body["peer_uids"], field="peer_uids"))
    channels_raw = body["enabled_channels"]
    _require(
        isinstance(channels_raw, list)
        and channels_raw
        and channels_raw == sorted(set(channels_raw))
        and all(isinstance(item, str) and item in CHANNELS for item in channels_raw),
        "enabled_channels are invalid",
    )
    channels = frozenset(channels_raw)
    expected_companies = companies if allowed_company_ids is None else allowed_company_ids
    expected_users = users if allowed_user_ids is None else allowed_user_ids
    expected_owners = owners if owner_user_ids is None else owner_user_ids
    expected_peers = peers if peer_uids is None else peer_uids
    expected_channels = channels if enabled_channels is None else enabled_channels
    _require(
        body["schema_version"] == 1
        and body["status"] == "APPROVED_PRODUCTION"
        and companies == expected_companies
        and users == expected_users
        and owners == expected_owners
        and peers == expected_peers
        and channels == expected_channels
        and body["content_retention_days"] == 0
        and isinstance(body["audit_digest_retention_days"], int)
        and not isinstance(body["audit_digest_retention_days"], bool)
        and 1 <= body["audit_digest_retention_days"] <= 3660
        and body["personal_data_training_allowed"] is False
        and body["external_channel_activation_required"] is True,
        "customer identity or retention policy differs",
    )
    issued = _timestamp(body["issued_at"], field="customer policy issued_at")
    expires = _timestamp(body["expires_at"], field="customer policy expires_at")
    current = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    _require(
        issued <= current <= expires and expires - issued <= MAX_EVIDENCE_VALIDITY,
        "customer policy is not currently valid",
    )
    return CustomerPolicy(
        customer_profile_id=customer,
        runtime_identity_sha256=runtime_identity_sha256(
            allowed_company_ids=companies,
            allowed_user_ids=users,
            owner_user_ids=owners,
            peer_uids=peers,
            enabled_channels=channels,
        ),
        content_retention_days=0,
        audit_digest_retention_days=body["audit_digest_retention_days"],
        issued_at=issued,
        expires_at=expires,
        file_sha256=hashlib.sha256(raw).hexdigest(),
    )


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
class CorpusBinding:
    manifest_sha256: str
    corpus_sha256: str
    index_sha256: str
    source_policy_file_sha256: str
    source_policy_content_sha256: str

    def value(self) -> dict[str, Any]:
        return {
            "corpus_sha256": self.corpus_sha256,
            "index_sha256": self.index_sha256,
            "manifest_sha256": self.manifest_sha256,
            "production_approved": True,
            "source_policy_content_sha256": self.source_policy_content_sha256,
            "source_policy_file_sha256": self.source_policy_file_sha256,
        }


@dataclass(frozen=True)
class ValidatedEvidence:
    file_sha256: dict[str, str]
    source_sha256: dict[str, str]
    earliest_expiry: dt.datetime
    customer_profile_id: str
    retrieval_mode: str
    corpus_sha256: str
    release_tuple_sha256: str


def validate_evidence_directory(
    root: Path,
    *,
    customer_profile_id: str,
    retrieval_mode: str,
    corpus_sha256: str,
    release_tuple_sha256: str,
    now: dt.datetime | None = None,
) -> ValidatedEvidence:
    candidate = Path(root).expanduser()
    _require(candidate.is_absolute() and not candidate.is_symlink(), "Copilot evidence directory path is unsafe")
    try:
        info = os.lstat(candidate)
    except OSError as exc:
        raise ActivationError("Copilot evidence directory is unavailable") from exc
    _require(
        stat.S_ISDIR(info.st_mode)
        and info.st_uid == os.geteuid()
        and stat.S_IMODE(info.st_mode) == 0o700,
        "Copilot evidence directory must be owner-only mode 0700",
    )
    _safe_id(customer_profile_id, field="customer_profile_id")
    _require(retrieval_mode in RETRIEVAL_MODES, "retrieval mode is unsupported")
    _sha256(corpus_sha256, field="corpus_sha256")
    _sha256(release_tuple_sha256, field="release_tuple_sha256")
    current = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    hashes: dict[str, str] = {}
    sources: dict[str, str] = {}
    source_hashes: set[str] = set()
    expiries: list[dt.datetime] = []
    for field, (filename, gate, attestations) in EVIDENCE_GATES.items():
        value, raw = _json_file(candidate / filename, label=f"Copilot {gate} evidence", owner_only=True)
        body = _exact(value, GATE_KEYS, label=f"Copilot {gate} evidence")
        _require(
            body["schema_version"] == 1
            and body["gate"] == gate
            and body["status"] == "APPROVED"
            and body["customer_profile_id"] == customer_profile_id
            and body["retrieval_mode"] == retrieval_mode
            and body["corpus_sha256"] == corpus_sha256
            and body["release_tuple_sha256"] == release_tuple_sha256
            and isinstance(body["attestations"], dict)
            and set(body["attestations"]) == attestations
            and all(value is True for value in body["attestations"].values()),
            f"Copilot {gate} evidence is incomplete or out of scope",
        )
        source_hash = _sha256(body["source_evidence_sha256"], field=f"{gate}.source_evidence_sha256")
        _require(source_hash not in source_hashes, "Copilot gate evidence cannot reuse one source artifact")
        source_hashes.add(source_hash)
        sources[field] = source_hash
        issued = _timestamp(body["issued_at"], field=f"{gate}.issued_at")
        expires = _timestamp(body["expires_at"], field=f"{gate}.expires_at")
        _require(
            issued <= current <= expires and expires - issued <= MAX_EVIDENCE_VALIDITY,
            f"Copilot {gate} evidence is not currently valid",
        )
        hashes[field] = hashlib.sha256(raw).hexdigest()
        expiries.append(expires)
    return ValidatedEvidence(
        file_sha256=hashes,
        source_sha256=sources,
        earliest_expiry=min(expiries),
        customer_profile_id=customer_profile_id,
        retrieval_mode=retrieval_mode,
        corpus_sha256=corpus_sha256,
        release_tuple_sha256=release_tuple_sha256,
    )


def _validate_release(value: Any) -> dict[str, str]:
    body = _exact(value, RELEASE_KEYS, label="Copilot release binding")
    _sha256(body["tuple_sha256"], field="release.tuple_sha256")
    _sha256(body["source_manifest_sha256"], field="release.source_manifest_sha256")
    _require(isinstance(body["version"], str) and VERSION_RE.fullmatch(body["version"]) is not None, "release.version is invalid")
    _require(
        isinstance(body["source_revision"], str) and REVISION_RE.fullmatch(body["source_revision"]) is not None,
        "release.source_revision is invalid",
    )
    return body


def _validate_corpus(value: Any) -> dict[str, Any]:
    body = _exact(value, CORPUS_KEYS, label="Copilot corpus binding")
    for field in CORPUS_KEYS - {"production_approved"}:
        _sha256(body[field], field=f"corpus.{field}")
    _require(body["production_approved"] is True, "Copilot corpus is not production-approved")
    return body


def _validate_provider(value: Any, *, retrieval_mode: str) -> dict[str, Any]:
    expected = LEXICAL_PROVIDER_KEYS if retrieval_mode == "lexical" else SEMANTIC_PROVIDER_KEYS
    body = _exact(value, expected, label="Copilot provider binding")
    if retrieval_mode == "lexical":
        _require(body["kind"] == "local_lexical", "lexical provider kind differs")
        for field in LEXICAL_PROVIDER_KEYS - {"kind"}:
            _sha256(body[field], field=f"provider.{field}")
        return body
    _require(body["kind"] == "ate2", "semantic provider kind differs")
    _safe_id(body["model_id"], field="provider.model_id")
    _require(isinstance(body["model_revision"], str) and REVISION_RE.fullmatch(body["model_revision"]), "provider.model_revision is invalid")
    _require(body["native_platform"] in {"linux/amd64", "linux/arm64"}, "provider.native_platform is invalid")
    for field in SEMANTIC_PROVIDER_KEYS - {"kind", "model_id", "model_revision", "native_platform"}:
        _sha256(body[field], field=f"provider.{field}")
    return body


def validate_activation_body(body: Any, *, now: dt.datetime | None = None) -> dict[str, Any]:
    value = _exact(body, BODY_KEYS, label="Copilot activation body")
    customer = _safe_id(value["customer_profile_id"], field="customer_profile_id")
    mode = value["retrieval_mode"]
    _require(mode in RETRIEVAL_MODES, "Copilot retrieval mode is unsupported")
    _require(value["schema_version"] == 1 and value["status"] == "APPROVED_PRODUCTION", "Copilot activation status differs")
    _sha256(value["runtime_identity_sha256"], field="runtime_identity_sha256")
    _sha256(value["customer_policy_sha256"], field="customer_policy_sha256")
    release = _validate_release(value["release"])
    corpus = _validate_corpus(value["corpus"])
    provider = _validate_provider(value["provider"], retrieval_mode=mode)
    evidence = value["evidence"]
    _require(isinstance(evidence, dict) and set(evidence) == set(EVIDENCE_GATES), "Copilot evidence set differs")
    for field, evidence_hash in evidence.items():
        _sha256(evidence_hash, field=f"evidence.{field}")
    _require(
        provider["provider_tuple_sha256"] == evidence["provider_tuple"],
        "Copilot provider tuple is not bound to its gate evidence",
    )
    issued = _timestamp(value["issued_at"], field="activation issued_at")
    expires = _timestamp(value["expires_at"], field="activation expires_at")
    current = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    _require(
        issued <= current <= expires and expires - issued <= MAX_ACTIVATION_VALIDITY,
        "Copilot activation receipt is not currently valid",
    )
    _require(customer and release and corpus, "Copilot activation body is incomplete")
    return value


def prepare_activation_body(
    *,
    customer_policy: CustomerPolicy,
    retrieval_mode: str,
    release: ReleaseBinding,
    corpus: CorpusBinding,
    provider: Mapping[str, Any],
    evidence: ValidatedEvidence,
    issued_at: dt.datetime,
    expires_at: dt.datetime,
) -> dict[str, Any]:
    _require(
        issued_at.tzinfo is not None
        and issued_at.utcoffset() is not None
        and expires_at.tzinfo is not None
        and expires_at.utcoffset() is not None,
        "activation timestamps require timezones",
    )
    issued = issued_at.astimezone(dt.timezone.utc).replace(microsecond=0)
    expires = expires_at.astimezone(dt.timezone.utc).replace(microsecond=0)
    _require(
        issued < expires
        and expires - issued <= MAX_ACTIVATION_VALIDITY
        and expires <= evidence.earliest_expiry
        and expires <= customer_policy.expires_at,
        "activation validity exceeds a bound policy or evidence window",
    )
    _require(
        evidence.customer_profile_id == customer_policy.customer_profile_id
        and evidence.retrieval_mode == retrieval_mode
        and evidence.corpus_sha256 == corpus.corpus_sha256
        and evidence.release_tuple_sha256 == release.tuple_sha256,
        "activation evidence scope differs",
    )
    body = {
        "corpus": corpus.value(),
        "customer_policy_sha256": customer_policy.file_sha256,
        "customer_profile_id": customer_policy.customer_profile_id,
        "evidence": dict(sorted(evidence.file_sha256.items())),
        "expires_at": expires.isoformat().replace("+00:00", "Z"),
        "issued_at": issued.isoformat().replace("+00:00", "Z"),
        "provider": dict(provider),
        "release": release.value(),
        "retrieval_mode": retrieval_mode,
        "runtime_identity_sha256": customer_policy.runtime_identity_sha256,
        "schema_version": 1,
        "status": "APPROVED_PRODUCTION",
    }
    validate_activation_body(body, now=issued)
    return body


def _private_key(path: Path):  # noqa: ANN202
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    payload = _read_file(path, label="Copilot activation private key", maximum=16 * 1024, owner_only=True)
    try:
        key = serialization.load_pem_private_key(payload, password=None)
    except (TypeError, ValueError) as exc:
        raise ActivationError("Copilot activation private key is invalid") from exc
    _require(isinstance(key, Ed25519PrivateKey), "Copilot activation private key is not Ed25519")
    return key


def _public_key(path: Path):  # noqa: ANN202
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    payload = _read_file(path, label="Copilot activation public key", maximum=16 * 1024)
    try:
        key = serialization.load_pem_public_key(payload)
    except (TypeError, ValueError) as exc:
        raise ActivationError("Copilot activation public key is invalid") from exc
    _require(isinstance(key, Ed25519PublicKey), "Copilot activation public key is not Ed25519")
    der = key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return key, hashlib.sha256(der).hexdigest()


def generate_activation_keypair(private_path: Path, public_path: Path) -> tuple[Path, Path]:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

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
    private = _write_new(private_path, private_payload, mode=0o600, label="Copilot activation private key")
    try:
        public = _write_new(public_path, public_payload, mode=0o644, label="Copilot activation public key")
    except Exception:
        private.unlink(missing_ok=True)
        raise
    return private, public


def issue_activation_receipt(body: dict[str, Any], *, private_key_path: Path) -> dict[str, Any]:
    validate_activation_body(body, now=_timestamp(body["issued_at"], field="activation issued_at"))
    private = _private_key(private_key_path)
    from cryptography.hazmat.primitives import serialization

    public = private.public_key()
    der = public.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return {
        "body": body,
        "public_key_sha256": hashlib.sha256(der).hexdigest(),
        "signature_algorithm": "Ed25519",
        "signature_base64": base64.b64encode(private.sign(canonical_json(body))).decode("ascii"),
    }


def write_activation_receipt(path: Path, receipt: dict[str, Any]) -> Path:
    _exact(receipt, ROOT_KEYS, label="Copilot activation receipt")
    return _write_new(path, canonical_json(receipt), mode=0o600, label="Copilot activation receipt")


@dataclass(frozen=True)
class RuntimeExpectation:
    customer_profile_id: str
    retrieval_mode: str
    runtime_identity_sha256: str
    customer_policy_sha256: str
    release_tuple_sha256: str
    corpus_manifest_sha256: str
    corpus_sha256: str
    index_sha256: str
    source_policy_file_sha256: str
    source_policy_content_sha256: str
    provider: dict[str, Any]


@dataclass(frozen=True)
class Activation:
    customer_profile_id: str
    retrieval_mode: str
    receipt_sha256: str
    release_tuple_sha256: str
    corpus_sha256: str
    provider_kind: str
    issued_at: dt.datetime
    expires_at: dt.datetime


def load_activation_receipt(
    receipt_path: Path,
    public_key_path: Path,
    *,
    expected: RuntimeExpectation,
    now: dt.datetime | None = None,
) -> Activation:
    value, raw = _json_file(
        receipt_path,
        label="Copilot activation receipt",
        maximum=MAX_RECEIPT_BYTES,
        confidential=True,
    )
    root = _exact(value, ROOT_KEYS, label="Copilot activation receipt")
    body = validate_activation_body(root["body"], now=now)
    key, public_sha256 = _public_key(public_key_path)
    _require(root["public_key_sha256"] == public_sha256, "Copilot activation public key identity differs")
    _require(root["signature_algorithm"] == "Ed25519", "Copilot activation signature algorithm differs")
    signature_text = root["signature_base64"]
    _require(isinstance(signature_text, str), "Copilot activation signature is missing")
    try:
        signature = base64.b64decode(signature_text, validate=True)
        key.verify(signature, canonical_json(body))
    except Exception as exc:
        from cryptography.exceptions import InvalidSignature

        if isinstance(exc, (ValueError, InvalidSignature)):
            raise ActivationError("Copilot activation signature is invalid") from exc
        raise
    release = body["release"]
    corpus = body["corpus"]
    comparisons = {
        "customer profile": (body["customer_profile_id"], expected.customer_profile_id),
        "retrieval mode": (body["retrieval_mode"], expected.retrieval_mode),
        "runtime identity": (body["runtime_identity_sha256"], expected.runtime_identity_sha256),
        "customer policy": (body["customer_policy_sha256"], expected.customer_policy_sha256),
        "release tuple": (release["tuple_sha256"], expected.release_tuple_sha256),
        "corpus manifest": (corpus["manifest_sha256"], expected.corpus_manifest_sha256),
        "corpus identity": (corpus["corpus_sha256"], expected.corpus_sha256),
        "lexical index": (corpus["index_sha256"], expected.index_sha256),
        "source policy file": (corpus["source_policy_file_sha256"], expected.source_policy_file_sha256),
        "source policy content": (
            corpus["source_policy_content_sha256"],
            expected.source_policy_content_sha256,
        ),
        "provider tuple": (
            {key: value for key, value in body["provider"].items() if key != "provider_tuple_sha256"},
            expected.provider,
        ),
    }
    for label, (actual, wanted) in comparisons.items():
        _require(actual == wanted, f"Copilot activation {label} differs from the runtime")
    return Activation(
        customer_profile_id=body["customer_profile_id"],
        retrieval_mode=body["retrieval_mode"],
        receipt_sha256=hashlib.sha256(raw).hexdigest(),
        release_tuple_sha256=release["tuple_sha256"],
        corpus_sha256=corpus["corpus_sha256"],
        provider_kind=body["provider"]["kind"],
        issued_at=_timestamp(body["issued_at"], field="activation issued_at"),
        expires_at=_timestamp(body["expires_at"], field="activation expires_at"),
    )


def provider_binding_from_runtime(
    *,
    retrieval_mode: str,
    provider_tuple_sha256: str,
    semantic_model_lock: Path | None = None,
    semantic_index_sha256: str = "",
    native_platform: str = "",
    native_runtime_evidence: Path | None = None,
    production_evaluation: Path | None = None,
) -> dict[str, Any]:
    _sha256(provider_tuple_sha256, field="provider_tuple_sha256")
    if retrieval_mode == "lexical":
        _require(
            semantic_model_lock is None
            and not semantic_index_sha256
            and not native_platform
            and native_runtime_evidence is None
            and production_evaluation is not None,
            "lexical activation cannot carry semantic provider evidence",
        )
        return {
            "kind": "local_lexical",
            "production_evaluation_sha256": trusted_file_sha256(
                production_evaluation,
                label="Copilot production evaluation",
                confidential=True,
            ),
            "provider_tuple_sha256": provider_tuple_sha256,
        }
    _require(retrieval_mode == "semantic_ate2", "semantic retrieval mode is unsupported")
    _require(
        semantic_model_lock is not None
        and native_runtime_evidence is not None
        and production_evaluation is not None,
        "semantic provider evidence is incomplete",
    )
    lock, lock_raw = _json_file(
        semantic_model_lock,
        label="ATE-2 model lock",
        maximum=1024 * 1024,
        canonical=False,
    )
    model = lock.get("model")
    _require(isinstance(model, dict), "ATE-2 model lock is incomplete")
    provider = {
        "kind": "ate2",
        "model_id": model.get("model_id"),
        "model_revision": model.get("revision"),
        "model_lock_sha256": hashlib.sha256(lock_raw).hexdigest(),
        "model_snapshot_tree_sha256": model.get("snapshot_tree_sha256"),
        "semantic_index_sha256": semantic_index_sha256,
        "native_platform": native_platform,
        "native_runtime_evidence_sha256": hashlib.sha256(
            _read_file(native_runtime_evidence, label="ATE-2 native runtime evidence")
        ).hexdigest(),
        "production_evaluation_sha256": hashlib.sha256(
            _read_file(
                production_evaluation,
                label="Copilot production evaluation",
                confidential=True,
            )
        ).hexdigest(),
        "provider_tuple_sha256": provider_tuple_sha256,
    }
    return _validate_provider(provider, retrieval_mode=retrieval_mode)
