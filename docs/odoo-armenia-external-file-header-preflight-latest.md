# Odoo Armenia External File Header Preflight

Generated: `2026-07-04T18:59:41.827135+00:00`
Schema: `odoo_armenia_external_file_header_preflight.v1`
Packages: `4`
Starter cases ready: `8` / `8`
Negative controls blocked: `3` / `3`
All starter headers ready: `true`

## Starter Header Cases

| Case | Family | Kind | Matched | Wizard-ready | Statement-ready | Missing |
| --- | --- | --- | --- | --- | --- | --- |
| `armenian_software_trial_balance_starter` | `armenian_software` | `trial_balance` | `8/8` | `true` | `true` | - |
| `armenian_software_general_ledger_starter` | `armenian_software` | `general_ledger` | `10/10` | `true` | `true` | - |
| `generic_trial_balance_starter` | `generic` | `trial_balance` | `8/8` | `true` | `true` | - |
| `generic_general_ledger_starter` | `generic` | `general_ledger` | `10/10` | `true` | `true` | - |
| `one_c_trial_balance_starter` | `one_c` | `trial_balance` | `8/8` | `true` | `true` | - |
| `one_c_general_ledger_starter` | `one_c` | `general_ledger` | `10/10` | `true` | `true` | - |
| `uae_trial_balance_starter` | `uae` | `trial_balance` | `8/8` | `true` | `true` | - |
| `uae_general_ledger_starter` | `uae` | `general_ledger` | `10/10` | `true` | `true` | - |

## Negative Controls

| Case | Kind | Scenario | Status | Missing required | Ambiguous selected headers |
| --- | --- | --- | --- | --- | --- |
| `generic_trial_balance_missing_account_code` | `trial_balance` | `account_code` | `blocked` | account_code | - |
| `generic_general_ledger_missing_posting_date` | `general_ledger` | `posting_date` | `blocked` | posting_date | - |
| `generic_general_ledger_ambiguous_description` | `general_ledger` | `single_description_header_selected_for_account_name_and_line_label` | `blocked` | - | description -> account_name, line_label |

## Safety

- Metadata-only header analysis.
- Does not read, store, or render source data rows.
- Does not create source profiles, import runs, batches, or lines.
- Does not call external services or AI models.
- Does not post journals or file returns.
