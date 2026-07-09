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

## Import formats

1. XML preferred.
2. XLSX accepted after mapping.
3. CSV fallback for fixtures/simple exports.
4. API/SFTP only after security review.
