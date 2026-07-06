# Odoo Armenia Private Evidence Workspace Bootstrap

Generated: `2026-07-05T17:26:35.188602+00:00`
Schema: `odoo_armenia_private_evidence_workspace_bootstrap.v1`
Source manifest status: `ready_for_private_workspace_handoff`
Bootstrap status: `ready_for_operator_upload`
Target directories: `3` existing, `0` missing, `3` total
Private root gitignored: `true`
Blocked gates represented: `9`
Evidence slots still missing: `15` / `15`
Can clear gates from bootstrap: `0`

## Drop Zones

| Bundle | Phase | Location Template | Safe | Exists Now | Gates | Missing Slots |
| --- | --- | --- | --- | --- | ---: | ---: |
| Accountant chart approval bundle | `regulated_chart_review` | `private/accountant-chart-approval/` | `true` | `true` | `1` | `5` |
| CPA/SRC tax and e-invoice approval bundle | `regulated_tax_einvoice_review` | `private/cpa-src-tax-einvoice-approval/` | `true` | `true` | `1` | `5` |
| Armosphera current TB/GL bundle | `private_armosphera_tb_gl_review` | `private/armosphera-llc-tb-gl/` | `true` | `true` | `7` | `5` |

## Operator Next Steps

- Place signed chart approval evidence only in the accountant chart private drop zone.
- Place CPA/SRC tax, e-invoice, credential-custody, and HayHashvapah contract evidence only in the CPA/SRC private drop zone.
- Place the current Armosphera LLC canonical trial-balance and general-ledger exports only in the Armosphera TB/GL private drop zone.
- After evidence is present, run the private preflight/review commands from the private-review runbook and regenerate public aggregate receipts.

## Safety

- Default reporting mode is read-only and public-metadata only.
- `--create-directories` creates only empty directories under the git-ignored `private/` root.
- Does not create files, read private files, list private file names, store filled evidence, import files, connect to Odoo, create records, clear gates, approve chart/tax mappings, publish reports, post journals, call external services, or call AI models.
