"""ARLIS COA H3 accountant-workbook regressions."""

from __future__ import annotations

import csv
import io
import json
import stat
from copy import deepcopy
from pathlib import Path

import pytest

from scripts import arlis_coa_h3_review_workbook as workbook
from scripts.build_arlis_coa_h3_packet import (
    CLASS_BALANCE,
    CORROBORATION_PARAGRAPHS,
    EXTRA_FIELDNAMES,
    apply_structural_corrections,
)
from scripts.extract_arlis_coa import ACCOUNT_FIELDNAMES
from scripts.review_arlis_coa import read_rows, validate_rows

openpyxl = pytest.importorskip("openpyxl", reason="H3 workbook tests require the pinned openpyxl runtime")

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = ROOT / "data/processed/arlis_39n_coa_candidate.csv"


def _evidence() -> dict[str, dict[str, object]]:
    return {
        key: {"line": index, "sha256": value, "text": key}
        for index, (key, value) in enumerate(CORROBORATION_PARAGRAPHS.items(), start=1)
    }


def _csv_bytes(rows: list[dict[str, str]]) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=[*ACCOUNT_FIELDNAMES, *EXTRA_FIELDNAMES], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


@pytest.fixture(scope="module")
def current_packet() -> dict:
    rows = [
        {**row, **{field: "" for field in EXTRA_FIELDNAMES}}
        for row in read_rows(CANDIDATE, require_provenance=True)
    ]
    changes = apply_structural_corrections(rows, _evidence())
    for row in rows:
        row["normal_balance"] = CLASS_BALANCE[row["class_code"]]
        row["review_status"] = "pending_h3_review"
        row["h3_suggestion_basis"] = "class_default_requires_h3"
    csv_payload = _csv_bytes(rows)
    source_document_sha256 = rows[0]["source_document_sha256"]
    receipt = {
        "schema_version": 1,
        "status": "PENDING_H3_ACCOUNTANT_REVIEW",
        "release_effect": "HOLD",
        "product": workbook.PRODUCT,
        "gate": workbook.GATE,
        "source_document_sha256": source_document_sha256,
        "candidate_manifest_sha256": "2" * 64,
        "candidate_csv_sha256": "3" * 64,
        "pre_review_csv_sha256": workbook.sha256_bytes(csv_payload),
        "row_count": 961,
        "unique_account_code_count": 961,
        "source_review_item_count": 11,
        "source_correction_count": 19,
        "promotion_probe_error_counts": {"not_approved": 961},
        "promotion_authorized": False,
        "native_odoo_accounting_authorized": False,
        "ai_pre_review_is_h3_approval": False,
        "changes": changes,
    }
    receipt_payload = workbook.canonical_bytes(receipt)
    packet = workbook.build_packet(csv_payload, receipt_payload)
    packet["fixture_csv_payload"] = csv_payload
    packet["fixture_receipt_payload"] = receipt_payload
    return packet


@pytest.fixture(scope="module")
def approved_workbook(tmp_path_factory: pytest.TempPathFactory, current_packet: dict) -> Path:
    path = tmp_path_factory.mktemp("arlis-h3") / "approved.xlsx"
    value = openpyxl.load_workbook(io.BytesIO(current_packet["workbook_bytes"]))
    sheet = value[workbook.SHEETS[2]]
    decision_column = workbook.REVIEW_FIELDS.index("decision") + 1
    for row_number in range(2, sheet.max_row + 1):
        sheet.cell(row_number, decision_column).value = "APPROVE"
    value.save(path)
    path.chmod(0o600)
    return path


def _copy_workbook(source: Path, target: Path):
    target.write_bytes(source.read_bytes())
    target.chmod(0o600)


