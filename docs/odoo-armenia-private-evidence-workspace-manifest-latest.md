# Odoo Armenia Private Evidence Workspace Manifest

Generated: `2026-07-05T18:02:08.476611+00:00`
Schema: `odoo_armenia_private_evidence_workspace_manifest.v1`
Workspace status: `ready_for_private_workspace_handoff`
Source sync overall: `development_ready_blocked_by_owner_gates`
Bundles: `3`
Private locations: `3` (`3` existing, `0` not present)
Blocked gates: `9`
Evidence slots: `0` complete, `15` missing, `15` total
Private root gitignored: `true`
Can clear gates from manifest: `0`

## Bundle Locations

| Bundle | Phase | Location Template | Exists Now | Gates | Slots Missing | Ready For Private Review |
| --- | --- | --- | --- | ---: | ---: | --- |
| Accountant chart approval bundle | `regulated_chart_review` | `private/accountant-chart-approval/` | `true` | `1` | `5` | `false` |
| CPA/SRC tax and e-invoice approval bundle | `regulated_tax_einvoice_review` | `private/cpa-src-tax-einvoice-approval/` | `true` | `1` | `5` | `false` |
| Armosphera current TB/GL bundle | `private_armosphera_tb_gl_review` | `private/armosphera-llc-tb-gl/` | `true` | `7` | `5` | `false` |

## Allowed Public Metadata

- bundle id
- blocked gate names
- private evidence location template
- evidence slot count
- missing evidence slot count
- approval phrase match count
- aggregate preflight status/counts
- safe public output path

## Forbidden Public Fields

- private file paths
- private file names
- source row values
- source row counts beyond aggregate reviewed counts
- amount totals from private exports
- partner names
- credentials
- certificates
- private keys
- full signed approvals
- full private contracts

## Safety

- Read-only manifest over existing public evidence packets.
- Does not create directories, read private files, store filled evidence, import files, connect to Odoo, create records, clear gates, approve chart/tax mappings, publish reports, post journals, call external services, or call AI models.
