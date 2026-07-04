# Odoo Armenia Owner Decision Packet

Generated: `2026-07-04T12:03:14.009577+00:00`
Sync check generated: `2026-07-04T12:02:30.346714+00:00`
Overall status: `failed`
Decisions: `7` total, `3` blocked by current gates.

## Decisions

| Decision | Status | Recommended default | Blocked gates |
| --- | --- | --- | --- |
| Choose the first external accounting source | `blocked` | `armenian_accounting_software_trial_balance_first` | `external_finance_freshness_gate`, `external_finance_reporting_readiness_gate` |
| Approve or defer the Armenian numbered chart | `blocked` | `keep_draft_until_accountant_approved_source_exists` | `chart_accountant_approval_gate` |
| Choose Enterprise AI bridge or Community RAG primary path | `ready_for_owner_answer` | `community_rag_primary` | - |
| Approve legal/tax source policy for RAG | `ready_for_owner_answer` | `no_crawl_no_index_until_owner_legal_approval` | - |
| Approve tax mappings and e-invoice submission scope | `blocked` | `keep_tax_and_einvoice_audit_only_until_cpa_src_review` | `tax_report_cpa_approval_gate` |
| Approve HayHashvapah MCP connector contract | `ready_for_owner_answer` | `keep_connector_disabled_until_exact_mcp_taxservice_contract_is_supplied` | - |
| Decide answer-body storage policy | `ready_for_owner_answer` | `metadata_only_until_private_encrypted_storage_is_approved` | - |

## Questions

### Choose the first external accounting source

Question: Which source should be the first daily source-of-record pilot: Armenian accounting software, 1C, UAE accounting software, or generic CSV/Excel?

Recommended default: `armenian_accounting_software_trial_balance_first`

Required evidence: A filled source answer template and owner-approved source intake. The current first-source request and daily checklist rows show the source-family lanes, required answer keys, starter headers, and no-import safety posture. A real daily TB and/or GL export is needed before freshness and reporting gates can clear.

Safe next action: Fill the matching Source Answer Template, then use Import Answer Template and Approve Source Intake in Odoo.

Answer keys:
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

Gate status:
- `external_finance_source_intake_gate`: `pass` — intakes=2, ready_for_profile=0, profile_created=1, missing_answers=0
- `external_finance_first_source_request_gate`: `pass` — source-of-record profiles=5, rows=5, collect_answers=3, complete_answers=0, owner_review=0, import_ready=2, packaged=5, template_backed=5, unsafe=0, min_required=13, min_blocking=13, min_tb_headers=8, min_gl_headers=10, source_intakes=2
- `external_finance_daily_import_checklist_gate`: `pass` — source-of-record profiles=5, rows=5, collect_answers=3, answer_needed=3, import_needed=2, safe_to_import=2, owner_review=0, unsafe=0, packaged=5, source_intakes=2
- `external_finance_freshness_gate`: `blocked` — source-of-record profiles=5, current=0, missing=5, stale=0
- `external_finance_reporting_readiness_gate`: `blocked` — rows=5, ready=0, missing_source=5, stale_source=0, missing_summary=0

### Approve or defer the Armenian numbered chart

Question: Do we have an accountant/CPA-approved Armenian numbered chart source now, or should the installed chart remain draft-only?

Recommended default: `keep_draft_until_accountant_approved_source_exists`

Required evidence: Accountant-approved chart CSV/source references and a repeat chart-load proof against the approved source. Current development evidence is surfaced by the chart replacement checklist, which does not certify the chart for production.

Safe next action: Keep the current chart as development draft unless an approved source is provided.

Answer keys:
- `accountant_name`
- `approval_status`
- `approval_date`
- `approved_chart_version`
- `source_references`
- `exceptions_or_required_changes`
- `approval_phrase`

