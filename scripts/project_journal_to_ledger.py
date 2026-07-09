#!/usr/bin/env python3
"""Project validated paired journal rows to a two-sided reporting ledger CSV.

Each source row contains debit account + credit account. Reporting analytics need
account-level movement, so A1 expands each valid source row into two immutable
ledger-side rows: one debit line and one credit line.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
from decimal import Decimal
from pathlib import Path

OUTPUT_FIELDS = [
    'source_row_no', 'source_document_no', 'document_date', 'entry_side',
    'reporting_account_code', 'amount_debit', 'amount_credit', 'currency',
    'partner_code', 'department', 'project', 'memo', 'immutable_hash'
]

def line_hash(values: dict[str, str]) -> str:
    basis = '|'.join(str(values.get(k, '')) for k in OUTPUT_FIELDS if k != 'immutable_hash')
    return hashlib.sha256(basis.encode('utf-8')).hexdigest()

def project(input_csv: Path, output_csv: Path) -> int:
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with input_csv.open('r', encoding='utf-8-sig', newline='') as src, output_csv.open('w', encoding='utf-8', newline='') as dst:
        reader = csv.DictReader(src)
        writer = csv.DictWriter(dst, fieldnames=OUTPUT_FIELDS)
        writer.writeheader()
        for row in reader:
            common = {
                'source_row_no': row.get('source_row_no', ''),
                'source_document_no': row.get('document_no', ''),
                'document_date': row.get('document_date', ''),
                'currency': row.get('currency', 'AMD'),
                'partner_code': row.get('partner_code', ''),
                'department': row.get('department', ''),
                'project': row.get('project', ''),
                'memo': row.get('memo', ''),
            }
            debit = Decimal(str(row.get('debit_amount', '0') or '0'))
            credit = Decimal(str(row.get('credit_amount', '0') or '0'))
            if debit:
                out = {
                    **common,
                    'entry_side': 'debit',
                    'reporting_account_code': row.get('account_debit', ''),
                    'amount_debit': f'{debit:.2f}',
                    'amount_credit': '0.00',
                }
                out['immutable_hash'] = line_hash(out)
                writer.writerow(out)
                count += 1
            if credit:
                out = {
                    **common,
                    'entry_side': 'credit',
                    'reporting_account_code': row.get('account_credit', ''),
                    'amount_debit': '0.00',
                    'amount_credit': f'{credit:.2f}',
                }
                out['immutable_hash'] = line_hash(out)
                writer.writerow(out)
                count += 1
    return count

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Project paired Armsoft journal rows to two-sided ledger CSV.')
    parser.add_argument('input_csv')
    parser.add_argument('output_csv')
    args = parser.parse_args(argv)
    count = project(Path(args.input_csv), Path(args.output_csv))
    print(f'Projected {count} ledger rows to {args.output_csv}')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