def test_workbook_is_deterministic_and_risk_tiered(current_packet: dict):
    rebuilt = workbook.build_workbook(current_packet)

    assert rebuilt == current_packet["workbook_bytes"]
    assert openpyxl.LXML is False
    assert current_packet["manifest"]["row_count"] == 961
    assert sum(current_packet["manifest"]["review_tier_counts"].values()) == 961
    assert current_packet["manifest"]["review_workbook_tool_sha256"] == workbook.sha256_bytes(
        Path(workbook.__file__).resolve().read_bytes()
    )
    assert current_packet["manifest"]["promotion_authorized"] is False
    assert current_packet["manifest"]["unsigned_workbook_is_h3_approval"] is False


def test_incomplete_review_is_rejected(tmp_path: Path, current_packet: dict):
    path = tmp_path / "incomplete.xlsx"
    path.write_bytes(current_packet["workbook_bytes"])
    path.chmod(0o600)

    with pytest.raises(workbook.H3WorkbookError, match="field decision is required"):
        workbook.inspect_reviewed_workbook(path, current_packet)


def test_static_cell_tampering_is_rejected(tmp_path: Path, current_packet: dict):
    path = tmp_path / "tampered.xlsx"
    value = openpyxl.load_workbook(io.BytesIO(current_packet["workbook_bytes"]))
    value[workbook.SHEETS[2]].cell(2, workbook.REVIEW_FIELDS.index("proposed_account_code") + 1).value = "9999"
    value.save(path)
    path.chmod(0o600)

    with pytest.raises(workbook.H3WorkbookError, match="immutable cell drifted"):
        workbook.inspect_reviewed_workbook(path, current_packet)


def test_formula_input_is_rejected(tmp_path: Path, approved_workbook: Path, current_packet: dict):
    path = tmp_path / "formula.xlsx"
    value = openpyxl.load_workbook(approved_workbook)
    value[workbook.SHEETS[2]].cell(2, workbook.REVIEW_FIELDS.index("reviewer_note") + 1).value = '=HYPERLINK("x")'
    value.save(path)
    path.chmod(0o600)

    with pytest.raises(workbook.H3WorkbookError, match="contains a formula"):
        workbook.inspect_reviewed_workbook(path, current_packet)


def test_complete_approval_round_trips_without_rewriting_source_identity(
    approved_workbook: Path,
    current_packet: dict,
):
    before = {
        row["candidate_row_id"]: (
            row["source_document_sha256"],
            row["source_locator"],
            row["source_row_sha256"],
            row["source_account_code_raw"],
            row["source_name_raw"],
        )
        for row in current_packet["rows"]
    }

    result = workbook.inspect_reviewed_workbook(approved_workbook, current_packet)

    assert result["status"] == "READY_FOR_H3_SIGNOFF"
    assert result["outcomes"] == {"APPROVE": 961}
    assert result["validator"]["status"] == "valid"
    assert all(row["review_status"] == "approved" for row in result["final_rows"])
    assert all(
        before[row["candidate_row_id"]]
        == (
            row["source_document_sha256"],
            row["source_locator"],
            row["source_row_sha256"],
            row["source_account_code_raw"],
            row["source_name_raw"],
        )
        for row in result["final_rows"]
    )


def test_valid_name_correction_requires_note_and_remains_structurally_valid(
    tmp_path: Path,
    approved_workbook: Path,
    current_packet: dict,
):
    path = tmp_path / "corrected.xlsx"
    value = openpyxl.load_workbook(approved_workbook)
    sheet = value[workbook.SHEETS[2]]
    sheet.cell(2, workbook.REVIEW_FIELDS.index("decision") + 1).value = "CORRECT"
    sheet.cell(2, workbook.REVIEW_FIELDS.index("final_name_hy") + 1).value = "Ոչ ընթացիկ ակտիվներ (ստուգված)"
    sheet.cell(2, workbook.REVIEW_FIELDS.index("reviewer_note") + 1).value = "Հաստատված խմբագրական ճշտում"
    value.save(path)
    path.chmod(0o600)

    result = workbook.inspect_reviewed_workbook(path, current_packet)

    assert result["status"] == "READY_FOR_H3_SIGNOFF"
    assert result["outcomes"] == {"APPROVE": 960, "CORRECT": 1}
    assert result["validator"]["status"] == "valid"
    assert result["final_rows"][0]["account_name_hy"].endswith("(ստուգված)")


