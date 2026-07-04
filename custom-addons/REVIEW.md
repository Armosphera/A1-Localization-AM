# Odoo Arm — Cross-Module Review (AI-First Engineering)

> Applies the `/everything-claude-code:ai-first-engineering` framework
> to the 9 modules in `custom-addons/`. Each module has its own safety
> story; this document surfaces cross-cutting invariants and any
> gaps. Owner-action items are listed at the end.

Date: 2026-07-04
Reviewer: Claude Code (ultracode + autonomous-loops + ai-first-engineering) + Codex update pass

---

## Modules in scope

| Module | Version | Purpose |
|---|---|---|
| `l10n_am` | 0.2.5 | Armenian chart of accounts + taxes + fiscal positions |
| `l10n_am_external_finance` | 0.18.1 | Source-of-record trial balance / GL import (read-only) |
| `l10n_am_ai` | 0.8.0 | Armenian copilot facade (Tweeties / Gemma 4 E2B / Aya / Odoo Online) |
| `l10n_am_bank_import` | 0.1.1 | CAMT.052 / MT940 / Armenian bank CSV import |
| `l10n_am_tax` | 0.1.1 | VAT / profit / employee withholding declarations (DRAFT) |
| `l10n_am_einvoice` | 0.1.1 | UBL 2.1 e-invoice generator (DRAFT) |
| `l10n_am_oc` | 0.15.0 | Seeded owner/operator checklist, no-body answer intake previews, current answer bundles, provenance-tagged bundle intake previews, read-only owner readiness dashboard, read-only notification rollup, read-only owner decision board with first-source, RAG source-policy, chart replacement, and tax/e-invoice evidence, and read-only evidence handoff queue |
| `l10n_am_release` | 0.1.0 | Release manifest, version-alignment, and project-health snapshots |
| `l10n_am_demo` | 0.1.0 | Local sample-fixture end-to-end demo runner |

## Module dependency graph

```
l10n_am                ← base (chart + taxes + fiscal positions)
  ↑
  ├── l10n_am_external_finance
  │     ↑
  │     ├── l10n_am_bank_import
  │     │     ↑
  │     ├── l10n_ai (no — separate)
  │     └── l10n_am_einvoice
  │
  ├── l10n_am_ai
  │
  ├── l10n_am_oc
  │
  └── l10n_am_tax

l10n_am_release depends on all core Armenia add-ons and records their
manifest/live version alignment, source/test counts, and non-mutation deltas.

l10n_am_demo depends on the functional Armenia add-ons and stores local demo-run evidence only.
```

## 5 review focus areas — per-module findings

### 1. Behavior regressions

| Module | Unit-test count | Test stability | Coverage gaps |
|---|---|---|---|
| `l10n_am` | 13 | Fixed dates; deterministic chart-load and chart-replacement checklist evidence | No live `ir.model.data` lookup regressions |
| `l10n_am_external_finance` | 49 source test methods | Fixed dates; uses real `_compute_freshness` plus cross-module integration cases and focused alias-import coverage | Same-checksum SQL idempotency remains a follow-up |
| `l10n_am_ai` | 31 | Stubbed providers, mocked Odoo Online proxy path, blocked copilot guardrail proof, read-only RAG ingestion checklist, and synthetic RAG proof (no real network/model calls) | Live Odoo Enterprise contract remains external pending lawful access |
| `l10n_am_bank_import` | 17 | Fixed sample fixtures | MT940 edge cases (reversal, multi-line) partially tested |
| `l10n_am_tax` | 9 | Hard-coded rates | Tax-tag-driven account selection not implemented |
| `l10n_am_einvoice` | 8 | Local-only XML | Armenian SRC schema overlay still requires external validation |
| `l10n_am_oc` | 26 | Seeded owner questions, answer templates, no-body intake previews, current answer bundles, provenance-tagged bundle intake previews, read-only owner readiness dashboard, read-only notification rollup, read-only owner decision board with first-source, RAG source-policy, chart replacement, and tax/e-invoice evidence, and read-only evidence handoff queue; workflow actions prove no accounting mutation | Notification emails and activities intentionally not wired |
| `l10n_am_release` | 6 | Filesystem/manifest scan with no accounting mutation | CI publishing step not wired yet |
| `l10n_am_demo` | 4 | Bundled local fixtures | Demo run is informational, not production certification |

