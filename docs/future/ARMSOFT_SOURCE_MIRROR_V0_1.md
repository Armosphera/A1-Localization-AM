# Armsoft Source Mirror and Traceability v0.1

**Status:** optional post-v1.0.0 development candidate; production activation is
not approved

**Components:** `a1_armsoft_mirror` `0.1.0`, `a1_armsoft_mcp` `0.1.0`, and
`a1_suite_armsoft_trace` `19.0.0.1.0`

## Purpose

The source mirror answers operational finance questions without turning Odoo
into a second accounting system. Armsoft remains authoritative. A1 retains
immutable raw row versions, publishes a normalized read graph only after exact
reconciliation, and exposes drill-down from a payable balance to the paired
journal, business document, received invoice, purchased item/service,
quantity, unit price, unit, and warehouse history.

`ACCREST` is an account/partner/analytic/currency balance, not an Armsoft
open-item allocation. A balance drill therefore includes only journals in that
exact dimension and proves their signed net against the source balance. It does
not select an invoice merely because its amount happens to equal the balance.
Users can then open any exact `fBASE`/`fTRANS` journal document, including a
received invoice and its `fISN`/`fROWNUM` product lines.

The mirror is independently versioned and is absent from the signed v1.0.0 graph.
It never writes Armsoft and never creates native Odoo accounting, payment,
bank, asset, valuation, stock quant, or stock-move records.

## Imported source surface

The checksummed contract imports 17 minimized tables:

| Domain | Tables |
|---|---|
| Balances and accounts | `ACCREST`, `CHARTOFACC`, `CURR` |
| Journals and documents | `DOCUMENTS`, `ENTRIES` |
| Counterparties | `PARTNERS`, `PARTIES` |
| Product and service directories | `MATERIALS`, `SERVICES`, `QNTUNIT` |
| Received documents | `RECEIVEDTAXINVOICELIST`, `RECEIVEDSERVICELIST` |
| Material trace | `MTHI`, `MTINCOMELIST`, `MTMOVELIST`, `STORAGE`, `LOCATIONS` |

Every table in the observed populated source inventory also has one of
`staged`, `analytics-only`, `excluded`, or `rejected` plus an exact reason in
`contract_lock.json`. An unknown populated table becomes `requires-review` and
blocks publication. Unknown empty tables remain visible in run inventory but
do not invent a row schema. `unmapped_records` returns every populated
non-imported disposition, including deliberate exclusions, so omission cannot
be silent.

## Exact identity and lineage

No amount, caption, date, or nearest match is a relationship key. Important
source identities include:

- document: `DOCUMENTS.fISN`;
- raw journal side: `(ENTRIES.fBASE, fTRANS, fDBCR)`;
- logical paired journal: `(fBASE, fTRANS)` with exact sides `{0, 1}`;
- partner: `PARTNERS.fPARTID`;
- material/service: `fMTID` / `fSERVID`;
- received invoice line: `(fISN, fROWNUM)`;
- material receipt/movement line: `(fISN, fROWID)`, retaining `fROWNUM` as a
  secondary ambiguity control;
- material history: `(fBASE, fTRANS, fROWID, fDBCR)`;
- lot/party: `(fPARTYBASE, fPARTYROW)`;
- unit: catalog `MATERIALS/SERVICES.fUNIT = QNTUNIT.fCODE`. The numeric
  `QNTUNIT.fUNITID` is retained as evidence but is not unique and is never the
  join key.

Every normalized entity carries the source table, identity hash, and content
hash of its immutable raw versions. Source values remain available and are
never replaced by translated labels. Optional English, Armenian, and Russian
display labels live in a separate owner-only catalog and apply only while the
normalized entity content hash is unchanged.

## Incremental algorithm

1. Claim one durable request under an atomic lease.
2. Open an approved SQL connection with `ApplicationIntent=ReadOnly` and prove
   database/principal permissions before reading business rows. Any inherited
   database role, including `db_datareader` or a custom role, fails closed.
