import hashlib

from scripts.review_arlis_coa import validate_rows


def test_coa_review_requires_all_classes():
    rows = [
        {"source_act_number": "N 39-Ն", "source_url": "u", "version_code": "v", "valid_from": "2026-03-25", "account_code": str(i), "parent_code": "", "level": "1", "class_code": str(i), "class_name_hy": f"class {i}", "account_name_hy": f"class {i}", "statement_section": "section", "review_status": "class_seed"}
        for i in range(1, 10)
    ]
    report = validate_rows(rows, require_approved=True)
    assert report["status"] == "valid"
    assert report["class_coverage"] == [str(i) for i in range(1, 10)]


def test_coa_review_catches_class_mismatch():
    rows = [
        {"source_act_number": "N 39-Ն", "source_url": "u", "version_code": "v", "valid_from": "2026-03-25", "account_code": str(i), "parent_code": "", "level": "1", "class_code": str(i), "class_name_hy": f"class {i}", "account_name_hy": f"class {i}", "statement_section": "section", "review_status": "class_seed"}
        for i in range(1, 10)
    ]
    rows.append({"source_act_number": "N 39-Ն", "source_url": "u", "version_code": "v", "valid_from": "2026-03-25", "account_code": "211", "parent_code": "", "level": "3", "class_code": "1", "class_name_hy": "bad", "account_name_hy": "bad", "statement_section": "section", "review_status": "approved"})
    report = validate_rows(rows)
    assert report["status"] == "needs_fix"
    assert any(error["code"] == "class_code_mismatch" for error in report["errors"])


def test_coa_review_requires_resolution_note_for_approved_source_issue():
    source_hash = "a" * 64
    rows = []
    for i in range(1, 10):
        locator = f"table=4;row={i};line={i}"
        row_hash = hashlib.sha256(f"row-{i}".encode()).hexdigest()
        candidate_id = hashlib.sha256(f"{source_hash}|{locator}|{row_hash}".encode()).hexdigest()
        rows.append(
            {
                "source_act_number": "N 39-Ն",
                "source_url": "u",
                "version_code": "v",
                "valid_from": "2026-03-25",
                "account_code": str(i),
                "parent_code": "",
                "level": "1",
                "class_code": str(i),
                "class_name_hy": f"class {i}",
                "account_name_hy": f"class {i}",
                "statement_section": "section",
                "normal_balance": "both",
                "review_status": "approved",
                "account_kind": "class",
                "source_document_sha256": source_hash,
                "source_locator": locator,
                "source_row_sha256": row_hash,
                "source_account_code_raw": str(i),
                "source_name_raw": f"class {i}",
                "candidate_row_id": candidate_id,
                "extraction_issues": "duplicate_account_code" if i == 1 else "",
                "notes": "",
            }
        )
    report = validate_rows(
        rows,
        require_approved=True,
        require_provenance=True,
        require_review_fields=True,
    )
    assert report["status"] == "needs_fix"
    assert report["error_counts"] == {"unresolved_extraction_issue": 1}

    rows[0]["notes"] = "Finance reviewer resolved the source conflict against the signed review evidence."
    report = validate_rows(
        rows,
        require_approved=True,
        require_provenance=True,
        require_review_fields=True,
    )
    assert report["status"] == "valid"