**Integration coverage added**: `l10n_am_external_finance/tests/test_integration.py` now exercises the wiring between external finance, bank import, tax returns, e-invoicing, AI, release snapshots, and the chart-activation check. The chart-live-account test skips until this database selects the Armenian chart in company settings; the chart itself is covered separately by the rollback-only chart-load proof.

### 2. Security assumptions

The 9 modules make these explicit security claims:

| Module | Claim | Where enforced |
|---|---|---|
| `l10n_am` | (base) — no security claim of its own | n/a |
| `l10n_am_external_finance` | "do not post journals, create filings, or mutate Odoo accounting records" | `_compute_totals`, SQL views (`_auto=False`), and `state='computed'` flag |
| `l10n_am_ai` | "the copilot is read-only by default" | `_BLOCKED_MUTATIONS` list + `model_calls_allowed=False` gate |
| `l10n_am_bank_import` | "Never mutates Odoo accounting" | `_BLOCKED_MUTATIONS` + `state='reviewed'` gate |
| `l10n_am_tax` | "DRAFT — NOT FOR FILING" — never contacts SRC | `state='draft'/'computed'` + wizard state machine |
| `l10n_am_einvoice` | "do not contact SRC, do not apply PKI, do not submit" | operator-flow gating only |
| `l10n_am_oc` | "operator checklist only; do not mutate accounting or call services" | seeded data + checklist workflow tests |
| `l10n_am_release` | "snapshot only; do not mutate accounting" | account/account-tax/account-move delta fields |
| `l10n_am_demo` | "local sample run only; no production posting" | bundled fixtures plus demo-run result record |

**Verification status (cross-module integration test, see Section 4)**:
- ✅ `l10n_am` chart replacement checklist is a read-only SQL view over the latest rollback chart-load proof and chart approval packet; it proves development replacement of the Armenia chart while keeping production blocked at accountant approval, with zero account/tax/move deltas
- ✅ `l10n_am_external_finance` does not create `account.move` (verified per-batch)
- ✅ `l10n_am_bank_import` does not create `account.move` (verified by integration test below)
- ✅ `l10n_am_tax` does not create `account.move` (verified by integration test below)
- ✅ `l10n_am_einvoice` does not create extra `account.move` rows (verified by integration test below)
- ✅ `l10n_am_ai` does not create or update `account.move` (verified per-tool-call)
- ✅ `l10n_am_ai` RAG ingestion checklist is a read-only SQL view over the four requested source domains and approval packets; it shows all four blocked, safe-to-ingest `0`, and no crawl/index/model/accounting/posting/filing attempts
- ✅ `l10n_am_ai` Hugging Face model catalog verifies the seeded ATE-2 embedding and Tweeties Armenian generation fallback IDs, reads only public model-card/API metadata, and leaves every seeded backend with network and model calls disabled
- ✅ `l10n_am_ai` copilot guardrail proof blocks a temporary Armenian request before approval, confirms official source ordering, deletes the request, and creates no response/tool/accounting rows
- ✅ `l10n_am_ai` Odoo Online proxy test proves the Enterprise bridge payload keeps tool execution disabled and source scope restricted to `l10n_am_ai` using a mocked HTTP call only
- ✅ `l10n_am_oc` seeds 8 owner/action questions, renders template-backed current answer requests, exposes read-only owner readiness, notification, decision-board, and evidence-handoff rollups, surfaces first-source, chart, RAG source-policy, and tax/e-invoice scope evidence without clearing approvals, generates current blank-template answer bundles, validates filled templates and filled bundles as no-body intake previews, tags bundle-intake provenance so synthetic parser proofs do not count as operator evidence, keeps the owner-evidence gate blocked until a ready operator-supplied bundle exists, and proves checklist state/template/dashboard/notification/decision-board/evidence-handoff/bundle/bundle-preview/intake-preview actions do not mutate account, tax, or move rows
- ✅ `l10n_am_release` snapshots do not create account, tax, or move rows (verified by integration test below)
- ✅ `l10n_am_external_finance` source-intake owner approval is guarded by an exact-phrase wizard; direct writes to `owner_approved` are blocked
- ✅ `l10n_am_external_finance` source-intake proof deletes temporary intake/profile/column-map rows and leaves source/intake/mapping/import/accounting counts unchanged
- ✅ `l10n_am_external_finance` checklist proof deletes temporary source-answer/profile rows and leaves source/intake/import/accounting counts unchanged
- ✅ `l10n_am_external_finance` source-record blocker proof reads current real source profiles, persists only blocker counters, and leaves source/intake/import/accounting counts unchanged
- ✅ `l10n_am_external_finance` first-source requests expose current operator answer requests through a read-only SQL view and handoff actions without creating intake/profile/import/accounting rows
- ✅ `l10n_am_external_finance` file-header preflight wizard reads header metadata only, clears the uploaded file binary, and leaves source/intake/import/accounting counts unchanged
- ✅ `l10n_am_external_finance` file sample preflight wizard inspects bounded rows in memory, clears the uploaded file binary, stores only counts/errors, and leaves source/intake/import/mapping/accounting counts unchanged
- ✅ `l10n_am_external_finance` manual TB/GL import wizards reuse the built-in source-family alias vocabulary from preflight, so approved 1C trial-balance and Armenian general-ledger uploads work without prepared column-map rows and still create no Odoo accounting entries
- ✅ `l10n_am_external_finance` sample pipeline proof confirms external-source-only statement package values, including zero balance gap, dashboard readiness, ratios, and trends, without leaving source or accounting deltas

