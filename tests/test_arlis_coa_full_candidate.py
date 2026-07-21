import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_full_candidate_is_hash_bound_and_fail_closed():
    manifest_path = PROCESSED / "arlis_39n_coa_candidate_manifest.json"
    candidate_csv = PROCESSED / "arlis_39n_coa_candidate.csv"
    candidate_json = PROCESSED / "arlis_39n_coa_candidate.json"
    rejected_csv = PROCESSED / "arlis_39n_coa_rejected_rows.csv"
    validation_path = PROCESSED / "arlis_39n_coa_candidate_validation.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    validation = json.loads(validation_path.read_text(encoding="utf-8"))

    assert manifest["input_sha256"] == "6cb38cdcf79b9f5f4a439ee2c1c41366e0e562148ba4f4e671768f67ea0ef2c3"
    assert manifest["candidate_row_count"] == 961
    assert manifest["unique_account_code_count"] == 959
    assert manifest["review_item_count"] == 11
    assert manifest["class_coverage"] == [str(value) for value in range(1, 10)]
    assert manifest["candidate_csv_sha256"] == _sha256(candidate_csv)
    assert manifest["candidate_json_sha256"] == _sha256(candidate_json)
    assert manifest["rejected_csv_sha256"] == _sha256(rejected_csv)
    assert manifest["promotion_status"].startswith("blocked_")
    assert validation["status"] == "needs_fix"
    assert validation["input_sha256"] == manifest["candidate_csv_sha256"]

    with candidate_csv.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    code_counts = Counter(row["account_code"] for row in rows)
    assert len(rows) == 961
    assert {code for code, count in code_counts.items() if count > 1} == {"6222", "719"}
    assert len({row["candidate_row_id"] for row in rows}) == len(rows)

    with rejected_csv.open(encoding="utf-8", newline="") as handle:
        rejected = list(csv.DictReader(handle))
    assert len(rejected) == 11
    assert len({row["issue_fingerprint"] for row in rejected}) == len(rejected)


def test_reviewed_full_candidate_is_the_exact_installed_seed():
    installed_seed = ROOT / "addons_a1" / "a1_l10n_am_coa_reference" / "data" / "a1.coa.account.csv"
    completion = json.loads((ROOT / "data" / "review" / "arlis_39n_coa_h3_completion.json").read_text(encoding="utf-8"))
    with installed_seed.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert completion["status"] == "PASS_H3_COMPLETE"
    assert completion["native_odoo_accounting_authorized"] is False
    assert completion["promoted_seed_sha256"] == _sha256(installed_seed)
    assert len(rows) == completion["approved_row_count"] == 961
    assert len({row["account_code"] for row in rows}) == 961
    assert {row["account_code"] for row in rows if row["account_type"] == "class"} == {
        str(value) for value in range(1, 10)
    }
    assert _sha256(installed_seed) != _sha256(PROCESSED / "arlis_39n_coa_candidate.csv")

    source_xml = (ROOT / "addons_a1" / "a1_l10n_am_coa_reference" / "data" / "coa_source.xml").read_text(
        encoding="utf-8"
    )
    assert "6cb38cdcf79b9f5f4a439ee2c1c41366e0e562148ba4f4e671768f67ea0ef2c3" in source_xml
    assert "approved through the hash-bound H3 workflow" in source_xml
    assert "does not authorize native Odoo accounting" in source_xml
