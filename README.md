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
- `tools/odoo_github_product_research_catalog.py` records SamStep74/Armosphera GitHub product research and turns it into safe Odoo Armenia localization fine-tuning recommendations.
- `tools/odoo_cross_repo_artifact_sync_audit.py` implements the product-research cross-repo sweep recommendation as a filesystem-only audit of generated artifact pairs, sync-checker gates, custom add-on manifests, and no-private-data safety.
- `tools/odoo_hayhashvapah_github_live_discovery.py` refreshes authenticated SamStep74/Armosphera HayHashvapah GitHub metadata without cloning repos or storing source bodies.
- `tools/odoo_chart_replacement_review_package.py` renders the current Armenia chart-template CSVs as a no-write accountant review package.
- `tools/odoo_chart_a1_public_parity.py` compares the local Odoo Armenia chart codes with the public A1 Armenia chart lineage using hashes, counts, and bounded code samples only.
- `tools/odoo_chart_approval_recommended_answer_packet.py` renders Sam-delegated recommended chart review answers while accountant production approval remains blocked.
- `tools/odoo_external_source_adapter_catalog.py` proves the optional external-finance source adapters cover Armenian software, 1C, UAE, and generic TB/GL lanes with no-posting defaults.
- `tools/odoo_external_first_source_import_review_package.py` renders the no-write first external source choice/import-readiness package for Armenian software, 1C, UAE, and generic lanes.
- `tools/odoo_armosphera_tb_gl_file_discovery.py` discovers local Armosphera LLC accounting-file candidates with metadata/checksums only and keeps canonical TB/GL import readiness explicit.
- `tools/odoo_armosphera_tb_gl_header_review_packet.py` performs a shape-only Armosphera header review over selected CSV/XLSX files and temporary-converted legacy XLS files, with explicit legacy XLS reviewed/skipped/unaccounted coverage, without storing headers, rows, amounts, or converted workbooks.
- `tools/odoo_armosphera_tb_gl_import_decision_packet.py` bridges Armosphera file discovery to the guarded import path, blocking management-balance and bank-statement files from source-of-record TB/GL import until canonical exports exist.
- `tools/odoo_armosphera_canonical_export_request_packet.py` renders the exact Armosphera source-system TB/GL export request and blank parser-compatible CSV templates after local files fail the header review.
- `tools/odoo_armosphera_pilot_period_recommendation_packet.py` answers the first Armosphera export-period question with the latest fully closed calendar month and prefilled private-preflight commands, without reading private files.
- `tools/odoo_armosphera_private_export_preflight.py` prepares the no-row private Armosphera export preflight receipt, can auto-detect exactly one canonical TB/GL pair in the git-ignored private drop zone, and can later inspect real TB/GL CSV headers plus bounded sample rows without storing row values.
- `tools/odoo_armosphera_private_preflight_receipt_bridge.py` converts a private Armosphera preflight receipt into the allowed aggregate private-review receipt template only after explicit review flags; the companion receipt validator can then produce a metadata-only validation artifact for Odoo intake, without copying private file identifiers, rows, values, or approvals.
- `tools/odoo_external_source_of_record_catalog.py` proves the optional external-finance lane can act as the reporting source of record without using Odoo accounting postings.
- `tools/odoo_external_finance_reporting_blueprint.py` proves how external TB/GL source-of-record data feeds statements, analysis, ratios, trends, and dashboard rows while live Armosphera data remains blocked.
- `tools/odoo_goal_readiness_audit_packet.py` maps the original Odoo Armenia objective to current sync evidence, recommended answers, private-review runbook readiness, and the remaining accountant/CPA/private-data blockers.
- `tools/odoo_objective_completion_gap_audit.py` maps each original objective requirement to current proof gates, development status, production blockers, and the final can-complete decision.
- `tools/odoo_production_cutover_rehearsal_packet.py` turns the current development-ready evidence into a read-only post-approval cutover sequence with command/action templates, evidence bundles, and negative controls.
- `tools/odoo_goal_recommended_answer_synthesis.py` consolidates the current Sam-delegated recommended answers into one objective-level question/evidence/blocker matrix without clearing regulated or private-data gates.
- `tools/odoo_private_evidence_workspace_manifest.py` maps the remaining accountant/CPA/private TB/GL evidence bundles to git-ignored private location templates and public metadata rules without reading or storing private evidence.
- `tools/odoo_private_evidence_workspace_bootstrap.py` creates only the empty git-ignored private evidence drop-zone directories when explicitly asked, then reports directory readiness without reading private files or clearing gates.
- `tools/odoo_private_evidence_placement_packet.py` consolidates the remaining blocker intake, runbook, manifest, and bootstrap into one public private-evidence placement checklist without reading private folders or storing filled evidence.
- `tools/odoo_private_review_receipt_contract.py` defines the aggregate-only public receipt contract for future private accountant, CPA/SRC, and Armosphera TB/GL reviews without validating private evidence or leaking private fields.
- `tools/odoo_private_review_receipt_template.py` renders a blank aggregate receipt template from the contract without storing filled receipt values.
- `tools/odoo_private_review_receipt_validate.py` validates blank or privately prepared aggregate receipt metadata without echoing receipt values or clearing gates.
- `tools/odoo_remaining_blocker_resolution_packet.py` converts the current sync blockers into exact accountant/CPA/private-data evidence requests and operator handoff steps without clearing those gates.
- `tools/odoo_remaining_blocker_evidence_intake_template.py` renders a blank no-private-data JSON intake template for those remaining evidence bundles.
- `tools/odoo_remaining_blocker_evidence_intake_validate.py` validates blank or privately filled remaining-blocker intake metadata without storing evidence bodies or clearing gates.
- `tools/odoo_remaining_blocker_private_review_runbook.py` renders the private-review next-action runbook for the remaining evidence bundles without storing private evidence or clearing gates.
- `tools/odoo_first_source_recommended_answer_packet.py` renders the recommended Armenian-software first-source answer packet and source-answer import payload for guarded development intake/profile review.
- `tools/odoo_ai_bridge_fallback_catalog.py` proves the paid-Odoo-AI bridge and Community Armenian RAG fallback stay synchronized, read-only, and owner-gated.
- `tools/odoo_ai_copilot_path_review_package.py` renders the no-activation AI copilot path choice package across Enterprise bridge, Community RAG fallback, and hybrid review.
- `tools/odoo_ai_copilot_path_recommended_answer_packet.py` renders Sam-delegated recommended AI copilot path answers while provider activation remains blocked.
- `tools/odoo_rag_source_approval_review_package.py` renders the Armenian RAG source approval matrix as a no-crawl owner/legal review package.
- `tools/odoo_rag_source_legal_review_request_packet.py` renders the four-domain RAG legal/robots review request while crawl, index, storage, and model activation remain blocked.
- `tools/odoo_rag_source_policy_recommended_answer_packet.py` renders Sam-delegated recommended RAG source-policy answers while crawl/index/model calls remain blocked.
- `tools/odoo_tax_einvoice_review_package.py` renders the no-filing CPA/SRC tax and e-invoice review package.
- `tools/odoo_tax_einvoice_a1_public_parity.py` compares local tax/e-invoice review surfaces against public A1 VAT/e-invoice sources with hashes, official line/field identifiers, counts, and bounded gaps only.
- `tools/odoo_tax_einvoice_recommended_answer_packet.py` renders Sam-delegated recommended tax/e-invoice review answers while CPA/SRC approval, filings, and submission remain blocked.
- `tools/odoo_taxservice_endpoint_discovery_catalog.py` renders the metadata-only Tax Service portal/PDF/WSDL endpoint discovery catalog.
- `tools/odoo_hayhashvapah_mcp_connector_catalog.py` renders the no-call HayHashvapah MCP / taxservice.am connector catalog, including pinned private MAX runtime-entrypoint metadata for review.
- `tools/odoo_hayhashvapah_contract_review_request_packet.py` renders the focused HayHashvapah MCP-or-API-adapter contract review request while all runtime, credential, Tax Service, and Odoo mutation actions remain blocked.
- `tools/odoo_hayhashvapah_mcp_answer_packet.py` renders the blank owner/SRC/security answer packet for HayHashvapah MCP connector activation review.
- `tools/odoo_answer_body_storage_policy_recommended_answer_packet.py` renders Sam-delegated recommended answer-body storage policy answers while keeping Odoo metadata-only and private storage unapproved.
- `tools/odoo_operator_evidence_bundle_recommended.py` renders Sam-delegated recommended answers for the full current operator evidence bundle while keeping Odoo storage no-body and review-only.

Use `docker compose up -d` from this directory to run a local Odoo 19.0 development instance with the custom add-ons mounted at `/mnt/extra-addons`.

Local URL: `http://127.0.0.1:8069`

Development database: `odoo_armenia_dev`

