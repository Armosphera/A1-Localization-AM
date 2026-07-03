# Odoo Armenia Localization Implementation Plan

Date: 2026-07-03

## Current Evidence Snapshot

- Odoo Community upstream was downloaded into `upstream/odoo` from the official `odoo/odoo` GitHub repository on branch `19.0`.
- Current upstream checkout: `b3b8e0fdba75554d9a550d876b199b81d4de46fe`, dated 2026-07-03 17:01:56 UTC.
- Latest read-only upstream/custom module catalog was refreshed against `origin/19.0`:
  - 650 upstream open-source add-on manifests scanned;
  - 648 installable upstream modules;
  - 34 application modules;
  - 221 `l10n_*` localization modules;
  - 207 accounting localization modules;
  - 149 localizations with country metadata;
  - 125 localizations with `data/template`;
  - 98 localizations with account-template CSVs;
  - 90 localizations with tax-report data;
  - reference localizations `l10n_de`, `l10n_fr`, `l10n_sa`, `l10n_sa_edi`, `l10n_sa_withholding_tax`, and `l10n_gcc_invoice` are present;
  - all eight Armenia custom modules remain outside `upstream/odoo` and all custom dependency chains resolve to upstream or custom add-ons.
- Docker development stack is installed and running with `odoo:19.0` and `postgres:17`.
- Running Odoo reports `Odoo Server 19.0-20260630`.
- Local database `odoo_armenia_dev` exists.
- Installed Armenia development modules:
  - `l10n_am`
  - `l10n_am_ai`
  - `l10n_am_external_finance`
  - `l10n_am_bank_import`
  - `l10n_am_tax`
  - `l10n_am_einvoice`
  - `l10n_am_release`
  - `l10n_am_demo`
- Installed module versions:
  - `account`: `19.0.1.4`
  - `l10n_am`: `19.0.0.2.4`
  - `l10n_am_ai`: `19.0.0.7.0`
  - `l10n_am_external_finance`: `19.0.0.13.0`
  - `l10n_am_bank_import`: `19.0.0.1.1`
  - `l10n_am_tax`: `19.0.0.1.1`
  - `l10n_am_einvoice`: `19.0.0.1.1`
  - `l10n_am_release`: `19.0.0.1.0`
  - `l10n_am_demo`: `19.0.0.1.0`
- Verified custom tables:
  - `l10n_am_chart_source`
  - `l10n_am_chart_source_line`
  - `l10n_am_chart_load_proof`
  - `l10n_am_chart_approval_packet`
  - `l10n_am_tax_report_mapping`
  - `l10n_am_tax_return`
  - `l10n_am_tax_return_line`
  - `l10n_am_tax_vat_return_wizard`
  - `l10n_am_tax_profit_wizard`
  - `l10n_am_tax_employee_wizard`
  - `l10n_am_ai_source`
  - `l10n_am_ai_source_approval_packet`
  - `l10n_am_ai_rag_snippet`
  - `l10n_am_ai_rag_pipeline_proof`
  - `l10n_am_ai_backend`
  - `l10n_am_ai_memory_reference`
  - `l10n_am_ai_readiness_check`
  - `l10n_am_ai_copilot_request`
  - `l10n_am_ai_copilot_guardrail_proof`
  - `l10n_am_ai_copilot_response`
  - `l10n_am_ai_copilot_tool_call`
  - `l10n_am_ai_provider_config`
  - `l10n_am_ai_provider_policy`
  - `l10n_am_external_account_map`
  - `l10n_am_external_column_map`
  - `l10n_am_external_source_profile`
  - `l10n_am_external_source_question`
  - `l10n_am_external_source_answer_template`
  - `l10n_am_external_onboarding_package`
  - `l10n_am_external_source_intake`
  - `l10n_am_external_source_intake_approval_wizard`
  - `l10n_am_external_source_intake_proof`
  - `l10n_am_external_pipeline_proof`
  - `l10n_am_external_daily_checklist_proof`
  - `l10n_am_external_import_run`
  - `l10n_am_external_import_batch`
  - `l10n_am_external_import_line`
  - `l10n_am_external_financial_statement_summary_line`
  - `l10n_am_external_balance_sheet_line`
  - `l10n_am_external_balance_sheet_presentation_line`
  - `l10n_am_external_profit_loss_line`
  - `l10n_am_external_financial_analysis_metric`
  - `l10n_am_external_financial_ratio`
  - `l10n_am_external_financial_trend_line`
  - `l10n_am_external_finance_dashboard`
  - `l10n_am_external_daily_import_checklist_line`
  - `l10n_am_external_general_ledger_document_diagnostic`
  - `l10n_am_external_reporting_readiness_line`
  - `l10n_am_external_general_ledger_report_line`
  - `l10n_am_external_trial_balance_report_line`
  - `l10n_am_bank_statement_profile`
  - `l10n_am_bank_statement_run`
  - `l10n_am_bank_statement_line`
  - `l10n_am_bank_statement_match`
  - `l10n_am_einvoice_document`
  - `l10n_am_einvoice_document_line`
  - `l10n_am_einvoice_generate_wizard`
  - `l10n_am_release`
  - `l10n_am_release_line`
  - `l10n_am_release_snapshot_wizard`
  - `l10n_am_demo_run`
  - `l10n_am_demo_run_wizard`
- Armenia chart source review slice is installed:
  - read-only/accountant-review lane for chart source candidates inside `l10n_am`;
  - CSV wizard accepts Odoo-style account template fields such as `id`, `code`, `name`, `account_type`, `reconcile`, `non_trade`, and translated names such as `name@hy`;
  - validation checks numeric account codes, duplicate codes, required names, supported Odoo account types, receivable/payable reconciliation, dominant code length, and required default-account families;
  - source review records stay separate from Odoo `account.account` records and do not call chart-template loading;
  - exposes `Armenia Chart Review` under Accounting configuration.
- Armenia development chart-template slice is installed:
  - Odoo 19 localization template files are present under `l10n_am/data/template/` and are consumed by Odoo's chart loader, not imported as ordinary manifest data;
  - current draft data includes 92 accounts, 24 account groups, 4 tax groups, 4 taxes, and 2 fiscal positions;
  - account groups were made non-overlapping for Odoo 19 `account.group` prefix validation;
  - tax group, tax, and fiscal-position relation fields use Odoo localization-template reference columns so `base.am` and account references resolve through the chart loader;
  - tax CSV intentionally defines header tax records without custom repartition-line rows while CPA-approved tax mapping remains pending;
  - UI-visible chart-load proof records are available under `Armenia Chart Review > Run Chart Load Proof` and `Chart Load Proofs`;
  - latest committed chart-load proof passed for a temporary Armenia company: chart template `am`, country/fiscal country `AM`, 101 generated accounts, 4 taxes, required codes `1110`, `1210`, `1310`, `3110`, `6110`, and `7110`, POS receivable `1310`, sale/purchase VAT defaults, journal posting not attempted, and no smoke company left after rollback;
  - chart approval packet records are available under `Armenia Chart Review > Chart Approval Packets`;
  - the seeded `am` packet links accountant approval, CPA review, tax-mapping review, source references, template evidence, latest rollback proof, and safety deltas before an accountant-approved source candidate can be created;
  - latest live packet is blocked pending accountant/CPA/tax-mapping approvals and source references, with 92 account template rows, 4 tax rows, 0 missing required codes, 0 non-numeric/non-4-digit/duplicate code findings, 0 `account.account` delta, 0 `account.tax` delta, and no journal posting attempt;
  - this is a working development draft, not a production-certified Armenian chart.
- Armenia tax-report mapping catalog is installed:
  - 11 metadata-only mapping rows cover VAT, profit tax, and employee income-tax withholding starting points;
  - VAT rows map draft tax-template IDs for 20% output VAT, 20% input VAT, 0% export VAT, and net VAT position review;
  - profit-tax rows map draft revenue, expense, taxable-base, and tax-accrual starting points;
  - employee withholding row maps the draft withheld income-tax liability account only;
  - all rows remain `needs_cpa_review`, `metadata_only`, and `blocks_production`;
  - no native Odoo `account.report`, `account.report.line`, or `account.report.expression` records are created before CPA/legal approval.
- Armenia tax-return draft module is installed:
  - `l10n_am_tax` adds draft VAT, profit-tax, and employee-withholding return wizards;
  - the module creates `l10n_am.tax.return` and `l10n_am.tax.return.line` review records only;
  - three PDF report actions and three QWeb templates are registered;
  - every report template keeps a visible `DRAFT - NOT FOR FILING` watermark, including internally reviewed returns;
  - the state machine is `draft -> computed -> reviewed`; there is no `filed` state option;
  - safety fields prove certification/submission posture: `certification_status`, `src_submission_blocked`, and `filing_submission_attempted`;
  - `action_mark_filed()` is intentionally blocked and raises a user-facing error;
  - steady state has 0 persisted tax-return rows, 0 unblocked returns, and 0 filing attempts.
- Armenia e-invoice draft module is installed:
  - `l10n_am_einvoice` adds a local UBL 2.1 XML generation/review lane for Armenian e-invoice development;
  - document, document-line, UBL generator, wizard, and safe access metadata are registered in Odoo;
  - the module does not sign, upload, call SRC, or mutate Odoo accounting records beyond its own e-invoice document tables;
  - safety fields prove local-only posture: schema validation status, official submission status, SRC submission blocked, SRC submission attempted, PKI signing attempted, and provider upload attempted;
  - server actions for in-Odoo PKI signing, provider upload, and SRC submission intentionally raise user-facing errors;
  - steady state has 0 persisted e-invoice documents, 0 operator-upload rows, 0 unblocked documents, 0 SRC attempts, 0 PKI attempts, and 0 provider-upload attempts.
- Armenia release manifest/project-health module is installed:
  - `l10n_am_release` adds a read-only `Release & Health` snapshot lane for updateability checks across the separate Armenia add-ons;
  - latest live snapshot id `58` covers 8 installed Armenia modules, 8 manifest/live version alignments, 0 version mismatches, and 0 missing filesystem modules;
  - latest snapshot records 116 custom-module test methods, 167 source files, 14264 Python LOC, and 0 account-move/account/account-tax deltas;
  - focused release-module post-install run executed 6 post-tests / 8 test methods with 0 failures and 0 errors;
  - the snapshot proves coordination state only and does not load charts, create accounts, create taxes, post journals, crawl sources, call models, file returns, or submit e-invoices.
- First external-finance implementation slice is installed:
  - read-only trial-balance CSV upload wizard;
  - source answer template, guarded source-intake approval wizard, source intake, source profile, import batch, and import line views;
  - finance menus for Source Intake Questions, Source Answer Templates, Import Answer Template, Source Intake, Source Profiles, Import Trial Balance, Import Batches, Import Lines, Run Checklist Proof, Checklist Proofs, Run Sample Pipeline Proof, and Pipeline Proofs;
  - checksum duplicate guard using Odoo 19 `models.Constraint`;
  - validation fields for row count, total debit, total credit, balance difference, validation basis, and status.
