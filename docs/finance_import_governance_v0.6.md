# Finance Import Governance v0.6

## Conclusion

Finance remains import-only/read-only. The import pipeline accepts daily journals from approved Armenian accounting sources, validates them, projects them to immutable reporting ledger lines, and supports financial analysis without replacing official accounting.

## Canonical controls

1. Unique source file hash.
2. Debit total equals credit total.
3. Accounts mapped to official/reference reporting accounts.
4. Invalid rows quarantined.
5. Imported rows immutable.
6. Reversal/reimport instead of editing.
7. Closed periods protected.
8. Report tie-out against source totals.

## Error catalog

| Code | Meaning | Action |
|---|---|---|
| `A1_FIN_UNBALANCED` | Debit and credit totals differ | Quarantine batch |
| `A1_FIN_DUPLICATE_FILE` | File hash already imported | Reject batch |
| `A1_FIN_MISSING_MAPPING` | Account mapping missing | Quarantine row |
| `A1_FIN_INVALID_CURRENCY` | Currency not approved | Quarantine row |
| `A1_FIN_CLOSED_PERIOD` | Period locked | Require reversal workflow |
| `A1_FIN_INVALID_AMOUNT` | Invalid or negative amount where not permitted | Quarantine row |
| `A1_FIN_MULTI_COMPANY_MIX` | Multiple companies in a single-company batch | Reject or split batch |

## Required reports

- Import batch summary.
- Validation errors.
- Trial balance tie-out.
- General ledger drilldown.
- P&L management view.
- Balance sheet management view.
- Cash-flow management view.
- Mapping exception report.
