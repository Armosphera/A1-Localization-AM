from __future__ import annotations

import json
from pathlib import Path

import pytest
from a1_armsoft_mirror import (
    AccountantApiClient,
    AccountantApiContract,
    AccountantApiProfile,
    AccountantDocumentDetailClient,
    AccountantDocumentDetailContract,
    AccountantDocumentDetailProfile,
    ApiKeySecret,
    ContractError,
    HttpResponse,
    ImmutableApiInbox,
    SourceError,
    VerifiedDocumentDetailStager,
    generate_online_inbox_keypair,
)

DOCUMENT_ISN = "11111111-2222-4333-8444-555555555555"
OTHER_DOCUMENT_ISN = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
API_KEY = "synthetic-api-key-value"


class FakeTransport:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def request(self, **kwargs) -> HttpResponse:
        self.requests.append(kwargs)
        if not self.responses:
            raise AssertionError("unexpected synthetic API request")
        return self.responses.pop(0)


def _response(value) -> HttpResponse:
    return HttpResponse(
        status=200,
        headers={},
        body=json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode(),
    )


def _base_profile(contract: AccountantApiContract) -> AccountantApiProfile:
    return AccountantApiProfile(
        profile_id="synthetic-accountant9-profile",
        profile_generation=1,
        source_company_code="SYNTHETIC-COMPANY",
        source_product="Armsoft Accountant",
        source_edition="Accountant 9",
        source_version="9.0.0",
        source_build="SYNTHETIC-BUILD-1",
        expected_version_response="9.0.0",
        api_base_url=contract.base_url,
        openapi_sha256=contract.openapi_sha256,
        online_contract_sha256=contract.digest,
        credential_id="synthetic-accountant9-key",
        language="hy-AM",
        enabled_datasets=("documents",),
        page_size=1000,
        maximum_pages=10,
        maximum_rows_per_dataset=100,
        maximum_response_bytes=1024 * 1024,
        timeout_seconds=10,
        maximum_retries=0,
        overlap_seconds=86_400,
        maximum_window_days=366,
        full_baseline_interval_days=7,
        naive_timestamp_utc_offset_minutes=240,
    )


def _detail_profile(
    base: AccountantApiProfile,
    contract: AccountantDocumentDetailContract,
    *,
    routes=None,
) -> AccountantDocumentDetailProfile:
    return AccountantDocumentDetailProfile(
        profile_id=base.profile_id,
        profile_generation=1,
        base_profile_sha256=base.digest,
        document_contract_sha256=contract.digest,
        document_type_routes=routes
        or {
            "42": "storage_input_order",
            "43": "memorial_order",
            "44": "payment_order",
        },
        maximum_lines_per_document=100,
    )


def _runtime(responses, *, routes=None):
    online = AccountantApiContract.load()
    base = _base_profile(online)
    detail = AccountantDocumentDetailContract.load(base_profile=base)
    profile = _detail_profile(base, detail, routes=routes)
    transport = FakeTransport(responses)
    api_client = AccountantApiClient(
        contract=online,
        profile=base,
        secret=ApiKeySecret(base.credential_id, API_KEY),
        transport=transport,
        sleep=lambda _seconds: None,
        monotonic=lambda: 1.0,
    )
    client = AccountantDocumentDetailClient(
        api_client=api_client,
        contract=detail,
        profile=profile,
    )
    return base, detail, profile, client, transport


def _storage_input_order(*, document_isn: str = DOCUMENT_ISN, duplicate_row_id: bool = False):
    second_row_id = 91 if duplicate_row_id else 92
    return {
        "isn": document_isn.upper(),
        "date": "2026-04-10",
        "documentNumber": "SYN-INPUT-001",
        "state": 2,
        "currency": "AMD",
        "totalAmount": 224000,
        "supplierCode": "SYN-SUPPLIER",
        "supplierName": "Synthetic Supplier",
        "supplierAccount": "5211",
        "storage": "MAIN",
        "materialsList": [
            {
                "rowId": 91,
                "rowNumber": 1,
                "id": 10013,
                "code": "SYN-ITEM-001",
                "name": "Synthetic packaged item",
                "unitAbbreviation": "box",
                "quantity": 6,
                "price": 32000,
                "amount": 192000,
                "vat": False,
                "account": "2111",
            },
            {
                "rowId": second_row_id,
                "rowNumber": 2,
                "id": 10014,
                "code": "10014",
                "name": "Synthetic second item",
                "unitAbbreviation": "box",
                "quantity": 1,
                "price": 32000,
                "amount": 32000,
                "vat": False,
                "account": "2111",
            },
        ],
    }


