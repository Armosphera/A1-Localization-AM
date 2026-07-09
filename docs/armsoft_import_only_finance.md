# Armsoft Import-Only Finance — Daily TB/GL Workflow

> **Audience:** Operators, bookkeepers, and DevOps engineers wiring the
> daily import.
> **Owner:** Mavis (for Samvel Stepanyan, CFO).
> **Module:** `custom-addons/l10n_am_external_finance/` (49 tests, v0.46.3).

---

## TL;DR

`l10n_am_external_finance` is a **read-only TB/GL import lane** for
external Armenian accounting systems (Armsoft, Armenian Software, 1C,
SPAYKACRM, any CSV emitter). It does **not** post journal entries. It
feeds the A1 Suite dashboards via the ARLIS mapping layer (see
[`docs/armenian_coa.md`](armenian_coa.md)).

The "import-only" posture is **codified, not just conventional**: every
adapter refuses to mutate `account.move` or `account.journal` in
`import_only` mode. Phase 4 of master plan v2 converts this to a
runtime-enforced contract that survives OCA Tier-1 module upgrades.

---

## What it does

1. **Accepts** a TB CSV and a GL CSV exported from your accounting system.
2. **Validates** the headers against the registered adapter profiles
   (Armsoft, Armenian Software, 1C, generic).
3. **Preflights** the data: rejects empty accounts, negative balances
   without a sign flag, duplicate period keys, rows that don't tie out
   to the TB.
4. **Imports** the rows into `l10n_am_external_finance.*` tables
   (separate from `account.move.line`).
5. **Maps** each source-system account code to its ARLIS equivalent via
   the mapping layer.
6. **Rebuilds** the dashboards (TB, GL, P&L, BS, ratios, trends).

It does **not** write to `account.move`, `account.journal`,
`account.account`, or any other Odoo accounting table. This is verified
by the test suite (`tests/test_import_only_contract.py`).

---

## Supported source systems

The module ships with adapter profiles for:

| Source system | Profile name | Header signature |
|---|---|---|
| **Armenian Software / Armsoft** | `armsoft` | Account, Opening, Debit, Credit, Closing |
| **1C** (Armenian config) | `1c_arm` | Счёт, Сальдо начальное, Оборот Дебет, Оборот Кредит, Сальдо конечное |
| **SPAYKACRM** | `spayka` | partner_id, date, account, debit, credit |
| **Generic CSV** | `generic` | account_code, debit, credit, period |

Adding a new adapter profile is a matter of dropping a YAML into
`custom-addons/l10n_am_external_finance/data/source_profiles.xml` and
writing the corresponding parse test.

---

## Daily import workflow

### Step 1 — Export from your accounting system

In Armsoft (or whichever system you use):

1. Go to **Reports → Trial Balance**.
2. Set period = today (or the closing day).
3. Export to CSV with the headers: `Account, Opening, Debit, Credit, Closing`.
4. Go to **Reports → General Ledger**.
5. Export to CSV with the headers:
   `Date, Account, Partner, Document, Description, Debit, Credit`.

The two exports must cover the **same period**. A `period_key` is derived
from the export dates and used to pair TB and GL rows.

### Step 2 — Upload to A1 Suite

1. Open A1 Suite.
2. Go to **Accounting → External Finance → Import Daily TB/GL**.
3. Click **TB Preflight**; upload the TB CSV. The wizard shows:
   - Detected adapter profile.
   - Row count + total debit/credit.
   - Any unmapped accounts (warnings, not errors).
4. Click **GL Preflight**; upload the GL CSV.
5. Click **Pair & Import**. The wizard ties the two files together by
   `period_key` and runs the import.

If the preflight flags an unmapped account, the operator (or CPA) opens
**Accounting → Configuration → ARLIS Account Mapping** and adds the
mapping. The import re-runs from the wizard.

### Step 3 — Verify the dashboards

1. Go to **Accounting → Dashboards**.
2. Confirm:
   - **TB totals** match the source-system TB (debit = credit, closing
     balances roll forward).
   - **GL row count** matches the source-system GL.
   - **P&L** shows expected revenues and expenses for the period.
   - **Balance Sheet** balances (Assets = Liabilities + Equity).
3. If anything is off, the **Imported Batches** view under
   **Accounting → External Finance → Imported Batches** shows the raw
   rows for audit.

---

## The import-only contract

