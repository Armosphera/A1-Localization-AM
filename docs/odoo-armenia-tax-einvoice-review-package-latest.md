# Odoo Armenia Tax/E-Invoice Review Package

Generated: `2026-07-04T06:06:35.894550+00:00`
Schema: `odoo_armenia_tax_einvoice_review_package.v1`
Review status: `pass`
Production status: `blocked_pending_cpa_src_review`

## Summary

- Mapping rows: `11`
- VAT / profit tax / employee withholding rows: `6` / `4` / `1`
- Metadata-only mappings: `11` / `11`
- Needs CPA review: `11` / `11`
- Approved mappings: `0`
- Native account reports implemented: `0`
- Tax return audit-only ready: `true`
- E-invoice local-only ready: `true`
- Tax/e-invoice answers: `0` / `9`
- Tax mapping answers: `0` / `7`
- SRC review answers: `0` / `5`

## Mapping Rows

| XML ID | Report | Box | Basis | Legal Source | Status | Implementation |
| --- | --- | --- | --- | --- | --- | --- |
| `tax_map_employee_income_tax_withheld` | `employee_income_tax` | `EMPLOYEE_INCOME_TAX_WITHHELD` | `account_codes` | `arlis.am` | `needs_cpa_review` | `metadata_only` |
| `tax_map_profit_revenue` | `profit_tax` | `PROFIT_REVENUE` | `account_codes` | `arlis.am` | `needs_cpa_review` | `metadata_only` |
| `tax_map_profit_expenses` | `profit_tax` | `PROFIT_DEDUCTIBLE_EXPENSES` | `account_codes` | `arlis.am` | `needs_cpa_review` | `metadata_only` |
| `tax_map_profit_taxable_base` | `profit_tax` | `PROFIT_TAXABLE_BASE` | `manual_review` | `arlis.am` | `needs_cpa_review` | `metadata_only` |
| `tax_map_profit_tax_accrual` | `profit_tax` | `PROFIT_TAX_ACCRUAL` | `manual_review` | `arlis.am` | `needs_cpa_review` | `metadata_only` |
| `tax_map_vat_output_20_base` | `vat` | `VAT_OUTPUT_20_BASE` | `odoo_tax` | `petekamutner.am` | `needs_cpa_review` | `metadata_only` |
| `tax_map_vat_output_20_tax` | `vat` | `VAT_OUTPUT_20_TAX` | `odoo_tax` | `petekamutner.am` | `needs_cpa_review` | `metadata_only` |
| `tax_map_vat_export_0_base` | `vat` | `VAT_EXPORT_0_BASE` | `odoo_tax` | `petekamutner.am` | `needs_cpa_review` | `metadata_only` |
| `tax_map_vat_input_20_base` | `vat` | `VAT_INPUT_20_BASE` | `odoo_tax` | `petekamutner.am` | `needs_cpa_review` | `metadata_only` |
| `tax_map_vat_input_20_tax` | `vat` | `VAT_INPUT_20_TAX` | `odoo_tax` | `petekamutner.am` | `needs_cpa_review` | `metadata_only` |
| `tax_map_vat_net_position` | `vat` | `VAT_NET_POSITION` | `manual_review` | `arlis.am` | `needs_cpa_review` | `metadata_only` |

## Production Blockers

- `cpa_tax_mapping_approval_missing`
- `current_tax_law_reference_review_missing`
- `native_account_report_implementation_missing`
- `src_einvoice_schema_review_missing`
- `einvoice_provider_contract_missing`
- `official_filing_and_submission_approval_missing`

## Gates

| Gate | Status |
| --- | --- |
| `answer_packet_present` | `pass` |
| `answer_validation_missing_answers` | `pass` |
| `einvoice_local_only` | `pass` |
| `mapping_metadata_only` | `pass` |
| `mapping_references_present` | `pass` |
| `mapping_report_kind_coverage` | `pass` |
| `mapping_requires_cpa_review` | `pass` |
| `mapping_rows_present` | `pass` |
| `mapping_seed_file_present` | `pass` |
| `no_account_report_implementation` | `pass` |
| `no_approved_tax_mappings` | `pass` |
| `submission_stays_blocked` | `pass` |
| `tax_return_audit_only` | `pass` |

## Safety

- Reads only local seed files plus generated metadata evidence.
- Does not connect to Odoo or mutate the database.
- Does not approve mappings, implement account reports, unblock tax returns, or file returns.
- Does not sign, upload, or submit e-invoices.
- Does not call external services or AI models, store credentials, post journals, or mutate accounting records.
