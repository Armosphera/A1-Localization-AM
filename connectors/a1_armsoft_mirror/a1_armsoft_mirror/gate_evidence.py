"""Semantic validation for evidence required before Armsoft production activation."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
from collections.abc import Mapping
from typing import Any

from .contract import MirrorContract
from .errors import ContractError
from .principal import profile_binding_sha256
from .source import SqlSourceProfile

MAX_EVIDENCE_BYTES = 2 * 1024 * 1024
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
PROFILE_GATE_KEYS = frozenset(
    {
        "approved_at",
        "authority_basis",
        "decision_evidence_sha256",
        "expires_at",
        "gate",
        "permitted_operations",
        "production_approved",
        "profile_binding_sha256",
        "prohibited_operations",
        "schema_version",
        "source_database_identity_sha256",
        "source_schema_sha256",
        "status",
    }
)
PROFILE_GATE_CONTRACTS = {
    "ARMSOFT_SOURCE_RIGHTS": {
        "status": "APPROVED_READ_ONLY_SQL_EXTRACTION",
        "permitted_operations": [
            "imported_table_select",
            "nonimported_table_metadata_row_counts",
            "schema_metadata",
        ],
        "prohibited_operations": [
            "database_role_membership",
            "database_wide_select",
            "source_write",
        ],
    },
    "H5_PRODUCTION_DATA": {
        "status": "APPROVED_PRODUCTION_FINANCE_MIRROR",
        "permitted_operations": [
            "immutable_raw_receipt",
            "normalized_read_model",
            "reconciliation",
            "reporting_traceability",
        ],
        "prohibited_operations": [
            "armsoft_write",
            "model_training",
            "native_odoo_accounting_write",
            "public_disclosure",
        ],
    },
}
NATIVE_LINUX_KEYS = frozenset(
    {
        "backup_restore_passed",
        "certified_at",
        "connector_release_tuple_sha256",
        "connector_tree_sha256",
        "driver_name",
        "driver_version",
        "endurance_passed",
        "evidence_bundle_sha256",
        "expires_at",
        "full_reconciliation_passed",
        "gate",
        "incremental_correction_passed",
        "mirror_contract_sha256",
        "network_publicly_exposed",
        "platform",
        "principal_receipt_sha256",
        "private_data_emitted",
        "production_customer_certified",
        "profile_binding_sha256",
        "restart_passed",
        "retry_passed",
        "schema_version",
        "source_database_identity_sha256",
        "source_read_only_verified",
        "source_schema_sha256",
        "status",
    }
)
H2_KEYS = frozenset(
    {
        "approved_items",
        "automated_qa_status",
        "catalog_set_sha256",
        "gate",
        "human_reviewers",
        "item_set_sha256",
        "language_counts",
        "module",
        "module_version",
        "production_translation_approved",
        "reviewed_csv_sha256",
        "schema_version",
        "scope",
        "status",
    }
)


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("Armsoft gate evidence contains a duplicate JSON key")
        result[key] = value
    return result


def parse_canonical_evidence(payload: bytes, *, label: str) -> dict[str, Any]:
    if not 0 < len(payload) <= MAX_EVIDENCE_BYTES:
        raise ContractError(f"{label} size is invalid")
    try:
        text = payload.decode("utf-8")
        value = json.loads(text, object_pairs_hook=_strict_object)
    except ContractError:
        raise
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ContractError(f"{label} cannot be parsed") from exc
    canonical = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    if not isinstance(value, dict) or text != canonical:
        raise ContractError(f"{label} is not canonical JSON")
    return value


def _timestamp(value: Any, *, field: str) -> dt.datetime:
    if not isinstance(value, str):
        raise ContractError(f"Armsoft gate evidence {field} is invalid")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractError(f"Armsoft gate evidence {field} is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ContractError(f"Armsoft gate evidence {field} lacks a timezone")
    normalized = parsed.astimezone(dt.timezone.utc).replace(microsecond=0)
    if value != normalized.isoformat().replace("+00:00", "Z"):
        raise ContractError(f"Armsoft gate evidence {field} is not canonical UTC")
    return normalized


def _active_window(
    issued_value: Any,
    expires_value: Any,
    *,
    now: dt.datetime | None,
    maximum: dt.timedelta,
) -> None:
    issued = _timestamp(issued_value, field="approved/certified timestamp")
    expires = _timestamp(expires_value, field="expires_at")
    current = now or dt.datetime.now(dt.timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ContractError("Armsoft gate evidence validation time lacks a timezone")
    current = current.astimezone(dt.timezone.utc)
    if not issued <= current < expires <= issued + maximum:
        raise ContractError("Armsoft gate evidence is outside its validity window")


def _profile_identity(record: Mapping[str, Any], profile: SqlSourceProfile) -> bool:
    return (
        record.get("profile_binding_sha256") == profile_binding_sha256(profile)
        and record.get("source_database_identity_sha256") == profile.source_database_identity_sha256
        and record.get("source_schema_sha256") == profile.source_schema_sha256
    )


def validate_profile_gate_receipt(
    receipt: Mapping[str, Any],
    *,
    gate: str,
    profile: SqlSourceProfile,
    now: dt.datetime | None = None,
) -> None:
    expected = PROFILE_GATE_CONTRACTS.get(gate)
    if expected is None:
        raise ContractError("Armsoft profile gate is unsupported")
    if not isinstance(receipt, Mapping) or set(receipt) != PROFILE_GATE_KEYS:
        raise ContractError(f"Armsoft {gate} evidence shape is invalid")
    if (
        type(receipt["schema_version"]) is not int
        or receipt["schema_version"] != 1
        or receipt["gate"] != gate
        or receipt["status"] != expected["status"]
        or receipt["production_approved"] is not True
        or receipt["permitted_operations"] != expected["permitted_operations"]
        or receipt["prohibited_operations"] != expected["prohibited_operations"]
        or not _profile_identity(receipt, profile)
        or not isinstance(receipt["authority_basis"], str)
        or not receipt["authority_basis"].strip()
        or not isinstance(receipt["decision_evidence_sha256"], str)
        or not SHA256_RE.fullmatch(receipt["decision_evidence_sha256"])
    ):
        raise ContractError(f"Armsoft {gate} evidence identity is invalid")
    _active_window(
        receipt["approved_at"],
        receipt["expires_at"],
        now=now,
        maximum=dt.timedelta(days=366),
    )


def validate_h2_receipt(
    receipt: Mapping[str, Any],
    *,
    release_body: Mapping[str, Any],
    today: dt.date | None = None,
) -> None:
    if not isinstance(receipt, Mapping) or set(receipt) != H2_KEYS:
        raise ContractError("Armsoft H2 evidence shape is invalid")
    if (
        type(receipt["schema_version"]) is not int
        or receipt["schema_version"] != 1
        or receipt["gate"] != "ARMSOFT_TRACE_H2"
        or receipt["status"] != "PASS_H2_REVIEW"
        or receipt["scope"] != "a1_suite_armsoft_trace Armenian and Russian catalogs"
        or receipt["module"] != "a1_suite_armsoft_trace"
        or receipt["module_version"] != "19.0.0.1.0"
        or receipt["catalog_set_sha256"] != release_body.get("h2_catalog_set_sha256")
        or receipt["item_set_sha256"] != release_body.get("h2_item_set_sha256")
        or receipt["approved_items"] != 252
        or receipt["language_counts"] != {"hy": 126, "ru": 126}
        or receipt["automated_qa_status"] != "PASS_AUTOMATED_NOT_HUMAN"
        or receipt["production_translation_approved"] is not True
        or not isinstance(receipt["reviewed_csv_sha256"], str)
        or not SHA256_RE.fullmatch(receipt["reviewed_csv_sha256"])
    ):
        raise ContractError("Armsoft H2 evidence identity is invalid")
    reviewers = receipt["human_reviewers"]
    if not isinstance(reviewers, Mapping) or set(reviewers) != {"armenian", "russian"}:
        raise ContractError("Armsoft H2 reviewer coverage is invalid")
    current_date = today or dt.date.today()
    for language, reviewer in reviewers.items():
        required = {"reviewer", "qualification", "review_date", "decision", "evidence"}
        if (
            not isinstance(reviewer, Mapping)
            or set(reviewer) != required
            or reviewer.get("decision") != "APPROVE_H2"
            or any(not isinstance(reviewer.get(field), str) or not reviewer[field].strip() for field in required)
        ):
            raise ContractError(f"Armsoft {language} H2 reviewer evidence is incomplete")
        try:
            reviewed_on = dt.date.fromisoformat(reviewer["review_date"])
        except ValueError as exc:
            raise ContractError(f"Armsoft {language} H2 review date is invalid") from exc
        if reviewed_on > current_date:
            raise ContractError(f"Armsoft {language} H2 review date is in the future")


def validate_native_linux_receipt(
    receipt: Mapping[str, Any],
    *,
    profile: SqlSourceProfile,
    contract: MirrorContract,
    connector_tree_sha256: str,
    release_tuple_sha256: str,
    release_body: Mapping[str, Any],
    principal_receipt_sha256: str,
    now: dt.datetime | None = None,
) -> None:
    if not isinstance(receipt, Mapping) or set(receipt) != NATIVE_LINUX_KEYS:
        raise ContractError("Armsoft customer native-Linux evidence shape is invalid")
    required_true = (
        "backup_restore_passed",
        "endurance_passed",
        "full_reconciliation_passed",
        "incremental_correction_passed",
        "production_customer_certified",
        "restart_passed",
        "retry_passed",
        "source_read_only_verified",
    )
    required_false = ("network_publicly_exposed", "private_data_emitted")
    if (
        type(receipt["schema_version"]) is not int
        or receipt["schema_version"] != 1
        or receipt["gate"] != "ARMSOFT_CUSTOMER_NATIVE_LINUX"
        or receipt["status"] != "PASS_CUSTOMER_NATIVE_LINUX"
        or not _profile_identity(receipt, profile)
        or receipt["mirror_contract_sha256"] != contract.digest
        or receipt["connector_tree_sha256"] != connector_tree_sha256
        or receipt["connector_release_tuple_sha256"] != release_tuple_sha256
        or receipt["principal_receipt_sha256"] != principal_receipt_sha256
        or receipt["driver_name"] != release_body.get("odbc_driver_name")
        or receipt["driver_version"] != release_body.get("odbc_driver_version")
        or receipt["platform"] not in {"linux/amd64", "linux/arm64"}
        or not isinstance(receipt["driver_name"], str)
        or not 1 <= len(receipt["driver_name"].strip()) <= 128
        or not isinstance(receipt["driver_version"], str)
        or not 1 <= len(receipt["driver_version"].strip()) <= 128
        or not isinstance(receipt["evidence_bundle_sha256"], str)
        or not SHA256_RE.fullmatch(receipt["evidence_bundle_sha256"])
        or any(receipt[field] is not True for field in required_true)
        or any(receipt[field] is not False for field in required_false)
    ):
        raise ContractError("Armsoft customer native-Linux evidence identity is invalid")
    _active_window(
        receipt["certified_at"],
        receipt["expires_at"],
        now=now,
        maximum=dt.timedelta(days=120),
    )


def evidence_sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


__all__ = [
    "PROFILE_GATE_CONTRACTS",
    "evidence_sha256",
    "parse_canonical_evidence",
    "validate_h2_receipt",
    "validate_native_linux_receipt",
    "validate_profile_gate_receipt",
]
