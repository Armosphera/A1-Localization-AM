# A1 Armsoft Source Mirror 0.11.0

**Status:** optional post-v1.0.0 development candidate; not production approved

**License:** LGPL-3.0-only

This package currently reads one exact, owner-approved Armsoft Accountant SQL
profile and builds an immutable raw mirror plus a normalized trace graph.
Armsoft remains
the source of truth. The package has no Armsoft write path and never creates or
updates native Odoo accounting, payment, bank, asset, valuation, or stock
records.

The owner has accepted a broader customer-selectable source design: certified
file import, this private SQL mirror, an Accountant 9 online REST candidate, or
an explicit hybrid control profile. The checksummed REST client now produces
immutable raw-page evidence and a privacy-minimized read bundle, while the
hybrid comparator requires exact named controls and rejects missing or
out-of-tolerance values. Complete online bundles can now be written to an
owner-only atomic inbox as deterministic gzip pages, a canonical manifest,
sorted SHA-256 checksums, and an Ed25519 signature. The inbox records but never
advances the proposed cursor and has no Odoo, source-SQL, mirror-projection,
MCP, or model execution path. A separate owner-local orchestration database may
advance only an acquisition cursor after that signed receipt exists. Both
candidates remain non-publishing. A separate owner-only application database
can now persist complete normalized staging cycles, including every dataset and
target-table disposition, exact row/content hashes, all deterministic issues,
and an append-only audit trail. It never advances a production cursor and is
not yet invoked automatically by the acquisition scheduler. A checksummed
mapping lock and independent
`VerifiedApiInboxStager` now reparse the signed original pages, recompute every
request, row, cursor, projection, and bundle digest, and classify all 13 REST
datasets. Five exact-identity datasets enter source-neutral candidate staging,
four summary datasets remain analytics-only controls, and four journal/line
datasets are quarantined because the API omits exact linkage keys. In hybrid
mode, `online_hybrid_reconciliation_lock.json` permits three globally proven
line bindings: customer-profile-mapped outbound invoice `rowId` to
`MTINVOICELIST.fROWID`, storage-input `rowId` to `MTINCOMELIST.fROWID`, and
material-movement `rowId` to `MTMOVELIST.fROWID`, all under the exact document
ISN. Retail-sale and transfer-invoice routes are additionally
profile-certifiable, but remain quarantined unless an owner-only mode-`0600`
route authority binds the exact customer product, edition, version, build,
numeric document type, admitted base/document profiles, hybrid and SQL
contracts, target table, and independent route-to-table evidence. This avoids
turning one customer's schema fact into a global Armsoft assumption.
The authoritative SQL graph must also supply at least one complete journal pair
identified by `(fBASE, fTRANS, fDBCR)`. A separate unfiltered REST transaction-
window multiset checks SQL journal controls without claiming REST row identity.
The current publication worker remains SQL-only until full source
reconciliation, runtime proof, and separate activation are certified. See
`docs/armsoft_connection_modes.md` and
`data/governance/armsoft_source_modes_v1.json`.

## Canonical journal handoff

`make armsoft-journal-export` converts only the latest fully reconciled,
published SQL-mirror snapshot into the CSV contract accepted by A1's external
finance staging wizard. It is customer-neutral: the operator supplies the
owner-only mirror database, exact profile ID, new private output directory,
and company currency. The exporter has no default customer path and never
opens an Armsoft connection itself.

Each row carries exact `fBASE`, `fTRANS`, both `fDBCR` sides, normalized entity
and lineage hashes, the exact document link, and the non-ambiguous partner and
analytic projection. A newer failed synchronization, a failed or missing
reconciliation, duplicate source identity, lossy multi-partner/dimension
projection, missing account/document lineage, existing output directory,
unsafe path, or malformed amount fails the entire export. It never produces a
partial accepted journal. Outputs are atomically published under an owner-only
directory as mode-`0600` CSV/receipt files; spreadsheet-formula prefixes are
escaped and counted. The handoff creates no native Odoo accounting records and
does not replace the immutable mirror or its trace APIs.