- First-source operator intake slice is installed:
  - read-only source-question records list the exact operator/owner questions before a first real source packet is filled;
  - 17 active source questions are seeded: 13 required/blocking common questions and 4 family-specific guidance questions for Armenian software, 1C, UAE tools, and generic CSV/Excel;
  - the question registry is exposed as `Source Intake Questions` and does not create profiles, imports, mappings, batches, reports, journals, or approvals;
  - four read-only blank answer templates are seeded under `Source Answer Templates`, one per source family;
  - each answer template renders the 13 required/blocking common questions plus one family-specific guidance question as JSON with blank `answer` values;
  - the answer-template registry does not fill intake answers, create profiles, import files, create mappings, confirm batches, publish reports, post journals, or approve a source;
  - four read-only source onboarding packages are seeded under `Source Onboarding Packages`, one each for Armenian software, 1C, UAE accounting software, and generic CSV/Excel;
  - each onboarding package opens the matching blank template, opens the matching question packet, or pre-fills the import wizard without creating source profiles, importing rows, creating mappings, confirming batches, publishing reports, posting journals, or approving a source;
  - each onboarding package carries header-only starter CSVs for trial balance and general ledger, with 8 TB headers, 10 GL headers, and Armenian/Cyrillic/UAE/generic source-family header choices;
  - the read-only `Daily Import Checklist` menu emits one operator row per active primary external source profile, links the matching onboarding package, and keeps all starter rows at `collect_first_source_answers` until source-intake packets exist;
  - the checklist currently shows 4 package-backed rows, 4 answer-needed rows, 0 import-needed rows, 0 safe-to-import rows, 0 owner-review rows, and 0 unsafe rows;
  - `Run Checklist Proof` creates temporary source-answer/profile states covering missing answers, owner review, ready for profile, and profile created, queries the real checklist transitions, deletes the temporary rows, and persists only proof counters;
  - latest persisted checklist proof id `6` passed with 5 temporary profiles, 4 temporary intakes, 4 checklist rows, 1 complete-answer row, 1 owner-review row, 2 import-first rows, 2 safe-to-import rows, cleanup confirmed, and 0 source/intake/import/accounting deltas;
  - latest persisted source-intake proof id `5` passed with 4 templates, 4 temporary intakes, 4 owner-approved intakes, 4 profile-created intakes, 4 temporary profiles, 393 column maps, cleanup confirmed, and 0 source/intake/mapping/import/accounting deltas;
  - `Import Answer Template` validates filled JSON and creates only a source-intake packet with `approval_status = answers_collected`;
  - imported intake packets stay in owner-review state until explicitly owner-approved through the `Approve Source Intake` wizard;
  - the import wizard does not create source profiles, import source rows, create mappings, confirm batches, publish reports, post journals, or approve a source;
  - owner approval requires the exact phrase `I approve this external source intake` plus the safety acknowledgement, and direct creates or writes to `approval_status = owner_approved` are blocked;
  - editable source-intake packets capture software identity, software version, operator role, source family, TB/GL scope, cadence, freshness tolerance, delivery method, file format, encoding, delimiter, date format, language, sample-file status, header-row status, account-code sample/pattern, currency source, chart-alignment answer, and TB/GL headers;
  - readiness statuses distinguish missing answers, needs owner review, ready for profile, profile created, and blocked by owner;
  - creating a source profile from an intake is blocked until all required answers are present and the intake is owner-approved through the guarded wizard;
  - created source profiles keep `allow_odoo_journal_posting = false`;
  - the intake action does not import files, create account mappings, confirm batches, publish reports, or post Odoo journals.
- Source-family column mapping slice is installed:
  - profile-scoped editable column mappings for trial-balance and general-ledger imports;
  - starter source profiles are installed for generic CSV/Excel, Armenian accounting software, 1C/Russian exports, and UAE-style exports;
  - all starter source profiles use trial-balance plus general-ledger mode and keep Odoo journal posting disabled;
  - starter source profiles generated 393 editable column alias mappings across both import modes;
  - default alias templates for generic CSV/Excel, Armenian accounting software, 1C/Russian exports, and UAE-style exports;
  - Unicode-aware header normalization so Armenian and Cyrillic headers survive matching;
  - source profiles expose a `Prepare Column Maps` action;
  - trial-balance and general-ledger wizards consult profile column mappings before falling back to built-in aliases.
- External account mapping slice is installed:
  - profile-scoped mapping registry for imported account codes;
  - normalized duplicate guard per source profile and external account code;
  - mapping statuses: unmapped, mapped to Odoo account, ignored for reporting, synthetic reporting account;
  - statement classification metadata: section, optional subsection, and normal balance;
  - batch-level mapping coverage counters;
  - batch-level statement classification coverage counters;
  - line-level mapping status and mapped Odoo account display;
  - `Prepare Mappings` action that creates missing draft mapping rows from an imported batch.
- Confirmed trial-balance reporting slice is installed:
  - read-only Odoo `_auto = False` SQL view over confirmed import batches;
  - carries profile, batch, company, period, currency, source account code/name, mapping status, statement classification, mapped Odoo account, debits, credits, and balances;
  - filters to `confirmed` read-only batches;
  - exposes a read-only `Trial Balance Report` menu with search/group filters for mapping and statement classification.
- General-ledger implementation slice is installed:
  - read-only general-ledger CSV upload wizard;
  - accepts date, document, journal, partner, account, label, debit, and credit fields;
  - validates account code, posting date, import period, document reference, one-sided debit/credit rows, and batch debit/credit balance;
  - reuses source-profile mappings and statement classifications;
  - exposes a read-only `General Ledger Report` menu with document/date/partner/account traceability.
- GL document diagnostics slice is installed:
  - read-only Odoo `_auto = False` SQL view grouped by GL batch, entry/document reference, posting date, and partner;
  - carries line count, debit, credit, balance, and balanced/unbalanced status per document group;
  - batch-level counters show total GL document groups and unbalanced GL document groups;
  - GL batches are blocked from review/confirmation if any document group is unbalanced;
  - exposes a read-only `GL Document Diagnostics` menu.
- Import run tracking slice is installed:
  - every successful manual trial-balance or general-ledger upload creates an `External Import Run`;
  - run records capture profile, company, period, source file name, checksum, import kind, run type, timestamps, linked batch, and live validation/reporting outcomes;
  - run publication status stays `blocked` until the linked batch reaches confirmed read-only state;
  - confirmed batches flip the linked run to `published` for downstream read-only report views;
  - scheduled/API lanes are reserved as placeholders and do not fetch or post data yet.
- Source-of-record freshness gate slice is installed:
  - source profiles carry source-of-record role, expected import frequency, freshness tolerance days, latest published run, latest published period end, next expected import date, readiness flag, and freshness status;
  - starter source profiles are marked as primary external daily sources with one-day tolerance and no Odoo journal posting;
  - freshness is `missing` until a confirmed read-only batch publishes a run for the profile;
  - downstream reporting can distinguish installed import capability from current source-of-record data;
  - no scheduled fetch, API pull, journal posting, or report mutation is performed by the freshness gate.
- Reporting readiness gate slice is installed:
  - read-only Odoo `_auto = False` SQL view over external source profiles, latest confirmed import run, report rows, and financial statement summary rows;
  - exposes readiness statuses: ready, missing source data, stale source data, missing statement summary, and not required;
  - exposes source family, source-of-record role, import cadence, freshness status, latest period, next expected import, report row counts, summary row count, and statement summary balance;
  - derives latest confirmed data directly from import run and batch records instead of copying financial facts into a second mutable store;
  - exposes a read-only `Reporting Readiness` menu before financial statement consumers.
- Financial statement summary slice is installed:
  - read-only Odoo `_auto = False` SQL view over confirmed external trial-balance and general-ledger batches;
  - groups rows by batch, profile, period, import kind, statement section, subsection, and normal balance;
  - excludes mappings marked ignored;
  - exposes opening, period, closing, debit-minus-credit, and normal-balance-positive amounts for statement construction and later analysis;
  - exposes a read-only `Financial Statement Summary` menu.
- External statement consumer slice is installed:
  - read-only Balance Sheet and Profit and Loss Odoo `_auto = False` SQL views;
  - both views derive from the financial statement summary and reporting-readiness views;
  - Balance Sheet rows are limited to current assets, non-current assets, current liabilities, non-current liabilities, and equity;
  - Profit and Loss rows are limited to income, cost of sales, expenses, and VAT/tax sections;
  - both views only expose rows where the latest external source dataset is reporting-ready;
  - exposes read-only `Balance Sheet` and `Profit and Loss` menus without copying report rows into mutable records.
- Balance Sheet presentation slice is installed:
  - read-only Odoo `_auto = False` SQL view over report-ready financial statement summaries;
  - keeps source Balance Sheet rows visible while adding subtotal lines;
  - adds current-period result under equity until an approved retained-earnings roll-forward is implemented;
  - adds equity including current result, liabilities and equity including current result, and balance gap after current result;
  - exposes a read-only `Balance Sheet Presentation` menu without posting retained earnings or editing imported source rows.
- Financial analysis metric slice is installed:
  - read-only Odoo `_auto = False` SQL view over report-ready financial statement summaries;
  - derives scale, liquidity, leverage, profitability, and reconciliation metrics;
  - exposes total assets, total liabilities, equity before current result, current-period result, equity including current result, working capital, current ratio, debt-to-equity, net profit margin, and balance gap after current result;
  - blocks all metric rows while the external source profile is missing, stale, or otherwise not reporting-ready;
  - exposes a read-only `Financial Analysis` menu without copying report packages or posting Odoo journals.
- Financial trend/delta slice is installed:
  - read-only Odoo `_auto = False` SQL view over the same financial-analysis metric definitions;
  - includes confirmed historical periods for the same source profile only while the latest profile dataset is reporting-ready;
  - exposes previous period, current value, previous value, amount delta, ratio delta, percent change, trend status, and trend message;
  - covers total assets, total liabilities, equity before current result, current-period result, equity including current result, working capital, current ratio, debt-to-equity, net profit margin, and balance gap after current result;
  - exposes a read-only `Financial Trends` menu without copying report packages or posting Odoo journals.
- Financial ratio/dashboard slice is installed:
  - read-only Odoo `_auto = False` `Financial Ratios` view exposes only ratio metrics from reporting-ready batches;
  - read-only Odoo `_auto = False` `Finance Dashboard` view exposes one row per active primary external source profile with freshness/readiness status, totals, and headline ratios;
  - installed daily freshness-check cron re-evaluates source-profile freshness without fetching files, calling APIs, creating import runs, posting journals, or creating report rows;
  - steady state currently has 4 dashboard rows, 0 ratio rows because no real reporting-ready source dataset exists, and 1 active freshness cron.
