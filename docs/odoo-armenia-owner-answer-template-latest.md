# Odoo Armenia Owner Answer Template

Generated: `2026-07-04T06:54:38.102034+00:00`
Source decision packet generated: `2026-07-04T06:54:33.468081+00:00`
Source sync check generated: `2026-07-04T06:48:59.958190+00:00`
Overall status: `development_ready_blocked_by_owner_gates`
Decisions: `7`; answer keys: `73`; filled answers: `0`.

Fill the blank values in the JSON artifact, not this Markdown summary.

## Decisions

### Choose the first external accounting source

Question: Which source should be the first daily source-of-record pilot: Armenian accounting software, 1C, UAE accounting software, or generic CSV/Excel?

Recommended default: `armenian_accounting_software_trial_balance_first`

Required evidence: A filled source answer template and owner-approved source intake. The current first-source request and daily checklist rows show the source-family lanes, required answer keys, starter headers, and no-import safety posture. A real daily TB and/or GL export is needed before freshness and reporting gates can clear.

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
- `evidence_reference`
- `owner_notes`

### Approve or defer the Armenian numbered chart

Question: Do we have an accountant/CPA-approved Armenian numbered chart source now, or should the installed chart remain draft-only?

Recommended default: `keep_draft_until_accountant_approved_source_exists`

Required evidence: Accountant-approved chart CSV/source references and a repeat chart-load proof against the approved source. Current development evidence is surfaced by the chart replacement checklist, which does not certify the chart for production.

Blank answer keys:
- `accountant_name`
- `approval_status`
- `approval_date`
- `approved_chart_version`
- `source_references`
- `exceptions_or_required_changes`
- `approval_phrase`
- `evidence_reference`
- `owner_notes`

### Choose Enterprise AI bridge or Community RAG fallback

Question: Do we have lawful Odoo Enterprise/Odoo Online AI access for this project, or should the open-source Armenian RAG fallback stay primary?

Recommended default: `community_rag_fallback_until_enterprise_contract_confirmed`

Required evidence: Provider policy approval, credential policy, and either Enterprise bridge access or approved local/open-source embedding and generation backends.

Blank answer keys:
- `enterprise_ai_access`
- `odoo_online_database`
- `proxy_contract_status`
- `credentials_storage_policy`
- `primary_copilot_path`
- `fallback_embedding_model`
- `fallback_generation_model`
- `approval_status`
- `evidence_reference`
- `owner_notes`

### Approve legal/tax source policy for RAG

Question: May the project crawl, store, and index accountant.am, arlis.am, datalex.am, and petekamutner.am content for Armenian accounting/tax RAG?

Recommended default: `no_crawl_no_index_until_owner_legal_approval`

Required evidence: Owner/legal approval for source use, robots posture, storage policy, crawl policy, and index policy before real ingestion. Current source approval packets and the RAG ingestion checklist show the four requested domains, blocked owner/legal/source-policy state, and no crawl/index/model-call safety posture.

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
- `evidence_reference`
- `owner_notes`

### Approve tax mappings and e-invoice submission scope

Question: Who will approve VAT/profit/withholding mappings and SRC e-invoice schema/provider requirements before any production filing or submission path?

Recommended default: `keep_tax_and_einvoice_audit_only_until_cpa_src_review`

Required evidence: CPA/legal approval for the current VAT/profit/withholding mapping rows plus SRC schema/provider validation before official use. Current evidence is surfaced in the Owner Decision Board with tax-return and e-invoice counters, audit-only return posture, local review-only e-invoice generation, and no filing/submission attempts.

Blank answer keys:
- `reviewer_name`
- `vat_rate_confirmed`
- `profit_tax_rate_confirmed`
- `employee_withholding_rate_confirmed`
- `src_reference_urls`
- `approved_mapping_rows`
- `src_schema_version`
- `provider_contract_status`
- `approval_status`
- `evidence_reference`
- `owner_notes`

### Approve HayHashvapah MCP connector contract

Question: What exact HayHashvapah MCP repo, transport, tool contract, Tax Service sandbox access, credential/certificate policy, SRC schema mapping, signing workflow, pilot scope, and live-submission approval should the disabled Odoo connector use?

Recommended default: `keep_connector_disabled_until_exact_mcp_taxservice_contract_is_supplied`

Required evidence: Exact MCP repository/transport/server reference, reviewed tool contract, Tax Service sandbox/private evidence reference, credential and certificate custody decisions, SRC schema mapping, signature workflow, pilot company scope, and live-submission approval status. Current Odoo evidence is a disabled/no-call connector contract plus blank owner/SRC/security answers.

Blank answer keys:
- `exact_mcp_repo_url`
- `mcp_transport`
- `mcp_server_ref`
- `mcp_tool_contract_review`
- `dry_run_payload_validation_scope`
- `taxservice_sandbox_credentials`
- `credentials_custody_policy`
- `certificate_custody_policy`
- `src_einvoice_schema_mapping`
- `signature_workflow_policy`
- `pilot_company_scope`
- `live_submission_approval_status`
- `approval_status`
- `evidence_reference`
- `owner_notes`

### Decide answer-body storage policy

Question: Should filled owner/operator answer bodies remain outside Odoo permanently, or should we later add a private encrypted attachment/storage path?

Recommended default: `metadata_only_until_private_encrypted_storage_is_approved`

Required evidence: Owner decision on whether Odoo may store filled answer bodies. Current previews store only hashes, counters, statuses, and key names.

Blank answer keys:
- `storage_policy`
- `allowed_storage_location`
- `encryption_required`
- `retention_policy`
- `operator_access_policy`
- `approval_status`
- `evidence_reference`
- `owner_notes`

## Safety

- Blank template only.
- Does not store filled answer bodies.
- Does not create Odoo records.
- Does not call external services or AI models.
- Does not post journals or file returns.
