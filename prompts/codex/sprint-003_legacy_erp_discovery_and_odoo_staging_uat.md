# SPRINT-003: Legacy ERP discovery and Odoo staging UAT

## Objective
Run supervised LAN discovery and stage non-accounting records into Odoo test DB.

## Context Rules
- Do not use Odoo Enterprise source code.
- Do not connect to the real legacy ERP unless the owner explicitly approves LAN discovery.
- Do not commit real credentials.
- Do not implement official accounting in Odoo.
- Block accounting write models: account.move, account.move.line, account.account, account.journal, account.tax.
- Prefer Odoo 19 JSON-2 for new integrations.

## Tasks
- Run discovery probe inside LAN
- Approve anonymized field map
- Run mock E2E
- Run Odoo test staging via JSON-2

## Acceptance Criteria
- redacted discovery artifact stored
- approved map validated
- no accounting target models

## Required Checks
```bash
make test
make policy
make e2e
python3 scripts/check_no_secrets.py .
```
