# Odoo Armenia Reference Localization Catalog

Generated: `2026-07-05T18:01:17.502746+00:00`
Schema: `odoo_armenia_reference_localization_catalog.v1`
Reference modules present: `13` / `13`
Armenia modules present: `9` / `9`
Armenia alignment checks: `17` / `17`
Reference patterns ready: `6` / `6`
Ready: `true`

## Reference Modules

| Module | Source | Countries | Category | Depends | Auto Install | Template CSVs | Template Methods | Models | Views | Tests |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `l10n_fr` | `upstream` | `fr` | `Accounting/Localizations/Account Charts` | `1` | `-` | `0` | `0` | `3` | `2` | `0` |
| `l10n_fr_account` | `upstream` | `fr` | `Accounting/Localizations/Account Charts` | `5` | `['account']` | `5` | `5` | `7` | `1` | `1` |
| `l10n_fr_facturx_chorus_pro` | `upstream` | `fr` | `Accounting/Localizations/EDI` | `3` | `-` | `0` | `0` | `3` | `2` | `2` |
| `l10n_fr_pdp` | `upstream` | `-` | `Accounting/Localizations/EDI` | `4` | `['l10n_fr_account', 'auth_totp_mail']` | `0` | `0` | `14` | `8` | `5` |
| `l10n_fr_pdp_pos` | `upstream` | `-` | `Accounting/Localizations/Reporting` | `2` | `True` | `0` | `0` | `3` | `0` | `1` |
| `l10n_fr_pos_cert` | `upstream` | `-` | `Accounting/Localizations/Point of Sale` | `2` | `True` | `0` | `0` | `5` | `4` | `4` |
| `l10n_de` | `upstream` | `de` | `Accounting/Localizations/Account Charts` | `5` | `['account']` | `8` | `10` | `10` | `2` | `2` |
| `l10n_sa` | `upstream` | `sa` | `Accounting/Localizations/Account Charts` | `3` | `['account']` | `4` | `4` | `4` | `3` | `1` |
| `l10n_sa_edi` | `upstream` | `sa` | `Accounting/Localizations/EDI` | `5` | `-` | `1` | `1` | `14` | `7` | `2` |
| `l10n_sa_edi_pos` | `upstream` | `sa` | `Accounting/Localizations/EDI` | `2` | `-` | `0` | `0` | `7` | `0` | `1` |
| `l10n_sa_pos` | `upstream` | `-` | `Accounting/Localizations/Point of Sale` | `2` | `True` | `0` | `0` | `3` | `0` | `1` |
| `l10n_sa_withholding_tax` | `upstream` | `-` | `Accounting/Localizations/Account Charts` | `2` | `['l10n_sa']` | `0` | `0` | `0` | `0` | `0` |
| `l10n_gcc_invoice` | `upstream` | `-` | `Accounting/Localizations` | `1` | `-` | `0` | `0` | `5` | `2` | `1` |

## Armenia Alignment

| Check | Status | Detail |
| --- | --- | --- |
| `separate_custom_addon` | `pass` | Armenia localization lives in custom-addons and upstream Odoo has no l10n_am module. |
| `country_metadata` | `pass` | countries=['am'] |
| `account_chart_category` | `pass` | category=Accounting/Localizations/Account Charts |
| `account_dependency` | `pass` | depends=['account'] |
| `account_auto_install` | `pass` | auto_install=['account'] |
| `chart_template_decorator` | `pass` | template_codes=['am'], template_targets=['account.journal', 'res.company', 'template_data'] |
| `account_csv_shape` | `pass` | rows=92, missing=[] |
| `tax_csv_shape` | `pass` | rows=4, missing=[] |
| `tax_group_csv_shape` | `pass` | rows=4, missing=[] |
| `fiscal_position_csv_shape` | `pass` | rows=2, missing=[] |
| `account_group_csv_shape` | `pass` | rows=24, missing=[] |
| `edi_split_from_accounting` | `pass` | Armenian e-invoice lane is separate from base accounting localization. |
| `external_finance_split_from_accounting` | `pass` | External source-of-record import lane is separate from base accounting localization. |
| `ai_split_from_accounting` | `pass` | AI/RAG copilot lane is separate from base accounting localization. |
| `bank_import_split_from_accounting` | `pass` | Bank import lane is separate from base accounting localization. |
| `release_governance_split_from_accounting` | `pass` | Release manifest and project health lane is separate from base accounting localization. |
| `operator_governance_split_from_accounting` | `pass` | Operator checklist and approval-gate lane is separate from base accounting localization. |

