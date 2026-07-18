from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType

import pytest

ROOT = Path(__file__).resolve().parents[1]
CONNECTOR_ROOT = ROOT / "connectors/a1_armsoft_mirror"
sys.path.insert(0, str(CONNECTOR_ROOT))

from a1_armsoft_mirror import (  # noqa: E402
    AccountantApiClient,
    AccountantApiContract,
    AccountantApiProfile,
    ApiKeySecret,
    ApiProjectedRow,
    ContractError,
    HttpResponse,
    ImmutableApiInbox,
    MirrorContract,
    OnlineMirrorMappingContract,
    SourceError,
    VerifiedApiInboxStager,
    generate_online_inbox_keypair,
)
from a1_armsoft_mirror.canonical import digest  # noqa: E402

API_KEY = "synthetic-api-key-that-is-not-real"
SESSION_ID = "11111111-1111-4111-8111-111111111111"
SECOND_SESSION_ID = "22222222-2222-4222-8222-222222222222"


class FakeTransport:
    def __init__(self, responses):
        self.responses = list(responses)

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
        del method, url, headers, body, timeout_seconds, maximum_response_bytes
        if not self.responses:
            raise AssertionError("unexpected synthetic API request")
        return self.responses.pop(0)


def _response(value) -> HttpResponse:
    body = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()
    return HttpResponse(status=200, headers={}, body=body)


def _page(rows, *, session_id: str = SESSION_ID, has_more: bool = False) -> HttpResponse:
    return _response({"id": session_id, "hasMore": has_more, "data": rows})


def _profile(contract: AccountantApiContract, *datasets: str, **changes) -> AccountantApiProfile:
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
        "maximum_retries": 0,
        "overlap_seconds": 86_400,
        "maximum_window_days": 366,
        "full_baseline_interval_days": 7,
        "naive_timestamp_utc_offset_minutes": 240,
    }
    values.update(changes)
    return AccountantApiProfile(**values)


def _client(
    contract: AccountantApiContract,
    profile: AccountantApiProfile,
    responses,
) -> AccountantApiClient:
    return AccountantApiClient(
        contract=contract,
        profile=profile,
        secret=ApiKeySecret(profile.credential_id, API_KEY),
        transport=FakeTransport(responses),
        sleep=lambda _seconds: None,
        monotonic=lambda: 1.0,
    )


def _material() -> dict:
    return {
        "id": 1,
        "code": "M-1",
        "name": "Synthetic material",
        "fullName": "Synthetic material full name",
        "unitMeasure": "հատ",
        "unitMeasureAbbreviation": "հատ",
        "group": "G-1",
        "cpaClassifier": "01.01",
        "account": "2111",
        "barcode": "0000000000001",
        "externalCode": "EXT-1",
        "expenseAccount": "7111",
        "revenueAccount": "6111",
        "retailRevenueAccount": "6121",
        "revenueAdjustmentAccount": "6122",
        "lastModifyDate": "2026-07-18T08:00:00Z",
        "isClosed": False,
    }


def _transaction() -> dict:
    return {
        "isn": "SYNTHETIC-DOC-1",
        "date": "2026-07-18",
        "documentNumber": "SYNTHETIC-DOC-1",
        "type": 1,
        "debitAccount": "2111",
        "creditAccount": "5211",
        "amount": 1000,
        "currencyAmount": 1000,
    }


def _owner_directory(path: Path) -> Path:
    path.mkdir(mode=0o700)
    path.chmod(0o700)
    return path


def _runtime(tmp_path: Path):
    online = AccountantApiContract.load()
    mirror = MirrorContract.load()
    mapping = OnlineMirrorMappingContract.load(online_contract=online, mirror_contract=mirror)
    stager = VerifiedApiInboxStager(
        online_contract=online,
        mirror_contract=mirror,
        mapping_contract=mapping,
    )
    inbox = ImmutableApiInbox(_owner_directory(tmp_path / "inbox"))
    keys = _owner_directory(tmp_path / "keys")
    private_key = keys / "private.pem"
    public_key = keys / "public.pem"
    generate_online_inbox_keypair(private_key, public_key)
    return online, mapping, stager, inbox, private_key, public_key


