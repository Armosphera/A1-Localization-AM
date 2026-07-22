"""Regression tests for the incremental read-only bank synchronization data plane."""

from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import io
import json
import os
import sqlite3
import stat
import sys
import zipfile
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.x509.oid import NameOID

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = ROOT / "connectors" / "a1_bank_readonly"
sys.path.insert(0, str(PACKAGE_ROOT))

from a1_bank_readonly import (  # noqa: E402
    BankApiClient,
    BankApiContract,
    BankContractError,
    BankSyncEngine,
    BankSyncError,
    BankSyncRepository,
    BankTransportError,
    ImmutableBankInbox,
    ProjectionContractError,
    UrllibGetTransport,
    canonical_json,
    export_projection,
    load_runtime_credential,
    load_runtime_profile,
    run_certified_sandbox_sync,
    verify_projection_bundle,
)
from a1_bank_readonly.__main__ import main as bank_cli_main  # noqa: E402

NOW = dt.datetime(2026, 7, 19, 5, 0, tzinfo=dt.timezone.utc)
THROUGH = "2026-07-18"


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
        "expires_at": "2026-08-01T05:00:00Z",
        "issued_at": "2026-07-19T04:55:00Z",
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
            "tested_at": "2026-07-19T04:50:00Z",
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
                "query_parameters": {
                    "as_of": "asOf",
                    "cursor": "cursor",
                    "page_size": "pageSize",
                },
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


def _scenario(*, through: str = THROUGH) -> dict:
    return {
        "account": {
            "asOf": through,
            "available": "1150.00",
            "closing": "1200.00",
            "currency": "AMD",
            "id": "account-001",
            "number": "2200000000000001",
            "opening": "1000.00",
        },
        "controls": {
            "closing": "1200.00",
            "credit": "300.00",
            "debit": "100.00",
            "opening": "1000.00",
            "rowCount": 2,
        },
        "transactions": [
            {
                "accountId": "account-001",
                "bookingDate": "2026-07-15",
                "counterparty": "Synthetic customer",
                "credit": "300.00",
                "currency": "AMD",
                "debit": "0",
                "documentReference": "DOC-001",
                "id": "transaction-001",
                "purpose": "Synthetic receipt",
                "updatedAt": "2026-07-15T08:00:00Z",
                "valueDate": "2026-07-15",
            },
            {
                "accountId": "account-001",
                "bookingDate": "2026-07-16",
                "counterparty": "Synthetic supplier",
                "credit": "0",
                "currency": "AMD",
                "debit": "100.00",
                "documentReference": "DOC-002",
                "id": "transaction-002",
                "purpose": "Synthetic payment",
                "updatedAt": "2026-07-16T08:00:00Z",
                "valueDate": "2026-07-16",
            },
        ],
    }


class FakeTransport:
    def __init__(self, scenario: dict, *, failures: int = 0, retryable: bool = True) -> None:
        self.scenario = scenario
        self.failures = failures
        self.retryable = retryable
        self.calls: list[dict] = []

    def get(self, **kwargs) -> bytes:
        self.calls.append(
            {
                "origin": kwargs["origin"],
                "path": kwargs["path"],
                "query": dict(kwargs["query"]),
                "header_names": sorted(key.lower() for key in kwargs["headers"]),
            }
        )
        if self.failures:
            self.failures -= 1
            raise BankTransportError("synthetic transient failure", retryable=self.retryable)
        if kwargs["path"] == "/bank/v1/accounts":
            payload = {"data": {"items": [self.scenario["account"]], "next": None}}
        else:
            payload = {
                "data": {
                    "controls": self.scenario["controls"],
                    "items": self.scenario["transactions"],
                    "next": None,
                }
            }
        return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def _owner_json(path: Path, payload: dict) -> Path:
    path.write_text(canonical_json(payload) + "\n", encoding="utf-8")
    path.chmod(0o600)
    return path


def _projection_key(path: Path) -> tuple[Path, bytes]:
    key = Ed25519PrivateKey.generate()
    key_path = path / "projection-key.pem"
    key_path.write_bytes(
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    key_path.chmod(0o600)
    public_key = key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return key_path, public_key


def _rewrite_projection_bundle(payload: bytes, replacements: dict[str, bytes]) -> bytes:
    with zipfile.ZipFile(io.BytesIO(payload)) as source:
        members = {name: source.read(name) for name in source.namelist()}
    members.update(replacements)
    if "signature.ed25519" in replacements:
        checksummed = sorted(set(members) - {"checksums.sha256"})
        members["checksums.sha256"] = "".join(
            f"{hashlib.sha256(members[name]).hexdigest()}  {name}\n" for name in checksummed
        ).encode("ascii")
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", allowZip64=False) as archive:
        for name, member in sorted(members.items()):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o600) << 16
            info.compress_type = zipfile.ZIP_STORED if name.endswith(".gz") else zipfile.ZIP_DEFLATED
            archive.writestr(info, member, compresslevel=9)
    return output.getvalue()