`l10n_am` includes a development draft Armenian chart template and an accountant-review lane for Armenian chart source candidates. The chart CSVs live under `custom-addons/l10n_am/data/template/` and are consumed by Odoo's chart loader when an Armenia company loads the `am` chart; they are not listed as ordinary manifest data and do not patch Odoo core. The installed draft proves the Odoo localization mechanism works, but it is not production-approved. From Accounting configuration, use `Armenia Chart Review > Import Chart Source` to import and validate an Odoo-style chart CSV before replacing the draft chart template with a CPA-approved source. Use `Armenia Chart Review > Run Chart Load Proof` to create a rollback-only proof record that loads the draft chart into a temporary Armenia company, rolls it back, and stores only the proof counters/defaults.

`l10n_am` also includes a read-only `Chart Replacement Checklist` that combines the latest chart-load proof and chart approval packet. The current development row proves the Armenia `am` chart replacement path loads 101 accounts, 4 taxes, POS receivable `1310`, and rolls back cleanly with zero accounting deltas, while production replacement remains blocked at accountant approval.

The chart lane also includes a public A1 chart parity packet. It reads the public `SamStep74/A1-Localization-AM` chart source through GitHub, stores no source body or public account names, and records only source hashes, counts, class coverage, and bounded code examples. The current packet compares the 92 local four-digit Odoo chart accounts against 623 public A1 codes, finds 63/84 local parent-code overlaps and 70/92 local rows with a public A1 parent, and keeps 21 local parent-code gaps as accountant-review work rather than production approval.

`l10n_am` also includes `Armenia Chart Review > Tax Report Mappings`, a metadata-only catalog for VAT, profit-tax, and employee withholding report starting points. These rows map draft tax-template IDs and account codes for CPA/legal review, but they do not create native Odoo `account.report` records, report lines, filing adapters, or submissions.

`l10n_am` now includes `Armenia Chart Review > Identity Validation Rules`, a read-only catalog of candidate HVHH/taxpayer-ID and Armenian +374 phone validation rules. The catalog is source-backed metadata for future partner/import/e-invoice/external-finance validation policy, with synthetic examples and sample checks only; it does not enforce on partners or imports, store real identifiers or phone values, clear gates, or mark production ready.

`l10n_am_tax` adds DRAFT VAT, profit-tax, and employee withholding return wizards plus watermarked PDF reports. It is audit-only: there is no `filed` state, `action_mark_filed()` is blocked, every return keeps SRC submission blocked, and CPA/legal approval is still required before any official filing outside Odoo.

`l10n_am_einvoice` adds a local DRAFT UBL 2.1 XML generator for posted customer invoices. It does not sign, upload, call SRC, or mutate Odoo accounting records beyond its own e-invoice document tables; safety fields and blocked server actions prove PKI signing, provider upload, and SRC submission remain outside Odoo.

The tax/e-invoice lane also has a no-filing review package. It consolidates the 11 draft tax mapping rows, audit-only tax returns, local-only e-invoice generator, blank CPA/SRC answer validation, production blockers, and safety flags into one CPA/SRC handoff without filing returns, signing invoices, uploading to providers, calling SRC, posting journals, or mutating accounting records.

The same lane now includes a public A1 tax/e-invoice parity packet. It reads public `SamStep74/A1-Localization-AM` VAT-return and e-invoice sources through GitHub, stores no source bodies or labels, and records only source hashes, public VAT line identifiers, public e-invoice field identifiers, local bridge counts, and review gaps. The current packet sees 2 public files and 7 relevant public tests, covers 6/9 public VAT lines locally with lines 9, 13, and 17 still needing review, covers 10/13 public e-invoice validation fields, overlaps 2/2 issued-invoice VAT rates, and keeps every tax mapping unapproved pending CPA/SRC review.

The same lane now includes a metadata-only Tax Service endpoint discovery catalog. It verifies that the public e-invoice portal root, user-guide PDF, and `invoiceService` WSDL are reachable, parses bounded WSDL service/operation metadata, and records the bare `taxservice.am` root-domain probes as review items. It does not log in, send SOAP requests, store endpoint bodies, read credentials, sign, submit, poll, cancel, post journals, or file returns.

The e-invoice lane also has a no-call HayHashvapah MCP / private API adapter connector catalog plus disabled Odoo-side connector contracts. It records the public A1/HayHashvapah fiscal-engine references, seeds disabled profile/request models, prepares deterministic local payload JSON/checksums for validation or prepare review, records the expected MCP tools for validation, prepare, submit, status, cancel, and signature verification, and now keeps the private HayHashvapah MAX app as a separate blocked HTTP/API adapter candidate. It keeps MCP calls, private API calls, and `taxservice.am` integration blocked until the exact MCP repo/transport or reviewed API adapter contract, tool contract, sandbox credentials, certificate policy, SRC schema mapping, CPA/SRC approval, and live submission approval are supplied.

The same lane now includes installed `HayHashvapah MCP Tool Contracts`, `HayHashvapah API Adapter Candidates`, `HayHashvapah API Endpoint Contracts`, `HayHashvapah API Dry-Run Reviews`, and `HayHashvapah Answer Previews` menus. Tool contracts hold six disabled-by-default schemas for validate, prepare, submit, status, cancel, and signature verification, link prepared local payloads to their tool contract checksum, and keep actual MCP execution blocked. API adapter candidates record the private `Armosphera/A1-SMB-HH-HY-MAX` source ref, inspected app/API paths, authenticated GitHub discovery snapshot, required reviews, and no-call/no-taxservice/no-secret/no-posting flags. API endpoint contracts record 14 observed private MAX route contracts as read-only metadata, splitting dry-run/reference-safe routes such as `/healthz`, `/readyz`, `/docs`, invoice/tax/report reads, and trial-balance/VAT report reads from blocked state-changing or secret-generating routes such as invoice create/approve/send and API-key creation. API dry-run reviews link a prepared local payload checksum to the eight safe endpoint contracts for adapter-contract review, store no response bodies, and reject blocked, non-dry-run, state-changing, or secret-generating routes. Answer previews keep no-body connector-readiness evidence in Odoo without clearing owner gates.

The HayHashvapah lane separates public source lineage, private app/API evidence, and the runnable MCP/API contract. The disabled profile pins `https://github.com/SamStep74/A1-Localization-AM` as the discovered public fiscal-engine/e-invoice source repository, and the GitHub catalog now records the owner-reported signal plus authenticated private discovery of `https://github.com/Armosphera/A1-SMB-HH-HY-MAX` at `4f1dac9bf4763b267e07ef5a222fdff95a307d6e`. The Odoo profile/candidate discovery snapshot records current auth account `Armosphera`, visible repo counts `SamStep74=10` and `Armosphera=20` (`8` private), six unresolved direct HayHashvapah MCP repo probes, 302 inspected private-app paths, and zero explicit MCP paths inside the private MAX app. Direct file reads confirm `src/config/env.ts` exposes mock/tiknik/signum e-invoice provider config and `src/lib/egress.ts` keeps outbound network blocked unless explicitly allowed. Odoo therefore stores it as a blocked HTTP/API adapter candidate, not as a runnable MCP server. The exact MCP server repository/path or a reviewed HTTP/API adapter contract, transport, tool contract, credentials, certificates, and SRC approval remain owner-gated before runtime use.

The live HayHashvapah GitHub discovery artifact refreshes that owner-reported MCP search with the current authenticated GitHub CLI session. The latest metadata-only run saw `SamStep74=10` visible repos and `Armosphera=20` visible repos (`8` private), resolved `0/6` direct HayHashvapah MCP repo probes, found `0` MCP repo-search hits, and path-probed six selected product/private repos without cloning or storing file bodies. It confirms the private `Armosphera/A1-SMB-HH-HY-MAX` app is visible with 302 path entries and invoice/API surfaces, and the private `Armosphera/A1-Suite-Local-MAX` suite has 28 HayHashvapah path names, but still no explicit MCP path. The recommended runtime answer remains: keep Odoo MCP, private API, and `taxservice.am` calls blocked until an exact MCP repo/ref/path or reviewed API-adapter contract is approved.

The HayHashvapah MCP lane also has a focused blank answer packet, no-body validator, and installed Odoo answer-preview intake. They ask for the exact MCP repo URL, transport, server reference, tool-contract review, dry-run scope, Tax Service sandbox evidence, credential/certificate custody, SRC schema mapping, signing workflow, pilot company scope, live submission status, and approval status. The optional `Import HayHashvapah Answer Preview` wizard stores only payload hashes, answer/evidence counts, readiness flags, missing or invalid key names, and unsafe-attempt flags; it does not store answer bodies, credentials, certificates, private keys, payload text, or enable MCP/taxservice calls.

The GitHub product-research catalog records current SamStep74/Armosphera localization evidence across A1 Localization AM, A1 Platform HayHashvapah product/import surfaces, A1 Validator, ERPNext/Frappe Armenia/UAE/AI apps, A1 AI Core, A1 Suite Local ANT, the private HayHashvapah MAX API app, and related governance repositories. It answers the owner questions with recommended defaults: use those products as research, lineage, and parity-test inputs; do not import external code without license/owner review; treat the private HayHashvapah MAX repo as API/source evidence but require either a reviewed API adapter contract or an exact runnable MCP repo/path before runtime integration; prioritize chart/VAT/e-invoice validator parity, then external TB/GL reporting cases, AI/provider policy alignment, and payroll later. The catalog is metadata-only and does not clone repositories, copy code, approve charts/tax mappings, start MCP, connect to `taxservice.am`, call models, post journals, or file returns.

