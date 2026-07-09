# Deliverable 003 — Core pipeline implementation increment

**Conclusion:** v0.3 moves A1 Suite from pure specification into a testable import/reporting pipeline skeleton. The daily journal import now has a standalone validator, a two-sided reporting ledger projection, an Odoo staging wizard scaffold, read-only immutable ledger behavior, an Odoo JSON-2 client scaffold for the MCP bridge, and stronger Legal RAG citation policy.

## Scope added in v0.3

1. `scripts/validate_armsoft_journal.py` validates daily journal CSV files before Odoo staging.
2. `scripts/project_journal_to_ledger.py` expands each paired journal line into debit-side and credit-side reporting ledger rows.
3. `a1_armsoft_import` now includes a CSV staging wizard scaffold.
4. `a1_finance_reporting_readonly` now stores `entry_side` and computes immutable hashes.
5. `a1-legacy-erp-mcp` now includes an Odoo JSON-2 client scaffold.
6. `a1-legal-rag-mcp` now has source listing, get-act, citation validation, and export checklist tools.
7. `scripts/check_no_secrets.py` and `scripts/check_po_quality.py` add security/translation QA gates.

## Import-only finance data flow

```text
Armenian Software / Armsoft daily export
  -> validate_armsoft_journal.py
  -> A1 Odoo import wizard / batch
  -> batch validation
  -> two-sided reporting ledger projection
  -> read-only financial analytics
```

## Why two-sided projection matters

Source rows often contain both debit and credit accounts in one row. Reporting by account requires one ledger row for the debit side and one ledger row for the credit side. v0.3 applies that rule both in the standalone CLI projection and in the Odoo import action.

## Still not included

- No connection to the real legacy ERP.
- No production ARLIS full extraction review.
- No official accounting in Odoo.
- No OCA module installation without parity-matrix approval.

## Acceptance checks

Run:

```bash
bash scripts/test.sh
```

Expected checks:

- Python syntax OK.
- ARLIS parser smoke OK.
- balanced journal validates.
- unbalanced journal quarantines.
- ledger projection creates two ledger-side rows.
- core smoke test passes.
- PO quality and no-secrets checks are available as separate CI/manual commands.

## Additional QA commands run for v0.3 packaging

```bash
python3 scripts/check_po_quality.py addons_a1/a1_hy_translation_pack/i18n
python3 scripts/check_no_secrets.py .
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=. python3 -m pytest -q tests/test_extract_arlis_coa.py tests/test_validate_armsoft_journal.py
```
