from datetime import date
from pathlib import Path

from a1_finance_import.parser import parse_journal_csv
from a1_finance_import.validator import load_account_mapping, validate_batch

ROOT = Path(__file__).resolve().parents[1]


def test_balanced_fixture_validates():
    mapping = load_account_mapping(ROOT / "tests/fixtures/armsoft_accounts_mapping.csv")
    batch = parse_journal_csv(
        ROOT / "tests/fixtures/armsoft_balanced_journal.csv",
        source_system="armsoft",
        accounting_date=date(2026, 7, 1),
        period="2026-07",
    )
    report = validate_batch(batch, account_mapping=mapping)
    assert report.status == "validated"
    assert report.ok()
    assert report.batch.total_debit() == report.batch.total_credit()


def test_unbalanced_fixture_quarantines():
    mapping = load_account_mapping(ROOT / "tests/fixtures/armsoft_accounts_mapping.csv")
    batch = parse_journal_csv(
        ROOT / "tests/fixtures/armsoft_unbalanced_journal.csv",
        source_system="armsoft",
        accounting_date=date(2026, 7, 1),
        period="2026-07",
    )
    report = validate_batch(batch, account_mapping=mapping)
    assert report.status == "quarantined"
    assert any(error.code == "unbalanced_batch" for error in report.errors)


def test_duplicate_hash_quarantines():
    mapping = load_account_mapping(ROOT / "tests/fixtures/armsoft_accounts_mapping.csv")
    batch = parse_journal_csv(
        ROOT / "tests/fixtures/armsoft_balanced_journal.csv",
        source_system="armsoft",
        accounting_date=date(2026, 7, 1),
        period="2026-07",
    )
    report = validate_batch(batch, account_mapping=mapping, known_file_hashes={batch.file_hash})
    assert report.status == "quarantined"
    assert any(error.code == "duplicate_file" for error in report.errors)