def _stack(
    tmp_path: Path,
    scenario: dict | None = None,
    *,
    failures: int = 0,
    maximum_retries: int = 0,
    onboarding_payload: dict | None = None,
):
    tmp_path.chmod(0o700)
    onboarding_path = _owner_json(
        tmp_path / "onboarding.json",
        onboarding_payload or _onboarding_payload(),
    )
    profile = load_runtime_profile(onboarding_path, now=NOW)
    contract_path = _owner_json(
        tmp_path / "contract.json", _contract_payload(profile.profile_binding_sha256)
    )
    contract = BankApiContract.load(contract_path, profile=profile)
    key = Ed25519PrivateKey.generate()
    key_path = tmp_path / "inbox-key.pem"
    key_path.write_bytes(
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    key_path.chmod(0o600)
    transport = FakeTransport(scenario or _scenario(), failures=failures)
    client = BankApiClient(
        profile=profile,
        contract=contract,
        transport=transport,
        header_provider=lambda: {"Authorization": "Bearer synthetic-test-value"},
        maximum_retries=maximum_retries,
        sleeper=lambda _seconds: None,
    )
    repository = BankSyncRepository(tmp_path / "state" / "bank.sqlite3")
    inbox = ImmutableBankInbox(tmp_path / "inbox", signing_key_path=key_path)
    engine = BankSyncEngine(
        profile=profile,
        contract=contract,
        client=client,
        inbox=inbox,
        repository=repository,
    )
    return engine, transport, repository, inbox, profile, contract


def test_complete_sync_is_immutable_reconciled_and_idempotent(tmp_path):
    engine, transport, repository, inbox, profile, _contract = _stack(tmp_path)

    first = engine.run(through_date=THROUGH, initial_start_date="2026-07-01", now=NOW)
    calls_after_first = len(transport.calls)
    second = engine.run(through_date=THROUGH, initial_start_date="2026-07-01", now=NOW)

    assert first.status == "PASS_BANK_SYNC_COMPLETE"
    assert first.account_versions_inserted == 1
    assert first.transaction_versions_inserted == 2
    assert repository.cursor(profile_binding_sha256=profile.profile_binding_sha256) == THROUGH
    assert second.status == "PASS_BANK_SYNC_ALREADY_COMPLETE"
    assert second.already_complete is True
    assert len(transport.calls) == calls_after_first
    receipt = inbox.verify(tmp_path / "inbox" / first.bundle_id)
    assert receipt.account_count == 1
    assert receipt.transaction_count == 2
    assert len(repository.current_transactions(profile_binding_sha256=profile.profile_binding_sha256)) == 2
    for evidence in (tmp_path / "inbox" / first.bundle_id).rglob("*"):
        if evidence.is_file():
            assert b"Bearer synthetic-test-value" not in evidence.read_bytes()


def test_overlap_window_appends_corrected_versions_without_rewriting_history(tmp_path):
    scenario = _scenario()
    engine, transport, repository, _inbox, profile, _contract = _stack(tmp_path, scenario)
    engine.run(through_date=THROUGH, initial_start_date="2026-07-01", now=NOW)

    scenario["account"] = scenario["account"] | {"asOf": "2026-07-19"}
    scenario["controls"] = scenario["controls"] | {
        "credit": "320.00",
        "debit": "120.00",
        "rowCount": 3,
    }
    scenario["transactions"][1] = scenario["transactions"][1] | {
        "debit": "120.00",
        "updatedAt": "2026-07-19T04:00:00Z",
    }
    scenario["transactions"].append(
        {
            "accountId": "account-001",
            "bookingDate": "2026-07-14",
            "counterparty": "Synthetic correction",
            "credit": "20.00",
            "currency": "AMD",
            "debit": "0",
            "documentReference": "DOC-003",
            "id": "transaction-003",
            "purpose": "Backdated synthetic correction",
            "updatedAt": "2026-07-19T04:05:00Z",
            "valueDate": "2026-07-14",
        }
    )
    second = engine.run(
        through_date="2026-07-19",
        initial_start_date="2026-07-01",
        now=NOW + dt.timedelta(days=1),
    )

    assert second.transaction_versions_inserted == 2
    transaction_calls = [item for item in transport.calls if item["path"].endswith("transactions")]
    assert transaction_calls[-1]["query"]["fromDate"] == "2026-07-11"
    current = repository.current_transactions(profile_binding_sha256=profile.profile_binding_sha256)
    assert len(current) == 3
    corrected = next(item for item in current if item["payload"]["source_transaction_id"] == "transaction-002")
    assert corrected["payload"]["debit"] == "120.00"
    with sqlite3.connect(repository.path) as connection:
        assert connection.execute("SELECT count(*) FROM transaction_versions").fetchone()[0] == 4


def test_partial_failure_does_not_advance_cursor_and_retry_is_a_new_bundle_attempt(tmp_path):
    engine, transport, repository, _inbox, profile, _contract = _stack(tmp_path, failures=1)

    with pytest.raises(BankSyncError, match="failed before completion"):
        engine.run(
            through_date=THROUGH,
            initial_start_date="2026-07-01",
            idempotency_key="manual:partial-retry",
            now=NOW,
        )
    assert repository.cursor(profile_binding_sha256=profile.profile_binding_sha256) is None

    transport.failures = 0
    result = engine.run(
        through_date=THROUGH,
        initial_start_date="2026-07-01",
        idempotency_key="manual:partial-retry",
        now=NOW + dt.timedelta(minutes=1),
    )
    assert result.status == "PASS_BANK_SYNC_COMPLETE"
    assert result.bundle_id.endswith("-a2")
    assert repository.cursor(profile_binding_sha256=profile.profile_binding_sha256) == THROUGH


def test_reconciliation_failure_keeps_raw_evidence_but_publishes_nothing(tmp_path):
    scenario = _scenario()
    scenario["controls"] = scenario["controls"] | {"rowCount": 3}
    engine, _transport, repository, _inbox, profile, _contract = _stack(tmp_path, scenario)

    with pytest.raises(BankSyncError, match="row count"):
        engine.run(
            through_date=THROUGH,
            initial_start_date="2026-07-01",
            idempotency_key="manual:bad-controls",
            now=NOW,
        )

    assert repository.cursor(profile_binding_sha256=profile.profile_binding_sha256) is None
    assert repository.current_transactions(profile_binding_sha256=profile.profile_binding_sha256) == []
    assert len([item for item in (tmp_path / "inbox").iterdir() if item.is_dir()]) == 1
    with sqlite3.connect(repository.path) as connection:
        status = connection.execute(
            "SELECT status, error_code FROM sync_runs WHERE idempotency_key='manual:bad-controls'"
        ).fetchone()
        assert status == ("failed", "reconciliation_row_count")


def test_schema_drift_has_stable_issue_fingerprint_across_retry(tmp_path):
    scenario = _scenario()
    scenario["transactions"][0].pop("currency")
    engine, _transport, repository, _inbox, profile, _contract = _stack(tmp_path, scenario)

    for minute in (0, 1):
        with pytest.raises(BankSyncError, match="missing mapped pointer"):
            engine.run(
                through_date=THROUGH,
                initial_start_date="2026-07-01",
                idempotency_key="manual:schema-drift",
                now=NOW + dt.timedelta(minutes=minute),
            )
    assert repository.cursor(profile_binding_sha256=profile.profile_binding_sha256) is None
    with sqlite3.connect(repository.path) as connection:
        fingerprints = connection.execute("SELECT fingerprint FROM sync_issues").fetchall()
        assert len(fingerprints) == 1


def test_duplicate_source_identity_is_rejected_before_publication(tmp_path):
    scenario = _scenario()
    scenario["transactions"][1] = scenario["transactions"][1] | {"id": "transaction-001"}
    engine, _transport, repository, _inbox, profile, _contract = _stack(tmp_path, scenario)

    with pytest.raises(BankSyncError, match="duplicated"):
        engine.run(through_date=THROUGH, initial_start_date="2026-07-01", now=NOW)
    assert repository.cursor(profile_binding_sha256=profile.profile_binding_sha256) is None


def test_retryable_transport_failure_is_bounded_and_never_changes_method(tmp_path):
    engine, transport, _repository, _inbox, _profile, _contract = _stack(
        tmp_path, failures=2, maximum_retries=2
    )

    result = engine.run(through_date=THROUGH, initial_start_date="2026-07-01", now=NOW)

    assert result.status == "PASS_BANK_SYNC_COMPLETE"
    assert len(transport.calls) == 4
    assert all(set(call["header_names"]) == {"accept", "authorization"} for call in transport.calls)


def test_case_insensitive_duplicate_authentication_headers_are_rejected(tmp_path):
    engine, _transport, _repository, _inbox, _profile, _contract = _stack(tmp_path)
    engine.client.header_provider = lambda: {
        "Authorization": "Bearer first",
        "authorization": "Bearer second",
    }

    with pytest.raises(BankSyncError, match="authentication headers are invalid"):
        engine.run(through_date=THROUGH, initial_start_date="2026-07-01", now=NOW)


def test_contract_rejects_write_method_and_path_outside_onboarding(tmp_path):
    tmp_path.chmod(0o700)
    onboarding = _owner_json(tmp_path / "onboarding.json", _onboarding_payload())
    profile = load_runtime_profile(onboarding, now=NOW)
    payload = _contract_payload(profile.profile_binding_sha256)
    payload["operations"]["transactions"]["method"] = "POST"
    contract = _owner_json(tmp_path / "contract-post.json", payload)
    with pytest.raises(BankContractError, match="exact GET"):
        BankApiContract.load(contract, profile=profile)

    payload = _contract_payload(profile.profile_binding_sha256)
    payload["operations"]["transactions"]["path"] = "/bank/v1/payments"
    contract = _owner_json(tmp_path / "contract-path.json", payload)
    with pytest.raises(BankContractError, match="outside the onboarding allowlist"):
        BankApiContract.load(contract, profile=profile)


def test_signed_inbox_detects_page_tampering_and_repository_blocks_rewrites(tmp_path):
    engine, _transport, repository, inbox, _profile, _contract = _stack(tmp_path)
    result = engine.run(through_date=THROUGH, initial_start_date="2026-07-01", now=NOW)
    bundle = tmp_path / "inbox" / result.bundle_id
    page = next((bundle / "pages").iterdir())
    page.write_bytes(page.read_bytes() + b"tamper")
    page.chmod(0o600)
    with pytest.raises(BankSyncError, match="integrity check failed"):
        inbox.verify(bundle)

    with sqlite3.connect(repository.path) as connection, pytest.raises(
        sqlite3.IntegrityError, match="immutable"
    ):
        connection.execute("UPDATE transaction_versions SET payload_json='{}'")


@pytest.mark.parametrize("updated_at", ["2026-07-15T07:59:59Z", "2026-07-15T08:00:00Z"])
def test_corrected_content_requires_a_strictly_newer_source_timestamp(tmp_path, updated_at):
    scenario = _scenario()
    engine, _transport, repository, _inbox, profile, _contract = _stack(tmp_path, scenario)
    engine.run(through_date=THROUGH, initial_start_date="2026-07-01", now=NOW)

    scenario["account"] = scenario["account"] | {"asOf": "2026-07-19"}
    scenario["transactions"][0] = scenario["transactions"][0] | {
        "purpose": "Changed without a newer source timestamp",
        "updatedAt": updated_at,
    }
    with pytest.raises(BankSyncError, match="source update timestamp|same source update timestamp"):
        engine.run(
            through_date="2026-07-19",
            initial_start_date="2026-07-01",
            idempotency_key=f"manual:timestamp:{updated_at}",
            now=NOW + dt.timedelta(days=1),
        )
    assert repository.cursor(profile_binding_sha256=profile.profile_binding_sha256) == THROUGH
    current = repository.current_transactions(profile_binding_sha256=profile.profile_binding_sha256)
    original = next(item for item in current if item["payload"]["source_transaction_id"] == "transaction-001")
    assert original["payload"]["purpose"] == "Synthetic receipt"


def test_inbox_rejects_an_unlisted_symbolic_link(tmp_path):
    engine, _transport, _repository, inbox, _profile, _contract = _stack(tmp_path)
    result = engine.run(through_date=THROUGH, initial_start_date="2026-07-01", now=NOW)
    bundle = tmp_path / "inbox" / result.bundle_id
    os.symlink(bundle / "manifest.json", bundle / "unlisted-link")

    with pytest.raises(BankSyncError, match="symbolic link"):
        inbox.verify(bundle)
    (bundle / "unlisted-link").unlink()
    (bundle / "unexpected-directory").mkdir(mode=0o700)
    with pytest.raises(BankSyncError, match="directory inventory differs"):
        inbox.verify(bundle)


def test_status_repository_is_read_only_and_rejects_missing_or_drifted_state(tmp_path):
    tmp_path.chmod(0o700)
    missing = tmp_path / "state" / "missing.sqlite3"
    with pytest.raises(BankSyncError, match="does not exist"):
        BankSyncRepository(missing, create=False)
    assert not missing.exists()
    assert not missing.parent.exists()

    state = tmp_path / "state" / "bank.sqlite3"
    repository = BankSyncRepository(state)
    inspected = BankSyncRepository(state, create=False)
    assert inspected.summary(profile_binding_sha256="0" * 64)["transaction_count"] == 0

    with sqlite3.connect(repository.path) as connection:
        connection.execute("CREATE TABLE unexpected_state(value TEXT)")
    with pytest.raises(BankSyncError, match="schema inventory differs"):
        BankSyncRepository(state, create=False)


def test_expired_run_lease_is_recovered_and_stale_attempt_is_fenced(tmp_path):
    engine, _transport, repository, _inbox, profile, contract = _stack(tmp_path)
    del engine
    first = repository.begin_run(
        profile_binding_sha256=profile.profile_binding_sha256,
        contract_sha256=contract.digest,
        idempotency_key="manual:crash-recovery",
        from_date="2026-07-01",
        to_date=THROUGH,
        started_at="2026-07-19T05:00:00Z",
        maximum_attempts=3,
        lease_seconds=60,
    )
    with pytest.raises(BankSyncError, match="already running"):
        repository.begin_run(
            profile_binding_sha256=profile.profile_binding_sha256,
            contract_sha256=contract.digest,
            idempotency_key="manual:other-run",
            from_date="2026-07-01",
            to_date=THROUGH,
            started_at="2026-07-19T05:00:30Z",
            maximum_attempts=3,
            lease_seconds=60,
        )

    recovered = repository.begin_run(
        profile_binding_sha256=profile.profile_binding_sha256,
        contract_sha256=contract.digest,
        idempotency_key="manual:crash-recovery",
        from_date="2026-07-01",
        to_date=THROUGH,
        started_at="2026-07-19T05:01:01Z",
        maximum_attempts=3,
        lease_seconds=60,
    )

    assert recovered.run_id == first.run_id
    assert recovered.attempt_count == 2
    with pytest.raises(BankSyncError, match="no longer current"):
        repository.fail_run(
            run_id=first.run_id,
            attempt_count=first.attempt_count,
            code="stale_worker_failure",
            finished_at="2026-07-19T05:01:02Z",
        )
    with sqlite3.connect(repository.path) as connection:
        issue = connection.execute(
            "SELECT code FROM sync_issues WHERE run_id=?",
            (first.run_id,),
        ).fetchone()
    assert issue == ("sync_lease_expired",)


def test_completed_run_exports_one_deterministic_signed_projection(tmp_path):
    engine, _transport, repository, _inbox, profile, contract = _stack(tmp_path)
    result = engine.run(through_date=THROUGH, initial_start_date="2026-07-01", now=NOW)
    key_path, public_key = _projection_key(tmp_path)

    first = export_projection(
        repository=repository,
        run_id=result.run_id,
        signing_key_path=key_path,
        output_path=tmp_path / "projection" / "first.zip",
    )
    second = export_projection(
        repository=repository,
        run_id=result.run_id,
        signing_key_path=key_path,
        output_path=tmp_path / "projection" / "second.zip",
    )
    verified = verify_projection_bundle(
        first.path.read_bytes(),
        expected_public_key_pem=public_key,
        expected_profile_binding_sha256=profile.profile_binding_sha256,
        expected_contract_sha256=contract.digest,
    )

    assert first.path.read_bytes() == second.path.read_bytes()
    assert first.projection_sha256 == second.projection_sha256 == verified.bundle_sha256
    assert first.account_count == 1
    assert first.transaction_count == 2
    assert verified.manifest["raw_bundle_id"] == result.bundle_id
    assert verified.manifest["reconciliation_sha256"] == result.reconciliation_sha256
    assert verified.manifest["source_write_capability"] is False
    assert verified.manifest["native_odoo_accounting_target"] is False
    assert verified.manifest["production_enabled"] is False
    assert b"synthetic-test-value" not in first.path.read_bytes()
    summary = repository.summary(profile_binding_sha256=profile.profile_binding_sha256)
    assert summary["last_run"]["projection_sha256"] == first.projection_sha256
    with sqlite3.connect(repository.path) as connection, pytest.raises(
        sqlite3.IntegrityError, match="immutable"
    ):
        connection.execute("UPDATE projection_exports SET projection_sha256=?", ("0" * 64,))


def test_overlap_projection_contains_reused_and_corrected_current_rows(tmp_path):
    scenario = _scenario()
    engine, _transport, repository, _inbox, profile, contract = _stack(tmp_path, scenario)
    engine.run(through_date=THROUGH, initial_start_date="2026-07-01", now=NOW)
    scenario["account"] = scenario["account"] | {"asOf": "2026-07-19"}
    scenario["controls"] = scenario["controls"] | {
        "credit": "320.00",
        "debit": "120.00",
        "rowCount": 3,
    }
    scenario["transactions"][1] = scenario["transactions"][1] | {
        "debit": "120.00",
        "updatedAt": "2026-07-19T04:00:00Z",
    }
    scenario["transactions"].append(
        {
            "accountId": "account-001",
            "bookingDate": "2026-07-14",
            "counterparty": "Synthetic correction",
            "credit": "20.00",
            "currency": "AMD",
            "debit": "0",
            "documentReference": "DOC-003",
            "id": "transaction-003",
            "purpose": "Backdated synthetic correction",
            "updatedAt": "2026-07-19T04:05:00Z",
            "valueDate": "2026-07-14",
        }
    )
    result = engine.run(
        through_date="2026-07-19",
        initial_start_date="2026-07-01",
        now=NOW + dt.timedelta(days=1),
    )
    key_path, public_key = _projection_key(tmp_path)
    receipt = export_projection(
        repository=repository,
        run_id=result.run_id,
        signing_key_path=key_path,
        output_path=tmp_path / "projection" / "overlap.zip",
    )
    verified = verify_projection_bundle(
        receipt.path.read_bytes(),
        expected_public_key_pem=public_key,
        expected_profile_binding_sha256=profile.profile_binding_sha256,
        expected_contract_sha256=contract.digest,
    )

    transactions = {item["payload"]["source_transaction_id"]: item for item in verified.transactions}
    assert set(transactions) == {"transaction-001", "transaction-002", "transaction-003"}
    assert transactions["transaction-001"]["payload"]["credit"] == "300.00"
    assert transactions["transaction-002"]["payload"]["debit"] == "120.00"
    assert len(verified.accounts) == 1
    assert verified.accounts[0]["payload"]["as_of"] == "2026-07-19"


def test_projection_rejects_trailing_bytes_and_wrong_approved_key(tmp_path):
    engine, _transport, repository, _inbox, profile, contract = _stack(tmp_path)
    result = engine.run(through_date=THROUGH, initial_start_date="2026-07-01", now=NOW)
    key_path, public_key = _projection_key(tmp_path)
    receipt = export_projection(
        repository=repository,
        run_id=result.run_id,
        signing_key_path=key_path,
        output_path=tmp_path / "projection" / "signed.zip",
    )

    with pytest.raises(ProjectionContractError) as trailing:
        verify_projection_bundle(
            receipt.path.read_bytes() + b"unlisted trailing content",
            expected_public_key_pem=public_key,
            expected_profile_binding_sha256=profile.profile_binding_sha256,
            expected_contract_sha256=contract.digest,
        )
    assert trailing.value.code == "projection_archive_noncanonical"

    other_key = Ed25519PrivateKey.generate().public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    with pytest.raises(ProjectionContractError) as wrong_key:
        verify_projection_bundle(receipt.path.read_bytes(), expected_public_key_pem=other_key)
    assert wrong_key.value.code == "projection_key_mismatch"


def test_projection_rejects_noncanonical_gzip_checksum_and_signature_framing(tmp_path):
    engine, _transport, repository, _inbox, _profile, _contract = _stack(tmp_path)
    result = engine.run(through_date=THROUGH, initial_start_date="2026-07-01", now=NOW)
    key_path, public_key = _projection_key(tmp_path)
    receipt = export_projection(
        repository=repository,
        run_id=result.run_id,
        signing_key_path=key_path,
        output_path=tmp_path / "projection" / "signed.zip",
    )
    payload = receipt.path.read_bytes()

    raw = b'{"canonical":true}\n'
    noncanonical_gzip = gzip.compress(raw, compresslevel=1, mtime=0)
    from a1_bank_readonly.projection_contract import _bounded_gunzip  # noqa: PLC0415

    with pytest.raises(ProjectionContractError) as gzip_error:
        _bounded_gunzip(
            noncanonical_gzip,
            expected={"raw_bytes": len(raw), "raw_sha256": hashlib.sha256(raw).hexdigest()},
        )
    assert gzip_error.value.code == "projection_data_noncanonical"

    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        checksum_lines = archive.read("checksums.sha256").splitlines(keepends=True)
        signature = archive.read("signature.ed25519")
    noncanonical_checksums = _rewrite_projection_bundle(
        payload,
        {"checksums.sha256": b"".join(reversed(checksum_lines))},
    )
    with pytest.raises(ProjectionContractError) as checksum_error:
        verify_projection_bundle(noncanonical_checksums, expected_public_key_pem=public_key)
    assert checksum_error.value.code == "projection_checksums_noncanonical"

    noncanonical_signature = _rewrite_projection_bundle(
        payload,
        {"signature.ed25519": signature[:-1] + b"A"},
    )
    with pytest.raises(ProjectionContractError) as signature_error:
        verify_projection_bundle(noncanonical_signature, expected_public_key_pem=public_key)
    assert signature_error.value.code == "projection_key_mismatch"


def test_v1_state_migrates_additively_but_old_runs_remain_unprojectable(tmp_path):
    engine, _transport, repository, _inbox, _profile, _contract = _stack(tmp_path)
    result = engine.run(through_date=THROUGH, initial_start_date="2026-07-01", now=NOW)
    with sqlite3.connect(repository.path) as connection:
        connection.execute("DROP TABLE projection_exports")
        connection.execute("DROP TABLE run_transaction_versions")
        connection.execute("DROP TABLE run_account_versions")
        connection.execute("UPDATE schema_metadata SET schema_version=1")

    migrated = BankSyncRepository(repository.path)
    with sqlite3.connect(migrated.path) as connection:
        assert connection.execute("SELECT schema_version FROM schema_metadata").fetchone() == (2,)
    with pytest.raises(BankSyncError) as unavailable:
        migrated.projection_snapshot(run_id=result.run_id)
    assert unavailable.value.code == "projection_history_unavailable"


def test_account_corrections_require_a_strictly_newer_as_of_date(tmp_path):
    scenario = _scenario()
    engine, _transport, repository, _inbox, profile, _contract = _stack(tmp_path, scenario)
    engine.run(through_date=THROUGH, initial_start_date="2026-07-01", now=NOW)
    scenario["account"] = scenario["account"] | {"available": "1149.00"}

    with pytest.raises(BankSyncError) as ambiguous:
        engine.run(
            through_date=THROUGH,
            initial_start_date="2026-07-01",
            idempotency_key="manual:account-same-date-correction",
            now=NOW + dt.timedelta(days=1),
        )
    assert ambiguous.value.code == "account_version_ambiguous"
    assert repository.cursor(profile_binding_sha256=profile.profile_binding_sha256) == THROUGH


def test_connector_and_odoo_addon_share_the_exact_projection_protocol():
    connector = ROOT / "connectors" / "a1_bank_readonly" / "a1_bank_readonly" / "projection_contract.py"
    addon = ROOT / "addons_a1" / "a1_suite_dynamic_cashflow" / "lib" / "projection_contract.py"
    assert connector.read_bytes() == addon.read_bytes()


def _runtime_credential(profile, *, token: str = "synthetic-test-value") -> dict:
    return {
        "authentication_method": profile.authentication_method,
        "credential_reference": profile.secret_reference,
        "headers": {"Authorization": f"Bearer {token}"},
        "profile_binding_sha256": profile.profile_binding_sha256,
        "schema_version": 1,
    }


def test_explicit_sandbox_launcher_is_reconciled_audited_and_value_free(tmp_path):
    certificate = b"synthetic-certificate-for-path-binding\n"
    private_key = b"synthetic-private-key-for-path-binding\n"
    onboarding = _onboarding_payload()
    onboarding["network"]["mtls_client_certificate_sha256"] = hashlib.sha256(certificate).hexdigest()
    _engine, _transport, _repository, _inbox, profile, _contract = _stack(
        tmp_path,
        onboarding_payload=onboarding,
    )
    credential_path = _owner_json(tmp_path / "runtime-credential.json", _runtime_credential(profile))
    certificate_path = tmp_path / "client-certificate.pem"
    certificate_path.write_bytes(certificate)
    certificate_path.chmod(0o400)
    private_key_path = tmp_path / "client-private-key.pem"
    private_key_path.write_bytes(private_key)
    private_key_path.chmod(0o400)
    audit_dir = tmp_path / "audit"
    audit_dir.mkdir(mode=0o700)
    transport = FakeTransport(_scenario())

    result = run_certified_sandbox_sync(
        onboarding_path=tmp_path / "onboarding.json",
        contract_path=tmp_path / "contract.json",
        state_path=tmp_path / "state" / "bank.sqlite3",
        inbox_path=tmp_path / "inbox",
        signing_key_path=tmp_path / "inbox-key.pem",
        credential_path=credential_path,
        audit_log_path=audit_dir / "launcher.jsonl",
        through_date=THROUGH,
        initial_start_date="2026-07-01",
        client_certificate_path=certificate_path,
        client_private_key_path=private_key_path,
        transport=transport,
        now=NOW,
    )

    assert result.status == "PASS_BANK_SANDBOX_SYNC_COMPLETE"
    assert result.account_versions_inserted == 1
    assert result.transaction_versions_inserted == 2
    assert result.production_enabled is False
    assert result.source_write_capability is False
    assert result.credential_values_emitted is False
    audit_lines = (audit_dir / "launcher.jsonl").read_text(encoding="ascii").splitlines()
    assert [json.loads(line)["outcome"] for line in audit_lines] == ["started", "complete"]
    for path in (audit_dir / "launcher.jsonl", tmp_path / "state" / "bank.sqlite3"):
        assert b"synthetic-test-value" not in path.read_bytes()
    assert not any(
        b"synthetic-test-value" in path.read_bytes()
        for path in (tmp_path / "inbox").rglob("*")
        if path.is_file()
    )
    assert transport.calls
    assert all(call["path"] in {"/bank/v1/accounts", "/bank/v1/transactions"} for call in transport.calls)


def test_runtime_credential_is_redacted_and_exact_profile_bound(tmp_path):
    certificate = b"certificate\n"
    onboarding = _onboarding_payload()
    onboarding["network"]["mtls_client_certificate_sha256"] = hashlib.sha256(certificate).hexdigest()
    _engine, _transport, _repository, _inbox, profile, _contract = _stack(
        tmp_path,
        onboarding_payload=onboarding,
    )
    credential_path = _owner_json(tmp_path / "runtime-credential.json", _runtime_credential(profile))
    certificate_path = tmp_path / "certificate.pem"
    certificate_path.write_bytes(certificate)
    certificate_path.chmod(0o600)
    private_key_path = tmp_path / "private-key.pem"
    private_key_path.write_text("private-key\n", encoding="ascii")
    private_key_path.chmod(0o600)

    loaded = load_runtime_credential(
        credential_path,
        profile=profile,
        client_certificate_path=certificate_path,
        client_private_key_path=private_key_path,
    )

    assert repr(loaded) == "BankRuntimeCredential(<redacted>)"
    assert "synthetic-test-value" not in repr(loaded)
    altered = _runtime_credential(profile)
    altered["profile_binding_sha256"] = "f" * 64
    _owner_json(credential_path, altered)
    with pytest.raises(BankSyncError) as mismatch:
        load_runtime_credential(
            credential_path,
            profile=profile,
            client_certificate_path=certificate_path,
            client_private_key_path=private_key_path,
        )
    assert mismatch.value.code == "runtime_credential_invalid"


@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        (lambda body: body["headers"].update({"X-Api-Key": "secret-value"}), "runtime_credential_invalid"),
        (lambda body: body.update(headers={}), "runtime_credential_invalid"),
        (lambda body: body.update(authentication_method="oauth2_client_credentials"), "runtime_credential_invalid"),
    ],
)
def test_runtime_credential_rejects_header_or_auth_drift(tmp_path, mutate, code):
    certificate = b"certificate\n"
    onboarding = _onboarding_payload()
    onboarding["network"]["mtls_client_certificate_sha256"] = hashlib.sha256(certificate).hexdigest()
    _engine, _transport, _repository, _inbox, profile, _contract = _stack(
        tmp_path,
        onboarding_payload=onboarding,
    )
    payload = _runtime_credential(profile)
    mutate(payload)
    credential_path = _owner_json(tmp_path / "runtime-credential.json", payload)
    certificate_path = tmp_path / "certificate.pem"
    certificate_path.write_bytes(certificate)
    certificate_path.chmod(0o600)
    private_key_path = tmp_path / "private-key.pem"
    private_key_path.write_text("private-key\n", encoding="ascii")
    private_key_path.chmod(0o600)

    with pytest.raises(BankSyncError) as rejected:
        load_runtime_credential(
            credential_path,
            profile=profile,
            client_certificate_path=certificate_path,
            client_private_key_path=private_key_path,
        )
    assert rejected.value.code == code