- External finance sample pipeline proof slice is installed:
  - `Run Sample Pipeline Proof` creates temporary synthetic trial-balance and general-ledger source profiles, synthetic mappings, import runs, import batches, and import lines;
  - it confirms two trial-balance batches and one balanced general-ledger batch, then queries Trial Balance Report, General Ledger Report, GL Document Diagnostics, Financial Statement Summary, Reporting Readiness, Balance Sheet, Balance Sheet Presentation, Profit and Loss, Financial Analysis, Financial Ratios, and Financial Trends;
  - it deletes all temporary profiles, mappings, runs, batches, and lines before persisting the proof record;
  - the persisted `Pipeline Proofs` record stores counters, explicit statement package values, and cleanup deltas only;
  - latest persisted proof id `20` passed with 2 temporary profiles, 3 runs, 3 batches, 20 lines, 14 mappings, 14 TB report rows, 6 GL report rows, 19 statement-summary rows, 2 reporting-ready rows, 8 Balance Sheet rows, 4 Profit and Loss rows, 20 analysis rows, 6 ratio rows, 30 trend rows, 2 dashboard-ready rows, 0 unbalanced GL document groups, 0 cleanup deltas, 0 `account.move` delta, 0 `account.move.line` delta, and no journal posting attempt;
  - statement package values from the latest proof are total assets `10000`, total liabilities `1500`, current-period result `2500`, equity including current result `8500`, balance gap `0`, current ratio `4.666666666666667`, debt-to-equity `0.17647058823529413`, net profit margin `0.8333333333333334`, 10 trend rows with previous values, and 8 trend rows with deltas.
- Bank statement import slice is installed:
  - read-only CAMT.052, MT940, and generic Armenian-bank CSV parser lane;
  - three active starter bank-statement profiles are installed for Ameriabank CAMT.052, Ameriabank MT940, and generic Armenian-bank CSV;
  - imported files create `l10n_am.bank.statement.run` and `l10n_am.bank.statement.line` review records only;
  - best-effort match proposals can reference partners or open move lines for accountant review;
  - the wizard and parsers do not create `account.move`, `account.move.line`, `account.payment`, journal entries, live bank API calls, scheduled fetches, or postings.
- Trial-balance wizard smoke test passed:
  - parsed 3 rows;
  - total debit `100000.0`;
  - total credit `100000.0`;
  - difference `0.0`;
  - status `balanced`;
  - state advanced to `confirmed` read-only;
  - smoke records were deleted after validation.
- Account mapping smoke test passed:
  - initial import status `balanced`, mapping coverage `incomplete`;
  - initial mapping counters: mapped `0`, unmapped `3`, ignored `0`, synthetic `0`;
  - `Prepare Mappings` created mapping rows for `1110`, `2110`, and `3110`;
  - final mapping counters: mapped `1`, unmapped `0`, ignored `0`, synthetic `2`;
  - final mapping coverage `complete`;
  - state advanced to `confirmed` read-only;
  - smoke records were deleted after validation.
- Trial-balance reporting smoke test passed:
  - confirmed batch state `confirmed`, mapping coverage `complete`;
  - reporting SQL view returned 3 rows;
  - total period balance `0.0`;
  - mapping statuses carried through as `mapped`, `synthetic`, `synthetic`;
  - source account balances were `1110 = 100000.0`, `2110 = -40000.0`, `3110 = -60000.0`;
  - smoke records were deleted after validation.
- Statement classification smoke test passed:
  - initial coverage: mapping `incomplete`, classification `incomplete`, unclassified lines `3`;
  - final coverage: mapping `complete`, classification `complete`, classified lines `3`, unclassified lines `0`;
  - report rows carried sections `asset_current`, `liability_current`, `equity`;
  - report rows carried normal balances `debit`, `credit`, `credit`;
  - report total period balance remained `0.0`;
  - smoke records were deleted after validation.
- General-ledger smoke test passed:
  - imported 4 GL rows across documents `INV-001` and `BILL-001`;
  - import kind `general_ledger`;
  - initial status `balanced`, mapping `incomplete`, classification `incomplete`;
  - total debit `150000.0`, total credit `150000.0`, difference `0.0`;
  - final status `balanced`, mapping `complete`, classification `complete`;
  - final counters: mapped `1`, synthetic `3`, classified `4`, unclassified `0`;
  - confirmed read-only batch produced 4 GL report rows and 0 trial-balance report rows;
  - GL report total balance remained `0.0`;
  - smoke records were deleted after validation.
- GL document diagnostics smoke test passed:
  - balanced GL batch produced 2 diagnostic groups, 0 unbalanced groups, and status `complete`;
  - diagnostic rows for `INV-100` and `BILL-100` each balanced to `0.0`;
  - balanced diagnostic batch advanced to `confirmed` read-only;
  - deliberately document-unbalanced GL batch produced 2 diagnostic groups, 2 unbalanced groups, and status `incomplete`;
  - deliberately unbalanced diagnostic rows showed `INV-200 = 20000.0` and `BAL-200 = -20000.0`;
  - unbalanced diagnostic batch was blocked from review;
  - smoke records were deleted after validation.
- Import run tracking smoke test passed:
  - manual GL upload created a linked run and draft batch;
  - initial run state was `parsed`, publication status `blocked`, batch status `draft`, validation `balanced`, mapping `incomplete`, classification `incomplete`, and GL diagnostics `complete`;
  - after mappings/classifications and read-only confirmation, the same run reported publication status `published`, batch status `confirmed`, validation `balanced`, mapping `complete`, classification `complete`, and GL diagnostics `complete`;
  - confirmed GL report returned 2 rows and trial-balance report returned 0 rows for the GL batch;
  - the run `Open Batch` action resolved back to the linked batch;
  - smoke records were deleted after validation.
- Financial statement summary smoke test passed:
  - confirmed trial-balance batch produced 3 summary rows for `asset_current`, `liability_current`, and `equity`;
  - trial-balance summary closing balances netted to `0.0`;
  - confirmed general-ledger batch produced 3 summary rows for `asset_current`, `income`, and `expense`;
  - general-ledger summary period balances netted to `0.0`;
  - normal-balance-positive amounts were exposed for debit and credit normal sections;
  - linked import runs for both batches reported publication status `published`;
  - smoke records were deleted after validation.
- Source-family column mapping smoke tests passed:
  - module data installed four safe starter profiles: generic CSV/Excel, Armenian accounting software, 1C, and UAE accounting software;
  - all four starter profiles have `allow_odoo_journal_posting = false`;
  - starter profiles prepared 393 editable column mappings;
  - prepared mappings covered Armenian, Cyrillic/1C, UAE-style, and generic header aliases for both trial balance and general ledger;
  - 1C/Russian trial-balance profile generated 48 column alias mappings;
  - Cyrillic trial-balance headers such as `Код счета`, `Оборот Дт`, and `Сальдо конечное Кт` imported successfully;
  - imported 1C-style trial balance balanced with 3 rows, debit `100000.0`, credit `100000.0`, and statement summary closing balance `0.0`;
  - 1C/Russian general-ledger profile generated 72 column alias mappings;
  - Cyrillic general-ledger headers such as `Дата`, `Документ`, `Счет`, `Дебет`, and `Кредит` imported successfully;
  - imported 1C-style general ledger balanced with 2 rows, GL diagnostics `complete`, GL report balance `0.0`, and one balanced diagnostic group;
  - smoke records were deleted after validation.
- Source-of-record freshness smoke test passed:
  - a temporary primary external daily profile started with no published dataset;
  - a temporary balanced, mapped, classified, confirmed read-only trial-balance batch published its linked import run;
  - the profile freshness status became `current`, source-of-record readiness became `true`, and latest published period end was set to `2026-07-03`;
  - temporary smoke profile, mappings, run, batch, and lines were deleted after validation;
  - installed starter profiles remain correctly blocked as missing fresh data until a real daily source export is confirmed.
- Reporting readiness smoke test passed:
  - steady-state read-only readiness view has 4 rows for the 4 starter source profiles;
  - steady-state rows are blocked with `missing_source_data` because no real daily source dataset has been confirmed;
  - a temporary balanced, mapped, classified, confirmed read-only trial-balance batch produced readiness `ready`;
  - the temporary readiness row exposed 3 financial statement summary rows, 3 trial-balance report rows, statement summary balance `0.0`, and freshness `current`;
  - temporary smoke profile, mappings, run, batch, and lines were deleted after validation.
- External statement consumer smoke test passed:
  - steady-state Balance Sheet and Profit and Loss views stay empty while starter source profiles are missing real source data;
  - a temporary balanced, mapped, classified, confirmed read-only trial-balance batch produced readiness `ready`;
  - the temporary batch produced 5 financial statement summary rows, 3 Balance Sheet rows, and 2 Profit and Loss rows;
  - the temporary batch validation status stayed `balanced`, mapping coverage `complete`, classification coverage `complete`, and balance difference `0.0`;
  - temporary smoke mappings, run, batch, and lines were deleted after validation.
- Balance Sheet presentation smoke test passed:
  - steady-state Balance Sheet Presentation rows stay empty while starter source profiles are missing real source data;
  - a temporary balanced, mapped, classified, confirmed read-only trial-balance batch produced readiness `ready`;
  - the temporary batch produced 10 presentation rows: 3 source rows and 7 subtotal/current-result/reconciliation rows;
  - key presentation values were total assets `100000.0`, current-period result `20000.0`, equity including current result `70000.0`, liabilities and equity including current result `100000.0`, balance gap after current result `0.0`, and balance-check status `ok`;
  - temporary smoke mappings, run, batch, and lines were deleted after validation.
- Financial analysis metric smoke test passed:
  - steady-state financial analysis metrics stay empty while starter source profiles are missing real source data;
  - a temporary balanced, mapped, classified, confirmed read-only trial-balance batch produced readiness `ready`;
  - the temporary batch produced 10 metric rows;
  - key metric values were total assets `100000.0`, current-period result `20000.0`, working capital `70000.0`, current ratio `3.3333333333333335`, debt-to-equity `0.42857142857142855`, net profit margin `0.5`, and balance gap after current result `0.0`;
  - temporary smoke mappings, run, batch, and lines were deleted after validation.
- Financial trend/delta smoke test passed:
  - steady-state financial trend rows stay empty while starter source profiles are missing real source data;
  - temporary two-period confirmed trial-balance data produced 20 trend rows;
  - prior-period total assets were marked `baseline`;
  - latest total assets were `100000.0`, previous total assets were `80000.0`, delta was `20000.0`, and percent change was `0.25`;
  - current-period result delta was `10000.0`;
  - net profit margin delta was `0.0`;
  - temporary smoke mappings, runs, batches, and lines were deleted after validation.
- Financial ratio/dashboard smoke tests passed:
  - financial ratio and finance dashboard SQL views exist;
  - dashboard returns one row per active primary source profile and includes all 4 starter profiles;
  - ratio view returns only reporting-ready ratio rows and is empty in steady state while no real source data exists;
  - daily freshness-check cron entrypoint runs without creating import runs or source profiles;
  - daily freshness-check cron is registered with a one-day interval.
