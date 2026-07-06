# Odoo Armenia Armosphera Private Preflight Receipt Bridge

Generated: `2026-07-05T03:19:04.481855+00:00`
Template schema: `odoo_armenia_private_review_receipt_template.v1`
Bridge schema: `odoo_armenia_armosphera_private_preflight_receipt_bridge.v1`
Bridge status: `armosphera_receipt_values_prepared_not_ready`
Source preflight status: `waiting_for_private_exports`
Armosphera receipt status: `receipt_values_present_but_not_ready`
Armosphera receipt ready: `false`
Filled receipt values: `9` / `63`
Armosphera values prepared: `9`
Reviewed evidence slots: `0` / `5`
Missing evidence slots: `5`
Private preflight ready: `false`
Odoo pair preflight ready: `false`
Draft import-review batches: `0`

## Armosphera Receipt Row

| Bundle | Fields | Status | Ready | Clearable |
| --- | ---: | --- | --- | --- |
| Armosphera current TB/GL bundle | `22` | `receipt_values_present_but_not_ready` | `false` | `false` |

## Private Command Template

```bash
python3 tools/odoo_armosphera_private_preflight_receipt_bridge.py --root "$ODOO_ARMENIA_ROOT" --preflight-json "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.json" --odoo-pair-preflight-status odoo_pair_preflight_ready --draft-import-review-batch-count "$DRAFT_IMPORT_REVIEW_BATCH_COUNT" --private-review-completed --approval-phrase-matched --review-date-present --safety-flags-confirmed --json-out "private/armosphera-llc-tb-gl/private-review-receipt-from-preflight-YYYY-MM-DD.json" --markdown-out "private/armosphera-llc-tb-gl/private-review-receipt-from-preflight-YYYY-MM-DD.md"
```

## Safety

- Produces allowed aggregate receipt fields only.
- Does not copy private file names, paths, hashes, headers, row values, amount values, partner names, credentials, certificates, keys, or approval bodies.
- Does not import files, create Odoo records, clear owner gates, publish reports, post journals, call Tax Service, call external services, or call AI models.
