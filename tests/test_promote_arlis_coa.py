import csv
import hashlib
import json
import stat

import pytest

from scripts.extract_arlis_coa import ACCOUNT_FIELDNAMES
from scripts.promote_arlis_coa import DECLARATION, REVIEW_SCOPE, promote
from scripts.review_arlis_coa import sha256_file, validate_rows


def _write_reviewed_workbook(path):
    source_hash = "c" * 64
    rows = []
    for class_code in range(1, 10):
        locator = f"table=4;row={class_code};line={class_code}"
        row_hash = hashlib.sha256(f"class-{class_code}".encode()).hexdigest()
        candidate_id = hashlib.sha256(f"{source_hash}|{locator}|{row_hash}".encode()).hexdigest()
        row = {field: "" for field in ACCOUNT_FIELDNAMES}
        row.update(
            {
                "source_act_number": "N 39-Ն",
                "source_url": "https://www.arlis.am/hy/acts/222875",
                "version_code": "ARLIS-39N-2026",
                "valid_from": "2026-03-25",
                "account_code": str(class_code),
                "parent_code": "",
                "level": "1",
                "class_code": str(class_code),
                "class_name_hy": f"Դաս {class_code}",
                "account_name_hy": f"Դաս {class_code}",
                "normal_balance": "both",
                "statement_section": "reviewed_section",
                "review_status": "class_seed",
                "account_kind": "class",
                "source_document_sha256": source_hash,
                "source_locator": locator,
                "source_row_sha256": row_hash,
                "source_account_code_raw": str(class_code),
                "source_name_raw": f"Դաս {class_code}",
                "candidate_row_id": candidate_id,
            }
        )
        rows.append(row)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=ACCOUNT_FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)
    return rows, source_hash


def _write_bound_inputs(tmp_path):
    reviewed_path = tmp_path / "reviewed.csv"
    rows, source_hash = _write_reviewed_workbook(reviewed_path)
    candidate_path = tmp_path / "candidate.csv"
    candidate_path.write_bytes(reviewed_path.read_bytes())
    report = validate_rows(
        rows,
        require_approved=True,
        require_provenance=True,
        require_review_fields=True,
    )
    report["input_file"] = reviewed_path.name
    report["input_sha256"] = sha256_file(reviewed_path)
    report_path = tmp_path / "review.json"
    report_path.write_text(json.dumps(report), encoding="utf-8")
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "source_act_number": "N 39-Ն",
                "version_code": "ARLIS-39N-2026",
                "input_sha256": source_hash,
                "candidate_csv_sha256": sha256_file(candidate_path),
                "candidate_row_count": len(rows),
            }
        ),
        encoding="utf-8",
    )
    signature_path = tmp_path / "signature.json"
    signature_path.write_text(
        json.dumps(
            {
                "schema_version": 2,
                "gate": "ARLIS_39N_COA_H3",
                "decision": "APPROVE",
                "reviewed_workbook_sha256": sha256_file(reviewed_path),
                "validator_receipt_sha256": sha256_file(report_path),
                "candidate_manifest_sha256": sha256_file(manifest_path),
                "candidate_csv_sha256": sha256_file(candidate_path),
                "source_document_sha256": source_hash,
                "reviewed_row_count": len(rows),
                "review_date": "2026-07-18",
                "approval_authority": "Test approval authority",
                "reviewer_identity": "Test finance reviewer",
                "reviewer_qualification": "Qualified test accountant",
                "review_scope": REVIEW_SCOPE,
                "provenance": "Direct test reviewer approval; fixture only.",
                "ai_generated_accounting_approval": False,
                "declaration": DECLARATION,
            }
        ),
        encoding="utf-8",
    )
    signature_path.chmod(0o600)
    return reviewed_path, report_path, manifest_path, candidate_path, signature_path


def test_promote_generates_hash_bound_odoo_seed(tmp_path):
    reviewed, report, manifest, candidate, signature = _write_bound_inputs(tmp_path)
    output = tmp_path / "a1.coa.account.csv"
    receipt = tmp_path / "receipt.json"

    result = promote(
        reviewed_csv=reviewed,
        review_report_path=report,
        candidate_manifest_path=manifest,
        candidate_csv_path=candidate,
        signature_path=signature,
        output_path=output,
        receipt_path=receipt,
    )

    assert result["status"] == "promoted_reference_seed"
    assert result["row_count"] == 9
    assert result["native_odoo_accounting_authorized"] is False
    assert output.exists()
    assert stat.S_IMODE(output.stat().st_mode) == 0o644
    assert receipt.exists()
    with output.open(encoding="utf-8", newline="") as handle:
        output_rows = list(csv.DictReader(handle))
    assert output_rows[0]["id"] == "a1_coa_class_1"


def test_promote_rejects_unbound_signature_before_writing(tmp_path):
    reviewed, report, manifest, candidate, signature = _write_bound_inputs(tmp_path)
    payload = json.loads(signature.read_text(encoding="utf-8"))
    payload["reviewed_workbook_sha256"] = "0" * 64
    signature.write_text(json.dumps(payload), encoding="utf-8")
    output = tmp_path / "a1.coa.account.csv"

    with pytest.raises(ValueError, match="reviewed_workbook_sha256"):
        promote(
            reviewed_csv=reviewed,
            review_report_path=report,
            candidate_manifest_path=manifest,
            candidate_csv_path=candidate,
            signature_path=signature,
            output_path=output,
            receipt_path=tmp_path / "receipt.json",
        )
    assert not output.exists()


def test_promote_rejects_rewritten_immutable_source_fields(tmp_path):
    reviewed, report, manifest, candidate, signature = _write_bound_inputs(tmp_path)
    rows = list(csv.DictReader(reviewed.open(encoding="utf-8", newline="")))
    rows[0]["source_name_raw"] = "rewritten source"
    with reviewed.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=ACCOUNT_FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)

    with pytest.raises(ValueError, match="immutable source field"):
        promote(
            reviewed_csv=reviewed,
            review_report_path=report,
            candidate_manifest_path=manifest,
            candidate_csv_path=candidate,
            signature_path=signature,
            output_path=tmp_path / "a1.coa.account.csv",
            receipt_path=tmp_path / "receipt.json",
        )


def test_promote_rejects_non_private_h3_signature(tmp_path):
    reviewed, report, manifest, candidate, signature = _write_bound_inputs(tmp_path)
    signature.chmod(0o644)

    with pytest.raises(ValueError, match="mode 0600"):
        promote(
            reviewed_csv=reviewed,
            review_report_path=report,
            candidate_manifest_path=manifest,
            candidate_csv_path=candidate,
            signature_path=signature,
            output_path=tmp_path / "a1.coa.account.csv",
            receipt_path=tmp_path / "receipt.json",
        )
