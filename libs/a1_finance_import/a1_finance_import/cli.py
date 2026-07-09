from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

from .parser import parse_journal_file
from .validator import load_account_mapping, validate_batch


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate an A1 import-only daily journal file before Odoo import.")
    parser.add_argument("--input", required=True, help="Daily journal file exported from the approved source system: CSV, XML, or XLSX.")
    parser.add_argument("--format", default="auto", choices=["auto", "csv", "xml", "xlsx"], help="Input format. Defaults to auto-detect.")
    parser.add_argument("--mapping", required=True, help="CSV account mapping file.")
    parser.add_argument("--accounting-date", required=True, help="Accounting date, YYYY-MM-DD.")
    parser.add_argument("--period", required=True, help="Period label, e.g. 2026-07.")
    parser.add_argument("--source-system", default="armsoft", help="armsoft, legacy_erp, or approved source identifier.")
    parser.add_argument("--known-hash", action="append", default=[], help="Known imported file hash. May be passed multiple times.")
    parser.add_argument("--out", help="Output JSON report path. Defaults to stdout.")
    args = parser.parse_args(argv)

    accounting_date = datetime.strptime(args.accounting_date, "%Y-%m-%d").date()
    mapping = load_account_mapping(args.mapping)
    batch = parse_journal_file(
        args.input,
        input_format=args.format,
        source_system=args.source_system,
        accounting_date=accounting_date,
        period=args.period,
    )
    report = validate_batch(batch, account_mapping=mapping, known_file_hashes=set(args.known_hash))
    payload = json.dumps(report.to_jsonable(), ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(payload + "\n", encoding="utf-8")
    else:
        print(payload)
    return 0 if report.ok() else 2


if __name__ == "__main__":
    raise SystemExit(main())
