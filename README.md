# Odoo Armenia Development Workspace

This workspace keeps upstream Odoo Community and Armenia-specific add-ons separate:

- `upstream/odoo/` is the shallow Odoo Community 19.0 checkout.
- `custom-addons/l10n_am/` is the Armenia accounting localization shell.
- `custom-addons/l10n_am_external_finance/` is the optional source-of-record import lane for trial balance/general ledger data.
- `custom-addons/l10n_am_bank_import/` is the optional read-only bank statement import/review lane.
- `custom-addons/l10n_am_tax/` is the DRAFT audit-only tax return/report lane.
- `custom-addons/l10n_am_einvoice/` is the DRAFT local UBL 2.1 e-invoice generator lane.
- `custom-addons/l10n_am_ai/` is the open-source AI/RAG fallback shell for Armenian accounting and tax assistance.
- `custom-addons/l10n_am_oc/` is the seeded operator checklist for owner/accountant/legal action questions.
- `custom-addons/l10n_am_release/` is the release/updateability snapshot lane for the Armenia add-on suite.
- `custom-addons/l10n_am_demo/` is the local cross-module demo runner with bundled sample fixtures.
- `docs/` contains implementation plans and research notes.
- `tools/odoo_upstream_release_channel.py` records the current public Odoo release-channel split: Community `19.0` for source installs plus SaaS 19.x branches/release notes to watch.
- `tools/odoo_module_catalog.py` scans the current upstream Odoo add-on catalog plus the separate Armenia add-ons so upstream/updateability drift is visible.
- `tools/odoo_product_surface_catalog.py` maps the upstream add-on inventory into Odoo product domains, application modules, and Armenia integration areas.
- `tools/odoo_reference_localization_catalog.py` compares Armenia against Odoo France, Germany, Saudi, Saudi EDI, and GCC invoice localization patterns.
- `tools/odoo_chart_replacement_review_package.py` renders the current Armenia chart-template CSVs as a no-write accountant review package.
- `tools/odoo_external_source_adapter_catalog.py` proves the optional external-finance source adapters cover Armenian software, 1C, UAE, and generic TB/GL lanes with no-posting defaults.
- `tools/odoo_external_first_source_import_review_package.py` renders the no-write first external source choice/import-readiness package for Armenian software, 1C, UAE, and generic lanes.
- `tools/odoo_external_source_of_record_catalog.py` proves the optional external-finance lane can act as the reporting source of record without using Odoo accounting postings.
- `tools/odoo_ai_bridge_fallback_catalog.py` proves the paid-Odoo-AI bridge and Community Armenian RAG fallback stay synchronized, read-only, and owner-gated.
- `tools/odoo_ai_copilot_path_review_package.py` renders the no-activation AI copilot path choice package across Enterprise bridge, Community RAG fallback, and hybrid review.
- `tools/odoo_rag_source_approval_review_package.py` renders the Armenian RAG source approval matrix as a no-crawl owner/legal review package.
- `tools/odoo_tax_einvoice_review_package.py` renders the no-filing CPA/SRC tax and e-invoice review package.
- `tools/odoo_hayhashvapah_mcp_connector_catalog.py` renders the no-call HayHashvapah MCP / taxservice.am connector catalog.
- `tools/odoo_hayhashvapah_mcp_answer_packet.py` renders the blank owner/SRC/security answer packet for HayHashvapah MCP connector activation review.

Use `docker compose up -d` from this directory to run a local Odoo 19.0 development instance with the custom add-ons mounted at `/mnt/extra-addons`.

Local URL: `http://127.0.0.1:8069`

Development database: `odoo_armenia_dev`

`l10n_am` includes a development draft Armenian chart template and an accountant-review lane for Armenian chart source candidates. The chart CSVs live under `custom-addons/l10n_am/data/template/` and are consumed by Odoo's chart loader when an Armenia company loads the `am` chart; they are not listed as ordinary manifest data and do not patch Odoo core. The installed draft proves the Odoo localization mechanism works, but it is not production-approved. From Accounting configuration, use `Armenia Chart Review > Import Chart Source` to import and validate an Odoo-style chart CSV before replacing the draft chart template with a CPA-approved source. Use `Armenia Chart Review > Run Chart Load Proof` to create a rollback-only proof record that loads the draft chart into a temporary Armenia company, rolls it back, and stores only the proof counters/defaults.

