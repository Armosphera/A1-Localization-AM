# Odoo Armenia Armosphera TB/GL Header Review

Generated: `2026-07-05T13:20:49.004863+00:00`
Schema: `odoo_armenia_armosphera_tb_gl_header_review.v1`
Status: `no_canonical_tb_gl_headers_found`
Source root exists: `true`
Selected files: `31`
Reviewed files: `31`
Legacy XLS coverage: `4` reviewed, `48` skipped, `0` unaccounted of `52`
Legacy conversions: `4` / `4`
Trial-balance wizard-ready headers: `0`
General-ledger wizard-ready headers: `0`
Full TB/GL header candidates: `0` / `0`
Can import now: `false`
Can clear freshness gate: `false`

## Best Candidates

| Role | Relative Path | Matched Fields | Missing Fields | Wizard Ready | Full Statement Ready |
| --- | --- | ---: | ---: | --- | --- |
| `trial_balance` | `2024/Գործընկերների մնացորդներ առ 28․11․24.xlsx` | `2` | `6` | `false` | `false` |
| `general_ledger` | `2024/Գործընկերների մնացորդներ առ 28․11․24.xlsx` | `3` | `7` | `false` | `false` |

## Reviewed File Summary

| Relative Path | Status | TB Matched | GL Matched | Header Candidate |
| --- | --- | ---: | ---: | --- |
| `2022/03.xlsx` | `xlsx_header_rows_read` | `1` | `1` | `false` |
| `2022/04.xlsx` | `xlsx_header_rows_read` | `1` | `1` | `false` |
| `2022/Balans ARMOSPHERA 2022 (1) (1).xlsx` | `xlsx_header_rows_read` | `0` | `0` | `false` |
| `2022/Balans ARMOSPHERA 2022 (1).xlsx` | `xlsx_header_rows_read` | `0` | `0` | `false` |
| `2022/Balans ARMOSPHERA 2022 (2).xlsx` | `xlsx_header_rows_read` | `0` | `0` | `false` |
| `2022/Balans ARMOSPHERA 2022.xlsx` | `xlsx_header_rows_read` | `0` | `0` | `false` |
| `2022/Copy of PARTQ 17.05.22.xlsx` | `xlsx_header_rows_read` | `0` | `1` | `false` |
| `2022/LoanSchedule.csv` | `csv_header_rows_read:utf-16:tab` | `0` | `0` | `false` |
| `2024/01.xlsx` | `xlsx_header_rows_read` | `1` | `1` | `false` |
| `2024/02.xlsx` | `xlsx_header_rows_read` | `1` | `1` | `false` |
| `2024/Energy provider.xlsx` | `xlsx_header_rows_read` | `0` | `0` | `false` |
| `2024/Materials.xlsx` | `xlsx_header_rows_read` | `0` | `0` | `false` |
| `2024/Pahest.xlsx` | `xlsx_header_rows_read` | `1` | `1` | `false` |
| `2024/Գործընկերների մնացորդներ առ 28․11․24.xlsx` | `xlsx_header_rows_read` | `2` | `3` | `false` |
| `2024/Սպայկա ձեռքբերումներ այլ այգիներից.xlsx` | `xlsx_header_rows_read` | `0` | `0` | `false` |
| `2025/03.xlsx` | `xlsx_header_rows_read` | `1` | `1` | `false` |
| `2025/05.xlsx` | `xlsx_header_rows_read` | `1` | `1` | `false` |
| `2025/09.xlsx` | `xlsx_header_rows_read` | `1` | `1` | `false` |
| `2025/11.xlsx` | `xlsx_header_rows_read` | `1` | `1` | `false` |
| `2025/2025 Unpaid invoices/Գործընկերների մնացորդներ առ 29․09․25.xlsx` | `xlsx_header_rows_read` | `1` | `2` | `false` |
| `2026/01.xlsx` | `xlsx_header_rows_read` | `1` | `1` | `false` |
| `2026/02.xlsx` | `xlsx_header_rows_read` | `1` | `1` | `false` |
| `2026/03 copy.xlsx` | `xlsx_header_rows_read` | `1` | `1` | `false` |
| `2026/06.xlsx` | `xlsx_header_rows_read` | `1` | `1` | `false` |
| `Balans ARMOSPHERA 2024.xlsx` | `xlsx_header_rows_read` | `0` | `0` | `false` |
| `invoices/2025 Unpaid invoices/Գործընկերների մնացորդներ առ 29․09․25.xlsx` | `xlsx_header_rows_read` | `1` | `2` | `false` |
| `invoices/Արմոսֆերա, շենք.xlsx` | `xlsx_header_rows_read` | `1` | `1` | `false` |
| `2024/2022.xls` | `legacy_xls_converted_to_temp_xlsx;xlsx_header_rows_read` | `2` | `2` | `false` |
| `2024/2023.xls` | `legacy_xls_converted_to_temp_xlsx;xlsx_header_rows_read` | `2` | `2` | `false` |
| `2024/արմոսֆերա հաշվարկ(1).xls` | `legacy_xls_converted_to_temp_xlsx;xlsx_header_rows_read` | `2` | `2` | `false` |
| `Գործընկերների մնացորդներ առ 26․12․24.xls` | `legacy_xls_converted_to_temp_xlsx;xlsx_header_rows_read` | `1` | `2` | `false` |

## Skipped Legacy XLS Coverage

| Skip Reason | Count |
| --- | ---: |
| `personnel documents` | `23` |
| `taxes/` | `5` |
| `wches` | `2` |
| `աշխատավարձ` | `14` |
| `շահութահարկ` | `1` |
| `պահեստ` | `3` |

## Safety

- Shape-only local filesystem review.
- Header values, source rows, numeric amounts, partner names, and converted legacy files are not stored.
- Legacy `.xls` files are converted only in a temporary directory and deleted immediately.
- Does not create Odoo records, source intakes, profiles, mappings, imports, report rows, journals, filings, external calls, or model calls.