def _publish(
    inbox: ImmutableApiInbox,
    private_key: Path,
    bundle,
    *,
    bundle_id: str,
):
    return inbox.publish(bundle, private_key_path=private_key, bundle_id=bundle_id)


def test_mapping_contract_inventories_every_dataset_and_trace_table(tmp_path):
    online, mapping, _stager, _inbox, _private_key, _public_key = _runtime(tmp_path)

    assert set(mapping.datasets) == set(online.operations)
    assert len(mapping.target_tables) == 17
    assert sum(item.disposition == "staged" for item in mapping.datasets.values()) == 5
    assert sum(item.disposition == "analytics-only" for item in mapping.datasets.values()) == 4
    assert sum(item.disposition == "requires-review" for item in mapping.datasets.values()) == 4
    assert mapping.datasets["transactions"].missing_exact_linkage_keys == (
        "fBASE",
        "fTRANS",
        "fDBCR",
    )
    assert mapping.target_tables["QNTUNIT"].disposition == "excluded"
    assert mapping.target_tables["ENTRIES"].disposition == "requires-review"
    assert mapping.target_tables["PARTNERS"].datasets == ("partner_balances", "partners")
    assert mapping.target_tables["STORAGE"].datasets == ("material_balances", "storages")


def test_signed_material_bundle_reconstructs_exactly_and_stages_without_publication(tmp_path):
    online, mapping, stager, inbox, private_key, public_key = _runtime(tmp_path)
    profile = _profile(online, "materials")
    bundle = _client(
        online,
        profile,
        [_response("9.0.0"), _page([_material()]), _response({"closed": True})],
    ).fetch_dataset(
        "materials",
        {"showAlsoClosed": True},
        extraction_id="synthetic-material-stage",
        fetched_at="2026-07-18T09:00:00Z",
    )
    receipt = _publish(inbox, private_key, bundle, bundle_id="material-stage")

    staged = stager.stage_from_inbox(
        inbox,
        receipt.bundle_id,
        public_key_path=public_key,
        profile=profile,
    )

    assert staged.source_bundle.content_sha256 == bundle.content_sha256
    assert staged.mapping_contract_sha256 == mapping.digest
    assert staged.staged_count == 1
    assert staged.analytics_count == 0
    assert staged.quarantined_count == 0
    assert staged.issues == ()
    assert staged.publication_eligible is False
    assert staged.mirror_projection_eligible is False
    record = staged.records[0]
    assert record.candidate_table == "MATERIALS"
    assert record.staged_entity_type == "material"
    assert record.candidate_values["fMTID"] == 1
    assert record.candidate_values["fMTCODE"] == "M-1"
    assert record.business_identity_sha256 == bundle.rows[0].business_identity_sha256


def test_control_only_balance_is_retained_without_becoming_a_mirror_entity(tmp_path):
    online, _mapping, stager, inbox, private_key, public_key = _runtime(tmp_path)
    profile = _profile(online, "accounts_balances")
    control_row = {
        "account": "5211",
        "currency": "AMD",
        "debitAmount": 0,
        "creditAmount": 192000,
        "partnerId": 7,
        "analytic1Code": None,
        "analytic2Code": None,
    }
    bundle = _client(
        online,
        profile,
        [_response("9.0.0"), _page([control_row]), _response({"closed": True})],
    ).fetch_dataset(
        "accounts_balances",
        {"date": "2026-07-18"},
        extraction_id="synthetic-balance-control",
        fetched_at="2026-07-18T09:00:00Z",
    )
    receipt = _publish(inbox, private_key, bundle, bundle_id="balance-control")

    staged = stager.stage_from_inbox(
        inbox,
        receipt.bundle_id,
        public_key_path=public_key,
        profile=profile,
    )

    assert staged.analytics_count == 1
    assert staged.staged_count == 0
    assert staged.quarantined_count == 0
    assert staged.records[0].candidate_table is None
    assert staged.records[0].candidate_tables == ("ACCREST", "CHARTOFACC")
    assert staged.issues == ()


