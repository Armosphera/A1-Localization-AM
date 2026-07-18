from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CONNECTOR_ROOT = ROOT / "connectors/a1_armsoft_mirror"
sys.path.insert(0, str(CONNECTOR_ROOT))

from a1_armsoft_mirror import (  # noqa: E402
    AccountantApiClient,
    AccountantApiContract,
    AccountantApiProfile,
    ApiKeySecret,
    AuthorizationError,
    ContractError,
    HttpResponse,
    ReconciliationError,
    SourceError,
    compare_hybrid_controls,
    require_hybrid_reconciliation,
)

from scripts.validate_armsoft_online_api import validate  # noqa: E402

SESSION_ID = "11111111-1111-4111-8111-111111111111"
API_KEY = "synthetic-api-key-that-is-not-real"


class FakeTransport:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls: list[dict] = []

    def request(
        self,
        *,
        method: str,
        url: str,
        headers: Mapping[str, str],
        body: bytes | None,
        timeout_seconds: int,
        maximum_response_bytes: int,
    ) -> HttpResponse:
        self.calls.append(
            {
                "method": method,
                "url": url,
                "headers": dict(headers),
                "body": body,
                "timeout_seconds": timeout_seconds,
                "maximum_response_bytes": maximum_response_bytes,
            }
        )
        if not self.responses:
            raise AssertionError("unexpected synthetic HTTP request")
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        return response


def _response(payload, status: int = 200) -> HttpResponse:
    if isinstance(payload, bytes):
        body = payload
    else:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
    return HttpResponse(status=status, headers={}, body=body)


def _page(rows, *, has_more: bool = False, session_id: str = SESSION_ID) -> HttpResponse:
    return _response({"id": session_id, "hasMore": has_more, "data": rows})


def _material(identifier: int = 1, **extra) -> dict:
    return {
        "id": identifier,
        "code": f"M-{identifier}",
        "name": f"Material {identifier}",
        "unitMeasure": "հատ",
        "lastModifyDate": "2026-07-17T10:00:00Z",
        "isClosed": False,
        **extra,
    }


@pytest.fixture()
def contract() -> AccountantApiContract:
    return AccountantApiContract.load()


def _profile(contract: AccountantApiContract, *, datasets=("materials", "partners", "storages"), **changes):
    values = {
        "profile_id": "synthetic-accountant9-profile",
        "profile_generation": 1,
        "source_company_code": "SYNTHETIC-COMPANY",
        "source_product": "Armsoft Accountant",
        "source_edition": "Accountant 9",
        "source_version": "9.0.0",
        "source_build": "SYNTHETIC-BUILD-1",
        "expected_version_response": "9.0.0",
        "api_base_url": contract.base_url,
        "openapi_sha256": contract.openapi_sha256,
        "online_contract_sha256": contract.digest,
        "credential_id": "synthetic-accountant9-key",
        "language": "hy-AM",
        "enabled_datasets": tuple(datasets),
        "page_size": 1000,
        "maximum_pages": 10,
        "maximum_rows_per_dataset": 100,
        "maximum_response_bytes": 1024 * 1024,
        "timeout_seconds": 10,
        "maximum_retries": 2,
        "overlap_seconds": 86_400,
        "maximum_window_days": 366,
        "full_baseline_interval_days": 7,
        "naive_timestamp_utc_offset_minutes": 240,
    }
    values.update(changes)
    return AccountantApiProfile(**values)


def _client(contract, transport, *, datasets=("materials", "partners", "storages"), **profile_changes):
    profile = _profile(contract, datasets=datasets, **profile_changes)
    return AccountantApiClient(
        contract=contract,
        profile=profile,
        secret=ApiKeySecret(profile.credential_id, API_KEY),
        transport=transport,
        sleep=lambda _seconds: None,
        monotonic=lambda: 1.0,
    )


def _write_owner_file(path: Path, payload: bytes) -> Path:
    path.write_bytes(payload)
    path.chmod(0o600)
    return path