- Daily import checklist smoke tests passed:
  - the daily import checklist SQL view exists;
  - the checklist returns one row per active primary external source profile and includes all 4 starter profiles;
  - every row is backed by a source onboarding package with at least 8 TB headers, 10 GL headers, and starter CSVs;
  - with no source-intake packets, every row stays at `collect_first_source_answers`, requires answers, and keeps import/safe-to-import false.
- Daily checklist proof tests passed:
  - the proof creates temporary source-answer/profile states for missing answers, owner review, ready-for-profile, and profile-created;
  - it produces checklist rows for complete answers, owner review, first import, and safe-to-import transitions;
  - it deletes temporary source-intake/profile rows and leaves source profile, source intake, import run, import batch, import line, account move, and account move line counts unchanged.
- External-finance focused post-install tests passed:
  - focused post-install run executed 34 post-tests / 64 Odoo-reported tests with 0 failures and 0 errors;
  - the sample pipeline proof test created temporary profiles, runs, batches, mappings, and import lines, then deleted them and left only the proof counters;
  - the daily checklist proof test created temporary source-answer/profile states, then deleted them and left only the proof counters;
  - the focused suite also covered source questions, answer templates, onboarding packages, answer import, guarded source-intake owner approval, dashboards, reporting views, bank/e-invoice/tax/AI/release integration safety, and the no-journal-posting contract;
  - one chart-specific integration test skipped because this deployment has not activated the Armenian chart in company settings.
- Source-question catalog tests passed:
  - the seeded catalog has 17 active questions;
  - required profile-gate fields cover software identity, delivery/file metadata, header status, account-code sample, currency source, chart alignment, TB/GL headers, and freshness tolerance;
  - family-specific guidance covers Armenian software, 1C, UAE software, and generic CSV/Excel;
  - reading the catalog does not create source intakes or source profiles.
- Bank statement import tests passed:
  - seeded bank profiles are metadata-only and do not create import runs;
  - generic CSV parsing handles Armenian headers `Ամսաթիվ`, `Փաստաթուղթ`, and related bank-export columns;
  - CAMT.052 rejects malformed XML, DTD, and XXE attempts;
  - MT940 and generic CSV parser smoke tests pass;
  - the import wizard creates parsed review rows and leaves `account.move` and `account.move.line` counts unchanged.
- Tax report mapping catalog tests passed:
  - active mapping catalog has at least 11 rows across VAT, profit tax, and employee income-tax withholding;
  - all mapping rows remain `needs_cpa_review`, `metadata_only`, and production-blocking;
  - mapped tax-template IDs are checked against `account.tax-am.csv` instead of ordinary `env.ref()` XML IDs, matching Odoo chart-loader behavior;
  - the catalog does not create native Odoo `account.report`, `account.report.line`, or `account.report.expression` records.
- Tax return draft module tests passed:
  - focused post-install run executed 9 tests with 0 failures;
  - VAT, profit-tax, and employee-withholding wizards create computed draft returns;
  - report actions are registered for all three return types;
  - QWeb templates are registered for all three PDF reports;
  - reviewed returns remain draft/audit-only and cannot be marked filed;
  - reset-to-draft removes generated lines without submitting, posting, or certifying anything.
- E-invoice local generator tests passed:
  - focused post-install run executed 8 tests with 0 failures;
  - UBL generator emits the UBL 2.1 namespaces locally and does not include network URLs;
  - unposted invoices are rejected by the generation action;
  - a real posted customer invoice can generate a draft e-invoice document through the wizard;
  - the successful wizard path does not create additional `account.move`, `account.move.line`, or `account.payment` records;
  - in-Odoo PKI signing, provider upload, and SRC submission actions are blocked with user-facing errors.
- Source-intake smoke test passed:
  - a temporary intake with missing answers produced readiness `missing_answers` and missing-answer count `10`;
  - profile creation was blocked while answers were missing;
  - after required answers were filled but before owner approval, readiness became `needs_owner_review` and profile creation remained disabled;
  - after temporary owner approval, readiness became `ready_for_profile`;
  - profile creation produced a temporary `l10n_am.external.source.profile` with source family `armenian_software`, import mode `trial_balance`, and Odoo journal posting disabled;
  - temporary smoke intake and source profile were deleted after validation.
- Armenia chart source review smoke tests passed:
  - valid six-row temporary chart candidate validated with code digits `4`;
  - coverage proved required account families: receivable, payable, income, expense, and equity;
  - real Odoo `account.account` count remained unchanged before and after import;
  - invalid temporary chart candidate reported duplicate account codes, unsupported account type, and missing required families without creating accounts;
  - smoke records were deleted after validation.
- Armenia chart approval packet tests passed:
  - focused `l10n_am` post-install run executed 10 post-tests with 0 failures and 0 errors;
  - seeded `am` packet evaluates to `blocked` while accountant/CPA/tax mapping approvals and source references are missing;
  - blocked packet cannot create a source candidate and leaves `l10n_am.chart.source`, `account.account`, and `account.tax` counts unchanged;
  - a temporary fully approved packet can create only a validated `l10n_am.chart.source` candidate from `account.account-am.csv`;
  - the approved temporary path still leaves live `account.account`, `account.tax`, journal entries, and postings unchanged.
- AI source registry records are installed as metadata only:
  - `arlis.am`, source type `law`, rank `10`;
  - `petekamutner.am`, source type `tax_authority`, rank `20`;
  - `datalex.am`, source type `court`, rank `30`;
  - `accountant.am`, source type `commentary`, rank `40`;
  - all have `crawl_allowed = false`, `index_allowed = false`, `approval_status = pending`, and readiness `blocked`.
- AI RAG source approval packets are installed:
  - four packets cover `arlis.am`, `petekamutner.am`, `datalex.am`, and `accountant.am`;
  - all four remain blocked until owner approval, legal review, robots/storage policy, and crawl/index policy are explicitly approved;
  - current gate shows 0 source writes applied, 0 crawl attempts, 0 index attempts, 0 model-call attempts, and 0 credential/accounting/posting/filing allowances.
- AI sample RAG proof records are installed:
  - latest proof id `5` passed with synthetic official-law/tax/commentary snippets, `Metric-AI/armenian-text-embeddings-2-base` as the embedding candidate, and `Tweeties/tweety-7b-armenian-v24a` as the generation candidate;
  - current database has 2 passed proof records and 0 persistent real-snippet rows;
  - proof cleanup leaves 0 persistent snippets and 0 source/backend/snippet/request/response/tool-call/accounting deltas;
  - proof safety flags show no crawl, index, embedding call, generation call, accounting mutation, journal posting, or filing submission attempt.
- AI copilot readiness gate slice is installed:
  - source records now carry approval status, robots review status, storage policy, readiness status, and last-reviewed date;
  - backend candidates are seeded for Odoo Enterprise AI, local Armenian generation, Gemma fallback routes, Armenian embeddings, multilingual fallback generation, and translation bridge roles;
  - all seeded backend candidates start blocked with model calls disabled and no credentials configured;
  - readiness checks count approved sources, embedding backends, and generation backends before any RAG activation;
  - readiness checks explicitly record that no crawling, indexing, or model calls were attempted.
- AI copilot request packet slice is installed:
  - Odoo users can create a `Copilot Requests` record with question, language, topic, and company context;
  - `Prepare Policy Packet` resolves approved source/backend/memory readiness into a blocked or ready state;
  - seeded state stays blocked because no source, embedding backend, or generation backend is owner-approved;
  - request records explicitly prove no crawling, indexing, model calls, accounting-record mutations, journal posting, or filing submission happened.
- AI copilot guardrail proof slice is installed:
  - `Run Copilot Guardrail Proof` creates one temporary Armenian copilot request over the seeded `arlis.am`, `petekamutner.am`, `datalex.am`, and `accountant.am` metadata;
  - the proof confirms the request blocks before source/backend approval, detects Armenian, keeps ARLIS first by official-source authority order, and leaves all real sources/backends metadata-only;
  - the proof deletes the temporary request and persists only counters;
  - latest proof id `2` passed with 4 named sources, 10 backend candidates, blocked refusal confirmed, cleanup confirmed, and 0 request/response/tool/accounting deltas;
  - proof safety flags show no crawl, index, model call, accounting mutation, journal posting, or filing submission attempt.
- AI provider facade and policy slice is installed:
  - provider policy records evaluate Enterprise bridge versus Community RAG readiness without storing credentials or executing calls;
  - provider candidates remain blocked until source policy, backend approval, credentials, and network/model-call flags are explicitly approved;
  - `OdooOnlineProvider` has a mocked proxy-path test proving the Enterprise bridge sends a read-only Armenia copilot payload with `tools_enabled = false` and `sources = l10n_am_ai`;
  - the `/l10n_am_ai/ask` controller is wired to the same read-only request/response audit tables and provider gate.
- AI readiness and copilot request smoke tests passed:
  - focused `l10n_am_ai` post-install run executed 28 post-tests / 42 Odoo-reported tests with 0 failures and 0 errors;
  - seeded state showed 4 source records and 10 backend candidates, all blocked;
  - default readiness check stayed blocked with no approved RAG source, no approved embedding backend, and no approved generation backend;
  - a temporary approved local source plus approved local embedding and generation backends produced a ready check;
  - both blocked and ready checks recorded `crawl_attempted = false`, `index_attempted = false`, and `model_calls_attempted = false`;
  - seeded copilot request preparation produced a blocked policy packet with the same no-side-effect flags;
  - the copilot guardrail proof produced a blocked Armenian request over the four named source domains, then deleted it with clean request/response/tool/accounting deltas;
  - a temporary approved local source plus approved embedding/generation backends produced a ready request packet without executing a model;
  - provider facade, mocked Odoo Online proxy payload, provider policy, and language-aware router tests passed without making real network/model calls;
  - temporary smoke records were deleted after validation.
