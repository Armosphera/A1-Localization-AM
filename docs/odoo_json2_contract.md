# Odoo JSON-2 Integration Contract

Conclusion: all new external integrations in A1 Suite, built on Odoo Community 19 should target Odoo 19 JSON-2. The legacy XML-RPC/JSON-RPC style must not be used for new code unless a temporary fallback is explicitly approved and documented.

## Contract source

The machine-readable contract is stored in:

```text
data/governance/odoo_json2_contract.json
```

## Principles

- Use bearer API key authentication.
- Send database selector header when required by deployment.
- Use staging and preview before apply.
- Keep write-like endpoints disabled by default.
- Deny all accounting target models from legacy staging.
- Keep daily journal import separate from business record staging.

## Endpoint groups

### Legacy staging

```text
/json/2/a1.legacy.bridge/json2_stage_records
/json/2/a1.legacy.bridge/json2_preview_batch
/json/2/a1.legacy.bridge/json2_apply_batch
/json/2/a1.legacy.bridge/json2_reject_batch
```

`json2_stage_records` and `json2_apply_batch` are gated. They must not run unless the corresponding environment gates are set by an operator after approval.

### Finance import

```text
/json/2/a1.armsoft.import.batch/json2_import_file
```

This endpoint is for approved daily journal files only. It does not allow manual journal posting.

### Read-only reporting

```text
/json/2/a1.finance.reporting.ledger/search_read
```

Reporting ledger access is read-only and should be filtered by company, period and role.

## Denied accounting models

The following targets are denied in staging payloads:

```text
account.move
account.move.line
account.account
account.journal
account.tax
```

## Tests

Run:

```bash
python3 scripts/validate_control_pack.py .
pytest -q tests/test_odoo_json2_client.py
```
