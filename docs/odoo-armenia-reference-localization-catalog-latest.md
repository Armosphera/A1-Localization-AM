# Odoo Armenia Reference Localization Catalog

Generated: `2026-07-04T08:26:30.202018+00:00`
Schema: `odoo_armenia_reference_localization_catalog.v1`
Reference modules present: `6` / `6`
Armenia modules present: `5` / `5`
Armenia alignment checks: `14` / `14`
Ready: `true`

## Reference Modules

| Module | Source | Countries | Category | Depends | Auto Install | Template CSVs | Template Methods | Tests |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `l10n_fr` | `upstream` | `fr` | `Accounting/Localizations/Account Charts` | `1` | `-` | `0` | `0` | `0` |
| `l10n_de` | `upstream` | `de` | `Accounting/Localizations/Account Charts` | `5` | `['account']` | `8` | `10` | `2` |
| `l10n_sa` | `upstream` | `sa` | `Accounting/Localizations/Account Charts` | `3` | `['account']` | `4` | `4` | `1` |
| `l10n_sa_edi` | `upstream` | `sa` | `Accounting/Localizations/EDI` | `5` | `-` | `1` | `1` | `2` |
| `l10n_sa_withholding_tax` | `upstream` | `-` | `Accounting/Localizations/Account Charts` | `2` | `['l10n_sa']` | `0` | `0` | `0` |
| `l10n_gcc_invoice` | `upstream` | `-` | `Accounting/Localizations` | `1` | `-` | `0` | `0` | `1` |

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

## Armenia Modules

| Module | Source | Countries | Category | Template CSVs | Template Methods | Tests |
| --- | --- | --- | --- | --- | --- | --- |
| `l10n_am` | `custom` | `am` | `Accounting/Localizations/Account Charts` | `5` | `3` | `3` |
| `l10n_am_tax` | `custom` | `-` | `Accounting/Localizations` | `0` | `0` | `3` |
| `l10n_am_einvoice` | `custom` | `-` | `Accounting/Localizations` | `0` | `0` | `4` |
| `l10n_am_external_finance` | `custom` | `-` | `Accounting/Localizations` | `0` | `0` | `15` |
| `l10n_am_ai` | `custom` | `-` | `Accounting/Localizations` | `0` | `0` | `8` |

## Safety

- Filesystem-only reference catalog.
- Does not mutate upstream or custom add-ons.
- Does not load charts, create accounts, create taxes, post journals, call services, or call AI models.
