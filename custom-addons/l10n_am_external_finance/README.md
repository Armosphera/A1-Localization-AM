# Armenia External Finance Import

This add-on is the optional path for companies that keep another accounting system as source of record.

Status: 0.20.0. Adds a read-only Daily Import Adapter Queue that expands each primary source profile into expected trial-balance/general-ledger daily dataset rows and records whether the future lane is still waiting for source answers, ready for guarded manual upload, or waiting on a connector contract. Keeps the Daily Import Runbook, guarded manual import path, source-family aliases for Armenian, 1C/Russian, UAE, and generic files, metadata-only source-adapter catalog proof, self-cleaning sample pipeline proof, guarded source-intake owner approval wizard, source-intake proof, daily checklist proof, read-only daily import checklist, source onboarding packages with starter TB/GL CSV headers, guarded answer-template import wizard, and dashboard/ratio/freshness slices.

The first implementation lane is read-only:

- accept trial balance and general ledger imports from Armenian accounting software, 1C, UAE tools, or generic CSV/Excel;
- expose the first-source question packet before any real source profile is created;
- expose blank JSON answer templates for operator handoff before any real intake answers are entered;
- validate filled answer-template JSON and create a source-intake packet for owner review;
- run a synthetic source-intake proof that exercises answer import, owner approval, source-profile creation, and column-map preparation, then deletes all temporary rows;
- show a daily operator checklist for each primary external source profile before import;
- run a synthetic daily checklist proof that records transition counters and deletes temporary source-answer/profile rows;
- show a daily import runbook that combines answer intake, freshness, reporting readiness, and no-posting safety before operators import source files;
- show a daily import adapter queue with one expected dataset row per source/import kind before any automatic fetch is enabled;
- run a synthetic sample pipeline proof that records counters and deletes temporary source rows;
- capture first-source operator answers before creating a real source profile;
- normalize rows into review tables using source-family aliases or editable column maps;
- validate period, company, currency, debit/credit balance, date/document/account traceability, account mapping, statement classification, and freshness;
- expose reporting-ready trial-balance, general-ledger, GL document-diagnostic, Balance Sheet, Balance Sheet Presentation, Profit and Loss, financial-analysis, financial-trend, financial-ratio, and finance-dashboard SQL views for financial statement generation and analysis;
- do not create Odoo journal entries unless a later explicit approval gate enables posting.

Starter profiles:

- Generic CSV/Excel daily finance source.
- Armenian accounting software daily finance source.
- 1C daily finance source.
- UAE accounting software daily finance source.

Each starter profile is configured for both trial balance and general ledger, prepares editable column aliases, and keeps Odoo journal posting disabled.

The actual manual import wizards reuse the same source-family alias vocabulary as the preflight tools. Approved 1C trial-balance exports and Armenian general-ledger exports can therefore import through the no-posting lane even before profile-specific column-map rows are prepared; focused tests cover both cases and prove no `account.move` or `account.move.line` rows are created.

Source intake:

- The `Source Intake Questions` menu is read-only and shows the required operator/owner questions before a real intake packet is filled.
- Required source-question records cover software identity, delivery method, file format, delimiter, export language, sample-file status, header rows, account code sample, currency source, chart alignment, TB headers, GL headers, and freshness tolerance.
- Family-specific non-blocking questions cover Armenian software, 1C, UAE tools, and generic CSV/Excel workbooks.
- The question registry does not create profiles, imports, mappings, batches, reports, journals, or approvals.
- The `Source Answer Templates` menu is read-only and exposes four blank JSON templates, one per source family.
- Template payloads include the 13 required/blocking common questions plus one family-specific guidance question, with every `answer` value left blank.
- Answer templates do not fill intake packets, create profiles, import files, create mappings, confirm batches, publish reports, post journals, or approve a source.
- The `Source Onboarding Packages` menu is read-only and exposes one operator package per source family.
- Each package carries header-only starter CSVs for trial balance and general ledger, using Armenian, Cyrillic/1C, UAE-style, or generic headers as appropriate.
- Starter CSVs contain headers only; they do not import source rows, create profiles, create mappings, confirm batches, publish reports, post journals, or approve a source.
- The `Import Answer Template` wizard validates a filled JSON template and creates only a `Source Intake` record with `approval_status = answers_collected`.
- Imported intake packets remain in owner-review state until the owner explicitly approves them.
- The import wizard does not create source profiles, import source rows, create mappings, confirm batches, publish reports, post journals, or approve a source.
- Owner approval must use the `Approve Source Intake` wizard, the exact phrase `I approve this external source intake`, and the safety acknowledgement. Direct creates or writes to `approval_status = owner_approved` are blocked.
- The `Source Intake` menu records the real software/export contract before adapters are built.
- Required answers cover software identity, cadence, delivery method, file format, sample-file availability, header-row status, sample account code, currency source, chart-alignment status, and TB/GL headers.
- Readiness statuses distinguish missing answers, owner review, ready-for-profile, profile-created, and blocked-by-owner.
- Creating a source profile from intake requires all required answers plus owner approval.
- The created source profile keeps Odoo journal posting disabled and does not import files, create account mappings, post journals, or publish reports.
- `Run Intake Proof` creates temporary filled source-answer packets through the real answer-import wizard, owner-approves them through the guarded approval wizard, creates source profiles, prepares TB/GL column maps, then deletes all temporary intakes, profiles, and column maps while persisting proof counters only.

Daily import checklist:

- The `Daily Import Checklist` menu is read-only and emits one row per active primary external source profile.
- Each row links the matching source onboarding package and starter CSV header coverage.
- With no source-intake packets, all starter rows stay at `collect_first_source_answers`, with `answer_needed = true`, `import_needed = false`, and `safe_to_import = false`.
- Rows can move later to owner review, first import, stale import, statement-summary review, or ready, but never mark import safe while Odoo journal posting is enabled or the onboarding package/starter CSV contract is missing.
- `Run Checklist Proof` creates temporary source-intake/profile records to exercise complete-answers, owner-review, import-first-dataset, and safe-to-import checklist states, then deletes all temporary rows and persists only proof counters.

Daily import runbook:

- The `Daily Import Runbook` menu is read-only and emits one row per active primary external source profile.
- Each row joins the daily checklist, first-source request, onboarding package/template coverage, source-intake counters, freshness state, reporting readiness state, latest published run, and report-row counters.
- In the current no-intake state every starter row stays at `collect_first_source_answers`, with no safe imports, no reporting-ready rows, and no refresh actions.
- The safety flags stay explicit: `external_source_only = true`, `creates_odoo_accounting_records = false`, `posts_journals = false`, and `confirms_batches = false`.
- Later daily operation can use `next_action_code` to distinguish answer collection, owner review, first import, stale-dataset refresh, statement-summary review, and ready states without using Odoo Accounting as the source ledger.

Daily import adapter queue:

- The `Daily Import Adapter Queue` menu is read-only and emits one row per active primary external source profile and expected import kind.
- The four starter profiles are `both` mode, so the queue emits eight rows: trial balance and general ledger for Armenian software, 1C, UAE software, and generic CSV/Excel.
- Each row names the guarded import wizard model, suggested daily period, delivery method, file format, next action, onboarding package coverage, freshness, and safety flags.
- With no source-intake packets, every row stays at `collect_source_answers`, with `adapter_kind = pending_source_answers`, `safe_to_prepare_file = false`, `connector_contract_required = false`, and `automatic_fetch_enabled = false`.
- The queue never fetches files, calls SFTP/API/email/shared-folder connectors, creates import runs/batches, stores credentials, or posts journals.
- The `Open Import Wizard` action is only available when a row is safe for guarded manual upload; it pre-fills profile and period defaults but does not parse a file by itself.

Freshness gate:

- Source profiles can be marked as primary external source-of-record profiles.
- Daily starter profiles use a one-day freshness tolerance.
- The latest confirmed read-only import run is tracked on the profile.
- Profiles are missing/current/stale/not-required before downstream statement consumers rely on them.
- The gate does not fetch source files, call APIs, post journals, or change confirmed source data.
- A daily cron (`ir_cron_external_finance_freshness_check`) re-evaluates the gate on every primary profile by invalidating the ORM cache. **The cron does not fetch source files, call external APIs, post journals, or create new report rows.**

Reporting readiness:

- The `Reporting Readiness` menu is read-only.
- It derives rows from source profiles, confirmed import runs, report rows, and financial statement summary rows.
- It blocks consumers with missing source data, stale source data, or missing statement summary.
- It becomes ready only when the latest external source dataset is current and statement summary rows exist.

Financial ratios and dashboard (Phase 2):

- `Financial Ratios` menu exposes `l10n_am_external_financial_ratio` — a flat per-(batch, ratio_code) snapshot of current_ratio, debt_to_equity, net_profit_margin, equity_to_assets, working_capital_ratio, return_on_assets, etc. Pre-filtered to reporting_ready batches.
- `Finance Dashboard` menu exposes `l10n_am_external_finance_dashboard` — one row per primary source profile, with freshness status, latest period end, totals (assets, liabilities, equity), and the three headline ratios as columns. Designed for a finance-team view.

Statement consumers:

- The `Balance Sheet` and `Profit and Loss` menus are read-only.
- They derive from the financial statement summary view and join the reporting-readiness view.
- They only show rows where reporting readiness is true for the latest confirmed dataset.
- They do not create Odoo accounts, journals, moves, filings, or copied report packages.
- The `Balance Sheet Presentation` menu adds subtotals, current-period result, liabilities/equity including current result, and a balance-check row without posting retained earnings.

Financial analysis:

- The `Financial Analysis` menu is read-only.
- It derives scale, liquidity, leverage, profitability, and reconciliation metrics from report-ready statement summaries.
- It includes current-period result in the equity bridge so external datasets can be checked before a full retained-earnings layout is approved.
- It does not post journals, create accounts, copy report packages, or bypass reporting readiness.

Financial trends:

- The `Financial Trends` menu is read-only.
- It derives prior-period, current-period, delta, percent-change, and trend-status values from confirmed historical datasets for the same source profile.
- It only exposes trend rows while the latest profile dataset is reporting-ready.
- It does not post journals, create accounts, copy report packages, or bypass reporting readiness.

Sample pipeline proof:

- The `Run Sample Pipeline Proof` menu creates temporary trial-balance and general-ledger source profiles, mappings, runs, batches, and lines.
- It confirms two trial-balance batches and one balanced general-ledger batch, queries the reporting, statement, analysis, ratio, trend, and dashboard-adjacent views, then deletes all temporary source rows.
- The persisted `Pipeline Proofs` record keeps only counters and cleanup deltas.
- The proof records explicit statement package values: total assets, total liabilities, equity before/current result, current-period result, equity including current result, balance gap, current ratio, debt-to-equity, net profit margin, trend rows with prior values, and dashboard-ready rows.
- The proof fails unless temporary profile/run/batch/line/mapping counts return to their starting values, account.move/account.move.line counts stay unchanged, journal posting is not attempted, GL document groups are balanced, downstream statement/report rows are produced, and the external-source-only statement package values reconcile.
