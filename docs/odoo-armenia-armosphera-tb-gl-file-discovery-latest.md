# Odoo Armenia Armosphera TB/GL File Discovery

Generated: `2026-07-04T11:12:57.670817+00:00`
Schema: `odoo_armenia_armosphera_tb_gl_file_discovery.v1`
Source root exists: `true`
Discovery status: `real_armosphera_accounting_files_found_canonical_tb_gl_missing`
Candidate files: `134`
Readable metadata files: `6`
Probable trial-balance exports: `0`
Probable general-ledger exports: `0`
Canonical TB/GL ready: `false`

## Current Finding

Armosphera accounting files were found locally, but no canonical TB/GL export is proven by metadata-only discovery yet.

Recommended next action: Export a true Armosphera LLC trial balance and general ledger from the source accounting software with account code/name, debit/credit, opening/closing, date, document, partner, and description columns.

## Best Available Non-Canonical Candidates

| Role | Relative Path | Classification | Import Readiness | SHA-256 |
| --- | --- | --- | --- | --- |
| `management_balance` | `Balans ARMOSPHERA 2024.xlsx` | `management_balance_workbook` | `not_canonical_trial_balance` | `82c3b9972d1f502497a04512fb5125c842a579c77c9419f61ef12338ff68a8a1` |
| `bank_statement` | `2024 tarekan/DepositStatement.csv` | `bank_statement_candidate` | `not_general_ledger` | `0d0112f039cfb1ac0f4238a28a62bc8846ab4320b47ccd76379b1ef5a10c07c1` |

## Classification Counts

| Classification | Count |
| --- | ---: |
| `accounting_file_candidate` | `67` |
| `bank_statement_candidate` | `5` |
| `inventory_or_warehouse_workbook` | `1` |
| `legacy_excel_needs_conversion` | `52` |
| `management_balance_workbook` | `5` |
| `partner_balance_workbook` | `3` |
| `tax_schedule_or_tax_workbook` | `1` |

## Safety

- Metadata-only local filesystem discovery.
- Stores file names, paths, sizes, checksums, sheet dimensions, and keyword categories only.
- Does not store raw rows, numeric amounts, partner names, source rows, credentials, or answer bodies.
- Does not create Odoo records, source intakes, profiles, mappings, imports, or journal entries.
- Does not call external services or AI models.