def test_online_contract_is_checksummed_and_exposes_only_expected_read_operations(contract):
    assert contract.openapi_sha256 == "0f3c0bb318830f5ff4992f10bb0c2e59605df13e3c406f51f3a4df1f0a79240a"
    assert len(contract.operations) == 13
    assert contract.maximum_requested_page_size == 1000
    assert contract.maximum_response_page_rows == 5000
    assert {operation.method for operation in contract.operations.values()} <= {"GET", "POST"}
    assert all("delete" not in operation.path and "update" not in operation.path for operation in contract.operations.values())
    assert contract.operations["partners"].projection_fields == (
        "id",
        "code",
        "name",
        "fullName",
        "taxCode",
        "group",
        "groupName",
        "vatPayer",
        "status",
        "lastChange",
        "isClosed",
    )


def test_online_candidate_repository_validator_passes():
    assert validate() == []


def test_online_contract_rejects_a_write_path_even_with_a_matching_digest(tmp_path):
    source = CONNECTOR_ROOT / "online_contract_lock.json"
    payload = json.loads(source.read_text(encoding="utf-8"))
    payload["operations"]["materials"]["path"] = "/v1/directories/materials"
    lock = tmp_path / "candidate.json"
    raw = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode()
    lock.write_bytes(raw)
    checksum = tmp_path / "candidate.sha256"
    checksum.write_text(f"{hashlib.sha256(raw).hexdigest()}  {lock.name}\n", encoding="ascii")

    with pytest.raises(ContractError, match="allowlist operation materials drifted"):
        AccountantApiContract.load(lock, checksum)


def test_version_probe_is_unauthenticated_and_data_calls_are_authenticated(contract):
    transport = FakeTransport(
        [
            _response("9.0.0"),
            _page([_material(1)], has_more=True),
            _page([_material(2)]),
            _response({"closed": True}),
        ]
    )
    client = _client(contract, transport)

    bundle = client.fetch_dataset(
        "materials",
        {"showAlsoClosed": True},
        extraction_id="synthetic-fetch-1",
        fetched_at="2026-07-17T12:00:00Z",
    )

    assert "apiKey" not in transport.calls[0]["headers"]
    assert all(call["headers"].get("apiKey") == API_KEY for call in transport.calls[1:])
    assert [call["url"].removeprefix(contract.base_url) for call in transport.calls] == [
        "/api/Version",
        "/v1/directories/materials/list",
        "/v1/directories/materials/list/nextpage",
        "/v1/directories/materials/list/nextpage",
    ]
    assert json.loads(transport.calls[2]["body"]) == {"close": False, "id": SESSION_ID}
    assert json.loads(transport.calls[3]["body"]) == {"close": True, "id": SESSION_ID}
    assert bundle.session_closed is True
    assert bundle.publication_eligible is False
    assert [row.values["id"] for row in bundle.rows] == [1, 2]
    assert bundle.proposed_cursor == "2026-07-17T10:00:00Z"


def test_additive_response_fields_are_preserved_only_in_raw_evidence(contract):
    transport = FakeTransport(
        [
            _response("9.0.0"),
            _page([_material(1, futureVendorField="new-compatible-field")]),
            _response({"closed": True}),
        ]
    )
    bundle = _client(contract, transport).fetch_dataset("materials")

    assert "futureVendorField" not in bundle.rows[0].values
    assert b"futureVendorField" in bundle.pages[0].raw_body
    assert bundle.pages[0].response_sha256 == hashlib.sha256(bundle.pages[0].raw_body).hexdigest()


def test_vendor_documented_naive_timestamp_is_normalized_by_explicit_profile_offset(contract):
    transport = FakeTransport(
        [
            _response("9.0.0"),
            _page([_material(1, lastModifyDate="2026-07-17T10:00:00")]),
            _response({"closed": True}),
        ]
    )

    bundle = _client(contract, transport, naive_timestamp_utc_offset_minutes=240).fetch_dataset("materials")

    assert bundle.proposed_cursor == "2026-07-17T06:00:00Z"


