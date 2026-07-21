import copy
import hashlib
from pathlib import Path

from scripts.build_arlis_coa_h3_packet import (
    CLASS_BALANCE,
    CORROBORATION_PARAGRAPHS,
    H3PacketError,
    apply_structural_corrections,
    infer_balance_suggestions,
    source_lines,
    verify_corroboration,
)
from scripts.review_arlis_coa import read_rows, validate_rows

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = ROOT / "data/processed/arlis_39n_coa_candidate.csv"
IMMUTABLE_SOURCE_FIELDS = {
    "source_act_number",
    "source_url",
    "version_code",
    "valid_from",
    "source_document_sha256",
    "source_locator",
    "source_row_sha256",
    "source_account_code_raw",
    "source_name_raw",
    "candidate_row_id",
    "extraction_issues",
}


def _evidence():
    return {
        key: {"line": index, "sha256": value, "text": key}
        for index, (key, value) in enumerate(CORROBORATION_PARAGRAPHS.items(), start=1)
    }


def test_source_corroboration_is_exact_and_fail_closed():
    evidence = _evidence()
    assert verify_corroboration(list(evidence.values())) == evidence

    tampered = list(evidence.values())
    tampered[0] = {**tampered[0], "sha256": "0" * 64}
    try:
        verify_corroboration(tampered)
    except H3PacketError as exc:
        assert "missing or ambiguous" in str(exc)
    else:
        raise AssertionError("tampered corroboration must fail")


def test_structural_proposals_resolve_all_official_candidate_errors_without_rewriting_source_identity():
    rows = read_rows(CANDIDATE, require_provenance=True)
    before = {
        row["candidate_row_id"]: {field: row[field] for field in IMMUTABLE_SOURCE_FIELDS}
        for row in rows
    }

    changes = apply_structural_corrections(rows, _evidence())
    report = validate_rows(rows, require_provenance=True)

    assert report["status"] == "valid"
    assert report["row_count"] == 961
    assert report["unique_account_code_count"] == 961
    assert len(changes) == 19
    assert {row["account_code"] for row in rows}.issuperset({"1371", "1372", "1374", "6223", "7194", "94-95"})
    assert "1361" not in {row["account_code"] for row in rows}
    assert "1362" not in {row["account_code"] for row in rows}
    assert "1364" not in {row["account_code"] for row in rows}
    assert all(row["parent_code"] == "94-95" for row in rows if row["account_code"][:2] in {"94", "95"} and row["account_kind"] == "first_order")
    assert all(
        {field: row[field] for field in IMMUTABLE_SOURCE_FIELDS} == before[row["candidate_row_id"]]
        for row in rows
    )


def test_balance_suggestions_prefer_official_instruction_and_keep_policy_fallbacks_explicit():
    html = "\n".join(
        [
            f"<p>{'ՀԱՇՎԱՊԱՀԱԿԱՆ ՀԱՇՎԱՌՄԱՆ ՀԱՇԻՎՆԵՐԻ ԿԻՐԱՌՄԱՆ ՀՐԱՀԱՆԳ'}</p>",
            "<p>Հաշիվ 111 «Ակտիվ»</p>",
            "<p>Հաշիվն ակտիվային է:</p>",
            "<p>Հաշիվ 147 «Խառը»</p>",
            "<p>1471 «Համախառն արժեք», ակտիվային հաշիվ, 1472 «Տարբերություն» ակտիվապասիվային հաշիվ:</p>",
            "<p>Հաշիվ 171 «Միավորումներ»</p>",
            "<p>Հաշիվ 331 «Շահույթ կամ վնաս»</p>",
            "<p>Հաշիվ 911 «Արտահաշվեկշռային»</p>",
            "<p>Հաշիվն ակտիվային է:</p>",
        ]
    )
    rows = [
        {"candidate_row_id": "111", "account_code": "111", "account_kind": "first_order", "class_code": "1", "parent_code": "11"},
        {"candidate_row_id": "1111", "account_code": "1111", "account_kind": "second_order", "class_code": "1", "parent_code": "111"},
        {"candidate_row_id": "147", "account_code": "147", "account_kind": "first_order", "class_code": "1", "parent_code": "14-15"},
        {"candidate_row_id": "1471", "account_code": "1471", "account_kind": "second_order", "class_code": "1", "parent_code": "147"},
        {"candidate_row_id": "1472", "account_code": "1472", "account_kind": "second_order", "class_code": "1", "parent_code": "147"},
        {"candidate_row_id": "171", "account_code": "171", "account_kind": "first_order", "class_code": "1", "parent_code": "16-17"},
        {"candidate_row_id": "331", "account_code": "331", "account_kind": "first_order", "class_code": "3", "parent_code": "33"},
        {"candidate_row_id": "911", "account_code": "911", "account_kind": "first_order", "class_code": "9", "parent_code": "91"},
        {"candidate_row_id": "9", "account_code": "9", "account_kind": "class", "class_code": "9", "parent_code": ""},
    ]

    suggestions = infer_balance_suggestions(rows, source_lines(html))

    assert suggestions["111"]["normal_balance"] == "debit"
    assert suggestions["111"]["basis"] == "official_instruction_direct"
    assert suggestions["1111"]["basis"] == "inherited_from_first_order_requires_h3"
    assert suggestions["147"]["normal_balance"] == "both"
    assert suggestions["1471"]["normal_balance"] == "debit"
    assert suggestions["1472"]["normal_balance"] == "both"
    assert suggestions["171"] == {
        "normal_balance": "both",
        "basis": "accounting_policy_fallback_requires_h3",
        "instruction_ref": "",
    }
    assert suggestions["331"]["normal_balance"] == "both"
    assert suggestions["911"]["normal_balance"] == "off_balance"
    assert suggestions["9"]["normal_balance"] == "off_balance"


def test_corrected_packet_still_rejects_every_unapproved_h3_row():
    rows = read_rows(CANDIDATE, require_provenance=True)
    prepared = copy.deepcopy(rows)
    apply_structural_corrections(prepared, _evidence())
    for row in prepared:
        row["normal_balance"] = CLASS_BALANCE[row["class_code"]]
        row["review_status"] = "pending_h3_review"
        if row["extraction_issues"] and not row["notes"]:
            row["notes"] = hashlib.sha256(row["candidate_row_id"].encode()).hexdigest()

    report = validate_rows(
        prepared,
        require_approved=True,
        require_provenance=True,
        require_review_fields=True,
    )

    assert report["status"] == "needs_fix"
    assert report["error_counts"] == {"not_approved": 961}
