# Odoo Armenia Sync Check

Generated: 2026-07-04T05:47:04.826676+00:00
Overall status: `development_ready_blocked_by_owner_gates`

## Checks

| Check | Status | Detail |
| --- | --- | --- |
| `upstream_odoo_19_sync` | `pass` | local=8ee78c39f48b2f501a45cdfffca76b23d8656a51 remote=8ee78c39f48b2f501a45cdfffca76b23d8656a51 |
| `upstream_addons_inventory` | `pass` | 626 add-ons; 221 l10n_* add-ons |
| `odoo_module_catalog_gate` | `pass` | modules=650, l10n=221, accounting_l10n=207, custom=9/9, catalog_head=8ee78c39f48b2f501a45cdfffca76b23d8656a51, checker_head=8ee78c39f48b2f501a45cdfffca76b23d8656a51, deps_resolved=True, gates_pass=True |
| `custom_module_manifests` | `pass` | all expected custom manifests exist |
| `live_module_install_state` | `pass` | account and Armenia modules installed |
| `custom_module_version_alignment` | `pass` | live versions match custom manifests |
| `custom_tables_and_views` | `pass` | all expected custom tables/views exist |
| `chart_development_template_files` | `pass` | draft file accounts=92, groups=24, tax groups=4, taxes=4, fiscal positions=2 |
| `chart_development_integrity` | `pass` | duplicate_codes=0, non_digit=0, non_4_digit=0, required_accounts=10/10, required_taxes=2/2, required_families=6/6, group_overlaps=0, tax_country_mismatches=0, fiscal_positions=2 |
| `chart_accountant_approval_gate` | `blocked` | 0 accountant-approved validated chart source(s) |
| `chart_load_proof_gate` | `pass` | proofs=1, latest=passed, chart=am, accounts=101, taxes=4, missing_required=0, rollback_confirmed=true, pos_receivable=1310 |
| `chart_accountant_approval_packet_gate` | `pass` | packets=1, blocked=1, ready=0, applied=0, accountant_approved=0, cpa_approved=0, tax_mapping_approved=0, accounts=92, taxes=4, missing_required=0, non_digit=0, non_4_digit=0, duplicate=0, account_delta=0, tax_delta=0, journal_posting=false |
| `chart_replacement_checklist_gate` | `pass` | rows=1, development_proven=1, production_ready=0, proof=passed, packet=blocked, accounts=101, taxes=4, template_accounts=92, template_taxes=4, missing_required=0, pos_receivable=1310, rollback=true, account_delta=0, tax_delta=0, journal_posting=false, next=accountant_approval |
| `tax_report_mapping_catalog` | `pass` | mappings=11, active=11, vat=6, profit_tax=4, employee_income_tax=1, metadata_only=11, tax_template_id_rows=7, account_code_rows=11 |
| `tax_report_cpa_approval_gate` | `blocked` | required=11, approved=0, needs_review=11, account_report_implemented=0, blocks_production=11 |
| `tax_return_audit_only_gate` | `pass` | return_models=1, line_models=1, safety_fields=3, filed_state_options=0, returns=0, reviewed=0, unblocked=0, filing_attempted=0, report_actions=3, report_templates=3, wizard_actions=3, wizard_views=3 |
| `einvoice_local_generator_gate` | `pass` | documents=0, operator_upload_rows=0, document_models=1, line_models=1, ubl_models=1, safety_fields=6, unblocked=0, src_attempted=0, pki_attempted=0, provider_upload_attempted=0, wizard_actions=1, wizard_views=1, safe_access_rules=1 |
| `ai_rag_source_approval_packet_gate` | `pass` | packets=4, sources=4, blocked=4, ready_for_source_update=0, applied=0, owner_approved=0, legal_approved=0, robots_allowed=0, storage_enabled=0, crawl_policy_enabled=0, index_policy_enabled=0, source_write_applied=0, crawl_attempted=0, index_attempted=0, model_calls_attempted=0 |
| `ai_rag_ingestion_checklist_gate` | `pass` | rows=4, sources=4, packet_rows=4, missing_packets=0, safe_to_ingest=0, blocked=4, owner_next=4, source_write_applied=0, crawl_allowed=0, index_allowed=0, unsafe_attempts_clean=True |
| `ai_rag_activation_gate` | `blocked` | sources ready=0, embedding ready=0, generation ready=0, model calls allowed=0 |
| `ai_copilot_request_gate` | `pass` | requests=1, blocked=1, ready=0, latest=blocked, latest ready sources=0, embedding=0, generation=0, model_call=false, crawl=false, index=false, accounting_mutation=false, journal_posting=false, filing=false |
| `ai_copilot_guardrail_proof_gate` | `pass` | proofs=1, passed=1, latest_id=2, latest=passed, language=hy, request_state=blocked, named_sources=4, backends=10, ready_sources=0, ready_embedding=0, ready_generation=0, official_order=true, blocked_refusal=true, cleanup=true, deltas_clean=True, safety_clean=True |
| `ai_provider_policy_gate` | `pass` | policies=1, blocked=1, metadata_ready=0, activation_ready=0, latest=blocked, source_policy=blocked, backend_policy=blocked, ready sources=0, embedding=0, generation=0, enterprise=0, crawl=false, index=false, model_call=false, credentials_stored=false, accounting_mutation_allowed=false, journal_posting_allowed=false, filing_allowed=false |
| `ai_rag_sample_pipeline_proof_gate` | `pass` | proofs=2, passed=2, latest_id=5, latest=passed, embedding=Metric-AI/armenian-text-embeddings-2-base, generation=Tweeties/tweety-7b-armenian-v24a, temp_sources=3, temp_backends=2, temp_snippets=3, retrieved=3, request_ready=true, official_first=true, cleanup=true, deltas_clean=True, safety_clean=True, persistent_snippets=0 |
| `external_finance_source_intake_gate` | `blocked` | intakes=0, ready_for_profile=0, profile_created=0, missing_answers=0 |
| `external_finance_source_question_gate` | `pass` | questions=17, active=17, required=13, blocking=13, all_family=13, family_specific_families=4, required_keys=13, required_fields=13 |
| `external_finance_answer_template_gate` | `pass` | templates=4, active=4, families=4, both_mode=4, min_questions=14, min_required=13, min_blocking=13, min_family_guidance=1 |
| `external_finance_onboarding_package_gate` | `pass` | packages=4, active=4, families=4, both_mode=4, ready=4, min_questions=14, min_required=13, min_blocking=13, min_family_guidance=1, min_tb_headers=8, min_gl_headers=10, starter_csv=4, unsafe_packages=0 |
| `external_finance_answer_import_wizard_gate` | `pass` | models=1, views=1, actions=1, safe_access_rules=1 |
| `external_finance_file_header_preflight_wizard_gate` | `pass` | models=1, views=1, actions=1, safe_access_rules=1 |
| `external_finance_file_sample_preflight_wizard_gate` | `pass` | models=1, views=1, actions=1, safe_access_rules=1 |
| `external_finance_import_wizard_guard_gate` | `pass` | method=True, flush=True, checklist=True, tb_guard=True, gl_guard=True, default_aliases=True/True, tests_registered=True, blocked_tests=True/True, approved_intake_test=True, alias_tests=True/True |
| `external_finance_source_intake_approval_wizard_gate` | `pass` | models=1, views=1, actions=1, safe_access_rules=1 |
| `external_finance_source_intake_proof_gate` | `pass` | proofs=2, latest=passed, cleanup=true, journal_posting=false, templates=4, temp_intakes=4, owner_approved=4, ready_for_profile=4, profile_created=4, missing_answers=0, temp_profiles=4, profiles_with_maps=4, column_maps=393, tb_maps=151, gl_maps=242, unsafe=0, cleanup_deltas_clean=True |
| `external_finance_daily_checklist_proof_gate` | `pass` | proofs=2, latest=passed, cleanup=true, journal_posting=false, temp_profiles=5, temp_intakes=4, checklist_rows=4, complete_answers=1, owner_review=1, import_first=2, safe_to_import=2, package_backed=4, unsafe=0, intake_states=1/1/1/1, cleanup_deltas_clean=True |
| `external_finance_source_record_blocker_proof_gate` | `pass` | proofs=1, latest=passed, cleanup=true, journal_posting=false, profiles=4, checklist_rows=4, collect_answers=4, complete_answers=0, owner_review=0, import_first=0, import_due=0, review_summary=0, ready=0, operator_actions=4, other_actions=0, package_backed=4, unsafe=0, source_intakes=0, freshness=4/0/0, cleanup_deltas_clean=True |
| `external_finance_sample_pipeline_proof_gate` | `pass` | proofs=2, latest=passed, cleanup=true, journal_posting=false, temp_profiles=2, temp_runs=3, temp_batches=3, temp_lines=20, tb_reports=14, gl_reports=6, summary=19, ready=2, balance_sheet=8, p_l=4, analysis=20, ratios=6, trends=30, cleanup_deltas_clean=True |
| `external_finance_statement_package_proof_gate` | `pass` | external_source_only=true, statements=true, presentation=true, analysis=true, ratios=true, trends=true, dashboard=true, assets=10000, liabilities=1500, current_result=2500, equity_with_result=8500, balance_gap=0, current_ratio=4.666666666666667, debt_to_equity=0.17647058823529413, net_profit_margin=0.8333333333333334, dashboard_ready=2, trend_previous=10, trend_delta=8 |
| `bank_statement_import_lane` | `pass` | profiles=3, active=3, camt=1, mt940=1, csv=1, runs=0, lines=0, matches=0 |
| `release_manifest_snapshot_gate` | `pass` | snapshots=36, latest=94, state=draft, version=0.1.0, modules=9, line_rows=9, aligned=9, mismatches=0, missing_filesystem=0, tests=163, files=189, loc=19271, account_move_delta=0, account_delta=0, tax_delta=0 |
| `operator_checklist_owner_question_gate` | `pass` | items=8, open=8, in_progress=0, blocked=0, done=0, high_priority=7, chart=1, tax=1, e_invoice=1, external_finance=2, ai=2, oca=1, target_l10n_am=8 |
| `operator_checklist_answer_request_gate` | `pass` | items=8, answer_requests=8, with_gate=8, with_evidence=8, with_completion=8, min_answer_keys=8, unsafe=0, external_first_source=1, actions=1 |
| `operator_answer_intake_preview_gate` | `pass` | models=2, views=4, actions=2, safe_access=2, previews=0, ready=0, missing_answers=0, missing_evidence=0, invalid_json=0, unsafe=0, latest=none |
| `operator_answer_bundle_gate` | `pass` | models=3, views=6, actions=2, safe_access=3, bundles=3, lines=24, latest_items=8, latest_open=8, latest_high=7, latest_keys=79, latest_evidence=8, latest_gates=8, template_stored=true, filled_bodies=false, unsafe=0 |
| `operator_answer_bundle_intake_preview_gate` | `pass` | models=2, views=4, actions=2, safe_access=2, previews=2, ready=2, operator_ready=0, synthetic_ready=2, legacy_ready=0, unclassified=0, missing_items=0, missing_answers=0, missing_evidence=0, invalid_json=0, latest=ready_for_review, latest_source=synthetic_proof, latest_items=8, latest_matched=8, latest_keys=79, latest_answered=79, latest_missing=0, latest_evidence=8, unsafe=0 |
| `operator_answer_bundle_operator_evidence_gate` | `blocked` | operator_ready=0, synthetic_ready=2, legacy_ready=0, latest=ready_for_review, latest_source=synthetic_proof, required=ready_for_review operator_supplied bundle preview |
| `operator_dashboard_rollup_gate` | `pass` | models=1, views=3, actions=1, read_only_access=1, rows=1, items=8, answer_requests=8, answer_keys=79, gates=8, bundles=3, ready_previews=2, operator_ready=0, synthetic_ready=2, owner_evidence_ready=false, readiness=synthetic_proof_only, unsafe=0/0, answer_body_stored=false |
| `operator_notification_rollup_gate` | `pass` | models=1, views=3, actions=1, read_only_access=1, rows=1, open=8, high=7, overdue=0, due_soon=0, no_due=8, answer_requests=8, external_first_source=1, gates=8, status=collect_answers, unsafe=0, sends_email=false, creates_activity=false, clears_owner_gate=false |
| `operator_decision_board_gate` | `pass` | models=1, views=3, actions=1, read_only_access=1, rows=6, blocked=6, evidence_ready=0, answer_keys=60, blocked_gates=10, related_items=8, open_related_items=8, first_source_evidence=1, chart_replacement_evidence=1, rag_policy_evidence=1, tax_einvoice_evidence=1, expected_keys=6, unsafe=0, statuses=first_external_source:blocked,chart_approval:blocked,enterprise_ai_path:blocked,rag_source_policy:blocked,tax_einvoice_scope:blocked,answer_body_storage:blocked |
| `operator_evidence_handoff_gate` | `pass` | models=1, views=3, actions=1, read_only_access=1, rows=8, answer_keys=79, private_refs=8, needs_bundle=0, needs_operator_bundle=8, single_ready=0, operator_ready=0, latest_bundle_rows=8, operator_ready_previews=0, synthetic_ready_previews=1, unsafe=0, statuses=needs_operator_bundle:8 |
| `external_finance_source_of_record_lane` | `pass` | profiles=4, column maps=393, runs=0, confirmed batches=0, journal posting enabled=0 |
| `external_finance_freshness_gate` | `blocked` | source-of-record profiles=4, current=0, missing=4, stale=0 |
| `external_finance_reporting_readiness_gate` | `blocked` | rows=4, ready=0, missing_source=4, stale_source=0, missing_summary=0 |
| `external_finance_statement_consumer_gate` | `blocked` | reporting_ready=0, balance_sheet_rows=0, profit_loss_rows=0 |
| `external_finance_balance_sheet_presentation_gate` | `blocked` | reporting_ready=0, balance_sheet_presentation_rows=0 |
| `external_finance_analysis_metric_gate` | `blocked` | reporting_ready=0, financial_analysis_metric_rows=0 |
| `external_finance_ratio_gate` | `blocked` | reporting_ready=0, financial_ratio_rows=0 |
| `external_finance_trend_gate` | `blocked` | reporting_ready=0, financial_trend_rows=0 |
| `external_finance_dashboard_cron_gate` | `pass` | source-of-record profiles=4, dashboard_rows=4, freshness_cron_rows=1 |
| `external_finance_first_source_request_gate` | `pass` | source-of-record profiles=4, rows=4, collect_answers=4, complete_answers=0, owner_review=0, import_ready=0, packaged=4, template_backed=4, unsafe=0, min_required=13, min_blocking=13, min_tb_headers=8, min_gl_headers=10, source_intakes=0 |
| `external_finance_daily_import_checklist_gate` | `pass` | source-of-record profiles=4, rows=4, collect_answers=4, answer_needed=4, import_needed=0, safe_to_import=0, owner_review=0, unsafe=0, packaged=4, source_intakes=0 |
| `odoo_upstream_release_channel_gate` | `pass` | exists=True, disk_matches_shape=True, status=pass, tracked=19.0, synced=True, latest_release_note=19.3, latest_saas=saas-19.4, saas_watch=True, source_docs=True, safety=True, path=odoo-armenia-upstream-release-channel-latest.json |
| `reference_localization_catalog_gate` | `pass` | exists=True, disk_matches_shape=True, schema=odoo_armenia_reference_localization_catalog.v1, references=6/6, armenia=5/5, alignment=14/14, safety=True, path=odoo-armenia-reference-localization-catalog-latest.json |
| `odoo_product_surface_catalog_gate` | `pass` | exists=True, disk_matches_shape=True, schema=odoo_armenia_product_surface_catalog.v1, status=pass, modules=650, installable=648, apps=34, domains=20, l10n=221, accounting_l10n=207, custom_areas=8/8, native_ai=0, safety=True, path=odoo-armenia-product-surface-catalog-latest.json |
| `owner_decision_packet_gate` | `pass` | exists=True, disk_matches_shape=True, generated_decisions=6, generated_blocked=6, disk_decisions=6, disk_blocked=6, missing_gate_decisions=0, path=odoo-armenia-owner-decision-packet-latest.json |
| `owner_answer_template_gate` | `pass` | exists=True, disk_matches_shape=True, generated_decisions=6, generated_answer_keys=60, disk_decisions=6, disk_answer_keys=60, filled_answers=0, path=odoo-armenia-owner-answer-template-latest.json |
| `operator_evidence_bundle_template_gate` | `pass` | exists=True, disk_matches_shape=True, generated_items=8, generated_answer_keys=79, disk_items=8, disk_answer_keys=79, filled_answers=0, source_kind=operator_supplied, path=odoo-armenia-operator-evidence-bundle-template-latest.json |
| `operator_evidence_bundle_validation_gate` | `pass` | exists=True, disk_matches_shape=True, status=missing_answers, source_kind=operator_supplied, expected_items=8, matched_items=8, answer_keys=79, answered=0, missing_keys=79, evidence=0, operator_evidence_ready=False, first_source_operator_answered=0, first_source_intake_answered=0, first_source_intake_required=13, first_source_ready=False, path=odoo-armenia-operator-evidence-bundle-validation-latest.json |
| `first_source_answer_packet_gate` | `pass` | exists=True, disk_matches_shape=True, answer_keys=20, source_intake_required=13, direct_overlap=13, missing_from_operator=0, filled_answers=0, source_kind=operator_supplied, path=odoo-armenia-first-source-answer-packet-latest.json |
| `first_source_answer_validation_gate` | `pass` | exists=True, disk_matches_shape=True, status=missing_answers, answered=0/20, source_intake_answered=0/13, evidence_present=False, approval_phrase_present=False, source_ready=False, owner_review_ready=False, path=odoo-armenia-first-source-answer-validation-latest.json |
| `ai_hf_model_catalog_gate` | `pass` | exists=True, disk_matches_shape=True, status=pass, required_present=2/2, live_verified=2/2, live_check=True, unsafe_backends=0, network_enabled=0, model_calls_enabled=0, safety=True, path=odoo-armenia-ai-hf-model-catalog-latest.json |
| `ai_bridge_fallback_catalog_gate` | `pass` | exists=True, disk_matches_shape=True, schema=odoo_armenia_ai_bridge_fallback_catalog.v1, status=pass, enterprise=True, ate2=True, generation=True, sources=4/4, unsafe_backends=0, unsafe_sources=0, unsafe_packets=0, code_ready=True, safety=True, path=odoo-armenia-ai-bridge-fallback-catalog-latest.json |
| `ai_copilot_path_answer_packet_gate` | `pass` | exists=True, disk_matches_shape=True, answer_keys=8, blocking_gates=1, filled_answers=0, source_kind=operator_supplied, path=odoo-armenia-ai-copilot-path-answer-packet-latest.json |
| `ai_copilot_path_answer_validation_gate` | `pass` | exists=True, disk_matches_shape=True, status=missing_answers, answered=0/8, enterprise_answered=0/6, community_answered=0/5, fallback_models=0/2, evidence_present=False, owner_provider_ready=False, enterprise_ready=False, community_ready=False, activation_ready=False, production_ready=False, path=odoo-armenia-ai-copilot-path-answer-validation-latest.json |
| `rag_source_policy_answer_packet_gate` | `pass` | exists=True, disk_matches_shape=True, answer_keys=10, blocking_gates=1, filled_answers=0, source_kind=operator_supplied, path=odoo-armenia-rag-source-policy-answer-packet-latest.json |
| `rag_source_policy_answer_validation_gate` | `pass` | exists=True, disk_matches_shape=True, status=missing_answers, answered=0/10, source_approval_answered=0/5, rag_policy_answered=0/8, named_sources=0/4, policy_statuses=0/4, evidence_present=False, owner_legal_ready=False, activation_ready=False, production_ready=False, path=odoo-armenia-rag-source-policy-answer-validation-latest.json |
| `rag_source_approval_review_package_gate` | `pass` | exists=True, disk_matches_shape=True, schema=odoo_armenia_rag_source_approval_review_package.v1, review=pass, production=blocked_pending_owner_legal_source_policy, sources=4/4, packets=4, owner_pending=4, legal_pending=4, robots_pending=4, metadata_only=4, crawl_index_disabled=4/4, crawl_index_allowed=0/0, unsafe=0, validation=missing_answers, blockers=7, safety=True, path=odoo-armenia-rag-source-approval-review-package-latest.json |
| `chart_replacement_review_package_gate` | `pass` | exists=True, disk_matches_shape=True, schema=odoo_armenia_chart_replacement_review_package.v1, review=pass, production=blocked_pending_accountant_review, accounts=92, groups=24, tax_groups=4, taxes=4, fiscal_positions=2, required_accounts=10/10, required_taxes=2/2, hy_names=0/92, blockers=5, safety=True, path=odoo-armenia-chart-replacement-review-package-latest.json |
| `chart_approval_answer_packet_gate` | `pass` | exists=True, disk_matches_shape=True, answer_keys=7, blocking_gates=1, filled_answers=0, source_kind=operator_supplied, path=odoo-armenia-chart-approval-answer-packet-latest.json |
| `chart_approval_answer_validation_gate` | `pass` | exists=True, disk_matches_shape=True, status=missing_answers, answered=0/7, chart_review_answered=0/7, source_reference_answered=0/5, evidence_present=False, accountant_ready=False, production_ready=False, path=odoo-armenia-chart-approval-answer-validation-latest.json |
| `tax_einvoice_answer_packet_gate` | `pass` | exists=True, disk_matches_shape=True, answer_keys=9, blocking_gates=1, filled_answers=0, source_kind=operator_supplied, path=odoo-armenia-tax-einvoice-answer-packet-latest.json |
| `tax_einvoice_answer_validation_gate` | `pass` | exists=True, disk_matches_shape=True, status=missing_answers, answered=0/9, tax_mapping_answered=0/7, src_answered=0/5, evidence_present=False, cpa_src_ready=False, production_ready=False, path=odoo-armenia-tax-einvoice-answer-validation-latest.json |
| `answer_body_storage_policy_answer_packet_gate` | `pass` | exists=True, disk_matches_shape=True, answer_keys=6, blocking_gates=1, filled_answers=0, source_kind=operator_supplied, path=odoo-armenia-answer-body-storage-policy-answer-packet-latest.json |
| `answer_body_storage_policy_answer_validation_gate` | `pass` | exists=True, disk_matches_shape=True, status=missing_answers, answered=0/6, storage_policy_answered=0/6, private_storage_answered=0/6, evidence_present=False, storage_ready=False, private_storage_ready=False, operator_evidence_ready=False, production_ready=False, path=odoo-armenia-answer-body-storage-policy-answer-validation-latest.json |
| `focused_owner_answer_packet_coverage_gate` | `pass` | exists=True, disk_matches_shape=True, coverage_complete=True, covered_decisions=6/6, matched_keys=60/60, missing_decisions=0, missing_keys=0, extra_keys=0, side_effects=0/0, operator_bundle_ready=False, production_ready=False, path=odoo-armenia-focused-owner-answer-packet-coverage-latest.json |
| `first_source_bundle_bridge_gate` | `pass` | exists=True, disk_matches_shape=True, status=missing_answers, matched=20/20, missing_from_bundle=0, extra_bundle_keys=0, source_intake_answered=0/13, can_populate=True, bundle_item_ready=False, full_bundle_ready=False, path=odoo-armenia-first-source-bundle-bridge-latest.json |
| `first_source_intake_projection_gate` | `pass` | exists=True, disk_matches_shape=True, status=missing_answers, schema=odoo_armenia_external_source_intake_answers.v1, source_intake_answered=0/13, target_fields=13, candidate_templates=4, candidate_shape_ready=True, required_projection_ready=True, selected_payload_ready=False, source_intake_creation_ready=False, path=odoo-armenia-first-source-intake-projection-latest.json |
| `external_first_source_import_review_package_gate` | `pass` | exists=True, disk_matches_shape=True, schema=odoo_armenia_external_first_source_import_review_package.v1, review=pass, production=blocked_pending_first_source_answers_and_owner_approval, families=4/4, trial_balance=4/4, general_ledger=4/4, no_posting=4/4, source_of_record=pass, answers=0/20, source_intake=0/13, projection=True, selected_ready=False, blockers=6, safety=True, path=odoo-armenia-external-first-source-import-review-package-latest.json |
| `external_finance_source_adapter_catalog_gate` | `pass` | exists=True, disk_matches_shape=True, schema=odoo_armenia_external_source_adapter_catalog.v1, families=4/4, trial_balance=4/4, general_ledger=4/4, unsafe_profiles=0, safety=True, path=odoo-armenia-external-source-adapter-catalog-latest.json |
| `external_finance_source_of_record_catalog_gate` | `pass` | exists=True, disk_matches_shape=True, schema=odoo_armenia_external_source_of_record_catalog.v1, status=pass, profiles=4/4, adapter=4/4, trial_balance=4/4, general_ledger=4/4, questions=11/11, views=12/12, menus=13/13, tests=4/4, unsafe_profiles=0, safety=True, path=odoo-armenia-external-source-of-record-catalog-latest.json |
| `external_finance_file_header_preflight_gate` | `pass` | exists=True, disk_matches_shape=True, schema=odoo_armenia_external_file_header_preflight.v1, packages=4, starter_ready=8/8, negative_blocked=2/2, all_starter_headers_ready=True, safety=True, path=odoo-armenia-external-file-header-preflight-latest.json |

