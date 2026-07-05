# Odoo Armenia Remaining Blocker Resolution Packet

Generated: `2026-07-05T18:02:08.250980+00:00`
Schema: `odoo_armenia_remaining_blocker_resolution_packet.v1`
Resolution status: `ready_for_operator_handoff`
Production status: `blocked_pending_regulated_approval_and_private_tb_gl`
Source sync overall: `development_ready_blocked_by_owner_gates`
Blockers: `9` across `3` categories
Regulated approvals required: `2`
Private data blockers: `7`
External consumer proofs: `10` rows, `30` missing row(s), `0` available, `10` development-engine, `0` unsafe
Clearable without private or regulated approval: `0`
Sync failures: `0`

## Categories

| Category | Blockers | Owner question | Recommended answer |
| --- | ---: | --- | --- |
| Accountant chart approval | `1` | Can a licensed Armenian accountant/CPA approve the numbered Armenian Chart of Accounts for production replacement? | No for production today. Keep the current chart development-proven and request a signed accountant/CPA approval package before applying it as the production source chart. |
| CPA/SRC tax and e-invoice approval | `1` | Can a CPA/SRC reviewer approve the Armenian tax mappings, e-invoice scope, filing/submission policy, and TaxService/HayHashvapah path for production? | No for production today. Keep tax/e-invoice audit-only and local/dry-run until CPA/SRC approval, sandbox scope, credentials/certificate custody, and live-submission approval are supplied. |
| Private external TB/GL data | `7` | Can the operator supply a current Armosphera LLC canonical trial balance and general ledger pair, then run private preflight and guarded import review? | No live reporting yet. Use Armosphera LLC as the first source, but keep statements, analysis, ratios, trends, and dashboards blocked until the current private TB/GL pair is preflighted, reviewed, and published through the no-posting lane. |

## Blockers

| Gate | Category | Current detail | Evidence needed | Verification gate |
| --- | --- | --- | --- | --- |
| `chart_accountant_approval_gate` | Accountant chart approval | 0 accountant-approved validated chart source(s) | approved chart source file or signed accountant review reference; reviewer identity/licence or firm reference; approval date and scope covering production chart replacement; source CSV/template checksum and validation output; chart-load proof after the approved source is applied in a non-production review database | `chart_accountant_approval_gate` |
| `tax_report_cpa_approval_gate` | CPA/SRC tax and e-invoice approval | required=11, approved=0, needs_review=11, account_report_implemented=0, blocks_production=11 | CPA-approved tax mapping and return-line review; SRC or authorized provider sandbox approval evidence; credential, certificate, and signing custody policy; TaxService/HayHashvapah adapter or MCP contract review; explicit live filing/submission approval for the pilot company and period | `tax_report_cpa_approval_gate` |
| `external_finance_freshness_gate` | Private external TB/GL data | source-of-record profiles=6, current=0, missing=6, stale=0 | current closed-period canonical trial balance CSV; current closed-period canonical general ledger CSV; private preflight aggregate JSON with header and bounded sample status only; Odoo pair-preflight receipt showing both files are ready; guarded import-review batches and reviewer approval to publish source-of-record summaries; current source-of-record profile period for Armosphera LLC; published TB and GL import summaries for the same closed period; freshness proof that all primary source-of-record profiles are current | `external_finance_freshness_gate` |
| `external_finance_reporting_readiness_gate` | Private external TB/GL data | rows=6, ready=0, missing_source=6, stale_source=0, missing_summary=0 | current closed-period canonical trial balance CSV; current closed-period canonical general ledger CSV; private preflight aggregate JSON with header and bounded sample status only; Odoo pair-preflight receipt showing both files are ready; guarded import-review batches and reviewer approval to publish source-of-record summaries; current reviewed reporting summary rows for each primary source-of-record profile; no missing-source and no stale-source rows after TB/GL publication; reviewed source-of-record summary metadata for statements and analysis | `external_finance_reporting_readiness_gate` |
| `external_finance_statement_consumer_gate` | Private external TB/GL data | reporting_ready=0, balance_sheet_rows=0, profit_loss_rows=0 | current closed-period canonical trial balance CSV; current closed-period canonical general ledger CSV; private preflight aggregate JSON with header and bounded sample status only; Odoo pair-preflight receipt showing both files are ready; guarded import-review batches and reviewer approval to publish source-of-record summaries; balance sheet consumer rows generated from reviewed external source summaries; profit-and-loss consumer rows generated from the same period; review confirmation that consumers use external summaries and not Odoo journal postings | `external_finance_statement_consumer_gate` |
| `external_finance_balance_sheet_presentation_gate` | Private external TB/GL data | reporting_ready=0, balance_sheet_presentation_rows=0 | current closed-period canonical trial balance CSV; current closed-period canonical general ledger CSV; private preflight aggregate JSON with header and bounded sample status only; Odoo pair-preflight receipt showing both files are ready; guarded import-review batches and reviewer approval to publish source-of-record summaries; balance-sheet presentation rows for the reviewed period; asset/liability/equity grouping review against the Armenian numbered chart; presentation proof sourced from the external TB/GL lane | `external_finance_balance_sheet_presentation_gate` |
| `external_finance_analysis_metric_gate` | Private external TB/GL data | reporting_ready=0, financial_analysis_metric_rows=0 | current closed-period canonical trial balance CSV; current closed-period canonical general ledger CSV; private preflight aggregate JSON with header and bounded sample status only; Odoo pair-preflight receipt showing both files are ready; guarded import-review batches and reviewer approval to publish source-of-record summaries; financial-analysis metric rows generated from the reviewed external source summary; metric review against the closed reporting period and chart mapping; proof that no Odoo journal posting was created for analysis | `external_finance_analysis_metric_gate` |
| `external_finance_ratio_gate` | Private external TB/GL data | reporting_ready=0, financial_ratio_rows=0 | current closed-period canonical trial balance CSV; current closed-period canonical general ledger CSV; private preflight aggregate JSON with header and bounded sample status only; Odoo pair-preflight receipt showing both files are ready; guarded import-review batches and reviewer approval to publish source-of-record summaries; financial ratio rows generated from reviewed external summaries; ratio denominator/numerator review for the same period; proof that ratios use published external source-of-record summaries | `external_finance_ratio_gate` |
| `external_finance_trend_gate` | Private external TB/GL data | reporting_ready=0, financial_trend_rows=0 | current closed-period canonical trial balance CSV; current closed-period canonical general ledger CSV; private preflight aggregate JSON with header and bounded sample status only; Odoo pair-preflight receipt showing both files are ready; guarded import-review batches and reviewer approval to publish source-of-record summaries; financial trend rows across reviewed external source periods; period sequence review with no stale or missing-source gaps; trend proof that uses published external source-of-record summaries only | `external_finance_trend_gate` |