def test_journal_report_rows_are_quarantined_with_multiple_stable_issues(tmp_path):
    online, _mapping, stager, inbox, private_key, public_key = _runtime(tmp_path)
    profile = _profile(online, "transactions")

    def acquire(session_id: str, extraction_id: str):
        return _client(
            online,
            profile,
            [
                _response("9.0.0"),
                _page([_transaction()], session_id=session_id),
                _response({"closed": True}),
            ],
        ).fetch_dataset(
            "transactions",
            {"startDate": "2026-07-18", "endDate": "2026-07-18"},
            extraction_id=extraction_id,
            fetched_at="2026-07-18T09:00:00Z",
        )

    first_bundle = acquire(SESSION_ID, "synthetic-transaction-first")
    second_bundle = acquire(SECOND_SESSION_ID, "synthetic-transaction-second")
    first_receipt = _publish(inbox, private_key, first_bundle, bundle_id="transaction-first")
    second_receipt = _publish(inbox, private_key, second_bundle, bundle_id="transaction-second")

    first = stager.stage_from_inbox(
        inbox, first_receipt.bundle_id, public_key_path=public_key, profile=profile
    )
    second = stager.stage_from_inbox(
        inbox, second_receipt.bundle_id, public_key_path=public_key, profile=profile
    )

    assert first.quarantined_count == 1
    assert first.staged_count == 0
    assert first.records[0].source_position != second.records[0].source_position
    assert first.records[0].source_identity == second.records[0].source_identity
    assert {issue.field for issue in first.issues} == {"fBASE", "fTRANS", "fDBCR"}
    assert len(first.issues) == 3
    assert {issue.fingerprint for issue in first.issues} == {
        issue.fingerprint for issue in second.issues
    }


def test_independent_stager_rejects_a_signed_but_false_request_digest(tmp_path):
    online, _mapping, stager, inbox, private_key, public_key = _runtime(tmp_path)
    profile = _profile(online, "materials")
    bundle = _client(
        online,
        profile,
        [_response("9.0.0"), _page([_material()]), _response({"closed": True})],
    ).fetch_dataset("materials", {"showAlsoClosed": True})
    false_page = replace(bundle.pages[0], request_sha256="0" * 64)
    false_bundle = replace(bundle, pages=(false_page,))
    receipt = _publish(inbox, private_key, false_bundle, bundle_id="false-request")

    with pytest.raises(ContractError, match="request digest drifted"):
        stager.stage_from_inbox(
            inbox,
            receipt.bundle_id,
            public_key_path=public_key,
            profile=profile,
        )


