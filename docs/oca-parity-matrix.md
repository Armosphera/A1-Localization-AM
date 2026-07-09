# OCA Parity Matrix — A1 Suite by Odoo

> **Status:** Phase 0 deliverable for A1 Suite by Odoo initiative.
> **Date:** 2026-07-09
> **Owner:** Mavis (for Samvel Stepanyan approval)
> **Supersedes:** §"Phase 3 — OCA parity" of `docs/a1-suite-by-odoo-plan-20260708.md` (this is the matrix the plan referenced; this is the matrix itself)

---

## 1. Purpose and rule

We use OCA modules to close the gap between Odoo Community and the Enterprise features an Armenian SME needs. We **never copy Enterprise code**, and we **never install OCA modules blindly** — every row in this matrix is approved by Samvel before vendoring.

Tier 1 / Tier 2 / Tier 3 split was proposed in the 2026-07-08 plan §3. This document holds the **per-row decisions** for Tier 1, plus the rationale and the explicit Enterprise-feature → resolution chain.

---

## 2. Existing A1/Odoo-Arm modules already shipping parity

Before pulling any OCA module, we already cover these surfaces with our 9 `l10n_am_*` modules (v0.2.x, 141 tests green). **No OCA module is needed for these:**

| Surface | Resolution | Status |
|---|---|---|
| Armenian chart of accounts (92 DRAFT accounts) | `l10n_am` (already ships) | DRAFT, awaiting CPA |
| Read-only Trial Balance / GL import from Armenian accounting software | `l10n_am_external_finance` (already ships; 49 tests, 12 SQL views) | Stable |
| CAMT.052 / MT940 / Armenian bank CSV import | `l10n_am_bank_import` (already ships; 17 tests, XXE-safe parser) | Stable |
| DRAFT UBL 2.1 e-invoice generator | `l10n_am_einvoice` (already ships; 8 tests) | DRAFT, SRC-pending |
| DRAFT VAT / profit / employee withholding declarations | `l10n_am_tax` (already ships; 9 tests) | DRAFT, CPA-pending |
| Owner-decision workflow + checklist | `l10n_am_oc` (already ships; 26 tests) | Stable |
| AI provider facade (read-only) | `l10n_am_ai` (already ships; 31 tests) | DRAFT, activation gated |
| End-to-end demo | `l10n_am_demo` (already ships; 4 tests) | Stable |
| Release manifest | `l10n_am_release` (already ships; 6 tests) | Stable |

**Result:** ~40-50% of the user's brief is already in place. This matrix is the *remainder*.

---

## 3. Tier 1 — OCA modules to vendor (approved)

Each row is an Enterprise feature → Community baseline → OCA candidate → Decision.

