# SPRINT-002: Finance import fixtures and edge cases

## Objective
Harden CSV/XML/XLSX daily journal import validation.

## Context Rules
- Do not use Odoo Enterprise source code.
- Do not connect to the real legacy ERP unless the owner explicitly approves LAN discovery.
- Do not commit real credentials.
- Do not implement official accounting in Odoo.
- Block accounting write models: account.move, account.move.line, account.account, account.journal, account.tax.
- Prefer Odoo 19 JSON-2 for new integrations.

## Tasks
- Add edge case fixtures
- Expand validation error catalog
- Add duplicate hash and locked period tests
- Confirm two-sided ledger projection

## Acceptance Criteria
- invalid fixtures quarantine
- balanced fixtures pass
- ledger rows have immutable hashes

## Required Checks
```bash
make test
make policy
make e2e
python3 scripts/check_no_secrets.py .
```
