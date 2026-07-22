# Armsoft Connection Modes

**Decision:** accepted product requirement, 17 July 2026

**Status:** file intake and private SQL mirror are implemented. The online API
client, disabled-by-default signed acquisition scheduler, exact-key hybrid
reconciler, and append-only trace-candidate ledger are implemented as
non-publishing candidates and are not production-enabled.

## Product Decision

Each customer chooses how A1 receives Armsoft data during onboarding. A1 first
probes the exact Armsoft product, edition, version/build, deployment, licensed
interfaces, and read permissions. The UI then shows only certified choices and
shows an exact reason beside every unavailable choice.

An Armsoft administrator may create the integration credential, but the
connector must run as a dedicated least-privilege user with read-only access.
A normal administrator credential is not an acceptable runtime credential. If
the installed Armsoft product cannot prove a read-only user boundary, online
mode remains unavailable for that customer.

Armsoft remains authoritative in every mode. No mode may write Armsoft or
create native Odoo accounting, payment, bank, asset, stock valuation, or stock
quantity evidence from imported history.

## Exact Product Admission

Every new customer profile first passes the hash-locked policy in
`connectors/a1_armsoft_mirror/profile_admission_policy.json`. A recent profile
must identify the exact product, edition, version, and build; bind the selected
adapter and its exact contract hash; prove a source release date within the
rolling prior two calendar years; and provide separate vendor-support,
entitlement, read-only, rights, and capability-probe evidence.

An older or no-longer-supported profile is not silently rejected or mapped to
the nearest version. It enters the explicit legacy path and requires its own
customer exception evidence. Legacy Accountant profiles may use only certified
`file_import` or `database_mirror`; `online_api` and `hybrid` remain blocked.
The known Accountant 7.3.33 build `R18 6C0E0755` follows this legacy path.

Admission produces a short-lived, value-free candidate receipt. It does not
activate credentials, networking, synchronization, scheduling, publication,
or production. Source-selection schema v2 now binds the exact policy, semantic
request, canonical receipt file, and source identity hashes. SQL and online
signed activation receipts revalidate those owner-only files and sign the exact
selection binding after the normal H5, rights, Linux, reconciliation, and
release-tuple gates pass. See
`docs/runbooks/armsoft_profile_admission.md`.

## Current Configuration

Today A1 has two independent source paths:

| Current path | Implementation | Behavior | Limitation |
|---|---|---|---|
| Certified file intake | `a1_armsoft_import` | An owner uploads or drops a certified export. A1 hashes, validates, quarantines, approves, and projects it into the external reporting ledger. | Freshness depends on the export/drop schedule. |
| Private database mirror | `a1_armsoft_mirror.ReadOnlySqlExtractor` | The worker connects to a private SQL Server source over ODBC with `ApplicationIntent=ReadOnly`, proves a dedicated object-scoped principal, performs incremental and correction-safe reads, and publishes only after full reconciliation. | The production worker is SQL-specific; the Odoo selector records a request but does not provision or activate a profile. |
| Supported online API acquisition | `OnlineSyncRunner` + `OnlineApplicationPipelineRunner` + `OnlineApplicationRepository` | A network-isolated timer binds idempotent daily acquisition requests to one exact staging request. A short-lived outbound worker fetches allowlisted datasets into the signed immutable inbox; a separate secret-free, network-disabled worker waits for the complete exact set, re-verifies it, and appends the normalized staging cycle. A customer-bound hydrator can fetch one approved document by exact ISN and preserve its header and system-identified lines. Every path remains signed and non-publishing. | Financial reconciliation publication, the production/reporting cursor, and full customer activation are absent. |
| Exact hybrid trace candidate | `reconcile_hybrid_document` + `build_hybrid_trace_projection` + `HybridTraceProjectionRepository` | Signed REST detail evidence is checked against the authoritative SQL-normalized document, complete journal pair, raw lineage, exact numeric customer document-type route, and exact line row ID. Only after the latest SQL publication and every SQL reconciliation gate pass may a complete, append-only trace candidate be recorded. | Every observed document type needs an owner-only customer policy disposition. The ledger is trace-only, exposes no financial amount projection or production cursor, and cannot activate publication. |

