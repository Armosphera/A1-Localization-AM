# Odoo Armenia Armosphera Canonical Export Request

Generated: `2026-07-04T18:06:18.243343+00:00`
Schema: `odoo_armenia_armosphera_canonical_export_request.v1`
Dataset owner: `Armosphera LLC`
Source family: `armenian_software`
Request status: `ready_for_source_system_export`
Production status: `blocked_until_private_exports_preflight_and_review_pass`
Private evidence location: `private/armosphera-llc-tb-gl/`
Header review status: `no_canonical_tb_gl_headers_found`
Header-reviewed files: `31`
TB/GL wizard-ready headers found locally: `0` / `0`
Local candidate files: `134`
Can import now: `false`
Can clear freshness gate: `false`

## Export Files Required

| File | Filename Pattern | Headers | Template SHA-256 |
| --- | --- | ---: | --- |
| Trial balance | `armosphera_llc_trial_balance_YYYY-MM-DD.csv` | `8` | `142a820e1b4fce55c004e05cb30b87ccba0ccc1fce7aea7574c985795114dfee` |
| General ledger | `armosphera_llc_general_ledger_YYYY-MM-DD.csv` | `10` | `e9b177ada163cdbf9f531df67cb35aa535f4305e8ae9961548b10fd5d48c8b45` |

## Trial Balance Header

```csv
հաշիվ,հաշվի անվանում,սկզբնական դեբետ,սկզբնական կրեդիտ,դեբետ,կրեդիտ,վերջնական դեբետ,վերջնական կրեդիտ
```

## General Ledger Header

```csv
ամսաթիվ,գրանցում,մատյան,փաստաթուղթ,գործընկեր,հաշիվ,հաշվի անվանում,նկարագրություն,դեբետ,կրեդիտ
```

## Next Steps

- Export the trial balance CSV using the provided header row.
- Export the general ledger CSV using the provided header row for the same company and period.
- Keep private exported files out of git; store them only in the approved private evidence location.
- Run Odoo header preflight on both private files.
- Run bounded sample preflight if header preflight passes.
- Only then use guarded manual import, mapping/classification review, and read-only confirmation.

## Private Preflight Command Template

```bash
python3 tools/odoo_armosphera_private_export_preflight.py --root "$ODOO_ARMENIA_ROOT" --trial-balance-file "$PRIVATE_TB_CSV" --general-ledger-file "$PRIVATE_GL_CSV" --period-start YYYY-MM-DD --period-end YYYY-MM-DD --json-out "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.json" --markdown-out "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.md"
```

## Safety

- Header-template request only.
- Does not store source rows, amounts, partner names, credentials, private file bodies, or private exports.
- Does not create Odoo records, source profiles, mappings, imports, reports, journals, external calls, model calls, production changes, staging, or commits.
