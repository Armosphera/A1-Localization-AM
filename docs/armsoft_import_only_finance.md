# Import-only finance architecture

**Conclusion:** A1 finance is a reporting and analysis layer. It imports journal data, validates it, freezes it, and reports on it; it does not perform legal accounting.

## Source of truth

- Armenian Software/Armsoft or the client’s approved accounting package remains the official source.
- A1 imports daily journal entries and supporting dimensions.
- A1 stores immutable import batches and read-only reporting ledger lines.

## Allowed actions

- Upload/import daily journal file.
- Validate debit/credit totals.
- Validate mapping to official/reference COA.
- Quarantine bad rows.
- Import into read-only reporting ledger.
- Generate Trial Balance, General Ledger, P&L, Balance Sheet, Cash Flow and dashboards.

## Forbidden actions

- Manual journal posting.
- Tax filing from Odoo.
- Official accounting registers as source of truth.
- Silent import corrections.
- Overwriting closed/reconciled import batches.

## Runtime enforcement

`a1_suite_accounting_lockdown` permits Odoo accounting modules to exist only
as technical dependencies. It deactivates the Accounting menu, removes
create/write/delete permissions from protected finance models, blocks native
posting/payment/reconciliation/reversal operations before business logic, and
applies the same mutation boundary to the superuser. A rejected attempt writes
only actor/company identifiers, model, operation, record IDs/count, request
path and outcome to an append-only audit using an independent transaction; no
attempted field values are retained.

The clean-install gate requires zero native accounts, journals, moves,
payments and reconciliation records. `purchase_stock`, `sale_stock`, and
`stock_account` are permitted only behind `a1_suite_stock_account_lockdown`,
which disables valuation cron/UI/ACL surfaces and suppresses product values,
valued moves, analytic lines, account moves, and cost revaluation. The bridge
modules remain non-auto-installable and `mrp_account` remains uninstalled.
Imported external-finance batches and reporting-ledger lines are never
rewritten by either lockdown.

## Import formats

1. XML preferred.
2. XLSX accepted after mapping.
3. CSV fallback for fixtures/simple exports.
4. API/SFTP only after security review.
