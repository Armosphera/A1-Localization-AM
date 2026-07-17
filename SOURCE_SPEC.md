# Armsoft External-Finance Source Specification

**Spec version:** `0.2-development`

**Source of truth:** an approved Armsoft backup or a customer-specific,
least-privilege, read-only SQL extraction.

**A1 boundary:** immutable source evidence and normalized reporting/trace
projections only. A1 never writes Armsoft and never creates native Odoo
accounting, payment, bank, asset, stock-valuation, or stock-quant records.

## Two intake lanes

The existing `a1_armsoft_import` file lane remains the canonical daily-journal
intake for external-finance reporting. Its accepted batches and ledger rows are
immutable and are not backfilled by the source mirror.

The optional `a1_armsoft_mirror` lane adds source-document and item
traceability. It stores append-only raw row versions in an owner-only local
database, builds a normalized read graph, and publishes current pointers only
after all validation and reconciliation gates pass.

## Imported source surface

The checksummed contract at
`connectors/a1_armsoft_mirror/contract_lock.json` imports these 17 tables:

| Domain | Tables |
|---|---|
| Balances and accounts | `ACCREST`, `CHARTOFACC`, `CURR` |
| Journals and documents | `DOCUMENTS`, `ENTRIES` |
| Counterparties | `PARTNERS`, `PARTIES` |
| Products and services | `MATERIALS`, `SERVICES`, `QNTUNIT` |
| Received documents | `RECEIVEDTAXINVOICELIST`, `RECEIVEDSERVICELIST` |
| Material trace | `MTHI`, `MTINCOMELIST`, `MTMOVELIST`, `STORAGE`, `LOCATIONS` |

Every known populated source table has one explicit disposition: `imported`,
`staged`, `analytics-only`, `excluded`, or `rejected`, with a reason. A new
populated table becomes `requires-review` and blocks publication. Unknown
empty tables remain visible in the run inventory. No populated table may be
silently omitted.

## Identity and linkage

Relationships use exact source keys, never equal amounts, captions, or dates:

- document: `DOCUMENTS.fISN`;
- raw journal side: `(ENTRIES.fBASE, fTRANS, fDBCR)`;
- paired journal: `(fBASE, fTRANS)` with exactly one debit and one credit side;
- partner: `PARTNERS.fPARTID`;
- material/service: `fMTID` / `fSERVID`;
- received invoice line: `(fISN, fROWNUM)`;
- material movement line: `(fISN, fROWID)`, retaining `fROWNUM` as an
  ambiguity control;
- material history: `(fBASE, fTRANS, fROWID, fDBCR)`;
- unit: `MATERIALS/SERVICES.fUNIT = QNTUNIT.fCODE`.

Every normalized entity retains its source table, exact identity hash, content
hash, and raw-version references. Corrected source rows append new versions;
accepted evidence is never updated or deleted.

## Incremental synchronization

Tables with a verified `fTS` rowversion use an inclusive persisted cursor.
The inclusive boundary makes overlap replay idempotent. Journal and child
tables without an independent change token are read as complete snapshots on
every run so backdated corrections, identity changes, and deletions cannot be
missed. Row/content hashes suppress duplicate versions without rewriting prior
evidence.

A partial extraction, schema drift, source identity change, retry mismatch, or
expired reconciliation quarantines the candidate run. Publication and cursors
remain on the last green run. Retries are bounded and bind to the failed run
through `retry_of`.

## Publication gates

Publication requires exact source equality for:

- imported-table row counts and complete non-imported table inventory;
- journal debit and credit totals;
- paired-journal cardinality;
- supplier/account/currency balance dimensions;
- opening balance plus journal delta to current balance;
- received-invoice totals;
- product/service line totals;
- exact document-link cardinality.

A failed gate keeps all new P&L, statement, dashboard, and current-pointer
projections disabled. The prior green publication remains available.

## Owner controls

The local stdio MCP exposes `sync_status`, explicit enqueue-only `sync_now`,
`trace_document`, `reconcile`, and `unmapped_records`. The Odoo trace cockpit
uses a bounded Unix-domain gateway for supplier balances and the full chain:

```text
supplier -> payable balance -> paired journal -> document -> received invoice
         -> item/service line -> quantity -> unit -> price -> warehouse
```

Every request is owner-only, company-bound, bounded, value-safe in its audit
record, and denied when the local socket, profile, or permissions drift.

## Production activation

The component is independently versioned and not part of the signed `v1.0.0`
artifact. Daily customer synchronization remains disabled until the exact
customer product/version/schema profile, source rights, production data scope,
dedicated SQL principal proof, first full reconciliation, native Linux runtime,
Armenian/Russian review, and signed connector tuple all pass.