`l10n_am` also includes a read-only `Chart Replacement Checklist` that combines the latest chart-load proof and chart approval packet. The current development row proves the Armenia `am` chart replacement path loads 101 accounts, 4 taxes, POS receivable `1310`, and rolls back cleanly with zero accounting deltas, while production replacement remains blocked at accountant approval.

`l10n_am` also includes `Armenia Chart Review > Tax Report Mappings`, a metadata-only catalog for VAT, profit-tax, and employee withholding report starting points. These rows map draft tax-template IDs and account codes for CPA/legal review, but they do not create native Odoo `account.report` records, report lines, filing adapters, or submissions.

`l10n_am_tax` adds DRAFT VAT, profit-tax, and employee withholding return wizards plus watermarked PDF reports. It is audit-only: there is no `filed` state, `action_mark_filed()` is blocked, every return keeps SRC submission blocked, and CPA/legal approval is still required before any official filing outside Odoo.

`l10n_am_einvoice` adds a local DRAFT UBL 2.1 XML generator for posted customer invoices. It does not sign, upload, call SRC, or mutate Odoo accounting records beyond its own e-invoice document tables; safety fields and blocked server actions prove PKI signing, provider upload, and SRC submission remain outside Odoo.

The tax/e-invoice lane also has a no-filing review package. It consolidates the 11 draft tax mapping rows, audit-only tax returns, local-only e-invoice generator, blank CPA/SRC answer validation, production blockers, and safety flags into one CPA/SRC handoff without filing returns, signing invoices, uploading to providers, calling SRC, posting journals, or mutating accounting records.

The e-invoice lane also has a no-call HayHashvapah MCP connector catalog plus a disabled Odoo-side connector contract. It records the public A1/HayHashvapah fiscal-engine references, seeds disabled profile/request models, prepares deterministic local payload JSON/checksums for validation or prepare review, records the expected MCP tools for validation, prepare, submit, status, cancel, and signature verification, and proves the current Odoo safety evidence. It keeps MCP calls and `taxservice.am` integration blocked until the exact MCP repo/transport, tool contract, sandbox credentials, certificate policy, SRC schema mapping, CPA/SRC approval, and live submission approval are supplied.

The same lane now includes installed `HayHashvapah MCP Tool Contracts` and `HayHashvapah Answer Previews` menus. Tool contracts hold six disabled-by-default schemas for validate, prepare, submit, status, cancel, and signature verification, link prepared local payloads to their tool contract checksum, and keep actual MCP execution blocked. Answer previews keep no-body connector-readiness evidence in Odoo without clearing owner gates.

The HayHashvapah lane separates public source lineage from the runnable MCP server contract. The disabled profile pins `https://github.com/SamStep74/A1-Localization-AM` as the discovered public fiscal-engine/e-invoice source repository, while the exact MCP server repository, transport, tool contract, credentials, certificates, and SRC approval remain owner-gated.

The HayHashvapah MCP lane also has a focused blank answer packet, no-body validator, and installed Odoo answer-preview intake. They ask for the exact MCP repo URL, transport, server reference, tool-contract review, dry-run scope, Tax Service sandbox evidence, credential/certificate custody, SRC schema mapping, signing workflow, pilot company scope, live submission status, and approval status. The optional `Import HayHashvapah Answer Preview` wizard stores only payload hashes, answer/evidence counts, readiness flags, missing or invalid key names, and unsafe-attempt flags; it does not store answer bodies, credentials, certificates, private keys, payload text, or enable MCP/taxservice calls.

`l10n_am_ai` includes a gated AI copilot readiness lane. It records Armenian legal/tax source candidates, backend/model candidates, provider policies, copilot request packets, and copilot guardrail proofs, but all seeded sources and backends start pending/blocked. Readiness checks, Provider Policies, Copilot Requests, and Guardrail Proofs can prove whether approved source and model prerequisites exist without crawling, indexing, calling a model, storing credentials, filing, posting journals, or mutating accounting records.

