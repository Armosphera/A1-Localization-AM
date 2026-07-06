# Odoo Armenia Production Cutover Rehearsal Packet

Generated: `2026-07-05T18:03:39.005357+00:00`
Schema: `odoo_armenia_production_cutover_rehearsal_packet.v1`
Rehearsal status: `ready_for_post_approval_rehearsal`
Production status: `blocked_pending_accountant_cpa_and_current_armosphera_tb_gl`
Source sync overall: `development_ready_blocked_by_owner_gates`
Requirements: `11`
Active blockers: `9` / `9`
Evidence bundles: `3`
Phases: `6`
Commands/actions: `25` (`14` safe public refresh, `11` post-approval)
Negative controls: `10`
Source gates (filtered_nonvolatile_completion_gates): `186` pass, `9` blocked, `0` failed, `195` total
Full input sync gates: `186` pass, `9` blocked, `3` failed, `198` total
Excluded volatile gates: `3` present / `3` expected (`objective_completion_gap_audit_gate, production_cutover_rehearsal_packet_gate, goal_recommended_answer_synthesis_gate`)
External consumer proof rows: `0` available / `10` total; development engine `10`; missing rows `30`; clearable `0`
Can execute cutover now: `false`
Can clear gates from rehearsal: `false`
Decision: Cutover cannot run from this packet because accountant/CPA approvals and current Armosphera TB/GL evidence are still required; the external consumer proof snapshot has 0 available / 10 total rows and 30 missing.

## Preconditions

| Bundle | Gates | Evidence Items | Can Delegated Recommendation Supply It |
| --- | ---: | ---: | --- |
| Accountant chart approval bundle | `1` | `5` | `false` |
| CPA/SRC tax and e-invoice approval bundle | `1` | `5` | `false` |
| Armosphera current TB/GL bundle | `7` | `5` | `false` Proof rows: 0/10 available; development engine 10; missing 30. |

## External Consumer Proof Snapshot

- Query OK: `true`.
- Proof rows: `10`; linked gates: `7`; expected/current/missing rows: `30` / `0` / `30`.
- Available/development-engine/clearable/production-ready/unsafe: `0` / `10` / `0` / `0` / `0`.

| Proof | Gate | Consumer | Status | Dev Engine | Expected | Current | Missing |
| --- | --- | --- | --- | --- | ---: | ---: | ---: |
| `current_source_profiles` | `external_finance_freshness_gate` | `freshness` | `waiting_for_current_tb_gl` | `true` | `6` | `0` | `6` |
| `reporting_ready_profiles` | `external_finance_reporting_readiness_gate` | `reporting_readiness` | `waiting_for_current_tb_gl` | `true` | `6` | `0` | `6` |
| `statement_summary_rows` | `external_finance_reporting_readiness_gate` | `statement_summary` | `waiting_for_current_tb_gl` | `true` | `6` | `0` | `6` |
| `balance_sheet_rows` | `external_finance_statement_consumer_gate` | `balance_sheet` | `waiting_for_current_tb_gl` | `true` | `1` | `0` | `1` |
| `profit_loss_rows` | `external_finance_statement_consumer_gate` | `profit_loss` | `waiting_for_current_tb_gl` | `true` | `1` | `0` | `1` |
| `balance_sheet_presentation_rows` | `external_finance_balance_sheet_presentation_gate` | `balance_sheet_presentation` | `waiting_for_current_tb_gl` | `true` | `1` | `0` | `1` |
| `financial_analysis_metrics` | `external_finance_analysis_metric_gate` | `financial_analysis` | `waiting_for_current_tb_gl` | `true` | `1` | `0` | `1` |
| `financial_ratio_rows` | `external_finance_ratio_gate` | `financial_ratios` | `waiting_for_current_tb_gl` | `true` | `1` | `0` | `1` |
| `financial_trend_rows` | `external_finance_trend_gate` | `financial_trends` | `waiting_for_current_tb_gl` | `true` | `1` | `0` | `1` |
| `dashboard_ready_rows` | `external_finance_reporting_readiness_gate` | `dashboard` | `waiting_for_current_tb_gl` | `true` | `6` | `0` | `6` |