def test_independent_stager_rejects_duplicate_exact_identity_in_signed_raw_evidence(tmp_path):
    online, _mapping, stager, inbox, private_key, public_key = _runtime(tmp_path)
    profile = _profile(online, "materials")
    bundle = _client(
        online,
        profile,
        [_response("9.0.0"), _page([_material()]), _response({"closed": True})],
    ).fetch_dataset("materials", {"showAlsoClosed": True})
    raw = json.dumps(
        {"id": SESSION_ID, "hasMore": False, "data": [_material(), _material()]},
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode()
    raw_sha256 = hashlib.sha256(raw).hexdigest()
    page = replace(
        bundle.pages[0],
        response_sha256=raw_sha256,
        response_bytes=len(raw),
        raw_body=raw,
    )
    rows = tuple(
        ApiProjectedRow(
            source_position=digest(
                {
                    "dataset": "materials",
                    "page_response_sha256": raw_sha256,
                    "row_index": index,
                }
            ),
            business_identity_sha256=bundle.rows[0].business_identity_sha256,
            content_sha256=bundle.rows[0].content_sha256,
            values=MappingProxyType(dict(bundle.rows[0].values)),
        )
        for index in range(2)
    )
    duplicate_bundle = replace(bundle, pages=(page,), rows=rows)
    receipt = _publish(inbox, private_key, duplicate_bundle, bundle_id="duplicate-identity")

    with pytest.raises(SourceError, match="duplicate exact identity"):
        stager.stage_from_inbox(
            inbox,
            receipt.bundle_id,
            public_key_path=public_key,
            profile=profile,
        )


def test_exact_customer_profile_binding_is_required_for_staging(tmp_path):
    online, _mapping, stager, inbox, private_key, public_key = _runtime(tmp_path)
    profile = _profile(online, "materials")
    bundle = _client(
        online,
        profile,
        [_response("9.0.0"), _page([_material()]), _response({"closed": True})],
    ).fetch_dataset("materials", {"showAlsoClosed": True})
    receipt = _publish(inbox, private_key, bundle, bundle_id="profile-binding")
    wrong_profile = _profile(online, "materials", source_company_code="OTHER-COMPANY")

    with pytest.raises(ContractError, match="source identity differs"):
        stager.stage_from_inbox(
            inbox,
            receipt.bundle_id,
            public_key_path=public_key,
            profile=wrong_profile,
        )


def test_dataset_set_assessment_checks_exact_partner_references_and_stays_nonpublishing(tmp_path):
    online, _mapping, stager, inbox, private_key, public_key = _runtime(tmp_path)
    profile = _profile(online, "documents", "partners")
    partner = {
        "id": 7,
        "code": "P-7",
        "name": "Synthetic supplier",
        "taxCode": "00000000",
        "lastChange": "2026-07-18T08:00:00Z",
        "isClosed": False,
    }

    def document(partner_id: int) -> dict:
        return {
            "isn": 101,
            "date": "2026-07-18",
            "documentNumber": "DOC-101",
            "type": 1,
            "currency": "AMD",
            "amount": 1000,
            "state": 2,
            "partnerId": partner_id,
            "lastChange": "2026-07-18T08:00:00Z",
        }

    partner_bundle = _client(
        online,
        profile,
        [_response("9.0.0"), _page([partner]), _response({"closed": True})],
    ).fetch_dataset("partners", {"showAlsoClosed": True}, extraction_id="assessment-partners")
    partner_receipt = _publish(inbox, private_key, partner_bundle, bundle_id="assessment-partners")
    staged_partner = stager.stage_from_inbox(
        inbox, partner_receipt.bundle_id, public_key_path=public_key, profile=profile
    )

    def staged_document(partner_id: int, suffix: str):
        bundle = _client(
            online,
            profile,
            [
                _response("9.0.0"),
                _page([document(partner_id)], session_id=(SESSION_ID if partner_id == 7 else SECOND_SESSION_ID)),
                _response({"closed": True}),
            ],
        ).fetch_dataset(
            "documents",
            {"startDate": "2026-07-18", "endDate": "2026-07-18"},
            extraction_id=f"assessment-documents-{suffix}",
        )
        receipt = _publish(inbox, private_key, bundle, bundle_id=f"assessment-documents-{suffix}")
        return stager.stage_from_inbox(
            inbox, receipt.bundle_id, public_key_path=public_key, profile=profile
        )

    valid_document = staged_document(7, "valid")
    missing_document = staged_document(8, "missing")

    passed = stager.assess_dataset_set([valid_document, staged_partner], profile=profile)
    failed = stager.assess_dataset_set([missing_document, staged_partner], profile=profile)
    incomplete = stager.assess_dataset_set([valid_document], profile=profile)

    assert passed.present_datasets == ("documents", "partners")
    assert passed.missing_datasets == ()
    assert passed.reference_controls_passed is True
    assert passed.blocking_issues == ()
    assert passed.financial_reconciliation_eligible is False
    assert passed.publication_eligible is False
    assert failed.reference_controls_passed is False
    assert len(failed.reference_issues) == 1
    assert failed.reference_issues[0].rule_code == "ONLINE_REFERENCE_MISSING"
    assert failed.reference_issues[0].field == "fPARTID"
    assert incomplete.missing_datasets == ("partners",)
    assert incomplete.reference_controls_passed is False

    with pytest.raises(ContractError, match="duplicate dataset"):
        stager.assess_dataset_set([valid_document, valid_document], profile=profile)


def test_mapping_contract_rejects_silent_dataset_omission_even_with_matching_checksum(tmp_path):
    source = CONNECTOR_ROOT / "online_mapping_lock.json"
    payload = json.loads(source.read_text(encoding="utf-8"))
    del payload["datasets"]["transactions"]
    lock = tmp_path / "mapping.json"
    raw = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode()
    lock.write_bytes(raw)
    checksum = tmp_path / "mapping.sha256"
    checksum.write_text(f"{hashlib.sha256(raw).hexdigest()}  {lock.name}\n", encoding="ascii")

    with pytest.raises(ContractError, match="dataset inventory is incomplete"):
        OnlineMirrorMappingContract.load(lock, checksum)
