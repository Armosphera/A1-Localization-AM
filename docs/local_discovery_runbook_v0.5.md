# Local Discovery Runbook v0.5

## Goal

Run the first supervised discovery of the existing local ERP/CRM without exposing secrets or changing data.

## Before starting

1. Run on a workstation or server that can reach the local ERP URL.
2. Use a dedicated service account with the minimum required rights.
3. Confirm the discovery window with the system owner.
4. Rotate the temporary password after discovery if it was shared in any insecure channel.
5. Keep all raw artifacts inside the LAN.

## Step 1 — configure environment

```bash
cp .env.example .env
# Edit .env locally; do not commit it.
export LEGACY_ERP_REAL_DISCOVERY_APPROVED=true
```

## Step 2 — run redacted structural probe

```bash
python3 scripts/run_legacy_discovery_probe.py \
  --url "$LEGACY_ERP_URL" \
  --fragment '#5781982' \
  --approved \
  --out data/discovery/local/legacy_discovery_$(date +%Y%m%d_%H%M%S).json
```

## Step 3 — generate mapping template

```bash
python3 scripts/generate_legacy_field_map.py \
  --discovery data/discovery/local/<artifact>.json \
  --out data/discovery/local/legacy_field_map_template.csv
```

## Step 4 — review mapping

Open the CSV locally and approve only safe non-accounting fields. Keep `approved=false` for unclear fields.

Allowed examples:

- partner reference → `res.partner.ref`
- partner name → `res.partner.name`
- product code → `product.template.default_code`
- product name → `product.template.name`

Forbidden examples:

- `account.move`
- `account.move.line`
- `account.account`
- `account.journal`
- `account.tax`

## Step 5 — validate mapping

```bash
python3 scripts/validate_legacy_field_map.py \
  data/discovery/local/legacy_field_map_reviewed.csv \
  --require-approved
```

## Step 6 — build staging payload

```bash
python3 scripts/build_odoo_staging_payload.py \
  --records-json data/discovery/local/approved_records_local_only.json \
  --field-map data/discovery/local/legacy_field_map_reviewed.csv \
  --entity partner \
  --out data/discovery/local/partner_payload_preview.json

python3 scripts/validate_odoo_staging_payload.py \
  data/discovery/local/partner_payload_preview.json \
  --entity partner
```

## Step 7 — optional MCP preview

Start the MCP in mock mode first:

```bash
cd mcp/a1-legacy-erp-mcp
npm install
npm run build
npm run dev
```

Use MCP tools in this order:

1. `legacy.config_redacted`
2. `legacy.discovery_status`
3. `legacy.health_check`
4. `legacy.get_record_by_fragment`
5. `odoo.stage_records_preview`

Do not enable `ODOO_STAGING_ENABLED=true` until the Odoo staging UAT is approved.