def _memorial_order():
    return {
        "isn": DOCUMENT_ISN,
        "date": "2026-04-10",
        "documentNumber": "MO-1",
        "state": 2,
        "currency": "AMD",
        "amount": 384000,
        "transactionsList": [
            {"debitAccount": "2111", "creditAccount": "5211", "amount": 192000},
            {"debitAccount": "2111", "creditAccount": "5211", "amount": 192000},
        ],
    }


def _owner_directory(path: Path) -> Path:
    path.mkdir(mode=0o700)
    path.chmod(0o700)
    return path


def test_document_detail_contract_is_complete_and_fail_closed():
    online = AccountantApiContract.load()
    base = _base_profile(online)
    contract = AccountantDocumentDetailContract.load(base_profile=base)

    assert len(contract.operations) == 8
    assert contract.openapi_sha256 == online.openapi_sha256
    assert contract.base_online_contract_sha256 == online.digest
    assert sum(item.disposition == "exact-lines" for item in contract.operations.values()) == 6
    assert contract.operations["memorial_order"].disposition == "requires-review"
    assert contract.operations["payment_order"].disposition == "header-only"
    assert contract.operations["storage_input_order"].line_identity_fields == ("rowId",)


def test_exact_document_line_hydration_uses_source_row_id_and_read_only_get():
    _base, detail, profile, client, transport = _runtime([_response("9.0.0"), _response(_storage_input_order())])

    hydration = client.fetch(
        42,
        DOCUMENT_ISN.upper(),
        extraction_id="document-synthetic-input-001",
        fetched_at="2026-07-20T05:00:00Z",
    )

    assert hydration.disposition == "exact-lines"
    assert hydration.line_count == 2
    assert hydration.issues == ()
    assert hydration.publication_eligible is False
    assert hydration.mirror_projection_eligible is False
    assert hydration.source_bundle.contract_sha256 == detail.digest
    assert hydration.source_bundle.profile_sha256 == profile.digest
    assert len(hydration.source_bundle.rows) == 3
    line = hydration.source_bundle.rows[1]
    assert line.business_identity_sha256 is not None
    assert line.values["documentIsn"] == DOCUMENT_ISN
    assert line.values["documentNumber"] == "SYN-INPUT-001"
    assert line.values["partnerName"] == "Synthetic Supplier"
    assert line.values["itemCode"] == "SYN-ITEM-001"
    assert line.values["itemName"] == "Synthetic packaged item"
    assert line.values["quantity"] == 6
    assert line.values["unit"] == "box"
    assert line.values["unitPrice"] == 32000
    assert line.values["lineAmount"] == 192000
    assert line.values["sourceRowId"] == 91
    request = transport.requests[-1]
    assert request["method"] == "GET"
    assert request["body"] is None
    assert request["url"].endswith(f"/v1/documents/storageinputorder/{DOCUMENT_ISN}")
    assert request["headers"]["apiKey"] == API_KEY


def test_unmapped_type_and_mismatched_response_isn_are_rejected():
    _base, _detail, _profile, client, transport = _runtime([])
    with pytest.raises(ContractError, match="not mapped"):
        client.fetch(99, DOCUMENT_ISN)
    assert transport.requests == []

    _base, _detail, _profile, client, _transport = _runtime(
        [_response("9.0.0"), _response(_storage_input_order(document_isn=OTHER_DOCUMENT_ISN))]
    )
    with pytest.raises(SourceError, match="ISN differs"):
        client.fetch(42, DOCUMENT_ISN)


def test_invalid_local_evidence_identity_is_rejected_before_network_access():
    _base, _detail, _profile, client, transport = _runtime([])

    with pytest.raises(ContractError, match="extraction identity"):
        client.fetch(42, DOCUMENT_ISN, extraction_id="contains spaces")
    with pytest.raises(ContractError, match="fetched_at"):
        client.fetch(42, DOCUMENT_ISN, fetched_at="not-a-timestamp")

    assert transport.requests == []


def test_shared_client_rejects_an_arbitrary_additional_get():
    online = AccountantApiContract.load()
    base = _base_profile(online)
    transport = FakeTransport([])
    client = AccountantApiClient(
        contract=online,
        profile=base,
        secret=ApiKeySecret(base.credential_id, API_KEY),
        transport=transport,
        sleep=lambda _seconds: None,
        monotonic=lambda: 1.0,
    )

    with pytest.raises(ContractError, match="additional read operation"):
        client._request(
            method="GET",
            path="/v1/users",
            request_payload=None,
            authenticated=True,
            contract_locked_additional_operation=("GET", "/v1/users"),
        )

    assert transport.requests == []


