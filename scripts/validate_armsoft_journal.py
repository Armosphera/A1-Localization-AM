#!/usr/bin/env python3
"""Validate Armenian Software / Armsoft daily journal exports offline.

This validator is intentionally independent of Odoo. It gives accountants and
integrators a safe pre-flight check before any file enters the A1/Odoo import
pipeline. It never mutates source systems and never posts accounting entries.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Iterable, Mapping

AMOUNT_QUANT = Decimal("0.01")
ACCOUNT_RE = re.compile(r"^[1-9][0-9A-Za-z_.-]{0,31}$")

CANONICAL_COLUMNS = {
    "source_row_no": ["source_row_no", "row_no", "row", "line", "line_no", "տող"],
    "journal_code": ["journal_code", "journal", "journalcode", "մատյան"],
    "document_no": ["document_no", "doc_no", "document", "document_number", "փաստաթուղթ"],
    "document_date": ["document_date", "doc_date", "date", "operation_date", "ամսաթիվ"],
    "account_debit": ["account_debit", "debit_account", "debet_account", "dt_account", "debit", "դեբետ"],
    "account_credit": ["account_credit", "credit_account", "kt_account", "credit", "կրեդիտ"],
    "debit_amount": ["debit_amount", "amount_debit", "debit_value", "dt_amount", "debit_sum", "դեբետ_գումար"],
    "credit_amount": ["credit_amount", "amount_credit", "credit_value", "kt_amount", "credit_sum", "կրեդիտ_գումար"],
    "currency": ["currency", "currency_code", "ccy", "արժույթ"],
    "fx_rate": ["fx_rate", "rate", "exchange_rate", "փոխարժեք"],
    "partner_code": ["partner_code", "partner", "counterparty", "գործընկեր"],
    "cost_center": ["cost_center", "costcenter", "ծախսակենտրոն"],
    "department": ["department", "dept", "բաժին"],
    "project": ["project", "project_code", "նախագիծ"],
    "memo": ["memo", "description", "comment", "note", "նկարագրություն"],
}

REQUIRED = ["document_date", "account_debit", "account_credit", "debit_amount", "credit_amount"]

@dataclass
class ValidationErrorRow:
    row_no: int
    severity: str
    code: str
    message: str
    field: str = ""

@dataclass
class NormalizedLine:
    source_row_no: int
    journal_code: str
    document_no: str
    document_date: str
    account_debit: str
    account_credit: str
    debit_amount: str
    credit_amount: str
    currency: str
    fx_rate: str
    partner_code: str = ""
    cost_center: str = ""
    department: str = ""
    project: str = ""
    memo: str = ""

@dataclass
class ValidationReport:
    status: str
    file_name: str
    file_hash: str
    validated_at: str
    line_count: int
    debit_total: str
    credit_total: str
    currency_set: list[str]
    errors: list[ValidationErrorRow] = field(default_factory=list)
    warnings: list[ValidationErrorRow] = field(default_factory=list)
    normalized_lines: list[NormalizedLine] = field(default_factory=list)

    def to_json_dict(self, include_lines: bool = False) -> dict:
        data = asdict(self)
        data["errors"] = [asdict(e) for e in self.errors]
        data["warnings"] = [asdict(w) for w in self.warnings]
        if not include_lines:
            data.pop("normalized_lines", None)
        else:
            data["normalized_lines"] = [asdict(line) for line in self.normalized_lines]
        return data


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def normalize_header(value: str) -> str:
    return re.sub(r"[^0-9a-zա-ֆ]+", "_", value.strip().lower()).strip("_")


def build_header_map(headers: Iterable[str]) -> dict[str, str]:
    normalized_to_original = {normalize_header(h): h for h in headers}
    result: dict[str, str] = {}
    for canonical, aliases in CANONICAL_COLUMNS.items():
        for alias in aliases:
            key = normalize_header(alias)
            if key in normalized_to_original:
                result[canonical] = normalized_to_original[key]
                break
    return result


def parse_decimal(value: str | None, row_no: int, field_name: str, errors: list[ValidationErrorRow]) -> Decimal:
    raw = (value or "").strip().replace(" ", "").replace(",", ".")
    if raw == "":
        errors.append(ValidationErrorRow(row_no, "blocking", "missing_amount", f"Missing amount in {field_name}.", field_name))
        return Decimal("0")
    try:
        amount = Decimal(raw).quantize(AMOUNT_QUANT, rounding=ROUND_HALF_UP)
    except InvalidOperation:
        errors.append(ValidationErrorRow(row_no, "blocking", "invalid_amount", f"Invalid amount '{value}' in {field_name}.", field_name))
        return Decimal("0")
    if amount < 0:
        errors.append(ValidationErrorRow(row_no, "blocking", "negative_amount", f"Negative amount in {field_name}.", field_name))
    return amount


def parse_date(value: str | None, row_no: int, errors: list[ValidationErrorRow]) -> str:
    raw = (value or "").strip()
    if not raw:
        errors.append(ValidationErrorRow(row_no, "blocking", "missing_date", "Missing document date.", "document_date"))
        return ""
    formats = ["%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%Y/%m/%d"]
    for fmt in formats:
        try:
            return datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            continue
    errors.append(ValidationErrorRow(row_no, "blocking", "invalid_date", f"Invalid document date '{raw}'.", "document_date"))
    return raw


def read_mapping(path: Path | None) -> set[str] | None:
    if not path:
        return None
    allowed: set[str] = set()
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            return allowed
        headers = {normalize_header(h): h for h in reader.fieldnames}
        source_col = headers.get("source_account_code") or headers.get("account_code") or headers.get("source_account")
        active_col = headers.get("active")
        if not source_col:
            raise ValueError("Mapping file must include source_account_code or account_code column.")
        for row in reader:
            active = (row.get(active_col, "1") if active_col else "1").strip().lower()
            if active in {"0", "false", "no", "n"}:
                continue
            code = (row.get(source_col) or "").strip()
            if code:
                allowed.add(code)
    return allowed


def validate_csv(path: Path, *, mapping_accounts: set[str] | None = None, include_lines: bool = False) -> ValidationReport:
    file_hash = sha256_file(path)
    errors: list[ValidationErrorRow] = []
    warnings: list[ValidationErrorRow] = []
    lines: list[NormalizedLine] = []
    debit_total = Decimal("0.00")
    credit_total = Decimal("0.00")
    currencies: set[str] = set()
    seen_doc_keys: set[tuple[str, str, str, str]] = set()

    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError("CSV file has no header row.")
        header_map = build_header_map(reader.fieldnames)
        for required in REQUIRED:
            if required not in header_map:
                errors.append(ValidationErrorRow(0, "blocking", "missing_column", f"Missing required column: {required}.", required))

        for logical_no, row in enumerate(reader, start=1):
            row_no_raw = row.get(header_map.get("source_row_no", ""), "")
            try:
                source_row_no = int(str(row_no_raw).strip() or logical_no)
            except ValueError:
                source_row_no = logical_no
                warnings.append(ValidationErrorRow(logical_no, "warning", "invalid_row_no", f"Invalid source row number '{row_no_raw}', using logical row.", "source_row_no"))

            def get(name: str) -> str:
                return (row.get(header_map.get(name, ""), "") or "").strip()

            doc_date = parse_date(get("document_date"), logical_no, errors)
            account_debit = get("account_debit")
            account_credit = get("account_credit")
            for account_field, code in (("account_debit", account_debit), ("account_credit", account_credit)):
                if not code:
                    errors.append(ValidationErrorRow(logical_no, "blocking", "missing_account", f"Missing {account_field}.", account_field))
                elif not ACCOUNT_RE.match(code):
                    errors.append(ValidationErrorRow(logical_no, "blocking", "invalid_account", f"Invalid account code '{code}'.", account_field))
                elif mapping_accounts is not None and code not in mapping_accounts:
                    errors.append(ValidationErrorRow(logical_no, "blocking", "unmapped_account", f"Account '{code}' is not present in approved mapping.", account_field))

            debit = parse_decimal(get("debit_amount"), logical_no, "debit_amount", errors)
            credit = parse_decimal(get("credit_amount"), logical_no, "credit_amount", errors)
            if debit == 0 and credit == 0:
                errors.append(ValidationErrorRow(logical_no, "blocking", "zero_line", "Both debit and credit amounts are zero.", "debit_amount"))

            currency = (get("currency") or "AMD").upper()
            currencies.add(currency)
            fx_rate = get("fx_rate") or "1"
            doc_no = get("document_no")
            journal_code = get("journal_code")
            key = (journal_code, doc_no, doc_date, f"{source_row_no}")
            if key in seen_doc_keys:
                warnings.append(ValidationErrorRow(logical_no, "warning", "duplicate_source_line", f"Duplicate source key {key}.", "source_row_no"))
            seen_doc_keys.add(key)

            debit_total += debit
            credit_total += credit
            lines.append(NormalizedLine(
                source_row_no=source_row_no,
                journal_code=journal_code,
                document_no=doc_no,
                document_date=doc_date,
                account_debit=account_debit,
                account_credit=account_credit,
                debit_amount=str(debit),
                credit_amount=str(credit),
                currency=currency,
                fx_rate=fx_rate,
                partner_code=get("partner_code"),
                cost_center=get("cost_center"),
                department=get("department"),
                project=get("project"),
                memo=get("memo"),
            ))

    if debit_total != credit_total:
        errors.append(ValidationErrorRow(0, "blocking", "unbalanced_batch", f"Debit total {debit_total} does not equal credit total {credit_total}."))
    if not lines:
        errors.append(ValidationErrorRow(0, "blocking", "empty_file", "CSV contains no journal lines."))
    if len(currencies) > 1:
        warnings.append(ValidationErrorRow(0, "warning", "multiple_currencies", f"Multiple currencies detected: {', '.join(sorted(currencies))}."))

    status = "valid" if not errors else "quarantined"
    return ValidationReport(
        status=status,
        file_name=path.name,
        file_hash=file_hash,
        validated_at=datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        line_count=len(lines),
        debit_total=str(debit_total.quantize(AMOUNT_QUANT)),
        credit_total=str(credit_total.quantize(AMOUNT_QUANT)),
        currency_set=sorted(currencies),
        errors=errors,
        warnings=warnings,
        normalized_lines=lines if include_lines else [],
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate an Armenian Software/Armsoft daily journal CSV before A1/Odoo import.")
    parser.add_argument("--input", required=True, help="Input journal CSV file.")
    parser.add_argument("--mapping", help="Optional approved account mapping CSV.")
    parser.add_argument("--output", help="Optional output JSON report path.")
    parser.add_argument("--include-lines", action="store_true", help="Include normalized lines in JSON output.")
    parser.add_argument("--fail-on-quarantine", action="store_true", help="Exit with code 2 when validation status is quarantined.")
    args = parser.parse_args(argv)

    mapping_accounts = read_mapping(Path(args.mapping)) if args.mapping else None
    report = validate_csv(Path(args.input), mapping_accounts=mapping_accounts, include_lines=args.include_lines)
    payload = json.dumps(report.to_json_dict(include_lines=args.include_lines), ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(payload + "\n", encoding="utf-8")
    else:
        print(payload)
    if args.fail_on_quarantine and report.status != "valid":
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
