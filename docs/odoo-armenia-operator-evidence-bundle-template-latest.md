# Odoo Armenia Operator Evidence Bundle Template

Generated: `2026-07-04T00:41:56.001906+00:00`
Source sync check generated: `2026-07-04T00:41:42.517104+00:00`
Overall status: `development_ready_blocked_by_owner_gates`
Source kind for import: `operator_supplied`
Items: `8`; answer keys: `79`; filled answers: `0`.

Fill the blank values in the JSON artifact, then import it through `Operator Checklist > Answer Bundles > Import Bundle Preview` with `source_kind` set to `operator_supplied`.

## Items

### CPA signoff for the Armenian numbered chart

Target module: `l10n_am`
Blocking gate: `chart_accountant_approval_gate`
Evidence required: CPA/accountant signoff, source-reference list, and any required chart corrections before production chart use.

Blank answer keys:
- `accountant_name`
- `accountant_role`
- `approval_status`
- `approval_date`
- `approved_chart_version`
- `source_references`
- `exceptions_or_required_changes`
- `approval_phrase`
- `evidence`
- `owner_notes`

### CPA/SRC review of tax rates and report mappings

Target module: `l10n_am_tax`
Blocking gate: `tax_report_cpa_approval_gate`
Evidence required: CPA/SRC review evidence for VAT, profit tax, employee withholding, and report mapping rows.

Blank answer keys:
- `reviewer_name`
- `vat_rate_confirmed`
- `profit_tax_rate_confirmed`
- `employee_withholding_rate_confirmed`
- `src_reference_urls`
- `approved_mapping_rows`
- `exceptions_or_required_changes`
- `approval_status`
- `evidence`
- `owner_notes`

### SRC e-invoice schema/provider validation

Target module: `l10n_am_einvoice`
Blocking gate: `einvoice_local_generator_gate`
Evidence required: Current SRC schema or provider specification, signing requirement, and validation sample reference.

Blank answer keys:
- `src_schema_version`
- `schema_source_url`
- `pki_signing_requirement`
- `provider_name`
- `provider_contract_status`
- `validation_sample_reference`
- `exceptions_or_required_changes`
- `approval_status`
- `evidence`
- `owner_notes`

### First external source owner answers and approval

Target module: `l10n_am_external_finance`
Blocking gate: `external_finance_source_intake_gate`
Evidence required: Filled source answer template plus owner approval through the guarded source-intake approval wizard.

Blank answer keys:
- `source_family`
- `software_name`
- `software_version`
- `operator_role`
- `import_scope`
- `export_cadence`
- `freshness_tolerance_days`
- `delivery_method`
- `file_format`
- `csv_delimiter`
- `export_language`
- `sample_export_file`
- `header_row_status`
- `account_code_sample`
- `currency_source`
- `chart_alignment_status`
- `trial_balance_headers`
- `general_ledger_headers`
- `sample_file_status`
- `approval_phrase`
- `evidence`
- `owner_notes`

### Real daily TB/GL export sample for source-of-record lane

Target module: `l10n_am_external_finance`
Blocking gate: `external_finance_freshness_gate`
Evidence required: Representative daily TB and/or GL export files or private file references with period and checksum context.

Blank answer keys:
- `source_profile`
- `sample_period_start`
- `sample_period_end`
- `export_generated_at`
- `trial_balance_file_reference`
- `general_ledger_file_reference`
- `source_checksum`
- `known_balance_difference`
- `operator_notes`
- `evidence`
- `owner_notes`

### AI RAG source legal/robots/storage approval

Target module: `l10n_am_ai`
Blocking gate: `ai_rag_activation_gate`
Evidence required: Owner/legal approval for each named source plus robots, storage, crawl, and index policy decisions.

Blank answer keys:
- `reviewer_name`
- `arlis_am_approval`
- `petekamutner_am_approval`
- `datalex_am_approval`
- `accountant_am_approval`
- `robots_policy_status`
- `storage_policy_status`
- `crawl_policy_status`
- `index_policy_status`
- `exceptions_or_required_changes`
- `evidence`
- `owner_notes`

### Odoo Enterprise AI access decision

Target module: `l10n_am_ai`
Blocking gate: `ai_provider_policy_gate`
Evidence required: Decision on Enterprise AI access versus Community RAG fallback, including credential and proxy policy.

Blank answer keys:
- `enterprise_ai_access`
- `odoo_online_database`
- `proxy_contract_status`
- `credentials_storage_policy`
- `primary_copilot_path`
- `fallback_embedding_model`
- `fallback_generation_model`
- `approval_status`
- `evidence`
- `owner_notes`

### OCA/localization submission preparation

Target module: `l10n_am`
Blocking gate: `operator_checklist_owner_question_gate`
Evidence required: Maintainer decision on submission target, licensing, module split, and contribution policy.

Blank answer keys:
- `submission_target`
- `license_policy`
- `module_split_policy`
- `maintainer_names`
- `contribution_policy`
- `repository_url`
- `deferred_modules`
- `approval_status`
- `evidence`
- `owner_notes`

## Safety

- Blank template only.
- Import-compatible with the no-body bundle preview wizard.
- Does not store filled answer bodies.
- Does not create Odoo records by itself.
- Does not clear owner gates.
- Does not call external services or AI models.
- Does not post journals, file returns, or import source rows.
