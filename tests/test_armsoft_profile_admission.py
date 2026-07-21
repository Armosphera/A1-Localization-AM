from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest
from a1_armsoft_mirror.errors import ContractError
from a1_armsoft_mirror.profile_admission import (
    ProfileAdmissionPolicy,
    ProfileAdmissionRequest,
    admit_profile_request,
    evaluate_profile_admission,
    load_profile_admission_request,
    validate_profile_admission_receipt,
)

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "connectors/a1_armsoft_mirror/profile_admission_policy.json"
EVALUATED_AT = dt.datetime(2026, 7, 22, 8, 0, tzinfo=dt.timezone.utc)


def _hash(label: str) -> str:
    return hashlib.sha256(label.encode()).hexdigest()


def _payload(*, mode: str = "online_api", support: str = "vendor_supported") -> dict:
    policy = ProfileAdmissionPolicy.load()
    contract = policy.mode_contracts[mode]
    adapters = {
        "file_import": "a1_armsoft_file_intake_v1",
        "database_mirror": "armsoft_sql_odbc_v1",
        "online_api": "armsoft_accountant9_rest_v1",
        "hybrid": "armsoft_hybrid_control_v1",
    }
    return {
        "schema_version": 1,
        "request_id": "synthetic-admission-request-v1",
        "profile_id": "synthetic-customer-profile-v1",
        "profile_generation": 1,
        "product_family": "accountant",
        "source_product": "Armenian Software Accountant",
        "source_edition": "Accountant 9 cloud",
        "source_version": "9.0.42",
        "source_build": "R42 SYNTHETIC",
        "source_release_date": "2025-08-01",
        "source_support_status": support,
        "mode": mode,
        "adapter_id": adapters[mode],
        "source_profile_sha256": _hash("profile"),
        "adapter_contract_sha256": contract["contract_sha256"],
        "capability_probe_sha256": _hash("capability"),
        "product_identity_evidence_sha256": _hash("identity"),
        "support_evidence_sha256": _hash("support"),
        "source_rights_evidence_sha256": _hash("rights"),
        "interface_entitlement_evidence_sha256": _hash("entitlement"),
        "legacy_exception_evidence_sha256": None,
        "requested_at": "2026-07-22T08:00:00Z",
        "approved_read_only": True,
        "network_exposed": False,
        "automatic_failover": False,
        "source_writes": False,
        "native_odoo_accounting_writes": False,
    }


def _request(**changes) -> ProfileAdmissionRequest:
    payload = _payload()
    payload.update(changes)
    return ProfileAdmissionRequest.from_mapping(payload)


def _write_owner_json(path: Path, payload: dict) -> Path:
    path.parent.chmod(0o700)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    path.chmod(0o600)
    return path


def test_recent_accountant9_profile_is_admitted_for_certification_only():
    request = _request()

    receipt = evaluate_profile_admission(request, evaluated_at=EVALUATED_AT)

    assert receipt["status"] == "PASS_PROFILE_ADMISSION_CANDIDATE"
    assert receipt["admission_class"] == "recent_vendor_supported_candidate"
    assert receipt["available_for_customer_certification"] is True
    assert receipt["production_enabled"] is False
    assert receipt["publication_enabled"] is False
    assert receipt["scheduling_enabled"] is False
    assert receipt["required_next_gates"] == sorted(receipt["required_next_gates"])
    assert "live_version_probe_and_interface_entitlement" in receipt["required_next_gates"]
    validate_profile_admission_receipt(
        receipt,
        request=request,
        now=EVALUATED_AT + dt.timedelta(days=15),
    )


def test_rolling_window_uses_two_calendar_years_including_leap_day():
    leap_evaluation = dt.datetime(2028, 2, 29, 12, 0, tzinfo=dt.timezone.utc)
    payload = _payload()
    payload["requested_at"] = "2028-02-29T12:00:00Z"
    payload["source_release_date"] = "2026-02-28"

    receipt = evaluate_profile_admission(
        ProfileAdmissionRequest.from_mapping(payload),
        evaluated_at=leap_evaluation,
    )

    assert receipt["admission_class"] == "recent_vendor_supported_candidate"


def test_recent_profile_rejects_release_older_than_two_year_window():
    with pytest.raises(ContractError, match="outside the rolling recent-version window"):
        evaluate_profile_admission(
            _request(source_release_date="2024-07-21"),
            evaluated_at=EVALUATED_AT,
        )


def test_future_release_date_is_rejected():
    with pytest.raises(ContractError, match="release date is in the future"):
        evaluate_profile_admission(
            _request(source_release_date="2026-07-23"),
            evaluated_at=EVALUATED_AT,
        )


