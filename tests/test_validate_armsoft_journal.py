from pathlib import Path

from scripts.validate_armsoft_journal import validate_csv

ROOT = Path(__file__).resolve().parents[1]


def test_balanced_journal_is_valid():
    report = validate_csv(ROOT / "tests" / "fixtures" / "armsoft_balanced_journal.csv")
    assert report.status == "valid"
    assert report.debit_total == "1000.00"
    assert report.credit_total == "1000.00"
    assert not report.errors


def test_unbalanced_journal_is_quarantined():
    report = validate_csv(ROOT / "tests" / "fixtures" / "armsoft_unbalanced_journal.csv")
    assert report.status == "quarantined"
    assert any(error.code == "unbalanced_batch" for error in report.errors)