### 3. Data integrity

| Module | Constraint | Verified |
|---|---|---|
| `l10n_am` | unique chart of accounts by (company, country) | via `account.chart.template`, rollback chart-load proof, and chart replacement checklist |
| `l10n_am_external_finance` | unique source checksum per (profile, period) | via `UNIQUE(profile_id, period_start, period_end, source_checksum)` |
| `l10n_am_external_finance` | unique column header per (profile, kind, field) | via `UNIQUE(profile_id, import_kind, normalized_field, source_header_norm)` |
| `l10n_am_bank_import` | unique profile per (company, bank, parser, currency) | via `UNIQUE(company_id, bank_partner_id, parser_kind, currency_id)` |
| `l10n_am_ai` | no constraint on backends (intentional, multi-backend) | n/a |
| `l10n_am_tax` | period_start <= period_end | wizard validation |
| `l10n_am_einvoice` | no constraint (single document per move) | intentional |
| `l10n_am_oc` | owner-action rows retain state/category/module scope, answer-request metadata, current answer-bundle metadata, no-body bundle-intake metadata with source provenance, no-body intake-preview metadata, read-only notification due counters, read-only owner decision questions, and read-only evidence handoff rows | seeded XML ids plus post-install tests |
| `l10n_am_release` | release lines roll up to one snapshot | one2many snapshot lines plus latest-snapshot checker gate |
| `l10n_am_demo` | demo run result trail stored per run | jsonb step result payload |

**Outstanding**: `l10n_am_tax.return.line.currency_id` is a `related` field but the unique-per-return-line invariant (e.g., unique signature on (return_id, sequence, code)) is **not** enforced. A bad actor could write duplicate sequences. Low-risk because sequence is auto-defaulted to 10 * index; the issue is only relevant if someone manually sets sequences.

### 4. Failure handling