def test_exact_7333_legacy_sql_profile_is_supported_without_guessing_release_date():
    payload = _payload(mode="database_mirror", support="legacy_customer_exception")
    payload.update(
        {
            "source_edition": "Accountant 7 on-premise",
            "source_version": "7.3.33",
            "source_build": "R18 6C0E0755",
            "source_release_date": None,
            "legacy_exception_evidence_sha256": _hash("legacy-exception"),
        }
    )

    receipt = evaluate_profile_admission(
        ProfileAdmissionRequest.from_mapping(payload),
        evaluated_at=EVALUATED_AT,
    )

    assert receipt["admission_class"] == "legacy_customer_exact_profile_candidate"
    assert receipt["mode"] == "database_mirror"
    assert receipt["source_version"] == "7.3.33"
    assert receipt["production_enabled"] is False


@pytest.mark.parametrize("mode", ["online_api", "hybrid"])
def test_legacy_profile_cannot_use_online_or_hybrid_mode(mode):
    payload = _payload(mode=mode, support="legacy_customer_exception")
    payload["legacy_exception_evidence_sha256"] = _hash("legacy-exception")

    with pytest.raises(ContractError, match="Legacy Armsoft profile mode is not admitted"):
        evaluate_profile_admission(
            ProfileAdmissionRequest.from_mapping(payload),
            evaluated_at=EVALUATED_AT,
        )


def test_legacy_profile_requires_distinct_exception_evidence():
    payload = _payload(mode="database_mirror", support="legacy_customer_exception")

    with pytest.raises(ContractError, match="require explicit exception evidence"):
        evaluate_profile_admission(
            ProfileAdmissionRequest.from_mapping(payload),
            evaluated_at=EVALUATED_AT,
        )


def test_trade_online_mode_requires_a_separate_adapter_contract():
    with pytest.raises(ContractError, match="no certified recent adapter"):
        evaluate_profile_admission(
            _request(product_family="trade"),
            evaluated_at=EVALUATED_AT,
        )


def test_adapter_and_contract_must_match_selected_mode():
    with pytest.raises(ContractError, match="adapter does not match"):
        evaluate_profile_admission(
            _request(adapter_id="armsoft_sql_odbc_v1"),
            evaluated_at=EVALUATED_AT,
        )
    with pytest.raises(ContractError, match="exact adapter contract"):
        evaluate_profile_admission(
            _request(adapter_contract_sha256="f" * 64),
            evaluated_at=EVALUATED_AT,
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("approved_read_only", False),
        ("automatic_failover", True),
        ("native_odoo_accounting_writes", True),
        ("network_exposed", True),
        ("source_writes", True),
    ],
)
def test_request_rejects_unsafe_controls(field, value):
    payload = _payload()
    payload[field] = value

    with pytest.raises(ContractError, match="safety controls drifted"):
        ProfileAdmissionRequest.from_mapping(payload)


@pytest.mark.parametrize("field", ["source_edition", "source_version", "source_build"])
def test_request_rejects_unknown_version_identity(field):
    payload = _payload()
    payload[field] = "unknown"

    with pytest.raises(ContractError, match="must be exact"):
        ProfileAdmissionRequest.from_mapping(payload)


def test_request_requires_distinct_evidence_hashes():
    payload = _payload()
    payload["support_evidence_sha256"] = payload["product_identity_evidence_sha256"]

    with pytest.raises(ContractError, match="distinct gate evidence"):
        ProfileAdmissionRequest.from_mapping(payload)


def test_owner_only_canonical_request_and_new_receipt_boundary(tmp_path):
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    request_path = _write_owner_json(private / "request.json", _payload())
    receipt_path = private / "receipt.json"

    loaded = load_profile_admission_request(request_path)
    receipt = admit_profile_request(request_path, receipt_path, evaluated_at=EVALUATED_AT)

    assert loaded.request_sha256 == receipt["request_sha256"]
    assert stat.S_IMODE(receipt_path.stat().st_mode) == 0o600
    serialized = receipt_path.read_text(encoding="utf-8")
    assert loaded.profile_id not in serialized
    assert loaded.request_id not in serialized
    assert "password" not in serialized.casefold()
    assert "api_key" not in serialized.casefold()
    with pytest.raises(ContractError, match="must be a new file"):
        admit_profile_request(request_path, receipt_path, evaluated_at=EVALUATED_AT)


def test_cli_writes_receipt_without_printing_customer_identity(tmp_path):
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    request_path = _write_owner_json(private / "request.json", _payload())
    receipt_path = private / "receipt.json"

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "a1_armsoft_mirror",
            "--admit-profile",
            str(request_path),
            "--admission-output",
            str(receipt_path),
            "--evaluated-at",
            "2026-07-22T08:00:00Z",
        ],
        check=False,
        capture_output=True,
        env={
            **os.environ,
            "PYTHONPATH": str(ROOT / "connectors/a1_armsoft_mirror"),
        },
        text=True,
    )

    assert result.returncode == 0, result.stderr
    summary = json.loads(result.stdout)
    assert summary["status"] == "PASS_PROFILE_ADMISSION_CANDIDATE"
    assert summary["production_enabled"] is False
    assert "synthetic-customer-profile-v1" not in result.stdout
    assert str(private) not in result.stdout
    assert receipt_path.is_file()


