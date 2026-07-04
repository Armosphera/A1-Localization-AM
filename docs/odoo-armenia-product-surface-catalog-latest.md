# Odoo Armenia Product Surface Catalog

Generated: `2026-07-04T19:26:14.533187+00:00`
Schema: `odoo_armenia_product_surface_catalog.v1`
Status: `pass`
Source module catalog generated: `2026-07-04T19:25:29.853099+00:00`

## Summary

- Upstream modules scanned: `650`
- Installable upstream modules: `648`
- Application modules: `34`
- Product domains: `20`
- Localization modules: `221`
- Accounting localizations: `207`
- Armenia custom modules: `9` / `9`
- Armenia custom product areas ready: `8` / `8`

## Product Domains

| Domain | Modules | Installable | Apps | Localizations | Accounting Localizations | Sample Modules |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Accounting | 254 | 254 | 1 | 208 | 205 | `account`, `account_add_gln`, `account_check_printing`, `account_debit_note`, `account_edi`, `account_edi_proxy_client` |
| Sales | 90 | 90 | 5 | 6 | 0 | `base_address_extended`, `base_automation`, `base_geolocalize`, `contacts`, `crm`, `crm_iap_enrich` |
| Hidden | 89 | 87 | 0 | 1 | 0 | `api_doc`, `attachment_indexation`, `auth_ldap`, `auth_oauth`, `auth_passkey`, `auth_passkey_portal` |
| Website | 44 | 44 | 5 | 0 | 0 | `im_livechat`, `website`, `website_blog`, `website_cf_turnstile`, `website_crm`, `website_crm_livechat` |
| Marketing | 38 | 38 | 5 | 0 | 0 | `digest`, `event`, `event_booth`, `event_booth_sale`, `event_crm`, `event_crm_sale` |
| Supply Chain | 35 | 35 | 5 | 0 | 0 | `barcodes`, `barcodes_gs1_nomenclature`, `delivery_stock_picking_batch`, `maintenance`, `mrp`, `mrp_account` |
| Human Resources | 31 | 31 | 8 | 2 | 0 | `fleet`, `gamification`, `hr`, `hr_attendance`, `hr_calendar`, `hr_expense` |
| Productivity | 26 | 26 | 4 | 0 | 0 | `board`, `calendar`, `calendar_sms`, `data_recycle`, `google_calendar`, `mail` |
| Services | 17 | 17 | 1 | 0 | 0 | `hr_hourly_cost`, `hr_timesheet`, `portal_rating`, `project`, `project_hr_expense`, `project_hr_skills` |
| Uncategorized | 7 | 7 | 0 | 2 | 1 | `html_builder`, `l10n_fr_hr_work_entry_holidays`, `l10n_pl_bank_verification`, `mail_group`, `pos_online_payment`, `stock_fleet` |
| Technical Settings | 4 | 4 | 0 | 0 | 0 | `cloud_storage`, `cloud_storage_azure`, `cloud_storage_google`, `cloud_storage_migration` |
| Extra Tools | 3 | 3 | 0 | 0 | 0 | `auth_totp`, `auth_totp_mail`, `rpc` |
| Technical | 3 | 3 | 0 | 0 | 0 | `pos_event`, `pos_event_sale`, `pos_repair` |
| Point of Sale | 2 | 2 | 0 | 0 | 0 | `pos_restaurant_adyen`, `pos_restaurant_stripe` |
| Shipping Connectors | 2 | 2 | 0 | 0 | 0 | `delivery_mondialrelay`, `stock_delivery` |
| Send sms to customer for order confirmation | 1 | 1 | 0 | 0 | 0 | `pos_sms` |
| Theme | 1 | 1 | 0 | 0 | 0 | `theme_default` |
| Tools | 1 | 1 | 0 | 0 | 0 | `auth_password_policy_portal` |
| Website Sale | 1 | 1 | 0 | 1 | 0 | `l10n_tw_edi_ecpay_website_sale` |
| account | 1 | 1 | 0 | 1 | 1 | `l10n_eg_edi_eta` |