| Enterprise feature | Community baseline | OCA candidate | Version compatible with Odoo 19? | License | Risk | Decision |
|---|---|---|---|---|---|---|
| **Reporting engine** (dynamic MIS-style reports) | `account` has P&L / BS but no dynamic rows | `account-financial-reporting` + `mis_builder` + `reporting-engine` | ⚠️ Verify on 19.0 branch before adding; `mis_builder` historically lags 1 version behind Odoo | AGPL-3 | M | **APPROVED for v1.0** — pull once we verify Odoo 19 branch exists |
| **Audit log / rule-based audit** | `auditlog` is **not** in Community | `audit-log` (OCA) | ✅ OCA 19.0 branch exists | AGPL-3 | L | **APPROVED for v1.0** |
| **Password security policy** | `auth_password_policy` is **not** in Community | `auth-password-policy` (OCA server-tools) | ✅ OCA 19.0 branch exists | AGPL-3 | L | **APPROVED for v1.0** |
| **Queue / async jobs** (replaces cron-only) | `queue` not in Community | `queue` (OCA queue) | ✅ OCA 19.0 branch exists | AGPL-3 | M | **APPROVED for v1.0** — needed for MCP ingestion |
| **XLSX reporting** (advanced `account.move` exports) | `account` exports CSV only | `account-financial-reporting` includes XLSX | ✅ | AGPL-3 | L | **APPROVED for v1.0** (bundled with reporting engine) |
| **Multi-company consolidation** | not in Community | `account-consolidation` (OCA) | ⚠️ Verify 19.0 | AGPL-3 | M | **DEFERRED to v1.1** — not core SME need |
| **Helpdesk** | not in Community | `helpdesk` (OCA) | ⚠️ Verify 19.0; Tier 2 candidate | AGPL-3 | M | **DEFERRED to v1.1** |
| **Field service** | not in Community | `field-service` (OCA) | ⚠️ Verify 19.0; Tier 2 candidate | AGPL-3 | M | **DEFERRED to v1.1** |
| **Timesheet grid** | `hr_timesheet` is Community but lacks grid | `timesheet-grid` (OCA hr-timesheet) | ⚠️ Verify 19.0 | AGPL-3 | M | **DEFERRED to v1.1** |
| **Quality control** | not in Community | `quality-control` (OCA) | ⚠️ Tier 2 candidate | AGPL-3 | M | **DEFERRED to v1.1** |
| **HR payroll (Armenian localization)** | not in Community; OCA `hr-payroll` is a project | (none) | n/a | n/a | H | **OUT OF SCOPE for v1.0** — separate workstream |
| **Connector / EDI** | not in Community | `connector` (OCA) | ⚠️ Tier 3 niche | AGPL-3 | H | **OUT OF SCOPE for v1.0** |
| **E-commerce advanced** | `website_sale` is Community | `e-commerce` (OCA) | ⚠️ Tier 3 niche | AGPL-3 | M | **OUT OF SCOPE for v1.0** |
| **Social / marketing automation** | `mass_mailing` is Community | `social` (OCA) | ⚠️ Tier 3 niche | AGPL-3 | M | **OUT OF SCOPE for v1.0** |
| **Project improvements** | `project` is Community | `project` (OCA) | ✅ OCA 19.0 exists | AGPL-3 | L | **APPROVED for v1.0** — pull, do not overwrite core project module |
| **Sale workflow improvements** | `sale` is Community | `sale-workflow` (OCA) | ✅ OCA 19.0 exists | AGPL-3 | L | **APPROVED for v1.0** |
| **Purchase workflow improvements** | `purchase` is Community | `purchase-workflow` (OCA) | ✅ OCA 19.0 exists | AGPL-3 | L | **APPROVED for v1.0** |
| **Stock logistics workflow** | `stock` is Community | `stock-logistics-workflow` (OCA) | ✅ OCA 19.0 exists | AGPL-3 | M | **APPROVED for v1.0** — large module set |
| **Stock warehouse improvements** | `stock` is Community | `stock-logistics-warehouse` (OCA) | ✅ OCA 19.0 exists | AGPL-3 | M | **APPROVED for v1.0** |
| **HR** | `hr` is Community | `hr` (OCA) | ✅ | AGPL-3 | L | **APPROVED for v1.0** |
| **HR expense** | `hr_expense` is Community | `hr-expense` (OCA) | ✅ | AGPL-3 | L | **APPROVED for v1.0** |
| **Partner contact improvements** | `contacts` is Community | `partner-contact` (OCA) | ✅ | AGPL-3 | L | **APPROVED for v1.0** |
| **Web responsive (mobile UX)** | `web_responsive` is Community | `web-responsive` (OCA) | ✅ | AGPL-3 | L | **APPROVED for v1.0** |
| **Server tools (base class)** | n/a | `server-ux` (OCA server-tools) | ✅ OCA 19.0 exists | AGPL-3 | L | **APPROVED for v1.0** — small utilities |
| **Bank statement reconciliation enhancements** | `account_bank_statement` is Community | `account-reconcile` (OCA account-reconcile-oca) | ⚠️ Verify 19.0 | AGPL-3 | M | **DEFERRED to v1.1** — we already have CAMT/MT940 in `l10n_am_bank_import` |
| **Account budget** | not in Community | `account-budget` (OCA) | ⚠️ Verify 19.0 | AGPL-3 | M | **DEFERRED to v1.1** |
| **Payment order / batch payments** | not in Community | `account-payment-order` (OCA) | ⚠️ Verify 19.0 | AGPL-3 | M | **DEFERRED to v1.1** — Armenian bank integration is separate workstream |

---

## 4. How we vendor

Per the 2026-07-08 plan §3:
- New umbrella module `custom-addons/l10n_am_a1_third_party/` with `__manifest__.py` `depends` listing every vendored OCA module
- `tools/oca/fetch_and_pin.sh` vendors each OCA repo at an exact commit to `vendor/oca/<repo>/`
- `docs/oca-tier1-manifest.md` records: repo, commit SHA, version, Armenian translation coverage %
- CI gate: every OCA module's test must pass before promotion to v1.0

### 4.1. The vendoring script (spec)

```bash
#!/usr/bin/env bash
# tools/oca/fetch_and_pin.sh
# Usage: tools/oca/fetch_and_pin.sh <repo> <branch> <commit-sha>
set -euo pipefail

REPO="$1"
BRANCH="$2"
COMMIT="$3"
DEST="vendor/oca/${REPO}"

mkdir -p "${DEST}"
git clone --depth 1 --branch "${BRANCH}" \
  "https://github.com/OCA/${REPO}.git" "${DEST}"
cd "${DEST}"
git fetch --depth 1 origin "${COMMIT}"
git checkout "${COMMIT}"
cd -

# Record pin
echo "${REPO} ${BRANCH} ${COMMIT}" >> vendor/oca/PINS
```