def test_reject_keeps_export_fail_closed(
    tmp_path: Path,
    approved_workbook: Path,
    current_packet: dict,
):
    path = tmp_path / "rejected.xlsx"
    value = openpyxl.load_workbook(approved_workbook)
    sheet = value[workbook.SHEETS[2]]
    sheet.cell(2, workbook.REVIEW_FIELDS.index("decision") + 1).value = "REJECT"
    sheet.cell(2, workbook.REVIEW_FIELDS.index("reviewer_note") + 1).value = "Վերադարձնել լրացուցիչ քննության"
    value.save(path)
    path.chmod(0o600)
    inspected = workbook.inspect_reviewed_workbook(path, current_packet)
    assert inspected["status"] == "RETURN_FOR_CORRECTION"

    reviewed_csv = tmp_path / "reviewed.csv"
    with pytest.raises(workbook.H3WorkbookError, match="not exportable"):
        workbook.export_review(
            reviewed_workbook=path,
            packet=current_packet,
            reviewed_csv=reviewed_csv,
            validator_receipt=tmp_path / "validator.json",
            signoff_template=tmp_path / "signoff.json",
        )
    assert not reviewed_csv.exists()


def test_export_writes_bound_owner_only_csv_receipt_and_signoff_template(
    tmp_path: Path,
    approved_workbook: Path,
    current_packet: dict,
):
    reviewed = tmp_path / "reviewed.csv"
    validator = tmp_path / "validator.json"
    signoff = tmp_path / "signoff.json"

    result = workbook.export_review(
        reviewed_workbook=approved_workbook,
        packet=current_packet,
        reviewed_csv=reviewed,
        validator_receipt=validator,
        signoff_template=signoff,
    )

    assert result["status"] == "PASS_H3_REVIEWED_WORKBOOK_EXPORT"
    assert result["outcomes"] == {"APPROVE": 961}
    assert validate_rows(
        read_rows(reviewed, require_provenance=True),
        require_approved=True,
        require_provenance=True,
        require_review_fields=True,
    )["status"] == "valid"
    assert all(stat.S_IMODE(path.stat().st_mode) == 0o600 for path in (reviewed, validator, signoff))
    validator_payload = validator.read_bytes()
    validator_value = json.loads(validator_payload)
    signoff_value = json.loads(signoff.read_bytes())
    assert validator_payload == workbook.canonical_bytes(validator_value)
    assert validator_value["status"] == "PASS_H3_REVIEWED_WORKBOOK_EXPORT"
    assert signoff_value["reviewed_workbook_sha256"] == workbook.sha256_bytes(reviewed.read_bytes())
    assert signoff_value["validator_receipt_sha256"] == workbook.sha256_bytes(validator_payload)
    assert signoff_value["decision"] == ""
    assert signoff_value["ai_generated_accounting_approval"] is False


def test_manifest_drift_is_detected_before_review(tmp_path: Path, current_packet: dict):
    pre_review = tmp_path / "pre-review.csv"
    receipt = tmp_path / "receipt.json"
    manifest = deepcopy(current_packet["manifest"])
    manifest["row_count"] = 960
    manifest_path = tmp_path / "manifest.json"
    pre_review.write_bytes(current_packet["fixture_csv_payload"])
    receipt.write_bytes(current_packet["fixture_receipt_payload"])
    manifest_path.write_bytes(workbook.canonical_bytes(manifest))
    for path in (pre_review, receipt, manifest_path):
        path.chmod(0o600)

    with pytest.raises(workbook.H3WorkbookError, match="manifest differs"):
        workbook.load_packet(pre_review, receipt, manifest_path)
