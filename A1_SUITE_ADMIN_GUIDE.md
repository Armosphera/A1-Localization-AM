# A1 Suite by Odoo — Admin Guide

> **Audience:** CFO / CEO / finance leadership. No technical background
> required. **Owner:** Mavis (for Samvel Stepanyan, CFO).

---

## What you get

A1 Suite by Odoo gives you **reports, dashboards, and analysis** on top of
your existing Armenian accounting system. You open a browser, log in, and
see your Trial Balance, General Ledger, P&L, Balance Sheet, ratio analysis,
and trend charts — all in Armenian, all refreshed daily from the system
your bookkeeper already uses.

## What you DON'T get

A1 Suite is **not** your accounting system. **Day-to-day bookkeeping
(posting invoices, recording payments, bank reconciliation) stays in your
current software** — Armsoft, Armenian Software, 1C, SPAYKACRM, or
whatever you use today.

A1 Suite reads your daily TB/GL export and builds the views on top. It
never posts back. This is a deliberate design choice (your CPA-signed
chart stays the source of truth) and is enforced in code.

---

## First 30 minutes

### Install

Your DevOps engineer installs A1 Suite on a server you control (on-prem
Docker; see the deployment guide). The install takes about 15 minutes.

### Login

1. Open the URL your DevOps gives you (something like
   `https://finance.yourcompany.local`).
2. Default admin password: `admin` (your DevOps will rotate this
   immediately).
3. **Change the password now.** Click your avatar (top right) → **My
   Profile** → **Change password**.

### Pick your language

A1 Suite ships in Armenian, Russian, and English. Click your avatar →
**Preferences** → **Language** → **Հայերեն / Հայերեն (AM)**.

Armenian is the default for any new user; you can override per user.

---

## Daily workflow (5 minutes)

1. **Your bookkeeper** exports today's Trial Balance (TB) and General
   Ledger (GL) from your accounting system and uploads both files to
   A1 Suite under **Accounting → External Finance → Import Daily TB/GL**.
2. A1 Suite validates the headers, parses the rows, and rebuilds the
   dashboards. **No posting back to your accounting system.**
3. **You** open **Accounting → Dashboards** to see today's TB, GL,
   cash position, AR/AP aging, and any flagged variances.

If the import fails, A1 Suite shows you exactly which row failed and
why. Your bookkeeper fixes the export and re-uploads.

---

## Monthly workflow (30 minutes)

1. **Day 1 of the new month** — after your bookkeeper closes the prior
   month in your accounting system, they import the final TB/GL for the
   month into A1 Suite.
2. **Review the Trial Balance** under **Accounting → Reports → Trial
   Balance**. The view shows every account with opening balance,
   movements, and closing balance. Compare to last month — any account
   with >10% movement is highlighted.
3. **Run the P&L** under **Accounting → Reports → Profit & Loss**.
   Compare to budget (uploaded separately) and to prior year.
4. **Run the Balance Sheet** under **Accounting → Reports → Balance
   Sheet**. Verify assets = liabilities + equity to the cent.
5. **Export** each report as PDF or Excel for the board pack.
6. **Tax returns** (VAT / profit / withholding) — A1 Suite generates
   DRAFT PDFs for review. Your accountant reviews them, then files via
   your existing taxservice.am workflow. **A1 Suite does not submit
   tax returns.** DRAFT watermarks stay on the PDF even after review.

---

## CPA interaction

Your CPA's role is unchanged: they review and sign your chart of accounts
in your existing accounting system.

When you first install A1 Suite, your CPA needs to **sign off on the
imported chart** under **Accounting → Configuration → Armenia Chart of
Accounts**. This is a one-time action that creates an audit log entry
with their name, date, and a "signed off" flag. The signed-off state is
required before any customer-facing deployment.

For day-to-day CPA questions about Armenian tax law, the **Legal RAG**
(see "When to call support" below) is the first stop — it cites the
actual ARLIS/SRC documents. If the answer is unclear, escalate to your
CPA.

---

## When to call support

| Symptom | Who to call |
|---|---|
| I can't log in | Your DevOps engineer |
| Import fails with a clear error message | Your bookkeeper (fix the export) |
| Import fails and the error is not clear | Your DevOps engineer |
| A dashboard shows wrong numbers | Your DevOps engineer + your bookkeeper (verify the export) |
| I have a question about Armenian tax law | A1 Suite's **Legal RAG** first (under **Accounting → Legal Research**). If the answer isn't there or is unclear, escalate to your CPA. |
| I have a question about the chart of accounts | Your CPA |
| I want to file a tax return | Your existing taxservice.am workflow — A1 Suite does not submit |
| I want to change the chart of accounts | Your CPA first, then your DevOps engineer |
| Something is broken and I don't know who to call | Your DevOps engineer — they will route it |

---

## When to escalate

Escalate to the project owner (Samvel Stepanyan, CFO) if:

- Your DevOps engineer cannot resolve an issue within 24 hours.
- The Legal RAG refuses all answers (likely a corpus issue, not your
  workflow).
- You need a new module feature (e.g., "I want to see X"). The owner
  reviews the master plan and approves new work.

---

## Glossary

- **TB (Trial Balance):** a snapshot of every account's closing balance
  at a point in time. Imported daily.
- **GL (General Ledger):** every journal line for the period. Imported
  daily.
- **Chart of Accounts:** the list of accounts your CPA approved. Lives in
  your accounting system; mirrored in A1 Suite.
- **OCA:** Odoo Community Association — the open-source addon ecosystem.
- **ARLIS:** Armenian Legal Information System — official source for
  Armenian laws and regulations.
- **SRC:** State Revenue Committee of Armenia — the tax authority.
- **Import-only contract:** A1 Suite reads from your accounting system
  but never posts back. Enforced in code, audited, and visible in the
  audit log.

---

## Where to read more

- **Day-to-day operations:** ask your DevOps engineer for the operator
  runbook ([`A1_SUITE_OPERATIONS.md`](A1_SUITE_OPERATIONS.md)).
- **The full project plan:** [`docs/a1-suite-by-odoo-plan-20260709-v2.md`](docs/a1-suite-by-odoo-plan-20260709-v2.md).
- **Security and audit logs:** [`docs/security.md`](docs/security.md).