## Reference Patterns

| Pattern | Status | Reference Modules | Armenia Modules | Decision |
| --- | --- | --- | --- | --- |
| `country_chart_template_package` | `implemented_review_only` | `l10n_fr_account, l10n_de, l10n_sa` | `l10n_am` | Keep the Armenian numbered chart in the base localization module, with production replacement blocked by accountant approval. |
| `edi_and_tax_authority_split` | `implemented_review_only` | `l10n_fr_pdp, l10n_fr_facturx_chorus_pro, l10n_sa_edi` | `l10n_am_einvoice` | Keep HayHashvapah/TaxService connector work in a separate e-invoice add-on with dry-run/audit-only surfaces. |
| `pos_localization_extension` | `tracked_future_scope` | `l10n_fr_pos_cert, l10n_sa_pos, l10n_sa_edi_pos` | `l10n_am_demo` | Track POS certification and ZATCA POS patterns as future Armenia scope; do not add POS compliance until requirements are approved. |
| `withholding_tax_extension` | `implemented_review_only` | `l10n_sa_withholding_tax` | `l10n_am_tax` | Keep Armenian employee withholding and tax-report rows in the tax add-on, with CPA/SRC approval still blocking production. |
| `accounting_export_import_bridge` | `implemented_review_only` | `l10n_fr_account, l10n_de` | `l10n_am_external_finance, l10n_am_bank_import` | Use a no-posting external TB/GL source-of-record lane and bank-import lane instead of mutating Odoo journals for imported evidence. |
| `release_and_operator_governance` | `implemented_review_only` | `l10n_fr_pos_cert, l10n_sa_edi` | `l10n_am_release, l10n_am_oc` | Use explicit release snapshots, cutover queues, and operator evidence gates before any production activation. |

## Armenia Modules

| Module | Source | Countries | Category | Template CSVs | Template Methods | Models | Views | Tests |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `l10n_am` | `custom` | `am` | `Accounting/Localizations/Account Charts` | `5` | `3` | `8` | `2` | `4` |
| `l10n_am_tax` | `custom` | `-` | `Accounting/Localizations` | `0` | `0` | `3` | `1` | `3` |
| `l10n_am_einvoice` | `custom` | `-` | `Accounting/Localizations` | `0` | `0` | `4` | `1` | `4` |
| `l10n_am_external_finance` | `custom` | `-` | `Accounting/Localizations` | `0` | `0` | `2` | `1` | `19` |
| `l10n_am_ai` | `custom` | `-` | `Accounting/Localizations` | `0` | `0` | `5` | `1` | `9` |
| `l10n_am_bank_import` | `custom` | `-` | `Accounting/Localizations` | `0` | `0` | `2` | `1` | `3` |
| `l10n_am_release` | `custom` | `-` | `Accounting/Localizations` | `0` | `0` | `2` | `1` | `1` |
| `l10n_am_oc` | `custom` | `-` | `Accounting/Localizations` | `0` | `0` | `2` | `1` | `1` |
| `l10n_am_demo` | `custom` | `-` | `Accounting/Localizations` | `0` | `0` | `2` | `1` | `1` |

## Official Odoo References

| Key | URL | Scope |
| --- | --- | --- |
| `odoo_19_accounting_localization_developer` | https://www.odoo.com/documentation/19.0/developer/howtos/accounting_localization.html | Chart templates, taxes, fiscal positions, tax reports, and localization module construction. |
| `odoo_19_fiscal_localizations` | https://www.odoo.com/documentation/19.0/applications/finance/fiscal_localizations.html | Fiscal localization package behavior and warning that package changes are constrained after posted entries. |
| `odoo_19_france` | https://www.odoo.com/documentation/19.0/applications/finance/fiscal_localizations/france.html | France localization, e-invoicing, and FEC import/export context. |
| `odoo_19_germany` | https://www.odoo.com/documentation/19.0/applications/finance/fiscal_localizations/germany.html | Germany localization and DATEV export pattern. |
| `odoo_19_saudi_arabia` | https://www.odoo.com/documentation/19.0/applications/finance/fiscal_localizations/saudi_arabia.html | Saudi ZATCA sandbox, simulation, and production-mode pattern. |

## Safety

- Filesystem-only reference catalog.
- Does not mutate upstream or custom add-ons.
- Does not load charts, create accounts, create taxes, post journals, call services, or call AI models.
