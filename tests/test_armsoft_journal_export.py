"""Canonical journal export must preserve exact Armsoft mirror traceability."""

from __future__ import annotations

import csv
import os
import stat
from copy import deepcopy
from pathlib import Path

import pytest
from a1_armsoft_mirror.canonical import canonical_json, digest, sha256_text
from a1_armsoft_mirror.errors import ContractError, ReconciliationError, SourceError
from a1_armsoft_mirror.journal_export import build_canonical_journal, export_canonical_journal
from a1_armsoft_mirror.repository import MirrorRepository

from scripts.validate_armsoft_journal import read_mapping, validate_csv

PROFILE = "canonical-journal-test-profile"
RUN_ID = "canonical-journal-test-run-001"
SOURCE_ISN = "00000000-0000-4000-8000-000000000501"


def _entity(entity_type: str, entity_key: str, payload: dict, lineage: list[dict] | None = None) -> dict:
    normalized_lineage = lineage or [
        {"table": entity_type.upper(), "identity_sha256": "a" * 64, "content_sha256": "b" * 64}
    ]
    return {
        "entity_type": entity_type,
        "entity_key": entity_key,
        "content_sha256": digest({"payload": payload, "lineage": normalized_lineage}),
        "payload": payload,
        "lineage": normalized_lineage,
    }


def _entities() -> list[dict]:
    document_key = f"document:{SOURCE_ISN}"
    partner_key = "partner:200"
    return [
        _entity(
            "source_account",
            "account:2111",
            {"source_account": "2111", "caption": "=unsafe caption", "off_balance": False},
        ),
        _entity(
            "source_account",
            "account:5211",
            {"source_account": "5211", "caption": "Synthetic payable", "off_balance": False},
        ),
        _entity(
            "partner",
            partner_key,
            {
                "partner_key": partner_key,
                "source_partner_id": 200,
                "code": "+SYN-SUP",
                "name": "Synthetic supplier",
                "full_name": "Synthetic supplier LLC",
                "tax_code": "00000000",
            },
        ),
        _entity(
            "document",
            document_key,
            {
                "document_key": document_key,
                "source_isn": SOURCE_ISN,
                "document_number": "SYN-001",
                "document_type": 8,
                "document_state": 2,
                "financial_reporting_eligible": True,
            },
        ),
        _entity(
            "journal",
            f"journal:{SOURCE_ISN}:7",
            {
                "journal_key": f"journal:{SOURCE_ISN}:7",
                "document_key": document_key,
                "source_isn": SOURCE_ISN,
                "document_number": "SYN-001",
                "financial_reporting_eligible": True,
                "date": "2026-01-02",
                "source_base": SOURCE_ISN,
                "source_trans": 7,
                "source_sides": [0, 1],
                "debit_account": "2111",
                "credit_account": "5211",
                "debit_partner_id": -1,
                "credit_partner_id": 200,
                "debit_analytic1": "CC-1",
                "credit_analytic1": "",
                "debit_analytic2": "",
                "credit_analytic2": "",
                "amount": "192000.0000",
                "debit_currency": "AMD",
                "credit_currency": "AMD",
                "debit_currency_amount": "192000.0000",
                "credit_currency_amount": "192000.0000",
                "currency": "AMD",
                "currency_amount": "192000.0000",
                "partner_key": partner_key,
                "partner_keys": [partner_key],
                "amount_only_link_used": False,
            },
            lineage=[
                {"table": "ENTRIES", "identity_sha256": "0" * 64, "content_sha256": "1" * 64},
                {"table": "ENTRIES", "identity_sha256": "2" * 64, "content_sha256": "3" * 64},
            ],
        ),
    ]


