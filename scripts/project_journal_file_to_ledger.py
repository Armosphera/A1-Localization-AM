#!/usr/bin/env python3
"""Project CSV/XML/XLSX paired daily journal rows to immutable two-sided ledger CSV."""
from __future__ import annotations

import argparse
import csv
import hashlib
from datetime import datetime
from pathlib import Path

from a1_finance_import import parse_journal_file

OUTPUT_FIELDS = [
    "source_row_no", "source_document_no", "document_date", "entry_side",
    "reporting_account_code", "amount_debit", "amount_credit", "currency",
    "partner_code", "department", "project", "memo", "immutable_hash"
]


def line_hash(values: dict[str, str]) -> str:
    basis = "|".join(str(values.get(k, "")) for k in OUTPUT_FIELDS if k != "immutable_hash")
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()


def project_file(input_path: Path, output_csv: Path, *, accounting_date: str, period: str, source_system: str = "armsoft", input_format: str = "auto") -> int:
    batch = parse_journal_file(
        input_path,
        input_format=input_format,
        source_system=source_system,
        accounting_date=datetime.strptime(accounting_date, "%Y-%m-%d").date(),
        period=period,
    )
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with output_csv.open("w", encoding="utf-8", newline="") as dst:
        writer = csv.DictWriter(dst, fieldnames=OUTPUT_FIELDS)
        writer.writeheader()
        for line in batch.lines:
            common = {
                "source_row_no": str(line.source_row_no),
                "source_document_no": line.document_no,
                "document_date": line.document_date.isoformat() if line.document_date else accounting_date,
                "currency": line.currency,
                "partner_code": line.partner_code,
                "department": line.department,
                "project": line.project,
                "memo": line.memo,
            }
            if line.debit_amount:
                out = {**common, "entry_side": "debit", "reporting_account_code": line.account_debit, "amount_debit": f"{line.debit_amount:.2f}", "amount_credit": "0.00"}
                out["immutable_hash"] = line_hash(out)
                writer.writerow(out)
                count += 1
            if line.credit_amount:
                out = {**common, "entry_side": "credit", "reporting_account_code": line.account_credit, "amount_debit": "0.00", "amount_credit": f"{line.credit_amount:.2f}"}
                out["immutable_hash"] = line_hash(out)
                writer.writerow(out)
                count += 1
    return count


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Project Armsoft/Armenian Software journal file to two-sided reporting ledger CSV.")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--format", default="auto", choices=["auto", "csv", "xml", "xlsx"])
    parser.add_argument("--accounting-date", required=True)
    parser.add_argument("--period", required=True)
    parser.add_argument("--source-system", default="armsoft")
    args = parser.parse_args(argv)
    count = project_file(Path(args.input), Path(args.output), accounting_date=args.accounting_date, period=args.period, source_system=args.source_system, input_format=args.format)
    print(f"Projected {count} ledger rows to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
