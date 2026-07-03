# Changelog

All notable changes to the Odoo Arm project are recorded here. The
format is based on [Keep a Changelog](https://keepachangelog.com/) and
this project adheres to [Semantic Versioning](https://semver.org/).

The per-module manifest versions track the Odoo-internal storage
version (e.g. `19.0.0.2.3` = major Odoo 19, module 0, minor 0, patch 0,
extra 2.3 for the in-developer iteration counter). The public-facing
semver is the minor component (the second digit).

## [Unreleased]

### Added
- `l10n_am` v0.2.x — Armenian chart of accounts (92 DRAFT accounts), taxes, fiscal positions.
- `l10n_am_external_finance` v0.2.x — source-of-record TB/GL importer (read-only) with 12 SQL views (TB report, GL report, GL diagnostics, financial-statement summary, reporting readiness, balance sheet, balance sheet presentation, profit & loss, financial analysis metric, financial trend, financial ratio, finance dashboard) plus a daily freshness-check cron.
- `l10n_am_ai` v0.3.x — provider facade with 3 concrete providers (HuggingFace Inference, local OpenAI-compatible, Odoo Online) and language-aware router. Includes Gemma 4 family candidates (`E2B-it` local+HF, `E4B-it` HF, `31B-it` HF, `E2B-it-qat-q4_0-gguf` local).
- `l10n_am_bank_import` v0.1.x — CAMT.052 (ISO 20022 XML, defusedxml-preferred with safe stdlib fallback that forbids DTD + external entities), MT940 (SWIFT text), Armenian-bank CSV with profile-driven column mapping. 3 starter profiles seeded.
- `l10n_am_tax` v0.1.x — DRAFT VAT / profit tax / employee withholding declarations. QWeb PDF reports with "DRAFT — NOT FOR FILING" watermark on every page until state=reviewed. `hr_payroll` is optional; employee_withholding gracefully falls back to zero lines if absent.
- `l10n_am_einvoice` v0.1.x — DRAFT UBL 2.1 e-invoice generator. Renders XML locally from `account.move` with correct namespaces (`urn:oasis:names:specification:ubl:schema:xsd:Invoice-2` + `cac` + `cbc`); no PKI, no SRC submission.
- `REVIEW.md` — cross-module AI-first-engineering review across 5 focus areas (behavior regressions, security assumptions, data integrity, failure handling, rollout safety) with owner-action items.
- 5 cross-module integration tests in `l10n_am_external_finance/tests/test_integration.py` covering chart persistence, CAMT.052 non-mutation, tax wizard non-mutation, e-invoice wizard non-mutation, and AI provider `blocked_by_policy` invariant.

### Security
- All 6 modules share an explicit no-mutation-of-Odoo-Accounting invariant. Cross-module integration tests assert it.
- AI provider facade refuses to call any backend that has `model_calls_allowed=False` or `network_allowed=False` (default).
- CAMT.052 parser is XXE-safe (`defusedxml` preferred; stdlib fallback explicitly forbids DTD + external entities).
- No module ever contacts SRC, the Armenian State Revenue Committee, or a third-party API. Operators sign and submit externally.

### Known DRAFT items (CPA / SRC review required)
- `l10n_am` chart codes: Armenian Numbered Plan — needs CPA sign-off before production.
- `l10n_am_tax` rates: VAT 20%, Profit 18%, Employee withholding 21.4% — DRAFT placeholders. Verify against current Armenian Tax Code.
- `l10n_am_einvoice` UBL schema: ISO 20022 UBL 2.1 base; SRC's Armenian overlay extensions are NOT included. Verify against current SRC spec.
- `l10n_am_tax` account selection: uses account-type heuristics; Phase 5 follow-up is to bind lines to `account.account.tag` records.

### Tests
- 85 tests total across the 6 modules, all green.
- 17 bank-import tests (parsers + models + wizard integration)
- 8 tax-return tests (VAT / profit / employee)
- 6 e-invoice tests (UBL structure, namespace, state machine, non-mutation)
- 31 AI tests (provider facade, router, audit model)
- 12 l10n_am tests
- 11 source-intake / source-answer-template tests

## [0.1.0] — 2026-07-03

### Added
- Project bootstrap: 6 modules with full chart, tax, importer, AI facade, bank import, tax, and e-invoice capabilities.
- 85/85 tests passing across the project.
- Cross-module REVIEW.md.
- Dev environment (Docker compose with Odoo 19.0 + Postgres 17).
