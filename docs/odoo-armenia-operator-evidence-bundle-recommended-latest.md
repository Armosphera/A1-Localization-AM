# Odoo Armenia Recommended Operator Evidence Bundle

Generated: `2026-07-04T10:57:07.312505+00:00`
Schema: `odoo_armenia_operator_evidence_bundle_recommended.v1`
Recommendation status: `operator_answers_ready_for_no_body_review_only`
Source kind: `operator_supplied`
Items: `8`; answered keys: `79` / `79`.
Evidence rows: `8` / `8`.

## Items

### CPA signoff for the Armenian numbered chart

Blocking gate: `chart_accountant_approval_gate`
Evidence: Chart replacement review package passes development integrity for 92 draft account templates, 24 groups, 4 taxes, 2 fiscal positions, required account/tax coverage, and zero duplicate/non-numeric/non-4-digit codes; production remains blocked at accountant approval.

| Key | Recommended Answer |
| --- | --- |
| `accountant_name` | external_cpa_accountant_reviewer_pending |
| `accountant_role` | armenian_cpa_or_chief_accountant |
| `approval_status` | development_review_only_not_production_approved |
| `approval_date` | pending_accountant_signoff |
| `approved_chart_version` | draft_am_chart_from_current_l10n_am_template |
| `source_references` | docs/odoo-armenia-chart-replacement-review-package-latest.json; custom-addons/l10n_am/data/template |
| `exceptions_or_required_changes` | Armenian labels and CPA source signoff remain pending before production chart replacement. |
| `approval_phrase` | I do not approve production chart use yet; continue development review only |

Owner notes: Use the numbered Armenia chart as the development baseline only. Do not mark it production-approved until a named Armenian accountant/CPA approves the chart source and required Armenian labels/source references.

### CPA/SRC review of tax rates and report mappings

Blocking gate: `tax_report_cpa_approval_gate`
Evidence: Tax/e-invoice review package passes metadata checks: 11 active draft mapping rows cover VAT, profit tax, and employee withholding; all 11 remain needs_cpa_review, metadata_only, and blocks_production.

| Key | Recommended Answer |
| --- | --- |
| `reviewer_name` | cpa_src_reviewer_pending |
| `vat_rate_confirmed` | not_confirmed_pending_cpa_src_review |
| `profit_tax_rate_confirmed` | not_confirmed_pending_cpa_src_review |
| `employee_withholding_rate_confirmed` | not_confirmed_pending_cpa_src_review |
| `src_reference_urls` | docs/odoo-armenia-tax-einvoice-review-package-latest.json; petekamutner.am and taxservice.am references require CPA/SRC review |
| `approved_mapping_rows` | 0 approved; 11 seeded rows require CPA/SRC review |
| `exceptions_or_required_changes` | Native Odoo account.report implementation and official filing remain deferred until CPA/SRC review. |
| `approval_status` | not_approved_development_metadata_only |

Owner notes: Keep tax return/report work audit-only. Do not file returns, implement native production account reports, or certify rates until CPA/SRC evidence is supplied.

### SRC e-invoice schema/provider validation

Blocking gate: `einvoice_local_generator_gate`
Evidence: Tax/e-invoice review package and sync checker show local-only e-invoice generator models, zero SRC/PKI/provider attempts, and blocked submission safety fields.

| Key | Recommended Answer |
| --- | --- |
| `src_schema_version` | pending_current_src_schema_confirmation; local draft generator uses UBL 2.1 style XML |
| `schema_source_url` | https://ews.taxservice.am/taxsystem-fe-ws/taxpayer/invoiceService?wsdl; https://e-invoice.taxservice.am/help/eInvoicingUserGuide.pdf; pending SRC confirmation |
| `pki_signing_requirement` | external_signature_process_pending; Odoo local generator must not store private keys |
| `provider_name` | none_selected |
| `provider_contract_status` | not_selected_not_signed |
| `validation_sample_reference` | private_validation_sample_pending |
| `exceptions_or_required_changes` | Exact SRC schema/provider contract, signing flow, and validation sample must be reviewed before any submission path is enabled. |
| `approval_status` | blocked_pending_src_provider_review |

Owner notes: Use local XML generation for development only. Keep signing, provider upload, SRC calls, and taxservice.am runtime integration disabled until SRC/provider evidence is explicit.

### First external source owner answers and approval

Blocking gate: `external_finance_source_intake_gate`
Evidence: Recommended first-source packet validates ready_for_review with 20/20 answers and 13/13 source-intake answers for Armosphera LLC's TB/GL dataset; private source files and checksums remain pending outside git.

| Key | Recommended Answer |
| --- | --- |
| `source_family` | armenian_software |
| `software_name` | Armosphera LLC TB/GL export (source software pending) |
| `software_version` | version_pending_operator_export_metadata |
| `operator_role` | chief_accountant_or_finance_operator |
| `import_scope` | both |
| `export_cadence` | daily |
| `freshness_tolerance_days` | 1 |
| `delivery_method` | manual_upload |
| `file_format` | csv |
| `csv_delimiter` | , |
| `export_language` | hy |
| `sample_export_file` | armosphera-llc-tb-and-gl-private-reference; checksum pending_private_tb_gl_file_checksum |
| `header_row_status` | yes |
| `account_code_sample` | 1110 |
| `currency_source` | single_company_currency |
| `chart_alignment_status` | needs_mapping |
| `trial_balance_headers` | Account Code, Account Name, Opening Debit, Opening Credit, Period Debit, Period Credit, Closing Debit, Closing Credit |
| `general_ledger_headers` | Date, Document, Journal, Partner, Account Code, Account Name, Description, Debit, Credit, Currency |
| `sample_file_status` | armosphera_llc_tb_gl_private_reference_pending_files_not_in_git |
| `approval_phrase` | I approve this external source intake |

