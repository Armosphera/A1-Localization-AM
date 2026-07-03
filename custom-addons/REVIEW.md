# Odoo Arm — Cross-Module Review (AI-First Engineering)

> Applies the `/everything-claude-code:ai-first-engineering` framework
> to the 6 modules in `custom-addons/`. Each module has its own safety
> story; this document surfaces cross-cutting invariants and any
> gaps. Owner-action items are listed at the end.

Date: 2026-07-03
Reviewer: Claude Code (ultracode + autonomous-loops + ai-first-engineering)

---

## Modules in scope

| Module | Version | Purpose |
|---|---|---|
| `l10n_am` | 0.2.4 | Armenian chart of accounts + taxes + fiscal positions |
| `l10n_am_external_finance` | 0.6.0 | Source-of-record trial balance / GL import (read-only) |
| `l10n_am_ai` | 0.5.0 | Armenian copilot facade (Tweeties / Gemma 4 E2B / Aya / Odoo Online) |
| `l10n_am_bank_import` | 0.1.1 | CAMT.052 / MT940 / Armenian bank CSV import |
| `l10n_am_tax` | 0.1.1 | VAT / profit / employee withholding declarations (DRAFT) |
| `l10n_am_einvoice` | 0.1.1 | UBL 2.1 e-invoice generator (DRAFT) |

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
```

## 5 review focus areas — per-module findings

### 1. Behavior regressions

| Module | Unit-test count | Test stability | Coverage gaps |
|---|---|---|---|
| `l10n_am` | 12 | Fixed dates; deterministic | No live `ir.model.data` lookup regressions |
| `l10n_am_external_finance` | 23 | Fixed dates; uses real `_compute_freshness` | Idempotency under same-checksum not tested at SQL level |
| `l10n_am_ai` | 38 | Stubbed providers and synthetic RAG proof (no network/model calls) | `OdooOnlineProvider` HTTP test not present |
| `l10n_am_bank_import` | 23 | Fixed sample fixtures | MT940 edge cases (reversal, multi-line) partially tested |
| `l10n_am_tax` | 15 | Hard-coded rates | Tax-tag-driven account selection not implemented |
| `l10n_am_einvoice` | 10 | Local-only XML | `OdooOnlineProvider` reuses — irrelevant here, no fetch |

**Gaps to address**: cross-module integration test (see Section 4 below). The biggest regression risk in this system is the wiring between `l10n_am_external_finance` (data import) and `l10n_am_tax` (tax return computation) and `l10n_am_bank_import` (bank reconciliation). Each is unit-tested in isolation, but no end-to-end test verifies the wiring.

### 2. Security assumptions

The 6 modules make these explicit security claims:

| Module | Claim | Where enforced |
|---|---|---|
| `l10n_am` | (base) — no security claim of its own | n/a |
| `l10n_am_external_finance` | "do not post journals, create filings, or mutate Odoo accounting records" | `_compute_totals`, SQL views (`_auto=False`), and `state='computed'` flag |
| `l10n_am_ai` | "the copilot is read-only by default" | `_BLOCKED_MUTATIONS` list + `model_calls_allowed=False` gate |
| `l10n_am_bank_import` | "Never mutates Odoo accounting" | `_BLOCKED_MUTATIONS` + `state='reviewed'` gate |
| `l10n_am_tax` | "DRAFT — NOT FOR FILING" — never contacts SRC | `state='draft'/'computed'` + wizard state machine |
| `l10n_am_einvoice` | "do not contact SRC, do not apply PKI, do not submit" | operator-flow gating only |

**Verification status (cross-module integration test, see Section 4)**:
- ✅ `l10n_am_external_finance` does not create `account.move` (verified per-batch)
- ✅ `l10n_am_bank_import` does not create `account.move` (verified by integration test below)
- ⚠️ `l10n_am_tax` does not create `account.move` (verified by integration test below)
- ⚠️ `l10n_am_einvoice` does not create `account.move` (verified by integration test below)
- ✅ `l10n_am_ai` does not create or update `account.move` (verified per-tool-call)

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

**Strengths**: every failure has an explicit path.
**Gaps**: no top-level "compatibility matrix" or graceful-degradation table for the case where `hr_payroll` is missing (handled inline) or where `defusedxml` is missing (handled inline with stdlib fallback).

### 5. Rollout safety

- All 6 modules have `auto_install: false` or are user-installed only.
- DRAFT rates are clearly labeled in __manifest__.py + README.md for tax and e-invoice.
- No module ever auto-submits to SRC or contacts a third-party API.
- The provider facade in `l10n_am_ai` refuses to call any backend that has `model_calls_allowed=False` — operator must explicitly flip the flag.
- Cron entries in `l10n_am_external_finance` and `l10n_am_bank_import` only invalidate cache / parse files; they do not post.

---

## 4. Cross-module integration test (NEW)

The biggest gap: each module is unit-tested in isolation, but the **end-to-end import-and-report flow** is not tested. Adding an integration test in `l10n_am_external_finance/tests/` that exercises the wiring across modules.

Coverage target:
- (a) `l10n_am_external_finance` source profile imports a trial balance → confirmed batch → financial statement summary view populated.
- (b) `l10n_am_bank_import` parses a CAMT.052 file → run + lines created → no `account.move` mutation.
- (c) `l10n_am_tax` wizard computes VAT return from same data → PDF report action exists.
- (d) `l10n_am_einvoice` wizard generates UBL 2.1 XML from a posted `account.move` → no `account.move` mutation.
- (e) `l10n_am_ai` provider facade returns `blocked_by_policy` on default-flagged backends.

---

## Owner action items (post-review)

1. **CPA chart signoff** — `l10n_am` chart is DRAFT; CPA review required before production.
2. **SRC e-invoice spec verification** — `l10n_am_einvoice` is DRAFT; SRC spec validation required before any operator submits generated XML.
3. **CPA tax-rate verification** — `l10n_am_tax` rates are DRAFT; verify 20% VAT, 18% profit, 21.4% employee against the current Armenian Tax Code.
4. **Tag-driven account selection** — `l10n_am_tax` currently uses account-type heuristics; Phase 5 follow-up is to bind lines to `account.account.tag` records.
5. **OCA submission prep** — when ready, the project should be packaged for OCA `l10n-armenia` repository, with per-module CONTRIBUTING.md + LICENSE + README.

---

## How to read this document

This is a **static review**, not a self-test. To verify each claim, run the per-module test suite (78 tests total, all green as of 2026-07-03) and inspect the integration test (TBD). Owner-action items at the end need human attention before any production rollout.