def test_runtime_credential_rejects_exposed_symlink_and_certificate_drift(tmp_path):
    certificate = b"certificate\n"
    onboarding = _onboarding_payload()
    onboarding["network"]["mtls_client_certificate_sha256"] = hashlib.sha256(certificate).hexdigest()
    _engine, _transport, _repository, _inbox, profile, _contract = _stack(
        tmp_path,
        onboarding_payload=onboarding,
    )
    target = _owner_json(tmp_path / "target.json", _runtime_credential(profile))
    symlink = tmp_path / "credential.json"
    os.symlink(target, symlink)
    private_key_path = tmp_path / "private-key.pem"
    private_key_path.write_text("private-key\n", encoding="ascii")
    private_key_path.chmod(0o600)
    certificate_path = tmp_path / "certificate.pem"
    certificate_path.write_text("changed\n", encoding="ascii")
    certificate_path.chmod(0o600)

    with pytest.raises(BankSyncError) as symbolic:
        load_runtime_credential(
            symlink,
            profile=profile,
            client_certificate_path=certificate_path,
            client_private_key_path=private_key_path,
        )
    assert symbolic.value.code == "runtime_file_unavailable"

    with pytest.raises(BankSyncError) as changed:
        load_runtime_credential(
            target,
            profile=profile,
            client_certificate_path=certificate_path,
            client_private_key_path=private_key_path,
        )
    assert changed.value.code == "mtls_certificate_mismatch"