## Upstream

- Local branch: `19.0`
- Local head: `8ee78c39f48b2f501a45cdfffca76b23d8656a51`
- Remote `origin/19.0`: `8ee78c39f48b2f501a45cdfffca76b23d8656a51`
- Synchronized: `true`
- Upstream add-ons: `626` total, `221` `l10n_*`
- Module catalog: `650` upstream modules, `221` `l10n_*`, `207` accounting localizations, generated `2026-07-04T04:13:35.357399+00:00`
- Release channel proof: status `pass`, tracked `19.0`, synced `True`, latest release-note page `19.3`, latest SaaS branch `saas-19.4`, SaaS watch `True`, disk shape matches `True`, path `odoo-armenia-upstream-release-channel-latest.json`
- Reference localization catalog: references `6` / `6`, Armenia modules `5` / `5`, alignment `14` / `14`, safety `True`, disk shape matches `True`, path `odoo-armenia-reference-localization-catalog-latest.json`
- Product surface catalog: status `pass`, modules `650`, installable `648`, apps `34`, domains `20`, localizations `221`, accounting localizations `207`, Armenia areas `8` / `8`, Community native AI modules `0`, safety `True`, disk shape matches `True`, path `odoo-armenia-product-surface-catalog-latest.json`

## Live Modules