## Application Modules

| Module | App | Domain | Depends |
| --- | --- | --- | --- |
| `account` | Invoicing | Accounting/Accounting | base_setup, onboarding, product, analytic, portal, digest |
| `hr_attendance` | Attendances | Human Resources/Attendances | hr, barcodes, base_geolocalize |
| `hr` | Employees | Human Resources/Employees | base_setup, digest, phone_validation, resource_mail, web |
| `hr_skills` | Skills Management | Human Resources/Employees | hr |
| `hr_expense` | Expenses | Human Resources/Expenses | account, web_tour, hr |
| `fleet` | Fleet | Human Resources/Fleet | base, mail |
| `lunch` | Lunch | Human Resources/Lunch | mail |
| `hr_recruitment` | Recruitment | Human Resources/Recruitment | hr, calendar, utm, attachment_indexation, web_tour, digest |
| `hr_holidays` | Time Off | Human Resources/Time Off | hr, calendar, resource |
| `mass_mailing` | Email Marketing | Marketing/Email Marketing | contacts, mail, html_builder, utm, link_tracker, social_media, web_tour, digest |
| `mass_mailing_sms` | SMS Marketing | Marketing/Email Marketing | portal, mass_mailing, sms |
| `website_event` | Events | Marketing/Events | event, website, website_partner, website_mail, html_builder |
| `marketing_card` | Marketing Card | Marketing/Marketing Card | link_tracker, mass_mailing, website |
| `survey` | Surveys | Marketing/Surveys | auth_signup, http_routing, mail, web_tour, gamification |
| `calendar` | Calendar | Productivity/Calendar | base, mail |
| `data_recycle` | Data Recycle | Productivity/Data Cleaning | mail |
| `mail` | Discuss | Productivity/Discuss | base, base_setup, bus, web_tour, html_editor |
| `project_todo` | To-Do | Productivity/To-Do | project |
| `contacts` | Contacts | Sales/CRM | base, mail |
| `crm` | CRM | Sales/CRM | base_setup, sales_team, mail, calendar, resource, utm, web_tour, contacts, digest, phone_validation |
| `point_of_sale` | Point of Sale | Sales/Point of Sale | resource, stock_account, barcodes, html_editor, digest, phone_validation, partner_autocomplete, iot_base, google_address_autocomplete |
| `pos_restaurant` | Restaurant | Sales/Point of Sale | point_of_sale |
| `sale_management` | Sales | Sales/Sales | sale, digest |
| `project` | Project | Services/Project | analytic, base_setup, mail, portal, rating, resource, web, web_tour, digest |
| `repair` | Repairs | Supply Chain/Inventory | sale_stock, sale_management |
| `stock` | Inventory | Supply Chain/Inventory | product, barcodes_gs1_nomenclature, digest |
| `maintenance` | Maintenance | Supply Chain/Maintenance | mail |
| `mrp` | Manufacturing | Supply Chain/Manufacturing | product, stock, resource |
| `purchase` | Purchase | Supply Chain/Purchase | account |
| `im_livechat` | Live Chat | Website/Live Chat | mail, rating, digest, utm |
| `website` | Website | Website/Website | digest, web, html_editor, http_routing, portal, social_media, auth_signup, mail, google_recaptcha, utm, html_builder |
| `website_hr_recruitment` | Online Jobs | Website/Website | hr_recruitment, website_mail |
| `website_sale` | eCommerce | Website/Website | website, sale, website_payment, website_mail, portal_rating, digest, delivery, html_builder |
| `website_slides` | eLearning | Website/eLearning | portal_rating, website, website_mail, website_profile |

## Armenia Product-Area Map