def test_server_may_return_more_rows_than_requested_but_remains_bounded(contract):
    rows = [_material(identifier) for identifier in range(1, 1002)]
    transport = FakeTransport([_response("9.0.0"), _page(rows), _response({"closed": True})])

    bundle = _client(contract, transport, maximum_rows_per_dataset=2000).fetch_dataset("materials")

    assert json.loads(transport.calls[1]["body"])["pageSize"] == 1000
    assert len(bundle.rows) == 1001


def test_partner_projection_drops_personal_and_contact_fields(contract):
    partner = {
        "id": 7,
        "code": "P-7",
        "name": "Synthetic Supplier",
        "taxCode": "00000000",
        "lastChange": "2026-07-17T10:00:00Z",
        "isClosed": False,
        "passportNumber": "SYNTHETIC-PASSPORT",
        "socialCardNumber": "SYNTHETIC-SOCIAL",
        "phoneNumber": "+000000000",
        "email": "synthetic@example.invalid",
        "legalAddress": "Synthetic address",
    }
    transport = FakeTransport([_response("9.0.0"), _page([partner]), _response({})])

    bundle = _client(contract, transport).fetch_dataset("partners")

    assert set(bundle.rows[0].values).isdisjoint(contract.forbidden_projection_fields)
    assert bundle.rows[0].values["taxCode"] == "00000000"
    assert b"passportNumber" in bundle.pages[0].raw_body


def test_duplicate_strict_identity_is_rejected_and_session_is_closed(contract):
    transport = FakeTransport(
        [_response("9.0.0"), _page([_material(1), _material(1)]), _response({"closed": True})]
    )

    with pytest.raises(SourceError, match="duplicate exact identity"):
        _client(contract, transport).fetch_dataset("materials")

    assert json.loads(transport.calls[-1]["body"])["close"] is True


def test_missing_required_row_field_is_schema_drift_and_closes_session(contract):
    row = _material(1)
    del row["unitMeasure"]
    transport = FakeTransport([_response("9.0.0"), _page([row]), _response({})])

    with pytest.raises(SourceError, match="row schema drifted"):
        _client(contract, transport).fetch_dataset("materials")

    assert json.loads(transport.calls[-1]["body"]) == {"close": True, "id": SESSION_ID}


def test_partial_pagination_failure_closes_the_server_session_without_publishing(contract):
    transport = FakeTransport(
        [
            _response("9.0.0"),
            _page([_material(1)], has_more=True),
            _response(b"not-json"),
            _response({"closed": True}),
        ]
    )

    with pytest.raises(SourceError, match="strict JSON"):
        _client(contract, transport).fetch_dataset("materials")

    assert json.loads(transport.calls[-1]["body"]) == {"close": True, "id": SESSION_ID}


def test_malformed_and_oversized_responses_fail_closed(contract):
    malformed = FakeTransport([_response(b"{"), _response(b"{")])
    with pytest.raises(SourceError):
        _client(contract, malformed, maximum_retries=0).verify_version()

    oversized = FakeTransport([HttpResponse(200, {}, b"x" * 1025)])
    with pytest.raises(SourceError, match="size limit"):
        _client(contract, oversized, maximum_response_bytes=1024, maximum_retries=0).verify_version()

    nonfinite = FakeTransport([_response(b"NaN")])
    with pytest.raises(SourceError, match="strict JSON"):
        _client(contract, nonfinite, maximum_retries=0).verify_version()


def test_unauthorized_response_is_not_retried_and_never_exposes_the_key(contract):
    transport = FakeTransport([_response({"error": API_KEY}, status=401)])
    client = _client(contract, transport)

    with pytest.raises(AuthorizationError) as caught:
        client.verify_version()

    assert len(transport.calls) == 1
    assert API_KEY not in str(caught.value)
    assert API_KEY not in repr(client)
    assert API_KEY not in repr(client._secret)


