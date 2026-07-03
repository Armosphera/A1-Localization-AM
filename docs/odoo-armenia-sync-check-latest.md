# Odoo Armenia Sync Check

Generated: 2026-07-03T21:40:15.438176+00:00
Overall status: `development_ready_blocked_by_owner_gates`

## Checks

| Check | Status | Detail |
| --- | --- | --- |
| `upstream_odoo_19_sync` | `pass` | local=b3b8e0fdba75554d9a550d876b199b81d4de46fe remote=b3b8e0fdba75554d9a550d876b199b81d4de46fe |
| `upstream_addons_inventory` | `pass` | 626 add-ons; 221 l10n_* add-ons |
| `odoo_module_catalog_gate` | `pass` | modules=650, l10n=221, accounting_l10n=207, custom=8/8, catalog_head=b3b8e0fdba75554d9a550d876b199b81d4de46fe, checker_head=b3b8e0fdba75554d9a550d876b199b81d4de46fe, deps_resolved=True, gates_pass=True |
| `custom_module_manifests` | `pass` | all expected custom manifests exist |
| `live_module_install_state` | `pass` | account and Armenia modules installed |
| `custom_module_version_alignment` | `pass` | live versions match custom manifests |
| `custom_tables_and_views` | `pass` | all expected custom tables/views exist |
| `chart_development_template_files` | `pass` | draft file accounts=92, groups=24, tax groups=4, taxes=4, fiscal positions=2 |
| `chart_development_integrity` | `pass` | duplicate_codes=0, non_digit=0, non_4_digit=0, required_accounts=10/10, required_taxes=2/2, required_families=6/6, group_overlaps=0, tax_country_mismatches=0, fiscal_positions=2 |
| `chart_accountant_approval_gate` | `blocked` | 0 accountant-approved validated chart source(s) |
| `chart_load_proof_gate` | `pass` | proofs=1, latest=passed, chart=am, accounts=101, taxes=4, missing_required=0, rollback_confirmed=true, pos_receivable=1310 |
| `chart_accountant_approval_packet_gate` | `pass` | packets=1, blocked=1, ready=0, applied=0, accountant_approved=0, cpa_approved=0, tax_mapping_approved=0, accounts=92, taxes=4, missing_required=0, non_digit=0, non_4_digit=0, duplicate=0, account_delta=0, tax_delta=0, journal_posting=false |
| `tax_report_mapping_catalog` | `pass` | mappings=11, active=11, vat=6, profit_tax=4, employee_income_tax=1, metadata_only=11, tax_template_id_rows=7, account_code_rows=11 |
| `tax_report_cpa_approval_gate` | `blocked` | required=11, approved=0, needs_review=11, account_report_implemented=0, blocks_production=11 |
| `tax_return_audit_only_gate` | `pass` | return_models=1, line_models=1, safety_fields=3, filed_state_options=0, returns=0, reviewed=0, unblocked=0, filing_attempted=0, report_actions=3, report_templates=3, wizard_actions=3, wizard_views=3 |
| `einvoice_local_generator_gate` | `pass` | documents=0, operator_upload_rows=0, document_models=1, line_models=1, ubl_models=1, safety_fields=6, unblocked=0, src_attempted=0, pki_attempted=0, provider_upload_attempted=0, wizard_actions=1, wizard_views=1, safe_access_rules=1 |
| `ai_rag_source_approval_packet_gate` | `pass` | packets=4, sources=4, blocked=4, ready_for_source_update=0, applied=0, owner_approved=0, legal_approved=0, robots_allowed=0, storage_enabled=0, crawl_policy_enabled=0, index_policy_enabled=0, source_write_applied=0, crawl_attempted=0, index_attempted=0, model_calls_attempted=0 |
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
| `external_finance_source_intake_approval_wizard_gate` | `pass` | models=1, views=1, actions=1, safe_access_rules=1 |
| `external_finance_source_intake_proof_gate` | `pass` | proofs=2, latest=passed, cleanup=true, journal_posting=false, templates=4, temp_intakes=4, owner_approved=4, ready_for_profile=4, profile_created=4, missing_answers=0, temp_profiles=4, profiles_with_maps=4, column_maps=393, tb_maps=151, gl_maps=242, unsafe=0, cleanup_deltas_clean=True |
| `external_finance_daily_checklist_proof_gate` | `pass` | proofs=2, latest=passed, cleanup=true, journal_posting=false, temp_profiles=5, temp_intakes=4, checklist_rows=4, complete_answers=1, owner_review=1, import_first=2, safe_to_import=2, package_backed=4, unsafe=0, intake_states=1/1/1/1, cleanup_deltas_clean=True |
| `external_finance_sample_pipeline_proof_gate` | `pass` | proofs=2, latest=passed, cleanup=true, journal_posting=false, temp_profiles=2, temp_runs=3, temp_batches=3, temp_lines=20, tb_reports=14, gl_reports=6, summary=19, ready=2, balance_sheet=8, p_l=4, analysis=20, ratios=6, trends=30, cleanup_deltas_clean=True |
| `external_finance_statement_package_proof_gate` | `pass` | external_source_only=true, statements=true, presentation=true, analysis=true, ratios=true, trends=true, dashboard=true, assets=10000, liabilities=1500, current_result=2500, equity_with_result=8500, balance_gap=0, current_ratio=4.666666666666667, debt_to_equity=0.17647058823529413, net_profit_margin=0.8333333333333334, dashboard_ready=2, trend_previous=10, trend_delta=8 |
| `bank_statement_import_lane` | `pass` | profiles=3, active=3, camt=1, mt940=1, csv=1, runs=0, lines=0, matches=0 |
| `release_manifest_snapshot_gate` | `pass` | snapshots=14, latest=58, state=draft, version=0.1.0, modules=8, line_rows=8, aligned=8, mismatches=0, missing_filesystem=0, tests=116, files=167, loc=14264, account_move_delta=0, account_delta=0, tax_delta=0 |
| `external_finance_source_of_record_lane` | `pass` | profiles=4, column maps=393, runs=0, confirmed batches=0, journal posting enabled=0 |
| `external_finance_freshness_gate` | `blocked` | source-of-record profiles=4, current=0, missing=4, stale=0 |
| `external_finance_reporting_readiness_gate` | `blocked` | rows=4, ready=0, missing_source=4, stale_source=0, missing_summary=0 |
| `external_finance_statement_consumer_gate` | `blocked` | reporting_ready=0, balance_sheet_rows=0, profit_loss_rows=0 |
| `external_finance_balance_sheet_presentation_gate` | `blocked` | reporting_ready=0, balance_sheet_presentation_rows=0 |
| `external_finance_analysis_metric_gate` | `blocked` | reporting_ready=0, financial_analysis_metric_rows=0 |
| `external_finance_ratio_gate` | `blocked` | reporting_ready=0, financial_ratio_rows=0 |
| `external_finance_trend_gate` | `blocked` | reporting_ready=0, financial_trend_rows=0 |
| `external_finance_dashboard_cron_gate` | `pass` | source-of-record profiles=4, dashboard_rows=4, freshness_cron_rows=1 |
| `external_finance_daily_import_checklist_gate` | `pass` | source-of-record profiles=4, rows=4, collect_answers=4, answer_needed=4, import_needed=0, safe_to_import=0, owner_review=0, unsafe=0, packaged=4, source_intakes=0 |

