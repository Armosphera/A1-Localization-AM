# Odoo Armenia Addable Module Decision Matrix

Generated: `2026-07-05T12:50:17.275216+00:00`
Schema: `odoo_armenia_addable_module_decision_matrix.v1`
Status: `pass`
Source module catalog generated: `2026-07-05T12:22:40.647245+00:00`

## Summary

- Upstream modules classified: `650`
- Installable upstream modules: `648`
- Application modules: `34`
- Localization modules: `221`
- Accounting localizations: `207`
- Armenia custom modules mapped: `9` / `9`
- Decision buckets: `12`
- Review-required upstream modules: `98`
- Upstream-only optional modules: `244`

## Decision Buckets

| Decision | Modules | Meaning |
| --- | ---: | --- |
| `armenia_integrated_anchor` | 12 | Upstream module is a direct anchor for implemented Armenia add-ons; keep upstream separate and layer l10n_am modules. |
| `reference_localization_pattern` | 6 | Foreign localization used as reference evidence only; do not install as Armenia localization. |
| `foreign_localization_do_not_install_for_armenia` | 215 | Other country localization; cataloged for research/updateability, not used for Armenia chart/tax replacement. |
| `payment_provider_review_before_use` | 22 | Payment-provider module; enable only after provider, bank, tax, and security review. |
| `statutory_edi_review_before_use` | 6 | EDI/statutory integration surface; enable only after Armenia legal/API/schema review. |
| `pos_fiscalization_review_before_use` | 37 | POS/receipt surface; enable only after fiscalization and receipt obligations are reviewed. |
| `statutory_hr_payroll_review_before_use` | 1 | Payroll/statutory HR surface; outside current implementation and requires Armenian HR/payroll review. |
| `accounting_module_review_with_armenia_chart` | 20 | Accounting-related upstream module; usable only with Armenia chart/tax/external-finance compatibility review. |
| `standard_upstream_app_optional` | 22 | Regular upstream application; can remain upstream-only unless Armenia-specific requirements emerge. |
| `standard_upstream_support_module_optional` | 222 | Regular upstream support module; can remain upstream-only unless Armenia-specific requirements emerge. |
| `technical_or_test_module` | 85 | Hidden, technical, or test surface; cataloged for completeness, not a user-facing Armenia add-on target. |
| `not_installable_upstream` | 2 | Manifest is not installable in the scanned upstream catalog. |

## High-Risk Families

| Family | Modules | Review Required | Sample Modules |
| --- | ---: | ---: | --- |
| `accounting_and_tax` | 32 | 32 | `account`, `account_add_gln`, `account_check_printing`, `account_debit_note`, `account_fleet`, `account_payment`, `account_peppol`, `account_peppol_advanced_fields` |
| `foreign_localizations` | 221 | 0 | `l10n_account_edi_ubl_cii_tests`, `l10n_account_withholding_tax`, `l10n_account_withholding_tax_pos`, `l10n_ae`, `l10n_ae_pos`, `l10n_anz_ubl_pint`, `l10n_ar`, `l10n_ar_pos` |
| `edi_and_taxservice` | 6 | 6 | `account_edi`, `account_edi_proxy_client`, `account_edi_ubl_cii`, `pos_edi_ubl`, `purchase_edi_ubl_bis3`, `sale_edi_ubl` |
| `payment_providers` | 22 | 22 | `payment_adyen`, `payment_aps`, `payment_asiapay`, `payment_authorize`, `payment_buckaroo`, `payment_custom`, `payment_demo`, `payment_dpo` |
| `pos_fiscalization` | 37 | 37 | `pos_adyen`, `pos_cashdro`, `pos_cashmatic`, `pos_discount`, `pos_dpopay`, `pos_glory_cash`, `pos_hr`, `pos_hr_restaurant` |
| `hr_payroll` | 1 | 1 | `hr_work_entry_holidays` |

## Domain Decisions

| Domain | Modules | Installable | Apps | Review Required | Main Decisions | Sample Modules |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| Localizations | 221 | 221 | 0 | 0 | `foreign_localization_do_not_install_for_armenia`: 215, `reference_localization_pattern`: 6 | `l10n_account_edi_ubl_cii_tests`, `l10n_account_withholding_tax`, `l10n_account_withholding_tax_pos`, `l10n_ae`, `l10n_ae_pos`, `l10n_anz_ubl_pint`, `l10n_ar`, `l10n_ar_pos` |
| Technical | 99 | 97 | 0 | 1 | `armenia_integrated_anchor`: 1, `not_installable_upstream`: 2, `standard_upstream_support_module_optional`: 11, `technical_or_test_module`: 85 | `api_doc`, `attachment_indexation`, `auth_ldap`, `auth_oauth`, `auth_passkey`, `auth_passkey_portal`, `auth_password_policy`, `auth_password_policy_portal` |
| Sales | 49 | 49 | 3 | 2 | `armenia_integrated_anchor`: 1, `standard_upstream_app_optional`: 2, `standard_upstream_support_module_optional`: 45, `statutory_edi_review_before_use`: 1 | `base_address_extended`, `base_automation`, `base_geolocalize`, `contacts`, `crm`, `crm_iap_enrich`, `crm_iap_mine`, `crm_livechat` |
| Website | 45 | 45 | 5 | 2 | `armenia_integrated_anchor`: 2, `standard_upstream_app_optional`: 3, `standard_upstream_support_module_optional`: 40 | `im_livechat`, `theme_default`, `website`, `website_blog`, `website_cf_turnstile`, `website_crm`, `website_crm_livechat`, `website_crm_partner_assign` |
| Point of Sale | 39 | 39 | 2 | 39 | `armenia_integrated_anchor`: 1, `pos_fiscalization_review_before_use`: 37, `statutory_edi_review_before_use`: 1 | `point_of_sale`, `pos_adyen`, `pos_cashdro`, `pos_cashmatic`, `pos_discount`, `pos_dpopay`, `pos_edi_ubl`, `pos_glory_cash` |
| Marketing | 38 | 38 | 5 | 0 | `standard_upstream_app_optional`: 5, `standard_upstream_support_module_optional`: 33 | `digest`, `event`, `event_booth`, `event_booth_sale`, `event_crm`, `event_crm_sale`, `event_product`, `event_sale` |
| Supply Chain | 35 | 35 | 5 | 4 | `armenia_integrated_anchor`: 3, `standard_upstream_app_optional`: 2, `standard_upstream_support_module_optional`: 29, `statutory_edi_review_before_use`: 1 | `barcodes`, `barcodes_gs1_nomenclature`, `delivery_stock_picking_batch`, `maintenance`, `mrp`, `mrp_account`, `mrp_landed_costs`, `mrp_product_expiry` |
| Human Resources | 29 | 29 | 8 | 2 | `armenia_integrated_anchor`: 1, `standard_upstream_app_optional`: 7, `standard_upstream_support_module_optional`: 20, `statutory_hr_payroll_review_before_use`: 1 | `fleet`, `gamification`, `hr`, `hr_attendance`, `hr_calendar`, `hr_expense`, `hr_fleet`, `hr_gamification` |
| Payments | 24 | 24 | 0 | 24 | `accounting_module_review_with_armenia_chart`: 2, `payment_provider_review_before_use`: 22 | `account_qr_code_emv`, `account_qr_code_sepa`, `payment_adyen`, `payment_aps`, `payment_asiapay`, `payment_authorize`, `payment_buckaroo`, `payment_custom` |
| Productivity | 24 | 24 | 4 | 1 | `armenia_integrated_anchor`: 1, `standard_upstream_app_optional`: 3, `standard_upstream_support_module_optional`: 20 | `board`, `calendar`, `calendar_sms`, `data_recycle`, `google_calendar`, `mail`, `mail_bot`, `mail_bot_hr` |
| Accounting | 22 | 22 | 1 | 22 | `accounting_module_review_with_armenia_chart`: 18, `armenia_integrated_anchor`: 1, `statutory_edi_review_before_use`: 3 | `account`, `account_add_gln`, `account_check_printing`, `account_debit_note`, `account_edi`, `account_edi_proxy_client`, `account_edi_ubl_cii`, `account_fleet` |
| Services | 17 | 17 | 1 | 1 | `armenia_integrated_anchor`: 1, `standard_upstream_support_module_optional`: 16 | `hr_hourly_cost`, `hr_timesheet`, `portal_rating`, `project`, `project_hr_expense`, `project_hr_skills`, `project_mail_plugin`, `project_mrp` |
| Uncategorized | 5 | 5 | 0 | 0 | `standard_upstream_support_module_optional`: 5 | `html_builder`, `mail_group`, `pos_online_payment`, `stock_fleet`, `website_mail_group` |
| Shipping Connectors | 2 | 2 | 0 | 0 | `standard_upstream_support_module_optional`: 2 | `delivery_mondialrelay`, `stock_delivery` |
| Send sms to customer for order confirmation | 1 | 1 | 0 | 0 | `standard_upstream_support_module_optional`: 1 | `pos_sms` |