def test_mtls_transport_loads_only_the_exact_owner_only_identity(tmp_path):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "A1 synthetic bank client")])
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(NOW - dt.timedelta(days=1))
        .not_valid_after(NOW + dt.timedelta(days=30))
        .sign(key, hashes.SHA256())
    )
    certificate_path = tmp_path / "client-certificate.pem"
    certificate_path.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    certificate_path.chmod(0o400)
    private_key_path = tmp_path / "client-private-key.pem"
    private_key_path.write_bytes(
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    private_key_path.chmod(0o400)
    expected = hashlib.sha256(certificate_path.read_bytes()).hexdigest()

    transport = UrllibGetTransport(
        tls_minimum="TLSv1.3",
        client_certificate_path=certificate_path,
        client_private_key_path=private_key_path,
        expected_certificate_sha256=expected,
    )

    assert callable(transport.get)
    assert not any(hasattr(transport, method) for method in ("post", "put", "patch", "delete"))
    with pytest.raises(BankSyncError) as mismatch:
        UrllibGetTransport(
            tls_minimum="TLSv1.3",
            client_certificate_path=certificate_path,
            client_private_key_path=private_key_path,
            expected_certificate_sha256="f" * 64,
        )
    assert mismatch.value.code == "mtls_certificate_mismatch"


def test_sandbox_cli_requires_an_explicit_network_approval(capsys):
    result = bank_cli_main(
        [
            "sync-sandbox",
            "--onboarding",
            "/private/unused-onboarding.json",
            "--contract",
            "/private/unused-contract.json",
            "--state",
            "/private/unused-state.sqlite3",
            "--inbox",
            "/private/unused-inbox",
            "--signing-key",
            "/private/unused-signing.pem",
            "--credential-file",
            "/private/unused-credential.json",
            "--audit-log",
            "/private/unused-audit.jsonl",
            "--through-date",
            THROUGH,
            "--initial-start-date",
            "2026-07-01",
        ]
    )

    assert result == 1
    output = json.loads(capsys.readouterr().out)
    assert output == {
        "reason": "--approve-networked-sandbox-sync is required",
        "status": "FAIL_CLOSED",
    }


def test_sandbox_systemd_unit_is_explicit_secret_file_bound_and_network_denied_by_default():
    service = (ROOT / "packaging/systemd/a1-suite-ameriabank-sandbox-cert.service").read_text(
        encoding="utf-8"
    )
    environment = (ROOT / "packaging/systemd/a1-suite-ameriabank-sandbox-cert.env.example").read_text(
        encoding="utf-8"
    )
    mtls = (ROOT / "packaging/systemd/a1-suite-ameriabank-sandbox-cert-mtls.conf.example").read_text(
        encoding="utf-8"
    )

    assert "--systemd-credentials --approve-networked-sandbox-sync" in service
    assert "LoadCredential=bank-runtime:" in service
    assert "LoadCredential=inbox-signing-key:" in service
    assert "IPAddressDeny=any" in service
    assert "IPAddressAllow=localhost" in service
    assert "[Install]" not in service
    assert "PRODUCTION_ENABLED" not in service
    assert "TOKEN=" not in service + environment
    assert "SECRET=" not in service + environment
    assert "PASSWORD=" not in service + environment
    assert "LoadCredential=client-certificate:" in mtls
    assert "LoadCredential=client-private-key:" in mtls
    assert "IPAddressAllow=203.0.113.10/32" in mtls
