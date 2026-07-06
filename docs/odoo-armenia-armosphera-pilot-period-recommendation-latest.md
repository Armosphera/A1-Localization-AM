# Odoo Armenia Armosphera Pilot Period Recommendation

Generated: `2026-07-05T14:02:02.640287+00:00`
Schema: `odoo_armenia_armosphera_pilot_period_recommendation.v1`
Dataset owner: `Armosphera LLC`
Source family: `armenian_software`
Recommendation status: `recommended_closed_period_selected`
Production status: `blocked_until_private_exports_preflight_and_review_pass`
Policy: `latest_fully_closed_calendar_month`
As-of month: `2026-07`
Recommended period: `2026-06-01` to `2026-06-30`
Same company/period pair required: `true`

## Recommended Answer

Use 2026-06-01 through 2026-06-30 as the first pilot export period, because it is the latest fully closed calendar month before the current planning month.

## Export Request

- Trial balance filename: `armosphera_llc_trial_balance_2026-06-30.csv`
- General ledger filename: `armosphera_llc_general_ledger_2026-06-30.csv`
- Private evidence location: `private/armosphera-llc-tb-gl/`

## Private Preflight Commands

Explicit private paths:

```bash
python3 tools/odoo_armosphera_private_export_preflight.py --root "$ODOO_ARMENIA_ROOT" --trial-balance-file "$PRIVATE_TB_CSV" --general-ledger-file "$PRIVATE_GL_CSV" --period-start 2026-06-01 --period-end 2026-06-30 --json-out "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-2026-06-30.json" --markdown-out "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-2026-06-30.md"
```

Auto-detect after placing exactly one canonical TB file and one canonical GL file:

```bash
python3 tools/odoo_armosphera_private_export_preflight.py --root "$ODOO_ARMENIA_ROOT" --auto-detect-private-pair --period-start 2026-06-01 --period-end 2026-06-30 --json-out "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-2026-06-30.json" --markdown-out "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-2026-06-30.md"
```

## Review Requirements

- Use one Armosphera LLC company scope for both files.
- Use the same closed period start and end for both files.
- Export a true trial balance and a true general ledger, not a management balance workbook or bank statement.
- Place private files only in the approved git-ignored private evidence location.
- Run private preflight before Odoo pair preflight or guarded import review.

## Safety

- Read-only, metadata-only period recommendation.
- Does not read private files, store private file identifiers, import rows, create Odoo records, clear freshness/reporting gates, publish reports, post journals, call external services, or call AI models.