Version 0.10.0 added a separate, append-only hybrid trace candidate ledger. It
accepts no balances, journal amounts, or P&L projection from REST. A candidate
is created only after the complete unfiltered transaction window matches the
authoritative SQL entity set, the latest SQL publication and every SQL
reconciliation gate pass, the application cycle and all deterministic issues
re-verify, and every observed numeric document type has an explicit
customer-evidenced disposition. `exact-trace-required` types must resolve to
the exact SQL document, journal pair, and item-line identities;
`sql-journal-only` types remain visible in `unmapped_records` and require an
independent evidence hash. REST and SQL product/version labels are separately
bound in the owner-only policy so interface naming differences cannot weaken
exact customer identity. The mode-`0600` SQLite store is append-only and has a
candidate date cursor only. A later-certified backdated correction becomes the
active trace for that document while the profile cursor remains monotonic.
`sync_status`, `trace_document`, and `unmapped_records` expose bounded
owner-only diagnostics when `A1_ARMSOFT_HYBRID_TRACE_DB` is configured.

Version 0.11.0 adds the separate production trace handoff without weakening
that candidate boundary. A short-lived Ed25519 activation must bind the exact
current candidate, customer/company profile, A1 release tuple, connector
tuple, SQL and online activation receipts, document-type policy, complete
dual-source reconciliation, recovery proof, and scoped owner activation. Four
distinct mode-0600 gate files are semantically revalidated before signing and
again before use. The publisher shares the candidate SQLite database so it can
atomically reject a superseded candidate, append the trace publication, and
append a monotonic cursor event in one transaction. Backdated corrections are
publishable but cannot move the cursor backwards. Published documents contain
only the candidate's exact document, journal, and item-line keys and hashes;
the SQL mirror remains the sole financial source. No production receipt is
shipped, so the development package remains fail-closed until a customer
supplies every bound gate.

New customer profiles also pass the hash-locked
`profile_admission_policy.json` before source selection or activation. The
policy admits exact vendor-supported builds released within the rolling prior
two calendar years, or an explicit customer-specific legacy exception. Legacy
Accountant profiles are file/SQL only; they cannot use online or hybrid mode.
The resulting owner-only receipt is a short-lived certification candidate and
hard-codes production, publication, scheduling, source writes, and native Odoo
accounting writes to false. Source-selection schema v2 binds its policy,
request, canonical receipt, source identity, and exact adapter profile hashes;
SQL and online signed activation revalidate and sign that binding. Legacy v1 or
inferred selections cannot activate a production worker. See
`docs/runbooks/armsoft_profile_admission.md`.

The REST lock covers 13 vendor-documented read datasets: materials, services,
partners, storages, documents, transactions, account balances/turnover,
partner balances/transactions, material balances/operations, and received
items/services. It binds the official OpenAPI digest, exact method/path
allowlist, bounded pagination/retry limits, minimized fields, and strict master
and document identities. The API key is omitted from the version probe,
redacted from object representations and failures, and added only to an
allowlisted authenticated read request. New vendor response fields remain in
raw evidence but do not silently enter the application projection.

The separate `online_document_detail_lock.json` covers all eight documented
Accountant 9 document GET families. A mode-0600 customer profile must map each
exact numeric Armsoft document type to one approved route; unmapped types are
rejected without probing alternative endpoints. Invoice, retail-sale, storage-
input, transfer-invoice, materials-kitting, and materials-movement lines use
the vendor's system-defined `rowId` together with document ISN and collection
name. Payment orders remain header-only. Memorial-order transaction lines are
retained in signed raw evidence but quarantined because their public schema has
neither `rowId` nor `rowNumber`; amount and array position are never treated as
source identity. `VerifiedDocumentDetailStager` independently rebuilds the
normalized header and line projection from the signed raw response. This
hydration alone is still non-publishing. The hybrid reconciler may issue a
deterministic candidate trace certificate only when exact SQL document,
journal, raw-lineage, line-identity, cardinality, and value controls all pass.
It cannot update supplier balances, P&L, or native Odoo accounting.

