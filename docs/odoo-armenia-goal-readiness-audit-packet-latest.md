# Odoo Armenia Goal Readiness Audit Packet

Generated: `2026-07-05T18:02:50.656358+00:00`
Schema: `odoo_armenia_goal_readiness_audit_packet.v1`
Audit status: `development_ready_with_owner_private_data_blockers`
Production status: `blocked_pending_accountant_cpa_and_current_armosphera_tb_gl`
Source sync overall: `development_ready_blocked_by_owner_gates`
Requirements ready: `9` development-ready, `0` review-ready with blockers, `0` incomplete
Remaining sync blockers: `9`
Sync failures: `0`
Private review runbook ready: `true`
Private evidence workspace manifest ready: `true`
Private evidence workspace bootstrap ready: `true`
Private evidence placement packet ready: `true`
Private review receipt contract ready: `true`
Private review receipt template ready: `true`
Private review receipt validation ready: `true`
Odoo private review receipt status ready: `true`
Armosphera pilot period recommendation ready: `true`
HayHashvapah GitHub live discovery ready: `true`
HayHashvapah contract review request ready: `true`
Chart A1 public parity ready: `true`
Tax/e-invoice A1 public parity ready: `true`
External consumer proof rows: `0` available / `10` total; development engine `10`; missing rows `30`; clearable `0`

## Requirements

| Requirement | Status | Gate coverage | Production dependency |
| --- | --- | --- | --- |
| Latest Odoo Community source and addable module inventory | `development_ready` | `5/5` | None for development; re-run after every upstream fetch. |
| Separate updateable Armenia localization modules | `development_ready` | `3/3` | Owner approvals remain separate from module updateability. |
| Armenian numbered Chart of Accounts replacement | `development_ready` | `6/6` | Licensed accountant/CPA approval is still required. |
| Community Armenian RAG copilot path | `development_ready` | `6/6` | Provider/source policy approval remains required before real use. |
| Armenian legal/accounting/tax RAG source plan | `development_ready` | `4/4` | Legal/source-policy, robots, storage, crawl, and index approvals remain required. |
| External TB/GL source-of-record substitute for Odoo Accounting | `development_ready` | `8/8` | Current Armosphera private TB/GL exports and guarded import review are still missing. |
| HayHashvapah MCP/TaxService e-invoice connector plan | `development_ready` | `7/7` | Exact MCP/runtime API contract, credentials, sandbox/SRC review, and live approval remain required. |
| SamStep74/Armosphera GitHub product research | `development_ready` | `4/4` | License/owner review remains required before copying code or enabling runtime connectors. |
| Recommended answers and operator evidence workflow | `development_ready` | `13/13` | Recommended answers are review evidence only; they do not replace regulated approvals. |

## Remaining Blockers

- `chart_accountant_approval_gate` (accountant_chart_approval): 0 accountant-approved validated chart source(s)
- `tax_report_cpa_approval_gate` (cpa_tax_einvoice_approval): required=11, approved=0, needs_review=11, account_report_implemented=0, blocks_production=11
- `external_finance_freshness_gate` (private_external_tb_gl_data): source-of-record profiles=6, current=0, missing=6, stale=0
- `external_finance_reporting_readiness_gate` (private_external_tb_gl_data): rows=6, ready=0, missing_source=6, stale_source=0, missing_summary=0
- `external_finance_statement_consumer_gate` (private_external_tb_gl_data): reporting_ready=0, balance_sheet_rows=0, profit_loss_rows=0
- `external_finance_balance_sheet_presentation_gate` (private_external_tb_gl_data): reporting_ready=0, balance_sheet_presentation_rows=0
- `external_finance_analysis_metric_gate` (private_external_tb_gl_data): reporting_ready=0, financial_analysis_metric_rows=0
- `external_finance_ratio_gate` (private_external_tb_gl_data): reporting_ready=0, financial_ratio_rows=0
- `external_finance_trend_gate` (private_external_tb_gl_data): reporting_ready=0, financial_trend_rows=0

## External Consumer Proof Snapshot

- Query OK: `true`.
- Proof rows: `10`; linked gates: `7`; expected/current/missing rows: `30` / `0` / `30`.
- Available/development-engine/clearable/production-ready/unsafe: `0` / `10` / `0` / `0` / `0`.

