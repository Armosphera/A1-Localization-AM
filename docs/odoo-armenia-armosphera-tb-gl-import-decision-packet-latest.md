# Odoo Armenia Armosphera TB/GL Import Decision Packet

Generated: `2026-07-05T13:20:54.495286+00:00`
Schema: `odoo_armenia_armosphera_tb_gl_import_decision_packet.v1`
Decision status: `blocked_pending_canonical_tb_gl_exports`
Selected dataset owner: `Armosphera LLC`
Selected dataset: `Armosphera LLC trial balance and general ledger`
Selected source family: `armenian_software`
Selected import mode: `both`
Local candidates: `134`
Probable TB/GL exports: `0` / `0`
Header review status: `no_canonical_tb_gl_headers_found`
Header-reviewed files: `31`
Legacy XLS coverage complete: `true` (`4` reviewed, `48` skipped, `0` unaccounted)
Header TB/GL wizard-ready: `0` / `0`
Header TB/GL full-ready: `0` / `0`
Can import now: `false`
Can clear freshness gate: `false`

## Recommended Decision

Export canonical Armosphera LLC trial balance and general ledger CSV files with the required columns, then run header preflight, bounded sample preflight, guarded manual import, mapping/classification review, and read-only batch confirmation.

## Required Export Contract

- Trial balance columns: `Account Code`, `Account Name`, `Opening Debit`, `Opening Credit`, `Period Debit`, `Period Credit`, `Closing Debit`, `Closing Credit`
- General ledger columns: `Date`, `Document`, `Journal`, `Partner`, `Account Code`, `Account Name`, `Description`, `Debit`, `Credit`, `Currency`

## Candidate Decisions

| Role | Relative Path | Classification | Decision | Import Allowed | SHA-256 |
| --- | --- | --- | --- | --- | --- |
| `management_balance_reference` | `Balans ARMOSPHERA 2024.xlsx` | `management_balance_workbook` | `reference_only_not_trial_balance` | `false` | `82c3b9972d1f502497a04512fb5125c842a579c77c9419f61ef12338ff68a8a1` |
| `bank_statement_reference` | `2024 tarekan/DepositStatement.csv` | `bank_statement_candidate` | `route_to_bank_statement_lane_not_general_ledger` | `false` | `0d0112f039cfb1ac0f4238a28a62bc8846ab4320b47ccd76379b1ef5a10c07c1` |

## Next Steps

- Export a true Armosphera LLC trial balance CSV from the source accounting software.
- Export a true Armosphera LLC general ledger CSV from the same source and period.
- Run Odoo header preflight on both files before any import.
- Run bounded sample preflight without storing private rows in git.
- Use the guarded manual import wizards only after the daily checklist row is safe to import.
- Prepare account mappings and statement classifications before read-only confirmation.

## Safety

- Reads existing metadata artifacts only; does not open private accounting files.
- Does not store source rows, amounts, partner names, credentials, or private file bodies.
- Does not create Odoo records, source profiles, mappings, imports, report rows, or journals.
- Management-balance files are blocked from trial-balance import.
- Bank-statement files are blocked from general-ledger import.
