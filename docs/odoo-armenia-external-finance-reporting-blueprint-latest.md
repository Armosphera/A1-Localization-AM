# Odoo Armenia External Finance Reporting Blueprint

Generated: `2026-07-04T19:43:15.973030+00:00`
Schema: `odoo_armenia_external_finance_reporting_blueprint.v1`
Review status: `ready_for_review`
Production status: `blocked_pending_current_armosphera_tb_gl_import`
First source: `Armosphera LLC` / `armenian_software` / `both`
Consumers ready for review: `11` / `11`
Source-of-record catalog: `pass`
Private TB/GL files supplied: `0` / `2`
Can import now: `false`
Can publish reports now: `false`
Can post journals: `false`

## Reporting Pipeline

| Seq | Stage | Current status |
| --- | --- | --- |
| `10` | Export canonical TB/GL from external source system | `blocked_pending_private_armosphera_exports` |
| `20` | Run header and bounded sample preflight | `blocked_until_private_exports_exist` |
| `30` | Create draft external import batches for review | `blocked_until_preflight_ready` |
| `40` | Review account mappings and statement-section classification | `blocked_until_draft_batches_exist` |
| `50` | Confirm read-only external batches and import runs | `blocked_until_reviewer_signoff` |
| `60` | Expose statements, analysis, ratios, trends, and dashboard rows | `blocked_until_reporting_readiness_ready` |

## Consumers

| Consumer | Stage | Model | Menu | Review ready |
| --- | --- | --- | --- | --- |
| `trial_balance_report` | `foundation` | `l10n_am.external.trial.balance.report.line` | Trial Balance Report | `true` |
| `general_ledger_report` | `foundation` | `l10n_am.external.general.ledger.report.line` | General Ledger Report | `true` |
| `financial_statement_summary` | `foundation` | `l10n_am.external.financial.statement.summary.line` | - | `true` |
| `reporting_readiness` | `gate` | `l10n_am.external.reporting.readiness.line` | Reporting Readiness | `true` |
| `balance_sheet` | `statement` | `l10n_am.external.balance.sheet.line` | Balance Sheet | `true` |
| `profit_loss` | `statement` | `l10n_am.external.profit.loss.line` | Profit and Loss | `true` |
| `balance_sheet_presentation` | `statement` | `l10n_am.external.balance.sheet.presentation.line` | Balance Sheet Presentation | `true` |
| `financial_analysis` | `analysis` | `l10n_am.external.financial.analysis.metric` | Financial Analysis | `true` |
| `financial_ratios` | `analysis` | `l10n_am.external.financial.ratio` | Financial Ratios | `true` |
| `financial_trends` | `analysis` | `l10n_am.external.financial.trend.line` | Financial Trends | `true` |
| `finance_dashboard` | `dashboard` | `l10n_am.external.finance.dashboard` | Finance Dashboard | `true` |

## Production Blockers

- `canonical_armosphera_tb_gl_exports_missing`
- `private_tb_gl_preflight_waiting_for_files`
- `guarded_tb_gl_pair_import_not_run`
- `owner_reviewed_source_intake_not_created_from_private_exports`
- `current_external_source_freshness_missing`
- `statement_summary_mapping_review_missing_for_real_dataset`
- `reporting_readiness_missing_source_data`
- `statement_analysis_ratio_trend_consumers_have_no_current_rows`

## Safety

- Review-only filesystem proof; no Odoo connection and no source-row reads.
- Does not import files, create source records, clear freshness, publish reports, or post journals.
- Keeps the external source-of-record lane separate from Odoo Accounting postings.