## Armenia Custom Area Decisions

| Custom Module | Present | Area | Upstream Anchors | Decision |
| --- | --- | --- | --- | --- |
| `l10n_am` | `true` | `accounting_localization` | `account` | Implemented as separate Armenia localization module with numbered chart template and accountant approval gate. |
| `l10n_am_tax` | `true` | `tax_reporting` | `account` | Implemented as separate audit-only tax/reporting module; CPA gate blocks production use. |
| `l10n_am_einvoice` | `true` | `einvoice_and_taxservice_connector` | `account` | Implemented as local XML/operator/MCP-planning module; submission and TaxService calls stay blocked. |
| `l10n_am_external_finance` | `true` | `external_finance_source_of_record` | `account`, `base_import` | Implemented as non-posting TB/GL import and analysis lane for external accounting systems. |
| `l10n_am_bank_import` | `true` | `bank_import` | `account` | Implemented as bank-import profile layer that feeds review evidence without posting journals. |
| `l10n_am_ai` | `true` | `community_rag_copilot` | `mail` | Implemented as governed Community RAG/copilot path; crawling/indexing/model calls remain owner/legal gated. |
| `l10n_am_oc` | `true` | `operator_control` | `mail` | Implemented as owner/operator evidence workflow layer with no approval or external-write authority. |
| `l10n_am_release` | `true` | `release_updateability` | `base` | Implemented as release/updateability evidence layer; upstream Odoo remains separately updateable. |
| `l10n_am_demo` | `true` | `demo_cross_module_proof` | `base` | Implemented as cross-module demo/proof surface with no production certification effect. |

## Critical Upstream Anchors

| Module | Domain | Decision | Armenia Add-ons | Recommended Action |
| --- | --- | --- | --- | --- |
| `account` | Accounting | `armenia_integrated_anchor` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | Keep upstream account intact; load Armenia chart/tax/e-invoice/external-finance behavior from separate l10n_am add-ons. |
| `base_import` | Technical | `armenia_integrated_anchor` | `l10n_am_external_finance` | Use as import infrastructure only; imported TB/GL data remains non-posting review evidence until owner gates clear. |
| `hr` | Human Resources | `armenia_integrated_anchor` | - | Keep upstream for now; Armenian payroll/statutory HR is outside the implemented slice. |
| `mail` | Productivity | `armenia_integrated_anchor` | `l10n_am_ai`, `l10n_am_oc` | Use chatter/activity surfaces for governed copilot and operator evidence workflows. |
| `mrp` | Supply Chain | `armenia_integrated_anchor` | - | Keep upstream for now; manufacturing statutory/accounting impacts are future review scope. |
| `point_of_sale` | Point of Sale | `armenia_integrated_anchor` | - | Catalog as upstream app; Armenia fiscalization/receipt obligations require a future statutory review before localized rollout. |
| `project` | Services | `armenia_integrated_anchor` | - | Keep upstream for now; Armenia hooks currently route through finance, tax, AI, and operator modules. |
| `purchase` | Supply Chain | `armenia_integrated_anchor` | - | Keep upstream for now; Armenia-specific hooks flow through accounting, tax, external-finance, and e-invoice surfaces. |
| `sale_management` | Sales | `armenia_integrated_anchor` | - | Keep upstream for now; Armenia-specific hooks flow through accounting, tax, external-finance, and e-invoice surfaces. |
| `stock` | Supply Chain | `armenia_integrated_anchor` | - | Keep upstream for now; later inventory/accounting reconciliation review can be layered without forking upstream. |
| `website` | Website | `armenia_integrated_anchor` | - | Keep upstream for now; no Armenia-specific website module is implemented in the current slice. |
| `website_sale` | Website | `armenia_integrated_anchor` | - | Keep upstream for now; e-commerce tax/e-invoice localization remains future review scope. |

## Full Upstream Module Decision Matrix

