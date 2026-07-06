# Odoo Armenia A1 Public Chart Parity Packet

Generated: `2026-07-04T20:54:52.513263+00:00`
Schema: `odoo_armenia_chart_a1_public_parity.v1`
Review status: `review_ready_not_accountant_approved`
Production status: `blocked_pending_accountant_review`

## Source Metadata

- Public repository: `SamStep74/A1-Localization-AM`
- Ref/path: `main` / `src/armeniaChartOfAccounts.data.js`
- GitHub blob SHA: `cf34884482d90d20329c692d22d080bde1ad9243`
- Public source body SHA-256: `f23f291eb5a0f54715aeef260fa2b5044415ae38bf908c45cdd301bde617e001`
- Local chart CSV SHA-256: `7bdf698412c3a7d440b2fb2541d7e25062cb227a56d6e610da2f295b3f075949`

## Summary

- Local Odoo accounts: `92`
- Local four-digit numeric accounts: `92` / `92`
- Public A1 unique codes: `623`
- Public A1 3-digit / 4-digit codes: `190` / `433`
- Exact local/public code overlaps: `5`
- Local parent-code overlaps with A1: `63` / `84`
- Local rows with an A1 public parent code: `70` / `92`
- Local parent codes missing from A1 public source: `21`
- Covered public classes: `8` / `9`

## Class Coverage

| Class | Local Accounts | Local Parents | Public Codes | Parent Overlap |
| --- | ---: | ---: | ---: | ---: |
| `1` | `22` | `18` | `110` | `14` |
| `2` | `15` | `11` | `127` | `9` |
| `3` | `11` | `11` | `43` | `6` |
| `4` | `4` | `4` | `20` | `4` |
| `5` | `6` | `6` | `68` | `5` |
| `6` | `9` | `9` | `65` | `7` |
| `7` | `21` | `21` | `91` | `14` |
| `8` | `0` | `0` | `64` | `0` |
| `9` | `4` | `4` | `35` | `4` |

## Bounded Code Samples

- Exact overlap codes: `1111, 1311, 1312, 2141, 2151`
- Parent overlap codes: `111, 112, 121, 122, 131, 132, 141, 142, 143, 144, 151, 152, 153, 154, 211, 212, 214, 215, 221, 222`
- Local parent codes needing review: `161, 162, 163, 191, 213, 219, 315, 316, 317, 318, 319, 519, 613, 623, 723, 734, 735, 736, 739, 759, 761`

## Gates

| Gate | Status |
| --- | --- |
| `local_chart_file_present` | `pass` |
| `local_account_codes_four_digit_numeric` | `pass` |
| `local_duplicate_codes_absent` | `pass` |
| `public_a1_source_metadata_present` | `pass` |
| `public_a1_codes_present` | `pass` |
| `public_a1_source_hash_present` | `pass` |
| `local_parent_overlap_review_ready` | `pass` |
| `required_local_classes_present` | `pass` |
| `public_body_not_stored` | `pass` |

## Safety

- Stores hashes, counts, and bounded code examples only.
- Does not store the public source body or public account names.
- Does not copy external code, clone repositories, create Odoo records, approve/apply/load charts, create accounts/taxes, post journals, or call AI models.
