# Mock E2E Runbook v0.7

## Goal
Prove the non-accounting staging path without touching the real local ERP or production Odoo.

## Command
```bash
make e2e
```

Equivalent direct command:
```bash
python3 scripts/e2e_mock_legacy_to_odoo_staging.py --out /tmp/a1_v07_e2e_report.json
```

## Flow
```text
legacy_records fixture
→ reviewed partner field map
→ non-accounting payload validator
→ mock Odoo JSON-2 server
→ a1.legacy.bridge/json2_stage_records
→ report
```

## Expected Result
The report should show `ok: true`, one JSON-2 call, and a mock staging batch id.

## Safety
The mock server blocks accounting models including `account.move`, `account.move.line`, `account.account`, `account.journal` and `account.tax`.
