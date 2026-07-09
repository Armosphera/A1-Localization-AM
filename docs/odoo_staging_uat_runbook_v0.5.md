# Odoo Staging UAT Runbook v0.5

## Objective

Verify that non-accounting legacy records can be staged into A1/Odoo for review without changing business records.

## Preconditions

- Odoo 19 Community test instance is running.
- `a1_legacy_bridge` is installed.
- A limited API key exists for a staging service user.
- A reviewed field map exists.
- Staging payload passed `validate_odoo_staging_payload.py`.

## Local preview only

```bash
python3 scripts/build_odoo_staging_payload.py \
  --records-json tests/fixtures/legacy_records/partner_records.json \
  --field-map tests/fixtures/legacy_mapping/field_map_partner_approved.csv \
  --entity partner \
  --out /tmp/partner_payload_preview.json

python3 scripts/validate_odoo_staging_payload.py /tmp/partner_payload_preview.json --entity partner
```

## MCP JSON-2 staging

Set these only after approval:

```bash
export ODOO_STAGING_ENABLED=true
export ODOO_URL=http://127.0.0.1:8069
export ODOO_DB=a1suite
export ODOO_API_KEY=${ODOO_LIMITED_API_KEY}
```

Call MCP tool:

```text
odoo.stage_records(entity="partner", recordsJson="[...]", batchName="UAT partner staging v0.5")
odoo.preview_batch(batchId=<returned batch_id>)
```

## Acceptance criteria

- Odoo creates an `a1.legacy.staging.batch` only.
- No `res.partner`, `product.template`, `sale.order`, `stock.picking`, or accounting record is changed.
- Batch is visible to admin and read-only to normal users.
- Batch can be rejected.
- `odoo.apply_batch` remains blocked for real business mutations in this phase.