## External Consumer Proof Snapshot

Source: `runtime.external_reporting_consumer_proof_rows`
Query OK: `true`
Rows: `10` / limit `20`
Linked blockers/proofs: `7` / `10`
Expected/current/missing: `30` / `0` / `30`
Waiting current TB/GL/reporting/consumer: `10` / `0` / `0`
Available/development-engine/clearable/production/unsafe: `0` / `10` / `0` / `0` / `0`

| Proof | Gate | Status | Dev Engine | Current | Expected | Missing | Safe |
| --- | --- | --- | --- | ---: | ---: | ---: | --- |
| Current source-of-record profiles | `external_finance_freshness_gate` | `waiting_for_current_tb_gl` | `true` | `0` | `6` | `6` | `true` |
| Reporting-ready source profiles | `external_finance_reporting_readiness_gate` | `waiting_for_current_tb_gl` | `true` | `0` | `6` | `6` | `true` |
| Financial statement summary rows | `external_finance_reporting_readiness_gate` | `waiting_for_current_tb_gl` | `true` | `0` | `6` | `6` | `true` |
| External Balance Sheet rows | `external_finance_statement_consumer_gate` | `waiting_for_current_tb_gl` | `true` | `0` | `1` | `1` | `true` |
| External Profit and Loss rows | `external_finance_statement_consumer_gate` | `waiting_for_current_tb_gl` | `true` | `0` | `1` | `1` | `true` |
| Balance Sheet presentation rows | `external_finance_balance_sheet_presentation_gate` | `waiting_for_current_tb_gl` | `true` | `0` | `1` | `1` | `true` |
| Financial analysis metrics | `external_finance_analysis_metric_gate` | `waiting_for_current_tb_gl` | `true` | `0` | `1` | `1` | `true` |
| Financial ratio rows | `external_finance_ratio_gate` | `waiting_for_current_tb_gl` | `true` | `0` | `1` | `1` | `true` |
| Financial trend rows | `external_finance_trend_gate` | `waiting_for_current_tb_gl` | `true` | `0` | `1` | `1` | `true` |
| Finance dashboard ready rows | `external_finance_reporting_readiness_gate` | `waiting_for_current_tb_gl` | `true` | `0` | `6` | `6` | `true` |

## Evidence Bundle Checklist

- Accountant chart approval bundle: applies to `chart_accountant_approval_gate`. Contents: approved chart source file or signed accountant review reference; reviewer identity/licence or firm reference; approval date and scope covering production chart replacement; source CSV/template checksum and validation output; chart-load proof after the approved source is applied in a non-production review database. Safe public output: updated chart review package and sync-check counters only.
- CPA/SRC tax and e-invoice approval bundle: applies to `tax_report_cpa_approval_gate`. Contents: CPA-approved tax mapping and return-line review; SRC or authorized provider sandbox approval evidence; credential, certificate, and signing custody policy; TaxService/HayHashvapah adapter or MCP contract review; explicit live filing/submission approval for the pilot company and period. Safe public output: updated tax/e-invoice review package and connector-contract counters only.
- Armosphera current TB/GL bundle: applies to `external_finance_freshness_gate`, `external_finance_reporting_readiness_gate`, `external_finance_statement_consumer_gate`, `external_finance_balance_sheet_presentation_gate`, `external_finance_analysis_metric_gate`, `external_finance_ratio_gate`, `external_finance_trend_gate`. Contents: current closed-period canonical trial balance CSV; current closed-period canonical general ledger CSV; private preflight aggregate JSON with header and bounded sample status only; Odoo pair-preflight receipt showing both files are ready; guarded import-review batches and reviewer approval to publish source-of-record summaries. Safe public output: private preflight aggregate counts, guarded import-review counters, and no-posting reporting readiness counters.

## Safety

- Read-only filesystem packet over generated sync evidence.
- Does not read private source rows, import files, create Odoo records, clear gates, approve chart/tax mappings, publish reports, post journals, call external services, or call AI models.