def test_retryable_statuses_use_a_bounded_retry_budget(contract):
    transport = FakeTransport([_response({}, status=429), _response({}, status=503), _response("9.0.0")])

    assert _client(contract, transport, maximum_retries=2).verify_version() == "9.0.0"
    assert len(transport.calls) == 3

    exhausted = FakeTransport([_response({}, status=503), _response({}, status=503)])
    with pytest.raises(SourceError, match="retry budget"):
        _client(contract, exhausted, maximum_retries=1).verify_version()


def test_transport_exception_is_retried_without_leaking_its_message(contract):
    transport = FakeTransport([SourceError(f"do not leak {API_KEY}"), SourceError("still down")])

    with pytest.raises(SourceError, match="bounded retries") as caught:
        _client(contract, transport, maximum_retries=1).verify_version()

    assert API_KEY not in str(caught.value)


def test_exact_version_and_contract_binding_are_mandatory(contract):
    mismatch = FakeTransport([_response("9.0.1")])
    with pytest.raises(ContractError, match="version response"):
        _client(contract, mismatch).verify_version()

    profile = _profile(contract, openapi_sha256="0" * 64)
    with pytest.raises(ContractError, match="exact API contract"):
        AccountantApiClient(
            contract=contract,
            profile=profile,
            secret=ApiKeySecret(profile.credential_id, API_KEY),
            transport=FakeTransport([]),
        )


def test_owner_only_profile_and_secret_loaders_enforce_shape_and_redaction(contract, tmp_path):
    profile = _profile(contract)
    payload = {
        "schema_version": 1,
        "profile_id": profile.profile_id,
        "profile_generation": profile.profile_generation,
        "source_company_code": profile.source_company_code,
        "source_product": profile.source_product,
        "source_edition": profile.source_edition,
        "source_version": profile.source_version,
        "source_build": profile.source_build,
        "expected_version_response": profile.expected_version_response,
        "api_base_url": profile.api_base_url,
        "openapi_sha256": profile.openapi_sha256,
        "online_contract_sha256": profile.online_contract_sha256,
        "credential_id": profile.credential_id,
        "language": profile.language,
        "enabled_datasets": list(profile.enabled_datasets),
        "page_size": profile.page_size,
        "maximum_pages": profile.maximum_pages,
        "maximum_rows_per_dataset": profile.maximum_rows_per_dataset,
        "maximum_response_bytes": profile.maximum_response_bytes,
        "timeout_seconds": profile.timeout_seconds,
        "maximum_retries": profile.maximum_retries,
        "overlap_seconds": profile.overlap_seconds,
        "maximum_window_days": profile.maximum_window_days,
        "full_baseline_interval_days": profile.full_baseline_interval_days,
        "naive_timestamp_utc_offset_minutes": profile.naive_timestamp_utc_offset_minutes,
        "approved_read_only": True,
        "automatic_failover": False,
        "native_odoo_accounting_writes": False,
        "network_exposed": False,
        "source_writes": False,
    }
    profile_path = _write_owner_file(
        tmp_path / "profile.json", (json.dumps(payload, sort_keys=True) + "\n").encode()
    )
    secret_path = _write_owner_file(
        tmp_path / "secret.json",
        (json.dumps({"credential_id": profile.credential_id, "api_key": API_KEY}) + "\n").encode(),
    )

    loaded_profile = AccountantApiProfile.load(profile_path, contract=contract)
    loaded_secret = ApiKeySecret.load(secret_path)

    assert loaded_profile.digest == profile.digest
    assert API_KEY not in repr(loaded_secret)
    secret_path.chmod(0o644)
    with pytest.raises(ContractError, match="mode 0600"):
        ApiKeySecret.load(secret_path)


def test_arbitrary_parameters_and_write_routes_cannot_be_expressed(contract):
    client = _client(contract, FakeTransport([]))

    with pytest.raises(ContractError, match="parameter is outside"):
        client.fetch_dataset("materials", {"password": "no"})

    with pytest.raises(ContractError, match="operation allowlist"):
        client._request(
            method="POST",
            path="/v1/directories/materials",
            request_payload={},
            authenticated=True,
        )