`l10n_am_ai` includes a gated AI copilot readiness lane. It records Armenian legal/tax source candidates, backend/model candidates, provider policies, copilot request packets, and copilot guardrail proofs, but all seeded sources and backends start pending/blocked. Readiness checks, Provider Policies, Copilot Requests, and Guardrail Proofs can prove whether approved source and model prerequisites exist without crawling, indexing, calling a model, storing credentials, filing, posting journals, or mutating accounting records.

The AI lane also has a metadata-only Hugging Face model catalog for the community fallback. It verifies that ATE-2 (`Metric-AI/armenian-text-embeddings-2-base`) is seeded for Armenian embeddings and `Tweeties/tweety-7b-armenian-v24a` is seeded for Armenian generation, while keeping every seeded backend blocked by default. The catalog may read public Hugging Face model-card/API metadata, but it does not download weights, call inference, read credentials, enable providers, crawl sources, index content, create snippets, or mutate accounting records.

The AI lane also has a filesystem-only bridge/fallback catalog. It records official Odoo 19 AI/agent/API/source-install references, verifies the `OdooOnlineProvider` proxy path keeps `tools_enabled = false` and `sources = l10n_am_ai`, verifies the Enterprise backend plus ATE-2/Tweeties fallback pair are seeded, and confirms the four requested RAG source domains and approval packets remain crawl/index/model-call blocked.

The AI lane also has a no-activation copilot path review package. It compares the seeded Enterprise bridge, Community ATE-2/Tweeties RAG fallback, and hybrid review paths in one owner/provider package. It keeps activation blocked until the primary path, lawful Enterprise access or explicit fallback decision, credential policy, fallback model confirmation, RAG source policy, and AI provider activation approval are supplied.

The AI lane also has a no-crawl RAG source approval review package. It renders `arlis.am`, `petekamutner.am`, `datalex.am`, and `accountant.am` into an owner/legal matrix with source type, authority rank, approval packet, robots/storage/crawl/index policy, answer-packet evidence, and production blockers. It reads only local XML and generated JSON evidence, and it does not fetch robots.txt, crawl websites, index content, store source text, create snippets, call models, approve sources, or update source policy.

AI also includes a read-only `RAG Ingestion Checklist` over the four requested source domains (`arlis.am`, `petekamutner.am`, `datalex.am`, and `accountant.am`). It shows the linked approval packet, next blocking review step, safe-to-ingest status, recommended-public-source marker, metadata-only owner-approval marker, and safety flags; the seeded state is blocked at owner/legal/source-policy approval and performs no crawl, indexing, model call, credential storage, filing, journal posting, or accounting mutation. The `Record Recommended Metadata-Only Owner Approval` action records Sam's approval of those four domains for metadata-only Community RAG planning only, moving the next checklist step to legal/source-policy review while keeping source apply, crawl, index, snippets, embeddings, model calls, and production use blocked.

AI now also includes `RAG Snippets`, `Run Sample RAG Proof`, and `RAG Pipeline Proofs`. The proof uses synthetic temporary sources/snippets plus temporary approved ATE-2 and Tweeties backend candidates to prove deterministic retrieval, source authority ordering, and copilot request readiness. It deletes all temporary source/backend/snippet/request rows and persists only proof counters; it does not crawl, index, call an embedding model, call a generation model, post journals, file returns, or mutate accounting records.

`l10n_am_oc` adds an in-Odoo `Operator Checklist` for the owner questions that still block production readiness. It seeds chart CPA signoff, tax review, SRC e-invoice validation, first external source approval, real daily TB/GL sample, AI RAG source approval, Odoo Enterprise AI access decision, and OCA submission-prep items. The `Current Answer Requests` menu renders those blockers as blank JSON answer templates with required answer keys, evidence expectations, completion criteria, and linked checker gates. `Owner Readiness Dashboard` is a read-only SQL-view rollup over current answer requests, bundles, bundle previews, owner-evidence readiness, and no-body/no-write safety counters. `Notification Rollup` is a separate read-only in-app summary of open, overdue, due-soon, no-due-date, and answer-request items; it links back to the relevant owner items without sending email, creating activities, clearing gates, or approving anything. `Owner Decision Board` mirrors the seven current owner/accountant/legal/security decisions in Odoo with 73 answer keys, recommended defaults, evidence requirements, related blocker links, and no-body/no-write safety flags; the first-source row shows request and daily-checklist evidence while keeping real imports/reporting/production blocked, the RAG source-policy row shows source approval and ingestion-checklist evidence while keeping crawl/index/model calls blocked, the chart approval row shows the chart replacement checklist evidence summary while keeping production approval blocked at accountant review, the tax/e-invoice row shows tax mapping, audit-only return, and local-only e-invoice safety counters while keeping CPA/SRC approval blocked, the HayHashvapah row shows disabled/no-call MCP connector plus answer-preview evidence while keeping Tax Service calls, credentials, certificates, and live submissions blocked, and the answer-body storage row shows metadata-only policy review while keeping private storage unapproved. `Recommended Answer Evidence` mirrors the seven validated recommended-answer packets as no-body, read-only review evidence and lets the board mark those seven decisions ready for review without production approval. `GitHub Product Research Backlog` mirrors the 13 SamStep74/Armosphera fine-tuning recommendations from the product-research catalog as metadata-only implementation backlog rows, linking chart, VAT/e-invoice, HayHashvapah, AI, external-finance, connector-safety, sibling-localization, and cross-repo governance research to target Odoo modules without copying code or enabling runtime integrations. `Goal Recommended Answers` mirrors the objective-level synthesis as 12 read-only question/answer/evidence rows for Odoo source tracking, module split, numbered chart, Community RAG, RAG sources, HayHashvapah/TaxService, external TB/GL substitute mode, Armosphera first dataset, private evidence policy, GitHub product research, and production go/no-go; it cannot clear gates or approve production. `Objective Completion Gap` mirrors the 11 original objective requirements as read-only rows with 75/75 proof-gate coverage, 18 blocker references, development/production-blocked status, and no-operation safety flags; it cannot clear approvals or mark the project production-ready. `Remaining Blocker Resolution` mirrors the 9 live production blockers as read-only operator-handoff rows with 66 required evidence items, 44 Odoo review action pointers, 45 forbidden actions, and chart/tax/private-TB-GL grouping; it cannot clear gates, import files, publish reports, or approve production. `Evidence Handoff Queue` gives one read-only row per current answer request, points to the latest bundle and preview evidence, requires private evidence references, and shows whether the next step is still an operator-supplied bundle. `Generate Answer Bundle` creates a single current blank-template bundle, and `Answer Bundles` keeps the generated line/counter/hash evidence. `Import Bundle Preview` validates a filled bundle in one pass and stores only bundle-level validation metadata in `Bundle Intake Previews`; each preview is classified as operator-supplied, synthetic proof, or legacy unknown, so synthetic parser proofs cannot clear owner/operator evidence gates. The recommended bundle lane can produce Sam-delegated answers for all 8 current requests and import only a ready `operator_supplied` no-body preview; this clears the operator-evidence checker gate but does not approve production, store answer bodies, create source profiles, import rows, enable AI/RAG, connect HayHashvapah, or file anything. The `Import Answer Preview` wizard validates filled single-item templates and stores only hash/count/status metadata in `Answer Intake Previews`; it does not store answer bodies. Checklist state changes, template reads, dashboard reads, notification rollup reads, decision-board reads, recommended-evidence reads, product-research-backlog reads, goal-recommended-answer reads, objective-completion-gap reads, remaining-blocker-resolution reads, evidence-handoff reads, answer bundles, bundle previews, and intake previews do not mutate Odoo accounting records, call external services, crawl sources, index content, send notifications, clear approvals, store answer bodies, or enable production actions.

`Safe-Now Public Refresh Commands` mirrors the 14 public-evidence refresh commands from the production cutover rehearsal packet as individual read-only Odoo rows with expected JSON/Markdown output paths and safety flags. It is a review checklist only: it does not run commands, inspect private directories, import files, clear gates, call services, crawl/index sources, call AI models, or mark production ready.

`Post-Approval Cutover Actions` mirrors the 11 blocked cutover actions that remain after the safe public refresh phase: accountant chart activation, CPA/SRC tax and e-invoice review, HayHashvapah/TaxService contract review, Armosphera TB/GL private preflight/import-for-review, Community RAG source-policy review, and final evidence-gated sync/audit commands. It links each action to the cutover phase and blocker/runbook rows, but remains read-only and cannot execute commands, import private files, clear gates, call services, crawl/index sources, call AI models, or mark production ready.