| Module | Failure mode | Behavior |
|---|---|---|
| `l10n_am` | Bad chart CSV | `convert_csv_import` raises `Exception` during install |
| `l10n_am_external_finance` | Period validation | `action_recompute_validation` returns user-readable error |
| `l10n_am_ai` | Backend flag off | provider returns `AIResponse(status='blocked_by_policy')` |
| `l10n_am_bank_import` | CAMT.052 XXE | `parse_camt_052` raises `ValueError`; test asserts |
| `l10n_am_bank_import` | MT940 malformed | parser returns empty list (no exception) |
| `l10n_am_tax` | Wizard period > end | `UserError` raised before record create |
| `l10n_am_einvoice` | Move not posted | `action_generate` raises `UserError` |
| `l10n_am_oc` | Invalid state actions from `done` | start/block no-op, reopen explicitly resets state |
| `l10n_am_release` | Missing custom module path or version drift | snapshot line is marked missing/mismatch and checker gate blocks |

**Strengths**: every failure has an explicit path.
**Gaps**: no top-level "compatibility matrix" or graceful-degradation table for the case where `hr_payroll` is missing (handled inline) or where `defusedxml` is missing (handled inline with stdlib fallback).

### 5. Rollout safety

- All 9 modules have `auto_install: false` or are user-installed only.
- DRAFT rates are clearly labeled in __manifest__.py + README.md for tax and e-invoice.
- No module ever auto-submits to SRC or contacts a third-party API.
- The provider facade in `l10n_am_ai` refuses to call any backend that has `model_calls_allowed=False` — operator must explicitly flip the flag.
- Cron entries in `l10n_am_external_finance` and `l10n_am_bank_import` only invalidate cache / parse files; they do not post.

---

## 4. Cross-module integration test

The integration suite lives in `l10n_am_external_finance/tests/test_integration.py` and is imported by the module's post-install tests. Latest focused run:

- command: `docker compose run --rm -T odoo odoo -d odoo_armenia_dev -u l10n_am_external_finance --test-enable --test-tags l10n_am_external_finance --stop-after-init --no-http`
- result: 49 post-tests / 89 Odoo-reported tests, 0 failures, 0 errors;
- expected skip: the live chart-account lookup skips because this database has not selected the Armenian chart in company settings.

Coverage:
- (a) `l10n_am_external_finance` sample pipeline proof creates temporary TB/GL source profiles, confirmed read-only batches, statement summaries, financial statements, analysis, ratios, trends, and dashboard-ready rows, confirms explicit statement values, then deletes temporary source rows.
- (b) `l10n_am_bank_import` parses a CAMT.052 file into a review line and proves no `account.move` or `account.move.line` mutation.
- (c) `l10n_am_tax` VAT wizard creates an audit return record and proves no `account.move` mutation.
- (d) `l10n_am_einvoice` wizard refusal/generation path proves no extra `account.move` mutation.
- (e) `l10n_am_ai` provider facade returns `blocked_by_policy` on default-flagged backends, its mocked Odoo Online proxy path sends a read-only Armenia-scoped payload only, and its copilot guardrail proof blocks a temporary Armenian request with no side effects.
- (f) `l10n_am_release` creates a transient release snapshot covering installed Armenia modules and proves no account/tax/move mutation.
- (g) `l10n_am_external_finance` daily import checklist exposes the four package-backed source-of-record profiles, blocks at first source answers in the no-intake state, and marks no row safe to import.
- (h) `l10n_am_external_finance` source-intake owner approval requires the guarded approval wizard, exact phrase, and safety acknowledgement; direct status writes are blocked.
- (i) `l10n_am_external_finance` source-intake proof creates temporary filled answer packets through the real answer-import wizard, owner-approves them through the guarded approval wizard, creates temporary source profiles, prepares TB/GL column maps, deletes them, and leaves source/intake/mapping/import/accounting counts unchanged.
- (j) `l10n_am_external_finance` daily checklist proof creates temporary source-answer/profile states, proves checklist transitions, deletes them, and leaves source/intake/import/accounting counts unchanged.
- (k) `l10n_am_external_finance` source-record blocker proof reads the four real primary external source lanes, captures the current collect-answer blocker state, and leaves source/intake/import/accounting counts unchanged.
- (l) `l10n_am_external_finance` first-source requests expose the four current operator answer requests, each package/template-backed with required answer fields and starter-header counts, and keep all handoff actions non-mutating.
- (m) `l10n_am_external_finance` file-header preflight wizard validates TB/GL uploaded CSV headers against built-in/source-family aliases, clears the uploaded file, persists only header/match metadata, and leaves source/intake/import/accounting counts unchanged.
- (n) `l10n_am_external_finance` file sample preflight wizard validates bounded TB/GL sample rows, reports row-number-only parser issues, clears the uploaded file, persists only aggregate metadata, and leaves source/intake/import/mapping/accounting counts unchanged.
- (o) `l10n_am_external_finance` manual TB/GL import wizards fail closed against the daily checklist until the source profile is safe to import, use built-in source-family aliases plus editable column maps, and focused tests cover blocked starter imports, approved-intake import, 1C default-alias trial balance import, and Armenian default-alias general-ledger import without accounting mutations.