def test_incremental_plans_apply_overlap_and_require_periodic_full_controls(contract):
    client = _client(contract, FakeTransport([]), datasets=("materials", "transactions", "partner_balances"))

    assert dict(
        client.plan_incremental_parameters(
            "materials", cursor="2026-07-17T12:00:00Z", through_date="2026-07-17"
        )
    ) == {"lastModifiedDate": "2026-07-16T12:00:00Z", "showAlsoClosed": True}
    assert dict(
        client.plan_incremental_parameters(
            "transactions", cursor="2026-07-17", through_date="2026-07-18"
        )
    ) == {"startDate": "2026-07-16", "endDate": "2026-07-18"}
    assert dict(
        client.plan_incremental_parameters(
            "partner_balances", cursor=None, through_date="2026-07-18"
        )
    ) == {"date": "2026-07-18"}
    with pytest.raises(ContractError, match="bounded orchestration chunks"):
        client.plan_incremental_parameters(
            "transactions",
            cursor=None,
            through_date="2026-07-18",
            initial_start_date="2020-01-01",
        )


def test_control_report_duplicate_rows_are_preserved_as_a_multiset(contract):
    transaction = {
        "isn": SESSION_ID,
        "date": "2026-07-17",
        "documentNumber": "SYNTHETIC-1",
        "type": 1,
        "debitAccount": "2111",
        "creditAccount": "5211",
        "amount": 100,
        "currencyAmount": 100,
    }
    transport = FakeTransport(
        [_response("9.0.0"), _page([transaction, transaction]), _response({"closed": True})]
    )

    bundle = _client(contract, transport, datasets=("transactions",)).fetch_dataset(
        "transactions", {"startDate": "2026-07-17", "endDate": "2026-07-17"}
    )

    assert len(bundle.rows) == 2
    assert all(row.business_identity_sha256 is None for row in bundle.rows)
    assert len({row.source_position for row in bundle.rows}) == 2
    assert bundle.rows[0].content_sha256 == bundle.rows[1].content_sha256


def test_non_paginated_storage_directory_uses_get_and_minimizes_fields(contract):
    transport = FakeTransport(
        [
            _response("9.0.0"),
            _response([{"code": "01", "name": "Main", "isClosed": False, "address": "private"}]),
        ]
    )

    bundle = _client(contract, transport).fetch_dataset("storages")

    assert transport.calls[1]["method"] == "GET"
    assert transport.calls[1]["body"] is None
    assert bundle.session_closed is True
    assert dict(bundle.rows[0].values) == {"code": "01", "name": "Main", "isClosed": False}


def test_hybrid_controls_require_exact_keys_and_bounded_numeric_tolerances():
    passed = compare_hybrid_controls(
        {"row_count": 10, "supplier_balance": Decimal("192000.00"), "schema": "v1"},
        {"row_count": 10, "supplier_balance": Decimal("192000.40"), "schema": "v1"},
        tolerances={"supplier_balance": Decimal("0.50")},
    )
    assert passed.passed is True
    require_hybrid_reconciliation(passed)

    mismatch = compare_hybrid_controls(
        {"row_count": 10, "supplier_balance": Decimal("192000.00")},
        {"row_count": 11, "supplier_balance": Decimal("192000.00"), "invoice_total": 1},
    )
    assert mismatch.passed is False
    assert mismatch.missing_from_candidate == ("invoice_total",)
    with pytest.raises(ReconciliationError, match="publication remains blocked"):
        require_hybrid_reconciliation(mismatch)


def test_hybrid_controls_reject_unknown_tolerance_and_nonfinite_values():
    with pytest.raises(ContractError, match="tolerance keys"):
        compare_hybrid_controls({"rows": 1}, {"rows": 1}, tolerances={"other": Decimal("0")})
    with pytest.raises(ContractError, match="non-finite"):
        compare_hybrid_controls({"rows": Decimal("NaN")}, {"rows": Decimal("1")})
