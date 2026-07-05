# Armenia External Finance Import

This add-on is the optional path for companies that keep another accounting system as source of record.

Status: 0.46.3. Adds no-write navigation from Daily TB/GL Pair Readiness rows back to the source profile, canonical export request, and private file requests, so the central daily checkpoint can drive the Armosphera TB/GL export handoff without imports or private data reads. Adds no-write navigation from each Private Export File Request to the Daily TB/GL Pair Readiness row plus the already-guarded pair preflight/import review wizards, with the same safety booleans blocking those wizards until private and Odoo pair preflight evidence exists. Adds the read-only Current Data Action Plan, which links each external reporting consumer proof row to the current Armosphera private TB/GL route and opens the related proof, private receipts, handoff queue, and daily pair-readiness surfaces without importing files, storing private values, posting journals, publishing reports, or clearing gates. Keeps a read-only Selected Current Dataset rollup on source profiles, so the Armosphera LLC TB/GL pilot profile visibly links to the current canonical export request/private receipt, shows `0/2` supplied files, and keeps guarded-import, freshness-clearance, and journal-posting flags false until private evidence review passes. Keeps the read-only Daily Import SLA Queue, which turns each primary external source profile into one due/overdue dispatch row with next expected import date, runbook next action, adapter coverage, paired TB/GL readiness, private-export waiting counts, and no-operation safety flags. Keeps the read-only Reporting Activation Queue, which maps the seven external-finance freshness/reporting/statement/analysis/ratio/trend blockers to the Armosphera current TB/GL private-review bundle and shows source, consumer, evidence, next-action, and no-operation safety counters without importing files or clearing gates. Carries aggregate private drop-directory status into Daily TB/GL Pair Readiness, so the daily substitute-accounting checkpoint shows current directory status, next directory action, top-level file count, canonical TB/GL candidate counts, and pair-candidate readiness before pair preflight or guarded import review. Keeps aggregate private drop-directory status in the read-only Armosphera Private Export Handoff Queue, so the operator queue shows the same counts without opening the receipt. Keeps aggregate private drop-directory status on Armosphera Private Export Receipts, so Odoo shows whether the git-ignored `private/armosphera-llc-tb-gl/` directory exists, how many canonical TB/GL filename-pattern candidates are present, whether a pair candidate is ready, and the next directory action, without storing private file names, hashes, paths, rows, amounts, or partner details. Keeps parser-level fail-closed ambiguous-header guards to the manual trial-balance and general-ledger import wizards, so approved imports cannot silently map one selected source header to multiple Odoo review fields. Keeps the private preflight CLI ready for explicit private paths or opt-in `--auto-detect-private-pair`, which only selects files when exactly one canonical TB candidate and one canonical GL candidate exist in the private drop zone; the CLI refuses to write private file metadata outside `private/` unless explicitly overridden. Keeps the fail-closed ambiguous-header guard in the Odoo header and paired TB/GL preflight wizards, matching the metadata-only preflight proof before guarded import review can begin. Keeps the read-only Private Export Handoff Queue that rolls up each Armosphera private receipt, private file slots, paired TB/GL readiness, next actions, and no-posting safety flags. Keeps read-only Private Export File Requests for each Armosphera private receipt and auto-prepares no-row canonical export requests/private receipts for owner-approved Armosphera intake-created profiles. Keeps the Odoo-visible Daily TB/GL Pair Readiness surface that joins the daily runbook, trial-balance/general-ledger adapter contracts, Armosphera private export receipt status, aggregate private drop-directory status, and latest confirmed TB/GL batches before paired preflight, guarded import review, or downstream reporting reliance. Keeps the source adapter contract register for Armenian software, 1C, UAE software, and generic CSV/Excel TB/GL manual-upload lanes, batch-level review queue bridge for guarded TB/GL review batches, private-receipt-to-review-batch traceability, the Odoo pair-preflight receipt gate, read-only Canonical Export Requests surface, Daily Import Adapter Queue, Daily Import Runbook, guarded manual import path, source-family aliases, metadata-only source-adapter catalog proof, self-cleaning sample pipeline proof, guarded source-intake owner approval wizard, source-intake proof, daily checklist proof, read-only daily import checklist, source onboarding packages with starter TB/GL CSV headers, guarded answer-template import wizard, private preflight JSON receipt import wizard, and dashboard/ratio/freshness slices.

