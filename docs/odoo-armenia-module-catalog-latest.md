# Odoo Armenia Module Catalog

Generated: 2026-07-05T12:22:40.647245+00:00

## Upstream Snapshot

- Branch: `19.0`
- Local head: `05b36ef513aeff9faf31a602f93a942fee54296b`
- Remote `origin/19.0`: `05b36ef513aeff9faf31a602f93a942fee54296b`
- Synchronized with remote 19.0: `true`
- Upstream worktree clean: `true`

## Odoo Open-Source Add-On Inventory

- Total upstream modules scanned: `650`
- Installable upstream modules: `648`
- Application modules: `34`
- `l10n_*` localization modules: `221`
- Accounting localization modules: `207`
- Localizations with country metadata: `149`
- Localizations with `data/template`: `125`
- Localizations with account template CSVs: `98`
- Localizations with tax-report data: `90`

## Top Categories

| Category | Upstream Modules |
| --- | ---: |
| Accounting/Localizations/Account Charts | 120 |
| Hidden | 40 |
| Sales/Sales | 37 |
| Website/Website | 37 |
| Accounting/Localizations/EDI | 34 |
| Sales/Point of Sale | 29 |
| Accounting/Accounting | 27 |
| Accounting/Localizations | 27 |
| Hidden/Tests | 25 |
| Hidden/Tools | 24 |
| Accounting/Payment Providers | 21 |
| Marketing/Events | 17 |
| Accounting/Localizations/Point of Sale | 15 |
| Supply Chain/Inventory | 14 |
| Productivity/Dashboard | 14 |
| Marketing/Email Marketing | 13 |
| Services/Project | 13 |
| Sales/CRM | 11 |
| Human Resources | 11 |
| Supply Chain/Purchase | 11 |

## Reference Localizations

| Module | Present | Countries | Depends | Auto Install | Template | Tax Reports | Reports | Wizards |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `l10n_de` | yes | de | base_iban, base_vat, l10n_din5008, account, account_edi_ubl_cii | `['account']` | `true` | `false` | `false` | `true` |
| `l10n_fr` | yes | fr | base | `False` | `false` | `false` | `false` | `false` |
| `l10n_sa` | yes | sa | l10n_gcc_invoice, account, account_debit_note | `['account']` | `true` | `true` | `true` | `true` |
| `l10n_sa_edi` | yes | sa | account_edi, account_edi_ubl_cii, l10n_sa, base_vat, certificate | `False` | `true` | `false` | `true` | `true` |
| `l10n_sa_withholding_tax` | yes | - | l10n_account_withholding_tax, l10n_sa | `['l10n_sa']` | `false` | `false` | `false` | `false` |
| `l10n_gcc_invoice` | yes | - | account | `False` | `false` | `false` | `true` | `false` |

## Armenia Custom Modules

| Module | Version | Depends | Dependency Status | Tests | Path |
| --- | --- | --- | --- | ---: | --- |
| `l10n_am` | `0.2.6` | account | resolved | 4 | `custom-addons/l10n_am` |
| `l10n_am_ai` | `0.9.1` | l10n_am, mail | resolved | 9 | `custom-addons/l10n_am_ai` |
| `l10n_am_external_finance` | `0.45.0` | l10n_am, base_import, account | resolved | 19 | `custom-addons/l10n_am_external_finance` |
| `l10n_am_bank_import` | `0.1.1` | l10n_am, l10n_am_external_finance, account | resolved | 3 | `custom-addons/l10n_am_bank_import` |
| `l10n_am_tax` | `0.1.1` | l10n_am, l10n_am_external_finance, account | resolved | 3 | `custom-addons/l10n_am_tax` |
| `l10n_am_einvoice` | `0.1.15` | l10n_am, l10n_am_external_finance, account | resolved | 4 | `custom-addons/l10n_am_einvoice` |
| `l10n_am_oc` | `0.40.0` | l10n_am, l10n_am_external_finance, l10n_am_ai, l10n_am_tax, l10n_am_einvoice | resolved | 1 | `custom-addons/l10n_am_oc` |
| `l10n_am_release` | `0.1.0` | l10n_am, l10n_am_external_finance, l10n_am_ai, l10n_am_bank_import, l10n_am_tax, l10n_am_einvoice | resolved | 1 | `custom-addons/l10n_am_release` |
| `l10n_am_demo` | `0.1.0` | l10n_am, l10n_am_external_finance, l10n_am_ai, l10n_am_bank_import, l10n_am_tax, l10n_am_einvoice, l10n_am_release | resolved | 1 | `custom-addons/l10n_am_demo` |

## Gates

| Gate | Status |
| --- | --- |
| `upstream_checkout_current` | `pass` |
| `upstream_worktree_clean` | `pass` |
| `upstream_module_inventory` | `pass` |
| `upstream_localization_inventory` | `pass` |
| `custom_modules_separate` | `pass` |
| `custom_dependencies_resolved` | `pass` |
| `reference_localizations_present` | `pass` |

## Design Implications

- Keep Armenia as custom-addons modules next to upstream Odoo, not inside upstream/odoo.
- Register the Armenia chart through Odoo's localization template mechanism and auto_install with account, matching accounting-localization patterns.
- Split optional surfaces into add-ons, as Saudi Arabia does for EDI/POS/withholding and as the Armenia project does for tax, e-invoice, external finance, bank import, and AI.
- Use this catalog after every upstream fetch to verify module counts, dependencies, and reference localization structure before upgrading Armenia modules.

## Safety

- Read-only filesystem and manifest scan.
- No module install or upgrade.
- No Odoo database mutation.
- No crawling, indexing, model calls, filings, or journal posting.
