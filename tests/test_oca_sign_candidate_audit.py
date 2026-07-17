from __future__ import annotations

from pathlib import Path

import pytest

from scripts import audit_oca_sign_candidate as sign_audit


ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "addons_oca" / "sign_oca"


def test_exact_sign_candidate_remains_fail_closed_on_all_reviewed_blockers():
    result = sign_audit.audit(MODULE)

    assert result["decision"] == "held"
    assert result["finding_count"] == 6
    assert {finding["id"] for finding in result["findings"]} == (
        sign_audit.EXPECTED_HOLD_FINDINGS
    )
    assert {finding["severity"] for finding in result["findings"]} == {
        "critical",
        "high",
    }


def test_integrity_change_requires_fresh_security_review(tmp_path):
    target = tmp_path / "sign_oca"
    target.mkdir()
    for source in MODULE.rglob("*"):
        relative = source.relative_to(MODULE)
        destination = target / relative
        if source.is_dir():
            destination.mkdir(exist_ok=True)
        else:
            destination.write_bytes(source.read_bytes())

    request_path = target / "models" / "sign_oca_request.py"
    request_source = request_path.read_text(encoding="utf-8")
    request_path.write_text(
        request_source.replace("hashlib.sha1(signed_pdf)", "hashlib.sha256(signed_pdf)"),
        encoding="utf-8",
    )

    with pytest.raises(sign_audit.SignAuditError, match="fresh security review"):
        sign_audit.audit(target)
