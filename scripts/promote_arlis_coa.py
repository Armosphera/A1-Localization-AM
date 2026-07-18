#!/usr/bin/env python3
"""Promote a reviewed, hash-bound ARLIS COA workbook into the Odoo reference seed."""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import tempfile
from pathlib import Path

if __package__:
    from .review_arlis_coa import read_rows, sha256_file, validate_rows
else:
    from review_arlis_coa import read_rows, sha256_file, validate_rows

GATE = "ARLIS_39N_COA_H3"
DECISION = "APPROVE"
DECLARATION = (
    "I approve the exact reviewed ARLIS N 39-Ն chart-of-accounts workbook as the A1 Suite reference and mapping "
    "seed. I reviewed every source anomaly and understand that this does not authorize native Odoo accounting."
)
SOURCE_VERSION_EXTERNAL_ID = "a1_coa_version_arlis_39n_2026"
OUTPUT_FIELDNAMES = [
    "id",
    "version_id:id",
    "class_code",
    "account_code",
    "account_name_hy",
    "account_name_ru",
    "account_name_en",
    "parent_code",
    "level",
    "normal_balance",
    "account_type",
    "statement_section",
]
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _load_json(path: Path) -> dict[str, object]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    _require(isinstance(payload, dict), f"{path.name} must contain a JSON object")
    return payload


def _external_id(code: str, kind: str) -> str:
    if kind == "class":
        return f"a1_coa_class_{code}"
    normalized = re.sub(r"[^a-zA-Z0-9]+", "_", code).strip("_").lower()
    prefix = "a1_coa_group_range" if kind == "group_range" else "a1_coa_account"
    return f"{prefix}_{normalized}"


def _write_seed(rows: list[dict[str, str]], output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temp_name = tempfile.mkstemp(prefix=f".{output.name}.", suffix=".tmp", dir=output.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=OUTPUT_FIELDNAMES)
            writer.writeheader()
            for row in rows:
                kind = row["account_kind"]
                writer.writerow(
                    {
                        "id": _external_id(row["account_code"], kind),
                        "version_id:id": SOURCE_VERSION_EXTERNAL_ID,
                        "class_code": row["class_code"],
                        "account_code": row["account_code"],
                        "account_name_hy": row["account_name_hy"],
                        "account_name_ru": row.get("account_name_ru", ""),
                        "account_name_en": row.get("account_name_en", ""),
                        "parent_code": row["parent_code"],
                        "level": row["level"],
                        "normal_balance": row["normal_balance"],
                        "account_type": kind,
                        "statement_section": row["statement_section"],
                    }
                )
        os.replace(temp_name, output)
    except Exception:
        Path(temp_name).unlink(missing_ok=True)
        raise


def promote(
    *,
    reviewed_csv: Path,
    review_report_path: Path,
    candidate_manifest_path: Path,
    signature_path: Path,
    output_path: Path,
    receipt_path: Path,
) -> dict[str, object]:
    rows = read_rows(reviewed_csv, require_provenance=True)
    validation = validate_rows(
        rows,
        require_approved=True,
        require_provenance=True,
        require_review_fields=True,
    )
    _require(validation["status"] == "valid", f"reviewed workbook is not promotable: {validation['error_counts']}")

    reviewed_sha256 = sha256_file(reviewed_csv)
    review_report = _load_json(review_report_path)
    _require(review_report.get("status") == "valid", "validator receipt is not valid")
    _require(review_report.get("input_sha256") == reviewed_sha256, "validator receipt is not bound to reviewed workbook")
    _require(review_report.get("row_count") == len(rows), "validator receipt row count differs from reviewed workbook")
    _require(review_report.get("error_counts") == {}, "validator receipt contains errors")

    candidate_manifest = _load_json(candidate_manifest_path)
    source_document_sha256 = validation["source_document_sha256"]
    _require(
        candidate_manifest.get("input_sha256") == source_document_sha256,
        "candidate manifest source hash differs from reviewed workbook",
    )
    _require(candidate_manifest.get("source_act_number") == "N 39-Ն", "candidate manifest act number is invalid")
    _require(candidate_manifest.get("version_code") == "ARLIS-39N-2026", "candidate manifest version is invalid")

    signature = _load_json(signature_path)
    bindings = {
        "schema_version": 1,
        "gate": GATE,
        "decision": DECISION,
        "reviewed_workbook_sha256": reviewed_sha256,
        "validator_receipt_sha256": sha256_file(review_report_path),
        "candidate_manifest_sha256": sha256_file(candidate_manifest_path),
        "source_document_sha256": source_document_sha256,
        "reviewed_row_count": len(rows),
        "declaration": DECLARATION,
    }
    for field, expected in bindings.items():
        _require(signature.get(field) == expected, f"signature field {field!r} is missing or differs")
    _require(bool(str(signature.get("review_date", "")).strip()), "signature review_date is required")
    _require(bool(str(signature.get("approval_authority", "")).strip()), "signature approval_authority is required")
    for field in (
        "reviewed_workbook_sha256",
        "validator_receipt_sha256",
        "candidate_manifest_sha256",
        "source_document_sha256",
    ):
        _require(bool(SHA256_RE.fullmatch(str(signature[field]))), f"signature field {field!r} is not a SHA-256")

    _write_seed(rows, output_path)
    receipt = {
        "schema_version": 1,
        "status": "promoted",
        "gate": GATE,
        "source_document_sha256": source_document_sha256,
        "candidate_manifest_sha256": sha256_file(candidate_manifest_path),
        "reviewed_workbook_sha256": reviewed_sha256,
        "validator_receipt_sha256": sha256_file(review_report_path),
        "signature_sha256": sha256_file(signature_path),
        "output_file": output_path.name,
        "output_sha256": sha256_file(output_path),
        "row_count": len(rows),
        "native_odoo_accounting_authorized": False,
    }
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Promote a signed ARLIS COA review into the Odoo reference seed.")
    parser.add_argument("--reviewed-csv", required=True)
    parser.add_argument("--review-report", required=True)
    parser.add_argument("--candidate-manifest", required=True)
    parser.add_argument("--signature", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--receipt")
    args = parser.parse_args(argv)
    output_path = Path(args.output)
    receipt_path = Path(args.receipt) if args.receipt else output_path.with_suffix(".promotion-receipt.json")
    receipt = promote(
        reviewed_csv=Path(args.reviewed_csv),
        review_report_path=Path(args.review_report),
        candidate_manifest_path=Path(args.candidate_manifest),
        signature_path=Path(args.signature),
        output_path=output_path,
        receipt_path=receipt_path,
    )
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
