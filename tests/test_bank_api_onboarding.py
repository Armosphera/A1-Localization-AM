"""Fail-closed tests for private Ameriabank API onboarding metadata."""

from __future__ import annotations

import copy
import datetime as dt
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = ROOT / "connectors" / "a1_bank_readonly"
sys.path.insert(0, str(PACKAGE_ROOT))

from a1_bank_readonly import (  # noqa: E402
    BankOnboardingError,
    canonical_json,
    load_onboarding_receipt,
    validate_onboarding_payload,
)

NOW = dt.datetime(2026, 7, 17, 4, 0, tzinfo=dt.timezone.utc)


def _payload() -> dict:
    return {
        "allowed_requests": [
            {"method": "GET", "path": "/api/v1/accounts", "query_keys": []},
            {
                "method": "GET",
                "path": "/api/v1/transactions",
                "query_keys": ["account_id", "from_date", "to_date", "cursor"],
            },
        ],
        "api_schema_evidence_sha256": "1" * 64,
        "api_schema_sha256": "2" * 64,
        "authentication_method": "mtls_oauth2_client_credentials",
        "bank_contract_reference": "AMERIA-CONTRACT-SANDBOX-1",
        "cursor": {"field": "cursor", "overlap_days": 7, "page_size": 250},
        "customer_profile_id": "customer-profile-sha256-prefix",
        "endpoint_origin": "https://sandbox-api.ameriabank.am",
        "environment": "sandbox",
        "exact_api_version": "bank-supplied-v1",
        "expires_at": "2026-08-01T04:00:00Z",
        "issued_at": "2026-07-17T03:55:00Z",
        "launcher_tuple_sha256": "3" * 64,
        "limits": {
            "max_response_bytes": 5 * 1024 * 1024,
            "requests_per_minute": 30,
            "timeout_seconds": 30,
        },
        "network": {
            "approved_egress_ips": ["1.1.1.1"],
            "ip_allowlist_evidence_sha256": "4" * 64,
            "mtls_client_certificate_sha256": "5" * 64,
            "tls_minimum": "TLSv1.2",
        },
        "owner_approval_sha256": "6" * 64,
        "product_entitlement_reference": "AMERIA-API-ENTITLEMENT-1",
        "production_enabled": False,
        "provider": "ameriabank_business_api",
        "sandbox": {
            "evidence_sha256": "7" * 64,
            "read_operations_verified": True,
            "reconciliation_sha256": "8" * 64,
            "tenant_reference": "ameria-sandbox-tenant-1",
            "tested_at": "2026-07-17T03:50:00Z",
            "write_operations_absent": True,
        },
        "schema_version": 1,
        "secret_store": {
            "backend": "docker_secret",
            "receipt_sha256": "9" * 64,
            "reference": "ameriabank-api-client",
        },
    }


def _write_receipt(path: Path, payload: dict, *, canonical: bool = True, mode: int = 0o600) -> Path:
    text = canonical_json(payload) + "\n" if canonical else json.dumps(payload, indent=2) + "\n"
    path.write_text(text, encoding="utf-8")
    path.chmod(mode)
    return path


def test_complete_sandbox_metadata_is_value_free_and_stable():
    first = validate_onboarding_payload(_payload(), now=NOW)
    second = validate_onboarding_payload(_payload(), now=NOW)

    assert first == second
    assert first["status"] == "PASS_SANDBOX_ONBOARDING_METADATA"
    assert first["production_enabled"] is False
    assert first["credential_values_loaded"] is False
    assert len(first["profile_binding_sha256"]) == 64
    serialized = canonical_json(first)
    assert "sandbox-api.ameriabank.am" not in serialized
    assert "ameriabank-api-client" not in serialized