Owner Checklist also exposes `Private Review Receipt Status`, a read-only aggregate surface for the accountant chart approval, CPA/SRC tax and e-invoice approval, and Armosphera current TB/GL receipt bundles. Each row now shows the planned public validation artifact path, Markdown path, and validator command to use before importing metadata into Odoo; the Armosphera row points to the bridge-specific validation artifact generated from `odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.json`. `Public Validation Artifacts` is a companion read-only queue that lists those generated validation routes in one operator menu and opens the same guarded loader. The dev compose stack mounts `./docs` read-only at `/workspace/odoo-armenia-docs`, so `Load Public Validation` can preload only whitelisted `docs/odoo-armenia-*.json` artifacts into the receipt-validation wizard as `public_generated`; `Import Receipt Validation` remains the manual `operator_supplied` path for real private-review metadata. `Receipt Validation Previews` stores hashes, counts, missing/unknown/unsafe key names, source-kind provenance, and line counters only. These surfaces show public counters, missing-value status, private location templates, latest validation metadata, and no-operation safety flags; they cannot import files, store private identifiers or receipt values, clear gates, post journals, file returns, call Tax Service, call external services, or call AI models.

The first read-only external finance slice is available from Accounting after installing `l10n_am_external_finance`. A balanced sample file for manual trial-balance testing is in `docs/external-trial-balance-sample.csv`.

External Finance includes a `Source Intake` menu for the real first-source questionnaire. It captures software name/version, export cadence, file format, delivery method, sample-file status, header rows, account-code pattern, currency source, chart-alignment answer, and TB/GL headers. Creating a real source profile from intake is blocked until all required answers are present and the intake is owner-approved through the guarded approval wizard; direct status changes to `owner_approved` are blocked. The created profile keeps Odoo journal posting disabled.

External Finance also includes a read-only `Source Intake Questions` menu. It lists the exact first-source questions needed for Armenian software, 1C, UAE tools, or generic CSV/Excel before a real intake packet is filled. The question registry does not create profiles, import files, confirm batches, publish reports, or post journals.

External Finance also includes read-only `Source Answer Templates`. These render the current question packet as blank JSON templates for Armenian software, 1C, UAE tools, and generic CSV/Excel. They are operator handoff templates only; they do not fill intake answers, create profiles, import files, publish reports, or post journals.

External Finance also includes read-only `Source Onboarding Packages`. Each package opens the matching question packet, blank answer template, and header-only starter CSV files for trial balance and general ledger. The starter CSVs are handoff templates only; they contain no source data and do not create source profiles, import rows, create mappings, confirm batches, publish reports, or post journals.

External Finance also includes read-only `First Source Requests`. This view gives the operator one current answer request per primary external source lane, with the required answer keys, package/template links, starter-header counts, and no-posting safety flags in one place. Opening templates, packages, or questions from this view is a handoff action only; it does not create source intakes, profiles, import files, mappings, batches, reports, journals, or approvals.

External Finance also includes a read-only `Daily Import Checklist`. It shows one operator row per primary external source profile, links the matching onboarding package, and separates starter profiles still collecting first-source answers from any guarded development profile that is safe only for manual import preparation. It does not publish reports or mark the reporting source current until a real TB/GL import is reviewed and published.

External Finance also includes a read-only `Daily Import Runbook`. It joins the daily checklist, first-source request, onboarding package/template coverage, source-intake counters, freshness state, reporting readiness, latest published import, and no-posting safety flags into one daily operator row per primary external source profile.

External Finance also includes a read-only `Daily Import SLA Queue`. It turns each primary external source profile into one daily dispatch row with SLA status, due/overdue counters, next expected import date, adapter coverage, paired TB/GL readiness, private-export waiting counts, and buttons back to the runbook, adapter queue, and pair-readiness queue. It does not fetch files, import source rows, publish reports, clear freshness, call external services, store credentials, or post journals.

External Finance also includes a read-only `Daily Import Adapter Queue`. It expands each primary source profile into expected trial-balance/general-ledger dataset rows and keeps future daily adapter status explicit: waiting for source answers, guarded manual upload, or connector-contract review. It does not fetch files, call APIs/SFTP/email/shared folders, create import runs, store credentials, or post journals.

External Finance also includes read-only `Source Adapter Contracts` for Armenian software, 1C, UAE software, and generic CSV/Excel trial-balance/general-ledger manual-upload lanes. Each Daily Import Adapter Queue row links to its parser contract, required header count, manual-upload readiness, and automatic-fetch-disabled flag before any connector/runtime design is allowed.

External Finance also includes a read-only `Daily TB/GL Pair Readiness` view. It joins the Daily Import Runbook, both TB/GL adapter queue rows, both source adapter contracts, the latest private export receipt when one exists, and the latest confirmed TB/GL batches, so operators can see whether pair preflight or guarded pair import review can open and whether a published pair is actually complete for one period. Missing TB, missing GL, missing pair, and period-mismatch states stay visible without creating imports, source rows, reports, journals, credentials, or automatic fetches. Owner-approved Armosphera intake-created profiles now receive their own no-row private receipt, so the Armosphera daily pair row stays blocked at canonical export instead of bypassing the private receipt path.

The external first-source import review package gives the operator a filesystem-only choice matrix for the first pilot source. It shows Armenian software, 1C, UAE, and generic lanes are all TB/GL header-ready and no-posting, recommends `armenian_software` as the default first pilot, and keeps real import/reporting blocked until first-source answers, a private sample reference, guarded owner approval, and a first real TB/GL import exist.

The Armosphera TB/GL file discovery tool scans the local OneDrive Armosphera Accounting folder as metadata only. The current discovery found 134 Armosphera accounting-file candidates and records checksums for the best non-canonical candidates, including `Balans ARMOSPHERA 2024.xlsx` as a management-balance workbook and `2024 tarekan/DepositStatement.csv` as a bank-statement candidate. It explicitly reports zero probable canonical trial-balance exports and zero probable canonical general-ledger exports, so the next safe action remains exporting a true TB/GL package from the source accounting software before importing rows or publishing statements.

The Armosphera TB/GL header review goes one step deeper without retaining private data. It reviews selected plausible CSV/XLSX files and temporary-converts selected legacy XLS candidates in a disposable directory, stores only shape/count/matched-field metadata, and deletes converted files immediately. The current review checked 31 files, including 4 successful legacy conversions, and found zero trial-balance or general-ledger headers ready even for the Odoo parser wizard. That confirms the current local files cannot be promoted to source-of-record TB/GL or freshness/reporting readiness.

The Armosphera TB/GL import decision packet turns that discovery into an operator decision: the management-balance workbook is reference-only, the bank statement belongs to the bank-statement lane, and neither can clear external-finance freshness or become a general ledger/trial balance import. The required next export contract is a canonical trial balance CSV plus a canonical general ledger CSV, followed by header preflight, bounded sample preflight, guarded manual import, mapping/classification review, and read-only confirmation.

The Armosphera canonical export request packet is the current handoff to the source accounting system. It emits `armosphera_llc_trial_balance_YYYY-MM-DD.csv` and `armosphera_llc_general_ledger_YYYY-MM-DD.csv` filename patterns plus blank Armenian-header CSV templates matching the Odoo parser aliases, and now records the approved private evidence location `private/armosphera-llc-tb-gl/` plus the exact no-row private preflight command template using `$PRIVATE_TB_CSV`, `$PRIVATE_GL_CSV`, `$ODOO_ARMENIA_ROOT`, and the closed-period placeholders. The Armosphera pilot-period recommendation packet answers the first export-period question on Sam's behalf by selecting the latest fully closed calendar month and rendering explicit/auto-detect preflight commands with concrete period dates. These packets store only template headers, SHA-256 hashes, recommended-period metadata, and command metadata; they do not store private export rows, run preflight, import files, publish reports, clear freshness, or post journals. External Finance also mirrors this request inside Odoo as a read-only `Canonical Export Requests` record so operators can see the required source-system export contract before any private file is uploaded.

The Armosphera private export preflight receipt is the bridge after those files are produced. In public pending mode it stores no private file names, paths, hashes, rows, values, totals, or partner names and keeps the sync gate passing as `waiting_for_private_exports`. The current no-row receipt confirms the git-ignored private drop directory exists at `private/armosphera-llc-tb-gl/`, contains `0` top-level files, and is waiting for the canonical TB/GL pair before any private preflight can run. It now also displays the same private evidence location and preflight command template in Odoo so the operator has a repeatable command without uploading private files into git. When real private CSV paths are supplied outside git, or when `--auto-detect-private-pair` finds exactly one canonical trial-balance file and one canonical general-ledger file in the private drop zone, the same tool runs header analysis and bounded sample checks in memory, records only counts/status/error codes, and still cannot import rows, publish reports, clear freshness, or post journals. The CLI refuses to write private file metadata outside `private/` unless the operator explicitly overrides that guard after review. After private preflight, Odoo pair preflight, guarded draft import review, and reviewer signoff, `tools/odoo_armosphera_private_preflight_receipt_bridge.py` can prepare the allowed aggregate Armosphera receipt row from the private preflight. It defaults to not-ready and only marks the row ready when explicit review-completed, approval-phrase, review-date, Odoo-pair-ready, draft-batch-count, and safety flags are supplied; it still cannot clear gates or publish statements by itself.

