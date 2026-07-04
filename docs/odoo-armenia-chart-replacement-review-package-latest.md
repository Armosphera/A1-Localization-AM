# Odoo Armenia Chart Replacement Review Package

Generated: `2026-07-04T05:27:13.273474+00:00`
Schema: `odoo_armenia_chart_replacement_review_package.v1`
Chart template: `am`
Review status: `pass`
Production status: `blocked_pending_accountant_review`

## Summary

- Accounts: `92`
- Account groups: `24`
- Tax groups: `4`
- Taxes: `4`
- Fiscal positions: `2`
- Four-digit numeric account codes: `92` / `92`
- Required account XML IDs present: `10` / `10`
- Required tax XML IDs present: `2` / `2`
- Required account types present: `6` / `6`
- Armenian account names present: `0` / `92`

## Account Classes

| Class | Label | Accounts | Code Range | Sample Accounts |
| --- | --- | ---: | --- | --- |
| `1` | Assets and current assets | 22 | `1110`-`1910` | `1110` Cash on hand (AMD), `1111` Cash on hand (foreign currency), `1120` Cash in transit |
| `2` | Non-current assets | 15 | `2110`-`2410` | `2110` Land, `2120` Buildings, `2121` Accumulated depreciation - Buildings |
| `3` | Current liabilities | 11 | `3110`-`3220` | `3110` Trade payables (suppliers), `3120` Salary payable, `3130` VAT payable (output VAT) |
| `4` | Non-current liabilities | 4 | `4110`-`4140` | `4110` Long-term bank loans, `4120` Bonds payable, `4130` Other long-term liabilities |
| `5` | Equity | 6 | `5110`-`5199` | `5110` Authorized capital, `5120` Additional paid-in capital, `5130` Retained earnings |
| `6` | Revenue and other income | 9 | `6110`-`6310` | `6110` Sales - domestic (subject to VAT 20%), `6120` Sales - exports (0% VAT), `6130` Sales - services |
| `7` | Expenses and direct costs | 21 | `7110`-`7610` | `7110` Cost of goods sold, `7120` Cost of services rendered, `7210` Salaries expense |
| `9` | Off-balance sheet | 4 | `9110`-`9140` | `9110` Goods on consignment (received), `9120` Goods on consignment (sent), `9130` Guarantees received |

## Account Types

| Account Type | Accounts |
| --- | ---: |
| `asset_cash` | 6 |
| `asset_current` | 9 |
| `asset_fixed` | 10 |
| `asset_non_current` | 5 |
| `asset_prepayments` | 4 |
| `asset_receivable` | 3 |
| `equity` | 5 |
| `equity_unaffected` | 1 |
| `expense` | 17 |
| `expense_depreciation` | 2 |
| `expense_direct_cost` | 2 |
| `income` | 4 |
| `income_other` | 5 |
| `liability_current` | 10 |
| `liability_non_current` | 4 |
| `liability_payable` | 1 |
| `off_balance` | 4 |

## Taxes And Fiscal Positions

| Tax | Use | Amount | Group | Country |
| --- | --- | ---: | --- | --- |
| `am_vat_20_sale` VAT 20% | `sale` | 20.0 | `am_tax_group_vat` | `base.am` |
| `am_vat_20_purchase` VAT 20% | `purchase` | 20.0 | `am_tax_group_vat` | `base.am` |
| `am_vat_0_export` VAT 0% | `sale` | 0.0 | `am_tax_group_vat_zero` | `base.am` |
| `am_profit_tax_18` Profit Tax 18% | `sale` | 18.0 | `am_tax_group_profit` | `base.am` |

| Fiscal Position | Auto Apply | Country |
| --- | --- | --- |
| `am_fiscal_position_domestic` Armenia - Domestic | `1` | `base.am` |
| `am_fiscal_position_foreign` Outside Armenia | `0` | `-` |

## Review Findings

- Missing required accounts: `none`
- Missing required taxes: `none`
- Missing required account types: `none`
- Duplicate account codes: `none`
- Group overlap count: `0`
- Production blockers: `accountant_approval_missing, source_references_missing, armenian_account_name_translation_review_needed, armenian_tax_group_translation_review_needed, armenian_group_name_translation_review_needed`

## Approval Questions

| Key | Required | Stored In Git |
| --- | --- | --- |
| `accountant_name` | `true` | `false` |
| `approval_status` | `true` | `false` |
| `approval_date` | `true` | `false` |
| `approved_chart_version` | `true` | `false` |
| `source_references` | `true` | `false` |
| `exceptions_or_required_changes` | `true` | `false` |
| `approval_phrase` | `true` | `false` |

## Gates

| Gate | Status |
| --- | --- |
| `template_files_present` | `pass` |
| `account_rows_present` | `pass` |
| `account_codes_numeric` | `pass` |
| `account_codes_four_digit` | `pass` |
| `duplicate_codes_absent` | `pass` |
| `required_accounts_present` | `pass` |
| `required_taxes_present` | `pass` |
| `required_account_types_present` | `pass` |
| `groups_present` | `pass` |
| `group_overlaps_absent` | `pass` |
| `tax_groups_present` | `pass` |
| `taxes_present` | `pass` |
| `fiscal_positions_present` | `pass` |

## Safety

- Reads only chart-template CSV files.
- Does not create Odoo records, approve the chart, apply source rows, load charts, create accounts, create taxes, post journals, call services, or call AI models.