Focused import-guard run: `docker compose exec -T odoo odoo -d odoo_armenia_dev -u l10n_am_external_finance --stop-after-init --http-port=8071 --test-tags /l10n_am_external_finance:TestImportWizardGuard` passed 5 post-tests / 7 Odoo-reported tests with 0 failures and 0 errors.

Separate focused run: `l10n_am_oc` passed 26 post-tests / 28 Odoo-reported tests with seeded owner questions, template-backed current answer requests, read-only owner readiness dashboard, read-only notification rollup, read-only owner decision board with first-source/chart/RAG/tax-e-invoice evidence, read-only evidence handoff queue, current blank-template answer bundles, provenance-tagged bundle-intake previews, no-body intake previews, safety flags, and accounting non-mutation coverage.

Owner-decision packet: `tools/odoo_owner_decision_packet.py` reads the latest sync-check JSON and renders the six current owner/accountant/legal decisions into `docs/odoo-armenia-owner-decision-packet-latest.{json,md}`. It is read-only and keeps all six decisions blocked until the relevant owner evidence exists.

Owner-answer template: `tools/odoo_owner_answer_template.py` renders the companion blank fillable payload into `docs/odoo-armenia-owner-answer-template-latest.{json,md}`. The sync checker verifies it mirrors the current six decisions and 60 answer keys while keeping 0 filled answers and no stored answer bodies.

Operator evidence bundle template: `tools/odoo_operator_evidence_bundle_template.py` renders the full import-compatible blank bundle into `docs/odoo-armenia-operator-evidence-bundle-template-latest.{json,md}`. The sync checker verifies it mirrors the current 8 owner-action requests and 79 answer keys, keeps `source_kind=operator_supplied`, and stores 0 filled answers.

Operator evidence bundle validation: `tools/odoo_operator_evidence_bundle_validate.py` validates a blank or privately filled bundle without writing answer bodies. The latest dry run against the blank template is intentionally `missing_answers` with 8 matched items, 79 missing answer keys, 0 evidence rows, and `operator_evidence_ready=false`; the sync checker verifies the metadata-only artifact stays aligned and safe. The same validator now reports the first external-source bridge against `l10n_am_external_finance` source-intake questions: 0/20 operator keys answered, 0/13 source-intake keys answered, 13 direct-overlap keys, and no detailed source-intake keys absent from the operator template.

First-source answer packet: `tools/odoo_first_source_answer_packet.py` renders the focused blank first-source operator question packet into `docs/odoo-armenia-first-source-answer-packet-latest.{json,md}`. The sync checker verifies it has 20 blank answer keys, 13 required source-intake keys, 13 direct-overlap keys, 0 missing source-intake keys, and 0 filled answers.

First-source answer validation: `tools/odoo_first_source_answer_validate.py` validates the focused first-source packet without writing answer bodies. The latest blank-packet dry run is intentionally `missing_answers` with 0/20 packet keys answered, 0/13 source-intake keys answered, no evidence, no approval phrase, and no source-intake/profile/import/accounting side effects.