## Upstream

- Local branch: `19.0`
- Local head: `b3b8e0fdba75554d9a550d876b199b81d4de46fe`
- Remote `origin/19.0`: `b3b8e0fdba75554d9a550d876b199b81d4de46fe`
- Synchronized: `true`
- Upstream add-ons: `626` total, `221` `l10n_*`
- Module catalog: `650` upstream modules, `221` `l10n_*`, `207` accounting localizations, generated `2026-07-03T21:40:07.034322+00:00`

## Live Modules

| Module | State | Version |
| --- | --- | --- |
| `account` | `installed` | `19.0.1.4` |
| `l10n_am` | `installed` | `19.0.0.2.4` |
| `l10n_am_ai` | `installed` | `19.0.0.7.0` |
| `l10n_am_bank_import` | `installed` | `19.0.0.1.1` |
| `l10n_am_demo` | `installed` | `19.0.0.1.0` |
| `l10n_am_einvoice` | `installed` | `19.0.0.1.1` |
| `l10n_am_external_finance` | `installed` | `19.0.0.13.0` |
| `l10n_am_release` | `installed` | `19.0.0.1.0` |
| `l10n_am_tax` | `installed` | `19.0.0.1.1` |

## Gates

- Chart development template files: `92` accounts, `24` groups, `4` tax groups, `4` taxes, `2` fiscal positions.
- Chart development integrity: duplicate code groups `0`, non-digit codes `0`, non-4-digit codes `0`, required accounts `10/10`, required taxes `2/2`, required families `6/6`, group overlaps `0`, tax-country mismatches `0`.
- Chart source candidates: `0` total, `0` accountant-approved validated.
- Chart load proof: `1` proof records, latest `passed`, chart `am`, accounts `101`, taxes `4`, missing required codes `0`, rollback confirmed `true`.
- Chart approval packets: `1` total, blocked `1`, ready `0`, applied `0`, latest `blocked`, accounts `92`, taxes `4`, missing required codes `0`, account delta `0`, tax delta `0`, journal posting `false`.
- Tax report mappings: `11` total, `6` VAT, `4` profit tax, `1` employee withholding, `11` needs CPA review, `0` approved, native account reports implemented `0`.
- Tax return audit-only module: return models `1`, line models `1`, safety fields `3`, filed state options `0`, report actions `3`, report templates `3`, wizard actions `3`, wizard views `3`, unblocked rows `0`, filing attempted rows `0`.
- E-invoice local generator: document models `1`, UBL generator models `1`, safety fields `6`, documents `0`, operator-upload rows `0`, unblocked rows `0`, SRC attempts `0`, PKI attempts `0`, provider-upload attempts `0`, wizard actions `1`, safe access rules `1`.
- AI sources: `4` total, `0` ready, crawl allowed `0`, index allowed `0`.
- AI RAG source approval packets: `4` total, `4` sources, blocked `4`, ready for source update `0`, applied `0`, source writes applied `0`, crawl attempted `0`, index attempted `0`, model calls attempted `0`.
- AI backends: `10` total, `0` ready, model calls allowed `0`.
- AI copilot requests: `1` total, latest `blocked`, ready sources `0`, embedding `0`, generation `0`, model call attempted `false`, crawl attempted `false`, index attempted `false`, accounting mutation attempted `false`, journal posting attempted `false`, filing attempted `false`.
- AI copilot guardrail proof: `1` proof records, latest `passed`, id `2`, language `hy`, request state `blocked`, named sources `4`, backends `10`, official source order `true`, blocked refusal `true`, cleanup `true`, model call attempted `false`, journal posting `false`.
- AI provider policies: `1` total, latest `blocked`, source policy `blocked`, backend policy `blocked`, ready sources `0`, embedding `0`, generation `0`, enterprise `0`, crawl attempted `false`, index attempted `false`, model call attempted `false`, credentials stored `false`, accounting mutation allowed `false`, journal posting allowed `false`, filing allowed `false`.
- AI RAG sample proof: `2` proof records, latest `passed`, id `5`, embedding `Metric-AI/armenian-text-embeddings-2-base`, generation `Tweeties/tweety-7b-armenian-v24a`, temp sources `3`, temp backends `2`, temp snippets `3`, retrieved `3`, request ready `true`, official first `true`, cleanup `true`, model call attempted `false/false`, journal posting `false`.
- External source intake: `0` intake packets, `0` ready for profile, `0` profile created, `0` missing answers.
- External source questions: `17` total, `13` required, `13` blocking, family-specific coverage `4` families.
- External answer templates: `4` total, `4` active, source-family coverage `4`, minimum questions `14`, minimum required `13`.
- External onboarding packages: `4` total, `4` active, ready `4`, source-family coverage `4`, minimum questions `14`, minimum required `13`, TB headers `8`, GL headers `10`, starter CSV packages `4`, unsafe packages `0`.
- External daily import checklist: `4` rows, collect-first-answers `4`, answer needed `4`, import needed `0`, safe to import `0`, owner review `0`, package-backed `4`, unsafe `0`.
- External answer import wizard: models `1`, views `1`, actions `1`, safe access rules `1`.
- External source intake approval wizard: models `1`, views `1`, actions `1`, safe access rules `1`.
- External source intake proof: `2` proof records, latest `passed`, cleanup `true`, journal posting attempted `false`, templates `4`, temp intakes `4`, owner-approved `4`, profile-created `4`, temp profiles `4`, column maps `393`.
- External daily checklist proof: `2` proof records, latest `passed`, cleanup `true`, journal posting attempted `false`, temp profiles `5`, temp intakes `4`, checklist rows `4`, complete-answer rows `1`, owner-review rows `1`, import-first rows `2`, safe-to-import rows `2`.
- External sample pipeline proof: `2` proof records, latest `passed`, cleanup `true`, journal posting attempted `false`, TB report rows `14`, GL report rows `6`, statement summary rows `19`, reporting-ready rows `2`, Balance Sheet rows `8`, Profit and Loss rows `4`, analysis rows `20`, ratio rows `6`, trend rows `30`.
- External statement package proof values: external-source-only `true`, statements `true`, presentation `true`, analysis `true`, ratios `true`, trends `true`, dashboard `true`, assets `10000`, current result `2500`, balance gap `0`, current ratio `4.666666666666667`, dashboard ready rows `2`.
- Bank statement import: `3` profiles, `3` active, CAMT.052 `1`, MT940 `1`, CSV `1`, runs `0`, lines `0`, matches `0`.
- Release manifest snapshot: `14` snapshots, latest `draft`, version `0.1.0`, modules `8`, lines `8`, aligned `8`, mismatches `0`, missing filesystem `0`, tests `116`, files `167`, LOC `14264`, accounting deltas `0/0/0`.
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