The first implementation lane is read-only:

- accept trial balance and general ledger imports from Armenian accounting software, 1C, UAE tools, or generic CSV/Excel;
- expose the first-source question packet before any real source profile is created;
- expose blank JSON answer templates for operator handoff before any real intake answers are entered;
- validate filled answer-template JSON and create a source-intake packet for owner review;
- run a synthetic source-intake proof that exercises answer import, owner approval, source-profile creation, and column-map preparation, then deletes all temporary rows;
- show a daily operator checklist for each primary external source profile before import;
- run a synthetic daily checklist proof that records transition counters and deletes temporary source-answer/profile rows;
- show a daily import runbook that combines answer intake, freshness, reporting readiness, and no-posting safety before operators import source files;
- show a Daily Import SLA Queue that turns the runbook/adapter/pair-readiness state into one due/overdue operator checkpoint per primary external source profile;
- show a daily import adapter queue with one expected dataset row per source/import kind before any automatic fetch is enabled;
- show a Daily TB/GL Pair Readiness row per both-mode source profile before paired preflight, guarded import review, or downstream reliance on a published pair, including aggregate private drop-directory status when a private export receipt exists;
- show a Reporting Activation Queue that ties each external-finance consumer gate to the Armosphera current TB/GL private evidence bundle, current readiness counters, downstream Odoo surfaces, and next action while keeping all import, publish, journal-posting, and gate-clearing flags false;
- show a Private Export Handoff Queue row per private receipt so the operator can see receipt status, file-slot counts, pair readiness, next actions, and safety posture in one place;
- show two read-only Private Export File Request rows per Armosphera receipt, one trial balance and one general ledger, with expected filename pattern, header-count contract, slot status, and next action;
- expose read-only source adapter contracts for each supported source family and import kind so the guarded manual upload parser contract is visible in Odoo before any automatic connector is designed;
- run a synthetic sample pipeline proof that records counters and deletes temporary source rows;
- capture first-source operator answers before creating a real source profile;
- normalize rows into review tables using source-family aliases or editable column maps;
- validate period, company, currency, debit/credit balance, date/document/account traceability, account mapping, statement classification, and freshness;
- expose a batch review queue status, next action, and ready-for-review/ready-for-confirmation flags so imported TB/GL files can be advanced through owner review without using Odoo Accounting as the ledger;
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
- In the current development database, the Sam-delegated guarded approval promoted `Armosphera LLC TB/GL export (source software pending)` to a primary external no-posting source profile and then prepared 114 TB/GL column maps. That development profile still has no import runs, batches, source rows, published reports, external-service calls, journal posting, or production readiness.

Armosphera first-source discovery:

- The repo-level `tools/odoo_armosphera_tb_gl_file_discovery.py` script scans the local Armosphera Accounting folder as metadata only.
- The current discovery records 134 local accounting-file candidates and checksums, but no probable canonical trial-balance export and no probable canonical general-ledger export.
- `Balans ARMOSPHERA 2024.xlsx` is classified as a management-balance workbook, not a canonical trial balance; `2024 tarekan/DepositStatement.csv` is classified as a bank-statement candidate, not a general ledger.
- The companion `tools/odoo_armosphera_tb_gl_header_review_packet.py` performs a shape-only header review over selected CSV/XLSX files and selected temporary-converted legacy XLS files. The current packet reviewed 31 files, converted 4 legacy XLS files in disposable temp directories, stored no header values/rows/amounts, and still found 0 TB/GL wizard-ready headers.
- The companion `tools/odoo_armosphera_tb_gl_import_decision_packet.py` turns that finding into a fail-closed import decision: management-balance and bank-statement candidates are reference-only, cannot be imported as source-of-record TB/GL, and cannot clear freshness/reporting readiness.
- The companion `tools/odoo_armosphera_canonical_export_request_packet.py` generates the current source-system export request and blank CSV templates for `armosphera_llc_trial_balance_YYYY-MM-DD.csv` and `armosphera_llc_general_ledger_YYYY-MM-DD.csv` using parser-compatible Armenian headers, plus the private evidence location `private/armosphera-llc-tb-gl/` and the no-row private preflight command template.
- The in-Odoo `Canonical Export Requests` menu mirrors that packet as a read-only Armosphera LLC record with source profile, filename patterns, template paths, required header counts, private evidence location, preflight command template, and no-import/no-private-data safety flags.
- The companion `tools/odoo_armosphera_private_export_preflight.py` keeps the public receipt in `waiting_for_private_exports` state, now checks the git-ignored private drop directory as counts-only metadata, can opt-in auto-detect exactly one canonical TB/GL pair from that directory, and can later inspect real private TB/GL CSV headers plus bounded sample rows in memory without storing row values or totals.
- The companion `tools/odoo_armosphera_private_preflight_receipt_bridge.py` prepares the allowed aggregate Armosphera private-review receipt row after private preflight, Odoo pair preflight, guarded draft import review, and reviewer signoff. It defaults to not-ready and requires explicit review, approval-phrase, review-date, Odoo-pair-ready, draft-batch-count, and safety flags before the Armosphera receipt row can become ready for public sync review; `tools/odoo_private_review_receipt_validate.py` then emits the bridge-specific metadata-only validation preview that can be pasted into Odoo receipt-validation intake.
- The in-Odoo `Private Export Receipts` menu mirrors that public pending Armosphera handoff. Its seeded receipt links the Armenian software source profile to the in-Odoo canonical export request and private preflight receipt paths, exposes the same private preflight command template for `$PRIVATE_TB_CSV`, `$PRIVATE_GL_CSV`, and the closed period, and now carries the metadata-only pilot period recommendation for `2026-06-01` through `2026-06-30` plus the expected public TB/GL filenames. The upgrade-safe preparer attaches the same no-row request/receipt pattern to the owner-approved `Armosphera LLC TB/GL export (source software pending)` profile. Current development state has two Armosphera receipts, both showing `0/2` supplied files and both waiting for canonical private exports.
- The same receipt now exposes private drop-directory aggregate status from the public preflight contract: location exists, location is git-ignored, total top-level file count, canonical trial-balance candidate count, canonical general-ledger candidate count, pair-candidate readiness, and the next directory action. These fields are status counters only; they do not store private filenames, hashes, paths, source rows, row values, numeric totals, partner names, credentials, or private exports.
- The in-Odoo `Private Export Handoff Queue` rolls each receipt, the two private export file slots, the aggregate private drop-directory counters, and the Daily TB/GL Pair Readiness row into one read-only operator queue. It opens only the receipt, file requests, or pair-readiness row and does not read private files, store private identifiers, create imports, clear freshness, publish reports, or post journals.
- The in-Odoo `Daily TB/GL Pair Readiness` row for Armosphera now carries the same private drop-directory aggregate counters, so the daily source-of-record checkpoint itself shows whether the git-ignored drop directory is present, whether canonical TB/GL pair candidates exist, and what the next directory action is before any pair preflight or guarded import review can open.
- The in-Odoo `Private Export File Requests` menu renders two read-only rows per receipt: expected trial-balance and general-ledger filename pattern, required header count, slot status, next action, Odoo-pair readiness, and safety flags. Current development state has four Armosphera file-request rows: two trial-balance rows and two general-ledger rows, all `pending_private_export`, all `export_private_file`, all safe, and none able to open pair preflight or import review yet.
- The `Private Export Receipts` actions open only source-profile/export-request/file-request/preflight handoffs, and include an `Import Private Preflight JSON` action for the aggregate JSON output from the private preflight tool. That action updates only status/count/readiness fields, drops private file identifiers, stores no private paths/names/hashes/rows/values/totals/partner names, and blocks paired import until private export preflight and Odoo pair preflight are ready. When guarded pair import later succeeds from a ready receipt, the receipt shows the resulting draft review batches through a receipt link and non-private pair group key.
- Discovery does not store source rows, amounts, partner names, answer bodies, or credentials, and it does not create Odoo records, intakes, profiles, mappings, imports, or journals.
- The guarded source-intake lane can create the no-posting Armosphera development profile before private files exist, but the external-finance lane still requires a true Armosphera LLC TB/GL export before freshness, reporting readiness, statement consumers, ratios, trends, or dashboards can use real data.

