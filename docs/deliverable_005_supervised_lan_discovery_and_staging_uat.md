# Deliverable 005 — Supervised LAN Discovery and Odoo Staging UAT

## Purpose

v0.5 prepares the first safe local discovery cycle for the existing ERP/CRM at `main.aspx` and the first Odoo staging UAT. It still does **not** perform live destructive actions and does **not** connect to the real LAN system from the build environment.

## Scope

1. Capture redacted structure of the legacy ASP.NET WebForms pages.
2. Generate a reviewable source-to-Odoo field mapping template.
3. Build a JSON payload for non-accounting Odoo staging.
4. Validate that the staging payload does not target accounting models.
5. Prepare MCP tools and scripts for a local operator to run inside the LAN.

## Non-negotiable safety rules

- No credentials in Git.
- No raw `__VIEWSTATE`, cookies, tokens, names, phone numbers, TINs, or emails in shared discovery artifacts.
- No accounting targets in legacy staging.
- No write/destructive tools in the legacy ERP MCP.
- Real LAN discovery requires explicit operator approval flags.

## New scripts

```bash
python3 scripts/run_legacy_discovery_probe.py \
  --fixture-html tests/fixtures/legacy_html/main_aspx_record_fixture.html \
  --fragment '#5781982' \
  --out data/discovery/local/discovery_fixture.json

python3 scripts/generate_legacy_field_map.py \
  --discovery data/discovery/local/discovery_fixture.json \
  --out data/discovery/local/field_map_template.csv

python3 scripts/validate_legacy_field_map.py data/discovery/local/field_map_template.csv

python3 scripts/build_odoo_staging_payload.py \
  --records-json tests/fixtures/legacy_records/partner_records.json \
  --field-map tests/fixtures/legacy_mapping/field_map_partner_approved.csv \
  --entity partner \
  --out data/staging/templates/partner_payload_preview.json

python3 scripts/validate_odoo_staging_payload.py \
  data/staging/templates/partner_payload_preview.json \
  --entity partner
```

## Local LAN discovery command

Only run this on a machine inside the client LAN and only during an approved read-only discovery window:

```bash
export LEGACY_ERP_REAL_DISCOVERY_APPROVED=true
python3 scripts/run_legacy_discovery_probe.py \
  --url "$LEGACY_ERP_URL" \
  --fragment '#5781982' \
  --approved \
  --out data/discovery/local/discovery_$(date +%Y%m%d_%H%M%S).json
```

The `#5781982` fragment is client-side context. It is not sent to the server by plain HTTP. If the legacy application uses JavaScript routing, the next step may require a supervised browser adapter, but that remains disabled by default.

## Acceptance criteria

- Fixture discovery artifact contains control/link/table metadata only.
- Hidden fields are named but not valued.
- Generated field map defaults to `approved=false`.
- Approved sample map can build a non-accounting staging payload.
- Staging validator rejects accounting entities and accounting keys.
- Legacy MCP still starts in mock/read-only mode by default.