- Sample file for manual import testing: `docs/external-trial-balance-sample.csv`.
- Sample file for manual GL testing: `docs/external-general-ledger-sample.csv`.
- Local Odoo Community source contains 626 top-level add-on directories, including 221 `l10n_*` localization directories.
- Repeatable sync/readiness checker is installed:
  - command: `./tools/odoo_armenia_sync_check.py --json-out docs/odoo-armenia-sync-check-latest.json --markdown-out docs/odoo-armenia-sync-check-latest.md`;
  - latest checker status: `development_ready_blocked_by_owner_gates`;
  - passes upstream Odoo 19 synchronization, upstream add-on inventory, module-catalog sync, custom manifests, live module install state, custom module version alignment, custom tables/views, development chart-template files, development chart integrity, chart-load proof, chart accountant approval packet, tax-report mapping catalog, tax-return audit-only module, e-invoice local generator, AI RAG source approval packets, AI copilot guardrail proof, AI RAG sample pipeline proof, external-finance source questions, external-finance answer templates, external-finance onboarding packages, external-finance daily import checklist, external-finance daily checklist proof, external-finance sample pipeline proof, external-finance statement package proof, bank-statement import, release manifest snapshot, and external-finance source-of-record lane;
  - includes a development chart-template file check showing 92 accounts, 24 groups, 4 tax groups, 4 taxes, and 2 fiscal positions;
  - includes a development chart-integrity check showing duplicate codes `0`, non-digit codes `0`, non-4-digit codes `0`, required accounts `10/10`, required taxes `2/2`, required families `6/6`, group overlaps `0`, and tax-country mismatches `0`;
  - includes a chart-load proof gate showing 1 proof record, latest `passed`, chart `am`, 101 accounts, 4 taxes, 0 missing required codes, rollback confirmed `true`, and POS receivable `1310`;
  - includes a chart accountant approval packet gate showing 1 packet, blocked `1`, ready `0`, applied `0`, 92 account template rows, 4 tax template rows, 0 missing required codes, 0 non-digit/non-4-digit/duplicate findings, 0 account/tax deltas, and journal posting `false`;
  - includes a tax-report mapping catalog gate showing 11 active metadata-only mappings across VAT, profit tax, and employee withholding, plus a separate CPA approval/account-report implementation gate that remains blocked;
  - includes a tax-return audit-only gate showing 1 return model, 1 line model, 3 safety fields, 0 filed state options, 3 report actions, 3 report templates, 3 wizard actions, 3 wizard views, 0 unblocked returns, and 0 filing attempts;
  - includes an e-invoice local generator gate showing installed document/line/UBL models, 6 safety fields, 1 wizard action, 1 wizard view, safe access rules, 0 steady-state documents, 0 unblocked documents, 0 SRC attempts, 0 PKI attempts, and 0 provider-upload attempts;
  - includes an AI RAG source approval packet gate showing 4 packets across 4 sources, all blocked, with 0 source writes, 0 crawl attempts, 0 index attempts, and 0 model-call attempts;
  - includes an AI copilot guardrail proof gate showing 1 persisted proof, latest id `2`, latest `passed`, language `hy`, request state `blocked`, 4 named sources, 10 backends, 0 ready sources, 0 ready embedding/generation backends, official source order `true`, blocked refusal `true`, cleanup `true`, clean deltas, and no crawl/index/model/accounting/posting/filing attempts;
  - includes an AI RAG sample pipeline proof gate showing 2 persisted proof records, latest id `5`, latest `passed`, ATE-2 embedding, Tweeties generation, 3 temporary sources, 2 temporary backends, 3 temporary snippets, 3 retrieved snippets, request ready `true`, official source first `true`, cleanup `true`, 0 persistent snippets, clean cleanup deltas, and no crawl/index/model/accounting/posting/filing attempts;
  - includes an external-finance source-intake gate showing 0 intake packets, 0 ready for profile, 0 profile created, and 0 missing answers in steady state;
  - includes an external-finance source-question gate showing 17 active questions, 13 required/blocking profile-gate questions, and family-specific coverage for 4 source families;
  - includes an external-finance answer-template gate showing 4 active blank templates, 4 source families, at least 14 questions per template, and at least 13 required/blocking questions per template;
  - includes an external-finance onboarding-package gate showing 4 active packages, all ready for operator use, 4 source families, at least 14 questions, at least 13 required/blocking questions, 8 TB starter headers, 10 GL starter headers, 4 starter CSV packages, and 0 unsafe package flags;
  - includes an external-finance daily import checklist gate showing 4 source-of-record profiles, 4 checklist rows, 4 collect-first-answer rows, 4 answer-needed rows, 0 import-needed rows, 0 safe-to-import rows, 0 owner-review rows, 0 unsafe rows, and 4 package-backed rows;
  - includes an external-finance answer-import wizard gate showing the transient model, view, action, and safe access rule are installed;
  - includes an external-finance source-intake approval wizard gate showing the transient model, view, action, and safe access rule are installed;
  - includes an external-finance source-intake proof gate showing 2 persisted proofs, latest `passed`, cleanup `true`, journal posting `false`, 4 templates, 4 temporary intakes, 4 owner-approved intakes, 4 ready-for-profile intakes, 4 profile-created intakes, 0 missing-answer intakes, 4 temporary profiles, 4 profiles with maps, 393 column maps, 151 TB maps, 242 GL maps, 0 unsafe profiles, and clean cleanup deltas;
  - includes an external-finance daily checklist proof gate showing 2 persisted proofs, latest `passed`, cleanup `true`, journal posting `false`, 5 temporary profiles, 4 temporary intakes, 4 checklist rows, 1 complete-answer row, 1 owner-review row, 2 import-first rows, 2 safe-to-import rows, 4 package-backed rows, 0 unsafe rows, intake states `1/1/1/1`, and clean cleanup deltas;
  - includes an external-finance sample pipeline proof gate showing 2 persisted proofs, latest `passed`, cleanup `true`, journal posting `false`, 2 temporary profiles, 3 temporary runs, 3 temporary batches, 20 temporary lines, 14 TB report rows, 6 GL report rows, 19 statement-summary rows, 2 reporting-ready rows, 8 Balance Sheet rows, 4 Profit and Loss rows, 20 analysis rows, 6 ratio rows, 30 trend rows, and clean cleanup/accounting deltas;
  - includes an external-finance statement package proof gate showing external-source-only `true`, statements `true`, presentation `true`, analysis `true`, ratios `true`, trends `true`, dashboard `true`, assets `10000`, liabilities `1500`, current result `2500`, equity with result `8500`, balance gap `0`, current ratio `4.666666666666667`, debt-to-equity `0.17647058823529413`, net profit margin `0.8333333333333334`, 2 dashboard-ready rows, 10 trend rows with previous values, and 8 trend rows with deltas;
  - includes a bank-statement import gate showing 3 active profiles across CAMT.052, MT940, and CSV, with 0 steady-state runs, lines, and matches;
  - includes a release manifest snapshot gate showing 14 snapshots, latest id `58`, state `draft`, version `0.1.0`, 8 installed Armenia modules, 8 latest release lines, 8 version-aligned modules, 0 version mismatches, 0 missing filesystem paths, 116 test methods, 167 source files, 14264 Python LOC, and 0 `account.move`/`account.account`/`account.tax` deltas;
  - includes an external-finance freshness gate showing 4 source-of-record profiles, 0 current, 4 missing, and 0 stale in steady state;
  - includes an external-finance reporting readiness gate showing 4 rows, 0 ready, 4 missing source, 0 stale source, and 0 missing summary in steady state;
  - includes an external-finance statement consumer gate showing 0 reporting-ready rows, 0 Balance Sheet rows, and 0 Profit and Loss rows in steady state;
  - includes an external-finance Balance Sheet presentation gate showing 0 reporting-ready rows and 0 presentation rows in steady state;
  - includes an external-finance analysis metric gate showing 0 reporting-ready rows and 0 financial-analysis metric rows in steady state;
  - includes an external-finance ratio gate showing 0 reporting-ready rows and 0 financial-ratio rows in steady state;
  - includes an external-finance trend gate showing 0 reporting-ready rows and 0 financial-trend rows in steady state;
  - includes an external-finance dashboard/cron gate showing 4 dashboard rows and 1 freshness cron row in steady state;
  - includes an AI copilot request gate showing saved request state and latest no-crawl/no-index/no-model/no-mutation/no-posting/no-filing flags;
  - includes an AI provider policy gate showing blocked provider policy state and latest no-crawl/no-index/no-model/no-credentials/no-mutation/no-posting/no-filing flags;
  - correctly keeps chart accountant approval and AI RAG activation blocked until owner/accountant/legal approvals are supplied;
  - generated artifacts: `docs/odoo-armenia-sync-check-latest.md` and `docs/odoo-armenia-sync-check-latest.json`.

## Upstream Research Summary

Odoo Community and Odoo Enterprise must be treated as separate code surfaces. Odoo's source install documentation points to the Community source repository and a separate Enterprise repository. The local project should therefore keep upstream Odoo Community untouched and place Armenia-specific behavior in separate custom add-ons.

Odoo's fiscal localization model is module-based. Fiscal localizations are country-specific modules, usually related to Accounting, but sometimes extending POS, eCommerce, payroll, e-invoicing, or country-specific reporting.

The reference localizations show the correct pattern:

- France has a base localization module plus accounting-specific modules such as `l10n_fr_account`.
- Germany's `l10n_de` is an accounting localization with chart and GoBD-related behavior, depends on `account`, and auto-installs with Accounting.
- Saudi Arabia's `l10n_sa` includes chart, taxes, VAT return, withholding return, fiscal positions, invoice/report templates, and related e-invoicing add-ons.

Odoo's accounting localization guide shows the expected accounting localization payload: account tags, accounts, account groups, taxes, tax report, fiscal positions, final steps, and accounting reports. Chart files in existing modules use CSV templates such as `account.account-XX.csv`, with numbered account codes and translated names.

Odoo 19 has official AI user documentation. The standard Ask AI agent is read-only for database mutation: it can open views and display reports, but cannot create leads or alter data. Custom agents require the AI application. The open Community `addons` tree did not expose an obvious `ai` application module, so Armenia should support two paths:

- Enterprise path: integrate with Odoo's paid AI application if Sam has lawful Enterprise access.
- Community fallback: implement `l10n_am_ai` as a read-only Armenian accounting/tax RAG copilot.

Primary sources checked:

- https://github.com/odoo/odoo/tree/19.0
- https://www.odoo.com/documentation/19.0/administration/on_premise/source.html
- https://www.odoo.com/documentation/19.0/developer/howtos/accounting_localization.html
- https://www.odoo.com/documentation/19.0/developer/reference/backend/module.html
- https://www.odoo.com/documentation/19.0/applications/finance/fiscal_localizations.html
- https://www.odoo.com/documentation/19.0/applications/finance/fiscal_localizations/germany.html
- https://www.odoo.com/documentation/19.0/applications/productivity/ai.html
- https://www.odoo.com/documentation/19.0/applications/productivity/ai/agents.html
- https://huggingface.co/Metric-AI/armenian-text-embeddings-2-base
- https://huggingface.co/Tweeties/tweety-7b-armenian-v24a
- https://huggingface.co/CohereLabs/aya-expanse-8b
- https://huggingface.co/facebook/nllb-200-distilled-600M

## Target Repository Shape

Keep Odoo and Armenia localization separately updateable:

```text
Odoo Arm/
  upstream/
    odoo/                       # official Odoo Community 19.0 checkout
  custom-addons/
    l10n_am/                    # Armenia accounting localization
    l10n_am_tax/                # draft/audit-only Armenia tax-return reports
    l10n_am_external_finance/   # optional external TB/GL source-of-record import
    l10n_am_bank_import/        # optional read-only bank statement import/review lane
    l10n_am_einvoice/           # local draft e-invoice XML generator/review lane
    l10n_am_ai/                 # Armenian accounting/tax AI fallback
    l10n_am_release/            # release/updateability snapshot lane
    l10n_am_demo/               # bundled local cross-module demo runner
  tools/
    odoo_armenia_sync_check.py  # read-only upstream/install/readiness checker
  config/
    odoo.conf
  docs/
    odoo-armenia-implementation-plan-20260703.md
  compose.yaml
```

