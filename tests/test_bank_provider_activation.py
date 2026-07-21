"""Fail-closed tests for signed Ameriabank customer/provider activation."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = ROOT / "connectors/a1_bank_readonly"
sys.path.insert(0, str(PACKAGE_ROOT))

from a1_bank_readonly import (  # noqa: E402
    ActivationEvidencePaths,
    BankActivationError,
    ConnectorBinding,
    ReleaseBinding,
    canonical_json,
    generate_activation_keypair,
    issue_activation_receipt,
    load_activation_receipt,
    load_runtime_profile,
    prepare_activation_body,
    write_activation_receipt,
)
from a1_bank_readonly.activation import EVIDENCE_FILES, GATE_ATTESTATIONS  # noqa: E402

NOW = dt.datetime(2026, 7, 20, 4, 0, tzinfo=dt.timezone.utc)
EXPIRES = dt.datetime(2026, 8, 10, 4, 0, tzinfo=dt.timezone.utc)


def _onboarding_payload() -> dict:
    return {
        "allowed_requests": [
            {
                "method": "GET",
                "path": "/bank/v1/accounts",
                "query_keys": ["asOf", "cursor", "pageSize"],
            },
            {
                "method": "GET",
                "path": "/bank/v1/transactions",
                "query_keys": ["accountId", "cursor", "fromDate", "pageSize", "toDate"],
            },
        ],
        "api_schema_evidence_sha256": "1" * 64,
        "api_schema_sha256": "2" * 64,
        "authentication_method": "mtls_oauth2_client_credentials",
        "bank_contract_reference": "AMERIA-SANDBOX-CONTRACT-1",
        "cursor": {"field": "cursor", "overlap_days": 7, "page_size": 250},
        "customer_profile_id": "synthetic-company-profile",
        "endpoint_origin": "https://sandbox-api.ameriabank.example",
        "environment": "sandbox",
        "exact_api_version": "bank-supplied-test-v1",
        "expires_at": "2026-08-15T04:00:00Z",
        "issued_at": "2026-07-19T04:00:00Z",
        "launcher_tuple_sha256": "3" * 64,
        "limits": {
            "max_response_bytes": 1024 * 1024,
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
        "product_entitlement_reference": "AMERIA-SANDBOX-ENTITLEMENT-1",
        "production_enabled": False,
        "provider": "ameriabank_business_api",
        "sandbox": {
            "evidence_sha256": "7" * 64,
            "read_operations_verified": True,
            "reconciliation_sha256": "8" * 64,
            "tenant_reference": "synthetic-sandbox-tenant",
            "tested_at": "2026-07-19T03:55:00Z",
            "write_operations_absent": True,
        },
        "schema_version": 1,
        "secret_store": {
            "backend": "docker_secret",
            "receipt_sha256": "9" * 64,
            "reference": "ameriabank-api-client",
        },
    }


def _contract_payload(profile_binding_sha256: str) -> dict:
    return {
        "api_schema_sha256": "2" * 64,
        "environment": "sandbox",
        "exact_api_version": "bank-supplied-test-v1",
        "operations": {
            "accounts": {
                "control_pointers": None,
                "field_pointers": {
                    "account_reference": "/number",
                    "as_of": "/asOf",
                    "available_balance": "/available",
                    "closing_balance": "/closing",
                    "currency": "/currency",
                    "opening_balance": "/opening",
                    "source_account_id": "/id",
                },
                "method": "GET",
                "next_cursor_pointer": "/data/next",
                "path": "/bank/v1/accounts",
                "query_parameters": {"as_of": "asOf", "cursor": "cursor", "page_size": "pageSize"},
                "rows_pointer": "/data/items",
            },
            "transactions": {
                "control_pointers": {
                    "closing_balance": "/data/controls/closing",
                    "opening_balance": "/data/controls/opening",
                    "source_credit_total": "/data/controls/credit",
                    "source_debit_total": "/data/controls/debit",
                    "source_row_count": "/data/controls/rowCount",
                },
                "field_pointers": {
                    "booking_date": "/bookingDate",
                    "counterparty": "/counterparty",
                    "credit": "/credit",
                    "currency": "/currency",
                    "debit": "/debit",
                    "document_reference": "/documentReference",
                    "purpose": "/purpose",
                    "source_account_id": "/accountId",
                    "source_transaction_id": "/id",
                    "updated_at": "/updatedAt",
                    "value_date": "/valueDate",
                },
                "method": "GET",
                "next_cursor_pointer": "/data/next",
                "path": "/bank/v1/transactions",
                "query_parameters": {
                    "cursor": "cursor",
                    "from_date": "fromDate",
                    "page_size": "pageSize",
                    "source_account_id": "accountId",
                    "to_date": "toDate",
                },
                "rows_pointer": "/data/items",
            },
        },
        "profile_binding_sha256": profile_binding_sha256,
        "provider": "ameriabank_business_api",
        "schema_version": 1,
    }


def _write_json(path: Path, payload: dict, *, mode: int = 0o600) -> Path:
    path.write_text(canonical_json(payload) + "\n", encoding="utf-8")
    path.chmod(mode)
    return path


def _gate_payload(gate: str, *, profile_binding_sha256: str, source_seed: str) -> dict:
    return {
        "attestations": {name: True for name in sorted(GATE_ATTESTATIONS[gate])},
        "customer_profile_id": "synthetic-company-profile",
        "expires_at": "2026-08-15T04:00:00Z",
        "gate": gate,
        "issued_at": "2026-07-19T04:00:00Z",
        "profile_binding_sha256": profile_binding_sha256,
        "provider": "ameriabank_business_api",
        "schema_version": 1,
        "source_evidence_sha256": hashlib.sha256(source_seed.encode()).hexdigest(),
        "status": "APPROVED",
    }


class FakeRepository:
    def __init__(self) -> None:
        self.failed = False
        self.changed = False

    def summary(self, *, profile_binding_sha256: str) -> dict:
        run = {
            "cursor_after": "2026-07-18",
            "manifest_sha256": "a" * 64,
            "projection_sha256": "b" * 64,
            "reconciliation_sha256": "c" * 64,
            "run_id": "run-20260720",
            "status": "failed" if self.failed else "complete",
        }
        return {
            "account_count": 2,
            "last_run": run,
            "profile_binding_sha256": profile_binding_sha256,
            "transaction_count": 4,
        }

    def projection_snapshot(self, *, run_id: str) -> dict:
        return {
            "accounts": [{"content_hash": "d" * 64}],
            "run": {
                "profile_binding_sha256": self.profile_binding,
                "raw_manifest_sha256": "a" * 64,
                "reconciliation_sha256": "c" * 64,
                "run_id": run_id,
                "run_status": "complete",
            },
            "transactions": [{"content_hash": ("e" if not self.changed else "f") * 64}],
        }


def _fixture(tmp_path: Path):
    tmp_path.chmod(0o700)
    onboarding = _write_json(tmp_path / "sandbox-onboarding.json", _onboarding_payload())
    profile = load_runtime_profile(onboarding, now=NOW)
    _write_json(tmp_path / "sandbox-contract.json", _contract_payload(profile.profile_binding_sha256))
    for index, (field, (filename, gate)) in enumerate(EVIDENCE_FILES.items(), start=1):
        _write_json(
            tmp_path / filename,
            _gate_payload(
                gate,
                profile_binding_sha256=profile.profile_binding_sha256,
                source_seed=f"{index}:{field}:{gate}",
            ),
        )
    evidence = ActivationEvidencePaths.from_directory(tmp_path)
    private, public = generate_activation_keypair(
        tmp_path / "activation-private.pem",
        tmp_path / "activation-public.pem",
    )
    repository = FakeRepository()
    repository.profile_binding = profile.profile_binding_sha256
    release = ReleaseBinding("1" * 64, "1.0.0", "2" * 64, "3" * 40)
    connector = ConnectorBinding("0.4.0", "4" * 64, "5" * 64)
    return evidence, private, public, repository, release, connector


def _issue(tmp_path: Path):
    evidence, private, public, repository, release, connector = _fixture(tmp_path)
    body = prepare_activation_body(
        evidence=evidence,
        repository=repository,
        release=release,
        connector=connector,
        issued_at=NOW,
        expires_at=EXPIRES,
    )
    receipt = issue_activation_receipt(body, private_key_path=private)
    receipt_path = write_activation_receipt(tmp_path / "provider-activation.json", receipt)
    return evidence, public, repository, release, connector, body, receipt_path


def test_complete_activation_is_signed_value_free_and_revalidates(tmp_path):
    evidence, public, repository, release, connector, body, receipt_path = _issue(tmp_path)

    result = load_activation_receipt(
        receipt_path,
        public_key_path=public,
        evidence=evidence,
        repository=repository,
        release=release,
        connector=connector,
        now=NOW,
    )

    assert result.status == "APPROVED_FOR_READ_ONLY_PRODUCTION_SYNC"
    assert result.production_enabled is True
    assert result.scheduler_enabled is True
    assert result.credential_values_embedded is False
    assert result.release_tuple_sha256 == release.tuple_sha256
    serialized = canonical_json(body)
    assert "sandbox-api.ameriabank.example" not in serialized
    assert "synthetic-company-profile" not in serialized
    assert "ameriabank-api-client" not in serialized


def test_missing_or_provider_off_attestation_fails_closed(tmp_path):
    evidence, _private, _public, repository, release, connector = _fixture(tmp_path)
    path = evidence.gates["linux_amd64_sha256"]
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["attestations"]["network_enabled"] = False
    _write_json(path, payload)

    with pytest.raises(BankActivationError, match="incomplete attestations"):
        prepare_activation_body(
            evidence=evidence,
            repository=repository,
            release=release,
            connector=connector,
            issued_at=NOW,
            expires_at=EXPIRES,
        )


def test_latest_failed_or_unprojected_run_cannot_activate(tmp_path):
    evidence, _private, _public, repository, release, connector = _fixture(tmp_path)
    repository.failed = True

    with pytest.raises(BankActivationError, match="latest run"):
        prepare_activation_body(
            evidence=evidence,
            repository=repository,
            release=release,
            connector=connector,
            issued_at=NOW,
            expires_at=EXPIRES,
        )


def test_evidence_or_reconciliation_change_invalidates_signed_receipt(tmp_path):
    evidence, public, repository, release, connector, _body, receipt_path = _issue(tmp_path)
    gate_path = evidence.gates["owner_activation_sha256"]
    payload = json.loads(gate_path.read_text(encoding="utf-8"))
    copy_payload = dict(payload)
    copy_payload["attestations"] = dict(payload["attestations"])
    payload["source_evidence_sha256"] = "f" * 64
    _write_json(gate_path, payload)
    with pytest.raises(BankActivationError, match="evidence changed"):
        load_activation_receipt(
            receipt_path,
            public_key_path=public,
            evidence=evidence,
            repository=repository,
            release=release,
            connector=connector,
            now=NOW,
        )

    _write_json(gate_path, copy_payload)
    repository.changed = True
    with pytest.raises(BankActivationError, match="baseline changed"):
        load_activation_receipt(
            receipt_path,
            public_key_path=public,
            evidence=evidence,
            repository=repository,
            release=release,
            connector=connector,
            now=NOW,
        )


def test_signature_and_key_substitution_fail_closed(tmp_path):
    evidence, public, repository, release, connector, _body, receipt_path = _issue(tmp_path)
    other = tmp_path / "other"
    other.mkdir(mode=0o700)
    _private, wrong_public = generate_activation_keypair(other / "private.pem", other / "public.pem")

    with pytest.raises(BankActivationError, match="another public key"):
        load_activation_receipt(
            receipt_path,
            public_key_path=wrong_public,
            evidence=evidence,
            repository=repository,
            release=release,
            connector=connector,
            now=NOW,
        )

    payload = json.loads(receipt_path.read_text(encoding="utf-8"))
    payload["body"]["scheduler_enabled"] = False
    _write_json(receipt_path, payload)
    with pytest.raises(BankActivationError, match="safety boundary"):
        load_activation_receipt(
            receipt_path,
            public_key_path=public,
            evidence=evidence,
            repository=repository,
            release=release,
            connector=connector,
            now=NOW,
        )


def test_release_or_connector_drift_invalidates_activation(tmp_path):
    evidence, public, repository, release, connector, _body, receipt_path = _issue(tmp_path)

    with pytest.raises(BankActivationError, match="release binding changed"):
        load_activation_receipt(
            receipt_path,
            public_key_path=public,
            evidence=evidence,
            repository=repository,
            release=ReleaseBinding("9" * 64, "1.0.0", "2" * 64, "3" * 40),
            connector=connector,
            now=NOW,
        )

    with pytest.raises(BankActivationError, match="connector binding changed"):
        load_activation_receipt(
            receipt_path,
            public_key_path=public,
            evidence=evidence,
            repository=repository,
            release=release,
            connector=ConnectorBinding("0.4.1", "4" * 64, "5" * 64),
            now=NOW,
        )


def test_activation_cannot_outlive_evidence(tmp_path):
    evidence, _private, _public, repository, release, connector = _fixture(tmp_path)

    with pytest.raises(BankActivationError, match="outlives required evidence"):
        prepare_activation_body(
            evidence=evidence,
            repository=repository,
            release=release,
            connector=connector,
            issued_at=NOW,
            expires_at=dt.datetime(2026, 8, 16, 4, 0, tzinfo=dt.timezone.utc),
        )


def test_evidence_directory_and_files_must_be_owner_only_and_nonsymbolic(tmp_path):
    tmp_path.chmod(0o755)
    with pytest.raises(BankActivationError, match="mode 0700"):
        ActivationEvidencePaths.from_directory(tmp_path)

    tmp_path.chmod(0o700)
    evidence, _private, _public, repository, release, connector = _fixture(tmp_path)
    target = evidence.gates["production_h5_sha256"]
    target.unlink()
    exposed = tmp_path / "exposed.json"
    _write_json(exposed, {"unsafe": True}, mode=0o644)
    os.symlink(exposed, target)
    with pytest.raises(BankActivationError, match="cannot be opened"):
        prepare_activation_body(
            evidence=evidence,
            repository=repository,
            release=release,
            connector=connector,
            issued_at=NOW,
            expires_at=EXPIRES,
        )


def test_gate_files_cannot_reuse_the_same_source_evidence(tmp_path):
    evidence, _private, _public, repository, release, connector = _fixture(tmp_path)
    first = evidence.gates["bank_contract_entitlement_sha256"]
    second = evidence.gates["read_only_confirmation_sha256"]
    first_payload = json.loads(first.read_text(encoding="utf-8"))
    second_payload = json.loads(second.read_text(encoding="utf-8"))
    second_payload["source_evidence_sha256"] = first_payload["source_evidence_sha256"]
    _write_json(second, second_payload)

    with pytest.raises(BankActivationError, match="reuse source evidence"):
        prepare_activation_body(
            evidence=evidence,
            repository=repository,
            release=release,
            connector=connector,
            issued_at=NOW,
            expires_at=EXPIRES,
        )