## Rehearsal Phases

| Phase | Status | Blockers | Can Execute Now | Exit Criteria |
| --- | --- | ---: | --- | ---: |
| Freeze and refresh public evidence | `safe_to_rehearse_now` | `0` | `true` | `2` |
| Accountant-approved chart activation review | `blocked_until_accountant_approval` | `1` | `false` | `4` |
| CPA/SRC tax and e-invoice review | `blocked_until_cpa_src_approval` | `1` | `false` | `4` |
| Private Armosphera TB/GL preflight and import review | `blocked_until_current_private_tb_gl_pair` | `7` | `false` | `4` |
| Community RAG policy activation review | `optional_policy_gated_activation` | `0` | `false` | `3` |
| Final sync and completion audit | `blocked_until_all_prior_gates_clear` | `9` | `false` | `3` |

## Command And Action Sequence

| Key | Phase | Kind | Execute Now | Requires Private Or Regulated Evidence | Command / Action |
| --- | --- | --- | --- | --- | --- |
| `refresh_sync_check` | `public_evidence_freeze` | `safe_command` | `true` | `false` | ./tools/odoo_armenia_sync_check.py --json-out docs/odoo-armenia-sync-check-latest.json --markdown-out docs/odoo-armenia-sync-check-latest.md |
| `refresh_goal_readiness_audit` | `public_evidence_freeze` | `safe_command` | `true` | `false` | ./tools/odoo_goal_readiness_audit_packet.py --sync-json docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-goal-readiness-audit-packet-latest.json --markdown-out docs/odoo-armenia-goal-readiness-audit-packet-latest.md |
| `refresh_objective_completion_gap_audit` | `public_evidence_freeze` | `safe_command` | `true` | `false` | ./tools/odoo_objective_completion_gap_audit.py --sync-json docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-objective-completion-gap-audit-latest.json --markdown-out docs/odoo-armenia-objective-completion-gap-audit-latest.md |
| `refresh_remaining_blocker_resolution_packet` | `public_evidence_freeze` | `safe_command` | `true` | `false` | ./tools/odoo_remaining_blocker_resolution_packet.py --sync-json docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-remaining-blocker-resolution-packet-latest.json --markdown-out docs/odoo-armenia-remaining-blocker-resolution-packet-latest.md |
| `refresh_remaining_blocker_intake_template` | `public_evidence_freeze` | `safe_command` | `true` | `false` | ./tools/odoo_remaining_blocker_evidence_intake_template.py --packet-json docs/odoo-armenia-remaining-blocker-resolution-packet-latest.json --json-out docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.json --markdown-out docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.md |
| `refresh_remaining_blocker_intake_validation` | `public_evidence_freeze` | `safe_command` | `true` | `false` | ./tools/odoo_remaining_blocker_evidence_intake_validate.py --intake-json docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.json --json-out docs/odoo-armenia-remaining-blocker-evidence-intake-validation-latest.json --markdown-out docs/odoo-armenia-remaining-blocker-evidence-intake-validation-latest.md |
| `refresh_remaining_blocker_private_review_runbook` | `public_evidence_freeze` | `safe_command` | `true` | `false` | ./tools/odoo_remaining_blocker_private_review_runbook.py --packet-json docs/odoo-armenia-remaining-blocker-resolution-packet-latest.json --intake-json docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.json --validation-json docs/odoo-armenia-remaining-blocker-evidence-intake-validation-latest.json --json-out docs/odoo-armenia-remaining-blocker-private-review-runbook-latest.json --markdown-out docs/odoo-armenia-remaining-blocker-private-review-runbook-latest.md |
| `refresh_private_evidence_workspace_manifest` | `public_evidence_freeze` | `safe_command` | `true` | `false` | ./tools/odoo_private_evidence_workspace_manifest.py --json-out docs/odoo-armenia-private-evidence-workspace-manifest-latest.json --markdown-out docs/odoo-armenia-private-evidence-workspace-manifest-latest.md |
| `refresh_private_evidence_workspace_bootstrap` | `public_evidence_freeze` | `safe_command` | `true` | `false` | ./tools/odoo_private_evidence_workspace_bootstrap.py --json-out docs/odoo-armenia-private-evidence-workspace-bootstrap-latest.json --markdown-out docs/odoo-armenia-private-evidence-workspace-bootstrap-latest.md |
| `refresh_private_evidence_placement_packet` | `public_evidence_freeze` | `safe_command` | `true` | `false` | ./tools/odoo_private_evidence_placement_packet.py --json-out docs/odoo-armenia-private-evidence-placement-packet-latest.json --markdown-out docs/odoo-armenia-private-evidence-placement-packet-latest.md |
| `refresh_private_review_receipt_contract` | `public_evidence_freeze` | `safe_command` | `true` | `false` | ./tools/odoo_private_review_receipt_contract.py --json-out docs/odoo-armenia-private-review-receipt-contract-latest.json --markdown-out docs/odoo-armenia-private-review-receipt-contract-latest.md |
| `refresh_private_review_receipt_template` | `public_evidence_freeze` | `safe_command` | `true` | `false` | ./tools/odoo_private_review_receipt_template.py --json-out docs/odoo-armenia-private-review-receipt-template-latest.json --markdown-out docs/odoo-armenia-private-review-receipt-template-latest.md |
| `refresh_private_review_receipt_validation` | `public_evidence_freeze` | `safe_command` | `true` | `false` | ./tools/odoo_private_review_receipt_validate.py --json-out docs/odoo-armenia-private-review-receipt-validation-latest.json --markdown-out docs/odoo-armenia-private-review-receipt-validation-latest.md |
| `refresh_production_cutover_rehearsal` | `public_evidence_freeze` | `safe_command` | `true` | `false` | ./tools/odoo_production_cutover_rehearsal_packet.py --sync-json docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-production-cutover-rehearsal-latest.json --markdown-out docs/odoo-armenia-production-cutover-rehearsal-latest.md |
| `chart_source_import_review` | `accountant_chart_activation_review` | `odoo_action` | `false` | `true` | Odoo UI: Armenia Chart Review > Import Chart Source, then Run Chart Load Proof in a non-production review database. |
| `chart_replacement_apply_review` | `accountant_chart_activation_review` | `operator_action` | `false` | `true` | Replace the draft chart source only after signed accountant/CPA approval, source checksum capture, and a passing chart-load proof. |
| `tax_einvoice_mapping_review` | `cpa_src_tax_einvoice_review` | `odoo_action` | `false` | `true` | Odoo UI: Armenia Chart Review > Tax Report Mappings and Armenia E-Invoice review menus; approve mappings only after CPA/SRC evidence is attached outside public docs. |
| `taxservice_hayhashvapah_sandbox_review` | `cpa_src_tax_einvoice_review` | `operator_action` | `false` | `true` | Use docs/odoo-armenia-hayhashvapah-contract-review-request-latest.md as the review intake, then approve the exact HayHashvapah MCP or HTTP/API adapter contract, sandbox scope, credential custody, certificate custody, and live-submission approval before enabling any runtime connector. |
| `armosphera_private_preflight_after_exports` | `private_armosphera_tb_gl_preflight` | `private_command_template` | `false` | `true` | Use docs/odoo-armenia-armosphera-pilot-period-recommendation-latest.md for the recommended closed period, then run explicit paths: ./tools/odoo_armosphera_private_export_preflight.py --trial-balance-file "$PRIVATE_TB_CSV" --general-ledger-file "$PRIVATE_GL_CSV" --period-start "$PERIOD_START" --period-end "$PERIOD_END" --json-out private/armosphera-llc-tb-gl/private-preflight-latest.json --markdown-out private/armosphera-llc-tb-gl/private-preflight-latest.md; auto-detect when exactly one canonical TB and GL file are in the private drop zone: ./tools/odoo_armosphera_private_export_preflight.py --auto-detect-private-pair --period-start "$PERIOD_START" --period-end "$PERIOD_END" --json-out private/armosphera-llc-tb-gl/private-preflight-latest.json --markdown-out private/armosphera-llc-tb-gl/private-preflight-latest.md |
| `odoo_pair_preflight_receipt_review` | `private_armosphera_tb_gl_preflight` | `odoo_action` | `false` | `true` | Odoo UI: External Finance > Private Export Receipts > Preflight TB/GL Pair; store only aggregate count/status receipt fields. |
| `guarded_pair_import_review` | `private_armosphera_tb_gl_preflight` | `odoo_action` | `false` | `true` | Odoo UI: External Finance > Private Export Receipts > Import TB/GL Pair for Review; create draft review batches only, with no confirmed publication and no journal posting. |
| `publish_external_source_summaries` | `private_armosphera_tb_gl_preflight` | `odoo_action` | `false` | `true` | After private review approval, publish source-of-record summaries for statements, analysis, ratios, trends, and dashboard consumers without creating Odoo accounting moves. |
| `rag_ai_policy_activation_review` | `community_rag_policy_review` | `operator_action` | `false` | `true` | Before any Community RAG activation, approve source terms, robots/crawl scope, storage policy, provider/model policy, and no-private-data guardrails. |
| `final_sync_after_private_review` | `final_completion_audit` | `safe_command_after_evidence` | `false` | `true` | ./tools/odoo_armenia_sync_check.py --json-out docs/odoo-armenia-sync-check-latest.json --markdown-out docs/odoo-armenia-sync-check-latest.md |
| `final_objective_completion_audit` | `final_completion_audit` | `safe_command_after_evidence` | `false` | `true` | ./tools/odoo_objective_completion_gap_audit.py --sync-json docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-objective-completion-gap-audit-latest.json --markdown-out docs/odoo-armenia-objective-completion-gap-audit-latest.md |

