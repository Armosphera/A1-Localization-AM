from pathlib import Path

from scripts.validate_translations import validate_po

ROOT = Path(__file__).resolve().parents[1]


def test_valid_po_has_no_blocking_issues():
    issues = validate_po(ROOT / "tests" / "fixtures" / "translations" / "hy_valid.po")
    assert not [issue for issue in issues if issue.severity == "blocking"]


def test_invalid_po_detects_placeholder_and_tag_mismatch():
    issues = validate_po(ROOT / "tests" / "fixtures" / "translations" / "hy_invalid.po")
    codes = {issue.code for issue in issues}
    assert "printf_placeholder_mismatch" in codes
    assert "html_tag_mismatch" in codes