`ImmutableApiInbox` accepts only closed, non-publishing API bundles whose raw
page and normalized-row hashes still match. It writes under a mode `0700`
owner-only root, creates all files as mode `0600`, verifies the complete bundle
against the signing key in a temporary directory, and only then exposes it with
an atomic rename. An existing identical bundle is idempotent; a reused identity
with different evidence, an unsafe mode or symlink, an extra file, a checksum
or signature mismatch, non-deterministic gzip, or an interrupted lock/partial
bundle fails closed. Crash artifacts are reported and never silently removed.

`OnlineSyncStateRepository` and `OnlineSyncRunner` add a durable request ledger,
idempotency keys, one active lease per profile/dataset, heartbeat fencing,
bounded retry backoff, immutable value-free audit events, overlap-window
planning, and periodic/explicit full refreshes. They advance only a named
`online_acquisition_cursor` after `ImmutableApiInbox.publish()` has completed
and the exact request/plan/profile hashes still match. A fetch, inbox,
validation, lease, or profile failure leaves that cursor unchanged. This cursor
tracks source receipt coverage; it is not a reporting/publication cursor.

`enqueue_daily_online_pipeline_from_env` and the packaged systemd units provide
a disabled-by-default acquisition and application-staging scheduler. Its daily
enqueuer is network-isolated and does not load the API key. It binds one durable
application request to the exact acquisition request ID for every enabled
dataset. A separate short-lived outbound worker claims one acquisition request,
then reads the key and signing key from owner-only files. A third worker has no
network access and no API-secret dependency; it waits for the complete signed
set, independently re-verifies every raw page, and persists the exact staging
cycle. The packaged services require both an explicit activation marker and a
current Ed25519-signed, exact-profile acquisition-and-staging receipt before
any process starts. That receipt binds the product/edition/version/build, profile,
selection, schedule, full signed-inbox baseline, current A1 successor tuple,
connector tree, Linux lock, entitlement, read-only principal, H5, secret store,
native Linux, and owner activation evidence. Every preflight re-opens the
immutable bundle and verifies its bound public key, manifest, checksums,
signature, page/row counts, cursor, and receive-audit fingerprint. The
scheduler still cannot create a production projection, advance a production
cursor, or mark data publication-eligible.
`scripts/armsoft_online_activation.py readiness` reports stable production
blockers; API-only publication remains blocked on exact journal and line
identities. Hybrid has document-level exact linkage for three globally proven
routes and an exact-version authority mechanism for retail sale and transfer
invoice. No packaged customer authority is enabled, and full customer
source-to-A1 reconciliation, the production cursor, and reporting activation
remain blocked.

`VerifiedApiInboxStager` accepts only a signature-verified bundle with all raw
pages present and an exact customer profile binding. It independently verifies
pagination completion, request hashes, strict JSON, row schemas, source
identities, minimized content hashes, proposed cursors, and the complete API
bundle digest. `online_mapping_lock.json` inventories every REST dataset and
all 18 SQL trace tables. `documents`, `materials`, `partners`, `services`, and
`storages` produce source-neutral candidate fields; they do not create SQL
mirror or Odoo rows. Balance/turnover reports are controls only. Transactions,
partner transactions, material operations, and received item/service rows are
quarantined with stable issues until exact `fBASE`/`fTRANS`/`fDBCR` or source
line identities are available. The stager is deterministic and has no
persistence, publication, source-write, Odoo, MCP, or model path; scheduling is
confined to the separate acquisition and no-network staging workers.
`assess_dataset_set()` additionally checks exact partner, material, service,
and storage references across supplied dataset bundles, reports missing or
ambiguous directory rows with stable fingerprints, and records incomplete
enabled-dataset coverage. It is explicitly not a financial reconciliation gate
and can never mark a bundle publication-eligible.