def test_receipt_validation_rejects_expiry_and_tampering():
    request = _request()
    receipt = evaluate_profile_admission(request, evaluated_at=EVALUATED_AT)

    with pytest.raises(ContractError, match="outside its validity window"):
        validate_profile_admission_receipt(
            receipt,
            request=request,
            now=EVALUATED_AT + dt.timedelta(days=31),
        )
    tampered = dict(receipt)
    tampered["production_enabled"] = True
    with pytest.raises(ContractError, match="does not match"):
        validate_profile_admission_receipt(tampered, request=request, now=EVALUATED_AT)


def test_request_loader_rejects_noncanonical_or_permissive_files(tmp_path):
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    request_path = private / "request.json"
    request_path.write_text(json.dumps(_payload(), indent=2) + "\n", encoding="utf-8")
    request_path.chmod(0o600)
    with pytest.raises(ContractError, match="not canonical JSON"):
        load_profile_admission_request(request_path)

    request_path.write_text(
        json.dumps(_payload(), ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    request_path.chmod(0o644)
    with pytest.raises(ContractError, match="mode 0600"):
        load_profile_admission_request(request_path)


def test_policy_digest_drift_is_rejected(tmp_path):
    policy_path = tmp_path / "policy.json"
    digest_path = tmp_path / "policy.sha256"
    original = POLICY.read_bytes()
    policy_path.write_bytes(original + b"\n")
    digest_path.write_text(
        f"{hashlib.sha256(original).hexdigest()}  policy.json\n",
        encoding="ascii",
    )

    with pytest.raises(ContractError, match="policy digest does not match"):
        ProfileAdmissionPolicy.load(policy_path, digest_path, repo_root=ROOT)


def test_policy_cannot_rebind_an_adapter_to_a_different_contract(tmp_path):
    policy_path = tmp_path / "policy.json"
    digest_path = tmp_path / "policy.sha256"
    payload = json.loads(POLICY.read_text(encoding="utf-8"))
    payload["mode_contracts"]["online_api"]["contract_sha256"] = "f" * 64
    raw = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode()
    policy_path.write_bytes(raw)
    digest_path.write_text(
        f"{hashlib.sha256(raw).hexdigest()}  policy.json\n",
        encoding="ascii",
    )

    with pytest.raises(ContractError, match="contract hash for online_api drifted"):
        ProfileAdmissionPolicy.load(policy_path, digest_path, repo_root=ROOT)


def test_policy_cannot_redirect_an_adapter_contract_path(tmp_path):
    policy_path = tmp_path / "policy.json"
    digest_path = tmp_path / "policy.sha256"
    payload = json.loads(POLICY.read_text(encoding="utf-8"))
    replacement = ROOT / "CHANGELOG.md"
    payload["mode_contracts"]["online_api"].update(
        {
            "contract_path": "CHANGELOG.md",
            "contract_sha256": hashlib.sha256(replacement.read_bytes()).hexdigest(),
        }
    )
    raw = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode()
    policy_path.write_bytes(raw)
    digest_path.write_text(
        f"{hashlib.sha256(raw).hexdigest()}  policy.json\n",
        encoding="ascii",
    )

    with pytest.raises(ContractError, match="contract path for online_api drifted"):
        ProfileAdmissionPolicy.load(policy_path, digest_path, repo_root=ROOT)


def test_policy_cannot_broaden_trade_to_online_mode(tmp_path):
    policy_path = tmp_path / "policy.json"
    digest_path = tmp_path / "policy.sha256"
    payload = json.loads(POLICY.read_text(encoding="utf-8"))
    payload["product_families"]["trade"]["recent_modes"].append("online_api")
    raw = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode()
    policy_path.write_bytes(raw)
    digest_path.write_text(
        f"{hashlib.sha256(raw).hexdigest()}  policy.json\n",
        encoding="ascii",
    )

    with pytest.raises(ContractError, match="product family matrix drifted"):
        ProfileAdmissionPolicy.load(policy_path, digest_path, repo_root=ROOT)


def test_cli_rejects_naive_evaluation_time_without_writing_receipt(tmp_path):
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    request_path = _write_owner_json(private / "request.json", _payload())
    receipt_path = private / "receipt.json"

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "a1_armsoft_mirror",
            "--admit-profile",
            str(request_path),
            "--admission-output",
            str(receipt_path),
            "--evaluated-at",
            "2026-07-22T08:00:00",
        ],
        check=False,
        capture_output=True,
        env={
            **os.environ,
            "PYTHONPATH": str(ROOT / "connectors/a1_armsoft_mirror"),
        },
        text=True,
    )

    assert result.returncode == 2
    assert "must include a timezone" in result.stderr
    assert not receipt_path.exists()


@pytest.mark.parametrize(
    "requested_at",
    ["2026-06-20T07:59:59Z", "2026-07-22T08:00:01Z"],
)
def test_stale_or_future_request_is_rejected(requested_at):
    with pytest.raises(ContractError, match="request is outside its validity window"):
        evaluate_profile_admission(
            _request(requested_at=requested_at),
            evaluated_at=EVALUATED_AT,
        )