Daily import checklist:

- The `Daily Import Checklist` menu is read-only and emits one row per active primary external source profile.
- Each row links the matching source onboarding package and starter CSV header coverage.
- In the current development database, three rows still collect first-source answers and three rows, including the Armosphera no-posting development profile, are in first-import state with guarded manual import preparation only.
- Rows can move later to owner review, first import, stale import, statement-summary review, or ready, but never mark import safe while Odoo journal posting is enabled or the onboarding package/starter CSV contract is missing.
- `Run Checklist Proof` creates temporary source-intake/profile records to exercise complete-answers, owner-review, import-first-dataset, and safe-to-import checklist states, then deletes all temporary rows and persists only proof counters.

Daily import runbook:

- The `Daily Import Runbook` menu is read-only and emits one row per active primary external source profile.
- Each row joins the daily checklist, first-source request, onboarding package/template coverage, source-intake counters, freshness state, reporting readiness state, latest published run, and report-row counters.
- In the current development database, rows without complete source intake stay at `collect_first_source_answers`; approved no-posting development rows move to first-import state, but none are reporting-ready or freshness-current until a real reviewed TB/GL import exists.
- The safety flags stay explicit: `external_source_only = true`, `creates_odoo_accounting_records = false`, `posts_journals = false`, and `confirms_batches = false`.
- Later daily operation can use `next_action_code` to distinguish answer collection, owner review, first import, stale-dataset refresh, statement-summary review, and ready states without using Odoo Accounting as the source ledger.

Daily import SLA queue:

- The `Daily Import SLA Queue` menu is read-only and emits one dispatch row per active primary external source profile.
- Each row translates the runbook next action into an SLA status: collecting answers, owner review, first import waiting, refresh due, statement-summary review, or reporting-ready.
- The row shows whether a daily schedule is active, whether an import is due today, overdue days, next expected import date, current freshness/reporting state, adapter-row counts, pair-readiness counts, and private-export waiting counts.
- The action buttons open the matching Daily Import Runbook row, Daily Import Adapter Queue rows, and Daily TB/GL Pair Readiness rows without creating imports or reading private files.
- The queue never fetches files, creates import runs, confirms batches, publishes reports, clears freshness, calls external services, stores credentials, or posts journals.

Daily import adapter queue:

- The `Daily Import Adapter Queue` menu is read-only and emits one row per active primary external source profile and expected import kind.
- The four installed starter profiles are `both` mode, so a clean install emits eight rows: trial balance and general ledger for Armenian software, 1C, UAE software, and generic CSV/Excel. The current development database also has two guarded no-posting Armenian pilot profiles, so the queue emits twelve rows.
- Each row names the guarded import wizard model, linked read-only source adapter contract, required header count, suggested daily period, delivery method, file format, next action, onboarding package coverage, freshness, and safety flags.
- Rows without complete source intake stay at `collect_source_answers`, with `adapter_kind = pending_source_answers`, `safe_to_prepare_file = false`, `connector_contract_required = false`, and `automatic_fetch_enabled = false`. Approved no-posting manual-upload rows can be safe to prepare files, but still do not fetch files automatically or post journals.
- The queue never fetches files, calls SFTP/API/email/shared-folder connectors, creates import runs/batches, stores credentials, or posts journals.
- The `Open Import Wizard` action is only available when a row is safe for guarded manual upload; it pre-fills profile and period defaults but does not parse a file by itself.