3. Start a serializable transaction, inventory every table through metadata,
   exact-count only the 17 imported tables, and verify the full physical
   imported-schema hash. Production rejects database-wide `SELECT` and any
   row access to non-imported tables.
4. Read `fTS` tables from the persisted rowversion cursor inclusively and
   record the configured 24-hour overlap window. The `fTS >= cursor` boundary
   makes replay idempotent, while rowversion catches corrections regardless of
   business date. Compare the projected exact identity set to the
   transaction-consistent `COUNT_BIG(*)`; any deletion or identity change
   automatically falls back to a full read in the same source transaction.
5. Read child and journal tables without an independently proven change token
   as complete snapshots on every run. This detects corrections, deletions,
   and backdated changes without trusting a parent timestamp side effect.
6. Hash and append raw versions; overlay them on the last publication without
   changing accepted versions.
7. Normalize exact-key entities and emit all deterministic issues for each
   source row. Issue fingerprints include profile, source identity, rule,
   field, expectation, and evidence.
8. Reconcile. Publish current pointers and cursors in one transaction only if
   every blocking issue and gate is clear.
9. Roll back the SQL source transaction and close it. A partial failure retains
   forensic staged versions but leaves publication and cursors unchanged.
10. Retry at most three times, binding each replacement run through
    `retry_of`. Expired leases are safely reclaimed.

## Publication gates

A publication requires exact equality for:

- exact imported-table row counts and metadata-only non-imported inventory
  counts (the latter classify coverage and are not financial controls);
- journal debit and credit totals;
- two-sided journal cardinality;
- supplier/account/currency balance totals;
- every opening balance plus journal delta to current balance dimension;
- received-invoice totals;
- product/service line totals;
- document linkage cardinality.

Tolerance is zero for these source-mirror controls. A failed gate quarantines
the new run and leaves the prior publication current. No new P&L or other
report projection may use a quarantined snapshot.

## Owner control and UI

MCP exposes exactly five stdio tools: `sync_status`, explicit enqueue-only
`sync_now`, `trace_document`, `reconcile`, and `unmapped_records`. The local
Odoo UI uses a bounded Unix-domain gateway and additionally requests curated
supplier balances and supplier traces. Every call is bound to the authenticated
Odoo actor and configured company and is written to an append-only, value-safe
audit log.

The Odoo app requires the explicit `Armsoft Trace Owner` group; A1 administrator
membership does not imply it. It renders supplier payables, the exact journal
and document chain, received lines, and warehouse history without persisting
source values in Odoo. The balance view states its dimensional trace basis and
whether `credit - debit - opening balance` reconciles to the source amount owed;
it never labels the result as an open-item allocation. A visible document
number is only a search label: if multiple `DOCUMENTS.fISN` rows share it, even
within one linked chain, the user must select the exact source `fISN`.

## Activation boundary

The private owner-authorized restore-lab proof and pinned ODBC incremental
proof are retained only under ignored owner-only evidence. They do not certify
another customer. Contract-bound principal provisioning and value-free live
receipt tooling are implemented, but no customer production-principal receipt
is claimed. Production daily synchronization remains disabled until that live
customer-specific proof, exact version/schema profile, SQL rights, production
H5, native Linux runtime, Armenian/Russian H2, and signed connector tuple all
pass. Those gates must be bound into a current Ed25519-signed activation
receipt. Activation schema v2 semantically validates each profile-bound
evidence type, the exact bilingual catalog decision set, the customer-native
Linux controls, and a release tuple signed by the separately installed
connector-release public key; generic Linux matrix receipts and arbitrary
hash-only placeholders are rejected. The daily scheduler verifies the receipt,
all owner-only evidence hashes, the immutable full-reconciliation baseline, and
the current
publication; the environment approval flag cannot enable scheduling by itself.
See the operations runbook and
`release/armsoft_mirror_development.yml`.