External Finance also mirrors that Armosphera handoff inside Odoo as `Private Export Receipts`. The public pending receipts link the Armenian software source profile and the owner-approved Armosphera intake-created profile to in-Odoo canonical export requests and private preflight receipt paths, show `0/2` supplied files, and open the source profile, export request, file-request rows, or paired preflight wizard as handoff actions only. The read-only `Private Export Handoff Queue` rolls up each receipt, its two file-request slots, the paired TB/GL readiness row, next actions, and safety counters in one operator queue. Their read-only `Private Export File Requests` rows render the exact trial-balance and general-ledger filename patterns, header-count contracts, slot status, and next action for each receipt without storing private files. `Import Private Preflight JSON` can later load the aggregate JSON output from the private preflight tool, update only status/count/readiness fields, reset Odoo pair-preflight readiness to waiting, and drop any private file identifiers. The receipt, handoff, and file-request rows cannot store private paths, file names, hashes, rows, values, totals, or partner names, and receipt-driven paired import stays blocked until both the private export preflight and Odoo pair preflight aggregate receipt gates are ready. After a guarded receipt-driven import succeeds, the resulting draft trial-balance and general-ledger review batches link back to the receipt with one non-private pair group key so review traceability survives without copying source-file identifiers.

The recommended first-source answer lane fills that first pilot with conservative Armenian accounting software defaults: daily manual CSV exports, both trial balance and general ledger, Armenian export language, private sample-file metadata only, and chart alignment set to `needs_mapping`. The generated source-answer payload can create a single Odoo `Source Intake` packet; the guarded approval wizard can then promote that packet into a single no-posting development source profile. In the current development database, the Sam-delegated guarded approval promoted `Armosphera LLC TB/GL export (source software pending)` to a primary external no-posting profile and prepared 114 TB/GL column maps. The module upgrade path also attaches a no-row canonical export request, private export receipt, and two private file-request rows to that Armosphera profile. The source profile now shows a read-only Selected Current Dataset rollup for Armosphera LLC TB/GL with its pending receipt, private evidence location, `0/2` supplied files, and no freshness/journal clearance. That profile still has no import runs, no batches, no source rows, no published reports, no journal posting, no external-service calls, and no production-ready status until real TB/GL data is reviewed. The sync checker has separate gates for the recommended packet, validation, redacted projection, Odoo intake/profile safety state, selected current dataset rollup, and private export request-line safety state.

External Finance also includes `Run Intake Proof` and `Source Intake Proofs`. The proof action creates temporary filled source-answer packets through the real answer-import wizard, owner-approves them through the guarded approval wizard, creates temporary source profiles, prepares TB/GL column maps, deletes all temporary records, and persists only proof counters with zero source/intake/mapping/import/accounting deltas.

External Finance also includes `Run Checklist Proof` and `Checklist Proofs`. The proof action creates temporary source profiles and source-intake packets covering missing answers, owner review, ready-for-profile, and profile-created states, queries the daily checklist transitions, deletes all temporary records, and persists only proof counters with zero source/intake/import/accounting deltas.

External Finance also includes `Run Source Record Proof` and `Source Record Proofs`. This proof reads the current real primary external source profiles and daily checklist rows, records the blocker mix, proves each starter row is package-backed and operator-actionable, and persists only counters with zero source/intake/import/accounting deltas. In the current dev database, starter source lanes still wait for first-source answers, while promoted Armenian pilot profiles, including the Armosphera first-source profile, wait for real TB/GL data before freshness/reporting readiness can pass.

Use `Import Answer Template` only after an operator fills one of those JSON templates. The wizard validates required answers and creates a `Source Intake` packet in owner-review state; it does not create source profiles, import source rows, create mappings, confirm batches, publish reports, approve a source, or post journals. Owner approval requires the `Approve Source Intake` wizard, the exact phrase `I approve this external source intake`, and the safety acknowledgement.

External source profiles include editable `Column Mappings`. Use `Prepare Column Maps` on a source profile to seed aliases for generic CSV/Excel, Armenian accounting software, 1C/Russian exports, or UAE-style exports. Trial-balance and general-ledger imports now use the same built-in source-family aliases as preflight, plus editable column maps, while still accepting built-in English headers; header matching is Unicode-aware for Armenian and Cyrillic columns.

Source profiles also include `Preflight File Headers`. The wizard reads only the uploaded CSV header row, matches trial-balance or general-ledger headers against source-family aliases, clears the uploaded binary after the check, and stores only header/match metadata. It does not create source profiles, import runs, batches, import lines, mappings, journals, model calls, or accounting records.

Source profiles also include `Preflight Sample Rows`. The wizard inspects a bounded number of non-empty CSV data rows in memory, reports parser, period, amount, balance, and GL document-group issues by row number only, clears the uploaded binary after the check, and stores only counts/status metadata. It does not store or render source row values and does not create source profiles, intakes, import runs, batches, import lines, mappings, journals, model calls, or accounting records.

Source profiles configured for both trial-balance and general-ledger imports also include `Preflight TB/GL Pair`. The wizard checks both files together with the source-family aliases, bounded sample validation, and GL document grouping, then clears both uploaded binaries and stores only aggregate status/count metadata. It cannot clear the freshness gate by itself and does not create import runs, batches, import lines, reports, journals, mappings, model calls, or accounting records.

When the pair preflight is launched from a private export receipt, it records only aggregate Odoo pair-preflight status/counts back to that receipt. It copies no source rows, file names, row values, numeric totals, or partner names, and it only unlocks the receipt-driven paired import review after the private preflight receipt is already ready.

After source answers and owner approval make the daily checklist safe, source profiles in both-mode also include `Import TB/GL Pair`. The wizard imports the trial balance and general ledger together for review, creates two draft read-only batches in one transaction, and rolls back both sides if either file fails parser validation. It does not confirm batches, publish reports, clear freshness, post journals, call external services, or call AI models.

When the pair import is launched from a private export receipt, it carries that receipt as read-only context and revalidates receipt/profile match, private preflight readiness, Odoo pair-preflight readiness, and the guarded-import next action before creating draft review batches. The two draft review batches keep the same receipt link and pair group key, and the receipt exposes `Open Review Batches`. This keeps the Armosphera source-system handoff traceable without copying private paths, file names, hashes, rows, values, totals, or partner names into the receipt.

The external finance module now installs four safe starter profiles: generic CSV/Excel, Armenian accounting software, 1C, and UAE accounting software. All are configured for trial-balance plus general-ledger import and keep Odoo journal posting disabled. Their editable column maps are prepared during module upgrade/install. Development databases may also contain guarded no-posting profiles created from owner-approved source intakes, such as the Armosphera first-source profile; those profiles are not seeded by module install and still cannot post journals.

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

Generate Sam-delegated recommended answers for the full current operator evidence bundle. This fills all 79 answer keys across 8 current requests for review, but keeps the Odoo intake path no-body and no-approval:

```bash
./tools/odoo_operator_evidence_bundle_recommended.py --json-out docs/odoo-armenia-operator-evidence-bundle-recommended-latest.json --markdown-out docs/odoo-armenia-operator-evidence-bundle-recommended-latest.md
```

Validate the recommended full bundle as an `operator_supplied` preview without storing answer bodies:

```bash
./tools/odoo_operator_evidence_bundle_validate.py --payload docs/odoo-armenia-operator-evidence-bundle-recommended-latest.json --source-kind operator_supplied --json-out docs/odoo-armenia-operator-evidence-bundle-recommended-validation-latest.json --markdown-out docs/odoo-armenia-operator-evidence-bundle-recommended-validation-latest.md
```

Optionally import the recommended full bundle from `Operator Checklist > Answer Bundles > Import Bundle Preview` with `source_kind = operator_supplied`. The wizard stores only the payload hash, counts, status, missing/unknown key names, evidence counters, and safety flags in `Bundle Intake Previews`; it does not store answer bodies or the JSON payload and does not clear production, chart, tax, AI/RAG, HayHashvapah, source-profile, import, filing, or journal-posting gates.

Generate the objective-level recommended-answer synthesis after the sync, goal, objective, and cutover artifacts are current:

```bash
./tools/odoo_goal_recommended_answer_synthesis.py --sync-json docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-goal-recommended-answer-synthesis-latest.json --markdown-out docs/odoo-armenia-goal-recommended-answer-synthesis-latest.md
```

Generate the focused first-source answer packet for the next operator handoff:

```bash
./tools/odoo_first_source_answer_packet.py --json-out docs/odoo-armenia-first-source-answer-packet-latest.json --markdown-out docs/odoo-armenia-first-source-answer-packet-latest.md
```