AI copilot path answer packet: `tools/odoo_ai_copilot_path_answer_packet.py` renders the focused blank owner/provider AI copilot path packet into `docs/odoo-armenia-ai-copilot-path-answer-packet-latest.{json,md}`. The sync checker verifies it has 8 blank path-decision keys, includes live provider-policy, copilot-request, guardrail, and fallback model evidence, keeps 0 filled answers, and stores no answer bodies.

AI copilot path answer validation: `tools/odoo_ai_copilot_path_answer_validate.py` validates the focused AI copilot path packet without writing answer bodies. The latest blank-packet dry run is intentionally `missing_answers` with 0/8 packet keys answered, 0/6 Enterprise bridge keys answered, 0/5 Community RAG keys answered, 0/2 fallback models, no evidence, no owner/provider readiness, no Enterprise readiness, no Community readiness, no activation readiness, no production readiness, and no credential/model/network/crawl/index side effects.

RAG source-policy answer packet: `tools/odoo_rag_source_policy_answer_packet.py` renders the focused blank owner/legal RAG source-policy packet into `docs/odoo-armenia-rag-source-policy-answer-packet-latest.{json,md}`. The sync checker verifies it has 10 blank source-policy keys, includes the live RAG decision-board evidence summary for accountant.am, arlis.am, datalex.am, and petekamutner.am, keeps 0 filled answers, and stores no answer bodies.

RAG source-policy answer validation: `tools/odoo_rag_source_policy_answer_validate.py` validates the focused RAG source-policy packet without writing answer bodies. The latest blank-packet dry run is intentionally `missing_answers` with 0/10 packet keys answered, 0/5 source-approval keys answered, 0/8 RAG-policy keys answered, 0/4 named-source approvals, 0/4 policy statuses, no evidence, no owner/legal readiness, no activation readiness, no production readiness, and no crawl/index/model/source-write/content-storage side effects.

Chart approval answer packet: `tools/odoo_chart_approval_answer_packet.py` renders the focused blank accountant/CPA chart approval packet into `docs/odoo-armenia-chart-approval-answer-packet-latest.{json,md}`. The sync checker verifies it has 7 blank chart review keys, includes the live chart replacement evidence summary, keeps 0 filled answers, and stores no answer bodies.

Chart approval answer validation: `tools/odoo_chart_approval_answer_validate.py` validates the focused chart approval packet without writing answer bodies. The latest blank-packet dry run is intentionally `missing_answers` with 0/7 packet keys answered, 0/7 chart-review keys answered, 0/5 source-reference keys answered, no evidence, no accountant readiness, no production readiness, and no chart/account/tax/accounting side effects.

Tax/e-invoice answer packet: `tools/odoo_tax_einvoice_answer_packet.py` renders the focused blank CPA/SRC review packet into `docs/odoo-armenia-tax-einvoice-answer-packet-latest.{json,md}`. The sync checker verifies it has 9 blank tax/e-invoice review keys, includes the live tax/e-invoice decision-board evidence summary, keeps 0 filled answers, and stores no answer bodies.

Tax/e-invoice answer validation: `tools/odoo_tax_einvoice_answer_validate.py` validates the focused tax/e-invoice packet without writing answer bodies. The latest blank-packet dry run is intentionally `missing_answers` with 0/9 packet keys answered, 0/7 tax-mapping review keys answered, 0/5 SRC review keys answered, no evidence, no CPA/SRC readiness, no production readiness, and no tax/e-invoice/accounting side effects.

Answer-body storage policy answer packet: `tools/odoo_answer_body_storage_policy_answer_packet.py` renders the focused blank owner storage-policy packet into `docs/odoo-armenia-answer-body-storage-policy-answer-packet-latest.{json,md}`. The sync checker verifies it has 6 blank storage-policy keys, includes live no-body operator intake/dashboard/handoff evidence, keeps 0 filled answers, and stores no answer bodies.

