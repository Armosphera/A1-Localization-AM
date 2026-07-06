# Changelog

All notable changes to the Odoo Arm project are recorded here. The
format is based on [Keep a Changelog](https://keepachangelog.com/) and
this project adheres to [Semantic Versioning](https://semver.org/).

The per-module manifest versions track the Odoo-internal storage
version (e.g. `19.0.0.2.3` = major Odoo 19, module 0, minor 0, patch 0,
extra 2.3 for the in-developer iteration counter). The public-facing
semver is the minor component (the second digit).

## [Unreleased]

_Nothing yet. New changes land here first; promote to a dated version section at release time._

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