Daily TB/GL pair readiness:

- The `Daily TB/GL Pair Readiness` menu is read-only and emits one row per active primary external source profile configured for both trial balance and general ledger.
- Each row joins the Daily Import Runbook, the trial-balance and general-ledger adapter queue rows, both read-only source adapter contracts, and the latest private export receipt when one exists.
- Pair rows show whether both contracts are ready, whether both manual-upload lanes are ready, whether pair preflight can open, whether guarded pair import review can open, and whether the Armosphera private receipt is still waiting for canonical exports.
- Pair rows also show the latest confirmed trial-balance batch, latest confirmed general-ledger batch, published pair period, pair batch count, and published-pair status. A source is only published-pair ready when both batches are confirmed for the same period; missing TB, missing GL, missing pair, and period-mismatch states remain visible for review.
- For the current Armosphera handoff, the linked private receipts keep the seeded Armenian software profile and the owner-approved Armosphera intake-created profile blocked at canonical export until private export preflight and Odoo pair preflight are both ready.
- Reading the pair readiness view never fetches files, stores credentials, creates import runs/batches/lines, stores source rows, posts journals, creates Odoo accounting records, publishes reports, or clears freshness.

Source adapter contracts:

- The `Source Adapter Contracts` menu is read-only and exposes eight seeded contracts: trial balance and general ledger for Armenian software, 1C, UAE software, and generic CSV/Excel.
- Every contract is `manual_upload_ready`, supports daily guarded manual upload, names the matching import wizard model, and declares the required starter header count.
- Automatic fetch, network fetch attempts, credential storage, Odoo accounting-record creation, journal posting, and freshness clearance are all disabled on these contracts.
- The contract register is a parser/readiness contract, not a connector runtime: SFTP/API/email/shared-folder automation still requires a later explicit connector contract before any automatic fetch can be enabled.

Paired TB/GL preflight:

- Source profiles in `both` mode expose `Preflight TB/GL Pair`.
- The wizard validates trial-balance and general-ledger headers plus a bounded sample from both files in memory.
- Results store only aggregate status, row counts, missing-field counts, and row-numbered error codes; uploaded binaries are cleared after analysis.
- When launched from a private export receipt, the wizard writes only aggregate Odoo pair-preflight status/counts back to the receipt; it copies no source rows, file names, row values, numeric totals, or partner names.
- The wizard does not create import runs, batches, import lines, mappings, reports, journals, model calls, or accounting records, and it cannot clear freshness/reporting readiness by itself.

Paired TB/GL import for review:

- Source profiles in `both` mode expose `Import TB/GL Pair` after first-source answers and owner approval make the daily checklist safe; private receipt-driven paired import stays blocked until both the private export preflight and the Odoo pair preflight are ready.
- When launched from a private export receipt, the wizard carries that receipt as read-only context and revalidates receipt/profile match, private-preflight readiness, Odoo pair-preflight readiness, and guarded-import next action before creating draft review batches.
- The resulting trial-balance and general-ledger draft batches keep the same `Private Export Receipt` and non-private `Pair Import Group Key`, and the receipt exposes an `Open Review Batches` action for review traceability.
- Each draft review batch now exposes its review queue status and next action: newly parsed rows that balance but are unmapped point to account-mapping preparation, fully synthetic/reporting-mapped rows become ready for reviewer signoff, reviewed rows become ready for read-only confirmation, and confirmed rows are marked confirmed read-only.
- The wizard delegates to the guarded trial-balance and general-ledger import paths and creates two draft review batches in one transaction.
- If either side fails parser or traceability validation, both sides roll back so the operator does not get a half-imported TB/GL pair.
- The wizard does not confirm batches, publish reports, clear freshness, post journals, call external services, or call AI models.

Freshness gate:

- Source profiles can be marked as primary external source-of-record profiles.
- Source profiles with an Armosphera private receipt show a read-only Selected Current Dataset rollup with owner, TB/GL description, private evidence location, receipt status, next action, file counters, and safety flags.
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
