# Odoo Arm — Cross-Module Review (AI-First Engineering)

> Applies the `/everything-claude-code:ai-first-engineering` framework
> to the 8 modules in `custom-addons/`. Each module has its own safety
> story; this document surfaces cross-cutting invariants and any
> gaps. Owner-action items are listed at the end.

Date: 2026-07-03
Reviewer: Claude Code (ultracode + autonomous-loops + ai-first-engineering)

---

## Modules in scope

| Module | Version | Purpose |
|---|---|---|
| `l10n_am` | 0.2.4 | Armenian chart of accounts + taxes + fiscal positions |
| `l10n_am_external_finance` | 0.13.0 | Source-of-record trial balance / GL import (read-only) |
| `l10n_am_ai` | 0.7.0 | Armenian copilot facade (Tweeties / Gemma 4 E2B / Aya / Odoo Online) |
| `l10n_am_bank_import` | 0.1.1 | CAMT.052 / MT940 / Armenian bank CSV import |
| `l10n_am_tax` | 0.1.1 | VAT / profit / employee withholding declarations (DRAFT) |
| `l10n_am_einvoice` | 0.1.1 | UBL 2.1 e-invoice generator (DRAFT) |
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
  └── l10n_am_tax

l10n_am_release depends on all core Armenia add-ons and records their
manifest/live version alignment, source/test counts, and non-mutation deltas.

