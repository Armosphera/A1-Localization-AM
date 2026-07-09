#!/usr/bin/env bash
set -euo pipefail
FILE="${1:-}"
if [[ -z "$FILE" ]]; then
  echo "Usage: scripts/import_armsoft_daily.sh /path/to/daily_journal.xml|xlsx|csv" >&2
  exit 2
fi
echo "This wrapper will call the Odoo import wizard/API after Phase 5 implementation."
echo "Input file: $FILE"
