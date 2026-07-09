#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

REQUIRED = {"source_field", "target_model", "target_field", "approved"}
FORBIDDEN_TARGET_MODELS = {"account.move", "account.move.line", "account.journal", "account.account", "account.tax"}


def truthy(value: str) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "y", "approved"}


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate a reviewed legacy field mapping file.")
    parser.add_argument("field_map")
    parser.add_argument("--require-approved", action="store_true")
    args = parser.parse_args()
    errors: list[str] = []
    with Path(args.field_map).open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        missing = REQUIRED - set(reader.fieldnames or [])
        if missing:
            errors.append(f"Missing columns: {sorted(missing)}")
        rows = list(reader)
    approved_count = 0
    for i, row in enumerate(rows, start=2):
        target_model = (row.get("target_model") or "").strip()
        target_field = (row.get("target_field") or "").strip()
        approved = truthy(row.get("approved", ""))
        if approved:
            approved_count += 1
            if not target_model or not target_field:
                errors.append(f"Row {i}: approved row must have target_model and target_field")
            if target_model in FORBIDDEN_TARGET_MODELS or target_model.startswith("account."):
                errors.append(f"Row {i}: accounting target model is forbidden in legacy staging: {target_model}")
        if any(secret in json.dumps(row).lower() for secret in ["finance2024", "password", "__viewstate", "eventvalidation"]):
            errors.append(f"Row {i}: field map appears to contain a secret/raw hidden field")
    if args.require_approved and approved_count == 0:
        errors.append("No approved mapping rows found")
    if errors:
        print(json.dumps({"ok": False, "errors": errors}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps({"ok": True, "rows": len(rows), "approved_rows": approved_count}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