This keeps the update rule simple:

- update Odoo by moving `upstream/odoo` to a new official `19.0` commit;
- update Armenia add-ons independently under `custom-addons`;
- run compatibility checks after every upstream move;
- never patch Odoo core for Armenian behavior unless an upstream contribution is intentionally prepared.

## Module Design

### `l10n_am`

Purpose: Odoo-native Armenia accounting localization.

Planned payload:

- Armenian numbered chart of accounts;
- account groups;
- account tags;
- taxes;
- tax groups;
- fiscal positions;
- default receivable, payable, income, expense, bank/cash, VAT accounts;
- Armenian/English names, with Armenian translation columns where useful;
- financial report mappings;
- tax report mapping candidates for VAT, profit tax, and withholding;
- later e-invoicing/tax authority integration module split if needed.

Important design decision: "replace the standard chart" should be implemented as Armenia's default chart for Armenia companies through Odoo localization templates, not by editing Odoo's base chart or core account module. That preserves all non-Armenia companies and keeps upstream updates clean.

Current gate: a development draft Armenian chart template is now installed, file-integrity checked, and proven through a persisted rollback-only Armenia company chart-load proof record, but it is not production-certified. The next chart step is to replace the draft with an accountant-approved Armenian numbered chart source, then repeat the same chart-load proof against that approved source.

Installed chart-source gate: `l10n_am` can now import and validate an accountant/owner-provided chart source as a review packet before it becomes an Odoo `data/template/account.account-am.csv` file. This gate intentionally does not create `account.account` records, does not set company defaults, and does not mark the Armenia chart production-ready.

Installed chart approval packet gate: `l10n_am` now stores a seeded `am` accountant approval packet that compares the current template CSVs, latest rollback-only chart-load proof, accountant/CPA/tax-mapping approvals, source references, and zero-side-effect counters before creating any accountant-approved `l10n_am.chart.source` candidate. The seeded packet is blocked by design until approvals and references are supplied.

Installed tax-report mapping gate: `l10n_am` now exposes metadata-only tax report mapping candidates under `Armenia Chart Review > Tax Report Mappings`. These rows connect the draft chart/tax template IDs to VAT, profit-tax, and employee withholding report starting points, but they do not create native Odoo `account.report` records, report lines, filing adapters, or submissions. The next tax-report step is CPA/legal approval of the box definitions and formulas, then promotion into a native `account.report` XML payload.

### `l10n_am_tax`

Purpose: draft/audit-only Armenian tax-return reports beside the base Armenia localization.

Implemented payload:

- VAT, profit-tax, and employee-income withholding wizards;
- persisted return and return-line review records;
- PDF report actions and QWeb templates for all three return types;
- always-visible `DRAFT - NOT FOR FILING` report watermark;
- audit-only state machine: `draft -> computed -> reviewed`;
- no `filed` state option, no SRC adapter, no model/API filing path;
- safety fields for certification status, blocked SRC submission, and filing-attempt evidence.

Current gate: installed and tested as a development draft reporting module. It can compute rough draft return packets from Odoo move lines/payroll placeholders for review, but tax rates, formulas, report boxes, account tags, and SRC schemas remain CPA/legal-blocked before production use.

### `l10n_am_einvoice`

Purpose: local Armenian e-invoice XML review lane beside the accounting localization.

Implemented payload:

- `l10n_am.einvoice.document` and line records linked to posted customer invoices;
- UBL 2.1 XML generator for local draft review packets;
- generation wizard constrained to posted customer invoices;
- checksum persistence for generated XML;
- safety fields for schema validation status, official submission status, blocked SRC submission, SRC-attempt evidence, PKI-attempt evidence, and provider-upload-attempt evidence;
- blocked server actions for in-Odoo PKI signing, commercial provider upload, and SRC submission.

Current gate: installed and tested as a development draft XML generator. It can create local UBL 2.1 review XML from a posted customer invoice, but Armenian SRC schema overlay validation, official signing, provider integration, and any submission workflow remain CPA/legal/owner-blocked and outside Odoo.

### `l10n_am_external_finance`

Purpose: optional import lane for companies that do not want to operate Odoo Accounting as the source of record.

Initial implementation is read-only and now has a working trial-balance CSV intake:

- capture first-source operator answers before creating a real source profile;
- expose a read-only first-source question registry before source intake is filled;
- expose read-only blank JSON answer templates generated from the question registry before intake answers are filled;
- validate filled answer-template JSON and create owner-review source-intake packets without creating profiles/imports/reports/journals;
- expose read-only onboarding packages with blank answer templates, question packets, and header-only TB/GL starter CSVs;
- expose a read-only daily import checklist that blocks source-of-record profiles at first source answers until intake exists;
- expose a self-cleaning daily checklist proof that exercises source-answer/checklist transitions without leaving source rows behind;
- define source profiles for Armenian software, 1C, UAE software, or generic CSV/Excel;
- prepare and edit source-family column/header mappings for trial-balance and general-ledger exports;
- track each successful manual upload as an import run with timestamps, source checksum, linked batch, and report publication outcome;
- import trial balance and general-ledger rows from CSV;
- normalize data into review tables;
- capture source checksum, period, company, currency, row count, debit/credit totals, and source metadata;
- map each external source account to an existing Odoo account, mark it ignored, or classify it as a synthetic reporting account;
- classify each imported account into a statement section/subsection and normal-balance direction for financial statement generation;
- keep `allow_odoo_journal_posting` disabled by default;
- expose a first financial-statement summary layer for grouped statement construction;
- expose first read-only Balance Sheet and Profit and Loss consumers over report-ready statement summaries;
- expose a read-only Balance Sheet Presentation bridge with current-period result and balance-check rows;
- expose first read-only management and ratio analysis metrics over report-ready statement summaries;
- expose read-only period-over-period financial trend and delta rows over confirmed historical datasets for a report-ready profile;
- support later richer dashboarding over imported source-of-record data.
- expose confirmed read-only trial-balance rows for reporting and analysis.
- expose confirmed read-only general-ledger rows for reporting and analysis.
- expose GL document-level diagnostics before read-only confirmation.
- expose source-of-record freshness status before financial statement consumers rely on a dataset.
- expose reporting-readiness rows before financial statements and analysis rely on a dataset.
- expose Balance Sheet and Profit and Loss rows only when reporting readiness is true for the latest confirmed external dataset.
- expose Balance Sheet Presentation rows only when reporting readiness is true for the latest confirmed external dataset.
- expose financial analysis metrics only when reporting readiness is true for the latest confirmed external dataset.
- expose financial ratio rows only when reporting readiness is true for the latest confirmed external dataset.
- expose financial trend rows only when reporting readiness is true for the latest confirmed external dataset.
- expose finance dashboard rows over source profiles/readiness/headline metrics without fetching, importing, posting, or copying source data.
- expose daily checklist rows over source profiles/onboarding packages/readiness without fetching, importing, posting, or copying source data.
- expose daily checklist proof rows over temporary source-answer/profile states without leaving source profiles, source intakes, import rows, or accounting deltas behind.

Planned import flow:

1. Source questions, blank answer templates, filled-template import, and intake. The read-only question registry, blank JSON answer templates, and filled-template import wizard are implemented; required operator answers and owner approval are implemented before creating a real source profile.
2. Source profile setup.
3. Column/header mapping setup. Source-family alias templates are implemented and editable per profile.
4. Import run tracking. Manual upload runs are implemented; scheduled/API adapters are placeholders only.
5. File/API intake. CSV trial-balance and general-ledger uploads are implemented first.
6. Parser normalization. Unicode-aware header matching is implemented for profile mappings and built-in aliases.
7. Validation packet.
8. Mapping review. Draft mapping creation and coverage counters are implemented.
9. Statement classification review. Coverage counters and report fields are implemented.
10. GL document diagnostics. Document-level balance counters and diagnostic rows are implemented for GL batches.
11. Read-only confirmation.
12. Reporting dataset publication. Confirmed trial-balance and general-ledger reporting lines are implemented.
13. Financial statement aggregation. Confirmed trial-balance and general-ledger batches now feed a read-only statement summary.
14. Source-of-record freshness gate. Source profiles now expose missing/current/stale readiness over latest published runs.
15. Reporting readiness gate. A read-only derived view now blocks financial statement consumers until source freshness and summary rows exist.
16. Statement consumer views. Read-only Balance Sheet and Profit and Loss rows now consume only report-ready statement summaries.
17. Balance Sheet presentation. Read-only subtotal/current-result/reconciliation rows now consume only report-ready statement summaries.
18. Financial analysis metrics. Read-only management and ratio metrics now consume only report-ready statement summaries.
19. Financial trend/delta rows. Read-only prior-period comparisons now consume confirmed historical statement summaries for the same reporting-ready source profile.
20. Financial ratios and finance dashboard. Read-only ratio rows consume only report-ready metric rows; dashboard rows summarize active primary source profiles and headline metrics without copying or mutating source data.
21. Optional future journal posting only after a separate owner/accountant approval gate.

Validation rules:

- company and period must be explicit;
- currency must be explicit;
- real source-profile creation from intake requires required operator answers and owner approval;
- source-question records must remain read-only guidance and must not answer intake packets, create profiles, import files, publish reports, or post journals;
- source-answer templates must remain blank handoff payloads and must not fill intake packets, create profiles, import files, create mappings, confirm batches, publish reports, post journals, or approve a source;
- filled answer-template import may create a source-intake packet only; it must leave approval, profile creation, imports, mappings, batch confirmation, reporting publication, and journal posting untouched;
- trial balance must balance or explain the difference;
- general ledger must have document/date/account traceability and one-sided debit/credit rows;
- general ledger document groups must balance before read-only confirmation;
- account mapping must distinguish mapped, unmapped, ignored, and synthetic accounts;
- source column mappings must remain profile-scoped and editable because vendor exports vary;
- report classification must distinguish classified and unclassified rows;
- duplicate imports must be detected by checksum and period;
- duplicate external account mappings must be blocked per source profile;
- every published reporting dataset must be traceable to a source batch.
- reporting rows must be read-only and must derive from confirmed source batches, not copied into independent mutable records.
- financial statement summary rows must stay derived from confirmed source batches and must not create Odoo journals, moves, accounts, or filings.
- source-of-record profiles must have a current confirmed published import before downstream reporting treats external data as fresh.
- reporting readiness rows must stay derived from source profiles, import runs, confirmed batches, and reporting SQL views; they must not become editable reporting packages.
- Balance Sheet and Profit and Loss rows must stay derived from report-ready statement summaries and must not bypass freshness/readiness gates.
- Balance Sheet Presentation rows must stay derived from report-ready statement summaries and must not post retained earnings, edit imported rows, or bypass freshness/readiness gates.
- financial analysis metrics must stay derived from report-ready statement summaries and must not bypass freshness/readiness gates.
- financial ratio rows must stay derived from report-ready financial-analysis metrics and must not bypass freshness/readiness gates.
- financial trend rows must stay derived from confirmed historical statement summaries for the same source profile and must not bypass freshness/readiness gates.
- finance dashboard rows must stay derived from source profiles, readiness views, and report-ready analysis metrics and must not fetch, import, post, or create source data.

