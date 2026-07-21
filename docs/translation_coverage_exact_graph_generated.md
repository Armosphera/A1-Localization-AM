# A1 Armenian Exact Installed-Graph Translation Report

## Release conclusion

The locked installed graph contains 129 modules and 32025 exact source identities. All 32025 have structurally valid Armenian candidates (100.0%).

Production readiness is **PASS**: 0 candidate(s) still require the configured human review decision. Structural coverage is not linguistic approval.

| Origin | Modules |
|---|---:|
| A1 | 20 |
| OCA | 14 |
| Odoo Community | 95 |

## Review provenance

| Review state | Entries | Production-approved |
|---|---:|---|
| owner_reviewed_reference | 32025 | yes |

## Tracked runtime evidence

| Check | Result |
|---|---:|
| Python code translations | 3585 exact lookups |
| JavaScript translations | 8861 exact lookups |
| Post-import round-trip identities | 32025 |
| Odoo source-equal normalizations | 1286 |
| Odoo inherited-field ownership normalizations | 30 |
| Runtime result | PASS_EXACT_GRAPH_RUNTIME |

## Module coverage

| Module | Origin | Terms | Translated | Coverage |
|---|---|---:|---:|---:|
| a1_armsoft_import | a1 | 105 | 105 | 100.0% |
| a1_base_branding | a1 | 0 | 0 | 100.0% |
| a1_finance_reporting_readonly | a1 | 30 | 30 | 100.0% |
| a1_hy_translation_pack | a1 | 0 | 0 | 100.0% |
| a1_l10n_am | a1 | 0 | 0 | 100.0% |
| a1_l10n_am_coa_reference | a1 | 81 | 81 | 100.0% |
| a1_legacy_bridge | a1 | 61 | 61 | 100.0% |
| a1_security_lockdown | a1 | 12 | 12 | 100.0% |
| a1_suite_accounting_lockdown | a1 | 28 | 28 | 100.0% |
| a1_suite_approvals | a1 | 237 | 237 | 100.0% |
| a1_suite_armsoft_trace | a1 | 123 | 123 | 100.0% |
| a1_suite_budgeting | a1 | 184 | 184 | 100.0% |
| a1_suite_configuration | a1 | 153 | 153 | 100.0% |
| a1_suite_documents_sign | a1 | 221 | 221 | 100.0% |
| a1_suite_dynamic_cashflow | a1 | 484 | 484 | 100.0% |
| a1_suite_pack_core_operations | a1 | 0 | 0 | 100.0% |
| a1_suite_pack_manufacturing | a1 | 0 | 0 | 100.0% |
| a1_suite_pack_project_service | a1 | 0 | 0 | 100.0% |
| a1_suite_pack_sales_procurement_warehouse | a1 | 0 | 0 | 100.0% |
| a1_suite_stock_account_lockdown | a1 | 15 | 15 | 100.0% |
| account | odoo | 2923 | 2923 | 100.0% |
| account_add_gln | odoo | 2 | 2 | 100.0% |
| account_edi_ubl_cii | odoo | 313 | 313 | 100.0% |
| account_payment | odoo | 120 | 120 | 100.0% |
| analytic | odoo | 131 | 131 | 100.0% |
| api_doc | odoo | 34 | 34 | 100.0% |
| auth_passkey | odoo | 35 | 35 | 100.0% |
| auth_passkey_portal | odoo | 11 | 11 | 100.0% |
| auth_session_timeout | oca | 0 | 0 | 100.0% |
| auth_signup | odoo | 82 | 82 | 100.0% |
| auth_totp | odoo | 60 | 60 | 100.0% |
| auth_totp_mail | odoo | 40 | 40 | 100.0% |
| auth_totp_portal | odoo | 13 | 13 | 100.0% |
| barcodes | odoo | 54 | 54 | 100.0% |
| barcodes_gs1_nomenclature | odoo | 34 | 34 | 100.0% |
| base | odoo | 4780 | 4780 | 100.0% |
| base_address_extended | odoo | 25 | 25 | 100.0% |
| base_exception | oca | 51 | 51 | 100.0% |
| base_geolocalize | odoo | 34 | 34 | 100.0% |
| base_import | odoo | 150 | 150 | 100.0% |
| base_import_module | odoo | 49 | 49 | 100.0% |
| base_install_request | odoo | 29 | 29 | 100.0% |
| base_location | oca | 31 | 31 | 100.0% |
| base_setup | odoo | 101 | 101 | 100.0% |
| base_sparse_field | odoo | 22 | 22 | 100.0% |
| base_territory | oca | 27 | 27 | 100.0% |
| base_tier_validation | oca | 143 | 143 | 100.0% |
| bus | odoo | 16 | 16 | 100.0% |
| contacts | odoo | 12 | 12 | 100.0% |
| digest | odoo | 93 | 93 | 100.0% |
| fieldservice | oca | 620 | 620 | 100.0% |
| google_gmail | odoo | 37 | 37 | 100.0% |
| helpdesk_mgmt | oca | 285 | 285 | 100.0% |
| hr | odoo | 682 | 682 | 100.0% |
| hr_homeworking | odoo | 53 | 53 | 100.0% |
| hr_hourly_cost | odoo | 1 | 1 | 100.0% |
| hr_maintenance | odoo | 16 | 16 | 100.0% |
| hr_org_chart | odoo | 25 | 25 | 100.0% |
| hr_skills | odoo | 207 | 207 | 100.0% |
| hr_timesheet | odoo | 215 | 215 | 100.0% |
| html_editor | odoo | 385 | 385 | 100.0% |
| http_routing | odoo | 21 | 21 | 100.0% |
| iap | odoo | 40 | 40 | 100.0% |
| iap_mail | odoo | 38 | 38 | 100.0% |
| mail | odoo | 2067 | 2067 | 100.0% |
| mail_bot | odoo | 44 | 44 | 100.0% |
| mail_bot_hr | odoo | 0 | 0 | 100.0% |
| maintenance | odoo | 264 | 264 | 100.0% |
| microsoft_outlook | odoo | 41 | 41 | 100.0% |
| mrp | odoo | 1045 | 1045 | 100.0% |
| mrp_bom_tracking | oca | 25 | 25 | 100.0% |
| mrp_repair | odoo | 6 | 6 | 100.0% |
| mrp_warehouse_calendar | oca | 0 | 0 | 100.0% |
| onboarding | odoo | 71 | 71 | 100.0% |
| partner_autocomplete | odoo | 16 | 16 | 100.0% |
| payment | odoo | 586 | 586 | 100.0% |
| phone_validation | odoo | 60 | 60 | 100.0% |
| portal | odoo | 222 | 222 | 100.0% |
| portal_rating | odoo | 29 | 29 | 100.0% |
| privacy_lookup | odoo | 51 | 51 | 100.0% |
| product | odoo | 584 | 584 | 100.0% |
| project | odoo | 822 | 822 | 100.0% |
| project_hr_skills | odoo | 4 | 4 | 100.0% |
| project_mrp | odoo | 6 | 6 | 100.0% |
| project_sms | odoo | 8 | 8 | 100.0% |
| project_stock | odoo | 6 | 6 | 100.0% |
| project_todo | odoo | 96 | 96 | 100.0% |
| purchase | odoo | 568 | 568 | 100.0% |
| purchase_mrp | odoo | 16 | 16 | 100.0% |
| purchase_repair | odoo | 5 | 5 | 100.0% |
| purchase_security | oca | 22 | 22 | 100.0% |
| purchase_stock | odoo | 184 | 184 | 100.0% |
| queue_job | oca | 158 | 158 | 100.0% |
| rating | odoo | 96 | 96 | 100.0% |
| repair | odoo | 249 | 249 | 100.0% |
| report_xlsx | oca | 7 | 7 | 100.0% |
| resource | odoo | 168 | 168 | 100.0% |
| resource_mail | odoo | 18 | 18 | 100.0% |
| rpc | odoo | 0 | 0 | 100.0% |
| sale | odoo | 831 | 831 | 100.0% |
| sale_management | odoo | 79 | 79 | 100.0% |
| sale_mrp | odoo | 19 | 19 | 100.0% |
| sale_pdf_quote_builder | odoo | 113 | 113 | 100.0% |
| sale_purchase | odoo | 28 | 28 | 100.0% |
| sale_purchase_stock | odoo | 4 | 4 | 100.0% |
| sale_sms | odoo | 0 | 0 | 100.0% |
| sale_stock | odoo | 128 | 128 | 100.0% |
| sales_team | odoo | 117 | 117 | 100.0% |
| sms | odoo | 229 | 229 | 100.0% |
| snailmail | odoo | 97 | 97 | 100.0% |
| snailmail_account | odoo | 12 | 12 | 100.0% |
| spreadsheet | odoo | 2153 | 2153 | 100.0% |
| spreadsheet_account | odoo | 47 | 47 | 100.0% |
| spreadsheet_dashboard | odoo | 64 | 64 | 100.0% |
| spreadsheet_dashboard_account | odoo | 37 | 37 | 100.0% |
| spreadsheet_dashboard_hr_timesheet | odoo | 26 | 26 | 100.0% |
| spreadsheet_dashboard_sale | odoo | 66 | 66 | 100.0% |
| stock | odoo | 1783 | 1783 | 100.0% |
| stock_account | odoo | 175 | 175 | 100.0% |
| stock_maintenance | odoo | 10 | 10 | 100.0% |
| stock_sms | odoo | 19 | 19 | 100.0% |
| stock_warehouse_calendar | oca | 5 | 5 | 100.0% |
| uom | odoo | 63 | 63 | 100.0% |
| utm | odoo | 103 | 103 | 100.0% |
| web | odoo | 4371 | 4371 | 100.0% |
| web_hierarchy | odoo | 17 | 17 | 100.0% |
| web_responsive | oca | 28 | 28 | 100.0% |
| web_tour | odoo | 56 | 56 | 100.0% |
| web_unsplash | odoo | 27 | 27 | 100.0% |

## Delivery rule

The release image installs each exact POT and `hy.po` into the module that owns the source term. Odoo and OCA working trees remain untouched. A production image build fails while `production_ready` is false; the review-pending override is limited to an explicitly approved disposable development/UAT build.