def test_owner_only_canonical_receipt_loads_without_reading_credentials(tmp_path):
    receipt_path = _write_receipt(tmp_path / "onboarding.json", _payload())

    receipt = load_onboarding_receipt(receipt_path, now=NOW)

    assert receipt.status == "PASS_SANDBOX_ONBOARDING_METADATA"
    assert receipt.production_enabled is False
    assert receipt.credential_values_loaded is False
    assert len(receipt.receipt_sha256) == 64
    assert receipt.value_free_summary()["profile_binding_sha256"]


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda body: body.update(production_enabled=True), "sandbox-only"),
        (lambda body: body.update(environment="production"), "sandbox-only"),
        (
            lambda body: body["allowed_requests"][0].update(method="POST"),
            "GET-only",
        ),
        (
            lambda body: body.update(endpoint_origin="http://sandbox-api.ameriabank.am"),
            "HTTPS origin",
        ),
        (
            lambda body: body.update(endpoint_origin="https://user:value@sandbox-api.ameriabank.am"),
            "HTTPS origin",
        ),
        (
            lambda body: body.update(endpoint_origin="https://sandbox-api.ameriabank.am:invalid"),
            "endpoint_origin is invalid",
        ),
        (
            lambda body: body.update(endpoint_origin="https://sandbox-api.ameriabank.am/base"),
            "HTTPS origin",
        ),
        (
            lambda body: body["secret_store"].update(reference="bearer-value"),
            "credential value",
        ),
        (
            lambda body: body["network"].update(approved_egress_ips=["127.0.0.1"]),
            "globally routable",
        ),
        (
            lambda body: body["network"].update(approved_egress_ips=[16843009]),
            "invalid address",
        ),
        (
            lambda body: body["network"].update(mtls_client_certificate_sha256=None),
            "exact lowercase SHA-256",
        ),
        (
            lambda body: body["sandbox"].update(write_operations_absent=False),
            "absence of write operations",
        ),
        (
            lambda body: body["allowed_requests"][0].update(path="/api/../payments"),
            "exact and safe",
        ),
    ],
)
def test_unsafe_or_write_capable_metadata_fails_closed(mutate, message):
    payload = copy.deepcopy(_payload())
    mutate(payload)

    with pytest.raises(BankOnboardingError, match=message):
        validate_onboarding_payload(payload, now=NOW)


def test_unknown_fields_cannot_smuggle_a_credential_value():
    payload = _payload()
    payload["api_credential"] = "not-accepted"

    with pytest.raises(BankOnboardingError, match="invalid shape"):
        validate_onboarding_payload(payload, now=NOW)


def test_expired_or_stale_evidence_fails_closed():
    with pytest.raises(BankOnboardingError, match="not currently valid"):
        validate_onboarding_payload(
            _payload(),
            now=dt.datetime(2026, 8, 1, 4, 0, tzinfo=dt.timezone.utc),
        )

    stale = _payload()
    stale["sandbox"]["tested_at"] = "2026-06-01T03:50:00Z"
    with pytest.raises(BankOnboardingError, match="not current"):
        validate_onboarding_payload(stale, now=NOW)


def test_receipt_requires_canonical_owner_only_regular_file(tmp_path):
    noncanonical = _write_receipt(
        tmp_path / "noncanonical.json", _payload(), canonical=False
    )
    with pytest.raises(BankOnboardingError, match="not canonical"):
        load_onboarding_receipt(noncanonical, now=NOW)

    exposed = _write_receipt(tmp_path / "exposed.json", _payload(), mode=0o644)
    with pytest.raises(BankOnboardingError, match="mode 0600"):
        load_onboarding_receipt(exposed, now=NOW)

    target = _write_receipt(tmp_path / "target.json", _payload())
    symlink = tmp_path / "symlink.json"
    os.symlink(target, symlink)
    with pytest.raises(BankOnboardingError, match="cannot be opened"):
        load_onboarding_receipt(symlink, now=NOW)


def test_duplicate_json_keys_are_rejected_before_shape_validation(tmp_path):
    receipt = tmp_path / "duplicate.json"
    receipt.write_text('{"schema_version":1,"schema_version":1}\n', encoding="utf-8")
    receipt.chmod(0o600)

    with pytest.raises(BankOnboardingError, match="duplicate object key"):
        load_onboarding_receipt(receipt, now=NOW)
