# Odoo Armenia Development Workspace

This workspace keeps upstream Odoo Community and Armenia-specific add-ons separate:

- `upstream/odoo/` is the shallow Odoo Community 19.0 checkout.
- `custom-addons/l10n_am/` is the Armenia accounting localization shell.
- `custom-addons/l10n_am_external_finance/` is the optional source-of-record import lane for trial balance/general ledger data.
- `custom-addons/l10n_am_bank_import/` is the optional read-only bank statement import/review lane.
- `custom-addons/l10n_am_tax/` is the DRAFT audit-only tax return/report lane.
- `custom-addons/l10n_am_einvoice/` is the DRAFT local UBL 2.1 e-invoice generator lane.
- `custom-addons/l10n_am_ai/` is the open-source AI/RAG fallback shell for Armenian accounting and tax assistance.
- `custom-addons/l10n_am_release/` is the release/updateability snapshot lane for the Armenia add-on suite.
- `custom-addons/l10n_am_demo/` is the local cross-module demo runner with bundled sample fixtures.
- `docs/` contains implementation plans and research notes.
- `tools/odoo_module_catalog.py` scans the current upstream Odoo add-on catalog plus the separate Armenia add-ons so upstream/updateability drift is visible.

Use `docker compose up -d` from this directory to run a local Odoo 19.0 development instance with the custom add-ons mounted at `/mnt/extra-addons`.

Local URL: `http://127.0.0.1:8069`

Development database: `odoo_armenia_dev`

`l10n_am` includes a development draft Armenian chart template and an accountant-review lane for Armenian chart source candidates. The chart CSVs live under `custom-addons/l10n_am/data/template/` and are consumed by Odoo's chart loader when an Armenia company loads the `am` chart; they are not listed as ordinary manifest data and do not patch Odoo core. The installed draft proves the Odoo localization mechanism works, but it is not production-approved. From Accounting configuration, use `Armenia Chart Review > Import Chart Source` to import and validate an Odoo-style chart CSV before replacing the draft chart template with a CPA-approved source. Use `Armenia Chart Review > Run Chart Load Proof` to create a rollback-only proof record that loads the draft chart into a temporary Armenia company, rolls it back, and stores only the proof counters/defaults.

`l10n_am` also includes `Armenia Chart Review > Tax Report Mappings`, a metadata-only catalog for VAT, profit-tax, and employee withholding report starting points. These rows map draft tax-template IDs and account codes for CPA/legal review, but they do not create native Odoo `account.report` records, report lines, filing adapters, or submissions.

`l10n_am_tax` adds DRAFT VAT, profit-tax, and employee withholding return wizards plus watermarked PDF reports. It is audit-only: there is no `filed` state, `action_mark_filed()` is blocked, every return keeps SRC submission blocked, and CPA/legal approval is still required before any official filing outside Odoo.

`l10n_am_einvoice` adds a local DRAFT UBL 2.1 XML generator for posted customer invoices. It does not sign, upload, call SRC, or mutate Odoo accounting records beyond its own e-invoice document tables; safety fields and blocked server actions prove PKI signing, provider upload, and SRC submission remain outside Odoo.

`l10n_am_ai` includes a gated AI copilot readiness lane. It records Armenian legal/tax source candidates, backend/model candidates, provider policies, copilot request packets, and copilot guardrail proofs, but all seeded sources and backends start pending/blocked. Readiness checks, Provider Policies, Copilot Requests, and Guardrail Proofs can prove whether approved source and model prerequisites exist without crawling, indexing, calling a model, storing credentials, filing, posting journals, or mutating accounting records.

AI now also includes `RAG Snippets`, `Run Sample RAG Proof`, and `RAG Pipeline Proofs`. The proof uses synthetic temporary sources/snippets plus temporary approved ATE-2 and Tweeties backend candidates to prove deterministic retrieval, source authority ordering, and copilot request readiness. It deletes all temporary source/backend/snippet/request rows and persists only proof counters; it does not crawl, index, call an embedding model, call a generation model, post journals, file returns, or mutate accounting records.