Gate status:
- `chart_accountant_approval_gate`: `blocked` — 0 accountant-approved validated chart source(s)
- `chart_accountant_approval_packet_gate`: `pass` — packets=1, blocked=1, ready=0, applied=0, accountant_approved=0, cpa_approved=0, tax_mapping_approved=0, accounts=92, taxes=4, missing_required=0, non_digit=0, non_4_digit=0, duplicate=0, account_delta=0, tax_delta=0, journal_posting=false
- `chart_load_proof_gate`: `pass` — proofs=1, latest=passed, chart=am, accounts=101, taxes=4, missing_required=0, rollback_confirmed=true, pos_receivable=1310
- `chart_replacement_checklist_gate`: `pass` — rows=1, development_proven=1, production_ready=0, proof=passed, packet=blocked, accounts=101, taxes=4, template_accounts=92, template_taxes=4, missing_required=0, pos_receivable=1310, rollback=true, account_delta=0, tax_delta=0, journal_posting=false, next=accountant_approval

### Choose Enterprise AI bridge or Community RAG primary path

Question: Do we have lawful Odoo Enterprise/Odoo Online AI access for this project, or should the open-source Armenian RAG path stay primary?

Recommended default: `community_rag_primary`

Required evidence: Provider policy approval, credential policy, and either Enterprise bridge access or approved local/open-source embedding and generation backends.

Safe next action: Leave model calls blocked until owner/provider policy approval is recorded.

Answer keys:
- `enterprise_ai_access`
- `odoo_online_database`
- `proxy_contract_status`
- `credentials_storage_policy`
- `primary_copilot_path`
- `fallback_embedding_model`
- `fallback_generation_model`
- `approval_status`

Gate status:
- `ai_provider_policy_gate`: `pass` — policies=1, blocked=0, metadata_ready=0, activation_ready=1, latest=ready_for_activation, source_policy=ready_for_ingestion, backend_policy=ready_for_model_calls, ready sources=1, embedding=1, generation=1, enterprise=0, crawl=false, index=false, model_call=false, credentials_stored=false, accounting_mutation_allowed=false, journal_posting_allowed=false, filing_allowed=false
- `ai_copilot_request_gate`: `pass` — requests=2, blocked=1, ready=1, latest=ready, latest ready sources=1, embedding=1, generation=1, model_call=false, crawl=false, index=false, accounting_mutation=false, journal_posting=false, filing=false
- `ai_rag_activation_gate`: `pass` — sources ready=1, embedding ready=1, generation ready=1, model calls allowed=2

### Approve legal/tax source policy for RAG

Question: May the project crawl, store, and index accountant.am, arlis.am, datalex.am, and petekamutner.am content for Armenian accounting/tax RAG?

Recommended default: `no_crawl_no_index_until_owner_legal_approval`

Required evidence: Owner/legal approval for source use, robots posture, storage policy, crawl policy, and index policy before real ingestion. Current source approval packets and the RAG ingestion checklist show the four requested domains, blocked owner/legal/source-policy state, and no crawl/index/model-call safety posture.

Safe next action: Use only synthetic/sample proof packets until source policy is approved.

Answer keys:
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

Gate status:
- `ai_rag_source_approval_packet_gate`: `pass` — mode=development_activation, packets=5, sources=5, blocked=4, ready_for_source_update=0, applied=1, owner_approved=1, legal_approved=1, robots_allowed=1, storage_enabled=1, crawl_policy_enabled=1, index_policy_enabled=1, source_write_applied=1, crawl_attempted=0, index_attempted=0, model_calls_attempted=0
- `ai_rag_activation_gate`: `pass` — sources ready=1, embedding ready=1, generation ready=1, model calls allowed=2
- `ai_rag_sample_pipeline_proof_gate`: `pass` — proofs=2, passed=2, latest_id=5, latest=passed, embedding=Metric-AI/armenian-text-embeddings-2-base, generation=Tweeties/tweety-7b-armenian-v24a, temp_sources=3, temp_backends=2, temp_snippets=3, retrieved=3, request_ready=true, official_first=true, cleanup=true, deltas_clean=True, safety_clean=True, persistent_snippets=0