Validate a blank or privately filled focused first-source packet without storing answer bodies:

```bash
./tools/odoo_first_source_answer_validate.py --payload docs/odoo-armenia-first-source-answer-packet-latest.json --json-out docs/odoo-armenia-first-source-answer-validation-latest.json --markdown-out docs/odoo-armenia-first-source-answer-validation-latest.md
```

Generate Sam's recommended Armenian-software first-source answers for the development pilot:

```bash
./tools/odoo_first_source_recommended_answer_packet.py --json-out docs/odoo-armenia-first-source-recommended-answer-packet-latest.json --markdown-out docs/odoo-armenia-first-source-recommended-answer-packet-latest.md
```

Validate the recommended first-source answers without storing answer bodies:

```bash
./tools/odoo_first_source_answer_validate.py --payload docs/odoo-armenia-first-source-recommended-answer-packet-latest.json --json-out docs/odoo-armenia-first-source-recommended-answer-validation-latest.json --markdown-out docs/odoo-armenia-first-source-recommended-answer-validation-latest.md
```

Project the recommended answers onto the External Finance source-answer import payload without exposing answer values in the projection:

```bash
./tools/odoo_first_source_intake_projection.py --payload docs/odoo-armenia-first-source-recommended-answer-packet-latest.json --json-out docs/odoo-armenia-first-source-recommended-intake-projection-latest.json --markdown-out docs/odoo-armenia-first-source-recommended-intake-projection-latest.md
```

Optionally import the recommended source-answer payload into Odoo as a guarded development source-intake packet:

```bash
docker compose run --rm -T -v "$PWD/docs:/workspace/docs:ro" odoo odoo shell -d odoo_armenia_dev --no-http <<'PY'
from pathlib import Path
import json

packet = json.loads(Path("/workspace/docs/odoo-armenia-first-source-recommended-answer-packet-latest.json").read_text(encoding="utf-8"))
payload = json.dumps(packet["source_answer_import_payload"], ensure_ascii=False)
template = env.ref("l10n_am_external_finance.source_answer_template_armenian_software")
Intake = env["l10n_am.external.source.intake"]
Intake.search([
    ("software_name", "=", "Armosphera LLC TB/GL export (source software pending)"),
    ("source_family", "=", "armenian_software"),
    ("import_mode", "=", "both"),
]).unlink()
wizard = env["l10n_am.external.source.answer.import.wizard"].create({
    "template_id": template.id,
    "answer_template_json": payload,
})
action = wizard.action_create_source_intake()
intake = Intake.browse(action["res_id"])
env.cr.commit()
print("intake_id=%s approval_status=%s readiness=%s missing=%s profile_id=%s" % (
    intake.id,
    intake.approval_status,
    intake.readiness_status,
    intake.missing_answer_count,
    intake.profile_id.id if intake.profile_id else 0,
))
PY
```

After import, the owner-approval wizard can promote that intake only when the exact phrase `I approve this external source intake` and the safety acknowledgement are supplied. The resulting profile remains a no-posting development source profile; it does not prepare mappings, import files, publish reports, or post journals.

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

Generate Sam-delegated recommended AI copilot path answers. These choose Community Armenian RAG as the planning default until lawful Odoo Enterprise/Odoo Online AI access is confirmed, while provider activation remains blocked:

```bash
./tools/odoo_ai_copilot_path_recommended_answer_packet.py --json-out docs/odoo-armenia-ai-copilot-path-recommended-answer-packet-latest.json --markdown-out docs/odoo-armenia-ai-copilot-path-recommended-answer-packet-latest.md
```

Validate the recommended AI copilot path answers without activating providers, storing credentials, crawling, indexing, or calling models:

```bash
./tools/odoo_ai_copilot_path_answer_validate.py --payload docs/odoo-armenia-ai-copilot-path-recommended-answer-packet-latest.json --json-out docs/odoo-armenia-ai-copilot-path-recommended-answer-validation-latest.json --markdown-out docs/odoo-armenia-ai-copilot-path-recommended-answer-validation-latest.md
```

Generate the focused RAG source-policy packet for owner/legal review of accountant.am, arlis.am, datalex.am, and petekamutner.am:

```bash
./tools/odoo_rag_source_policy_answer_packet.py --json-out docs/odoo-armenia-rag-source-policy-answer-packet-latest.json --markdown-out docs/odoo-armenia-rag-source-policy-answer-packet-latest.md
```

Generate the no-crawl RAG source approval review package for the four Armenian legal/tax source domains:

```bash
./tools/odoo_rag_source_approval_review_package.py --json-out docs/odoo-armenia-rag-source-approval-review-package-latest.json --markdown-out docs/odoo-armenia-rag-source-approval-review-package-latest.md
```

Generate the focused legal/robots review request for the four RAG source domains. This reads only local generated metadata and does not fetch, crawl, index, store source content, or call models:

```bash
./tools/odoo_rag_source_legal_review_request_packet.py --json-out docs/odoo-armenia-rag-source-legal-review-request-latest.json --markdown-out docs/odoo-armenia-rag-source-legal-review-request-latest.md
```

Generate the live metadata-only RAG source discovery catalog for the same four domains. This fetches only each seeded homepage, safe homepage URL variants, and `/robots.txt`, stores bounded metadata, and keeps crawling, indexing, source-text storage, model calls, and Odoo mutations disabled:

```bash
./tools/odoo_rag_source_discovery_catalog.py --json-out docs/odoo-armenia-rag-source-discovery-catalog-latest.json --markdown-out docs/odoo-armenia-rag-source-discovery-catalog-latest.md
```

Validate a blank or privately filled RAG source-policy packet without storing answer bodies, crawling, indexing, or calling models:

```bash
./tools/odoo_rag_source_policy_answer_validate.py --payload docs/odoo-armenia-rag-source-policy-answer-packet-latest.json --json-out docs/odoo-armenia-rag-source-policy-answer-validation-latest.json --markdown-out docs/odoo-armenia-rag-source-policy-answer-validation-latest.md
```

Generate Sam-delegated recommended RAG source-policy answers. These keep all four source domains at metadata-only review and leave crawl/index/model calls blocked:

```bash
./tools/odoo_rag_source_policy_recommended_answer_packet.py --json-out docs/odoo-armenia-rag-source-policy-recommended-answer-packet-latest.json --markdown-out docs/odoo-armenia-rag-source-policy-recommended-answer-packet-latest.md
```

Validate the recommended RAG source-policy answers without approving sources, crawling, indexing, storing source content, or calling models:

```bash
./tools/odoo_rag_source_policy_answer_validate.py --payload docs/odoo-armenia-rag-source-policy-recommended-answer-packet-latest.json --json-out docs/odoo-armenia-rag-source-policy-recommended-answer-validation-latest.json --markdown-out docs/odoo-armenia-rag-source-policy-recommended-answer-validation-latest.md
```

Generate the focused Armenian chart approval packet for accountant/CPA source review:

```bash
./tools/odoo_chart_approval_answer_packet.py --json-out docs/odoo-armenia-chart-approval-answer-packet-latest.json --markdown-out docs/odoo-armenia-chart-approval-answer-packet-latest.md
```

Generate the current chart replacement review package for accountant/CPA review of the draft numbered chart:

```bash
./tools/odoo_chart_replacement_review_package.py --json-out docs/odoo-armenia-chart-replacement-review-package-latest.json --markdown-out docs/odoo-armenia-chart-replacement-review-package-latest.md
```

Generate the public A1 chart parity packet. This reads public GitHub source transiently and stores only hashes, counts, and bounded code examples:

```bash
./tools/odoo_chart_a1_public_parity.py --json-out docs/odoo-armenia-chart-a1-public-parity-latest.json --markdown-out docs/odoo-armenia-chart-a1-public-parity-latest.md
```

Validate a blank or privately filled chart approval packet without storing answer bodies or applying the chart:

```bash
./tools/odoo_chart_approval_answer_validate.py --payload docs/odoo-armenia-chart-approval-answer-packet-latest.json --json-out docs/odoo-armenia-chart-approval-answer-validation-latest.json --markdown-out docs/odoo-armenia-chart-approval-answer-validation-latest.md
```

Generate Sam-delegated recommended chart review answers. These preserve the numbered Armenia chart as the development default, but keep source apply, account creation, tax creation, journal posting, and production use blocked pending licensed accountant/CPA approval:

```bash
./tools/odoo_chart_approval_recommended_answer_packet.py --json-out docs/odoo-armenia-chart-approval-recommended-answer-packet-latest.json --markdown-out docs/odoo-armenia-chart-approval-recommended-answer-packet-latest.md
```

Validate the recommended chart answers without applying chart source rows or clearing accountant gates:

```bash
./tools/odoo_chart_approval_answer_validate.py --payload docs/odoo-armenia-chart-approval-recommended-answer-packet-latest.json --json-out docs/odoo-armenia-chart-approval-recommended-answer-validation-latest.json --markdown-out docs/odoo-armenia-chart-approval-recommended-answer-validation-latest.md
```

