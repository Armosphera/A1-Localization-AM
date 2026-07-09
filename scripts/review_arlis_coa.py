#!/usr/bin/env python3
"""Validate human-reviewed ARLIS N 39-Ն chart-of-accounts CSV before Odoo seed generation."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

REQUIRED_COLUMNS = {
    "source_act_number", "source_url", "version_code", "valid_from", "account_code",
    "parent_code", "level", "class_code", "class_name_hy", "account_name_hy",
    "statement_section", "review_status"
}
APPROVED_STATUSES = {"approved", "class_seed", "reviewed"}
VALID_CLASSES = {str(i) for i in range(1, 10)}


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError("COA review CSV has no headers")
        missing = REQUIRED_COLUMNS - {h.strip() for h in reader.fieldnames}
        if missing:
            raise ValueError(f"COA review CSV missing required columns: {sorted(missing)}")
        return [{k: (v or "").strip() for k, v in row.items()} for row in reader]


def validate_rows(rows: list[dict[str, str]], *, require_approved: bool = False) -> dict[str, object]:
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    codes: set[str] = set()
    for index, row in enumerate(rows, start=2):
        code = row.get("account_code", "")
        class_code = row.get("class_code", "")
        if not code:
            errors.append({"row": str(index), "code": "missing_account_code", "message": "account_code is empty"})
            continue
        if code in codes:
            errors.append({"row": str(index), "code": "duplicate_account_code", "message": f"duplicate account_code {code}"})
        codes.add(code)
        if class_code not in VALID_CLASSES:
            errors.append({"row": str(index), "code": "invalid_class", "message": f"class_code {class_code!r} is invalid"})
        if code and class_code and not code.startswith(class_code):
            errors.append({"row": str(index), "code": "class_code_mismatch", "message": f"account_code {code} does not belong to class {class_code}"})
        parent = row.get("parent_code", "")
        if parent and parent not in codes:
            # Parent may appear later in a manually sorted file, so keep as warning here.
            warnings.append({"row": str(index), "code": "parent_not_seen_before", "message": f"parent_code {parent} was not seen before this row"})
        if require_approved and row.get("review_status", "") not in APPROVED_STATUSES:
            errors.append({"row": str(index), "code": "not_approved", "message": f"review_status {row.get('review_status')} is not approved"})
    class_coverage = sorted({row.get("class_code", "") for row in rows if row.get("class_code") in VALID_CLASSES})
    if set(class_coverage) != VALID_CLASSES:
        errors.append({"row": "0", "code": "missing_class_coverage", "message": f"classes present: {class_coverage}; expected 1..9"})
    return {
        "status": "valid" if not errors else "needs_fix",
        "row_count": len(rows),
        "class_coverage": class_coverage,
        "errors": errors,
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Review/validate ARLIS COA CSV before production seed generation.")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", help="JSON review report path")
    parser.add_argument("--require-approved", action="store_true")
    args = parser.parse_args(argv)
    report = validate_rows(read_rows(Path(args.input)), require_approved=args.require_approved)
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).write_text(payload + "\n", encoding="utf-8")
    else:
        print(payload)
    return 0 if report["status"] == "valid" else 2


if __name__ == "__main__":
    raise SystemExit(main())
