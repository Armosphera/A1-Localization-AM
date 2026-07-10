# SPRINT-004: Legal RAG citation governance

## Objective
Make legal answers source-bound and stale-source aware.

## Context Rules
- Do not use Odoo Enterprise source code.
- Do not connect to the real legacy ERP unless the owner explicitly approves LAN discovery.
- Do not commit real credentials.
- Do not implement official accounting in Odoo.
- Block accounting write models: account.move, account.move.line, account.account, account.journal, account.tax.
- Prefer Odoo 19 JSON-2 for new integrations.

## Tasks
- Expand source registry
- Add version hash checks
- Add citation validator
- Create export checklist templates

## Acceptance Criteria
- answers without citations refused
- stale sources warned
- export checklist includes source basis

## Required Checks
```bash
make test
make policy
make e2e
python3 scripts/check_no_secrets.py .
```