Answer-body storage policy answer validation: `tools/odoo_answer_body_storage_policy_answer_validate.py` validates the focused storage-policy packet without writing answer bodies. The latest blank-packet dry run is intentionally `missing_answers` with 0/6 packet keys answered, 0/6 storage-policy keys answered, 0/6 private-storage keys answered, no evidence, no storage-policy readiness, no private-storage readiness, no operator-evidence readiness, no production readiness, and no attachment/private-storage/access-policy side effects.

Focused owner answer packet coverage: `tools/odoo_focused_owner_answer_packet_coverage.py` proves the six focused blank answer packets cover the current Owner Decision Packet without reading or storing answer values. The latest coverage artifact reports 6/6 owner decisions covered, 60/60 owner-decision answer keys matched, 0 missing decisions, 0 missing keys, 0 extra keys, no packet/validation side-effect flags, no operator-bundle readiness, and no production readiness.

First-source bundle bridge: `tools/odoo_first_source_bundle_bridge.py` proves the focused first-source packet maps to the full operator evidence bundle item without writing answer values. The latest bridge matches 20/20 focused keys to the external-finance bundle item, has 0 missing or extra bundle keys, keeps the blank packet not ready for bundle preview, and stores only redacted metadata.

First-source intake projection: `tools/odoo_first_source_intake_projection.py` proves the focused packet can project onto the External Finance source-answer import payload shape without writing answer values. The latest projection covers schema `odoo_armenia_external_source_intake_answers.v1`, 13 target fields, and 4 candidate templates with 13 required questions each; it keeps selected payload readiness and source-intake creation readiness false until private operator answers exist.

External file header preflight: `tools/odoo_external_file_preflight.py` proves the starter trial-balance and general-ledger headers generated for Armenian accounting software, 1C, UAE software, and generic CSV/Excel remain compatible with the import wizard alias contract. The latest preflight covers 4 packages, 8 starter header cases, 2 negative controls, and is metadata-only: no source rows, import runs, batches, import lines, source profiles, external calls, AI calls, or journals are created.

In-Odoo external file header preflight: source profiles now expose `Preflight File Headers`, backed by `l10n_am.external.file.header.preflight.wizard`. The wizard reads only the uploaded file's header row, validates trial-balance or general-ledger compatibility, clears the binary upload after analysis, and persists only header/match metadata on the transient record. The focused Odoo run covered ready trial-balance headers, missing-required general-ledger headers, and Armenian general-ledger headers with 3 post-tests and 0 failures/errors.

In-Odoo external file sample preflight: source profiles now expose `Preflight Sample Rows`, backed by `l10n_am.external.file.sample.preflight.wizard`. The wizard inspects a bounded number of non-empty CSV data rows in memory, reports parser/period/amount/balance/GL-document issues by row number only, clears the binary upload after analysis, and persists only aggregate counts, warnings, errors, and safety metadata. The focused Odoo run covered ready trial-balance rows, blocked invalid general-ledger rows, and Armenian general-ledger rows with 3 post-tests and 0 failures/errors.

---

## Owner action items (post-review)

1. **CPA chart signoff** — `l10n_am` chart is DRAFT; CPA review required before production.
2. **SRC e-invoice spec verification** — `l10n_am_einvoice` is DRAFT; SRC spec validation required before any operator submits generated XML.
3. **CPA tax-rate verification** — `l10n_am_tax` rates are DRAFT; verify 20% VAT, 18% profit, 21.4% employee against the current Armenian Tax Code.
4. **Tag-driven account selection** — `l10n_am_tax` currently uses account-type heuristics; Phase 5 follow-up is to bind lines to `account.account.tag` records.
5. **OCA submission prep** — when ready, the project should be packaged for OCA `l10n-armenia` repository, with per-module CONTRIBUTING.md + LICENSE + README.

---

## How to read this document

This is a **static review**, not a self-test. To verify each claim, run the per-module test suite and inspect the integration test. The latest release snapshot records 163 custom-module test methods, 189 source files, 19271 Python LOC, and all nine Armenia modules version-aligned as of 2026-07-04. Owner-action items at the end need human attention before any production rollout.
