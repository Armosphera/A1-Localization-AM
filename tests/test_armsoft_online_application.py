from __future__ import annotations

import json
import sqlite3
import stat
import sys
from collections.abc import Mapping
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
    ContractError,
    HttpResponse,
    ImmutableApiInbox,
    MirrorContract,
    OnlineApplicationRepository,
    OnlineMirrorMappingContract,
    VerifiedApiInboxStager,
    generate_online_inbox_keypair,
    load_hybrid_application_evidence,
)

API_KEY = "synthetic-api-key-that-is-not-real"
SESSION_ID = "11111111-1111-4111-8111-111111111111"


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
    body = value if isinstance(value, bytes) else json.dumps(value, separators=(",", ":")).encode()
    return HttpResponse(status=200, headers={}, body=body)


def _page(rows) -> HttpResponse:
    return _response({"id": SESSION_ID, "hasMore": False, "data": rows})


def _owner_directory(path: Path) -> Path:
    path.mkdir(mode=0o700)
    path.chmod(0o700)
    return path


def _profile(contract: AccountantApiContract, *datasets: str, **changes) -> AccountantApiProfile:
    values = {
        "profile_id": "synthetic-application-profile",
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
    database = _owner_directory(tmp_path / "application") / "staging.sqlite3"
    repository = OnlineApplicationRepository(database)
    return online, stager, inbox, private_key, public_key, repository


def _material(material_id: int = 1) -> dict:
    return {
        "id": material_id,
        "code": f"M-{material_id}",
        "name": f"Synthetic material {material_id}",
        "fullName": f"Synthetic material {material_id} full name",
        "unitMeasure": "unit",
        "unitMeasureAbbreviation": "u",
        "group": "G-1",
        "cpaClassifier": "01.01",
        "account": "2111",
        "barcode": f"{material_id:013d}",
        "externalCode": f"EXT-{material_id}",
        "expenseAccount": "7111",
        "revenueAccount": "6111",
        "retailRevenueAccount": "6121",
        "revenueAdjustmentAccount": "6122",
        "lastModifyDate": "2026-07-21T08:00:00Z",
        "isClosed": False,
    }


def _transaction() -> dict:
    return {
        "isn": "SYNTHETIC-DOC-1",
        "date": "2026-07-21",
        "documentNumber": "SYNTHETIC-DOC-1",
        "type": 1,
        "debitAccount": "2111",
        "creditAccount": "5211",
        "amount": 1000,
        "currencyAmount": 1000,
    }


def _acquire_and_publish(
    online: AccountantApiContract,
    inbox: ImmutableApiInbox,
    private_key: Path,
    profile: AccountantApiProfile,
    *,
    dataset: str,
    row: dict,
    bundle_id: str,
):
    client = AccountantApiClient(
        contract=online,
        profile=profile,
        secret=ApiKeySecret(profile.credential_id, API_KEY),
        transport=FakeTransport([_response("9.0.0"), _page([row]), _response({"closed": True})]),
        sleep=lambda _seconds: None,
        monotonic=lambda: 1.0,
    )
    parameters = (
        {"showAlsoClosed": True} if dataset == "materials" else {"startDate": "2026-07-21", "endDate": "2026-07-21"}
    )
    bundle = client.fetch_dataset(
        dataset,
        parameters,
        extraction_id=f"extract-{bundle_id}",
        fetched_at="2026-07-21T09:00:00Z",
    )
    return inbox.publish(bundle, private_key_path=private_key, bundle_id=bundle_id)


def test_complete_cycle_is_restart_safe_idempotent_and_nonpublishing(tmp_path):
    online, stager, inbox, private_key, public_key, repository = _runtime(tmp_path)
    profile = _profile(online, "materials")
    receipt = _acquire_and_publish(
        online,
        inbox,
        private_key,
        profile,
        dataset="materials",
        row=_material(),
        bundle_id="application-material",
    )

    first = repository.stage_inbox_cycle(
        stager=stager,
        inbox=inbox,
        bundle_ids={"materials": receipt.bundle_id},
        public_key_path=public_key,
        profile=profile,
        through_date="2026-07-21",
        created_at="2026-07-21T10:00:00Z",
    )
    replay = repository.stage_inbox_cycle(
        stager=stager,
        inbox=inbox,
        bundle_ids={"materials": receipt.bundle_id},
        public_key_path=public_key,
        profile=profile,
        through_date="2026-07-21",
        created_at="2026-07-21T10:05:00Z",
    )

    assert first.created is True
    assert replay.created is False
    assert replay.cycle_id == first.cycle_id
    assert replay.cycle_content_sha256 == first.cycle_content_sha256
    assert first.state == "validated_nonpublishing"
    assert first.dataset_count == 13
    assert first.present_dataset_count == 1
    assert first.target_table_count == 18
    assert first.record_count == 1
    assert first.issue_count == 0
    assert first.reference_controls_passed is True
    assert first.financial_reconciliation_eligible is False
    assert first.publication_eligible is False
    assert first.production_cursor_advanced is False
    assert stat.S_IMODE(repository.path.stat().st_mode) == 0o600

    reopened = OnlineApplicationRepository(repository.path, create=False)
    coverage = reopened.coverage(profile.profile_id)
    assert coverage is not None
    assert coverage["integrity_verified"] is True
    assert len(coverage["datasets"]) == 13
    assert len(coverage["target_tables"]) == 18
    materials = next(item for item in coverage["datasets"] if item["dataset"] == "materials")
    documents = next(item for item in coverage["datasets"] if item["dataset"] == "documents")
    qntunit = next(item for item in coverage["target_tables"] if item["target_table"] == "QNTUNIT")
    assert materials["inventory_disposition"] == "staged"
    assert materials["present"] is True
    assert documents["inventory_disposition"] == "excluded"
    assert qntunit["disposition"] == "excluded"
    assert [item["outcome"] for item in reopened.audit_events(profile.profile_id)] == [
        "idempotent_replay",
        "validated_nonpublishing",
    ]


def test_missing_enabled_dataset_is_explicitly_rejected_and_quarantines_cycle(tmp_path):
    online, stager, inbox, private_key, public_key, repository = _runtime(tmp_path)
    profile = _profile(online, "materials", "partners")
    receipt = _acquire_and_publish(
        online,
        inbox,
        private_key,
        profile,
        dataset="materials",
        row=_material(),
        bundle_id="incomplete-material",
    )

    cycle = repository.stage_inbox_cycle(
        stager=stager,
        inbox=inbox,
        bundle_ids={"materials": receipt.bundle_id},
        public_key_path=public_key,
        profile=profile,
        through_date="2026-07-21",
    )

    assert cycle.state == "quarantined"
    assert cycle.reference_controls_passed is False
    coverage = repository.coverage(profile.profile_id)
    assert coverage is not None
    partners = next(item for item in coverage["datasets"] if item["dataset"] == "partners")
    assert partners["enabled"] is True
    assert partners["present"] is False
    assert partners["inventory_disposition"] == "rejected"
    assert "no verified immutable inbox bundle" in partners["reason"]
    diagnostics = repository.unmapped_records(profile.profile_id, limit=500)
    assert diagnostics["publication_eligible"] is False
    assert any(
        item.get("kind") == "dataset" and item.get("dataset") == "partners" and item.get("disposition") == "rejected"
        for item in diagnostics["records"]
    )


def test_requires_review_row_persists_all_stable_linkage_issues(tmp_path):
    online, stager, inbox, private_key, public_key, repository = _runtime(tmp_path)
    profile = _profile(online, "transactions")
    receipt = _acquire_and_publish(
        online,
        inbox,
        private_key,
        profile,
        dataset="transactions",
        row=_transaction(),
        bundle_id="application-transaction",
    )

    cycle = repository.stage_inbox_cycle(
        stager=stager,
        inbox=inbox,
        bundle_ids={"transactions": receipt.bundle_id},
        public_key_path=public_key,
        profile=profile,
        through_date="2026-07-21",
    )

    assert cycle.state == "quarantined"
    assert cycle.record_count == 1
    assert cycle.issue_count == 3
    diagnostics = repository.unmapped_records(profile.profile_id, limit=500)
    issues = [item for item in diagnostics["records"] if item["kind"] == "issue"]
    assert {item["field"] for item in issues} == {"fBASE", "fTRANS", "fDBCR"}
    assert len({item["fingerprint"] for item in issues}) == 3
    assert all(item["rule_code"] == "ONLINE_EXACT_LINKAGE_MISSING" for item in issues)


def test_cycle_identity_and_profile_binding_fail_closed(tmp_path):
    online, stager, inbox, private_key, public_key, repository = _runtime(tmp_path)
    profile = _profile(online, "materials")
    first_receipt = _acquire_and_publish(
        online,
        inbox,
        private_key,
        profile,
        dataset="materials",
        row=_material(1),
        bundle_id="identity-material-one",
    )
    repository.stage_inbox_cycle(
        stager=stager,
        inbox=inbox,
        bundle_ids={"materials": first_receipt.bundle_id},
        public_key_path=public_key,
        profile=profile,
        through_date="2026-07-21",
        cycle_id="fixed-cycle-id",
    )

    second_receipt = _acquire_and_publish(
        online,
        inbox,
        private_key,
        profile,
        dataset="materials",
        row=_material(2),
        bundle_id="identity-material-two",
    )
    with pytest.raises(ContractError, match="cycle identity was reused"):
        repository.stage_inbox_cycle(
            stager=stager,
            inbox=inbox,
            bundle_ids={"materials": second_receipt.bundle_id},
            public_key_path=public_key,
            profile=profile,
            through_date="2026-07-21",
            cycle_id="fixed-cycle-id",
        )
    with pytest.raises(ContractError, match="already bound to another cycle"):
        repository.stage_inbox_cycle(
            stager=stager,
            inbox=inbox,
            bundle_ids={"materials": first_receipt.bundle_id},
            public_key_path=public_key,
            profile=profile,
            through_date="2026-07-21",
            cycle_id="alias-cycle-id",
        )

    drifted = _profile(online, "materials", source_company_code="OTHER-COMPANY")
    drift_receipt = _acquire_and_publish(
        online,
        inbox,
        private_key,
        drifted,
        dataset="materials",
        row=_material(3),
        bundle_id="drift-material",
    )
    with pytest.raises(ContractError, match="profile identity was reused after drift"):
        repository.stage_inbox_cycle(
            stager=stager,
            inbox=inbox,
            bundle_ids={"materials": drift_receipt.bundle_id},
            public_key_path=public_key,
            profile=drifted,
            through_date="2026-07-22",
        )


def test_staging_evidence_is_append_only_and_diagnostics_are_bounded(tmp_path):
    online, stager, inbox, private_key, public_key, repository = _runtime(tmp_path)
    profile = _profile(online, "materials")
    receipt = _acquire_and_publish(
        online,
        inbox,
        private_key,
        profile,
        dataset="materials",
        row=_material(),
        bundle_id="immutable-material",
    )
    cycle = repository.stage_inbox_cycle(
        stager=stager,
        inbox=inbox,
        bundle_ids={"materials": receipt.bundle_id},
        public_key_path=public_key,
        profile=profile,
        through_date="2026-07-21",
    )

    with sqlite3.connect(repository.path) as connection, pytest.raises(sqlite3.IntegrityError, match="append-only"):
        connection.execute(
            "UPDATE online_staging_cycles SET state='quarantined' WHERE cycle_id=?",
            (cycle.cycle_id,),
        )
    diagnostics = repository.unmapped_records(profile.profile_id, limit=1)
    assert len(diagnostics["records"]) == 1
    assert diagnostics["truncated"] is True
    with pytest.raises(ContractError, match="outside the bounded contract"):
        repository.unmapped_records(profile.profile_id, limit=501)


def test_hybrid_candidate_evidence_aggregates_every_transaction_linkage_issue(tmp_path):
    online, stager, inbox, private_key, public_key, repository = _runtime(tmp_path)
    profile = _profile(online, "transactions")
    receipt = _acquire_and_publish(
        online,
        inbox,
        private_key,
        profile,
        dataset="transactions",
        row=_transaction(),
        bundle_id="hybrid-transaction",
    )
    cycle = repository.stage_inbox_cycle(
        stager=stager,
        inbox=inbox,
        bundle_ids={"transactions": receipt.bundle_id},
        public_key_path=public_key,
        profile=profile,
        through_date="2026-07-21",
    )

    evidence = load_hybrid_application_evidence(
        repository,
        profile_id=profile.profile_id,
        cycle_id=cycle.cycle_id,
    )

    assert evidence.state == "quarantined"
    assert evidence.issue_count == 3
    assert {(item["dataset"], item["rule_code"], item["field"], item["count"]) for item in evidence.issue_groups} == {
        ("transactions", "ONLINE_EXACT_LINKAGE_MISSING", "fBASE", 1),
        ("transactions", "ONLINE_EXACT_LINKAGE_MISSING", "fDBCR", 1),
        ("transactions", "ONLINE_EXACT_LINKAGE_MISSING", "fTRANS", 1),
    }
    transaction = next(item for item in evidence.datasets if item["dataset"] == "transactions")
    assert transaction["api_bundle_content_sha256"] is not None