The AI lane also has a metadata-only Hugging Face model catalog for the community fallback. It verifies that ATE-2 (`Metric-AI/armenian-text-embeddings-2-base`) is seeded for Armenian embeddings and `Tweeties/tweety-7b-armenian-v24a` is seeded for Armenian generation, while keeping every seeded backend blocked by default. The catalog may read public Hugging Face model-card/API metadata, but it does not download weights, call inference, read credentials, enable providers, crawl sources, index content, create snippets, or mutate accounting records.

The AI lane also has a filesystem-only bridge/fallback catalog. It records official Odoo 19 AI/agent/API/source-install references, verifies the `OdooOnlineProvider` proxy path keeps `tools_enabled = false` and `sources = l10n_am_ai`, verifies the Enterprise backend plus ATE-2/Tweeties fallback pair are seeded, and confirms the four requested RAG source domains and approval packets remain crawl/index/model-call blocked.

The AI lane also has a no-activation copilot path review package. It compares the seeded Enterprise bridge, Community ATE-2/Tweeties RAG fallback, and hybrid review paths in one owner/provider package. It keeps activation blocked until the primary path, lawful Enterprise access or explicit fallback decision, credential policy, fallback model confirmation, RAG source policy, and AI provider activation approval are supplied.

The AI lane also has a no-crawl RAG source approval review package. It renders `arlis.am`, `petekamutner.am`, `datalex.am`, and `accountant.am` into an owner/legal matrix with source type, authority rank, approval packet, robots/storage/crawl/index policy, answer-packet evidence, and production blockers. It reads only local XML and generated JSON evidence, and it does not fetch robots.txt, crawl websites, index content, store source text, create snippets, call models, approve sources, or update source policy.

AI also includes a read-only `RAG Ingestion Checklist` over the four requested source domains (`arlis.am`, `petekamutner.am`, `datalex.am`, and `accountant.am`). It shows the linked approval packet, next blocking review step, safe-to-ingest status, and safety flags; the current seeded state is blocked at owner/legal/source-policy approval and performs no crawl, indexing, model call, credential storage, filing, journal posting, or accounting mutation.

AI now also includes `RAG Snippets`, `Run Sample RAG Proof`, and `RAG Pipeline Proofs`. The proof uses synthetic temporary sources/snippets plus temporary approved ATE-2 and Tweeties backend candidates to prove deterministic retrieval, source authority ordering, and copilot request readiness. It deletes all temporary source/backend/snippet/request rows and persists only proof counters; it does not crawl, index, call an embedding model, call a generation model, post journals, file returns, or mutate accounting records.

`l10n_am_oc` adds an in-Odoo `Operator Checklist` for the owner questions that still block production readiness. It seeds chart CPA signoff, tax review, SRC e-invoice validation, first external source approval, real daily TB/GL sample, AI RAG source approval, Odoo Enterprise AI access decision, and OCA submission-prep items. The `Current Answer Requests` menu renders those blockers as blank JSON answer templates with required answer keys, evidence expectations, completion criteria, and linked checker gates. `Owner Readiness Dashboard` is a read-only SQL-view rollup over current answer requests, bundles, bundle previews, owner-evidence readiness, and no-body/no-write safety counters. `Notification Rollup` is a separate read-only in-app summary of open, overdue, due-soon, no-due-date, and answer-request items; it links back to the relevant owner items without sending email, creating activities, clearing gates, or approving anything. `Owner Decision Board` mirrors the seven current owner/accountant/legal/security decisions in Odoo with 73 answer keys, recommended defaults, evidence requirements, related blocker links, and no-body/no-write safety flags; the first-source row shows request and daily-checklist evidence while keeping real source intake/import blocked, the RAG source-policy row shows source approval and ingestion-checklist evidence while keeping crawl/index/model calls blocked, the chart approval row shows the chart replacement checklist evidence summary while keeping production approval blocked at accountant review, the tax/e-invoice row shows tax mapping, audit-only return, and local-only e-invoice safety counters while keeping CPA/SRC approval blocked, and the HayHashvapah row shows disabled/no-call MCP connector plus answer-preview evidence while keeping Tax Service calls, credentials, certificates, and live submissions blocked. `Evidence Handoff Queue` gives one read-only row per current answer request, points to the latest bundle and preview evidence, requires private evidence references, and shows whether the next step is still an operator-supplied bundle. `Generate Answer Bundle` creates a single current blank-template bundle, and `Answer Bundles` keeps the generated line/counter/hash evidence. `Import Bundle Preview` validates a filled bundle in one pass and stores only bundle-level validation metadata in `Bundle Intake Previews`; each preview is classified as operator-supplied, synthetic proof, or legacy unknown, so synthetic parser proofs cannot clear owner/operator evidence gates. The sync checker keeps a separate blocked owner-evidence gate until a ready `operator_supplied` bundle preview exists. The `Import Answer Preview` wizard validates filled single-item templates and stores only hash/count/status metadata in `Answer Intake Previews`; it does not store answer bodies. Checklist state changes, template reads, dashboard reads, notification rollup reads, decision-board reads, evidence-handoff reads, answer bundles, bundle previews, and intake previews do not mutate Odoo accounting records, call external services, crawl sources, index content, send notifications, clear approvals, store answer bodies, or enable production actions.