Owner notes: This fills the first-source intake questionnaire for Armosphera LLC TB/GL and supports owner-review intake only. It does not approve profile creation, mappings, source-row imports, report publication, or journal posting.

### Real daily TB/GL export sample for source-of-record lane

Blocking gate: `external_finance_freshness_gate`
Evidence: Sam selected Armosphera LLC's trial balance and general ledger as the first real source-of-record dataset. No real TB/GL file was found in the workspace or vault, so this remains private-file evidence pending.

| Key | Recommended Answer |
| --- | --- |
| `source_profile` | Armosphera LLC TB/GL export (source software pending); source intake/profile pending private file evidence and owner approval |
| `sample_period_start` | pending_real_export_period_start |
| `sample_period_end` | pending_real_export_period_end |
| `export_generated_at` | pending_private_daily_export_from_operator |
| `trial_balance_file_reference` | private_trial_balance_export_pending |
| `general_ledger_file_reference` | private_general_ledger_export_pending |
| `source_checksum` | private_checksum_pending |
| `known_balance_difference` | not_calculated_until_real_export; must be zero or explained before reporting readiness |
| `operator_notes` | Metadata answer only. A real daily TB/GL export is still required before freshness, reporting readiness, statements, ratios, and trends can use source data. |

Owner notes: Do not use synthetic sample data as real source-of-record data. The Armosphera LLC TB/GL exports and checksums are the next private evidence items before import/reporting readiness.

### AI RAG source legal/robots/storage approval

Blocking gate: `ai_rag_activation_gate`
Evidence: Sam approved the recommended RAG source candidates for metadata-only use. RAG source approval review package still keeps crawl/index/model-call enablement at zero.

| Key | Recommended Answer |
| --- | --- |
| `reviewer_name` | owner_legal_reviewer_pending |
| `arlis_am_approval` | metadata_only_approved |
| `petekamutner_am_approval` | metadata_only_approved |
| `datalex_am_approval` | metadata_only_approved |
| `accountant_am_approval` | metadata_only_approved |
| `robots_policy_status` | pending_review |
| `storage_policy_status` | metadata_only_until_private_policy_approved |
| `crawl_policy_status` | disabled_until_owner_legal_robots_approval |
| `index_policy_status` | disabled_until_owner_legal_approval |
| `exceptions_or_required_changes` | Robots, copyright, storage, crawl, and index policies must be approved before real ingestion. |

Owner notes: Keep RAG activation blocked. Official-source order is metadata-approved, but no real crawl, indexing, snippet creation, source-content storage, or model calls should run yet.

### Odoo Enterprise AI access decision

Blocking gate: `ai_provider_policy_gate`
Evidence: Sam selected Community RAG as the path. AI copilot path review package has ATE-2 embedding, Tweeties Armenian generation, and required RAG source domains seeded, but activation-ready choices remain zero.

| Key | Recommended Answer |
| --- | --- |
| `enterprise_ai_access` | not_available_owner_selected_community_rag_primary |
| `odoo_online_database` | not_configured |
| `proxy_contract_status` | not_applicable_community_rag_primary |
| `credentials_storage_policy` | do_not_store_credentials_in_odoo; external_secret_store_required_if_later_approved |
| `primary_copilot_path` | community_rag_primary |
| `fallback_embedding_model` | Metric-AI/armenian-text-embeddings-2-base |
| `fallback_generation_model` | Tweeties/tweety-7b-armenian-v24a |
| `approval_status` | development_review_only_provider_activation_blocked |

Owner notes: Use Community RAG as the planning default. Keep all providers/model calls blocked until source/legal/provider activation policy is explicit.

### OCA/localization submission preparation

Blocking gate: `operator_checklist_owner_question_gate`
Evidence: Module/product/reference catalogs pass with upstream Odoo 19.0 synchronized, 9 custom Armenia modules installed, separate add-ons mounted, and GitHub product research recorded as metadata-only.

| Key | Recommended Answer |
| --- | --- |
| `submission_target` | local_private_development_first; OCA_style_l10n_armenia_submission_later |
| `license_policy` | pending_owner_legal_confirmation; do not import external code without license review |
| `module_split_policy` | separate installable l10n_am add-ons next to upstream Odoo; no Odoo core patching |
| `maintainer_names` | Samvel Stepanyan / Armosphera pending final maintainer list |
| `contribution_policy` | pending_owner_policy; accept changes only after review and tests |
| `repository_url` | local workspace now; future public/OCA repository pending owner decision |
| `deferred_modules` | payroll; live taxservice.am submission; production filings; live bank APIs; production AI activation |
| `approval_status` | development_packaging_review_only_not_published |

Owner notes: Prepare for OCA-style hygiene, but do not publish, submit upstream, tag release, or certify production readiness until license, maintainer, and contribution policies are approved.

## Safety

- Contains recommended answer values for no-body Odoo preview intake.
- Does not store filled answer bodies in Odoo.
- Does not approve production chart, tax mappings, RAG sources, AI provider activation, source-intake/profile creation, HayHashvapah runtime, taxservice.am, filings, or journals.
