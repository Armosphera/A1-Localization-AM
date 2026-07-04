# Odoo Armenia First Source Recommended Answers

Generated: `2026-07-04T10:36:50.256421+00:00`
Schema: `odoo_armenia_first_source_recommended_answer_packet.v1`
Recommendation status: `source_intake_owner_review_only`
Selected source family: `armenian_software`
Selected import mode: `both`
Selected software/source label: `Armosphera LLC TB/GL export (source software pending)`
Selected dataset owner: `Armosphera LLC`
Selected dataset: `Armosphera LLC trial balance and general ledger`
Filled answer keys: `20` / `20`

## Recommended Answers

| Key | Recommended Answer |
| --- | --- |
| `account_code_sample` | 1110 |
| `approval_phrase` | I approve this external source intake |
| `chart_alignment_status` | needs_mapping |
| `csv_delimiter` | , |
| `currency_source` | single_company_currency |
| `delivery_method` | manual_upload |
| `export_cadence` | daily |
| `export_language` | hy |
| `file_format` | csv |
| `freshness_tolerance_days` | 1 |
| `general_ledger_headers` | Date, Document, Journal, Partner, Account Code, Account Name, Description, Debit, Credit, Currency |
| `header_row_status` | yes |
| `import_scope` | both |
| `operator_role` | chief_accountant_or_finance_operator |
| `sample_export_file` | {"provided": true, "file_name": "armosphera-llc-tb-and-gl-private-reference", "checksum": "pending_private_tb_gl_file_checksum"} |
| `sample_file_status` | armosphera_llc_tb_gl_private_reference_pending_files_not_in_git |
| `software_name` | Armosphera LLC TB/GL export (source software pending) |
| `software_version` | version_pending_operator_export_metadata |
| `source_family` | armenian_software |
| `trial_balance_headers` | Account Code, Account Name, Opening Debit, Opening Credit, Period Debit, Period Credit, Closing Debit, Closing Credit |

## Odoo Source-Answer Payload

- Schema: `odoo_armenia_external_source_intake_answers.v1`
- Questions: `14`
- Required questions: `13`
- Blocking questions: `13`
- Payload is suitable for the source-answer import wizard to create a source-intake packet for owner review only.

## Research Sources

- `odoo_external_first_source_review_package`: All four source families are prepared for TB and GL metadata-only intake, with Armenian accounting software as the recommended default. (docs/odoo-armenia-external-first-source-import-review-package-latest.json)
- `odoo_source_question_catalog`: The installed source-intake contract requires 13 profile answers and supports family-specific operator guidance. (custom-addons/l10n_am_external_finance/data/source_intake_questions.xml)
- `odoo_source_answer_templates`: Armenian software, 1C, UAE, and generic CSV/Excel templates are available for both trial balance and general ledger. (custom-addons/l10n_am_external_finance/data/source_answer_templates.xml)
- `github_product_research_catalog`: A1 Suite and localization research support external TB/GL reporting cases after chart/VAT/e-invoice parity. (docs/odoo-armenia-github-product-research-catalog-latest.json)
- `owner_answer_armosphera_llc_tb_gl`: Sam selected Armosphera LLC's trial balance and general ledger as the first real external-finance dataset. (conversation://2026-07-04-owner-answers)

## Owner Notes

Use these as Sam's recommended first-source answers for the development pilot. The selected first current dataset is Armosphera LLC's trial balance and general ledger. The underlying source software/version and actual private file checksums still need operator export metadata; no source rows are stored in git. Creating a source-intake packet from these answers is allowed for owner review, but this does not approve profile creation, mappings, imports, report publication, Odoo journal posting, or production use.

## Safety

- Contains only recommended answer values and private sample-file metadata.
- Does not contain source rows or customer amounts.
- Does not approve source intake, create profiles, create mappings, import files, import rows, publish reports, post journals, call external services, or run AI models.