The first read-only external finance slice is available from Accounting after installing `l10n_am_external_finance`. A balanced sample file for manual trial-balance testing is in `docs/external-trial-balance-sample.csv`.

External Finance includes a `Source Intake` menu for the real first-source questionnaire. It captures software name/version, export cadence, file format, delivery method, sample-file status, header rows, account-code pattern, currency source, chart-alignment answer, and TB/GL headers. Creating a real source profile from intake is blocked until all required answers are present and the intake is owner-approved through the guarded approval wizard; direct status changes to `owner_approved` are blocked. The created profile keeps Odoo journal posting disabled.

External Finance also includes a read-only `Source Intake Questions` menu. It lists the exact first-source questions needed for Armenian software, 1C, UAE tools, or generic CSV/Excel before a real intake packet is filled. The question registry does not create profiles, import files, confirm batches, publish reports, or post journals.

External Finance also includes read-only `Source Answer Templates`. These render the current question packet as blank JSON templates for Armenian software, 1C, UAE tools, and generic CSV/Excel. They are operator handoff templates only; they do not fill intake answers, create profiles, import files, publish reports, or post journals.

External Finance also includes read-only `Source Onboarding Packages`. Each package opens the matching question packet, blank answer template, and header-only starter CSV files for trial balance and general ledger. The starter CSVs are handoff templates only; they contain no source data and do not create source profiles, import rows, create mappings, confirm batches, publish reports, or post journals.

External Finance also includes read-only `First Source Requests`. This view gives the operator one current answer request per primary external source lane, with the required answer keys, package/template links, starter-header counts, and no-posting safety flags in one place. Opening templates, packages, or questions from this view is a handoff action only; it does not create source intakes, profiles, import files, mappings, batches, reports, journals, or approvals.

External Finance also includes a read-only `Daily Import Checklist`. It shows one operator row per primary external source profile, links the matching onboarding package, and keeps the current no-intake state at `collect_first_source_answers`; it does not mark any profile safe to import until source answers and owner review exist.

External Finance also includes a read-only `Daily Import Runbook`. It joins the daily checklist, first-source request, onboarding package/template coverage, source-intake counters, freshness state, reporting readiness, latest published import, and no-posting safety flags into one daily operator row per primary external source profile.

External Finance also includes a read-only `Daily Import Adapter Queue`. It expands each primary source profile into expected trial-balance/general-ledger dataset rows and keeps future daily adapter status explicit: waiting for source answers, guarded manual upload, or connector-contract review. It does not fetch files, call APIs/SFTP/email/shared folders, create import runs, store credentials, or post journals.

The external first-source import review package gives the operator a filesystem-only choice matrix for the first pilot source. It shows Armenian software, 1C, UAE, and generic lanes are all TB/GL header-ready and no-posting, recommends `armenian_software` as the default first pilot, and keeps real intake/import/reporting blocked until the first-source answers, private sample reference, owner approval, and first real TB/GL import exist.

External Finance also includes `Run Intake Proof` and `Source Intake Proofs`. The proof action creates temporary filled source-answer packets through the real answer-import wizard, owner-approves them through the guarded approval wizard, creates temporary source profiles, prepares TB/GL column maps, deletes all temporary records, and persists only proof counters with zero source/intake/mapping/import/accounting deltas.