The first read-only external finance slice is available from Accounting after installing `l10n_am_external_finance`. A balanced sample file for manual trial-balance testing is in `docs/external-trial-balance-sample.csv`.

External Finance includes a `Source Intake` menu for the real first-source questionnaire. It captures software name/version, export cadence, file format, delivery method, sample-file status, header rows, account-code pattern, currency source, chart-alignment answer, and TB/GL headers. Creating a real source profile from intake is blocked until all required answers are present and the intake is owner-approved through the guarded approval wizard; direct status changes to `owner_approved` are blocked. The created profile keeps Odoo journal posting disabled.

External Finance also includes a read-only `Source Intake Questions` menu. It lists the exact first-source questions needed for Armenian software, 1C, UAE tools, or generic CSV/Excel before a real intake packet is filled. The question registry does not create profiles, import files, confirm batches, publish reports, or post journals.

External Finance also includes read-only `Source Answer Templates`. These render the current question packet as blank JSON templates for Armenian software, 1C, UAE tools, and generic CSV/Excel. They are operator handoff templates only; they do not fill intake answers, create profiles, import files, publish reports, or post journals.

External Finance also includes read-only `Source Onboarding Packages`. Each package opens the matching question packet, blank answer template, and header-only starter CSV files for trial balance and general ledger. The starter CSVs are handoff templates only; they contain no source data and do not create source profiles, import rows, create mappings, confirm batches, publish reports, or post journals.

External Finance also includes a read-only `Daily Import Checklist`. It shows one operator row per primary external source profile, links the matching onboarding package, and keeps the current no-intake state at `collect_first_source_answers`; it does not mark any profile safe to import until source answers and owner review exist.

External Finance also includes `Run Intake Proof` and `Source Intake Proofs`. The proof action creates temporary filled source-answer packets through the real answer-import wizard, owner-approves them through the guarded approval wizard, creates temporary source profiles, prepares TB/GL column maps, deletes all temporary records, and persists only proof counters with zero source/intake/mapping/import/accounting deltas.

External Finance also includes `Run Checklist Proof` and `Checklist Proofs`. The proof action creates temporary source profiles and source-intake packets covering missing answers, owner review, ready-for-profile, and profile-created states, queries the daily checklist transitions, deletes all temporary records, and persists only proof counters with zero source/intake/import/accounting deltas.

Use `Import Answer Template` only after an operator fills one of those JSON templates. The wizard validates required answers and creates a `Source Intake` packet in owner-review state; it does not create source profiles, import source rows, create mappings, confirm batches, publish reports, approve a source, or post journals. Owner approval requires the `Approve Source Intake` wizard, the exact phrase `I approve this external source intake`, and the safety acknowledgement.

External source profiles include editable `Column Mappings`. Use `Prepare Column Maps` on a source profile to seed aliases for generic CSV/Excel, Armenian accounting software, 1C/Russian exports, or UAE-style exports. Trial-balance and general-ledger imports use these aliases before falling back to built-in English headers, and header matching is Unicode-aware for Armenian and Cyrillic columns.

The external finance module now installs four safe starter profiles: generic CSV/Excel, Armenian accounting software, 1C, and UAE accounting software. All are configured for trial-balance plus general-ledger import and keep Odoo journal posting disabled. Their editable column maps are prepared during module upgrade/install.

External Finance now includes profile-scoped account mappings. Imported account codes can be left unmapped for review, mapped to an existing Odoo account, ignored for reporting, or classified as synthetic reporting accounts.

Confirmed read-only import batches feed the External Finance `Trial Balance Report` view for downstream financial statements and analysis.

Account mappings also carry statement section, optional subsection, and normal balance metadata so imported balances can be grouped for future financial statements without posting Odoo journal entries.

General ledger CSV import is available as a read-only path too. A balanced sample file is in `docs/external-general-ledger-sample.csv`, and confirmed batches feed the External Finance `General Ledger Report` view.

General-ledger imports also feed a read-only `GL Document Diagnostics` view. GL batches cannot be reviewed or confirmed while any document group is unbalanced.

