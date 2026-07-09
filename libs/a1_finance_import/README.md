# A1 Finance Import Validator

Standalone validation toolkit for Armenian Software / Armsoft daily journal exports before they are staged into Odoo.

The validator is intentionally independent from Odoo so import files can be rejected or quarantined before they touch the ERP database.

## Example

```bash
PYTHONPATH=libs/a1_finance_import \
python3 -m a1_finance_import.cli \
  --input tests/fixtures/armsoft_daily_journal_balanced.csv \
  --mapping tests/fixtures/armsoft_accounts_mapping.csv \
  --accounting-date 2026-07-09 \
  --period 2026-07 \
  --out /tmp/a1_import_report.json
```

Exit code `0` means the batch is valid. Exit code `2` means the batch must be quarantined.
