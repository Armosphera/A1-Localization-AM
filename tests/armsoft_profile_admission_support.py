"""Synthetic exact-profile admission artifacts shared by Armsoft tests."""

from __future__ import annotations

import datetime as dt
import hashlib
from pathlib import Path

from a1_armsoft_mirror.canonical import canonical_json
from a1_armsoft_mirror.profile_admission import (
    ProfileAdmissionPolicy,
    ProfileAdmissionRequest,
    evaluate_profile_admission,
    write_profile_admission_receipt,
)
from a1_armsoft_mirror.source_modes import CAPABILITY_BY_MODE, CREDENTIAL_REFERENCE_BY_MODE


def _sha256(label: str) -> str:
    return hashlib.sha256(label.encode()).hexdigest()


def _owner_json(path: Path, value: dict) -> Path:
    path.write_text(canonical_json(value) + "\n", encoding="utf-8")
    path.chmod(0o600)
    return path


def write_admitted_selection(
    root: Path,
    *,
    profile_path: Path,
    profile_id: str,
    profile_generation: int,
    mode: str,
    source_product: str,
    source_edition: str,
    source_version: str,
    source_build: str,
    evaluated_at: dt.datetime,
    selected_at: dt.datetime,
    source_release_date: str | None,
    source_support_status: str,
    selection_id: str = "synthetic-admitted-selection",
) -> tuple[Path, Path, Path]:
    policy = ProfileAdmissionPolicy.load()
    adapter = CAPABILITY_BY_MODE[mode]
    timestamp = evaluated_at.astimezone(dt.timezone.utc).replace(microsecond=0)
    selected = selected_at.astimezone(dt.timezone.utc).replace(microsecond=0)
    seed = f"{profile_id}:{profile_generation}:{mode}"
    request_value = {
        "adapter_contract_sha256": policy.mode_contracts[mode]["contract_sha256"],
        "adapter_id": adapter.adapter_id,
        "approved_read_only": True,
        "automatic_failover": False,
        "capability_probe_sha256": _sha256(seed + ":capability"),
        "interface_entitlement_evidence_sha256": _sha256(seed + ":entitlement"),
        "legacy_exception_evidence_sha256": (
            _sha256(seed + ":legacy-exception")
            if source_support_status == "legacy_customer_exception"
            else None
        ),
        "mode": mode,
        "native_odoo_accounting_writes": False,
        "network_exposed": False,
        "product_family": "accountant",
        "product_identity_evidence_sha256": _sha256(seed + ":identity"),
        "profile_generation": profile_generation,
        "profile_id": profile_id,
        "request_id": f"{selection_id}-request",
        "requested_at": timestamp.isoformat().replace("+00:00", "Z"),
        "schema_version": 1,
        "source_build": source_build,
        "source_edition": source_edition,
        "source_product": source_product,
        "source_profile_sha256": hashlib.sha256(profile_path.read_bytes()).hexdigest(),
        "source_release_date": source_release_date,
        "source_rights_evidence_sha256": _sha256(seed + ":rights"),
        "source_support_status": source_support_status,
        "source_version": source_version,
        "source_writes": False,
        "support_evidence_sha256": _sha256(seed + ":support"),
    }
    request = ProfileAdmissionRequest.from_mapping(request_value)
    request_path = _owner_json(root / "profile-admission-request.json", request.canonical_payload)
    receipt = evaluate_profile_admission(request, policy=policy, evaluated_at=timestamp)
    receipt_path = write_profile_admission_receipt(root / "profile-admission-receipt.json", receipt)
    selection_value = {
        "adapter_id": adapter.adapter_id,
        "approved_read_only": True,
        "automatic_failover": False,
        "credential_reference": CREDENTIAL_REFERENCE_BY_MODE[mode],
        "mode": mode,
        "native_odoo_accounting_writes": False,
        "network_exposed": False,
        "profile_admission_policy_sha256": policy.digest,
        "profile_admission_receipt_sha256": hashlib.sha256(receipt_path.read_bytes()).hexdigest(),
        "profile_admission_request_sha256": request.request_sha256,
        "profile_admission_source_identity_sha256": receipt["source_identity_sha256"],
        "profile_generation": profile_generation,
        "profile_id": profile_id,
        "schema_version": 2,
        "selected_at": selected.isoformat().replace("+00:00", "Z"),
        "selected_by": "customer_owner",
        "selection_id": selection_id,
        "source_profile_sha256": request.source_profile_sha256,
        "source_writes": False,
    }
    selection_path = _owner_json(root / "selection.json", selection_value)
    return selection_path, request_path, receipt_path
