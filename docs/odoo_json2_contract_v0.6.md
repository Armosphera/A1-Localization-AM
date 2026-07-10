# Odoo JSON-2 Integration Contract v0.6

## Conclusion

New A1 integrations target Odoo 19 JSON-2. Legacy XML-RPC/JSON-RPC may be used only as a temporary adapter with explicit technical debt tracking.

## Endpoint pattern

```text
POST /json/2/<model>/<method>
Authorization: bearer <api-key>
X-Odoo-Database: <database-name>
Content-Type: application/json
```

## Contracted methods

| Model | Method | Purpose | Write gate |
|---|---|---|---|
| `a1.legacy.bridge` | `json2_stage_records` | Stage normalized non-accounting records | `ODOO_STAGING_ENABLED` |
| `a1.legacy.bridge` | `json2_preview_batch` | Preview staged batch | None |
| `a1.legacy.bridge` | `json2_apply_batch` | Apply approved non-accounting batch | `ODOO_APPLY_ENABLED` |
| `a1.legacy.bridge` | `json2_reject_batch` | Reject staged batch | Finance admin |
| `a1.armsoft.import.batch` | `json2_import_daily_journal` | Import validated daily journal source | Import operator |
| `a1.finance.reporting.ledger` | `search_read` | Read reporting ledger | Read-only |

## Forbidden models for staging apply

- `account.move`
- `account.move.line`
- `account.account`
- `account.journal`
- `account.tax`

## Error contract

All JSON-2 bridge calls must return structured errors:

```json
{
  "ok": false,
  "error_code": "A1_VALIDATION_ERROR",
  "message": "Human-readable summary",
  "details": [],
  "correlation_id": "uuid"
}
```
