# Odoo Armenia External First Source Import Review Package

Generated: `2026-07-04T07:37:14.044694+00:00`
Schema: `odoo_armenia_external_first_source_import_review_package.v1`
Review status: `pass`
Production status: `blocked_pending_first_source_answers_and_owner_approval`

## Summary

- Ready source families: `4` / `4`
- Trial-balance family coverage: `4` / `4`
- General-ledger family coverage: `4` / `4`
- No-posting source families: `4` / `4`
- Source-of-record catalog status: `pass`
- Focused first-source answers: `0` / `20`
- Source-intake answers: `0` / `13`
- Required projection ready: `true`
- Selected payload ready: `false`

## Source Family Choices

| Family | Profile | TB Fields | GL Fields | TB Aliases | GL Aliases | No Posting | Next Action |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- |
| `armenian_software` | Armenian accounting software daily finance source | 8/8 | 10/10 | 20 | 27 | `true` | `fill_first_source_answer_packet` |
| `one_c` | 1C daily finance source | 8/8 | 10/10 | 24 | 29 | `true` | `fill_first_source_answer_packet` |
| `uae` | UAE accounting software daily finance source | 8/8 | 10/10 | 19 | 29 | `true` | `fill_first_source_answer_packet` |
| `generic` | Generic CSV/Excel daily finance source | 8/8 | 10/10 | 0 | 0 | `true` | `fill_first_source_answer_packet` |

## Operator Choice

- Ready choices: `armenian_software, one_c, uae, generic`
- Recommended default for first pilot: `armenian_software`
- Answer key to fill: `source_family`
- Next answer packet: `docs/odoo-armenia-first-source-answer-packet-latest.json`

## Production Blockers

- `first_source_family_selection_missing`
- `filled_first_source_answer_packet_missing`
- `private_sample_file_reference_missing`
- `owner_source_intake_approval_missing`
- `first_real_tb_gl_import_missing`
- `external_source_freshness_missing`

## Gates

| Gate | Status |
| --- | --- |
| `adapter_catalog_present` | `pass` |
| `adapter_catalog_schema` | `pass` |
| `adapter_families_ready` | `pass` |
| `source_of_record_catalog_present` | `pass` |
| `source_of_record_catalog_schema` | `pass` |
| `source_of_record_contract_ready` | `pass` |
| `first_source_answer_packet_present` | `pass` |
| `first_source_validation_missing_answers` | `pass` |
| `first_source_projection_ready_shape` | `pass` |
| `selected_payload_not_ready_without_answers` | `pass` |
| `no_unsafe_family_rows` | `pass` |
| `no_odoo_posting_enabled` | `pass` |

## Safety

- Reads only local seed files and generated metadata evidence.
- Does not connect to Odoo, import files, read or store source rows, create intakes/profiles/mappings/imports, confirm batches, publish reports, or post journals.
- Does not store filled answer bodies, credentials, or call external services or AI models.