## Negative Controls

- Do not apply or replace the production chart source until licensed accountant/CPA approval and a passing non-production chart-load proof exist.
- Do not create production accounts, taxes, account moves, or journal entries from the draft chart or cutover rehearsal.
- Do not approve tax mappings, file returns, sign invoices, submit invoices, or call Tax Service/HayHashvapah runtime connectors until CPA/SRC evidence and live-scope approval exist.
- Do not store credentials, certificates, private keys, private file paths, private file names, source-row values, totals, partner names, or private hashes in public docs or git.
- Do not treat management-balance workbooks, bank statements, or stale local files as canonical Armosphera trial-balance/general-ledger exports.
- Do not publish statements, analysis, ratios, trends, or dashboard source-of-record results until current reviewed TB/GL summaries exist for the same closed period.
- Do not let the external-finance import lane post Odoo journals; it remains a source-of-record reporting lane only.
- Do not crawl, index, embed, store source content, or call AI models for accountant.am, arlis.am, datalex.am, or petekamutner.am until source/provider policy approval is complete.
- Do not copy private SamStep74/Armosphera code into Odoo without license, owner, security, and integration-contract review.
- Do not mark the original project goal complete until the final sync check has zero failed gates and zero blocked gates.

## Safety

- Read-only filesystem rehearsal over generated sync evidence.
- Stores command/action templates and metadata only.
- Does not connect to Odoo, import files, store private evidence, create records, create accounts, post journals, approve chart/tax mappings, file returns, sign/submit e-invoices, publish reports, call Tax Service, call external services, crawl/index sources, or call AI models.