External Finance also includes `Run Checklist Proof` and `Checklist Proofs`. The proof action creates temporary source profiles and source-intake packets covering missing answers, owner review, ready-for-profile, and profile-created states, queries the daily checklist transitions, deletes all temporary records, and persists only proof counters with zero source/intake/import/accounting deltas.

External Finance also includes `Run Source Record Proof` and `Source Record Proofs`. This proof reads the current real primary external source profiles and daily checklist rows, records the blocker mix, proves each starter row is package-backed and operator-actionable, and persists only counters with zero source/intake/import/accounting deltas. In the current dev database, all four real source lanes are blocked only at first source answers.

Use `Import Answer Template` only after an operator fills one of those JSON templates. The wizard validates required answers and creates a `Source Intake` packet in owner-review state; it does not create source profiles, import source rows, create mappings, confirm batches, publish reports, approve a source, or post journals. Owner approval requires the `Approve Source Intake` wizard, the exact phrase `I approve this external source intake`, and the safety acknowledgement.

External source profiles include editable `Column Mappings`. Use `Prepare Column Maps` on a source profile to seed aliases for generic CSV/Excel, Armenian accounting software, 1C/Russian exports, or UAE-style exports. Trial-balance and general-ledger imports now use the same built-in source-family aliases as preflight, plus editable column maps, while still accepting built-in English headers; header matching is Unicode-aware for Armenian and Cyrillic columns.

Source profiles also include `Preflight File Headers`. The wizard reads only the uploaded CSV header row, matches trial-balance or general-ledger headers against source-family aliases, clears the uploaded binary after the check, and stores only header/match metadata. It does not create source profiles, import runs, batches, import lines, mappings, journals, model calls, or accounting records.

Source profiles also include `Preflight Sample Rows`. The wizard inspects a bounded number of non-empty CSV data rows in memory, reports parser, period, amount, balance, and GL document-group issues by row number only, clears the uploaded binary after the check, and stores only counts/status metadata. It does not store or render source row values and does not create source profiles, intakes, import runs, batches, import lines, mappings, journals, model calls, or accounting records.

The external finance module now installs four safe starter profiles: generic CSV/Excel, Armenian accounting software, 1C, and UAE accounting software. All are configured for trial-balance plus general-ledger import and keep Odoo journal posting disabled. Their editable column maps are prepared during module upgrade/install.

External Finance now includes profile-scoped account mappings. Imported account codes can be left unmapped for review, mapped to an existing Odoo account, ignored for reporting, or classified as synthetic reporting accounts.

Confirmed read-only import batches feed the External Finance `Trial Balance Report` view for downstream financial statements and analysis.

Account mappings also carry statement section, optional subsection, and normal balance metadata so imported balances can be grouped for future financial statements without posting Odoo journal entries.

General ledger CSV import is available as a read-only path too. A balanced sample file is in `docs/external-general-ledger-sample.csv`, and confirmed batches feed the External Finance `General Ledger Report` view.

General-ledger imports also feed a read-only `GL Document Diagnostics` view. GL batches cannot be reviewed or confirmed while any document group is unbalanced.

Manual trial-balance and general-ledger uploads now create `External Import Run` records. Runs keep the source profile, period, source checksum, linked batch, validation status, mapping/classification status, GL diagnostics status, and report publication status together so a daily source-of-record import can be monitored without posting Odoo journal entries.

Manual trial-balance and general-ledger imports also fail closed against the daily import checklist. Primary external source profiles cannot parse an upload into review rows until first-source answers, owner approval, onboarding templates, and safe-to-import state are present; blocked attempts leave import runs, batches, lines, and accounting records unchanged.

Source profiles also carry a freshness gate for source-of-record reporting. The gate tracks the latest confirmed published import run, latest published period end, next expected import date, and whether the external source is missing, current, stale, or not required. Starter profiles are primary external daily sources with one-day tolerance, so they stay missing until a real confirmed daily export is imported.

External Finance includes a read-only `Reporting Readiness` view. It checks each source profile before statement consumers use the data, combining freshness status, latest confirmed import, statement summary row count, TB/GL report row counts, and readiness messages.

