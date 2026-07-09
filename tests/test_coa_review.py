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