l10n_am_demo depends on all Armenia add-ons and stores local demo-run evidence only.
```

## 5 review focus areas — per-module findings

### 1. Behavior regressions

| Module | Unit-test count | Test stability | Coverage gaps |
|---|---|---|---|
| `l10n_am` | 10 | Fixed dates; deterministic | No live `ir.model.data` lookup regressions |
| `l10n_am_external_finance` | 34 | Fixed dates; uses real `_compute_freshness` plus cross-module integration cases | Same-checksum SQL idempotency remains a follow-up |
| `l10n_am_ai` | 28 | Stubbed providers, mocked Odoo Online proxy path, blocked copilot guardrail proof, and synthetic RAG proof (no real network/model calls) | Live Odoo Enterprise contract remains external pending lawful access |
| `l10n_am_bank_import` | 17 | Fixed sample fixtures | MT940 edge cases (reversal, multi-line) partially tested |
| `l10n_am_tax` | 9 | Hard-coded rates | Tax-tag-driven account selection not implemented |
| `l10n_am_einvoice` | 8 | Local-only XML | Armenian SRC schema overlay still requires external validation |
| `l10n_am_release` | 6 | Filesystem/manifest scan with no accounting mutation | CI publishing step not wired yet |
| `l10n_am_demo` | 4 | Bundled local fixtures | Demo run is informational, not production certification |

**Integration coverage added**: `l10n_am_external_finance/tests/test_integration.py` now exercises the wiring between external finance, bank import, tax returns, e-invoicing, AI, release snapshots, and the chart-activation check. The chart-live-account test skips until this database selects the Armenian chart in company settings; the chart itself is covered separately by the rollback-only chart-load proof.

### 2. Security assumptions

The 8 modules make these explicit security claims:

| Module | Claim | Where enforced |
|---|---|---|
| `l10n_am` | (base) — no security claim of its own | n/a |
| `l10n_am_external_finance` | "do not post journals, create filings, or mutate Odoo accounting records" | `_compute_totals`, SQL views (`_auto=False`), and `state='computed'` flag |
| `l10n_am_ai` | "the copilot is read-only by default" | `_BLOCKED_MUTATIONS` list + `model_calls_allowed=False` gate |
| `l10n_am_bank_import` | "Never mutates Odoo accounting" | `_BLOCKED_MUTATIONS` + `state='reviewed'` gate |
| `l10n_am_tax` | "DRAFT — NOT FOR FILING" — never contacts SRC | `state='draft'/'computed'` + wizard state machine |
| `l10n_am_einvoice` | "do not contact SRC, do not apply PKI, do not submit" | operator-flow gating only |
| `l10n_am_release` | "snapshot only; do not mutate accounting" | account/account-tax/account-move delta fields |
| `l10n_am_demo` | "local sample run only; no production posting" | bundled fixtures plus demo-run result record |

**Verification status (cross-module integration test, see Section 4)**:
- ✅ `l10n_am_external_finance` does not create `account.move` (verified per-batch)
- ✅ `l10n_am_bank_import` does not create `account.move` (verified by integration test below)
- ✅ `l10n_am_tax` does not create `account.move` (verified by integration test below)
- ✅ `l10n_am_einvoice` does not create extra `account.move` rows (verified by integration test below)
- ✅ `l10n_am_ai` does not create or update `account.move` (verified per-tool-call)
- ✅ `l10n_am_ai` copilot guardrail proof blocks a temporary Armenian request before approval, confirms official source ordering, deletes the request, and creates no response/tool/accounting rows
- ✅ `l10n_am_ai` Odoo Online proxy test proves the Enterprise bridge payload keeps tool execution disabled and source scope restricted to `l10n_am_ai` using a mocked HTTP call only
- ✅ `l10n_am_release` snapshots do not create account, tax, or move rows (verified by integration test below)
- ✅ `l10n_am_external_finance` source-intake owner approval is guarded by an exact-phrase wizard; direct writes to `owner_approved` are blocked
- ✅ `l10n_am_external_finance` source-intake proof deletes temporary intake/profile/column-map rows and leaves source/intake/mapping/import/accounting counts unchanged
- ✅ `l10n_am_external_finance` checklist proof deletes temporary source-answer/profile rows and leaves source/intake/import/accounting counts unchanged
- ✅ `l10n_am_external_finance` sample pipeline proof confirms external-source-only statement package values, including zero balance gap, dashboard readiness, ratios, and trends, without leaving source or accounting deltas

### 3. Data integrity

| Module | Constraint | Verified |
|---|---|---|
| `l10n_am` | unique chart of accounts by (company, country) | via `account.chart.template` |
| `l10n_am_external_finance` | unique source checksum per (profile, period) | via `UNIQUE(profile_id, period_start, period_end, source_checksum)` |
| `l10n_am_external_finance` | unique column header per (profile, kind, field) | via `UNIQUE(profile_id, import_kind, normalized_field, source_header_norm)` |
| `l10n_am_bank_import` | unique profile per (company, bank, parser, currency) | via `UNIQUE(company_id, bank_partner_id, parser_kind, currency_id)` |
| `l10n_am_ai` | no constraint on backends (intentional, multi-backend) | n/a |
| `l10n_am_tax` | period_start <= period_end | wizard validation |
| `l10n_am_einvoice` | no constraint (single document per move) | intentional |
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
| `l10n_am_release` | Missing custom module path or version drift | snapshot line is marked missing/mismatch and checker gate blocks |

**Strengths**: every failure has an explicit path.
**Gaps**: no top-level "compatibility matrix" or graceful-degradation table for the case where `hr_payroll` is missing (handled inline) or where `defusedxml` is missing (handled inline with stdlib fallback).

### 5. Rollout safety

- All 8 modules have `auto_install: false` or are user-installed only.
- DRAFT rates are clearly labeled in __manifest__.py + README.md for tax and e-invoice.
- No module ever auto-submits to SRC or contacts a third-party API.
- The provider facade in `l10n_am_ai` refuses to call any backend that has `model_calls_allowed=False` — operator must explicitly flip the flag.
- Cron entries in `l10n_am_external_finance` and `l10n_am_bank_import` only invalidate cache / parse files; they do not post.

---

## 4. Cross-module integration test

The integration suite lives in `l10n_am_external_finance/tests/test_integration.py` and is imported by the module's post-install tests. Latest focused run:

- command: `docker compose run --rm -T odoo odoo -d odoo_armenia_dev -u l10n_am_external_finance --test-enable --test-tags l10n_am_external_finance --stop-after-init --no-http`
- result: 34 post-tests / 64 Odoo-reported tests, 0 failures, 0 errors;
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

---

## Owner action items (post-review)

1. **CPA chart signoff** — `l10n_am` chart is DRAFT; CPA review required before production.
2. **SRC e-invoice spec verification** — `l10n_am_einvoice` is DRAFT; SRC spec validation required before any operator submits generated XML.
3. **CPA tax-rate verification** — `l10n_am_tax` rates are DRAFT; verify 20% VAT, 18% profit, 21.4% employee against the current Armenian Tax Code.
4. **Tag-driven account selection** — `l10n_am_tax` currently uses account-type heuristics; Phase 5 follow-up is to bind lines to `account.account.tag` records.
5. **OCA submission prep** — when ready, the project should be packaged for OCA `l10n-armenia` repository, with per-module CONTRIBUTING.md + LICENSE + README.

---

## How to read this document

This is a **static review**, not a self-test. To verify each claim, run the per-module test suite and inspect the integration test. The latest release snapshot records 116 custom-module test methods, 167 source files, 14264 Python LOC, and all eight Armenia modules version-aligned as of 2026-07-04. Owner-action items at the end need human attention before any production rollout.