| Proof | Gate | Consumer | Status | Dev Engine | Expected | Current | Missing | Clearable |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | --- |
| `current_source_profiles` | `external_finance_freshness_gate` | `freshness` | `waiting_for_current_tb_gl` | `true` | `6` | `0` | `6` | `false` |
| `reporting_ready_profiles` | `external_finance_reporting_readiness_gate` | `reporting_readiness` | `waiting_for_current_tb_gl` | `true` | `6` | `0` | `6` | `false` |
| `statement_summary_rows` | `external_finance_reporting_readiness_gate` | `statement_summary` | `waiting_for_current_tb_gl` | `true` | `6` | `0` | `6` | `false` |
| `balance_sheet_rows` | `external_finance_statement_consumer_gate` | `balance_sheet` | `waiting_for_current_tb_gl` | `true` | `1` | `0` | `1` | `false` |
| `profit_loss_rows` | `external_finance_statement_consumer_gate` | `profit_loss` | `waiting_for_current_tb_gl` | `true` | `1` | `0` | `1` | `false` |
| `balance_sheet_presentation_rows` | `external_finance_balance_sheet_presentation_gate` | `balance_sheet_presentation` | `waiting_for_current_tb_gl` | `true` | `1` | `0` | `1` | `false` |
| `financial_analysis_metrics` | `external_finance_analysis_metric_gate` | `financial_analysis` | `waiting_for_current_tb_gl` | `true` | `1` | `0` | `1` | `false` |
| `financial_ratio_rows` | `external_finance_ratio_gate` | `financial_ratios` | `waiting_for_current_tb_gl` | `true` | `1` | `0` | `1` | `false` |
| `financial_trend_rows` | `external_finance_trend_gate` | `financial_trends` | `waiting_for_current_tb_gl` | `true` | `1` | `0` | `1` | `false` |
| `dashboard_ready_rows` | `external_finance_reporting_readiness_gate` | `dashboard` | `waiting_for_current_tb_gl` | `true` | `6` | `0` | `6` | `false` |

## Recommended Answers

- Which Odoo source should this project track? `Track Odoo Community 19.0 as the open-source source-of-truth and keep Armenia modules separate in custom-addons.` Evidence: local=05b36ef513aeff9faf31a602f93a942fee54296b, remote=05b36ef513aeff9faf31a602f93a942fee54296b, latest_release_note=19.3
- Should paid Odoo AI or Community RAG be primary? `Use Community RAG as the primary path and keep Enterprise AI as a reviewed bridge/fallback only.` Evidence: AI copilot recommended validation is ready for review while provider activation remains blocked.
- Which RAG sources should be used first? `Use accountant.am, arlis.am, datalex.am, and petekamutner.am as recommended public sources after legal/source-policy approval.` Evidence: RAG discovery and source approval review packages cover all four domains with no crawl/index/content storage.
- What is the first external finance source? `Use Armosphera LLC trial balance and general ledger under the Armenian software source family.` Evidence: Armosphera LLC / armenian_software / both; pilot_period=2026-06-01..2026-06-30
- Can the external source replace Odoo Accounting postings for reporting? `Yes for the review-only source-of-record reporting lane, but not for live reporting until current TB/GL data is imported and reviewed.` Evidence: consumers=11/11, private_files=0/2, consumer_proofs=0/10, proof_rows_missing=30, proof_clearable=0
- Is HayHashvapah MCP ready for runtime TaxService integration? `No. Treat the available GitHub evidence as contract-review input; require exact MCP/API runtime contract, credentials policy, sandbox/SRC review, and live approval before use.` Evidence: catalog_standalone_mcp=False, exact_required=True, live_direct_mcp=0/6, live_mcp_paths=0, live_private_app_paths=302, contract_requests=4, api_endpoint_contracts=14, runtime_secret_body_odoo=0/0/0/0
- Can the Armenian numbered chart be production approved now? `No. Keep it as development-proven and accountant-review-ready until licensed accountant/CPA approval is recorded.` Evidence: Chart replacement review, public A1 parity, and recommended answer validation pass; A1 parent overlap=63/84, rows_with_public_parent=70/92; chart_accountant_approval_gate remains blocked.
- Can tax/e-invoice production filing or submission be enabled now? `No. Keep tax returns audit-only and e-invoices local/dry-run review-only until CPA/SRC approvals are complete.` Evidence: Tax/e-invoice review package and public A1 parity pass as review evidence; A1 VAT lines=6/9, e-invoice fields=10/13, rate overlap=2/2; tax_report_cpa_approval_gate remains blocked.
- What is the next executable private-review path for the remaining blockers? `Use the remaining-blocker private review runbook, private workspace bootstrap, placement packet, receipt contract, blank receipt template, and receipt validator to route chart approval, CPA/SRC tax/e-invoice review, and Armosphera TB/GL evidence through no-write tools, private drop zones, Odoo review surfaces, and aggregate-only public receipts.` Evidence: runbook_bundles=3, command_templates=12, odoo_surfaces=15, workspace_bundles=3, workspace_locations=3, bootstrap_dirs=3/3, placement_slots_missing=15/15, placement_approval_phrases=0/3, receipt_contracts=3, receipt_allowed_fields=63, receipt_forbidden_fields=20, receipt_template_fields=63, receipt_validation_missing=63, receipt_validation_unsafe=0, workspace_gitignored=True, clearable=0/0/0/0/0/0

## Safety

- Read-only filesystem audit over the generated sync evidence.
- Does not create records, import files, clear gates, approve chart/tax mappings, call external services, call AI models, or post journals.
