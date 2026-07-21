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
- The original attachment, normalized raw rows and deterministic validation
  issues must become immutable before validation.
- A canonical evidence seal must bind the source identity, attachment hash and
  complete normalized raw-row multiset. Validation, projection and
  supersession must verify the seal again under a row lock.
- Ledger projection must be two-sided for paired debit/credit source rows.

## Evidence lifecycle

The file importer creates the batch first, retains every parseable source row,
records every validation problem independently, and then seals the staged
evidence. Invalid dates, amounts, row identities, missing fields and parser
failures remain visible as quarantined evidence; they are never silently
dropped. Stable issue fingerprints bind the source-file hash, issue code,
source-row number and field name, so retries cannot multiply the same issue.

Normal users, administrators, `sudo`, imports and RPC context flags cannot
create raw rows directly or edit/delete/copy a batch, raw row, issue or source
attachment. The staging and validation code use an in-process object capability
that cannot be represented by an RPC value. Direct database writes remain an
out-of-band integrity violation and are detected by the next seal check.

The `19.0.1.4.0` migration seals historical batches and gives historical issues
stable identities. A non-fixture historical batch that no longer has its exact
source attachment receives an explicit legacy-evidence-gap marker. It remains
available for audit but cannot be validated, projected or superseded; operators
must re-stage the original source export as a new batch.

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

Corrections must not overwrite an imported ledger line. Use a corrected
re-import and controlled supersession with audit evidence:

1. stage, seal, validate and project the corrected source as a distinct batch;
2. reconcile the replacement projection completely;
3. supersede the original imported batch with a required reason and recorded
   owner/operator identity;
4. retain both source files, raw rows, issues and ledger projections forever;
5. exclude the superseded projection from reports without deleting any row.

## UAT evidence

For each approved source format, collect:

- balanced file acceptance result;
- unbalanced file rejection result;
- duplicate file rejection result;
- missing mapping quarantine result;
- trial balance tie-out;
- finance reviewer sign-off.