`OnlineApplicationRepository` is the restart-safe application-plane boundary
for those results. It stores one immutable cycle for one exact profile, date,
mapping lock, and signed evidence set in a mode-`0600` SQLite database under an
owner-only directory. Every cycle inventories all 13 REST datasets and all 18
trace tables; enabled datasets without signed evidence are `rejected`, disabled
datasets are `excluded`, and unresolved rows retain every stable issue rather
than collapsing to one error. Replaying identical evidence is idempotent;
profile drift, evidence aliases, cycle-ID reuse, payload drift, symlinks, or
unsafe permissions fail closed. Bounded `coverage()` and `unmapped_records()`
queries expose only governed staging metadata and identities. The store has no
Armsoft network client, Odoo model access, financial publication path, or
production/reporting cursor. Its `validated_nonpublishing` state means only
that signed evidence and source-reference controls passed; financial
reconciliation remains a separate mandatory gate.

`OnlineApplicationQueueRepository` and `OnlineApplicationPipelineRunner` close
the acquisition-to-staging handoff without merging the two trust planes. The
mode-`0600` queue stores only profile, contract, request, and receipt identities.
Waiting for incomplete acquisition evidence does not consume a staging retry;
terminal acquisition failures remain visible. Once every exact request is
`received`, a fenced lease starts, the signed inbox is reconstructed again, and
the application cycle is appended. If the process stops after that append but
before queue completion, the next attempt replays the same deterministic cycle
and records the existing receipt rather than duplicating rows. Neither queue nor
worker can advance a production/reporting cursor or make a cycle publishable.

The worker has a source-neutral extractor seam and an owner-only, secret-free
selection profile. New configurations bind the selected mode and adapter to the
SHA-256 of the exact adapter profile through
`A1_ARMSOFT_SOURCE_SELECTION_FILE`; legacy configurations without that variable
remain explicitly inferred as `database_mirror`. Run
`python3 -m a1_armsoft_mirror --source-mode-status` to obtain deterministic
availability and denial reasons without loading credentials. Only the SQL
database-mirror adapter is accepted by this worker today.

The checksummed contract imports the minimum fields from 18 tables and records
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
- `MTINVOICELIST` outbound lines are count- and lineage-reconciled under exact
  `(fISN, fROWID)` identities. They are operational trace evidence only and do
  not contribute to journal, payable, P&L, received-invoice, or product-total
  controls.
- Paired journals preserve debit and credit currency identities and currency
  amounts separately. `fCURSUMM` is a side amount, not a shared journal-pair
  control; when both sides identify the same currency, unequal side amounts
  remain blocking.
- `RECEIVEDTAXINVOICELIST` line arithmetic permits at most `0.50` AMD between
  component arithmetic and the authoritative whole-AMD `fTOTALSUM`. The source
  total is never rewritten, and all publication-level source-to-mirror totals
  still require exact equality.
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
- Armsoft's official document contract defines state `2` as registered and
  state `99` as deleted. Deleted rows and their children remain exact historical
  evidence but carry `financial_reporting_eligible=false`. A missing partner
  master on a deleted document is retained as an unresolved source ID with no
  fabricated `partner_key`; the same condition on an active document still
  blocks. Any journal attached to a state other than `2` blocks publication.
  See the official [Accountant document-state contract](https://online.armsoft.am/acc7/rest_api_retailsale.htm).

## Runtime

The optional SQL runtime requires the exact dependency in `requirements.lock`.
Configuration and credentials are separate owner-only JSON files; both are
outside Git. `SqlSourceProfile` binds the customer, exact visible product and
version, source-database identity hash, and physical imported-schema hash.
The production SQL principal receives database `VIEW DEFINITION`, object-level
`SELECT` on the 18 imported tables only, and no database-wide `SELECT` or row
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
control with all nine gate-evidence files, including the exact profile-admission
request and receipt, the trusted connector-release public key, exact
distribution root, and a valid principal receipt. After
that publication, scheduled and manually enqueued requests both require the
signed activation receipt. Restore-lab work uses direct controlled lab tooling,
not the production worker entry point.

Each customer and each Armsoft product/version/build/schema tuple needs its own
profile, read-only source proof, reconciliation baseline, H5 decision, and
signed connector release. No nearest-version fallback exists.