External Finance has a filesystem-only source-of-record catalog that proves the substitute-accounting lane in one place. It checks the four daily primary external source families, owner/source-intake questions, TB/GL adapter coverage, read-only SQL statement/reporting/analysis views, UI menus, proof tests, and no-accounting-mutation safety flags.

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

Generate the current owner/accountant/legal decision packet from the latest sync-check output:

```bash
./tools/odoo_owner_decision_packet.py --json-out docs/odoo-armenia-owner-decision-packet-latest.json --markdown-out docs/odoo-armenia-owner-decision-packet-latest.md
```

Generate the matching blank owner-answer template from the current decision packet:

```bash
./tools/odoo_owner_answer_template.py --json-out docs/odoo-armenia-owner-answer-template-latest.json --markdown-out docs/odoo-armenia-owner-answer-template-latest.md
```

Generate the full import-compatible operator evidence bundle template for the 8 current owner/action requests:

```bash
./tools/odoo_operator_evidence_bundle_template.py --json-out docs/odoo-armenia-operator-evidence-bundle-template-latest.json --markdown-out docs/odoo-armenia-operator-evidence-bundle-template-latest.md
```

Validate an operator evidence bundle locally without storing filled answer bodies. The validator also reports whether the first external-source section has enough detailed answers to feed the External Finance source-intake template:

```bash
./tools/odoo_operator_evidence_bundle_validate.py --payload docs/odoo-armenia-operator-evidence-bundle-template-latest.json --json-out docs/odoo-armenia-operator-evidence-bundle-validation-latest.json --markdown-out docs/odoo-armenia-operator-evidence-bundle-validation-latest.md
```

Generate the focused first-source answer packet for the next operator handoff:

```bash
./tools/odoo_first_source_answer_packet.py --json-out docs/odoo-armenia-first-source-answer-packet-latest.json --markdown-out docs/odoo-armenia-first-source-answer-packet-latest.md
```

Validate a blank or privately filled focused first-source packet without storing answer bodies:

```bash
./tools/odoo_first_source_answer_validate.py --payload docs/odoo-armenia-first-source-answer-packet-latest.json --json-out docs/odoo-armenia-first-source-answer-validation-latest.json --markdown-out docs/odoo-armenia-first-source-answer-validation-latest.md
```

Generate the read-only AI bridge/fallback catalog for lawful Odoo Enterprise/Odoo Online AI access versus the Community Armenian RAG fallback:

```bash
./tools/odoo_ai_bridge_fallback_catalog.py --json-out docs/odoo-armenia-ai-bridge-fallback-catalog-latest.json --markdown-out docs/odoo-armenia-ai-bridge-fallback-catalog-latest.md
```

Generate the no-activation AI copilot path review package for choosing Enterprise bridge, Community RAG fallback, or hybrid review:

```bash
./tools/odoo_ai_copilot_path_review_package.py --json-out docs/odoo-armenia-ai-copilot-path-review-package-latest.json --markdown-out docs/odoo-armenia-ai-copilot-path-review-package-latest.md
```

Generate the focused AI copilot path answer packet for choosing lawful Odoo Enterprise/Odoo Online AI access versus the Community Armenian RAG fallback:

```bash
./tools/odoo_ai_copilot_path_answer_packet.py --json-out docs/odoo-armenia-ai-copilot-path-answer-packet-latest.json --markdown-out docs/odoo-armenia-ai-copilot-path-answer-packet-latest.md
```

Validate a blank or privately filled AI copilot path packet without storing answer bodies, credentials, or calling any AI provider:

```bash
./tools/odoo_ai_copilot_path_answer_validate.py --payload docs/odoo-armenia-ai-copilot-path-answer-packet-latest.json --json-out docs/odoo-armenia-ai-copilot-path-answer-validation-latest.json --markdown-out docs/odoo-armenia-ai-copilot-path-answer-validation-latest.md
```

Generate the focused RAG source-policy packet for owner/legal review of accountant.am, arlis.am, datalex.am, and petekamutner.am:

```bash
./tools/odoo_rag_source_policy_answer_packet.py --json-out docs/odoo-armenia-rag-source-policy-answer-packet-latest.json --markdown-out docs/odoo-armenia-rag-source-policy-answer-packet-latest.md
```

Generate the no-crawl RAG source approval review package for the four Armenian legal/tax source domains:

```bash
./tools/odoo_rag_source_approval_review_package.py --json-out docs/odoo-armenia-rag-source-approval-review-package-latest.json --markdown-out docs/odoo-armenia-rag-source-approval-review-package-latest.md
```

Validate a blank or privately filled RAG source-policy packet without storing answer bodies, crawling, indexing, or calling models:

```bash
./tools/odoo_rag_source_policy_answer_validate.py --payload docs/odoo-armenia-rag-source-policy-answer-packet-latest.json --json-out docs/odoo-armenia-rag-source-policy-answer-validation-latest.json --markdown-out docs/odoo-armenia-rag-source-policy-answer-validation-latest.md
```

Generate the focused Armenian chart approval packet for accountant/CPA source review:

```bash
./tools/odoo_chart_approval_answer_packet.py --json-out docs/odoo-armenia-chart-approval-answer-packet-latest.json --markdown-out docs/odoo-armenia-chart-approval-answer-packet-latest.md
```

Generate the current chart replacement review package for accountant/CPA review of the draft numbered chart:

```bash
./tools/odoo_chart_replacement_review_package.py --json-out docs/odoo-armenia-chart-replacement-review-package-latest.json --markdown-out docs/odoo-armenia-chart-replacement-review-package-latest.md
```

Validate a blank or privately filled chart approval packet without storing answer bodies or applying the chart:

```bash
./tools/odoo_chart_approval_answer_validate.py --payload docs/odoo-armenia-chart-approval-answer-packet-latest.json --json-out docs/odoo-armenia-chart-approval-answer-validation-latest.json --markdown-out docs/odoo-armenia-chart-approval-answer-validation-latest.md
```

Generate the focused tax/e-invoice CPA/SRC review packet:

```bash
./tools/odoo_tax_einvoice_answer_packet.py --json-out docs/odoo-armenia-tax-einvoice-answer-packet-latest.json --markdown-out docs/odoo-armenia-tax-einvoice-answer-packet-latest.md
```

Validate a blank or privately filled tax/e-invoice packet without storing answer bodies or clearing approval gates:

```bash
./tools/odoo_tax_einvoice_answer_validate.py --payload docs/odoo-armenia-tax-einvoice-answer-packet-latest.json --json-out docs/odoo-armenia-tax-einvoice-answer-validation-latest.json --markdown-out docs/odoo-armenia-tax-einvoice-answer-validation-latest.md
```

Generate the no-filing tax/e-invoice review package for CPA/SRC handoff:

```bash
./tools/odoo_tax_einvoice_review_package.py --json-out docs/odoo-armenia-tax-einvoice-review-package-latest.json --markdown-out docs/odoo-armenia-tax-einvoice-review-package-latest.md
```

Generate the no-call HayHashvapah MCP / taxservice.am connector catalog:

```bash
./tools/odoo_hayhashvapah_mcp_connector_catalog.py --json-out docs/odoo-armenia-hayhashvapah-mcp-connector-catalog-latest.json --markdown-out docs/odoo-armenia-hayhashvapah-mcp-connector-catalog-latest.md
```

Generate the focused HayHashvapah MCP connector answer packet:

```bash
./tools/odoo_hayhashvapah_mcp_answer_packet.py --json-out docs/odoo-armenia-hayhashvapah-mcp-answer-packet-latest.json --markdown-out docs/odoo-armenia-hayhashvapah-mcp-answer-packet-latest.md
```

Validate a blank or privately filled HayHashvapah MCP connector packet without storing answers or enabling connector calls:

```bash
./tools/odoo_hayhashvapah_mcp_answer_validate.py --payload docs/odoo-armenia-hayhashvapah-mcp-answer-packet-latest.json --json-out docs/odoo-armenia-hayhashvapah-mcp-answer-validation-latest.json --markdown-out docs/odoo-armenia-hayhashvapah-mcp-answer-validation-latest.md
```

Optionally import the same packet into Odoo as metadata-only readiness evidence from `E-Invoice > Import HayHashvapah Answer Preview`. The wizard stores no answer body or payload text and leaves every connector action blocked.

Generate the focused answer-body storage policy packet for deciding whether filled owner/operator answers stay outside Odoo or can later use private encrypted storage:

```bash
./tools/odoo_answer_body_storage_policy_answer_packet.py --json-out docs/odoo-armenia-answer-body-storage-policy-answer-packet-latest.json --markdown-out docs/odoo-armenia-answer-body-storage-policy-answer-packet-latest.md
```

Validate a blank or privately filled answer-body storage policy packet without storing answer bodies, writing attachments, or changing access policy:

```bash
./tools/odoo_answer_body_storage_policy_answer_validate.py --payload docs/odoo-armenia-answer-body-storage-policy-answer-packet-latest.json --json-out docs/odoo-armenia-answer-body-storage-policy-answer-validation-latest.json --markdown-out docs/odoo-armenia-answer-body-storage-policy-answer-validation-latest.md
```

Check that all focused owner-answer packets cover the current seven repo-level owner decisions and 73 answer keys:

```bash
./tools/odoo_focused_owner_answer_packet_coverage.py --json-out docs/odoo-armenia-focused-owner-answer-packet-coverage-latest.json --markdown-out docs/odoo-armenia-focused-owner-answer-packet-coverage-latest.md
```

Generate the redacted first-source-to-bundle bridge metadata:

```bash
./tools/odoo_first_source_bundle_bridge.py --payload docs/odoo-armenia-first-source-answer-packet-latest.json --json-out docs/odoo-armenia-first-source-bundle-bridge-latest.json --markdown-out docs/odoo-armenia-first-source-bundle-bridge-latest.md
```

Project the focused first-source packet onto the External Finance source-answer import payload shape without answer values:

```bash
./tools/odoo_first_source_intake_projection.py --payload docs/odoo-armenia-first-source-answer-packet-latest.json --json-out docs/odoo-armenia-first-source-intake-projection-latest.json --markdown-out docs/odoo-armenia-first-source-intake-projection-latest.md
```

Refresh the no-write external first-source import review package for choosing the first pilot source family:

```bash
./tools/odoo_external_first_source_import_review_package.py --json-out docs/odoo-armenia-external-first-source-import-review-package-latest.json --markdown-out docs/odoo-armenia-external-first-source-import-review-package-latest.md
```

Refresh the external file header preflight proving starter TB/GL headers remain parser-compatible:

```bash
./tools/odoo_external_file_preflight.py --json-out docs/odoo-armenia-external-file-header-preflight-latest.json --markdown-out docs/odoo-armenia-external-file-header-preflight-latest.md
```

Refresh the external source-adapter catalog proving every supported source family still has a safe profile, answer template, onboarding package, and TB/GL alias contract:

```bash
./tools/odoo_external_source_adapter_catalog.py --json-out docs/odoo-armenia-external-source-adapter-catalog-latest.json --markdown-out docs/odoo-armenia-external-source-adapter-catalog-latest.md
```

Refresh the external source-of-record catalog proving the substitute-accounting reporting lane stays complete and no-posting:

```bash
./tools/odoo_external_source_of_record_catalog.py --json-out docs/odoo-armenia-external-source-of-record-catalog-latest.json --markdown-out docs/odoo-armenia-external-source-of-record-catalog-latest.md
```

Refresh the read-only upstream/custom module catalog before the sync checker after any upstream Odoo fetch:

```bash
./tools/odoo_module_catalog.py --json-out docs/odoo-armenia-module-catalog-latest.json --markdown-out docs/odoo-armenia-module-catalog-latest.md
```

Refresh the product-surface catalog that maps the upstream Community module inventory to Armenia integration areas:

```bash
./tools/odoo_product_surface_catalog.py --json-out docs/odoo-armenia-product-surface-catalog-latest.json --markdown-out docs/odoo-armenia-product-surface-catalog-latest.md
```

Refresh the upstream release-channel proof before the sync checker when Odoo publishes a new release note or branch:

```bash
./tools/odoo_upstream_release_channel.py --json-out docs/odoo-armenia-upstream-release-channel-latest.json --markdown-out docs/odoo-armenia-upstream-release-channel-latest.md
```

Refresh the reference localization catalog after upstream localization changes:

```bash
./tools/odoo_reference_localization_catalog.py --json-out docs/odoo-armenia-reference-localization-catalog-latest.json --markdown-out docs/odoo-armenia-reference-localization-catalog-latest.md
```