def _published_repository(
    tmp_path: Path,
    *,
    reconciliation_passed: bool = True,
    add_newer_failure: bool = False,
) -> MirrorRepository:
    os.chmod(tmp_path, 0o700)
    repository = MirrorRepository(tmp_path / "mirror.sqlite3")
    entities = _entities()
    with repository._lock, repository._connect() as connection:
        connection.execute(
            """
            INSERT INTO sync_runs(
                run_id, profile_id, extraction_id, bundle_sha256, contract_sha256,
                source_product, source_version, source_database_identity_sha256,
                started_at, finished_at, state, published_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                RUN_ID,
                PROFILE,
                "canonical-journal-extract-001",
                "4" * 64,
                "5" * 64,
                "Armsoft Accountant",
                "7.3.33",
                "6" * 64,
                "2026-07-22T10:00:00Z",
                "2026-07-22T10:01:00Z",
                "published",
                "2026-07-22T10:01:00Z",
            ),
        )
        for entity in entities:
            cursor = connection.execute(
                """
                INSERT INTO entity_versions(
                    profile_id, entity_type, entity_key, content_sha256,
                    payload_json, lineage_json, document_key, document_number,
                    partner_key, item_key, event_date, first_run_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    PROFILE,
                    entity["entity_type"],
                    entity["entity_key"],
                    entity["content_sha256"],
                    canonical_json(entity["payload"]),
                    canonical_json(entity["lineage"]),
                    entity["payload"].get("document_key"),
                    entity["payload"].get("document_number"),
                    entity["payload"].get("partner_key"),
                    entity["payload"].get("item_key"),
                    entity["payload"].get("date"),
                    RUN_ID,
                ),
            )
            connection.execute(
                "INSERT INTO current_entities VALUES (?, ?, ?, ?)",
                (PROFILE, entity["entity_type"], entity["entity_key"], cursor.lastrowid),
            )
        snapshot_basis = [
            f"entity:{entity['entity_type']}:{entity['entity_key']}:{entity['content_sha256']}"
            for entity in entities
        ]
        connection.execute(
            "INSERT INTO publications VALUES (?, ?, ?, ?, ?, ?)",
            (
                RUN_ID,
                PROFILE,
                sha256_text("\n".join(sorted(snapshot_basis))),
                "2026-07-22T10:01:00Z",
                len(entities),
                0,
            ),
        )
        connection.execute(
            "INSERT INTO reconciliations VALUES (?, ?, ?, ?, ?, ?)",
            (
                RUN_ID,
                "journal_debit_credit_total",
                "192000.0000",
                "192000.0000",
                int(reconciliation_passed),
                canonical_json({"exact_decimal": True}),
            ),
        )
        if add_newer_failure:
            connection.execute(
                """
                INSERT INTO sync_runs(
                    run_id, profile_id, extraction_id, bundle_sha256, contract_sha256,
                    source_product, source_version, source_database_identity_sha256,
                    started_at, finished_at, state, failure_code
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "canonical-journal-test-run-002",
                    PROFILE,
                    "canonical-journal-extract-002",
                    "8" * 64,
                    "5" * 64,
                    "Armsoft Accountant",
                    "7.3.33",
                    "6" * 64,
                    "2026-07-22T11:00:00Z",
                    "2026-07-22T11:01:00Z",
                    "failed",
                    "source_timeout",
                ),
            )
    return repository


def test_export_is_deterministic_private_and_accepted_by_file_validator(tmp_path):
    repository = _published_repository(tmp_path)
    first = tmp_path / "export-1"
    second = tmp_path / "export-2"
    receipt = export_canonical_journal(
        database=repository.path,
        profile_id=PROFILE,
        output_dir=first,
        company_currency="AMD",
    )
    export_canonical_journal(
        database=repository.path,
        profile_id=PROFILE,
        output_dir=second,
        company_currency="AMD",
    )

    assert receipt["status"] == "PASS_CANONICAL_JOURNAL_EXPORT"
    assert receipt["journal_row_count"] == 1
    assert receipt["debit_total"] == receipt["credit_total"] == "192000.0000"
    assert receipt["exact_source_identity_fields"] == ["fBASE", "fTRANS", "fDBCR"]
    assert receipt["amount_only_link_used"] is False
    assert receipt["spreadsheet_formula_escaped_cell_count"] == 2
    for name in ("canonical_journal.csv", "account_mapping_candidates.csv", "receipt.json"):
        assert (first / name).read_bytes() == (second / name).read_bytes()
        assert stat.S_IMODE((first / name).stat().st_mode) == 0o600
    assert stat.S_IMODE(first.stat().st_mode) == 0o700

    with (first / "canonical_journal.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert rows[0]["source_fbase"] == SOURCE_ISN
    assert rows[0]["source_ftrans"] == "7"
    assert rows[0]["source_fdbcr_sides"] == "0,1"
    assert rows[0]["document_date"] == "2026-01-02"
    assert rows[0]["partner_code"] == "'+SYN-SUP"
    mapping = read_mapping(first / "account_mapping_candidates.csv")
    report = validate_csv(first / "canonical_journal.csv", mapping_accounts=mapping)
    assert report.status == "valid"
    assert report.line_count == 1


def test_export_rejects_latest_failed_sync_and_leaves_no_output(tmp_path):
    repository = _published_repository(tmp_path, add_newer_failure=True)
    output = tmp_path / "rejected"
    with pytest.raises(SourceError, match="latest synchronization"):
        export_canonical_journal(
            database=repository.path,
            profile_id=PROFILE,
            output_dir=output,
            company_currency="AMD",
        )
    assert not output.exists()


def test_export_rejects_failed_reconciliation(tmp_path):
    repository = _published_repository(tmp_path, reconciliation_passed=False)
    with pytest.raises(ReconciliationError, match="complete passing reconciliation"):
        repository.published_snapshot(PROFILE)


def test_export_rejects_projection_that_no_longer_matches_publication_hash(tmp_path):
    repository = _published_repository(tmp_path)
    with repository._lock, repository._connect() as connection:
        connection.execute(
            """
            UPDATE current_entities
            SET entity_version_id=(
                SELECT id FROM entity_versions
                WHERE profile_id=? AND entity_type='partner'
                LIMIT 1
            )
            WHERE profile_id=? AND entity_type='journal'
            """,
            (PROFILE, PROFILE),
        )
    with pytest.raises(SourceError, match="snapshot hash"):
        repository.published_snapshot(PROFILE)


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (
            {
                "partner_key": None,
                "debit_partner_id": 200,
                "credit_partner_id": 201,
            },
            "single-partner",
        ),
        (
            {"debit_analytic1": "CC-1", "credit_analytic1": "CC-2"},
            "cost-center",
        ),
        ({"credit_partner_id": 201}, "single-partner"),
        ({"source_sides": [0]}, "fBASE/fTRANS/fDBCR"),
    ],
)
def test_export_rejects_lossy_or_ambiguous_journal_projection(tmp_path, mutation, message):
    repository = _published_repository(tmp_path)
    snapshot = deepcopy(repository.published_snapshot(PROFILE))
    journal = next(item for item in snapshot["entities"] if item["entity_type"] == "journal")
    journal["payload"].update(mutation)
    with pytest.raises(ReconciliationError, match=message):
        build_canonical_journal(snapshot, profile_id=PROFILE, company_currency="AMD")


def test_export_requires_new_normalized_output_under_owner_only_parent(tmp_path):
    repository = _published_repository(tmp_path)
    existing = tmp_path / "existing"
    existing.mkdir()
    with pytest.raises(ContractError, match="already exists"):
        export_canonical_journal(
            database=repository.path,
            profile_id=PROFILE,
            output_dir=existing,
            company_currency="AMD",
        )
    with pytest.raises(ContractError, match="absolute"):
        export_canonical_journal(
            database=repository.path,
            profile_id=PROFILE,
            output_dir=Path("relative-output"),
            company_currency="AMD",
        )


def test_empty_repository_cannot_export(tmp_path):
    os.chmod(tmp_path, 0o700)
    repository = MirrorRepository(tmp_path / "empty.sqlite3")
    with pytest.raises(SourceError, match="no published mirror snapshot"):
        export_canonical_journal(
            database=repository.path,
            profile_id=PROFILE,
            output_dir=tmp_path / "output",
            company_currency="AMD",
        )
