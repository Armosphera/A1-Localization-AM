#!/usr/bin/env python3
"""Export one reconciled Armsoft mirror publication into private A1 staging CSVs."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "connectors" / "a1_armsoft_mirror"))

from a1_armsoft_mirror.journal_export import export_canonical_journal  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True, help="owner-only A1 Armsoft mirror SQLite database")
    parser.add_argument("--profile-id", required=True, help="exact customer mirror profile identity")
    parser.add_argument("--output-dir", type=Path, required=True, help="new directory under an owner-only parent")
    parser.add_argument("--company-currency", required=True, help="ISO 4217 company currency for fSUMM")
    parser.add_argument("--journal-code", default="ARMSOFT-MIRROR")
    parser.add_argument(
        "--acknowledge-private-output",
        action="store_true",
        help="confirm that the output contains private finance data and stays outside Git",
    )
    arguments = parser.parse_args()
    if not arguments.acknowledge_private_output:
        parser.error("--acknowledge-private-output is required")
    result = export_canonical_journal(
        database=arguments.database,
        profile_id=arguments.profile_id,
        output_dir=arguments.output_dir,
        company_currency=arguments.company_currency,
        journal_code=arguments.journal_code,
    )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