| Module | Domain | Category | App | Installable | Decision | Armenia Add-ons | Review |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `account` | Accounting | Accounting/Accounting | `true` | `true` | `armenia_integrated_anchor` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `account_add_gln` | Accounting | Accounting/Accounting | `false` | `true` | `accounting_module_review_with_armenia_chart` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `account_check_printing` | Accounting | Accounting/Accounting | `false` | `true` | `accounting_module_review_with_armenia_chart` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `account_debit_note` | Accounting | Accounting/Accounting | `false` | `true` | `accounting_module_review_with_armenia_chart` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `account_edi` | Accounting | Accounting/Accounting | `false` | `true` | `statutory_edi_review_before_use` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `account_edi_proxy_client` | Accounting | Accounting/Accounting | `false` | `true` | `statutory_edi_review_before_use` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `account_edi_ubl_cii` | Accounting | Accounting/Accounting | `false` | `true` | `statutory_edi_review_before_use` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `account_fleet` | Accounting | Accounting/Accounting | `false` | `true` | `accounting_module_review_with_armenia_chart` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `account_payment` | Accounting | Accounting/Accounting | `false` | `true` | `accounting_module_review_with_armenia_chart` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `account_peppol` | Accounting | Accounting/Accounting | `false` | `true` | `accounting_module_review_with_armenia_chart` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `account_peppol_advanced_fields` | Accounting | Accounting/Accounting | `false` | `true` | `accounting_module_review_with_armenia_chart` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `account_peppol_response` | Accounting | Accounting/Accounting | `false` | `true` | `accounting_module_review_with_armenia_chart` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `account_qr_code_emv` | Payments | Accounting/Payment | `false` | `true` | `accounting_module_review_with_armenia_chart` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `account_qr_code_sepa` | Payments | Accounting/Payment | `false` | `true` | `accounting_module_review_with_armenia_chart` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `account_tax_python` | Accounting | Accounting/Accounting | `false` | `true` | `accounting_module_review_with_armenia_chart` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `account_test` | Accounting | Accounting/Accounting | `false` | `true` | `accounting_module_review_with_armenia_chart` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `account_update_tax_tags` | Accounting | Accounting/Accounting | `false` | `true` | `accounting_module_review_with_armenia_chart` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `analytic` | Accounting | Accounting/Accounting | `false` | `true` | `accounting_module_review_with_armenia_chart` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `api_doc` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `attachment_indexation` | Technical | Hidden/Tools | `false` | `true` | `technical_or_test_module` | - | `false` |
| `auth_ldap` | Technical | Hidden/Tools | `false` | `true` | `technical_or_test_module` | - | `false` |
| `auth_oauth` | Technical | Hidden/Tools | `false` | `true` | `technical_or_test_module` | - | `false` |
| `auth_passkey` | Technical | Hidden/Tools | `false` | `true` | `technical_or_test_module` | - | `false` |
| `auth_passkey_portal` | Technical | Hidden/Tools | `false` | `true` | `technical_or_test_module` | - | `false` |
| `auth_password_policy` | Technical | Hidden/Tools | `false` | `true` | `technical_or_test_module` | - | `false` |
| `auth_password_policy_portal` | Technical | Tools | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `auth_password_policy_signup` | Technical | Hidden/Tools | `false` | `true` | `technical_or_test_module` | - | `false` |
| `auth_signup` | Technical | Hidden/Tools | `false` | `true` | `technical_or_test_module` | - | `false` |
| `auth_timeout` | Technical | Hidden/Tools | `false` | `true` | `technical_or_test_module` | - | `false` |
| `auth_totp` | Technical | Extra Tools | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `auth_totp_mail` | Technical | Extra Tools | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `auth_totp_portal` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `barcodes` | Supply Chain | Supply Chain/Inventory | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `barcodes_gs1_nomenclature` | Supply Chain | Supply Chain/Inventory | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `base` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | `l10n_am_demo`, `l10n_am_release` | `false` |
| `base_address_extended` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `base_automation` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `base_geolocalize` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `base_iban` | Accounting | Accounting/Accounting | `false` | `true` | `accounting_module_review_with_armenia_chart` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `base_import` | Technical | Hidden/Tools | `false` | `true` | `armenia_integrated_anchor` | `l10n_am_external_finance` | `true` |
| `base_import_module` | Technical | Hidden/Tools | `false` | `true` | `technical_or_test_module` | `l10n_am_external_finance` | `false` |
| `base_install_request` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `base_setup` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `base_sparse_field` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `base_vat` | Accounting | Accounting/Accounting | `false` | `true` | `accounting_module_review_with_armenia_chart` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `board` | Productivity | Productivity | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `bus` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `calendar` | Productivity | Productivity/Calendar | `true` | `true` | `standard_upstream_app_optional` | - | `false` |
| `calendar_sms` | Productivity | Productivity/Calendar | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `certificate` | Technical | Hidden/Tools | `false` | `true` | `technical_or_test_module` | - | `false` |
| `cloud_storage` | Technical | Technical Settings | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `cloud_storage_azure` | Technical | Technical Settings | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `cloud_storage_google` | Technical | Technical Settings | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `cloud_storage_migration` | Technical | Technical Settings | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `contacts` | Sales | Sales/CRM | `true` | `true` | `standard_upstream_app_optional` | - | `false` |
| `crm` | Sales | Sales/CRM | `true` | `true` | `standard_upstream_app_optional` | - | `false` |
| `crm_iap_enrich` | Sales | Sales/CRM | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `crm_iap_mine` | Sales | Sales/CRM | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `crm_livechat` | Sales | Sales/CRM | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `crm_mail_plugin` | Sales | Sales/CRM | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `crm_sms` | Sales | Sales/CRM | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `data_recycle` | Productivity | Productivity/Data Cleaning | `true` | `true` | `standard_upstream_app_optional` | - | `false` |
| `delivery` | Sales | Sales/Delivery | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `delivery_mondialrelay` | Shipping Connectors | Shipping Connectors | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `delivery_stock_picking_batch` | Supply Chain | Supply Chain/Inventory | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `digest` | Marketing | Marketing | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `event` | Marketing | Marketing/Events | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `event_booth` | Marketing | Marketing/Events | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `event_booth_sale` | Marketing | Marketing/Events | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `event_crm` | Marketing | Marketing/Events | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `event_crm_sale` | Marketing | Marketing/Events | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `event_product` | Marketing | Marketing/Events | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `event_sale` | Marketing | Marketing/Events | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `event_sms` | Marketing | Marketing/Events | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `fleet` | Human Resources | Human Resources/Fleet | `true` | `true` | `standard_upstream_app_optional` | - | `false` |
| `gamification` | Human Resources | Human Resources | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `gamification_sale_crm` | Sales | Sales/CRM | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `google_account` | Technical | Hidden/Tools | `false` | `true` | `technical_or_test_module` | - | `false` |
| `google_address_autocomplete` | Technical | Hidden/Tools | `false` | `true` | `technical_or_test_module` | - | `false` |
| `google_calendar` | Productivity | Productivity | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `google_gmail` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `google_recaptcha` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `hr` | Human Resources | Human Resources/Employees | `true` | `true` | `armenia_integrated_anchor` | - | `true` |
| `hr_attendance` | Human Resources | Human Resources/Attendances | `true` | `true` | `standard_upstream_app_optional` | - | `false` |
| `hr_calendar` | Human Resources | Human Resources/Employees | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `hr_expense` | Human Resources | Human Resources/Expenses | `true` | `true` | `standard_upstream_app_optional` | - | `false` |
| `hr_fleet` | Human Resources | Human Resources | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `hr_gamification` | Human Resources | Human Resources | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `hr_holidays` | Human Resources | Human Resources/Time Off | `true` | `true` | `standard_upstream_app_optional` | - | `false` |
| `hr_holidays_attendance` | Human Resources | Human Resources | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `hr_holidays_homeworking` | Human Resources | Human Resources | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `hr_homeworking` | Human Resources | Human Resources/Remote Work | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `hr_homeworking_calendar` | Human Resources | Human Resources/Remote Work | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `hr_hourly_cost` | Services | Services/Employee Hourly Cost | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `hr_livechat` | Human Resources | Human Resources | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `hr_maintenance` | Human Resources | Human Resources | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `hr_org_chart` | Human Resources | Human Resources | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `hr_presence` | Human Resources | Human Resources | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `hr_recruitment` | Human Resources | Human Resources/Recruitment | `true` | `true` | `standard_upstream_app_optional` | - | `false` |
| `hr_recruitment_skills` | Human Resources | Human Resources/Recruitment | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `hr_recruitment_sms` | Human Resources | Human Resources/Recruitment | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `hr_recruitment_survey` | Human Resources | Human Resources | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `hr_skills` | Human Resources | Human Resources/Employees | `true` | `true` | `standard_upstream_app_optional` | - | `false` |
| `hr_skills_event` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `hr_skills_slides` | Human Resources | Human Resources/Employees | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `hr_skills_survey` | Human Resources | Human Resources/Employees | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `hr_timesheet` | Services | Services/Timesheets | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `hr_timesheet_attendance` | Human Resources | Human Resources/Attendances | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `hr_work_entry` | Human Resources | Human Resources/Employees | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `hr_work_entry_holidays` | Human Resources | Human Resources/Payroll | `false` | `true` | `statutory_hr_payroll_review_before_use` | - | `true` |
| `html_builder` | Uncategorized | Uncategorized | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `html_editor` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | `l10n_am_einvoice` | `false` |
| `http_routing` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `iap` | Technical | Hidden/Tools | `false` | `true` | `technical_or_test_module` | - | `false` |
| `iap_crm` | Technical | Hidden/Tools | `false` | `true` | `technical_or_test_module` | - | `false` |
| `iap_mail` | Technical | Hidden/Tools | `false` | `true` | `technical_or_test_module` | - | `false` |
| `im_livechat` | Website | Website/Live Chat | `true` | `true` | `standard_upstream_app_optional` | - | `false` |
| `iot_base` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `iot_box_image` | Technical | Hidden/Tools | `false` | `false` | `not_installable_upstream` | - | `false` |
| `iot_drivers` | Technical | Hidden | `false` | `false` | `not_installable_upstream` | - | `false` |
| `l10n_account_edi_ubl_cii_tests` | Localizations | Accounting/Accounting | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_account_withholding_tax` | Localizations | Accounting/Localizations | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_account_withholding_tax_pos` | Localizations | Accounting/Localizations | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ae` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ae_pos` | Localizations | Accounting/Localizations/Point of Sale | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_anz_ubl_pint` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ar` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ar_pos` | Localizations | Accounting/Localizations/Point of Sale | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ar_stock` | Localizations | Accounting/Localizations | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ar_website_sale` | Localizations | Accounting/Localizations/Website | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ar_withholding` | Localizations | Accounting/Localizations | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_at` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_au` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_bd` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_be` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_be_pos_restaurant` | Localizations | Sales/Point of Sale | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | - | `false` |
| `l10n_be_pos_sale` | Localizations | Sales/Point of Sale | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | - | `false` |
| `l10n_bf` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_bg` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_bg_ledger` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_bh` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_bj` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_bo` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_br` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_br_sales` | Localizations | Sales/Sales | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | - | `false` |
| `l10n_br_website_sale` | Localizations | Sales/Sales | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | - | `false` |
| `l10n_ca` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_cd` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_cf` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_cg` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ch` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ch_pos` | Localizations | Accounting/Localizations/Point of Sale | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ci` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_cl` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_cm` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_cn` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_cn_city` | Localizations | Accounting/Localizations | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_co` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_co_pos` | Localizations | Accounting/Localizations/Point of Sale | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_cr` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_cy` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_cz` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_de` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `reference_localization_pattern` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_din5008` | Localizations | Accounting/Localizations | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_din5008_expense` | Localizations | Accounting/Localizations | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_din5008_purchase` | Localizations | Accounting/Localizations | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_din5008_repair` | Localizations | Accounting/Localizations | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_din5008_sale` | Localizations | Accounting/Localizations | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_din5008_stock` | Localizations | Accounting/Localizations | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_dk` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_dk_fik` | Localizations | Accounting/Localizations | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_dk_nemhandel` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_dk_nemhandel_response` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_dk_oioubl` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_do` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_dz` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ec` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ec_sale` | Localizations | Accounting/Localizations/Sale | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ec_stock` | Localizations | Accounting/Localizations | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ee` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_eg` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_eg_edi_eta` | Localizations | account | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am_einvoice` | `false` |
| `l10n_es` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_es_edi_facturae` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_es_edi_sii` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_es_edi_tbai` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_es_edi_tbai_pos` | Localizations | Accounting/Localizations/Point of Sale | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_es_edi_verifactu` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_es_edi_verifactu_pos` | Localizations | Accounting/Localizations/Point of Sale | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_es_pos` | Localizations | Accounting/Localizations/Point of Sale | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_et` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_eu_oss` | Localizations | Accounting/Localizations | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_fi` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_fi_sale` | Localizations | Sales/Sales | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | - | `false` |
| `l10n_fr` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `reference_localization_pattern` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_fr_account` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_fr_facturx_chorus_pro` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_fr_hr_holidays` | Localizations | Human Resources/Time Off | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | - | `false` |
| `l10n_fr_hr_work_entry_holidays` | Localizations | - | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | - | `false` |
| `l10n_fr_pdp` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_fr_pdp_pos` | Localizations | Accounting/Localizations/Reporting | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_fr_pos_cert` | Localizations | Accounting/Localizations/Point of Sale | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ga` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_gcc_invoice` | Localizations | Accounting/Localizations | `false` | `true` | `reference_localization_pattern` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_gcc_invoice_stock_account` | Localizations | Accounting/Localizations | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_gcc_pos` | Localizations | Accounting/Localizations/Point of Sale | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_gn` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_gq` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_gr` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_gr_edi` | Localizations | Accounting/Localizations | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_gt` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_gw` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_hk` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_hn` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_hr` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_hr_edi` | Localizations | Accounting/Localizations/Reporting | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_hr_kuna` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_hu` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_hu_edi` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_hu_edi_receive` | Localizations | Accounting/Localizations | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_id` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_id_efaktur_coretax` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_id_pos` | Localizations | Accounting/Localizations/Point of Sale | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ie` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_il` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_in` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_in_edi` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_in_ewaybill` | Localizations | Accounting/Localizations | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_in_ewaybill_irn` | Localizations | Accounting/Localizations | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_in_ewaybill_stock` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_in_hr_holidays` | Localizations | Human Resources/Time Off | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | - | `false` |
| `l10n_in_pos` | Localizations | Accounting/Localizations/Point of Sale | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_in_purchase_stock` | Localizations | Accounting/Localizations/Purchase | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_in_sale` | Localizations | Accounting/Localizations/Sale | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_in_sale_stock` | Localizations | Accounting/Localizations/Sale | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_in_stock` | Localizations | Accounting/Localizations | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_iq` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_it` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_it_edi` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_it_edi_doi` | Localizations | Accounting/Localizations | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_it_edi_sale` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_it_stock_ddt` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_jo` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_jo_edi` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_jo_edi_pos` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_jp` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_jp_ubl_pint` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ke` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ke_edi_tremol` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_kh` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_km` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_kr` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_kw` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_kz` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_latam_base` | Localizations | Accounting/Localizations | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_latam_check` | Localizations | Accounting/Localizations | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_latam_invoice_document` | Localizations | Accounting/Localizations | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_lb_account` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_lk` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_lt` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_lu` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_lv` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ma` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_mc` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ml` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_mn` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_mr` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_mt` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_mt_pos` | Localizations | Accounting/Localizations/Point of Sale | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_mu_account` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_mx` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_my` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_my_edi` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_my_edi_pos` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_my_ubl_pint` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_mz` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ne` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ng` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_nl` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_no` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_nz` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_om` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_pa` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_pe` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_pe_pos` | Localizations | Accounting/Localizations/Point of Sale | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ph` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_pk` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_pl` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_pl_bank_verification` | Localizations | - | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am_bank_import` | `false` |
| `l10n_pl_edi` | Localizations | Accounting/Localizations | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_pt` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_qa` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ro` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ro_cpv_code` | Localizations | Hidden | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | - | `false` |
| `l10n_ro_edi` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ro_edi_stock` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ro_edi_stock_batch` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_rs` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_rs_edi` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_rw` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_sa` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `reference_localization_pattern` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_sa_edi` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `reference_localization_pattern` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_sa_edi_pos` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_sa_pos` | Localizations | Accounting/Localizations/Point of Sale | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_sa_withholding_tax` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `reference_localization_pattern` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_se` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_sg` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_sg_ubl_pint` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_si` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_sk` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_sn` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_syscohada` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_td` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_test_pos_qr_payment` | Localizations | Sales/Point of Sale | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | - | `false` |
| `l10n_tg` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_th` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_tn` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_tr` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_tr_nilvera` | Localizations | Accounting/Accounting | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_tr_nilvera_base_vat` | Localizations | Accounting/Accounting | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_tr_nilvera_edispatch` | Localizations | Accounting/Localizations | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_tr_nilvera_einvoice` | Localizations | Accounting/Accounting | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_tr_nilvera_einvoice_extended` | Localizations | Accounting/Accounting | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_tw` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_tw_edi_ecpay` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_tw_edi_ecpay_website_sale` | Localizations | Website Sale/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am_einvoice` | `false` |
| `l10n_tz_account` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ua` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ug` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_uk` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_us` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_us_account` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_uy` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_uy_pos` | Localizations | Accounting/Localizations/Point of Sale | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_uz` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_ve` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_vn` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_vn_edi_viettel` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_vn_edi_viettel_pos` | Localizations | Accounting/Localizations/EDI | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_za` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `l10n_zm_account` | Localizations | Accounting/Localizations/Account Charts | `false` | `true` | `foreign_localization_do_not_install_for_armenia` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `false` |
| `link_tracker` | Marketing | Marketing | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `loyalty` | Sales | Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `lunch` | Human Resources | Human Resources/Lunch | `true` | `true` | `standard_upstream_app_optional` | - | `false` |
| `mail` | Productivity | Productivity/Discuss | `true` | `true` | `armenia_integrated_anchor` | `l10n_am_ai`, `l10n_am_oc` | `true` |
| `mail_bot` | Productivity | Productivity/Discuss | `false` | `true` | `standard_upstream_support_module_optional` | `l10n_am_ai`, `l10n_am_oc` | `false` |
| `mail_bot_hr` | Productivity | Productivity/Discuss | `false` | `true` | `standard_upstream_support_module_optional` | `l10n_am_ai`, `l10n_am_oc` | `false` |
| `mail_group` | Uncategorized | - | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `mail_plugin` | Sales | Sales/CRM | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `maintenance` | Supply Chain | Supply Chain/Maintenance | `true` | `true` | `standard_upstream_app_optional` | - | `false` |
| `marketing_card` | Marketing | Marketing/Marketing Card | `true` | `true` | `standard_upstream_app_optional` | - | `false` |
| `mass_mailing` | Marketing | Marketing/Email Marketing | `true` | `true` | `standard_upstream_app_optional` | - | `false` |
| `mass_mailing_crm` | Marketing | Marketing/Email Marketing | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `mass_mailing_crm_sms` | Marketing | Marketing/Email Marketing | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `mass_mailing_event` | Marketing | Marketing/Email Marketing | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `mass_mailing_event_sms` | Marketing | Marketing/Email Marketing | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `mass_mailing_event_track` | Marketing | Marketing/Email Marketing | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `mass_mailing_event_track_sms` | Marketing | Marketing/Email Marketing | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `mass_mailing_sale` | Marketing | Marketing/Email Marketing | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `mass_mailing_sale_sms` | Marketing | Marketing/Email Marketing | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `mass_mailing_slides` | Marketing | Marketing/Email Marketing | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `mass_mailing_sms` | Marketing | Marketing/Email Marketing | `true` | `true` | `standard_upstream_app_optional` | - | `false` |
| `mass_mailing_themes` | Marketing | Marketing/Email Marketing | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `microsoft_account` | Technical | Hidden/Tools | `false` | `true` | `technical_or_test_module` | - | `false` |
| `microsoft_calendar` | Productivity | Productivity | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `microsoft_outlook` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `mrp` | Supply Chain | Supply Chain/Manufacturing | `true` | `true` | `armenia_integrated_anchor` | - | `true` |
| `mrp_account` | Supply Chain | Supply Chain/Manufacturing | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `mrp_landed_costs` | Supply Chain | Supply Chain/Manufacturing | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `mrp_product_expiry` | Supply Chain | Supply Chain/Manufacturing | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `mrp_repair` | Supply Chain | Supply Chain/Inventory | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `mrp_subcontracting` | Supply Chain | Supply Chain/Manufacturing | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `mrp_subcontracting_account` | Supply Chain | Supply Chain/Manufacturing | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `mrp_subcontracting_dropshipping` | Supply Chain | Supply Chain/Purchase | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `mrp_subcontracting_landed_costs` | Supply Chain | Supply Chain/Manufacturing | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `mrp_subcontracting_purchase` | Supply Chain | Supply Chain/Purchase | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `mrp_subcontracting_repair` | Supply Chain | Supply Chain/Repair | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `onboarding` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `partner_autocomplete` | Technical | Hidden/Tools | `false` | `true` | `technical_or_test_module` | - | `false` |
| `partnership` | Sales | Sales/CRM | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `payment` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `payment_adyen` | Payments | Accounting/Payment Providers | `false` | `true` | `payment_provider_review_before_use` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `payment_aps` | Payments | Accounting/Payment Providers | `false` | `true` | `payment_provider_review_before_use` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `payment_asiapay` | Payments | Accounting/Payment Providers | `false` | `true` | `payment_provider_review_before_use` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `payment_authorize` | Payments | Accounting/Payment Providers | `false` | `true` | `payment_provider_review_before_use` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `payment_buckaroo` | Payments | Accounting/Payment Providers | `false` | `true` | `payment_provider_review_before_use` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `payment_custom` | Payments | Accounting/Payment Providers | `false` | `true` | `payment_provider_review_before_use` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `payment_demo` | Payments | Accounting/Accounting | `false` | `true` | `payment_provider_review_before_use` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `payment_dpo` | Payments | Accounting/Payment Providers | `false` | `true` | `payment_provider_review_before_use` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `payment_ecpay` | Payments | Accounting/Payment Providers | `false` | `true` | `payment_provider_review_before_use` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `payment_flutterwave` | Payments | Accounting/Payment Providers | `false` | `true` | `payment_provider_review_before_use` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `payment_iyzico` | Payments | Accounting/Payment Providers | `false` | `true` | `payment_provider_review_before_use` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `payment_mercado_pago` | Payments | Accounting/Payment Providers | `false` | `true` | `payment_provider_review_before_use` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `payment_mollie` | Payments | Accounting/Payment Providers | `false` | `true` | `payment_provider_review_before_use` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `payment_nuvei` | Payments | Accounting/Payment Providers | `false` | `true` | `payment_provider_review_before_use` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `payment_paymob` | Payments | Accounting/Payment Providers | `false` | `true` | `payment_provider_review_before_use` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `payment_paypal` | Payments | Accounting/Payment Providers | `false` | `true` | `payment_provider_review_before_use` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `payment_razorpay` | Payments | Accounting/Payment Providers | `false` | `true` | `payment_provider_review_before_use` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `payment_redsys` | Payments | Accounting/Payment Providers | `false` | `true` | `payment_provider_review_before_use` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `payment_stripe` | Payments | Accounting/Payment Providers | `false` | `true` | `payment_provider_review_before_use` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `payment_toss_payments` | Payments | Accounting/Payment Providers | `false` | `true` | `payment_provider_review_before_use` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `payment_worldline` | Payments | Accounting/Payment Providers | `false` | `true` | `payment_provider_review_before_use` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `payment_xendit` | Payments | Accounting/Payment Providers | `false` | `true` | `payment_provider_review_before_use` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `phone_validation` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `point_of_sale` | Point of Sale | Sales/Point of Sale | `true` | `true` | `armenia_integrated_anchor` | - | `true` |
| `portal` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `portal_rating` | Services | Services | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `pos_account_tax_python` | Accounting | Accounting/Accounting | `false` | `true` | `accounting_module_review_with_armenia_chart` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `pos_adyen` | Point of Sale | Sales/Point of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_cashdro` | Point of Sale | Sales/Point of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_cashmatic` | Point of Sale | Sales/Point of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_discount` | Point of Sale | Sales/Point of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_dpopay` | Point of Sale | Sales/Point of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_edi_ubl` | Point of Sale | Sales/Point of Sale | `false` | `true` | `statutory_edi_review_before_use` | `l10n_am_einvoice` | `true` |
| `pos_event` | Technical | Technical | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `pos_event_sale` | Technical | Technical | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `pos_glory_cash` | Point of Sale | Sales/Point of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_hr` | Point of Sale | Sales/Point of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_hr_restaurant` | Point of Sale | Sales/Point of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_imin` | Point of Sale | Sales/Point of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_loyalty` | Point of Sale | Sales/Point Of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_mercado_pago` | Point of Sale | Sales/Point of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_mollie` | Point of Sale | Sales/Point of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_mrp` | Point of Sale | Sales/Point of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_online_payment` | Uncategorized | - | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `pos_online_payment_self_order` | Point of Sale | Sales/Point of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_pine_labs` | Point of Sale | Sales/Point of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_qfpay` | Point of Sale | Sales/Point of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_razorpay` | Point of Sale | Sales/Point of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_repair` | Technical | Technical | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `pos_restaurant` | Point of Sale | Sales/Point of Sale | `true` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_restaurant_adyen` | Point of Sale | Point of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_restaurant_loyalty` | Point of Sale | Sales/Point of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_restaurant_stripe` | Point of Sale | Point of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_safaricom` | Point of Sale | Sales/Point of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_sale` | Point of Sale | Sales/Point of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_sale_loyalty` | Point of Sale | Sales/Point of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_sale_margin` | Point of Sale | Sales/Point of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_self_order` | Point of Sale | Sales/Point Of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_self_order_adyen` | Point of Sale | Sales/Point Of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_self_order_pine_labs` | Point of Sale | Sales/Point Of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_self_order_qfpay` | Point of Sale | Sales/Point Of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_self_order_razorpay` | Point of Sale | Sales/Point Of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_self_order_sale` | Point of Sale | Sales/Point Of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_self_order_stripe` | Point of Sale | Sales/Point Of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_self_order_viva_com` | Point of Sale | Sales/Point Of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_sms` | Send sms to customer for order confirmation | Send sms to customer for order confirmation | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `pos_stripe` | Point of Sale | Sales/Point of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `pos_viva_com` | Point of Sale | Sales/Point of Sale | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `privacy_lookup` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `product` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `product_email_template` | Accounting | Accounting/Accounting | `false` | `true` | `accounting_module_review_with_armenia_chart` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `product_expiry` | Supply Chain | Supply Chain/Inventory | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `product_margin` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `product_matrix` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `project` | Services | Services/Project | `true` | `true` | `armenia_integrated_anchor` | - | `true` |
| `project_account` | Accounting | Accounting/Accounting | `false` | `true` | `accounting_module_review_with_armenia_chart` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `project_hr_expense` | Services | Services/expenses | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `project_hr_skills` | Services | Services/Project | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `project_mail_plugin` | Services | Services/Project | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `project_mrp` | Services | Services/Project | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `project_mrp_account` | Services | Services/Project | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `project_mrp_sale` | Services | Services/Project | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `project_mrp_stock_landed_costs` | Supply Chain | Supply Chain/Manufacturing | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `project_purchase` | Services | Services/Project | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `project_purchase_stock` | Services | Services/Project | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `project_sale_expense` | Services | Services/Project | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `project_sms` | Services | Services/Project | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `project_stock` | Services | Services/Project | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `project_stock_account` | Services | Services/Project | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `project_stock_landed_costs` | Supply Chain | Supply Chain/Inventory | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `project_timesheet_holidays` | Human Resources | Human Resources | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `project_todo` | Productivity | Productivity/To-Do | `true` | `true` | `standard_upstream_app_optional` | - | `false` |
| `purchase` | Supply Chain | Supply Chain/Purchase | `true` | `true` | `armenia_integrated_anchor` | - | `true` |
| `purchase_edi_ubl_bis3` | Supply Chain | Supply Chain/Purchase | `false` | `true` | `statutory_edi_review_before_use` | `l10n_am_einvoice` | `true` |
| `purchase_mrp` | Supply Chain | Supply Chain/Purchase | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `purchase_product_matrix` | Supply Chain | Supply Chain/Purchase | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `purchase_repair` | Supply Chain | Supply Chain/Purchase | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `purchase_requisition` | Supply Chain | Supply Chain/Purchase | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `purchase_requisition_sale` | Supply Chain | Supply Chain/Purchase | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `purchase_requisition_stock` | Supply Chain | Supply Chain/Purchase | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `purchase_stock` | Supply Chain | Supply Chain/Purchase | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `rating` | Productivity | Productivity | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `repair` | Supply Chain | Supply Chain/Inventory | `true` | `true` | `standard_upstream_app_optional` | - | `false` |
| `resource` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `resource_mail` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `rpc` | Technical | Extra Tools | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sale` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sale_crm` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sale_edi_ubl` | Sales | Sales/Sales | `false` | `true` | `statutory_edi_review_before_use` | `l10n_am_einvoice` | `true` |
| `sale_expense` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sale_expense_margin` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sale_gelato` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sale_gelato_stock` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sale_loyalty` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sale_loyalty_delivery` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sale_management` | Sales | Sales/Sales | `true` | `true` | `armenia_integrated_anchor` | - | `true` |
| `sale_margin` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sale_mrp` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sale_mrp_margin` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sale_pdf_quote_builder` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sale_product_matrix` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sale_project` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sale_project_stock` | Sales | Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sale_project_stock_account` | Services | Services/Project | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sale_purchase` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sale_purchase_project` | Sales | Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sale_purchase_stock` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sale_service` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sale_sms` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sale_stock` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sale_stock_margin` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sale_stock_product_expiry` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sale_timesheet` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sale_timesheet_margin` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sales_team` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sms` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `sms_twilio` | Technical | Hidden/Tools | `false` | `true` | `technical_or_test_module` | - | `false` |
| `snailmail` | Technical | Hidden/Tools | `false` | `true` | `technical_or_test_module` | - | `false` |
| `snailmail_account` | Technical | Hidden/Tools | `false` | `true` | `technical_or_test_module` | - | `false` |
| `social_media` | Marketing | Marketing/Social Marketing | `false` | `true` | `standard_upstream_support_module_optional` | `l10n_am_einvoice` | `false` |
| `spreadsheet` | Productivity | Productivity/Dashboard | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `spreadsheet_account` | Accounting | Accounting | `false` | `true` | `accounting_module_review_with_armenia_chart` | `l10n_am`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_tax` | `true` |
| `spreadsheet_dashboard` | Productivity | Productivity/Dashboard | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `spreadsheet_dashboard_account` | Productivity | Productivity/Dashboard | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `spreadsheet_dashboard_event_sale` | Productivity | Productivity/Dashboard | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `spreadsheet_dashboard_hr_expense` | Productivity | Productivity/Dashboard | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `spreadsheet_dashboard_hr_timesheet` | Productivity | Productivity/Dashboard | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `spreadsheet_dashboard_im_livechat` | Productivity | Productivity/Dashboard | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `spreadsheet_dashboard_pos_hr` | Point of Sale | Productivity/Dashboard | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `spreadsheet_dashboard_pos_restaurant` | Point of Sale | Productivity/Dashboard | `false` | `true` | `pos_fiscalization_review_before_use` | - | `true` |
| `spreadsheet_dashboard_sale` | Productivity | Productivity/Dashboard | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `spreadsheet_dashboard_sale_timesheet` | Productivity | Productivity/Dashboard | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `spreadsheet_dashboard_stock_account` | Productivity | Productivity/Dashboard | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `spreadsheet_dashboard_website_sale` | Productivity | Productivity/Dashboard | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `spreadsheet_dashboard_website_sale_slides` | Productivity | Productivity/Dashboard | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `stock` | Supply Chain | Supply Chain/Inventory | `true` | `true` | `armenia_integrated_anchor` | - | `true` |
| `stock_account` | Supply Chain | Supply Chain/Inventory | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `stock_delivery` | Shipping Connectors | Shipping Connectors | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `stock_dropshipping` | Supply Chain | Supply Chain/Inventory | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `stock_fleet` | Uncategorized | - | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `stock_landed_costs` | Supply Chain | Supply Chain/Inventory | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `stock_maintenance` | Supply Chain | Supply Chain/Inventory | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `stock_picking_batch` | Supply Chain | Supply Chain/Inventory | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `stock_sms` | Supply Chain | Supply Chain/Inventory | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `survey` | Marketing | Marketing/Surveys | `true` | `true` | `standard_upstream_app_optional` | - | `false` |
| `survey_crm` | Marketing | Marketing/Surveys | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `test_access_rights` | Technical | Hidden/Tests | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_action_bindings` | Technical | Hidden/Tests | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_assetsbundle` | Technical | Hidden/Tests | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_auth_custom` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_base_automation` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_convert` | Technical | Hidden/Tests | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_converter` | Technical | Hidden/Tests | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_crm_full` | Technical | Hidden/Tests | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_data_module` | Technical | Hidden/Tests | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_data_module_install` | Technical | Hidden/Tests | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_discuss_full` | Productivity | Productivity/Discuss | `false` | `true` | `standard_upstream_support_module_optional` | `l10n_am_ai`, `l10n_am_oc` | `false` |
| `test_event_full` | Technical | Hidden/Tests | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_html_field_history` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_http` | Technical | Hidden/Tests | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_import_export` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | `l10n_am_external_finance` | `false` |
| `test_inherit` | Technical | Hidden/Tests | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_inherit_depends` | Technical | Hidden/Tests | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_inherits` | Technical | Hidden/Tests | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_inherits_depends` | Technical | Hidden/Tests | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_lint` | Technical | Hidden/Tests | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_mail` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_mail_full` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_mail_sms` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_main_flows` | Technical | Hidden/Tests | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_mass_mailing` | Marketing | Marketing/Email Marketing | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `test_mimetypes` | Technical | Hidden/Tests | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_orm` | Technical | Hidden/Tests | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_read_group` | Technical | Hidden/Tests | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_resource` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_rpc` | Technical | Hidden/Tests | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_sale_product_configurators` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_sale_purchase_edi_ubl` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | `l10n_am_einvoice` | `false` |
| `test_search_panel` | Technical | Hidden/Tests | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_spreadsheet` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_testing_utilities` | Technical | Hidden/Tests | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_translation_import` | Technical | Hidden/Tests | `false` | `true` | `technical_or_test_module` | `l10n_am_external_finance` | `false` |
| `test_uninstall` | Technical | Hidden/Tests | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_website` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_website_modules` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `test_website_slides_full` | Technical | Hidden/Tests | `false` | `true` | `technical_or_test_module` | - | `false` |
| `theme_default` | Website | Theme | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `transifex` | Technical | Hidden/Tools | `false` | `true` | `technical_or_test_module` | - | `false` |
| `uom` | Sales | Sales/Sales | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `utm` | Marketing | Marketing | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `web` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `web_hierarchy` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `web_tour` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `web_unsplash` | Technical | Hidden | `false` | `true` | `technical_or_test_module` | - | `false` |
| `website` | Website | Website/Website | `true` | `true` | `armenia_integrated_anchor` | - | `true` |
| `website_blog` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_cf_turnstile` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_crm` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_crm_iap_reveal` | Sales | Sales/CRM | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_crm_livechat` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_crm_partner_assign` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_crm_sms` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_customer` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_event` | Marketing | Marketing/Events | `true` | `true` | `standard_upstream_app_optional` | - | `false` |
| `website_event_booth` | Marketing | Marketing/Events | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_event_booth_exhibitor` | Marketing | Marketing/Events | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_event_booth_sale` | Marketing | Marketing/Events | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_event_booth_sale_exhibitor` | Marketing | Marketing/Events | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_event_crm` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_event_exhibitor` | Marketing | Marketing/Events | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_event_sale` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_event_track` | Marketing | Marketing | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_event_track_live` | Marketing | Marketing/Events | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_event_track_live_quiz` | Marketing | Marketing/Events | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_event_track_quiz` | Marketing | Marketing/Events | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_forum` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_google_map` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_hr_recruitment` | Website | Website/Website | `true` | `true` | `standard_upstream_app_optional` | - | `false` |
| `website_hr_recruitment_livechat` | Website | Website/Live Chat | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_links` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_livechat` | Website | Website/Live Chat | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_mail` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_mail_group` | Uncategorized | - | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_mass_mailing` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_mass_mailing_sms` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_partner` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_payment` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_profile` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_project` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_sale` | Website | Website/Website | `true` | `true` | `armenia_integrated_anchor` | - | `true` |
| `website_sale_autocomplete` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_sale_collect` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_sale_collect_wishlist` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_sale_comparison` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_sale_comparison_wishlist` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_sale_gelato` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_sale_loyalty` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_sale_mass_mailing` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_sale_mondialrelay` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_sale_mrp` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_sale_slides` | Website | Website/eLearning | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_sale_stock` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_sale_stock_wishlist` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_sale_wishlist` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_slides` | Website | Website/eLearning | `true` | `true` | `standard_upstream_app_optional` | - | `false` |
| `website_slides_forum` | Website | Website/eLearning | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_slides_survey` | Website | Website/eLearning | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_sms` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |
| `website_timesheet` | Website | Website/Website | `false` | `true` | `standard_upstream_support_module_optional` | - | `false` |

## Gates

| Gate | Status |
| --- | --- |
| `module_catalog_present` | `pass` |
| `module_catalog_gates_pass` | `pass` |
| `all_upstream_modules_classified` | `pass` |
| `installable_count_aligned` | `pass` |
| `application_count_aligned` | `pass` |
| `localization_count_aligned` | `pass` |
| `accounting_localization_count_aligned` | `pass` |
| `custom_area_rows_present` | `pass` |
| `required_decision_buckets_present` | `pass` |
| `critical_anchor_decisions_present` | `pass` |
| `high_risk_families_present` | `pass` |
| `armenia_chart_replacement_scope_preserved` | `pass` |
| `community_rag_and_external_finance_anchors_present` | `pass` |

## Safety

- Reads only the generated module catalog JSON.
- Does not install, upgrade, or query Odoo modules.
- Does not mutate the database, post journals, read source rows, crawl websites, access credentials, or call models.