### `l10n_am_bank_import`

Purpose: optional read-only bank statement import and review lane for Armenian companies.

Implemented payload:

- CAMT.052 parser for ISO 20022 XML exports;
- MT940/STA parser for SWIFT statement exports;
- generic CSV parser with Armenian header mappings;
- seeded starter profiles for Ameriabank CAMT.052, Ameriabank MT940, and generic Armenian-bank CSV;
- import runs, parsed statement lines, and match proposals;
- wizard upload flow that writes only bank-statement review tables;
- XXE/DTD rejection tests for CAMT.052;
- no live bank API, no cron import, no accounting record creation, and no journal posting.

Current gate: installed and tested as a metadata/parser/review lane. It can parse uploaded files into review rows, but any posting/reconciliation workflow remains explicitly out of scope until a separate owner/accountant approval gate is designed.

### `l10n_am_release`

Purpose: release and updateability snapshot lane for the Armenia add-on suite.

Implemented payload:

- release snapshot model and wizard under `Armenia Releases`;
- one line per installed `l10n_am*` module with live Odoo version, manifest version, version-alignment state, source-file count, Python LOC, and test-method count;
- latest-snapshot counters for aligned modules, version mismatches, missing filesystem paths, total tests, files, and LOC;
- zero-delta safety counters for `account.move`, `account.account`, and `account.tax`;
- state flow from draft to ready for review or shipped, with shipped treated as terminal.

Current gate: installed and tested as a read-only updateability proof. Latest snapshot id `58` shows 8 installed Armenia modules, 8 aligned manifest/live versions, 0 version mismatches, 0 missing filesystem paths, 116 test methods, 167 source files, 14264 Python LOC, and 0 accounting deltas.

### `l10n_am_demo`

Purpose: local sample-fixture end-to-end demo runner for the Armenia add-on suite.

Implemented payload:

- bundled CAMT.052, MT940, trial-balance CSV, and invoice JSON sample files;
- demo run model and wizard under `Armenia Demo`;
- local cross-module exercise over chart proof posture, bank parsing, trial-balance fixture readback, draft VAT return, local e-invoice generator importability, and AI default blocking;
- result trail persisted on demo-run records only.

Current gate: installed as a local sample/demo runner. It does not certify production, post journals, call external APIs, crawl sources, or submit filings.

### `l10n_am_ai`

Purpose: Armenian accounting and tax copilot.

If Odoo Enterprise AI is available:

- use Odoo's AI app/agent framework;
- configure read-only Armenia accounting and tax agent sources;
- restrict to approved sources where possible;
- keep mutation tools disabled until later explicit approval.

If Enterprise AI is not available:

- use `l10n_am_ai` as a Community fallback;
- create a local RAG pipeline with source registry, approval gates, indexing status, and response provenance;
- use ATE-2 (`Metric-AI/armenian-text-embeddings-2-base`) as the current Armenian embedding candidate for RAG/semantic search evaluation;
- use `Tweeties/tweety-7b-armenian-v24a` as the current local Armenian generation candidate for evaluation;
- keep `CohereLabs/aya-expanse-8b` only as a multilingual fallback candidate unless Armenian support is separately proven, because its model card lists 23 supported languages and does not list Armenian;
- keep `facebook/nllb-200-distilled-600M` only as a translation bridge candidate, not as a certified legal/accounting translation service;
- keep answers advisory and source-cited;
- never post journals, create tax filings, submit invoices, or approve records.

Installed readiness gate:

- `l10n_am.ai.source` keeps the requested source domains as metadata-only records until owner/legal approval, robots review, and storage policy are set.
- `l10n_am.ai.backend` records Enterprise, local, Hugging Face inference, embedding, and translation candidates without enabling calls by default.
- `l10n_am.ai.readiness.check` proves whether RAG can be enabled from approved metadata and records that no crawl, index, or model call happened during readiness review.
- `l10n_am.ai.copilot.request` captures a question and prepares a source/backend/memory policy packet for either blocked review or explicitly approved future RAG/model execution.
- Copilot request preparation never crawls sources, indexes content, calls a model, mutates accounting records, posts journals, or submits filings; those flags are persisted on every request.
- `l10n_am.ai.provider.policy` evaluates the Enterprise bridge and Community RAG backend/source policy without storing credentials or executing calls.
- `l10n_am.ai.copilot.response` and `l10n_am.ai.copilot.tool.call` provide audit tables for a future approved execution adapter; the seeded blocked state does not write response rows or tool calls.

Source authority order:

1. `arlis.am` for official legal text.
2. `petekamutner.am` for tax authority guidance.
3. `datalex.am` for court/practice references.
4. `accountant.am` for commentary and worked examples.

No crawling, local storage, indexing, or model fine-tuning should happen until source permissions and storage policy are approved.

## Synchronization And Update Plan

For every upstream Odoo update:

1. Fetch latest official `19.0`.
2. Record commit SHA and date.
3. Refresh the module catalog to capture upstream add-on counts, localization/reference-module structure, Armenia dependency resolution, and separate custom-addons placement.
4. Rebuild or pull the matching Odoo runtime image.
5. Start the dev stack.
6. Update module list in `odoo_armenia_dev`.
7. Upgrade `l10n_am`, `l10n_am_tax`, `l10n_am_external_finance`, `l10n_am_bank_import`, `l10n_am_einvoice`, `l10n_am_ai`, `l10n_am_release`, and `l10n_am_demo`.
8. Verify installed state and custom tables.
9. Run chart-template file integrity validation and the UI-backed rollback-only Armenia company chart-load proof once chart data changes.
10. Run import parser tests once parsers exist.
11. Run AI source-policy tests once RAG ingestion exists.
12. Produce an update report showing upstream changed, Armenia compatibility status, blockers, and required owner/accountant decisions.

## Development Commands

Start local Odoo:

```bash
cd "/Users/samvelstepanyan/Documents/Odoo Arm"
docker compose up -d
```

Open:

```text
http://127.0.0.1:8069
```

Current dev database:

```text
odoo_armenia_dev
```

Reinstall or upgrade Armenia modules:

```bash
docker compose exec -T odoo odoo -d odoo_armenia_dev -u l10n_am,l10n_am_tax,l10n_am_external_finance,l10n_am_bank_import,l10n_am_einvoice,l10n_am_ai,l10n_am_release,l10n_am_demo --stop-after-init --no-http
```

Check module state:

```bash
docker compose exec -T db psql -U odoo -d odoo_armenia_dev -c "select name, state from ir_module_module where name in ('account','l10n_am','l10n_am_tax','l10n_am_ai','l10n_am_external_finance','l10n_am_bank_import','l10n_am_einvoice','l10n_am_release','l10n_am_demo') order by name;"
```

Check draft Armenia chart-template files and readiness gates:

```bash
./tools/odoo_module_catalog.py --json-out docs/odoo-armenia-module-catalog-latest.json --markdown-out docs/odoo-armenia-module-catalog-latest.md
./tools/odoo_armenia_sync_check.py --json-out docs/odoo-armenia-sync-check-latest.json --markdown-out docs/odoo-armenia-sync-check-latest.md
```

Check Armenia draft tax-return module safety:

```bash
docker compose exec -T db psql -U odoo -d odoo_armenia_dev -c "select (select count(*) from ir_act_report_xml where model = 'l10n_am.tax.return') as report_actions, (select count(*) from ir_ui_view where key in ('l10n_am_tax.report_tax_return_vat','l10n_am_tax.report_tax_return_profit','l10n_am_tax.report_tax_return_employee')) as report_templates, (select count(*) from ir_model_fields_selection selection join ir_model_fields field on field.id = selection.field_id where field.model = 'l10n_am.tax.return' and field.name = 'state' and selection.value = 'filed') as filed_state_options, (select count(*) from l10n_am_tax_return where not src_submission_blocked or filing_submission_attempted) as unsafe_returns;"
```

Run UI-backed rollback-only Armenia chart-load proof:

```bash
docker compose exec -T odoo odoo shell -d odoo_armenia_dev --no-http <<'PY'
import json
proof = env['l10n_am.chart.load.proof'].create({'name': 'Manual rollback chart-load proof'})
proof.action_run_rollback_proof()
env.cr.commit()
print(json.dumps({
    'id': proof.id,
    'state': proof.state,
    'chart_template_code': proof.chart_template_code,
    'account_count': proof.account_count,
    'tax_count': proof.tax_count,
    'missing_required_code_count': proof.missing_required_code_count,
    'pos_receivable_code': proof.pos_receivable_code,
    'rollback_confirmed': proof.rollback_confirmed,
    'journal_posting_attempted': proof.journal_posting_attempted,
}, sort_keys=True))
PY
```

The same proof is available in the Odoo UI at Accounting > Armenia Chart Review > Run Chart Load Proof, with saved history under Chart Load Proofs.

Evaluate the review-only chart approval packet:

```bash
docker compose exec -T odoo odoo shell -d odoo_armenia_dev --no-http <<'PY'
packets = env['l10n_am.chart.approval.packet'].search([])
packets.action_evaluate_packet()
env.cr.commit()
for packet in packets:
    print(packet.chart_template_code, packet.state, packet.account_template_rows, packet.tax_template_rows, packet.missing_required_code_count, packet.account_account_count_delta, packet.account_tax_count_delta, packet.journal_posting_attempted)
PY
```

Check Armenia AI source registry:

```bash
docker compose exec -T db psql -U odoo -d odoo_armenia_dev -c "select name, url, source_type, authority_rank, approval_status, crawl_allowed, index_allowed, readiness_status from l10n_am_ai_source order by authority_rank;"
```

Check Armenia AI backend candidates:

```bash
docker compose exec -T db psql -U odoo -d odoo_armenia_dev -c "select name, backend_type, role, model_id, approval_status, model_calls_allowed, readiness_status from l10n_am_ai_backend order by sequence;"
```

Check Armenia AI readiness checks:

```bash
docker compose exec -T db psql -U odoo -d odoo_armenia_dev -c "select name, state, ready_source_count, ready_embedding_backend_count, ready_generation_backend_count, crawl_attempted, index_attempted, model_calls_attempted from l10n_am_ai_readiness_check order by id desc limit 10;"
```

Evaluate Armenia AI provider policy:

```bash
docker compose exec -T odoo odoo shell -d odoo_armenia_dev --no-http <<'PY'
import json
policy = env['l10n_am.ai.provider.policy'].search([], limit=1)
policy.action_evaluate_policy()
env.cr.commit()
print(json.dumps({
    'id': policy.id,
    'state': policy.state,
    'source_policy_status': policy.source_policy_status,
    'backend_policy_status': policy.backend_policy_status,
    'ready_source_count': policy.ready_source_count,
    'ready_embedding_backend_count': policy.ready_embedding_backend_count,
    'ready_generation_backend_count': policy.ready_generation_backend_count,
    'ready_enterprise_backend_count': policy.ready_enterprise_backend_count,
    'crawl_attempted': policy.crawl_attempted,
    'index_attempted': policy.index_attempted,
    'model_calls_attempted': policy.model_calls_attempted,
    'credentials_stored': policy.credentials_stored,
    'accounting_record_mutation_allowed': policy.accounting_record_mutation_allowed,
    'journal_posting_allowed': policy.journal_posting_allowed,
    'filing_submission_allowed': policy.filing_submission_allowed,
}, sort_keys=True))
PY
```

Create a blocked Armenia AI copilot request proof:

```bash
docker compose exec -T odoo odoo shell -d odoo_armenia_dev --no-http <<'PY'
import json
req = env['l10n_am.ai.copilot.request'].create({
    'name': 'Manual blocked AI copilot request proof',
    'topic': 'tax',
    'requested_language': 'hy',
    'question': 'How should Armenian VAT be checked before using the draft chart?',
})
req.action_prepare_policy_packet()
env.cr.commit()
print(json.dumps({
    'id': req.id,
    'state': req.state,
    'ready_source_count': req.ready_source_count,
    'ready_embedding_backend_count': req.ready_embedding_backend_count,
    'ready_generation_backend_count': req.ready_generation_backend_count,
    'crawl_attempted': req.crawl_attempted,
    'index_attempted': req.index_attempted,
    'model_calls_attempted': req.model_calls_attempted,
    'accounting_record_mutation_attempted': req.accounting_record_mutation_attempted,
    'journal_posting_attempted': req.journal_posting_attempted,
    'filing_submission_attempted': req.filing_submission_attempted,
}, sort_keys=True))
PY
```

Check Armenia AI copilot request packets:

```bash
docker compose exec -T db psql -U odoo -d odoo_armenia_dev -c "select name, state, ready_source_count, ready_embedding_backend_count, ready_generation_backend_count, crawl_attempted, index_attempted, model_calls_attempted, accounting_record_mutation_attempted, journal_posting_attempted, filing_submission_attempted from l10n_am_ai_copilot_request order by id desc limit 10;"
```

Check Armenia AI copilot guardrail proof:

```bash
docker compose exec -T db psql -U odoo -d odoo_armenia_dev -c "select id, state, detected_language, request_state, named_source_count, backend_count, blocked_refusal_confirmed, cleanup_confirmed, request_count_delta, response_count_delta, tool_call_count_delta, account_move_count_delta, account_move_line_count_delta from l10n_am_ai_copilot_guardrail_proof order by id desc limit 5;"
```

Check Armenia AI provider policies:

```bash
docker compose exec -T db psql -U odoo -d odoo_armenia_dev -c "select name, provider_kind, state, source_policy_status, backend_policy_status, ready_source_count, ready_embedding_backend_count, ready_generation_backend_count, ready_enterprise_backend_count, crawl_attempted, index_attempted, model_calls_attempted, credentials_stored, accounting_record_mutation_allowed, journal_posting_allowed, filing_submission_allowed from l10n_am_ai_provider_policy order by id;"
```

Check external account mapping table:

```bash
docker compose exec -T db psql -U odoo -d odoo_armenia_dev -c "select count(*) from l10n_am_external_account_map;"
```

Check external source intake packets:

```bash
docker compose exec -T db psql -U odoo -d odoo_armenia_dev -c "select name, source_family, import_mode, software_name, approval_status, readiness_status, missing_answer_count, profile_id from l10n_am_external_source_intake order by id desc limit 20;"
```

Check external source-question packet:

```bash
docker compose exec -T db psql -U odoo -d odoo_armenia_dev -c "select source_family, count(*) as questions, count(*) filter (where required_for_profile) as required, count(*) filter (where blocks_profile_creation) as blocking from l10n_am_external_source_question where active group by source_family order by source_family;"
```

Check external source answer templates:

```bash
docker compose exec -T db psql -U odoo -d odoo_armenia_dev -c "select source_family, import_mode, active from l10n_am_external_source_answer_template order by source_family;"
```

Check external source answer import wizard registration:

```bash
docker compose exec -T db psql -U odoo -d odoo_armenia_dev -c "select model from ir_model where model = 'l10n_am.external.source.answer.import.wizard';"
```

Check external source-intake approval wizard registration:

```bash
docker compose exec -T db psql -U odoo -d odoo_armenia_dev -c "select model from ir_model where model = 'l10n_am.external.source.intake.approval.wizard';"
```

Run the external sample pipeline proof:

```bash
docker compose exec -T odoo odoo shell -d odoo_armenia_dev <<'PY'
action = env['l10n_am.external.pipeline.proof'].action_run_sample_pipeline_proof()
print(action['res_id'])
PY
```

Check latest external sample pipeline proof:

```bash
docker compose exec -T db psql -U odoo -d odoo_armenia_dev -c "select state, cleanup_confirmed, journal_posting_attempted, external_source_only_confirmed, statement_consumer_confirmed, balance_sheet_presentation_confirmed, analysis_consumer_confirmed, ratio_consumer_confirmed, trend_consumer_confirmed, dashboard_consumer_confirmed, total_assets_amount, total_liabilities_amount, current_period_result_amount, balance_gap_after_current_result_amount, current_ratio_value, debt_to_equity_value, net_profit_margin_value, trend_rows_with_previous_value, trend_rows_with_delta, profile_count_delta, run_count_delta, batch_count_delta, line_count_delta, mapping_count_delta, account_move_count_delta, account_move_line_count_delta from l10n_am_external_pipeline_proof order by run_at desc, id desc limit 1;"
```

Check confirmed trial-balance report view:

```bash
docker compose exec -T db psql -U odoo -d odoo_armenia_dev -c "select count(*) from l10n_am_external_trial_balance_report_line;"
```

Check confirmed general-ledger report view:

```bash
docker compose exec -T db psql -U odoo -d odoo_armenia_dev -c "select count(*) from l10n_am_external_general_ledger_report_line;"
```

Check external Balance Sheet and Profit and Loss views:

```bash
docker compose exec -T db psql -U odoo -d odoo_armenia_dev -c "select (select count(*) from l10n_am_external_balance_sheet_line) as balance_sheet_rows, (select count(*) from l10n_am_external_profit_loss_line) as profit_loss_rows;"
```

Check external Balance Sheet Presentation rows:

```bash
docker compose exec -T db psql -U odoo -d odoo_armenia_dev -c "select line_group, line_type, line_code, line_label, amount_value, line_status from l10n_am_external_balance_sheet_presentation_line order by period_end desc, sequence limit 30;"
```

Check external financial analysis metrics:

```bash
docker compose exec -T db psql -U odoo -d odoo_armenia_dev -c "select metric_group, metric_code, amount_value, ratio_value, metric_status from l10n_am_external_financial_analysis_metric order by period_end desc, sequence limit 20;"
```

Check external financial ratio rows:

```bash
docker compose exec -T db psql -U odoo -d odoo_armenia_dev -c "select ratio_group, ratio_code, ratio_value, metric_status from l10n_am_external_financial_ratio order by period_end desc, ratio_group, ratio_code limit 20;"
```

Check external financial trend rows:

```bash
docker compose exec -T db psql -U odoo -d odoo_armenia_dev -c "select period_end, previous_period_end, metric_code, amount_value, previous_amount_value, delta_amount, ratio_value, previous_ratio_value, delta_ratio, trend_status from l10n_am_external_financial_trend_line order by period_end desc, sequence limit 30;"
```

Check external finance dashboard rows:

```bash
docker compose exec -T db psql -U odoo -d odoo_armenia_dev -c "select profile_id, source_family, reporting_readiness_status, reporting_ready, total_assets, current_ratio, debt_to_equity, net_profit_margin from l10n_am_external_finance_dashboard order by profile_id;"
```

Check GL document diagnostics view:

```bash
docker compose exec -T db psql -U odoo -d odoo_armenia_dev -c "select count(*) from l10n_am_external_general_ledger_document_diagnostic;"
```

Run the read-only sync/readiness checker:

```bash
./tools/odoo_armenia_sync_check.py --json-out docs/odoo-armenia-sync-check-latest.json --markdown-out docs/odoo-armenia-sync-check-latest.md
```

## Next Build Slice

Recommended next slice:

1. Replace the development draft chart with an accountant-approved Armenian numbered chart and Armenian/English names.
2. Keep downstream handoff artifacts tied to persisted `l10n_am.chart.load.proof` and `l10n_am.ai.copilot.request` records instead of shell-only smoke output.
3. Repeat the chart-template file integrity checker and chart-load proof against the approved chart.
4. Use `Source Answer Templates`, fill one template, import it through `Import Answer Template`, then owner-approve the resulting first real `Source Intake` packet through `Approve Source Intake` for the chosen Armenian accounting software or 1C/UAE/generic export.
5. Convert the approved source intake into the first real source profile and import a real sample trial balance/general ledger.
6. Add approved retained-earnings account mapping and prior-period roll-forward rules.
7. Add export/print layouts for read-only external financial statement packages once real source data exists.
8. Add scheduled/API daily import adapters for the approved source profile.
9. Run CPA/legal review for the DRAFT tax-return rates/layouts and e-invoice UBL/SRC schema assumptions before adding any official export or upload workflow.
10. Approve source policy and backend policy before any AI crawling, indexing, or model evaluation.
11. Keep `odoo-armenia-module-catalog-latest.*` refreshed after each upstream fetch so upstream add-on drift and Armenia dependency drift are caught before module upgrades.

## Questions For Sam

1. Do you have lawful Odoo Enterprise access for the AI app, or should the Community fallback be the primary AI path?
2. Do you have the accountant-approved Armenian numbered chart file that should replace the current development draft?
3. Should Armenian chart names be Armenian-only, English-only, or Armenian plus English translation columns?
4. Which external accounting system should be first: Armenian software, 1C, UAE software, or generic CSV/Excel?
5. For the first import, should we implement trial balance first, general ledger first, or both?
6. Should imported raw rows be stored in Odoo, or should Odoo store normalized rows plus checksum while original files stay outside Odoo?
7. Are we allowed to crawl and store material from `arlis.am`, `petekamutner.am`, `datalex.am`, and `accountant.am` for RAG?
8. Should AI answers be Armenian only, or Armenian plus English/Russian?
9. Should any AI tool ever be allowed to prepare draft Odoo records, or must it remain read-only until a later formal approval gate?
10. Should the initial external-finance importer support daily scheduled imports, or manual upload first?