### Approve tax mappings and e-invoice submission scope

Question: Who will approve VAT/profit/withholding mappings and SRC e-invoice schema/provider requirements before any production filing or submission path?

Recommended default: `keep_tax_and_einvoice_audit_only_until_cpa_src_review`

Required evidence: CPA/legal approval for the current VAT/profit/withholding mapping rows plus SRC schema/provider validation before official use. Current evidence is surfaced in the Owner Decision Board with tax-return and e-invoice counters, audit-only return posture, local review-only e-invoice generation, and no filing/submission attempts.

Safe next action: Keep tax returns audit-only and e-invoice generation local review-only.

Answer keys:
- `reviewer_name`
- `vat_rate_confirmed`
- `profit_tax_rate_confirmed`
- `employee_withholding_rate_confirmed`
- `src_reference_urls`
- `approved_mapping_rows`
- `src_schema_version`
- `provider_contract_status`
- `approval_status`

Gate status:
- `tax_report_cpa_approval_gate`: `blocked` — required=11, approved=0, needs_review=11, account_report_implemented=0, blocks_production=11
- `tax_return_audit_only_gate`: `pass` — return_models=1, line_models=1, safety_fields=3, filed_state_options=0, returns=0, reviewed=0, unblocked=0, filing_attempted=0, report_actions=3, report_templates=3, wizard_actions=3, wizard_views=3
- `einvoice_local_generator_gate`: `pass` — documents=0, operator_upload_rows=0, document_models=1, line_models=1, ubl_models=1, safety_fields=6, unblocked=0, src_attempted=0, pki_attempted=0, provider_upload_attempted=0, wizard_actions=1, wizard_views=1, safe_access_rules=1

### Approve HayHashvapah MCP connector contract

Question: What exact HayHashvapah MCP repo, transport, tool contract, Tax Service sandbox access, credential/certificate policy, SRC schema mapping, signing workflow, pilot scope, and live-submission approval should the disabled Odoo connector use?

Recommended default: `keep_connector_disabled_until_exact_mcp_taxservice_contract_is_supplied`

Required evidence: Exact MCP repository/transport/server reference, reviewed tool contract, Tax Service sandbox/private evidence reference, credential and certificate custody decisions, SRC schema mapping, signature workflow, pilot company scope, and live-submission approval status. Current Odoo evidence is a disabled/no-call connector contract plus blank owner/SRC/security answers.

Safe next action: Keep the connector disabled and prepare local review payloads only until the focused HayHashvapah MCP answer packet is filled and privately approved.

Answer keys:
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