The current SQL worker is configured through owner-only files referenced by:

```text
A1_ARMSOFT_SOURCE_SELECTION_FILE (required for certification and activation)
A1_ARMSOFT_PROFILE_ADMISSION_REQUEST
A1_ARMSOFT_PROFILE_ADMISSION_RECEIPT
A1_ARMSOFT_PROFILE_FILE
A1_ARMSOFT_ODBC_SECRET
A1_ARMSOFT_MIRROR_DB
A1_ARMSOFT_HYBRID_TRACE_DB (optional owner-only nonpublishing diagnostics)
A1_ARMSOFT_WORKER_ACTOR
```

No credential is stored in Odoo or Git. The existing MCP and Odoo trace cockpit
query only the reconciled local mirror and do not connect to Armsoft directly.

The owner-facing Armsoft trace action now includes a **Connection** tab with
all four governed modes. It reads capability status through the owner-only Unix
gateway and may record one explicit, idempotent, immutable mode request. That
request never stores a credential, changes the active source profile, advances
a cursor, starts synchronization, or performs an automatic cutover. When the
gateway is unavailable, all request buttons remain disabled. An operator must
still create a new customer profile, bind its exact version/build and adapter
hashes, prove the read-only boundary, complete a full baseline reconciliation,
and sign activation evidence before a schedule can run.

The secret-free source-selection schema v2 binds `mode`, `adapter_id`,
`profile_generation`, and the SHA-256 of the exact adapter profile to the
admission policy, request, receipt, and exact source identity. Existing
deployments that omit the selection file still resolve to `database_mirror`
for migration and lab compatibility, but that inferred path and explicit v1
selections are rejected by initial-reconciliation and signed-activation
boundaries. New deployments copy
`packaging/systemd/a1-suite-armsoft-source-selection.example.json` into the
owner-only configuration store, set mode `0600`, replace the profile identity
and digest, and reference it from the environment. The selection file contains
no password or API key.

Before creating that selection for a new profile, an operator generates the
separate admission receipt from an owner-only canonical request:

```sh
PYTHONPATH=connectors/a1_armsoft_mirror \
  python3 -m a1_armsoft_mirror \
    --admit-profile /absolute/private/path/profile-admission-request.json \
    --admission-output /absolute/private/path/profile-admission-receipt.json
```

Both files must live in an owner-only directory and use mode `0600`. Copy their
exact bindings into the v2 source selection while the receipt is valid. The
output prints only candidate state and hashes, never a raw customer profile ID.

Operators can inspect implementation availability without loading a profile or
credential:

```sh
PYTHONPATH=connectors/a1_armsoft_mirror \
  python3 -m a1_armsoft_mirror --source-mode-status
```

The status command currently reports only `database_mirror` as supported by
the mirror publication worker. File import uses its existing separate intake
runtime. Online API has a tested acquisition scheduler and hybrid has tested
exact-key document linkage plus transaction controls, but both return stable
unavailable reasons until customer
certification and a reconciled application projection exist.

## Static Backup Pilot Qualification

An owner-approved `.asb` or SQL backup is handled in a customer-isolated
private namespace with its own hashes, restore volume, source profile, source
selection, mirror database, and gate evidence. It can qualify secure file
intake and a read-only restored `database_mirror` route. It cannot prove an
`online_api` entitlement, endpoint contract, credential scope, or network
boundary; those require a separately approved live capability probe.

The first restored sync must inventory every physical source table. Any
populated table absent from the certified contract is reported as
`requires-review`, quarantines the run, and leaves publications and cursors
unchanged. Customer-specific profiles and evidence remain outside Git, and no
schema or disposition learned from one customer is silently applied to
another.

## Target Selectable Modes