Manual trial-balance and general-ledger uploads now create `External Import Run` records. Runs keep the source profile, period, source checksum, linked batch, validation status, mapping/classification status, GL diagnostics status, and report publication status together so a daily source-of-record import can be monitored without posting Odoo journal entries.

Source profiles also carry a freshness gate for source-of-record reporting. The gate tracks the latest confirmed published import run, latest published period end, next expected import date, and whether the external source is missing, current, stale, or not required. Starter profiles are primary external daily sources with one-day tolerance, so they stay missing until a real confirmed daily export is imported.

External Finance includes a read-only `Reporting Readiness` view. It checks each source profile before statement consumers use the data, combining freshness status, latest confirmed import, statement summary row count, TB/GL report row counts, and readiness messages.

Confirmed external batches also feed a read-only `Financial Statement Summary` view. It groups trial-balance and general-ledger data by statement section/subsection and normal balance, exposing opening, period, closing, debit-minus-credit, and normal-balance-positive amounts for later statement generation and analysis.

External Finance now includes read-only `Balance Sheet` and `Profit and Loss` menus. They consume only report-ready statement summary rows, so missing or stale daily external source data stays blocked at `Reporting Readiness` and does not appear as financial statements.

The read-only `Balance Sheet Presentation` menu adds subtotal, current-period result, liabilities-and-equity, and balance-check rows over the same report-ready data. It is a presentation bridge only; it does not post retained earnings or alter source rows.

External Finance also includes a read-only `Financial Analysis` menu. It derives management metrics from report-ready statement summaries, including assets, liabilities, equity including current result, working capital, current ratio, debt-to-equity, net profit margin, and balance gap after current result.

The read-only `Financial Trends` menu compares confirmed historical external datasets for the same source profile once the latest profile is reporting-ready. It exposes prior-period values, deltas, percent change, and trend status for the same financial-analysis metrics without posting journals or copying report packages.

External Finance also includes read-only `Financial Ratios` and `Finance Dashboard` menus. Ratio rows stay empty until real reporting-ready source data exists; the dashboard still shows the four primary starter source profiles and their freshness/readiness state without fetching files, calling APIs, or posting journals.

External Finance also includes `Run Sample Pipeline Proof` and `Pipeline Proofs`. The proof action creates synthetic trial-balance/general-ledger source profiles, mappings, import runs, batches, and lines, confirms read-only batches, queries the reporting/statement/analysis/ratio/trend/dashboard views, records explicit external-source-only statement package values, deletes all temporary source rows, and persists only proof counters/values. It fails unless temporary record counts and Odoo `account.move`/`account.move.line` counts return to their starting values, no journal posting is attempted, the balance gap is zero, ratios/trends/dashboard readiness are present, and downstream statement package consumers reconcile.

`l10n_am_bank_import` adds a separate read-only bank statement import lane. It seeds CAMT.052, MT940, and generic Armenian-bank CSV profiles, parses uploaded files into bank statement run/line review tables, and can create match proposals for accountant review. It does not create `account.move`, `account.move.line`, `account.payment`, journal entries, live bank API calls, scheduled imports, or postings.

`l10n_am_release` adds `Armenia Releases > Release Snapshots`. A snapshot reads installed `l10n_am*` modules, compares live Odoo versions with on-disk manifests, counts source files, Python LOC, and test methods, and records zero-delta checks for `account.move`, `account.account`, and `account.tax`. It never upgrades modules, edits manifests, creates accounts, posts journals, crawls sources, or mutates accounting data.

Run the read-only sync/readiness checker after upstream Odoo updates or module upgrades:

```bash
./tools/odoo_armenia_sync_check.py --json-out docs/odoo-armenia-sync-check-latest.json --markdown-out docs/odoo-armenia-sync-check-latest.md
```

Refresh the read-only upstream/custom module catalog before the sync checker after any upstream Odoo fetch:

```bash
./tools/odoo_module_catalog.py --json-out docs/odoo-armenia-module-catalog-latest.json --markdown-out docs/odoo-armenia-module-catalog-latest.md
```