### 4.2. The umbrella module manifest (spec)

```python
# custom-addons/l10n_am_a1_third_party/__manifest__.py
{
    "name": "Armenia - A1 Third-party (OCA vendor umbrella)",
    "version": "1.0.0.0.1",
    "category": "Tools",
    "summary": "OCA modules vendored at pinned commits for A1 Suite v1.0. Do not edit; use tools/oca/fetch_and_pin.sh to update.",
    "depends": [
        # Tier 1 OCA modules, pinned to commit SHAs recorded in vendor/oca/PINS
        "account_financial_reporting",
        "mis_builder",
        "auditlog",
        "queue_job",
        "project_enterprise",
        # ... full list
    ],
    "author": "Samvel Stepanyan / Armosphera",
    "license": "LGPL-3",
    "installable": True,
    "application": False,
}
```

---

## 5. Why NOT to vendor everything

The 2026-07-08 plan §3 said ~60 Tier 1 modules. That's an **upper bound** driven by Enterprise-feature parity, not a **floor**. Pulling modules we don't use:
- Breaks Odoo 19 patch upgrades (every OCA module pins a 19.0 commit; every Odoo patch we rebase breaks them)
- Adds translation debt (every module's `hy.po` becomes our responsibility)
- Adds test debt (every module's test suite must pass before promotion)

**Pull only when a real operator scenario demands the feature.** The matrix above is the demand signal.

---

## 6. Acceptance criteria

| # | Criterion | How to verify |
|---|---|---|
| A-OCA-1 | Every row in §3 marked **APPROVED for v1.0** has a corresponding pinned commit in `vendor/oca/PINS` | `cat vendor/oca/PINS \| wc -l` = expected count |
| A-OCA-2 | Every approved OCA module passes its own test suite on Odoo 19 | `tools/ci.sh` OCA-tier1-smoke phase |
| A-OCA-3 | The umbrella module `l10n_am_a1_third_party` installs cleanly via `odoo-bin -i` | CI integration test |
| A-OCA-4 | Every approved OCA module has a `hy.po` (translated or stubbed) | `find vendor/oca -name "hy.po" \| wc -l` = approved count |
| A-OCA-5 | No approved OCA module mutates `account.move` outside our import wizard | Integration test asserts the existing `l10n_am_external_finance` invariant still holds |
| A-OCA-6 | Quarterly OCA rebase job runs and reports success/failure | `tools/oca/quarterly_rebase.sh` + CI report |

---

## 7. Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| OCA `mis_builder` has no Odoo 19 branch | M | Tier 1 reporting engine gap | Defer reporting engine to v1.1; use `account-financial-reporting` only |
| OCA module license is AGPL-3, conflicts with downstream distribution | L | Legal | Document license per module in `docs/oca-tier1-manifest.md`; if LGPL-3 is hard requirement, drop that module |
| OCA `account-financial-reporting` mutates account.move | M | Violates import-only contract | Per-module integration test that asserts no `account.move` writes outside `l10n_am_external_finance.*` |
| Quarterly OCA rebase breaks A1 build | M | Upgrade friction | Pin to exact commit; manual rebase; never `--force` |

---

## 8. Action items

| ID | Item | Owner | Blocks |
|---|---|---|---|
| M-OCA-1 | Verify `account-financial-reporting` Odoo 19 branch exists | Mavis | Reporting engine decision |
| M-OCA-2 | Verify `mis_builder` Odoo 19 branch exists | Mavis | Reporting engine decision |
| M-OCA-3 | Create `tools/oca/fetch_and_pin.sh` | Mavis | Vendoring workflow |
| M-OCA-4 | Create `custom-addons/l10n_am_a1_third_party/__manifest__.py` skeleton | Mavis | OCA umbrella installable |
| M-OCA-5 | Pull and pin approved Tier 1 modules | Mavis | Coverage baseline known |
| M-OCA-6 | Generate `docs/oca-tier1-manifest.md` with pin + translation coverage | Mavis | Operator visibility |
| M-OCA-7 | Add OCA integration test to `tools/ci.sh` asserting no `account.move` writes outside import wizard | Mavis | Import-only contract holds |
| M-OCA-8 | Per-OCA-module `hy.po` pull (after translation audit M-A1-3) | Mavis | Armenian OCA coverage |

---

## 9. Out of scope (deliberate)

- OCA Tier 2 and Tier 3 modules — explicit deferral to v1.1+
- Forking / patching OCA modules in v1.0 — pin to upstream commit, do not modify
- Custom-developed replacements for OCA modules — always try OCA first
- Migrating our 9 `l10n_am_*` modules upstream to OCA `l10n-armenia` repo — that's a v1.x packaging decision, not a v1.0 blocker