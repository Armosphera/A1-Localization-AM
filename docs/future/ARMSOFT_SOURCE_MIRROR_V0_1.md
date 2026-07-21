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

## Selectable source modes

The owner accepted customer-selectable Armsoft intake on 17 July 2026. The
current implementation is the private read-only SQL `database_mirror`; the
existing certified export path remains `file_import`. `online_api` for
Accountant 9 REST and an explicit `hybrid` API-plus-control-snapshot mode are
approved implementation work, not production claims. Every adapter must feed
this same immutable mirror/reconciliation contract, and switching mode requires
a new profile and full baseline. Accountant 7 SOAP is blocked for new
production activation because its vendor support ended on 1 January 2026. See
[`armsoft_connection_modes.md`](../armsoft_connection_modes.md).

The Accountant 9 candidate now includes a model-independent application-plane
inbox. It writes original API pages as deterministic gzip, binds them and the
minimized projection digest to a canonical manifest and sorted checksums, signs
the bundle with Ed25519, verifies the temporary tree, and exposes it only by an
atomic rename. This closes durable source receipt, not synchronization: the
inbox cannot advance a production cursor, create a mirror projection, enqueue
work, or publish reports. Those steps remain blocked on exact customer mapping
and source-to-A1 reconciliation.

A checksummed `online_mapping_lock.json` and `VerifiedApiInboxStager` now close
the next verification step without weakening that boundary. The stager reparses
the signed original pages and independently recomputes request hashes,
pagination, minimized rows, exact identities, cursors, projection digest, and
the complete API bundle digest. It inventories all 13 REST datasets and all 18
SQL trace tables: five exact-identity directories/documents are source-neutral
staging candidates, four summaries are analytics-only controls, and four
journal/line reports are quarantined because they omit exact
`fBASE`/`fTRANS`/`fDBCR` or line-number identities. No candidate is a mirror or
Odoo projection, and amount/date/document-number inference remains forbidden.

The local online runner now has a separate receipt-only acquisition state. It
persists idempotent requests, bounded retries/backoff, one fenced lease per
profile/dataset, exact parameter and bundle hashes, overlap-window planning,
periodic/explicit full refreshes, and immutable audit events. Only a fully
signed inbox bundle can advance this acquisition cursor. It never indicates
that normalized data reconciled or became reportable; the production cursor
and all production projections remain absent.

The runner is packaged as a disabled-by-default three-process systemd runtime.
The daily enqueuer is network-isolated and does not read the API secret; the
short-lived outbound worker reads the owner-only key only after a queued claim;
the network-disabled application worker reads no API secret and consumes only
the exact complete signed request set. All require an explicit customer
activation marker and signed acquisition-and-staging receipt. This closes deterministic
acquisition-to-append-only-staging orchestration, not publication or production
synchronization.

## Imported source surface

The checksummed contract imports 18 minimized tables:

| Domain | Tables |
|---|---|
| Balances and accounts | `ACCREST`, `CHARTOFACC`, `CURR` |
| Journals and documents | `DOCUMENTS`, `ENTRIES` |
| Counterparties | `PARTNERS`, `PARTIES` |
| Product and service directories | `MATERIALS`, `SERVICES`, `QNTUNIT` |
| Received and outbound documents | `RECEIVEDTAXINVOICELIST`, `RECEIVEDSERVICELIST`, `MTINVOICELIST` |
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
- outbound invoice line: `(fISN, fROWID)`, retaining `fROWNUM` as a secondary
  control;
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

### Historical deleted documents

Armsoft's official Accountant API defines document state `2` as registered and
state `99` as deleted. Its product documentation also states that deleted and
draft documents do not participate in accounting. A1 therefore preserves
deleted documents and their exact child rows for audit/trace use while marking
them `financial_reporting_eligible=false`.

If a state-`99` document references a partner master that is no longer present,
A1 retains the exact `source_partner_id`, sets `partner_key=null`, records
`partner_resolution=deleted_master_missing`, and emits a warning. It does not
copy the inline name into the partner directory or borrow a partner from a
parent document. Missing masters on non-deleted documents remain blocking, as
does any journal whose exact source document is not in registered state `2`.
The `financial_reporting_eligibility` reconciliation gate verifies the status
on every document-linked entity before publication.

Sources: [Armsoft Accountant REST document states](https://online.armsoft.am/acc7/rest_api_retailsale.htm)
and [Armsoft treatment of draft/deleted documents](https://online.armsoft.am/acc7/shortlifeitems_journals_documents.htm).

## Incremental algorithm

1. Claim one durable request under an atomic lease.
2. Open an approved SQL connection with `ApplicationIntent=ReadOnly` and prove
   database/principal permissions before reading business rows. Any inherited
   database role, including `db_datareader` or a custom role, fails closed.
3. Start a serializable transaction, inventory every table through metadata,
   exact-count only the 18 imported tables, and verify the full physical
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
- side-specific debit/credit currency identities and currency amounts, with an
  exact equality requirement when both sides use the same currency;
- supplier/account/currency balance totals;
- every opening balance plus journal delta to current balance dimension;
- received-invoice totals;
- product/service line totals;
- exact outbound-invoice `(fISN, fROWID)` cardinality and immutable lineage,
  without adding outbound rows to journal, payable, P&L, received-invoice, or
  product-total controls;
- document linkage cardinality;
- exact financial-reporting eligibility for each document and linked child,
  where only registered source state `2` is eligible.

Tolerance is zero for these source-mirror controls. Separately, the received-
tax-invoice normalizer permits at most `0.50` AMD between line-component
arithmetic and the authoritative whole-AMD `fTOTALSUM`; it retains that source
total unchanged, and the exact publication gates reconcile against it. A
failed gate quarantines the new run and leaves the prior publication current.
No new P&L or other report projection may use a quarantined snapshot.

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
