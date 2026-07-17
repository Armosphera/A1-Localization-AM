# Odoo JSON-2 Integration v0.4

## Purpose

A1 Suite, built on Odoo Community 19 uses Odoo 19 JSON-2 for new external integrations. Legacy XML-RPC/JSON-RPC must not be used for new code unless a temporary fallback is explicitly approved.

## JSON-2 endpoint pattern

```text
POST /json/2/<model>/<method>
Authorization: bearer <ODOO_API_KEY>
X-Odoo-Database: <ODOO_DB>   # when required
Content-Type: application/json
```

The request body uses named arguments only.

## A1 Legacy Bridge staging methods

The `a1_legacy_bridge` module exposes these model methods for JSON-2 calls:

```text
a1.legacy.staging.batch/json2_stage_records
a1.legacy.staging.batch/json2_preview_batch
a1.legacy.staging.batch/json2_apply_batch
a1.legacy.staging.batch/json2_reject_batch
```

Example body for staging:

```json
{
  "entity": "partner",
  "source_fragment": "#5781982",
  "batch_name": "Discovery staging #5781982",
  "records": [
    {"id": "5781982", "name": "Example Partner", "code": "P001"}
  ]
}
```

## MCP gating

The MCP tool `odoo.stage_records` is disabled unless:

```env
ODOO_STAGING_ENABLED=true
ODOO_API_KEY=change_me_limited_staging_key
```

`odoo.apply_batch` remains blocked by default because write tools are disabled through `LEGACY_ERP_WRITE_TOOLS_ENABLED=false`. v0.4 applies no real business-object mutations.

## Security

Use a dedicated Odoo service user with rights limited to A1 staging models. Do not reuse an admin API key for MCP staging.
