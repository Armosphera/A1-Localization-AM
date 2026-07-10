# SPRINT-001: Repository hardening and CI gates

## Objective
Make the skeleton continuously testable before live LAN discovery.

## Context Rules
- Do not use Odoo Enterprise source code.
- Do not connect to the real legacy ERP unless the owner explicitly approves LAN discovery.
- Do not commit real credentials.
- Do not implement official accounting in Odoo.
- Block accounting write models: account.move, account.move.line, account.account, account.journal, account.tax.
- Prefer Odoo 19 JSON-2 for new integrations.

## Tasks
- Wire Makefile commands into CI
- Run secret scan and tool policy validation
- Generate release gate report
- Update README for developer setup

## Acceptance Criteria
- make test passes
- CI workflow runs smoke/e2e/policy checks
- no secrets detected

## Required Checks
```bash
make test
make policy
make e2e
python3 scripts/check_no_secrets.py .
```