def test_duplicate_exact_row_id_is_rejected_instead_of_amount_linked():
    _base, _detail, _profile, client, _transport = _runtime(
        [_response("9.0.0"), _response(_storage_input_order(duplicate_row_id=True))]
    )

    with pytest.raises(SourceError, match="duplicate exact line identity"):
        client.fetch(42, DOCUMENT_ISN)


def test_memorial_lines_without_source_ids_are_deterministically_quarantined():
    def acquire():
        _base, _detail, _profile, client, _transport = _runtime([_response("9.0.0"), _response(_memorial_order())])
        return client.fetch(
            43,
            DOCUMENT_ISN,
            extraction_id="memorial-order-1",
            fetched_at="2026-07-20T05:00:00Z",
        )

    first = acquire()
    second = acquire()

    assert first.disposition == "requires-review"
    assert first.line_count == 2
    assert len(first.issues) == 2
    assert len({issue.fingerprint for issue in first.issues}) == 2
    assert [issue.fingerprint for issue in first.issues] == [issue.fingerprint for issue in second.issues]
    assert all(row.business_identity_sha256 is None for row in first.source_bundle.rows[1:])
    assert all(issue.rule_code == "ONLINE_DOCUMENT_LINE_IDENTITY_MISSING" for issue in first.issues)


def test_signed_raw_document_reconstructs_independently(tmp_path):
    base, detail, profile, client, _transport = _runtime([_response("9.0.0"), _response(_storage_input_order())])
    hydration = client.fetch(
        42,
        DOCUMENT_ISN,
        extraction_id="signed-document-1",
        fetched_at="2026-07-20T05:00:00Z",
    )
    inbox = ImmutableApiInbox(_owner_directory(tmp_path / "inbox"))
    keys = _owner_directory(tmp_path / "keys")
    private_key = keys / "private.pem"
    public_key = keys / "public.pem"
    generate_online_inbox_keypair(private_key, public_key)
    receipt = inbox.publish(
        hydration.source_bundle,
        private_key_path=private_key,
        bundle_id="signed-document-1",
    )
    verified = inbox.verify(receipt.bundle_id, public_key_path=public_key, include_raw_pages=True)

    reconstructed = VerifiedDocumentDetailStager(
        base_profile=base,
        contract=detail,
        profile=profile,
    ).reconstruct(verified)

    assert reconstructed.content_sha256 == hydration.content_sha256
    assert reconstructed.source_bundle.content_sha256 == hydration.source_bundle.content_sha256
    assert reconstructed.source_bundle.pages[0].raw_body == hydration.source_bundle.pages[0].raw_body


def test_signed_document_cannot_be_reused_under_a_different_type_route_profile(tmp_path):
    base, detail, profile, client, _transport = _runtime([_response("9.0.0"), _response(_storage_input_order())])
    hydration = client.fetch(42, DOCUMENT_ISN)
    inbox = ImmutableApiInbox(_owner_directory(tmp_path / "inbox"))
    keys = _owner_directory(tmp_path / "keys")
    private_key = keys / "private.pem"
    public_key = keys / "public.pem"
    generate_online_inbox_keypair(private_key, public_key)
    receipt = inbox.publish(hydration.source_bundle, private_key_path=private_key)
    verified = inbox.verify(receipt.bundle_id, public_key_path=public_key, include_raw_pages=True)
    wrong_profile = _detail_profile(base, detail, routes={"42": "invoice"})

    with pytest.raises(ContractError, match="route is not enabled"):
        VerifiedDocumentDetailStager(
            base_profile=base,
            contract=detail,
            profile=wrong_profile,
        ).reconstruct(verified)


def test_document_profile_file_requires_owner_only_permissions(tmp_path):
    online = AccountantApiContract.load()
    base = _base_profile(online)
    contract = AccountantDocumentDetailContract.load(base_profile=base)
    payload = {
        "schema_version": 1,
        "profile_id": base.profile_id,
        "profile_generation": 1,
        "base_profile_sha256": base.digest,
        "document_contract_sha256": contract.digest,
        "document_type_routes": {"42": "storage_input_order"},
        "maximum_lines_per_document": 100,
        "approved_read_only": True,
        "native_odoo_accounting_writes": False,
        "production_publication_permitted": False,
        "source_writes": False,
    }
    path = tmp_path / "document-profile.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    path.chmod(0o644)
    with pytest.raises(ContractError, match="mode 0600"):
        AccountantDocumentDetailProfile.load(path, base_profile=base, contract=contract)
    path.chmod(0o600)

    loaded = AccountantDocumentDetailProfile.load(path, base_profile=base, contract=contract)
    assert loaded.digest == _detail_profile(base, contract, routes={"42": "storage_input_order"}).digest
