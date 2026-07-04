# Odoo Armenia External Source-of-Record Catalog

Generated: `2026-07-04T05:10:06.843270+00:00`
Schema: `odoo_armenia_external_source_of_record_catalog.v1`
Status: `pass`
Profile-ready families: `4` / `4`
Adapter-ready families: `4` / `4`
Trial-balance family coverage: `4` / `4`
General-ledger family coverage: `4` / `4`
Unsafe profiles: `0`
Required source-intake questions: `11` / `11`
Read-only SQL view models: `12` / `12`
Required menus: `13` / `13`
Test evidence files ready: `4` / `4`

## Source Families

| Family | Daily Primary External | TB/GL | No Odoo Posting | Ready | Issues |
| --- | --- | --- | --- | --- | --- |
| `armenian_software` | `true` | `true` | `true` | `true` | - |
| `one_c` | `true` | `true` | `true` | `true` | - |
| `uae` | `true` | `true` | `true` | `true` | - |
| `generic` | `true` | `true` | `true` | `true` | - |

## Code Evidence

- Required models present: `17` / `17`.
- Read-only SQL view models present: `12` / `12`.
- Required menus present: `13` / `13`.
- Guard strings all present: `true`.

## Test Evidence

| Test file | Markers | Ready |
| --- | --- | --- |
| `custom-addons/l10n_am_external_finance/tests/test_import_wizard_guard.py` | `5/5` | `true` |
| `custom-addons/l10n_am_external_finance/tests/test_daily_checklist_proof.py` | `4/4` | `true` |
| `custom-addons/l10n_am_external_finance/tests/test_source_record_blocker_proof.py` | `4/4` | `true` |
| `custom-addons/l10n_am_external_finance/tests/test_pipeline_proof.py` | `9/9` | `true` |

## Safety

- Filesystem-only source-of-record substitution contract proof.
- Does not connect to Odoo, import files, read or store source rows, or create records.
- Does not create accounts, account moves, move lines, journals, filings, or submissions.
- Does not call external services or AI models.