| Module | State | Version |
| --- | --- | --- |
| `account` | `installed` | `19.0.1.4` |
| `l10n_am` | `installed` | `19.0.0.2.5` |
| `l10n_am_ai` | `installed` | `19.0.0.8.0` |
| `l10n_am_bank_import` | `installed` | `19.0.0.1.1` |
| `l10n_am_demo` | `installed` | `19.0.0.1.0` |
| `l10n_am_einvoice` | `installed` | `19.0.0.1.1` |
| `l10n_am_external_finance` | `installed` | `19.0.0.18.1` |
| `l10n_am_oc` | `installed` | `19.0.0.15.0` |
| `l10n_am_release` | `installed` | `19.0.0.1.0` |
| `l10n_am_tax` | `installed` | `19.0.0.1.1` |

## Gates

- Chart development template files: `92` accounts, `24` groups, `4` tax groups, `4` taxes, `2` fiscal positions.
- Chart development integrity: duplicate code groups `0`, non-digit codes `0`, non-4-digit codes `0`, required accounts `10/10`, required taxes `2/2`, required families `6/6`, group overlaps `0`, tax-country mismatches `0`.
- Chart source candidates: `0` total, `0` accountant-approved validated.
- Chart load proof: `1` proof records, latest `passed`, chart `am`, accounts `101`, taxes `4`, missing required codes `0`, rollback confirmed `true`.
- Chart approval packets: `1` total, blocked `1`, ready `0`, applied `0`, latest `blocked`, accounts `92`, taxes `4`, missing required codes `0`, account delta `0`, tax delta `0`, journal posting `false`.
- Chart replacement checklist: `1` rows, development proven `1`, production ready `0`, proof `passed`, packet `blocked`, accounts/taxes `101`/`4`, POS receivable `1310`, rollback `true`, accounting deltas `0`/`0`, next `accountant_approval`.
- Chart replacement review package: review `pass`, production `blocked_pending_accountant_review`, accounts `92`, groups `24`, taxes `4`, required accounts `10` / `10`, required taxes `2` / `2`, Armenian account names `0` / `92`, blockers `5`, safety `True`, disk shape matches `True`, path `odoo-armenia-chart-replacement-review-package-latest.json`.
- Tax report mappings: `11` total, `6` VAT, `4` profit tax, `1` employee withholding, `11` needs CPA review, `0` approved, native account reports implemented `0`.
- Tax return audit-only module: return models `1`, line models `1`, safety fields `3`, filed state options `0`, report actions `3`, report templates `3`, wizard actions `3`, wizard views `3`, unblocked rows `0`, filing attempted rows `0`.
- E-invoice local generator: document models `1`, UBL generator models `1`, safety fields `6`, documents `0`, operator-upload rows `0`, unblocked rows `0`, SRC attempts `0`, PKI attempts `0`, provider-upload attempts `0`, wizard actions `1`, safe access rules `1`.
- AI sources: `4` total, `0` ready, crawl allowed `0`, index allowed `0`.
- AI RAG source approval packets: `4` total, `4` sources, blocked `4`, ready for source update `0`, applied `0`, source writes applied `0`, crawl attempted `0`, index attempted `0`, model calls attempted `0`.
- AI RAG ingestion checklist: `4` rows, `4` sources, packet rows `4`, safe `0`, blocked `4`, owner next `4`, crawl/index allowed `0`/`0`, model calls attempted `0`, journal posting `0`.
- AI backends: `10` total, `0` ready, model calls allowed `0`.
- AI Hugging Face model catalog: status `pass`, required present `2` / `2`, live verified `2` / `2`, live check `True`, unsafe backends `0`, disk shape matches `True`, path `odoo-armenia-ai-hf-model-catalog-latest.json`.
- AI bridge/fallback catalog: status `pass`, Enterprise backend `True`, ATE-2 `True`, Armenian generation `True`, source domains `4` / `4`, unsafe backends `0`, code ready `True`, safety `True`, disk shape matches `True`, path `odoo-armenia-ai-bridge-fallback-catalog-latest.json`.
- RAG source approval review package: review `pass`, production `blocked_pending_owner_legal_source_policy`, sources `4` / `4`, packets `4`, owner/legal pending `4` / `4`, robots pending `4`, metadata-only `4`, crawl/index disabled `4` / `4`, unsafe `0`, validation `missing_answers`, blockers `7`, safety `True`, disk shape matches `True`, path `odoo-armenia-rag-source-approval-review-package-latest.json`.
- AI copilot requests: `1` total, latest `blocked`, ready sources `0`, embedding `0`, generation `0`, model call attempted `false`, crawl attempted `false`, index attempted `false`, accounting mutation attempted `false`, journal posting attempted `false`, filing attempted `false`.
- AI copilot guardrail proof: `1` proof records, latest `passed`, id `2`, language `hy`, request state `blocked`, named sources `4`, backends `10`, official source order `true`, blocked refusal `true`, cleanup `true`, model call attempted `false`, journal posting `false`.
- AI provider policies: `1` total, latest `blocked`, source policy `blocked`, backend policy `blocked`, ready sources `0`, embedding `0`, generation `0`, enterprise `0`, crawl attempted `false`, index attempted `false`, model call attempted `false`, credentials stored `false`, accounting mutation allowed `false`, journal posting allowed `false`, filing allowed `false`.
- AI RAG sample proof: `2` proof records, latest `passed`, id `5`, embedding `Metric-AI/armenian-text-embeddings-2-base`, generation `Tweeties/tweety-7b-armenian-v24a`, temp sources `3`, temp backends `2`, temp snippets `3`, retrieved `3`, request ready `true`, official first `true`, cleanup `true`, model call attempted `false/false`, journal posting `false`.
- External source intake: `0` intake packets, `0` ready for profile, `0` profile created, `0` missing answers.
- External source questions: `17` total, `13` required, `13` blocking, family-specific coverage `4` families.
- External answer templates: `4` total, `4` active, source-family coverage `4`, minimum questions `14`, minimum required `13`.
- External onboarding packages: `4` total, `4` active, ready `4`, source-family coverage `4`, minimum questions `14`, minimum required `13`, TB headers `8`, GL headers `10`, starter CSV packages `4`, unsafe packages `0`.
- External source adapter catalog: schema `odoo_armenia_external_source_adapter_catalog.v1`, ready families `4` / `4`, TB coverage `4` / `4`, GL coverage `4` / `4`, unsafe profiles `0`, safety `True`, disk shape matches `True`, path `odoo-armenia-external-source-adapter-catalog-latest.json`.
- External source-of-record catalog: status `pass`, profiles `4` / `4`, adapter `4` / `4`, TB `4` / `4`, GL `4` / `4`, questions `11` / `11`, views `12` / `12`, tests `4` / `4`, unsafe profiles `0`, safety `True`, disk shape matches `True`, path `odoo-armenia-external-source-of-record-catalog-latest.json`.
- External file header preflight: schema `odoo_armenia_external_file_header_preflight.v1`, packages `4`, starter headers ready `8` / `8`, negative controls blocked `2` / `2`, all starter headers ready `True`, safety `True`, disk shape matches `True`, path `odoo-armenia-external-file-header-preflight-latest.json`.
- External first source requests: `4` rows, collect-answer `4`, complete-answer `0`, owner-review `0`, import-ready `0`, package-backed `4`, template-backed `4`, unsafe `0`, min required `13`, min TB/GL headers `8`/`10`.
- External daily import checklist: `4` rows, collect-first-answers `4`, answer needed `4`, import needed `0`, safe to import `0`, owner review `0`, package-backed `4`, unsafe `0`.
- External answer import wizard: models `1`, views `1`, actions `1`, safe access rules `1`.
- External file header preflight wizard: models `1`, views `1`, actions `1`, safe access rules `1`.
- External file sample preflight wizard: models `1`, views `1`, actions `1`, safe access rules `1`.
- External import wizard guard: method `True`, checklist `True`, TB/GL wizard guards `True`/`True`, default aliases `True`/`True`, focused tests `True`/`True`/`True`/`True`/`True`.
- External source intake approval wizard: models `1`, views `1`, actions `1`, safe access rules `1`.
- External source intake proof: `2` proof records, latest `passed`, cleanup `true`, journal posting attempted `false`, templates `4`, temp intakes `4`, owner-approved `4`, profile-created `4`, temp profiles `4`, column maps `393`.
- External daily checklist proof: `2` proof records, latest `passed`, cleanup `true`, journal posting attempted `false`, temp profiles `5`, temp intakes `4`, checklist rows `4`, complete-answer rows `1`, owner-review rows `1`, import-first rows `2`, safe-to-import rows `2`.
- External source record blocker proof: `1` proof records, latest `passed`, cleanup `true`, journal posting attempted `false`, profiles `4`, checklist rows `4`, collect-answer rows `4`, owner-review rows `0`, import-first rows `0`, operator-action rows `4`, package-backed rows `4`, unsafe rows `0`.
- External sample pipeline proof: `2` proof records, latest `passed`, cleanup `true`, journal posting attempted `false`, TB report rows `14`, GL report rows `6`, statement summary rows `19`, reporting-ready rows `2`, Balance Sheet rows `8`, Profit and Loss rows `4`, analysis rows `20`, ratio rows `6`, trend rows `30`.
- External statement package proof values: external-source-only `true`, statements `true`, presentation `true`, analysis `true`, ratios `true`, trends `true`, dashboard `true`, assets `10000`, current result `2500`, balance gap `0`, current ratio `4.666666666666667`, dashboard ready rows `2`.
- Bank statement import: `3` profiles, `3` active, CAMT.052 `1`, MT940 `1`, CSV `1`, runs `0`, lines `0`, matches `0`.
- Release manifest snapshot: `36` snapshots, latest `draft`, version `0.1.0`, modules `9`, lines `9`, aligned `9`, mismatches `0`, missing filesystem `0`, tests `163`, files `189`, LOC `19271`, accounting deltas `0/0/0`.
- Operator checklist: `8` seeded owner-action items, open `8`, in progress `0`, blocked `0`, done `0`, high priority `7`, chart/tax/e-invoice `1/1/1`, external finance `2`, AI `2`, OCA `1`.
- Operator answer requests: `8` template-backed items, with gates `8`, with evidence `8`, with completion criteria `8`, min answer keys `8`, unsafe `0`, external first-source request `1`, actions `1`.
- Operator answer intake previews: models `2`, views `4`, actions `2`, safe access `2`, previews `0`, ready `0`, missing answers `0`, missing evidence `0`, invalid JSON `0`, unsafe `0`.
- Operator answer bundles: models `3`, views `6`, actions `2`, safe access `3`, bundles `3`, lines `24`, latest items `8`, latest keys `79`, latest evidence rows `8`, template stored `true`, filled answer bodies `false`, unsafe `0`.
- Operator bundle intake previews: models `2`, views `4`, actions `2`, safe access `2`, previews `2`, ready `2`, operator ready `0`, synthetic ready `2`, legacy ready `0`, unclassified `0`, missing items `0`, missing answers `0`, missing evidence `0`, invalid JSON `0`, latest `ready_for_review`, latest source `synthetic_proof`, unsafe `0`.
- Operator bundle owner evidence: operator-ready `0`, synthetic-ready `2`, latest source `synthetic_proof`; this stays blocked until a ready `operator_supplied` bundle preview exists.
- Operator dashboard rollup: rows `1`, answer requests `8`, answer keys `79`, bundles `3`, operator-ready previews `0`, synthetic-ready previews `2`, readiness `synthetic_proof_only`, owner evidence ready `false`, unsafe `0/0`, answer bodies stored `false`.
- Operator notification rollup: rows `1`, open `8`, overdue `0`, due soon `0`, no due `8`, answer requests `8`, status `collect_answers`, sends email `false`, creates activities `false`, clears owner gate `false`, unsafe `0`.
- Operator decision board: rows `6`, blocked `6`, evidence ready `0`, answer keys `60`, blocked gates `10`, open related items `8`, first-source evidence `1`, chart replacement evidence `1`, RAG policy evidence `1`, tax/e-invoice evidence `1`, unsafe `0`, statuses `first_external_source:blocked,chart_approval:blocked,enterprise_ai_path:blocked,rag_source_policy:blocked,tax_einvoice_scope:blocked,answer_body_storage:blocked`.
- Operator evidence handoff queue: rows `8`, answer keys `79`, private references `8`, latest bundle rows `8`, operator-ready previews `0`, synthetic-ready previews `1`, unsafe `0`, statuses `needs_operator_bundle:8`.
- Owner decision packet: generated decisions `6`, blocked `6`, disk shape matches `True`, path `odoo-armenia-owner-decision-packet-latest.json`.
- Owner answer template: generated decisions `6`, answer keys `60`, filled answers `0`, disk shape matches `True`, path `odoo-armenia-owner-answer-template-latest.json`.
- Operator evidence bundle template: generated items `8`, answer keys `79`, filled answers `0`, disk shape matches `True`, source kind `operator_supplied`, path `odoo-armenia-operator-evidence-bundle-template-latest.json`.
- Operator evidence bundle validation: status `missing_answers`, matched items `8` / `8`, answered keys `0` / `79`, missing keys `79`, operator evidence ready `False`, disk shape matches `True`, path `odoo-armenia-operator-evidence-bundle-validation-latest.json`.
- Operator first-source validation bridge: operator keys answered `0` / `20`, source-intake keys answered `0` / `13`, direct overlap `13`, ready for source answer import `False`, ready for owner approval review `False`.
- First-source answer packet: answer keys `20`, source-intake required `13`, direct overlap `13`, filled answers `0`, disk shape matches `True`, path `odoo-armenia-first-source-answer-packet-latest.json`.
- First-source answer validation: status `missing_answers`, answered `0` / `20`, source-intake answered `0` / `13`, evidence present `False`, approval phrase present `False`, source ready `False`, owner-review ready `False`, disk shape matches `True`, path `odoo-armenia-first-source-answer-validation-latest.json`.
- AI copilot path answer packet: answer keys `8`, blocking gates `1`, filled answers `0`, disk shape matches `True`, path `odoo-armenia-ai-copilot-path-answer-packet-latest.json`.
- AI copilot path answer validation: status `missing_answers`, answered `0` / `8`, enterprise answered `0` / `6`, community answered `0` / `5`, fallback models `0` / `2`, evidence present `False`, owner/provider ready `False`, enterprise ready `False`, community ready `False`, activation ready `False`, production ready `False`, disk shape matches `True`, path `odoo-armenia-ai-copilot-path-answer-validation-latest.json`.
- RAG source-policy answer packet: answer keys `10`, blocking gates `1`, filled answers `0`, disk shape matches `True`, path `odoo-armenia-rag-source-policy-answer-packet-latest.json`.
- RAG source-policy answer validation: status `missing_answers`, answered `0` / `10`, source approval answered `0` / `5`, RAG policy answered `0` / `8`, named sources `0` / `4`, policy statuses `0` / `4`, evidence present `False`, owner/legal ready `False`, activation ready `False`, production ready `False`, disk shape matches `True`, path `odoo-armenia-rag-source-policy-answer-validation-latest.json`.
- Chart approval answer packet: answer keys `7`, blocking gates `1`, filled answers `0`, disk shape matches `True`, path `odoo-armenia-chart-approval-answer-packet-latest.json`.
- Chart approval answer validation: status `missing_answers`, answered `0` / `7`, chart review answered `0` / `7`, source-reference answered `0` / `5`, evidence present `False`, accountant ready `False`, production ready `False`, disk shape matches `True`, path `odoo-armenia-chart-approval-answer-validation-latest.json`.
- Tax/e-invoice answer packet: answer keys `9`, blocking gates `1`, filled answers `0`, disk shape matches `True`, path `odoo-armenia-tax-einvoice-answer-packet-latest.json`.
- Tax/e-invoice answer validation: status `missing_answers`, answered `0` / `9`, tax mapping answered `0` / `7`, SRC answered `0` / `5`, evidence present `False`, CPA/SRC ready `False`, production ready `False`, disk shape matches `True`, path `odoo-armenia-tax-einvoice-answer-validation-latest.json`.
- Answer-body storage policy answer packet: answer keys `6`, blocking gates `1`, filled answers `0`, disk shape matches `True`, path `odoo-armenia-answer-body-storage-policy-answer-packet-latest.json`.
- Answer-body storage policy answer validation: status `missing_answers`, answered `0` / `6`, storage policy answered `0` / `6`, private storage answered `0` / `6`, evidence present `False`, storage ready `False`, private storage ready `False`, operator evidence ready `False`, production ready `False`, disk shape matches `True`, path `odoo-armenia-answer-body-storage-policy-answer-validation-latest.json`.
- Focused owner answer packet coverage: covered decisions `6` / `6`, matched keys `60` / `60`, missing decisions `0`, missing keys `0`, extra keys `0`, coverage complete `True`, operator bundle ready `False`, production ready `False`, disk shape matches `True`, path `odoo-armenia-focused-owner-answer-packet-coverage-latest.json`.
- First-source bundle bridge: status `missing_answers`, matched keys `20` / `20`, missing from bundle `0`, extra bundle keys `0`, can populate bundle item `True`, bundle item ready `False`, full bundle ready `False`, disk shape matches `True`, path `odoo-armenia-first-source-bundle-bridge-latest.json`.
- First-source intake projection: status `missing_answers`, schema `odoo_armenia_external_source_intake_answers.v1`, source-intake answered `0` / `13`, target fields `13`, candidate templates `4`, candidate shape ready `True`, required projection ready `True`, selected payload ready `False`, source-intake creation ready `False`, disk shape matches `True`, path `odoo-armenia-first-source-intake-projection-latest.json`.
- External first-source import review package: review `pass`, production `blocked_pending_first_source_answers_and_owner_approval`, source families `4` / `4`, TB/GL `4` / `4`, no-posting `4` / `4`, first-source answers `0` / `20`, source-intake answers `0` / `13`, projection `True`, selected ready `False`, blockers `6`, safety `True`, disk shape matches `True`, path `odoo-armenia-external-first-source-import-review-package-latest.json`.
- External finance: `4` source profiles, `393` column maps, `0` confirmed batches.
- External freshness: `4` source-of-record profiles, `0` current, `4` missing, `0` stale.
- External reporting readiness: `4` rows, `0` ready, `4` missing source, `0` stale source, `0` missing summary.
- External statement consumers: `0` balance-sheet rows, `0` profit-and-loss rows.
- External balance-sheet presentation: `0` presentation rows.
- External financial analysis: `0` metric rows.
- External financial ratios: `0` ratio rows.
- External financial trends: `0` trend rows.
- External finance dashboard/cron: `4` dashboard rows, `1` freshness cron rows.

## Safety

- This checker is read-only.
- It does not load charts, create accounts, post journals, crawl sources, index content, call models, stage files, or commit.
- `blocked` means the implementation is intentionally waiting on owner/accountant/legal approval, not that the dev stack is broken.
