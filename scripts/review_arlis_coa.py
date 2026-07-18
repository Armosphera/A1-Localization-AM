#!/usr/bin/env python3
"""Fail-closed validation for reviewed ARLIS N 39-N COA candidates."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

REQUIRED_COLUMNS = {
    "source_act_number",
    "source_url",
    "version_code",
    "valid_from",
    "account_code",
    "parent_code",
    "level",
    "class_code",
    "class_name_hy",
    "account_name_hy",
    "statement_section",
    "review_status",
}
PROVENANCE_COLUMNS = {
    "account_kind",
    "source_document_sha256",
    "source_locator",
    "source_row_sha256",
    "source_account_code_raw",
    "source_name_raw",
    "candidate_row_id",
    "extraction_issues",
}
APPROVED_STATUSES = {"approved", "reviewed"}
VALID_CLASSES = {str(i) for i in range(1, 10)}
VALID_NORMAL_BALANCES = {"debit", "credit", "both", "off_balance"}
VALID_KINDS = {"class", "group", "group_range", "first_order", "second_order"}
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
GROUP_RANGE_RE = re.compile(r"^(?P<start>[1-9][0-9])-(?P<end>[1-9][0-9])$")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def read_rows(path: Path, *, require_provenance: bool = False) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError("COA review CSV has no headers")
        headers = {header.strip() for header in reader.fieldnames}
        missing = REQUIRED_COLUMNS - headers
        if require_provenance:
            missing |= PROVENANCE_COLUMNS - headers
        if missing:
            raise ValueError(f"COA review CSV missing required columns: {sorted(missing)}")
        return [{key: (value or "").strip() for key, value in row.items()} for row in reader]


def _infer_kind(row: dict[str, str]) -> str:
    if row.get("account_kind"):
        return row["account_kind"]
    code = row.get("account_code", "")
    if len(code) == 1:
        return "class"
    if GROUP_RANGE_RE.fullmatch(code):
        return "group_range"
    return {2: "group", 3: "first_order", 4: "second_order"}.get(len(code), "")


def _group_covers(group_code: str, prefix: str) -> bool:
    if group_code == prefix:
        return True
    match = GROUP_RANGE_RE.fullmatch(group_code)
    return bool(match and int(match.group("start")) <= int(prefix) <= int(match.group("end")))


def _add_issue(target: list[dict[str, str]], row: int, code: str, message: str) -> None:
    target.append({"row": str(row), "code": code, "message": message})


def validate_rows(
    rows: list[dict[str, str]],
    *,
    require_approved: bool = False,
    require_provenance: bool = False,
    require_review_fields: bool = False,
) -> dict[str, object]:
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    code_counts = Counter(row.get("account_code", "") for row in rows if row.get("account_code"))
    codes = set(code_counts)
    kinds_by_code: dict[str, set[str]] = {}
    for row in rows:
        kinds_by_code.setdefault(row.get("account_code", ""), set()).add(_infer_kind(row))
    class_counts = Counter()
    source_hashes: set[str] = set()
    locators: set[str] = set()
    candidate_ids: set[str] = set()
    review_status_counts = Counter(row.get("review_status", "") for row in rows)

    for index, row in enumerate(rows, start=2):
        code = row.get("account_code", "")
        class_code = row.get("class_code", "")
        kind = _infer_kind(row)
        parent = row.get("parent_code", "")
        status = row.get("review_status", "")
        if not code:
            _add_issue(errors, index, "missing_account_code", "account_code is empty")
            continue
        if code_counts[code] > 1:
            _add_issue(errors, index, "duplicate_account_code", f"duplicate account_code {code}")
        if class_code not in VALID_CLASSES:
            _add_issue(errors, index, "invalid_class", f"class_code {class_code!r} is invalid")
        elif not code.startswith(class_code):
            _add_issue(errors, index, "class_code_mismatch", f"account_code {code} does not belong to class {class_code}")
        if not row.get("account_name_hy"):
            _add_issue(errors, index, "missing_account_name_hy", "account_name_hy is empty")
        if kind not in VALID_KINDS:
            _add_issue(errors, index, "invalid_account_kind", f"account_kind {kind!r} is invalid")

        expected_level = {"class": 1, "group": 2, "group_range": 2, "first_order": 3, "second_order": 4}.get(kind)
        try:
            level = int(row.get("level", ""))
        except ValueError:
            level = 0
        if expected_level is not None and level != expected_level:
            _add_issue(errors, index, "level_mismatch", f"level {level} does not match {kind} level {expected_level}")

        if kind == "class":
            class_counts[code] += 1
            if not re.fullmatch(r"[1-9]", code):
                _add_issue(errors, index, "invalid_class_code_shape", f"class account code {code!r} is invalid")
            if parent:
                _add_issue(errors, index, "class_has_parent", f"class account {code} must not have parent {parent}")
        elif kind == "group":
            if not re.fullmatch(r"[1-9][0-9]", code):
                _add_issue(errors, index, "invalid_group_code_shape", f"group code {code!r} is invalid")
            if parent != class_code:
                _add_issue(errors, index, "group_parent_mismatch", f"group {code} must have class parent {class_code}")
        elif kind == "group_range":
            match = GROUP_RANGE_RE.fullmatch(code)
            if not match:
                _add_issue(errors, index, "invalid_group_range", f"group range {code!r} is invalid")
            elif match.group("start")[0] != match.group("end")[0] or int(match.group("start")) > int(match.group("end")):
                _add_issue(errors, index, "invalid_group_range_bounds", f"group range {code!r} has invalid bounds")
            if parent != class_code:
                _add_issue(errors, index, "group_parent_mismatch", f"group range {code} must have class parent {class_code}")
        elif kind == "first_order":
            if not re.fullmatch(r"[1-9][0-9]{2}", code):
                _add_issue(errors, index, "invalid_first_order_code_shape", f"first-order code {code!r} is invalid")
            if not parent:
                _add_issue(errors, index, "missing_parent", f"first-order account {code} has no group parent")
            elif parent not in codes:
                _add_issue(errors, index, "unknown_parent", f"parent_code {parent} does not exist")
            elif not kinds_by_code.get(parent, set()).intersection({"group", "group_range"}):
                _add_issue(errors, index, "invalid_parent_kind", f"parent {parent} is not a group or group range")
            elif not _group_covers(parent, code[:2]):
                _add_issue(errors, index, "group_parent_mismatch", f"group parent {parent} does not cover account {code}")
        elif kind == "second_order":
            if not re.fullmatch(r"[1-9][0-9]{3}", code):
                _add_issue(errors, index, "invalid_second_order_code_shape", f"second-order code {code!r} is invalid")
            if not parent:
                _add_issue(errors, index, "missing_parent", f"second-order account {code} has no first-order parent")
            elif parent == code:
                _add_issue(errors, index, "self_parent", f"account {code} cannot be its own parent")
            elif parent not in codes:
                _add_issue(errors, index, "unknown_parent", f"parent_code {parent} does not exist")
            elif "first_order" not in kinds_by_code.get(parent, set()):
                _add_issue(errors, index, "invalid_parent_kind", f"parent {parent} is not a first-order account")
            elif not code.startswith(parent):
                _add_issue(errors, index, "first_order_parent_mismatch", f"parent {parent} does not cover account {code}")

        if require_approved:
            class_seed_allowed = kind == "class" and status == "class_seed"
            if status not in APPROVED_STATUSES and not class_seed_allowed:
                _add_issue(errors, index, "not_approved", f"review_status {status!r} is not approved")
            if row.get("extraction_issues") and not row.get("notes"):
                _add_issue(
                    errors,
                    index,
                    "unresolved_extraction_issue",
                    "source extraction issues require an explicit finance-review resolution in notes",
                )
        if require_review_fields:
            normal_balance = row.get("normal_balance", "")
            if normal_balance not in VALID_NORMAL_BALANCES:
                _add_issue(errors, index, "invalid_normal_balance", f"normal_balance {normal_balance!r} is invalid")
            if not row.get("statement_section"):
                _add_issue(errors, index, "missing_statement_section", "statement_section is empty")

        if require_provenance:
            source_hash = row.get("source_document_sha256", "")
            locator = row.get("source_locator", "")
            source_row_sha256 = row.get("source_row_sha256", "")
            candidate_row_id = row.get("candidate_row_id", "")
            if not SHA256_RE.fullmatch(source_hash):
                _add_issue(errors, index, "invalid_source_document_sha256", "source_document_sha256 is not a SHA-256")
            else:
                source_hashes.add(source_hash)
            if not locator:
                _add_issue(errors, index, "missing_source_locator", "source_locator is empty")
            elif locator in locators:
                _add_issue(errors, index, "duplicate_source_locator", f"source_locator {locator!r} is duplicated")
            locators.add(locator)
            if not SHA256_RE.fullmatch(source_row_sha256):
                _add_issue(errors, index, "invalid_source_row_sha256", "source_row_sha256 is not a SHA-256")
            expected_candidate_id = _sha256_text(f"{source_hash}|{locator}|{source_row_sha256}")
            if candidate_row_id != expected_candidate_id:
                _add_issue(errors, index, "candidate_row_id_mismatch", "candidate_row_id is not bound to source evidence")
            if candidate_row_id in candidate_ids:
                _add_issue(errors, index, "duplicate_candidate_row_id", f"candidate_row_id {candidate_row_id!r} is duplicated")
            candidate_ids.add(candidate_row_id)

    class_coverage = sorted({row.get("class_code", "") for row in rows if row.get("class_code") in VALID_CLASSES})
    if set(class_coverage) != VALID_CLASSES:
        _add_issue(errors, 0, "missing_class_coverage", f"classes present: {class_coverage}; expected 1..9")
    for class_code in sorted(VALID_CLASSES):
        if class_counts[class_code] != 1:
            _add_issue(
                errors,
                0,
                "invalid_class_record_count",
                f"class {class_code} has {class_counts[class_code]} class records; expected exactly 1",
            )
    if require_provenance and len(source_hashes) != 1:
        _add_issue(errors, 0, "source_document_hash_set_mismatch", f"expected one source hash, found {sorted(source_hashes)}")

    error_counts = Counter(error["code"] for error in errors)
    return {
        "schema_version": 2,
        "status": "valid" if not errors else "needs_fix",
        "row_count": len(rows),
        "unique_account_code_count": len(codes),
        "class_coverage": class_coverage,
        "source_document_sha256": next(iter(source_hashes)) if len(source_hashes) == 1 else "",
        "review_status_counts": dict(sorted(review_status_counts.items())),
        "error_counts": dict(sorted(error_counts.items())),
        "errors": errors,
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Review/validate ARLIS COA CSV before production seed generation.")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", help="JSON review report path")
    parser.add_argument("--require-approved", action="store_true")
    parser.add_argument("--require-provenance", action="store_true")
    parser.add_argument("--require-review-fields", action="store_true")
    args = parser.parse_args(argv)
    input_path = Path(args.input)
    report = validate_rows(
        read_rows(input_path, require_provenance=args.require_provenance),
        require_approved=args.require_approved,
        require_provenance=args.require_provenance,
        require_review_fields=args.require_review_fields,
    )
    report["input_file"] = input_path.name
    report["input_sha256"] = sha256_file(input_path)
    payload = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        Path(args.output).write_text(payload, encoding="utf-8")
    else:
        print(payload, end="")
    return 0 if report["status"] == "valid" else 2


if __name__ == "__main__":
    raise SystemExit(main())
