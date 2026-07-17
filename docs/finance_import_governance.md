# Finance Import Governance

Conclusion: finance data in A1 Suite, built on Odoo Community 19 is accepted only through controlled daily journal import, validation, quarantine and immutable reporting-ledger projection. Odoo must not be used as the official accounting engine.

## Source of truth

The source of truth for official accounting is Armenian Software/Armsoft or the approved accounting package. A1/Odoo receives daily journal exports for reporting and analysis.

## Canonical import controls

- File hash must be unique.
- Debit and credit totals must balance.
- Account mappings must exist.
- Currency must be valid.
- Period must be open for reporting import or handled by reversal workflow.
- Invalid rows must be quarantined.
- Imported batch must be immutable.
- Ledger projection must be two-sided for paired debit/credit source rows.

## Review workflow

```text
source file
→ checksum
→ parse
→ validate
→ mapping check
→ quarantine or staged batch
→ immutable reporting ledger
→ tie-out report
```

## Correction workflow

Corrections must not overwrite an imported ledger line. Use a reversal or reimport policy with audit evidence:

1. mark original batch as reversed;
2. store reason and operator;
3. import corrected batch with new hash;
4. keep both source files and validation reports.

## UAT evidence

For each approved source format, collect:

- balanced file acceptance result;
- unbalanced file rejection result;
- duplicate file rejection result;
- missing mapping quarantine result;
- trial balance tie-out;
- finance reviewer sign-off.