This contract is the design heart of the module. It exists in three
layers, each more durable than the last:

### Layer 1 — Convention + tests (today, v0.2.x)

- The module's source code never writes to `account.move` or
  `account.journal`.
- The test suite asserts this on every CI run.
- New code that violates the convention fails code review.

### Layer 2 — Adapter-level guards (today, v0.2.x)

- Every adapter profile carries an `import_only: true` flag.
- The import wizard refuses to instantiate any adapter with
  `import_only: false`.
- The wizard also refuses any `account.move.create()` or `.write()` call
  from a path that is not `l10n_am_external_finance.*`.

### Layer 3 — Runtime contract (Phase 4 of master plan v2, ships in v1.0)

- A new module `l10n_am_external_finance_contract` ships a
  `res.company.a1_accounting_mode` field with two values:
  `import_only` (default, recommended) and `dual`
  (CPA-approved override).
- The module overrides `account.move.create()` and `.write()` to raise
  `UserError` if `a1_accounting_mode == 'import_only'` and the call
  originates outside `l10n_am_external_finance.*`.
- The module also blocks `account.journal.create()` in `import_only`
  mode.
- Every blocked attempt is logged to
  `l10n_am_external_finance_contract.audit` with caller, user,
  timestamp, attempted values.
- The operator UI under **Accounting → Configuration → A1 Accounting
  Mode** shows the current mode + last 50 blocked attempts.

This makes the import-only posture unforgeable: any OCA Tier-1 module
or future code path that tries to post a journal entry in default mode
will be rejected at runtime and logged for audit.

---

## What "import-only" means in practice

| Operation | Allowed in `import_only` mode? |
|---|---|
| Import TB/GL CSV via wizard | YES |
| Read `account.account`, `account.journal`, `account.move` | YES |
| Create `account.move` (any path other than `l10n_am_external_finance.*`) | NO — blocked + audited |
| Write `account.move` (any path other than `l10n_am_external_finance.*`) | NO — blocked + audited |
| Create `account.journal` | NO — blocked + audited |
| Run `l10n_am_external_finance` reports (TB, GL, P&L, BS, ratios) | YES |
| Run Odoo accounting reports (generic GL, Aged Receivable, etc.) | YES (read-only) |
| Post an Odoo invoice | NO |
| Record a payment in Odoo | NO |

If you need to post a one-off correction, switch the company to `dual`
mode (CPA-approved override), post the correction, then switch back to
`import_only` and re-import the next day's TB/GL to reconcile.

---

## Error patterns

| Symptom | Cause | Fix |
|---|---|---|
| "Adapter profile not detected" | Header doesn't match any registered profile | Open the wizard's "Show raw rows" view, copy the header, add a profile |
| "Period key mismatch" | TB and GL exported for different days | Re-export both for the same period |
| "Unmapped account: 1240" | Your chart has an account not in `a1.coa.mapping` | Add the mapping under **Accounting → Configuration → ARLIS Account Mapping**, then re-import |
| "TB does not balance" | Debit ≠ credit in the source TB | Fix in the source system; do not patch A1 Suite |
| "GL row count > TB account count" | Source system has GL rows for accounts not in TB | Expected — TB shows summary, GL shows detail. The wizard reconciles by account code. |

---

## Daily cron (optional)

The module ships a cron `l10n_am_external_finance.cron_daily_import`
that, if enabled, polls a configured drop folder for new CSV files and
auto-imports them. **Disabled by default.** To enable:

1. Open **Settings → Technical → Scheduled Actions**.
2. Find `l10n_am_external_finance.cron_daily_import`.
3. Set `Active = True` and configure the `drop_folder_path` parameter.
4. Verify the cron ran once with a test file before relying on it.

---

## Where to read more

- **Operator runbook (per-module workflows):** [`A1_SUITE_OPERATIONS.md` §4.2](../A1_SUITE_OPERATIONS.md)
- **ARLIS mapping layer:** [`docs/armenian_coa.md`](armenian_coa.md)
- **Security model:** [`docs/security.md`](docs/security.md)
- **Master plan v2 Phase 4 (contract module):** [`docs/a1-suite-by-odoo-plan-20260709-v2.md`](a1-suite-by-odoo-plan-20260709-v2.md)
- **Module README (tests + status):** [`custom-addons/l10n_am_external_finance/README.md`](../custom-addons/l10n_am_external_finance/README.md)