Generate the focused tax/e-invoice CPA/SRC review packet:

```bash
./tools/odoo_tax_einvoice_answer_packet.py --json-out docs/odoo-armenia-tax-einvoice-answer-packet-latest.json --markdown-out docs/odoo-armenia-tax-einvoice-answer-packet-latest.md
```

Validate a blank or privately filled tax/e-invoice packet without storing answer bodies or clearing approval gates:

```bash
./tools/odoo_tax_einvoice_answer_validate.py --payload docs/odoo-armenia-tax-einvoice-answer-packet-latest.json --json-out docs/odoo-armenia-tax-einvoice-answer-validation-latest.json --markdown-out docs/odoo-armenia-tax-einvoice-answer-validation-latest.md
```

Generate Sam-delegated recommended tax/e-invoice review answers. These record ARLIS/SRC/HayHashvapah review references, but keep all tax mappings unapproved, account reports unimplemented, Tax Service filing disabled, and e-invoice signing/submission blocked:

```bash
./tools/odoo_tax_einvoice_recommended_answer_packet.py --json-out docs/odoo-armenia-tax-einvoice-recommended-answer-packet-latest.json --markdown-out docs/odoo-armenia-tax-einvoice-recommended-answer-packet-latest.md
```

Validate the recommended tax/e-invoice answers without approving tax mappings, filing returns, signing invoices, submitting e-invoices, or clearing CPA/SRC gates:

```bash
./tools/odoo_tax_einvoice_answer_validate.py --payload docs/odoo-armenia-tax-einvoice-recommended-answer-packet-latest.json --json-out docs/odoo-armenia-tax-einvoice-recommended-answer-validation-latest.json --markdown-out docs/odoo-armenia-tax-einvoice-recommended-answer-validation-latest.md
```

Generate the no-filing tax/e-invoice review package for CPA/SRC handoff:

```bash
./tools/odoo_tax_einvoice_review_package.py --json-out docs/odoo-armenia-tax-einvoice-review-package-latest.json --markdown-out docs/odoo-armenia-tax-einvoice-review-package-latest.md
```

Generate the metadata-only public A1 tax/e-invoice parity packet:

```bash
./tools/odoo_tax_einvoice_a1_public_parity.py --json-out docs/odoo-armenia-tax-einvoice-a1-public-parity-latest.json --markdown-out docs/odoo-armenia-tax-einvoice-a1-public-parity-latest.md
```

Generate the metadata-only Tax Service endpoint discovery catalog for portal, user-guide, WSDL, and root-domain review:

```bash
./tools/odoo_taxservice_endpoint_discovery_catalog.py --json-out docs/odoo-armenia-taxservice-endpoint-discovery-catalog-latest.json --markdown-out docs/odoo-armenia-taxservice-endpoint-discovery-catalog-latest.md
```

Generate the no-call HayHashvapah MCP / private API adapter / taxservice.am connector catalog:

```bash
./tools/odoo_hayhashvapah_mcp_connector_catalog.py --json-out docs/odoo-armenia-hayhashvapah-mcp-connector-catalog-latest.json --markdown-out docs/odoo-armenia-hayhashvapah-mcp-connector-catalog-latest.md
```

Generate the HayHashvapah MCP/API adapter contract review request. This reads only generated local metadata and does not start MCP, call private APIs, call `taxservice.am`, read/store credentials, or mutate Odoo records:

```bash
./tools/odoo_hayhashvapah_contract_review_request_packet.py --json-out docs/odoo-armenia-hayhashvapah-contract-review-request-latest.json --markdown-out docs/odoo-armenia-hayhashvapah-contract-review-request-latest.md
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

Generate Sam-delegated recommended answer-body storage policy answers. This keeps Odoo metadata-only and does not approve private encrypted storage:

```bash
./tools/odoo_answer_body_storage_policy_recommended_answer_packet.py --json-out docs/odoo-armenia-answer-body-storage-policy-recommended-answer-packet-latest.json --markdown-out docs/odoo-armenia-answer-body-storage-policy-recommended-answer-packet-latest.md
```

Validate the recommended metadata-only answer-body storage policy packet:

```bash
./tools/odoo_answer_body_storage_policy_answer_validate.py --payload docs/odoo-armenia-answer-body-storage-policy-recommended-answer-packet-latest.json --json-out docs/odoo-armenia-answer-body-storage-policy-recommended-answer-validation-latest.json --markdown-out docs/odoo-armenia-answer-body-storage-policy-recommended-answer-validation-latest.md
```

Check that all focused owner-answer packets cover the current seven repo-level owner decisions and 73 answer keys:

```bash
./tools/odoo_focused_owner_answer_packet_coverage.py --json-out docs/odoo-armenia-focused-owner-answer-packet-coverage-latest.json --markdown-out docs/odoo-armenia-focused-owner-answer-packet-coverage-latest.md
```

Generate the redacted first-source-to-bundle bridge metadata:

```bash
./tools/odoo_first_source_bundle_bridge.py --payload docs/odoo-armenia-first-source-answer-packet-latest.json --json-out docs/odoo-armenia-first-source-bundle-bridge-latest.json --markdown-out docs/odoo-armenia-first-source-bundle-bridge-latest.md
```

Generate the redacted recommended first-source-to-bundle bridge metadata. This uses the Sam-delegated recommended first-source answers as payload, but still stores only hashes/counts/readiness flags and does not create source intakes, profiles, imports, or journals:

```bash
./tools/odoo_first_source_bundle_bridge.py --payload docs/odoo-armenia-first-source-recommended-answer-packet-latest.json --json-out docs/odoo-armenia-first-source-recommended-bundle-bridge-latest.json --markdown-out docs/odoo-armenia-first-source-recommended-bundle-bridge-latest.md
```

Project the focused first-source packet onto the External Finance source-answer import payload shape without answer values:

```bash
./tools/odoo_first_source_intake_projection.py --payload docs/odoo-armenia-first-source-answer-packet-latest.json --json-out docs/odoo-armenia-first-source-intake-projection-latest.json --markdown-out docs/odoo-armenia-first-source-intake-projection-latest.md
```

Refresh the no-write external first-source import review package for choosing the first pilot source family:

```bash
./tools/odoo_external_first_source_import_review_package.py --json-out docs/odoo-armenia-external-first-source-import-review-package-latest.json --markdown-out docs/odoo-armenia-external-first-source-import-review-package-latest.md
```

Refresh local Armosphera LLC TB/GL file discovery metadata before trying to promote a real first-source export:

```bash
./tools/odoo_armosphera_tb_gl_file_discovery.py --json-out docs/odoo-armenia-armosphera-tb-gl-file-discovery-latest.json --markdown-out docs/odoo-armenia-armosphera-tb-gl-file-discovery-latest.md
```

Refresh the shape-only Armosphera LLC TB/GL header review. Use the bundled Codex Python runtime when available so XLSX headers can be inspected and legacy XLS files can be temporarily converted:

```bash
/Users/samvelstepanyan/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 tools/odoo_armosphera_tb_gl_header_review_packet.py --json-out docs/odoo-armenia-armosphera-tb-gl-header-review-latest.json --markdown-out docs/odoo-armenia-armosphera-tb-gl-header-review-latest.md
```

Refresh the Armosphera TB/GL import decision packet after local discovery changes:

```bash
./tools/odoo_armosphera_tb_gl_import_decision_packet.py --json-out docs/odoo-armenia-armosphera-tb-gl-import-decision-packet-latest.json --markdown-out docs/odoo-armenia-armosphera-tb-gl-import-decision-packet-latest.md
```

Refresh the Armosphera canonical export request and blank CSV header templates for the source accounting system:

```bash
./tools/odoo_armosphera_canonical_export_request_packet.py --json-out docs/odoo-armenia-armosphera-canonical-export-request-latest.json --markdown-out docs/odoo-armenia-armosphera-canonical-export-request-latest.md --trial-balance-csv-out docs/odoo-armenia-armosphera-canonical-trial-balance-template.csv --general-ledger-csv-out docs/odoo-armenia-armosphera-canonical-general-ledger-template.csv
```

Refresh the recommended first Armosphera pilot period and concrete private-preflight command templates:

```bash
./tools/odoo_armosphera_pilot_period_recommendation_packet.py --json-out docs/odoo-armenia-armosphera-pilot-period-recommendation-latest.json --markdown-out docs/odoo-armenia-armosphera-pilot-period-recommendation-latest.md
```

Refresh the public pending Armosphera private export preflight receipt. For real files, write outputs under `private/` or another approved private evidence location and pass both `--trial-balance-file` and `--general-ledger-file` with the matching period. If the private drop zone contains exactly one canonical TB file and one canonical GL file, use `--auto-detect-private-pair` instead of explicit paths:

```bash
./tools/odoo_armosphera_private_export_preflight.py --json-out docs/odoo-armenia-armosphera-private-export-preflight-latest.json --markdown-out docs/odoo-armenia-armosphera-private-export-preflight-latest.md
./tools/odoo_armosphera_private_export_preflight.py --auto-detect-private-pair --period-start YYYY-MM-DD --period-end YYYY-MM-DD --json-out private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.json --markdown-out private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.md
```

Prepare the aggregate Armosphera private-review receipt after private preflight, Odoo pair preflight, and guarded draft import review have all been reviewed. The public refresh below stays not-ready while no private files exist; the private command requires explicit review flags before it can mark the Armosphera receipt row ready for public sync review:

```bash
./tools/odoo_armosphera_private_preflight_receipt_bridge.py --root . --json-out docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.json --markdown-out docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.md
./tools/odoo_armosphera_private_preflight_receipt_bridge.py --preflight-json private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.json --odoo-pair-preflight-status odoo_pair_preflight_ready --draft-import-review-batch-count "$DRAFT_IMPORT_REVIEW_BATCH_COUNT" --private-review-completed --approval-phrase-matched --review-date-present --safety-flags-confirmed --json-out private/armosphera-llc-tb-gl/private-review-receipt-from-preflight-YYYY-MM-DD.json --markdown-out private/armosphera-llc-tb-gl/private-review-receipt-from-preflight-YYYY-MM-DD.md
```

Validate the aggregate Armosphera bridge output before importing the metadata-only validation preview into Odoo `Operator Checklist > Import Receipt Validation`:

```bash
./tools/odoo_private_review_receipt_validate.py --receipt-json docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.json --json-out docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.json --markdown-out docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.md
./tools/odoo_private_review_receipt_validate.py --receipt-json private/armosphera-llc-tb-gl/private-review-receipt-from-preflight-YYYY-MM-DD.json --json-out private/armosphera-llc-tb-gl/private-review-receipt-validation-from-preflight-YYYY-MM-DD.json --markdown-out private/armosphera-llc-tb-gl/private-review-receipt-validation-from-preflight-YYYY-MM-DD.md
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

