# A1 Armsoft Source Mirror 0.1.0

**Status:** optional post-v1.0.0 development candidate; not production approved

**License:** LGPL-3.0-only

This package reads one exact, owner-approved Armsoft Accountant SQL profile and
builds an immutable raw mirror plus a normalized trace graph. Armsoft remains
the source of truth. The package has no Armsoft write path and never creates or
updates native Odoo accounting, payment, bank, asset, valuation, or stock
records.

The checksummed contract imports the minimum fields from 17 tables and records
a disposition and reason for every other known populated table. Unknown
populated tables fail closed as `requires-review`. Exact source identities are
preserved for every raw version; accepted raw and normalized versions are
append-only. Only current pointers, cursors, leases, and request state are
mutable.

## Correctness model

- `fTS` rowversion drives incremental reads where the source exposes it. Each
  delta records the configured overlap window and re-reads the persisted token
  inclusively (`fTS >= cursor`), so replay is idempotent and a corrected row is
  retained as a new immutable content version regardless of its business date.
- A source cursor that moves backwards is rejected before publication; the
  customer/version/source tuple must be investigated and re-certified.
- Child/journal tables without an independently proven change token are read as
  complete daily snapshots. This safely detects corrections, deletions, and
  backdated changes without assuming a parent timestamp was updated.
- Every read uses a serializable transaction and is rolled back after the
  snapshot is assembled.
- A run is published only when inventory counts, normalized one-to-one row
  cardinalities, lineage, zero amount-only links, journal debit/credit totals,
  supplier balances, balance dimensions, invoice totals, product-line totals,
  exact invoice lines by `fISN` + `fROWNUM`, per-document invoice totals,
  per-document/item product totals, journal pairs, and document links all
  reconcile.
- Failed and quarantined runs never advance a current pointer or cursor.
- Retries retain immutable forensic evidence and bind the replacement run to
  the failed run through `retry_of`.
- One request may run per profile. A five-minute heartbeat renews the bounded
  lease, and publication is atomically fenced to the exact request attempt;
  expired or superseded workers cannot publish.
- Human-readable document numbers are search labels, not source identities. If
  more than one `DOCUMENTS.fISN` has the same number, lookup fails closed and
  the caller must select an exact `fISN`, even when those documents are linked.
- A selected payable dimension reconciles as `credit - debit - opening
  balance = amount owed`; the opening balance is never silently discarded.

## Runtime

The optional SQL runtime requires the exact dependency in `requirements.lock`.
Configuration and credentials are separate owner-only JSON files; both are
outside Git. `SqlSourceProfile` binds the customer, exact visible product and
version, source-database identity hash, and physical imported-schema hash.
The production SQL principal receives database `VIEW DEFINITION`, object-level
`SELECT` on the 17 imported tables only, and no database-wide `SELECT` or row
access to non-imported tables. It may not inherit any database role, including
`db_datareader`, or hold server/database/object write permissions. Complete
non-imported inventory uses catalog row counts; exact `COUNT_BIG`
reconciliation is limited to imported tables. The contract-bound provisioning
and value-free live proof commands are documented in the operations runbook.

```sh
python3 -m pip install -r connectors/a1_armsoft_mirror/requirements.txt
PYTHONPATH=connectors/a1_armsoft_mirror \
  python3 -m a1_armsoft_mirror --worker-once
```

Required worker variables are documented in
`packaging/systemd/a1-suite-armsoft-mirror.env.example`. Daily scheduling is a
separate enqueue-only action and remains disabled unless the operator sets
`A1_ARMSOFT_SCHEDULED_SYNC_APPROVED=true` and installs a current Ed25519-signed
activation receipt. Before signing, the issuer semantically validates the
profile-bound H5 and rights receipts, SQL-principal proof, customer native-Linux
receipt, exact bilingual H2 receipt, and Ed25519 connector-release tuple through
its separately installed trusted public key. Hashes alone or the generic Linux
engineering matrix are rejected. The receipt also binds the exact current
distribution tree and an immutable fully reconciled baseline; the scheduler
revalidates that baseline and the latest publication before every enqueue.

The production worker also fails closed. Before the first publication it runs
only under the one-time `A1_ARMSOFT_INITIAL_RECONCILIATION_APPROVED=true`
control with all seven gate-evidence files, the trusted connector-release public
key, exact distribution root, and a valid principal receipt. After
that publication, scheduled and manually enqueued requests both require the
signed activation receipt. Restore-lab work uses direct controlled lab tooling,
not the production worker entry point.

Each customer and each Armsoft product/version/build/schema tuple needs its own
profile, read-only source proof, reconciliation baseline, H5 decision, and
signed connector release. No nearest-version fallback exists.
