# Odoo Armenia Goal Readiness Audit Packet

Generated: `2026-07-04T19:52:48.203810+00:00`
Schema: `odoo_armenia_goal_readiness_audit_packet.v1`
Audit status: `development_ready_with_owner_private_data_blockers`
Production status: `blocked_pending_accountant_cpa_and_current_armosphera_tb_gl`
Source sync overall: `development_ready_blocked_by_owner_gates`
Requirements ready: `9` development-ready, `0` review-ready with blockers, `0` incomplete
Remaining sync blockers: `9`
Sync failures: `0`

## Requirements

| Requirement | Status | Gate coverage | Production dependency |
| --- | --- | --- | --- |
| Latest Odoo Community source and addable module inventory | `development_ready` | `5/5` | None for development; re-run after every upstream fetch. |
| Separate updateable Armenia localization modules | `development_ready` | `3/3` | Owner approvals remain separate from module updateability. |
| Armenian numbered Chart of Accounts replacement | `development_ready` | `5/5` | Licensed accountant/CPA approval is still required. |
| Community Armenian RAG copilot path | `development_ready` | `6/6` | Provider/source policy approval remains required before real use. |
| Armenian legal/accounting/tax RAG source plan | `development_ready` | `4/4` | Legal/source-policy, robots, storage, crawl, and index approvals remain required. |
| External TB/GL source-of-record substitute for Odoo Accounting | `development_ready` | `7/7` | Current Armosphera private TB/GL exports and guarded import review are still missing. |
| HayHashvapah MCP/TaxService e-invoice connector plan | `development_ready` | `5/5` | Exact MCP/runtime API contract, credentials, sandbox/SRC review, and live approval remain required. |
| SamStep74/Armosphera GitHub product research | `development_ready` | `3/3` | License/owner review remains required before copying code or enabling runtime connectors. |
| Recommended answers and operator evidence workflow | `development_ready` | `5/5` | Recommended answers are review evidence only; they do not replace regulated approvals. |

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

## Recommended Answers

- Which Odoo source should this project track? `Track Odoo Community 19.0 as the open-source source-of-truth and keep Armenia modules separate in custom-addons.` Evidence: local=50d0dd048220b925724191cf2d604736f65944b7, remote=50d0dd048220b925724191cf2d604736f65944b7, latest_release_note=19.3
- Should paid Odoo AI or Community RAG be primary? `Use Community RAG as the primary path and keep Enterprise AI as a reviewed bridge/fallback only.` Evidence: AI copilot recommended validation is ready for review while provider activation remains blocked.
- Which RAG sources should be used first? `Use accountant.am, arlis.am, datalex.am, and petekamutner.am as recommended public sources after legal/source-policy approval.` Evidence: RAG discovery and source approval review packages cover all four domains with no crawl/index/content storage.
- What is the first external finance source? `Use Armosphera LLC trial balance and general ledger under the Armenian software source family.` Evidence: Armosphera LLC / armenian_software / both
- Can the external source replace Odoo Accounting postings for reporting? `Yes for the review-only source-of-record reporting lane, but not for live reporting until current TB/GL data is imported and reviewed.` Evidence: consumers=11/11, private_files=0/2
- Is HayHashvapah MCP ready for runtime TaxService integration? `No. Treat the available GitHub evidence as contract-review input; require exact MCP/API runtime contract, credentials policy, sandbox/SRC review, and live approval before use.` Evidence: standalone_mcp=False, exact_required=True
- Can the Armenian numbered chart be production approved now? `No. Keep it as development-proven and accountant-review-ready until licensed accountant/CPA approval is recorded.` Evidence: Chart replacement review and recommended answer validation pass; chart_accountant_approval_gate remains blocked.
- Can tax/e-invoice production filing or submission be enabled now? `No. Keep tax returns audit-only and e-invoices local/dry-run review-only until CPA/SRC approvals are complete.` Evidence: Tax/e-invoice review package passes as review evidence; tax_report_cpa_approval_gate remains blocked.

## Safety

- Read-only filesystem audit over the generated sync evidence.
- Does not create records, import files, clear gates, approve chart/tax mappings, call external services, call AI models, or post journals.
