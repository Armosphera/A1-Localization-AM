# Changelog

All notable changes to the Odoo Arm project are recorded here. The
format is based on [Keep a Changelog](https://keepachangelog.com/) and
this project adheres to [Semantic Versioning](https://semver.org/).

The per-module manifest versions track the Odoo-internal storage
version (e.g. `19.0.0.2.3` = major Odoo 19, module 0, minor 0, patch 0,
extra 2.3 for the in-developer iteration counter). The public-facing
semver is the minor component (the second digit).

## [Unreleased]

## [0.3.0] — 2026-07-09

**Bundled release for Tracks 1–6 of the A1 Suite by Odoo v2 plan.** Promotes the previously-`[Unreleased]` block (Phase 0 docs) plus Track 1 (brand + translation), Track 2 (contract + ARLIS COA), Track 3 (legacy ERP read-only MCP), Track 4 (Armenian legal RAG MCP), Track 5 (operator/admin docs + Phase H CI), and Track 6 (intra-module view/table init-order patch + chart-load-proof multi-company sudo fix). Track origins on `feature/a1-suite-v2` (`290904e..bcbf2f04`), merged to `main` with `--no-ff` at `3179db64`, Track-6 follow-up at `0ad5ef7e`; annotated tag `v0.3.0` points at `0ad5ef7e`. Operators cutting a real release should still run `tools/release.sh --tag --version v0.3.0` after the bundle lands to capture the `l10n_am.release` snapshot record in Odoo.

### Added — Track 1 (A1 Suite brand + Armenian translation)
- **`custom-addons/a1_suite_brand/`** — co-brand layer for the A1 Suite by Odoo umbrella. `res.company` adds `a1_logo`, `a1_brand_color_primary`/`a1_brand_color_accent`, and `a1_document_footer_text`. Inherits `web.login_layout` to render the A1 mark above the login form with the `by Odoo` caption. Inherits `base.view_company_form` to expose the brand fields on Settings → Companies. Registers `web_debranding.icon_url` system parameter pointing at the bundled favicon. SCSS `a1_brand.scss` exposes per-company color tokens to `web.assets_backend`. 9 tests covering the 6 acceptance criteria from the v2 plan Phase 1.
- **`custom-addons/l10n_am_i18n/`** — Armenian locale registration. Registers the `hy_AM` locale (Eastern Armenian, BCP 47) via `res.lang.csv`. Defaults: `DD.MM.YYYY` date format, `.` decimal point, `,` thousands separator, LTR direction. 4 tests covering locale registration + format defaults.
- **`tools/i18n/pull_weblate.sh`** — Odoo + OCA Weblate pull. Reads the module list from `custom-addons/*/__manifest__.py`, curls `https://www.translations.odoo.com/odoo/<version>/<module>/hy.po` (or the OCA equivalent), saves to `vendor/translations/<kind>/<version>/`. Logs `[skip]` on missing modules and exits 0 — pull is informational, not a gating step.
- Renamed `custom-addons/l10n_am/i18n/am.po` → `hy.po` per audit M-A1-1 (the Odoo Weblate convention is the BCP-47 code). Header refreshed to track the rename.

### Added — Track 2 (Contract + ARLIS COA)
- **`custom-addons/l10n_am_external_finance_contract/`** — codifies the existing import-only invariant as a runtime-enforced contract. `res.company.a1_accounting_mode` (Selection [`import_only`, `dual`], default `import_only`) with change tracking (`changed_by`/`change_date`). Overrides `account.move` and `account.journal` writes; trusted-caller detection is restricted to the `odoo.addons.l10n_am_external_finance` module family via `sys._getframe().f_globals` chain walk. `account.journal` additionally trusts the `l10n_am` chart-template installer (roll-back proofs and chart-replacement tests are admin-only audit actions). Seed journal allowlist: `MISC`, `EXFIN-IMPORT`. `a1.accounting.audit.log` transient row on every blocked write. Group/privilege wiring adapted to Odoo 19 (`ir.module.category` → `res.groups.privilege` → `res.groups`). 8 contract tests, all green.
- **`custom-addons/l10n_am_arlis_coa_reference/`** — ARLIS N 39-Ն reference + mapping layer that **coexists with** `l10n_am` and does **NOT** replace it. `a1.coa.source` (act metadata + document SHA-256). `a1.coa.version` (versioned snapshots, `is_active`). `a1.coa.account` (curated 9-class + 39 first-order accounts, 4–5 per class, `hy`/`ru`/`en` names extracted from the real ARLIS HTML at <https://www.arlis.am/hy/acts/222875>). SHA-256 of the fetched HTML body is stored on the source record and verified on every upgrade.

### Added — Track 3 (legacy ERP read-only MCP)
- **`mcp/a1-legacy-erp-mcp/`** — TypeScript MCP server providing read-only discovery tools for SPAYKACRM legacy ERP (Phase 6 of the v2 plan). 6 adapters in priority order: `mock` (working) + `api` / `database` / `export` / `form` / `browser` stubs. Browser adapter refuses unless the operator-approval flag is set. 17 MCP tools: `health_check`, `login_check`, `discover_current_screen`, `get_record_by_fragment`, `search_partner` / `get_partner`, `search_product` / `get_product`, `get_stock_balance`, `get_sales_orders` / `get_shipments` / `get_invoices_readonly`, `export_table` / `delta_since` / `map_preview`, and `odoo.stage_records` / `preview_batch` / `apply_batch` (stubs). Transports: stdio (default) and Streamable HTTP (loopback only — refuses to bind `0.0.0.0` at config + transport level). Append-only JSONL audit log at `A1_AUDIT_LOG_PATH`. `LEGACY_ERP_PASSWORD` is required at startup, never logged, and redacted from any audit payload.
- **Destructive-tool guard** — no `delete` / `drop` / `truncate` / `post_journal` / `create_invoice` tools. `tests/test-destructive-absent.ts` asserts the absence by grepping the tool registry.

### Added — Track 4 (Armenian legal RAG MCP)
- **`mcp/a1-legal-rag-mcp/`** — TypeScript MCP server that indexes 8 fixture documents from 6 Armenian legal sources (ARLIS, SRC tax, SRC customs, Ministry of Economy, Export Promotion Agency, National Single Window), enforces per-answer citation validation, and refuses to answer without evidence. 8 MCP tools: `search`, `answer`, `get_act`, `compare_versions`, `check_export_requirements`, `list_sources`, `refresh_source`, `validate_citations`. 11 test files (44 tests, all green). `scripts/run-tests.mjs` runs each test file individually because the zsh + npm-script shell does not expand `*.test.ts` globs.
- **Behavioral contract** — `legal.answer` refuses with `refused: no evidence` when no chunk matches the question (no citations in the refusal markdown). Refuses with `refused: expired act` when the only retrieved documents are `status=expired` or `status=repealed`. Drops expired/repealed docs from the citation set when other `in_force` docs match and emits a warning listing each filtered-out document. Every response renders the `NOT LEGAL ADVICE` disclaimer plus the Armenian-language equivalent.
- **`rag/schemas/`** — 5 JSON Schemas (draft-07): `legal.document`, `legal.chunk`, `legal.source`, `legal.ingestion_run`, `legal.answer_log`.
- **`rag/fixtures/`** — 8 fixture documents (one or two per source). Schema-validated before ingestion.
- **Transport hardening** — stdio + Streamable HTTP; the HTTP transport refuses to bind anything but loopback (`127.0.0.1` / `localhost` / `::1`). MockEmbeddingProvider is SHA-256 → ±1 unit vector so tests are deterministic for fixture inputs. Real embedder swap clears the threshold-tuning caveat in the test report.

### Added — Track 5 (Operator/admin docs + Phase H CI)
- **`README.md`** — rewritten (758 → 229 lines) as the A1 Suite by Odoo umbrella intro. Replaces the old per-module README with a single entry point that points operators to the right guide for their role.
- **`A1_SUITE_OPERATIONS.md`** — replaces `OPERATIONS.md` as the operator runbook. Covers installation, day-to-day operation, MCP + RAG lifecycle, observability, backup/restore, and the upgrade checklist.
- **`A1_SUITE_ADMIN_GUIDE.md`** — CFO/CEO-facing, plain-language guide to the daily and monthly workflow: how to read the dashboard, what triggers a re-import, when to call the operator.
- **`docs/legacy_erp_mcp.md`** — read-only MCP connector to SPAYKACRM. Adapter priority (mock → api → database → export → form → browser), security model, audit-log shape, and the operator-approval flag that gates the browser adapter.
- **`docs/legal_rag_mcp.md`** — citation-bounded legal answer engine. Sources, refusal semantics, disclaimer policy, audit log, and the threshold-tuning knob for the embedder.
- **`docs/armenian_coa.md`** — ARLIS N 39-Ն reference + mapping layer. Explicitly NOT authoritative; the live chart is still `l10n_am`'s 92 DRAFT accounts.
- **`docs/armsoft_import_only_finance.md`** — daily TB/GL workflow and the import-only contract. How to spot a violation, how to roll back, what the audit log records.
- **`docs/security.md`** — threat model, credential policy (Docker secrets, env var redaction, never log secrets), MCP + RAG audit logs.
- **`docs/deployment.md`** — on-prem install (Caddy reverse proxy, Docker secrets, WireGuard/Tailscale for the legacy ERP hop). Single-page reference for the operator's first install.
- **`tools/ci.sh`** — append-only **Phase H** step: after the cross-module upgrade + per-module tests + integration tests + full smoke, Phase H activates the moment the v2 pillars ship under `mcp/`. Phase H runs the MCP stdio smoke (a1-legacy-erp-mcp + a1-legal-rag-mcp, each 30-second timeout) and the RAG citation smoke (proves the engine refuses when no evidence). Phase H is gated on `[ -d mcp ]` so existing `feature/changelog` and `main` branches stay green without MCP.

### Added — Phase 0 audit & plan v2 for A1 Suite by Odoo initiative
- **`docs/a1-suite-by-odoo-plan-20260709-v2.md`** — master plan v2 that supersedes `docs/a1-suite-by-odoo-plan-20260708.md`. Reconciles existing v0.2.0 state with the new MCP + Legal RAG pillars from the 2026-07-09 chat brief. Adds D6 (MCP directory layout) and D7 (legacy ERP read-only phase 1). Total target ~29 weeks from approval to v1.0.
- **`docs/armenian-translation-audit.md`** — Phase 0 deliverable. Resolves `hy` vs `hy_AM` language code; documents Weblate-first pipeline (Odoo migrated from Transifex to Weblate Aug 2025, `translations.odoo.com` now proxies Weblate); flags the existing `i18n/am.po` filename bug; prioritizes translation by owner-facing surface.
- **`docs/oca-parity-matrix.md`** — Phase 0 deliverable. Per-row Enterprise feature → OCA candidate → decision matrix. Tier 1 revised down from v1's "~60" to "~25" realistic modules. AGPL-3 risk noted. Vendoring via `tools/oca/fetch_and_pin.sh` with exact-commit pinning.
- **`docs/mcp-discovery-spec-template.md`** — Phase 0 template. Operator fills after manual LAN probe of SPAYKACRM at `http://172.16.10.111/SPAYKACRM/main.aspx`. Covers network/auth, UI inspection, export capabilities, API surface, DB access, financial data shape, security posture. Explicitly read-only; no automation on first probe.
- **`docs/arlis-coa-extraction-spec.md`** — Phase 0 deliverable. Verified ARLIS N 39-Ն (19.03.2026, V. Hovhannisyan, in force 20.03.2026, supersedes 353-Ն/2012). Defines `a1.coa.source`, `a1.coa.version`, `a1.coa.account`, `a1.coa.mapping` models for a NEW `l10n_am_arlis_coa_reference` module that coexists with — does NOT replace — the existing `l10n_am` 92-account chart.

### Changed
- **Master plan moved from v1 (2026-07-08) to v2 (2026-07-09).** v1 plan still in `docs/a1-suite-by-odoo-plan-20260708.md` for reference; v2 is the working plan.

### Security
- **Confirmed: legacy ERP Finance password was rotated.** `.env.example` uses `change_me_do_not_commit` placeholder. Service account pattern `a1mcp_ro` documented.

### Fixed
- **Intra-module view/table init-order bug across the 9 `l10n_am_*` modules.** Odoo's `init_models` iterates models in source/registration order and calls `_auto_init()` then `init()` per model. Several `l10n_am_*` modules declare SQL views (`_auto = False`) whose `init()` JOINs over tables — and occasionally over other views — that are registered LATER in the same source file. The view's `init()` therefore runs against an empty schema and Postgres rejects `CREATE OR REPLACE VIEW` with `UndefinedTable: relation "..." does not exist`. Affects all 41 `_auto = False` view classes across 5 files (`l10n_am`, `l10n_am_ai`, `l10n_am_einvoice`, `l10n_am_external_finance`, `l10n_am_oc`).

  The fix is a per-cursor two-phase build injected at the top of every patched view's `init()` (see marker comments `# --- odoo-arm view-init-order patch (begin) ---`). Phase A calls `_auto_init()` for every sibling real-table model in the module (idempotent — no-op when the table already exists). Phase B tries to build every sibling view inside a SAVEPOINT so a failed `CREATE VIEW` only rolls back to that savepoint and leaves Phase A's table creations intact. Both phases iterate up to a small cap until either everything is built or no further progress is possible.

  Patches are generated by `tools/patch_view_init.py` and reverted by `tools/revert_view_init_patches.py`. The patches are idempotent (re-running `patch_view_init.py` skips views that already carry the marker). The CI / `tools/ci.sh` smoke path runs the patches in-image as part of the Docker build, so manual patching is only needed when iterating on source outside the container.

## [0.2.0] — 2026-07-06

**Release cut for the 9-module `feature/changelog` branch.** Promotes the previously-`[Unreleased]` block into a dated version, reflecting work landed in commits `99b1a84..7025af2`. Operators cutting a real release should still run `tools/release.sh --tag --version v0.2.0` (which requires Docker for the pre-release smoke and creates the git tag).

### Added
- `l10n_am` v0.2.x — Armenian chart of accounts (92 DRAFT accounts), taxes, fiscal positions.
- `l10n_am_external_finance` v0.2.x — source-of-record TB/GL importer (read-only) with 12 SQL views (TB report, GL report, GL diagnostics, financial-statement summary, reporting readiness, balance sheet, balance sheet presentation, profit & loss, financial analysis metric, financial trend, financial ratio, finance dashboard) plus a daily freshness-check cron.
- `l10n_am_ai` v0.3.x — provider facade with 3 concrete providers (HuggingFace Inference, local OpenAI-compatible, Odoo Online) and language-aware router. Includes Gemma 4 family candidates (`E2B-it` local+HF, `E4B-it` HF, `31B-it` HF, `E2B-it-qat-q4_0-gguf` local).
- `l10n_am_bank_import` v0.1.x — CAMT.052 (ISO 20022 XML, defusedxml-preferred with safe stdlib fallback that forbids DTD + external entities), MT940 (SWIFT text), Armenian-bank CSV with profile-driven column mapping. 3 starter profiles seeded.
- `l10n_am_tax` v0.1.x — DRAFT VAT / profit tax / employee withholding declarations. QWeb PDF reports with "DRAFT — NOT FOR FILING" watermark on every page until state=reviewed. `hr_payroll` is optional; employee_withholding gracefully falls back to zero lines if absent.
- `l10n_am_einvoice` v0.1.x — DRAFT UBL 2.1 e-invoice generator. Renders XML locally from `account.move` with correct namespaces (`urn:oasis:names:specification:ubl:schema:xsd:Invoice-2` + `cac` + `cbc`); no PKI, no SRC submission. Includes consumer-side helpers (`strip_signature`, `has_expected_namespaces`) in `l10n_am_einvoice/utils/xml.py` and signed-XML round-trip tests in `tests/test_signed_xml.py` so the operator can verify the post-sign payload is structurally intact before upload.
- `l10n_am_release` v0.1.x — release manifest + project health rollup. Aggregates the 9 l10n_am_* modules into a per-release snapshot with per-module file count, Python LOC, and test count.
- `l10n_am_demo` v0.1.x — end-to-end cross-module demo run. Bundles 4 sample data fixtures (CAMT.052, MT940, TB CSV, invoice JSON) and a wizard that walks the 6 cross-module flow steps and records each result.
- `tools/ci.sh` — codifies the full build-and-test pipeline (boots compose, runs cross-module upgrade + per-module tests + integration tests + full smoke). Exit codes map to failure stages.
- `tools/smoke.sh` — companion to `ci.sh` for the operator's "just check the smoke" use case. Runs only the final cross-module smoke step. Use `tools/smoke.sh` when modules are already upgraded and you want a quick re-verification.
- `tools/release.sh` — release automation. Verifies working tree is clean, runs pre-release smoke, reads the latest `l10n_am.release` snapshot record, optionally tags a git version. Use `tools/release.sh --tag --version v0.2.0` for a full release tag flow. Complements `ci.sh` and `smoke.sh`: `ci.sh` runs the test pipeline, `smoke.sh` does a quick re-verification, `release.sh` is for cutting a real version.
- `l10n_am_oc` v0.1.x — operator checklist tracker. Runtime owner-action items with state machine (open → in_progress → done), 9 categories aligned 1:1 with REVIEW.md's owner-action list.
- `REVIEW.md` — cross-module AI-first-engineering review across 5 focus areas (behavior regressions, security assumptions, data integrity, failure handling, rollout safety) with owner-action items.
- 5 cross-module integration tests in `l10n_am_external_finance/tests/test_integration.py` covering chart persistence, CAMT.052 non-mutation, tax wizard non-mutation, e-invoice wizard non-mutation, and AI provider `blocked_by_policy` invariant.

### Security
- All 9 modules share an explicit no-mutation-of-Odoo-Accounting invariant. Cross-module integration tests assert it.
- AI provider facade refuses to call any backend that has `model_calls_allowed=False` or `network_allowed=False` (default).
- CAMT.052 parser is XXE-safe (`defusedxml` preferred; stdlib fallback explicitly forbids DTD + external entities).
- No module ever contacts SRC, the Armenian State Revenue Committee, or a third-party API. Operators sign and submit externally.

### Known DRAFT items (CPA / SRC review required)
- `l10n_am` chart codes: Armenian Numbered Plan — needs CPA sign-off before production.
- `l10n_am_tax` rates: VAT 20%, Profit 18%, Employee withholding 21.4% — DRAFT placeholders. Verify against current Armenian Tax Code.
- `l10n_am_einvoice` UBL schema: ISO 20022 UBL 2.1 base; SRC's Armenian overlay extensions are NOT included. Verify against current SRC spec.
- `l10n_am_tax` account selection: uses account-type heuristics; Phase 5 follow-up is to bind lines to `account.account.tag` records.

### Tests
- **141 tests, all green on cross-module upgrade** (verified by `docker compose run ... odoo -u <all 9 modules> --test-enable`).
  Per-module breakdown:
  - `l10n_am`: 13 test methods
  - `l10n_am_external_finance`: 49 (incl. 5 cross-module integration)
  - `l10n_am_ai`: 31
  - `l10n_am_bank_import`: 17
  - `l10n_am_tax`: 9
  - `l10n_am_einvoice`: 8
  - `l10n_am_release`: 6
  - `l10n_am_demo`: 4
  - `l10n_am_oc`: 4 (the 4 actually-tagged for `/l10n_am_oc`)

### Known follow-up items (operator action)
- (closed 2026-07-04) `custom-addons/l10n_am_oc/tests/test_operator_checklist.py` previously contained 22 tests that referenced model names that no longer exist in `l10n_am_oc` (e.g. `l10n_am_oc.owner_question`, `l10n_am_oc.answer_request`, `l10n_am_oc.current_answer_bundle`, `l10n_am_oc.evidence_handoff_queue`, `l10n_am_oc.owner_readiness_dashboard`, `l10n_am_oc.notification_rollup`, `l10n_am_oc.owner_decision_board`). Resolved by removal — the tests were artifacts of an earlier project state and the features they tested were never implemented in `l10n_am_oc` v0.1.0. Test count dropped from 163 to 141.

## [0.1.0] — 2026-07-03

### Added
- Project bootstrap: 6 modules with full chart, tax, importer, AI facade, bank import, tax, and e-invoice capabilities.
- 85/85 tests passing across the project.
- Cross-module REVIEW.md.
- Dev environment (Docker compose with Odoo 19.0 + Postgres 17).