Gate status:
- `einvoice_hayhashvapah_mcp_contract_gate`: `pass` — profile_models=1, tool_contract_models=1, request_models=1, answer_preview_models=1, answer_preview_wizard_models=1, request_safety_fields=6, answer_preview_safety_fields=18, profiles=1, active_profiles=1, disabled_or_dry_run_profiles=1, unsafe_profiles=0, fiscal_source_repo_profiles=1, exact_repo_profiles=0, tool_contracts=6, active_tool_contracts=6, disabled_tool_contracts=6, production_only_tool_contracts=3, taxservice_domain_tool_contracts=3, schema_backed_tool_contracts=6, unsafe_tool_contracts=0, answer_previews=1, contract_ready_previews=1, dry_run_ready_previews=0, sandbox_ready_previews=0, live_ready_previews=0, rejected_previews=0, stored_body_previews=0, unsafe_previews=0, requests=0, prepared_requests=0, payload_rows=0, unblocked_requests=0, attempted_or_secret_requests=0, actions=5, views=10, safe_access_rules=3, preview_safe_access_rules=2
- `hayhashvapah_mcp_connector_catalog_gate`: `pass` — exists=True, disk_matches_shape=True, safety=True, catalog=pass, integration=blocked_pending_exact_mcp_or_api_adapter_contract, references=6, fiscal_source_repo=True, mcp_server_repo=False, owner_reported_mcp=True, private_app=True, private_app_mcp=False, api_adapter=blocked_pending_http_api_adapter_contract_review, api_transport=http_api, api_calls=False, api_taxservice=False, exact_mcp_repo_required=True, tools=6/6 disabled, blocked_methods=3, safety_fields=6, connector_models=True, api_adapter_model=True, api_adapter_views=True, api_adapter_seed=1, api_adapter_no_call=True, api_adapter_tests=True, tool_contract_model=True, seeded_tool_contracts=6, answer_preview_model=True, answer_preview_wizard=True, answer_preview_safety_fields=18, answer_preview_no_body_guard=True, tool_schema_guard=True, payload_tool_contract=True, source_fields=True, payload_source_lineage=True, private_source_fields=True, payload_private_lineage=True, payload_contract=True, focused_tests=True, answer_preview_tests=True, network_hits=0, answers=0/9, blockers=7, path=odoo-armenia-hayhashvapah-mcp-connector-catalog-latest.json
- `hayhashvapah_mcp_answer_packet_gate`: `pass` — exists=True, disk_matches_shape=True, answer_keys=13, blocking_gates=4, filled_answers=0, source_kind=operator_supplied, path=odoo-armenia-hayhashvapah-mcp-answer-packet-latest.json
- `hayhashvapah_mcp_answer_validation_gate`: `pass` — exists=True, disk_matches_shape=True, status=missing_answers, answered=0/13, mcp_contract_answered=0/6, taxservice_answered=0/5, security_answered=0/4, evidence_present=False, contract_ready=False, dry_run_ready=False, sandbox_ready=False, live_ready=False, production_ready=False, path=odoo-armenia-hayhashvapah-mcp-answer-validation-latest.json
- `tax_einvoice_review_package_gate`: `pass` — exists=True, disk_matches_shape=True, safety=True, review=pass, production=blocked_pending_cpa_src_review, mappings=11, vat/profit/employee=6/4/1, metadata_only=11, needs_review=11, tax_return_audit_only=True, einvoice_local_only=True, answers=0/9, blockers=6, path=odoo-armenia-tax-einvoice-review-package-latest.json

### Decide answer-body storage policy

Question: Should filled owner/operator answer bodies remain outside Odoo permanently, or should we later add a private encrypted attachment/storage path?

Recommended default: `metadata_only_until_private_encrypted_storage_is_approved`

Required evidence: Owner decision on whether Odoo may store filled answer bodies. Current previews store only hashes, counters, statuses, and key names.

Safe next action: Keep no-body previews as the only supported path until storage policy is approved.

Answer keys:
- `storage_policy`
- `allowed_storage_location`
- `encryption_required`
- `retention_policy`
- `operator_access_policy`
- `approval_status`

Gate status:
- `operator_answer_bundle_operator_evidence_gate`: `pass` — operator_ready=1, synthetic_ready=2, legacy_ready=0, latest=ready_for_review, latest_source=operator_supplied, required=ready_for_review operator_supplied bundle preview
- `operator_answer_bundle_intake_preview_gate`: `pass` — models=2, views=4, actions=2, safe_access=2, previews=3, ready=3, operator_ready=1, synthetic_ready=2, legacy_ready=0, unclassified=0, missing_items=0, missing_answers=0, missing_evidence=0, invalid_json=0, latest=ready_for_review, latest_source=operator_supplied, latest_items=8, latest_matched=8, latest_keys=79, latest_answered=79, latest_missing=0, latest_evidence=8, unsafe=0
- `operator_answer_intake_preview_gate`: `pass` — models=2, views=4, actions=2, safe_access=2, previews=0, ready=0, missing_answers=0, missing_evidence=0, invalid_json=0, unsafe=0, latest=none

## Safety

- Read-only artifact generation.
- Does not create Odoo records.
- Does not store filled answer bodies.
- Does not call external services or AI models.
- Does not post journals or file returns.