Refresh the external finance reporting blueprint proving the substitute-accounting TB/GL lane can feed statement, analysis, ratio, trend, and dashboard consumers while real Armosphera source data remains blocked:

```bash
./tools/odoo_external_finance_reporting_blueprint.py --json-out docs/odoo-armenia-external-finance-reporting-blueprint-latest.json --markdown-out docs/odoo-armenia-external-finance-reporting-blueprint-latest.md
```

Refresh the goal readiness audit packet after regenerating the full sync check, so the original objective is mapped to current evidence and remaining blockers:

```bash
./tools/odoo_goal_readiness_audit_packet.py --sync-json docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-goal-readiness-audit-packet-latest.json --markdown-out docs/odoo-armenia-goal-readiness-audit-packet-latest.md
```

Refresh the objective completion-gap audit after the goal audit, so the original objective has an explicit can-complete decision and requirement-by-requirement evidence matrix:

```bash
./tools/odoo_objective_completion_gap_audit.py --sync-json docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-objective-completion-gap-audit-latest.json --markdown-out docs/odoo-armenia-objective-completion-gap-audit-latest.md
```

Refresh the production cutover rehearsal packet after the objective completion-gap audit, so the post-approval chart, tax/e-invoice, private TB/GL, and Community RAG activation sequence stays synchronized without clearing any gates:

```bash
./tools/odoo_production_cutover_rehearsal_packet.py --sync-json docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-production-cutover-rehearsal-latest.json --markdown-out docs/odoo-armenia-production-cutover-rehearsal-latest.md
```

Refresh the remaining-blocker resolution packet after the goal audit packet, so accountant/CPA/private-data evidence requests stay tied to the live sync blockers:

```bash
./tools/odoo_remaining_blocker_resolution_packet.py --sync-json docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-remaining-blocker-resolution-packet-latest.json --markdown-out docs/odoo-armenia-remaining-blocker-resolution-packet-latest.md
```

Refresh the blank remaining-blocker evidence intake template after the resolution packet, so regulated approval and private TB/GL handoff slots stay synchronized without storing evidence bodies:

```bash
./tools/odoo_remaining_blocker_evidence_intake_template.py --packet-json docs/odoo-armenia-remaining-blocker-resolution-packet-latest.json --json-out docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.json --markdown-out docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.md
```

Validate the remaining-blocker evidence intake template after it is generated or privately filled. The validator emits only counts, hashes, missing slot keys, approval-phrase status, and no-write safety flags:

```bash
./tools/odoo_remaining_blocker_evidence_intake_validate.py --intake-json docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.json --json-out docs/odoo-armenia-remaining-blocker-evidence-intake-validation-latest.json --markdown-out docs/odoo-armenia-remaining-blocker-evidence-intake-validation-latest.md
```

Refresh the remaining-blocker private review runbook after validation, so chart approval, CPA/SRC review, and private Armosphera TB/GL evidence can be routed through the right Odoo views and no-write tools:

```bash
./tools/odoo_remaining_blocker_private_review_runbook.py --packet-json docs/odoo-armenia-remaining-blocker-resolution-packet-latest.json --intake-json docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.json --validation-json docs/odoo-armenia-remaining-blocker-evidence-intake-validation-latest.json --json-out docs/odoo-armenia-remaining-blocker-private-review-runbook-latest.json --markdown-out docs/odoo-armenia-remaining-blocker-private-review-runbook-latest.md
```

Refresh the private evidence workspace manifest after the private review runbook, so the remaining accountant/CPA/private TB/GL bundles have git-ignored location templates and public metadata rules without storing private evidence:

```bash
./tools/odoo_private_evidence_workspace_manifest.py --json-out docs/odoo-armenia-private-evidence-workspace-manifest-latest.json --markdown-out docs/odoo-armenia-private-evidence-workspace-manifest-latest.md
```

Create the empty git-ignored private evidence drop-zone directories, then refresh the public bootstrap report. This does not create evidence files, read private files, import data, or clear any blocker:

```bash
./tools/odoo_private_evidence_workspace_bootstrap.py --create-directories
./tools/odoo_private_evidence_workspace_bootstrap.py --json-out docs/odoo-armenia-private-evidence-workspace-bootstrap-latest.json --markdown-out docs/odoo-armenia-private-evidence-workspace-bootstrap-latest.md
```

Refresh the private evidence placement packet after the bootstrap report, so the operator has one public checklist mapping each drop zone to required evidence slots, approval phrases, Odoo review surfaces, refresh commands, and negative controls:

```bash
./tools/odoo_private_evidence_placement_packet.py --json-out docs/odoo-armenia-private-evidence-placement-packet-latest.json --markdown-out docs/odoo-armenia-private-evidence-placement-packet-latest.md
```

Refresh the private review receipt contract after the placement packet, so future private reviews know which aggregate fields can be published and which private fields must stay out of public docs:

```bash
./tools/odoo_private_review_receipt_contract.py --json-out docs/odoo-armenia-private-review-receipt-contract-latest.json --markdown-out docs/odoo-armenia-private-review-receipt-contract-latest.md
```

Refresh the blank private review receipt template and metadata-only validator after the contract, so future aggregate receipts have a safe fillable shape and a no-echo validation path:

```bash
./tools/odoo_private_review_receipt_template.py --json-out docs/odoo-armenia-private-review-receipt-template-latest.json --markdown-out docs/odoo-armenia-private-review-receipt-template-latest.md
./tools/odoo_private_review_receipt_validate.py --json-out docs/odoo-armenia-private-review-receipt-validation-latest.json --markdown-out docs/odoo-armenia-private-review-receipt-validation-latest.md
```

Refresh the read-only upstream/custom module catalog before the sync checker after any upstream Odoo fetch:

```bash
./tools/odoo_module_catalog.py --json-out docs/odoo-armenia-module-catalog-latest.json --markdown-out docs/odoo-armenia-module-catalog-latest.md
```

Refresh the product-surface catalog that maps the upstream Community module inventory to Armenia integration areas:

```bash
./tools/odoo_product_surface_catalog.py --json-out docs/odoo-armenia-product-surface-catalog-latest.json --markdown-out docs/odoo-armenia-product-surface-catalog-latest.md
```

Refresh the GitHub product-research catalog after SamStep74/Armosphera localization products change:

```bash
./tools/odoo_github_product_research_catalog.py --json-out docs/odoo-armenia-github-product-research-catalog-latest.json --markdown-out docs/odoo-armenia-github-product-research-catalog-latest.md
```

Refresh the upstream release-channel proof before the sync checker when Odoo publishes a new release note or branch:

```bash
./tools/odoo_upstream_release_channel.py --json-out docs/odoo-armenia-upstream-release-channel-latest.json --markdown-out docs/odoo-armenia-upstream-release-channel-latest.md
```

Refresh the reference localization catalog after upstream localization changes:

```bash
./tools/odoo_reference_localization_catalog.py --json-out docs/odoo-armenia-reference-localization-catalog-latest.json --markdown-out docs/odoo-armenia-reference-localization-catalog-latest.md
```
