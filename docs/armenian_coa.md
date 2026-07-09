# Armenian chart of accounts reference

**Conclusion:** A1 Suite stores the official Armenian chart of accounts from ARLIS as a reference and mapping source, not as an Odoo legal accounting engine.

## Primary source

- ARLIS act: https://www.arlis.am/hy/acts/222875
- Act number: N 39-Ն
- Adopting authority: ՀՀ ֆինանսների նախարար
- Adoption date: 2026-03-19
- Publication/effective metadata must be rechecked during extraction.
- Previous order N 353-Ն is marked revoked by the new order.

## Accounting treatment in A1

```text
ARLIS official COA
  -> a1_l10n_am_coa_reference
  -> source-system mappings
  -> A1 read-only reporting ledger
  -> financial statements and analytics
```

A1/Odoo must not become the official accounting source of truth.

## Class-level seed

The skeleton includes the 9 top-level classes:

1. Non-current assets
2. Current assets
3. Equity
4. Non-current liabilities
5. Current liabilities
6. Income
7. Expenses
8. Management accounting accounts
9. Off-balance accounts

## Next extraction task

Create a parser that extracts all first-order and second-order accounts from the ARLIS HTML/PDF, stores raw source hash, generates a curated fixture, and requires human review before production use.