The machine-readable contract is
`data/governance/armsoft_source_modes_v1.json`.

| Mode | Customer experience | Best fit | Current status |
|---|---|---|---|
| `file_import` | Import an approved Armsoft XLSX/XML/other certified export manually or through a watched private inbox. | Any version with a certified export contract; disconnected sites. | Implemented. |
| `database_mirror` | A1 regularly reads the customer-private Armsoft database with a dedicated read-only SQL principal. | Accountant 7/on-premise and exact certified schemas. | Implemented development candidate; customer certification required. |
| `online_api` | A1 regularly pulls approved reports/directories through a vendor-supported API using a dedicated Armsoft user/key. | Accountant 9 cloud REST and future certified APIs. | Signed non-publishing acquisition candidate; customer entitlement and runtime evidence are required, while production mapping and reconciliation remain blocked. |
| `hybrid` | Frequent online API pulls are checked against a separately certified SQL mirror or export control snapshot. | Customers needing low latency plus a stronger periodic tie-out. | Exact-key candidate plus a signed, append-only trace publication/cursor layer. All observed document types must be explicitly exact-trace or customer-evidenced SQL-journal-only. No customer activation receipt is shipped, so dual-source certification, customer Linux/rights/H5/recovery evidence, and scoped activation remain blocked. |

The table describes adapter capability, not automatic version compatibility.
Each customer and exact build must pass profile admission and the downstream
customer certification gates. A1 has no nearest-version fallback.

Accountant 9 officially documents a REST API key created by an administrator
and bound to a selected Armsoft user. Some read/report calls use `POST`, so A1
will enforce an exact method-and-path allowlist rather than a simplistic
GET-only rule. The key lives only in the connector sidecar secret store.

Accountant 7's SOAP service authenticates with an Armsoft username/password,
but Armsoft states that support and maintenance ended on 1 January 2026. It is
therefore blocked for new A1 production activations. An existing Accountant
7.3.33 customer uses certified SQL/file mode unless Armsoft supplies a current
supported interface and written entitlement.

Official references:

- [Accountant 9 REST general information](https://online.armsoft.am/acc7/rest_api_general_info.htm)
- [Accountant 9 API-key setup](https://online.armsoft.am/acc7/rest_api_getting_key.htm)
- [Accountant 7 SOAP service and deprecation](https://online.armsoft.am/acc7/web-service.htm)

## Target Architecture

```text
Customer-selected certified source adapter
  |-- file_import: approved export or private inbox
  |-- database_mirror: private read-only ODBC
  |-- online_api: outbound HTTPS to exact API allowlist
  `-- hybrid: online API plus independent control snapshot
                         |
                         v
              Immutable extraction bundle
                         |
                         v
       immutable normalized application staging
                         |
                         v
       validation -> quarantine -> reconciliation
                         |
                    pass only
             +-----------+-----------+
             |                       |
             v                       v
 authoritative SQL finance     REST-to-SQL trace-only
 mirror and reports            candidate ledger
             |                       |
             +-----------+-----------+
                         v
              Odoo trace UI / reports / MCP
```

All adapters must produce the same source-neutral extraction envelope: exact
profile and contract identities, immutable original pages/rows, source keys,
content hashes, cursors, inventory, row counts, financial totals, retry
lineage, and reconciliation evidence. An adapter may not bypass quarantine or
publish directly to reports.

## Online Candidate Checkpoint

`a1_armsoft_mirror.AccountantApiClient` is bound to
`connectors/a1_armsoft_mirror/online_contract_lock.json` and the exact public
OpenAPI SHA-256 recorded there. It exposes only 13 read datasets and cannot
express directory/document create, update, or delete calls. The client:

- probes `/api/Version` without a credential and requires an exact profile match;
- sends `apiKey` only to the locked authenticated read paths;
- requests at most 1,000 rows while accepting no more than 5,000 response rows
  to cover the vendor's conflicting general-limit and pagination guidance;
  responses, pages, total rows, timeouts, retry counts, and sequential rate
  limiting remain bounded;
- preserves original response bytes and hashes while projecting only approved
  fields; partner contact, identity-document, employee, user, and address data
  are omitted from the application projection;
- tolerates additive vendor fields only in raw evidence, while missing required
  fields, duplicate master/document identities, changed pagination IDs,
  malformed JSON, and partial pagination fail closed;
- explicitly closes pagination sessions, including after a mid-stream error;
- plans overlap-window incremental reads and requires periodic full controls
  for changes older than that overlap.

Every returned `ApiDatasetBundle` is stamped `publication_eligible=false`.
`a1_armsoft_mirror.ImmutableApiInbox` now persists a complete bundle as:

```text
<bundle-id>/
  manifest.json
  pages/000001.json.gz
  ...
  checksums.sha256
  manifest.ed25519
```

Pages use deterministic gzip. The canonical manifest binds the exact customer
profile, company code, product/edition/version/build, dataset, endpoint/window,
contract and OpenAPI hashes, page/row counts, raw-page identities, minimized
projection digest, proposed cursor, and safety controls. Files are owner-only;
the complete temporary bundle is checksum- and Ed25519-verified before one
atomic rename. Duplicate publication of the same content is idempotent, while
identity reuse, partials, unsafe modes, symlinks, extra files, signature drift,
and decompression bounds fail closed. Crash remnants remain visible for
forensic disposition.

The inbox is still an evidence boundary, not a publication mechanism. It does
not create the PostgreSQL/Odoo staging projection, call MCP, run a language
model, or publish reporting and P&L data.

The optional `OnlineApplicationRepository` supplies the persistent local
application-plane boundary without changing that rule. It is a separate
owner-only mode-`0600` SQLite store, not the acquisition request database and
not the SQL publication mirror. One cycle is bound to the exact profile,
through-date, online/SQL/mapping contract hashes, and immutable signed-bundle
set. It atomically retains normalized records, all issues on each source row,
all 13 dataset dispositions, all 18 target-table dispositions, and collection
integrity hashes. Identical replay returns the existing cycle; changed evidence
under an existing cycle ID, profile drift, incomplete enabled datasets, or
unsupported linkage stays quarantined. Its bounded coverage and unmapped
queries expose reasons without returning unrestricted raw pages.

`OnlineApplicationQueueRepository` binds each daily application request to the
exact acquisition request ID for every enabled dataset and to the exact online,
mapping, SQL-mirror, and profile hashes. Incomplete acquisition remains in a
durable waiting state without consuming a staging retry. A terminal source
failure is exposed with a stable fingerprint. When the set is complete,
`OnlineApplicationPipelineRunner` takes a fenced lease, independently verifies
the signed inbox again, and appends the cycle. It has no network route and does
not load `A1_ARMSOFT_API_KEY_SECRET`. A crash after the append replays the same
deterministic cycle and completes the existing request without duplicate rows.

`validated_nonpublishing` is deliberately not a completion or accounting
status. It means only that the supplied signed dataset set is complete for the
profile and its exact source-reference controls have no blocking issue. The
repository hard-codes `financial_reconciliation_eligible=false`,
`publication_eligible=false`, and `production_cursor_advanced=false`. Wiring
the acquisition worker to this store is complete; source-to-A1 financial
reconciliation and a separately fenced production cursor remain future
certified steps.

The independent `VerifiedApiInboxStager` is the next fail-closed boundary. It
requires the verified raw pages and exact customer profile, then recomputes the
page/session sequence, request hashes, minimized rows, business identities,
cursor, projection digest, and complete signed API-bundle digest. Its behavior
is locked by `connectors/a1_armsoft_mirror/online_mapping_lock.json`:

| Disposition | REST datasets | Current use |
|---|---|---|
| `staged` | `documents`, `materials`, `partners`, `services`, `storages` | Exact-identity, source-neutral candidates only; no SQL/Odoo projection. |
| `analytics-only` | account balances/turnover, material balances, partner balances | Reconciliation controls; never source transactions. |
| `requires-review` | transactions, partner transactions, material operations, received items/services | Every row is quarantined with stable issues for missing exact journal or line keys. |

The same mapping lock inventories all 18 SQL trace tables. In particular, the
REST transaction reports do not expose the certified SQL identity
`(fBASE, fTRANS, fDBCR)`, and received item/service reports do not expose an
exact `fROWNUM` plus typed material/service identity. Dates, document numbers,
amounts, and captions are never used as substitutes. This is why verified
staging can be present while mirror projection and reporting remain disabled.
An assessment over a set of staged bundles also checks exact partner, material,
service, and storage references and reports missing enabled datasets. It never
coerces identifiers, and its pass flag covers reference completeness only;
financial reconciliation and publication eligibility remain hard-coded false.

### Exact document-detail hydration

The exact-hash `online_document_detail_lock.json` adds the eight documented
read-only Accountant 9 document GET families without broadening the 13-dataset
report/directory scheduler. A separate mode-`0600` profile maps the customer's
actual numeric Armsoft document types to approved routes. A1 never guesses a
route, probes several routes, or borrows another customer's mapping.

| Detail disposition | Document families | Identity and use |
|---|---|---|
| `exact-lines` | invoice, retail sale, storage input order, transfer invoice, materials kitting, materials movement | Each line is identified by exact document ISN, the documented collection name, and system-defined `rowId`; `rowNumber` is retained when exposed. |
| `header-only` | payment order | The document header is retained; no line collection is invented. |
| `requires-review` | memorial order | Transaction rows are preserved in signed raw evidence and deterministic quarantine because the public schema exposes neither `rowId` nor `rowNumber`. |

`VerifiedDocumentDetailStager` independently reparses the signed raw response,
verifies the requested and returned UUID, customer type-to-route mapping,
endpoint path, profile/contract hashes, normalized projection, and bundle
digest. It does not establish SQL keys `(fBASE, fTRANS, fDBCR, fROWNUM)`, join
an online line to an accounting entry, update supplier balances, or activate a
P&L/reporting projection. Those remain separate reconciliation gates.

The checksummed `online_hybrid_reconciliation_lock.json` supplies the next
non-publishing boundary. SQL remains authoritative for journals and preserves
the exact `(fBASE, fTRANS, fDBCR)` pair. For outbound invoice, storage-input,
and material-movement routes, REST `documentIsn + rowId` must equal the
SQL-normalized `fISN + fROWID`; the exact customer profile must also map the
numeric document type to that route. Raw lineage, line cardinality, item,
quantity, unit, warehouse, price/cost, and amount controls must pass. Dates,
numbers, names, and amounts are controls only and never become linkage keys.
Unsupported routes receive stable `requires-review` evidence.
An unfiltered, bounded `transactions` window is compared with SQL journals as a
control multiset that preserves duplicate multiplicity and explicitly makes no
REST row-identity claim. Both outputs retain
`production_publication_eligible=false`.

The checksummed `hybrid_trace_projection_lock.json` adds the complete-window
trace-candidate boundary. It reopens the immutable application cycle and the
latest SQL publication, requires every SQL reconciliation gate to pass,
compares the full REST transaction multiset to the SQL journal set, and then
requires a disposition for every numeric document type observed in that
window. An `exact-trace-required` type must resolve every document, journal,
and item line through exact keys and content hashes. A `sql-journal-only` type
must still resolve the exact SQL document and journal pair and must carry an
independent customer evidence hash explaining why no certifiable REST item
route exists. It is never silently omitted.

The customer coverage policy separately binds the exact REST and SQL
product/version labels, database identity, profile hash, contract hash, route,
and any required route-authority hash. This supports real interface naming
differences without pretending one label proves another. The policy is
owner-only, mode `0600`, canonical JSON. Validate it before use:

```sh
python3 scripts/armsoft_hybrid_trace_policy.py \
  --profile /absolute/private/path/online-profile.json \
  --policy /absolute/private/path/hybrid-trace-policy.json
```

`HybridTraceProjectionRepository` records the resulting trace metadata and
source identities in an append-only mode-`0600` SQLite store using DELETE
journaling. Identical evidence replays idempotently; a correction is a new
candidate linked to the prior same-window candidate. The overall candidate
cursor is the greatest certified window end, while per-document lookup returns
the latest certified correction even when it is backdated. The repository has
no production cursor, balance table, journal amount table, or P&L table.

`HybridTracePublicationRepository` is the only production trace path. It adds
tables to that same SQLite file after a customer-bound Ed25519 activation has
revalidated the current candidate, exact release/connector identities, SQL and
online activation receipts, customer policy, dual-source reconciliation,
recovery, and scoped owner approval. Publication and the monotonic trace cursor
event commit in one transaction. A backdated correction can replace the active
document trace while preserving the prior maximum cursor date. This remains a
trace-freshness cursor; financial freshness and every amount continue to come
only from the authoritative SQL mirror.

`a1_armsoft_mirror.OnlineSyncRunner` now supplies the next receipt-only layer.
Its owner-local mode-`0600` SQLite ledger persists idempotent dataset requests,
bounded attempts/backoff, active leases and heartbeats, immutable audit events,
planned parameter hashes, signed-inbox identities, and one acquisition cursor
per exact profile/dataset. The cursor moves only in the same state transaction
that records an already signed inbox receipt. Date-range reads replay the
configured overlap, modified-since directories periodically run a full refresh,
and an explicit full request can restart from an approved initial date. Expired
attempts are fenced; partial fetches, schema drift, out-of-window rows, inbox
failure, and lost leases leave the cursor unchanged.

That acquisition cursor proves durable source receipt only. The candidate has
verified in-memory source-neutral staging, a request-only Odoo onboarding
surface, and a three-process systemd scheduler. The daily enqueuer has no network
and never reads the API secret. The short-lived acquisition worker reads the
secret only after claiming a queued request and writes a signed inbox bundle.
The application worker also has no network, reads no API secret, and stages only
the exact complete signed request set. All three require
`/etc/a1-suite/armsoft-online.enabled`, an exact owner-bound profile, source
selection, schedule, and mode-`0600` files. Each packaged service also runs
`scripts/armsoft_online_activation.py validate` as `ExecStartPre`; a marker
without a current signed receipt cannot start acquisition or staging. The
receipt permits only signed-inbox acquisition and non-publishing application
staging, and explicitly records
`production_enabled=false`, `publication_eligible=false`, and no production
cursor or mirror projection. It re-opens the immutable inbox and binds the
Ed25519 public key, manifest, checksums, signature, page and row counts, cursor,
and receive-audit fingerprint for every enabled dataset. Installation does not
create the marker, receipt, or enable either timer.

The candidate still has no production/reporting cursor, REST financial
projection, signed hybrid production activation, source-to-A1 reconciliation
publication, or profile activation UI.
The schedule cannot set `publication_enabled=true`; those controls are required
before online mode can be shown as production-available to a customer. The
readiness command lists these blockers deterministically and refuses a
production-scope signature; owner approval cannot replace missing source keys
or reconciliation evidence.

`a1_armsoft_mirror.compare_hybrid_controls` compares exact control-name sets
and explicit numeric tolerances. It does not coalesce rows, infer identities,
or turn a failed comparison into source fallback. Any missing or mismatched
control leaves publication blocked.

## Selection and Switching

1. A capability probe records the exact product/build and licensed interfaces.
2. A1 presents the certified modes and their freshness/security tradeoffs.
3. The customer owner selects one mode and approves its source-rights/H5 scope.
4. A1 creates a new immutable source profile and credential reference.
5. A full baseline import and reconciliation must pass before publication.
6. Schedules remain disabled until the profile-specific activation receipt is signed.

Changing mode never mutates the old profile or silently continues its cursor.
It creates a new profile, runs a new full baseline, and records an explicit
cutover. Automatic failover is forbidden. The hybrid mode is an explicit
configuration, not an error fallback.

## Hybrid Authority Rules

Hybrid mode must define a dataset authority matrix and a complete numeric
document-type disposition policy. It cannot merge similar
rows from API and SQL/export sources by amount, date, caption, or nearest match.
For each dataset, one adapter creates the candidate bundle and the other is an
independent control source. Publication requires exact identity/cardinality and
financial reconciliation. A control mismatch quarantines the candidate and
keeps the prior publication current.

## Security Contract

- The connector is outbound-only and exposes no public listener.
- Secrets use Docker/systemd credentials or an OS secret store, never Odoo fields.
- The API base URL, OpenAPI/WSDL/schema, product build, and allowed operations are hash-locked.
- The local policy denies every non-allowlisted API method/path, including write endpoints.
- Response size, page count, retry count, timeout, and date windows are bounded.
- API keys are revocable and rotated; logs store only credential identity hashes.
- SQL remains private-network-only with verified TLS and object-scoped `SELECT`.
- Every mode retains immutable raw evidence and stable issue fingerprints.
- MCP remains a status/query/enqueue control plane, never the bulk data plane.

## Implementation Sequence

1. Refactor the worker behind a source-adapter protocol while retaining the current SQL extractor unchanged.
2. Add a secret-free profile selector and request-only Odoo onboarding view backed by the governance registry. **Implemented; provisioning and activation remain operator-gated.**
3. Build an Accountant 9 REST client from an exact live contract lock, with a simulator and no write methods. **Implemented as a non-publishing candidate.**
4. Persist complete REST pages through the signed atomic inbox. **Implemented as a non-publishing evidence boundary.**
5. Persist idempotent requests, retries, leases, overlap/full-refresh plans, and receipt-only acquisition cursors. **Implemented without a production cursor.**
6. Package an owner-bound daily acquisition scheduler with secret-free enqueue, a short-lived outbound worker, and signed exact-state preflight. **Implemented disabled by default; it cannot publish.**
7. Reconstruct verified inbox pages and classify all datasets. **Implemented as source-neutral, non-publishing staging; exact journal/line mirror mapping remains blocked on missing source keys.**
8. Prove finance, supplier, document, item, quantity, unit, price, and warehouse coverage; unsupported domains remain unavailable. **The candidate now requires complete observed document-type disposition and exact trace coverage, but no customer production proof is shipped.**
9. Implement hybrid control snapshots and cross-source reconciliation without row coalescing. **Implemented for three globally exact-line routes, a fail-closed exact-version route-authority mechanism, and an append-only reconciliation-gated trace ledger. No customer policy or authority is shipped or enabled.**
10. Certify each customer/product/version/mode tuple on native Linux and sign its activation receipt.

No online or hybrid option is shown as available until its exact adapter,
contract, security tests, reconciliation fixtures, H2 text, and customer gates
pass. This prevents a design choice from being mistaken for a production claim.

Implementation checkpoint: the worker accepts an injected source adapter, the
secret-free selector and availability command are implemented, legacy SQL
profiles remain compatible, and the Accountant 9 REST plus hybrid control
candidates pass offline contract/security tests. The Odoo Connection tab now
shows all governed choices and records only immutable, idempotent owner
requests through the local gateway. The signed immutable inbox is implemented
together with local request/lease/retry orchestration, a receipt-only
acquisition cursor, signed non-publishing acquisition activation, and
disabled-by-default systemd acquisition and staging timers. The durable exact-
request handoff, crash-safe idempotent application staging, verified raw
reconstruction, and complete 13-dataset/18-table mapping inventory are also
implemented. The next steps are customer-specific document-type policy and
route evidence, a complete dual-source baseline on the actual deployment,
online entitlement and scheduler certification, a separate signed production
activation layer, a production cursor, and a separately signed activation
tuple.