| Area | State | Upstream Anchors | Armenia Add-ons | Ready | Scope |
| --- | --- | --- | --- | --- | --- |
| Accounting localization and Armenian chart | `development_ready_accountant_blocked` | `account` | `l10n_am` | `true` | Armenian numbered chart template, tax groups, fiscal positions, chart-load proof, and accountant approval packet. |
| Tax reporting and audit-only returns | `metadata_ready_cpa_blocked` | `account` | `l10n_am_tax` | `true` | VAT, profit tax, and employee withholding mappings plus blocked audit-only return reports. |
| Local e-invoice generation | `local_generator_ready_src_blocked` | `account` | `l10n_am_einvoice` | `true` | UBL/local XML generator and operator-upload lane with SRC/PKI/provider submission blocked. |
| External finance source of record | `development_ready_operator_blocked` | `account`, `base_import` | `l10n_am_external_finance` | `true` | Daily TB/GL imports from Armenian software, 1C, UAE systems, or generic CSV/Excel without Odoo journal posting. |
| Bank statement import lane | `starter_profiles_ready` | `account` | `l10n_am_bank_import` | `true` | CAMT.052, MT940, and CSV starter profiles aligned with the external-finance source-of-record model. |
| AI copilot and Armenian RAG fallback | `metadata_ready_owner_legal_blocked` | `mail` | `l10n_am_ai` | `true` | Odoo paid-AI bridge metadata plus Community ATE-2/Tweeties Armenian RAG fallback, source approvals, and guardrail proofs. |
| Operator and owner evidence workflow | `template_ready_operator_evidence_blocked` | `mail` | `l10n_am_oc` | `true` | Owner decision board, answer bundles, evidence handoff, and no-body/no-write readiness dashboards. |
| Release/updateability and demo proof | `snapshot_ready` | `base` | `l10n_am_release`, `l10n_am_demo` | `true` | Release manifest snapshots and cross-module demo runner kept separate from upstream Odoo. |
| Sales, POS, inventory, purchase, and manufacturing | `upstream_cataloged_no_custom_hook` | `sale_management`, `point_of_sale`, `stock`, `purchase`, `mrp` | - | `true` | Upstream Community apps are cataloged; Armenia hooks currently flow through accounting/tax/external-finance surfaces. |
| Website, eCommerce, events, and eLearning | `upstream_cataloged_no_custom_hook` | `website`, `website_sale`, `website_event`, `website_slides` | - | `true` | Upstream Community apps are cataloged for later localization impact review; no Armenia-specific module yet. |
| HR and productivity | `upstream_cataloged_no_custom_hook` | `hr`, `hr_expense`, `calendar`, `project`, `mail` | - | `true` | Upstream Community apps are cataloged; payroll/HR statutory localization is outside the current implemented Odoo slice. |

## AI Gap

- Community native AI-named modules in the scanned upstream catalog: `0`
- `mail` anchor present: `true`
- Custom fallback module present: `true`
- Fallback embedding model: `Metric-AI/armenian-text-embeddings-2-base`
- Fallback generation model: `Tweeties/tweety-7b-armenian-v24a`
- RAG domains: `accountant.am, arlis.am, datalex.am, petekamutner.am`

## Gates

| Gate | Status |
| --- | --- |
| `module_catalog_present` | `pass` |
| `module_catalog_gates_pass` | `pass` |
| `application_inventory_present` | `pass` |
| `domain_inventory_present` | `pass` |
| `localization_inventory_present` | `pass` |
| `accounting_localization_inventory_present` | `pass` |
| `armenia_custom_surface_present` | `pass` |
| `armenia_product_areas_ready` | `pass` |
| `critical_upstream_anchors_present` | `pass` |
| `accounting_anchor_map_present` | `pass` |
| `ai_community_gap_recorded` | `pass` |

## Safety

- Reads only the generated module catalog JSON.
- Does not install, upgrade, or query Odoo modules.
- Does not mutate the database, post journals, read source rows, crawl websites, or call models.
