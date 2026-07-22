# Armsoft Source Mirror Operations

This runbook covers the optional post-v1.0.0 mirror. Do not enable it from a v1.0.0
installation or against a customer source until the separate signed tuple and
customer activation gates pass.

## 0. Select the certified source mode

Complete the capability probe in `docs/armsoft_connection_modes.md` before
provisioning. The customer owner selects one available profile mode. This
runbook currently provisions only `database_mirror`; `file_import` uses the
external-finance intake runbook, while `online_api` and `hybrid` remain disabled
until their adapters and customer tuples are certified.

The online candidate has a developer-tested `ImmutableApiInbox` evidence
boundary. Its root must be an existing owner-only mode `0700` directory and its
Ed25519 private/public key files must be owner-only mode `0600`. A successfully
verified bundle is atomic and immutable; `.lock` and `.partial-*` entries mean
an interrupted attempt and require operator investigation. Do not delete,
retry, or stage those remnants automatically.

`VerifiedApiInboxStager` may inspect only a completed signature-verified bundle
with all raw pages and the exact bound customer profile. It produces an
in-memory, source-neutral classification under the checksummed
`online_mapping_lock.json`: five strict-identity datasets are candidates, four
summary datasets are controls, and four journal/line datasets are quarantined.
This is validation evidence, not authorization to create SQL mirror rows,
advance report freshness, or expose online mode in Odoo.

Document-detail hydration uses a second owner-only profile copied from
`packaging/systemd/a1-suite-armsoft-online-document-profile.example.json`.
Before adding any mapping, obtain the exact numeric document type from the
customer's approved Armsoft API/report metadata and bind it to one of the eight
locked routes. Do not infer a type from document number, caption, amount, or a
different customer. The profile must retain mode `0600` and bind the SHA-256 of
the exact base online profile and `online_document_detail_lock.json`.

The hydrator performs one GET for one exact canonical document ISN. Six line-
bearing families retain the vendor `rowId`; payment orders remain header-only;
memorial-order transactions are quarantined because the public schema has no
line ID. Publish the resulting `source_bundle` through `ImmutableApiInbox`,
then use `VerifiedDocumentDetailStager` to rebuild it from signed raw evidence.
This hydration is trace evidence only. In a certified hybrid profile,
`reconcile_hybrid_document` may compare it with the already reconciled SQL
mirror. It globally permits only the checksummed outbound-invoice,
storage-input, and material-movement route bindings. Retail-sale and
transfer-invoice may use the same normalized `MTINVOICELIST` trace entity only
after a separate owner-only route authority binds an independently reviewed
mapping decision and its evidence hashes to the exact customer product,
edition, version, build, numeric document type, admitted profiles, contracts,
and SQL schema. Copy
`packaging/systemd/a1-suite-armsoft-hybrid-route-authority.example.json` into
the private configuration directory, fill only evidence-backed values, and
keep it mode `0600`. Validate it before use:

```sh
python3 scripts/armsoft_hybrid_route_authority.py \
  --profile /etc/a1-suite/private/armsoft-online/profile.json \
  --document-profile /etc/a1-suite/private/armsoft-online/document-profile.json \
  --authority /etc/a1-suite/private/armsoft-online/hybrid-route-authority.json
```

The authority cannot enable memorial or payment routes, cannot infer a table
from values, and cannot be reused across a different customer or Armsoft
version/build. Reconciliation still requires the exact SQL document and
`(fBASE, fTRANS, fDBCR)` journal evidence, validates raw lineage and full line
cardinality, and treats amounts as controls rather than keys. Its passing
output is still a non-publishing candidate certificate. Do not connect it to
supplier balances, P&L, reports, or a production cursor until the complete
customer reconciliation and remaining activation gates pass.

For complete-window trace certification, copy
`packaging/systemd/a1-suite-armsoft-hybrid-trace-policy.example.json` into the
private configuration directory. Replace every placeholder with the exact
customer profile, SQL source labels, database identity, numeric document
types, route decisions, and independent evidence hashes. The REST and SQL
product/version labels are separate bindings; never make them equal merely to
pass validation. Canonicalize the final JSON, keep it mode `0600`, and validate
it before constructing a candidate:

```sh
python3 scripts/armsoft_hybrid_trace_policy.py \
  --profile /etc/a1-suite/private/armsoft-online/profile.json \
  --policy /etc/a1-suite/private/armsoft-online/hybrid-trace-policy.json
```

Every document type observed in the unfiltered transaction window must be
listed. Use `exact-trace-required` only when the exact route and every item
line reconcile. Use `sql-journal-only` only with customer evidence that no
certifiable REST line route exists; these documents remain visible through
`unmapped_records`. Missing types, extra unresolved datasets, a stale SQL
publication, a failed SQL gate, a mismatched transaction multiset, or a
changed document/line hash rejects the entire candidate.

The resulting `HybridTraceProjectionRepository` path is a separate mode-`0600`
SQLite file under an owner-only directory. It uses DELETE journaling and stores
only trace identities, hashes, disposition evidence, and audit events. Set
`A1_ARMSOFT_HYBRID_TRACE_DB` only to expose bounded owner diagnostics through
`sync_status`, `trace_document`, and `unmapped_records`. This is a candidate
cursor, not report freshness. Do not copy journal amounts into this store or
connect it to P&L.

Connector 0.11.0 also provides a signed production trace handoff. It creates
publication and cursor tables in the same SQLite file only after an exact
customer activation has been validated. Configure
`A1_ARMSOFT_HYBRID_PUBLICATION_DB` to the exact same absolute path as
`A1_ARMSOFT_HYBRID_TRACE_DB`; any other path is rejected. Publication requires
four distinct current gate receipts: customer trace policy, dual-source
reconciliation, recovery/rollback, and candidate-specific owner activation.
The signed activation additionally binds the already validated SQL mirror and
online acquisition/staging activation receipts plus the exact A1 release and
connector identities. A backdated publication appends a cursor event but keeps
the prior maximum date. No customer activation receipt is included in the
distribution, and the owner blanket approval does not substitute for these
customer, provider, Linux, rights, H5, or reconciliation facts.

The developer candidate also has `OnlineSyncStateRepository`,
`OnlineSyncRunner`, `OnlineApplicationPipelineRunner`, and disabled-by-default
systemd acquisition and application-staging timers. The
owner-only mode-`0600` state database may advance only
the acquisition cursor after a signed bundle exists; failure before or after
the API fetch leaves it unchanged. Do not interpret this as reconciliation or
report freshness. Online mode is still not production-reporting operational: a
signed non-publishing acquisition-and-staging receipt can authorize
customer-specific source receipt and append-only normalized application
staging, but no production financial cursor, normalized financial mirror
projection, or customer-wide reporting publication exists yet. The separately
activated hybrid cursor measures trace freshness only and does not change that
financial boundary.

### Online acquisition runtime

The online runtime uses three services so neither scheduler nor application
stager needs the API key:

1. `a1-suite-armsoft-online-enqueue.service` runs with `PrivateNetwork=true`,
   reads the exact profile/selection/schedule, and idempotently queues daily
   dataset requests and one application request bound to their exact IDs.
2. `a1-suite-armsoft-online-worker.service` is a short-lived outbound process.
   It claims one request, then reads the owner-only API key and Ed25519 signing
   key, fetches allowlisted pages, and atomically publishes a signed inbox
   bundle.
3. `a1-suite-armsoft-online-application-worker.service` runs with
   `PrivateNetwork=true` and does not load the API key. It waits for every exact
   acquisition request to reach `received`, re-verifies all signed raw pages,
   and appends one deterministic non-publishing application cycle. A retry after
   a stop between append and queue completion reuses the same cycle.

Install the `.service`, `.timer`, and `.env.example` files from
`packaging/systemd/`. Render the online profile, source selection, and schedule
templates into `/etc/a1-suite/private/armsoft-online/`, owned by `a1-armsoft`
with mode `0600`. State and inbox data live under
`/var/lib/a1-suite-armsoft-online/`. Never put a key value in the environment
file. Do not create `/etc/a1-suite/armsoft-online.enabled` or enable the timers
until the customer-specific entitlement, exact product/build/API contract,
least-privilege user, H5/rights, native Linux, and signed acquisition activation
pass.

After the first complete signed-inbox baseline, generate exact-profile evidence
templates. They are mode `0600`, remain `PENDING`, and contain only false
attestations until an operator verifies the underlying evidence:

```sh
A1_ISSUED_AT=REPLACE_WITH_CURRENT_UTC_TIMESTAMP
A1_EXPIRES_AT=REPLACE_WITH_UTC_EXPIRY_WITHIN_31_DAYS

python3 scripts/armsoft_online_activation.py init-evidence \
  --profile /etc/a1-suite/private/armsoft-online/profile.json \
  --selection /etc/a1-suite/private/armsoft-online/source-selection.json \
  --schedule /etc/a1-suite/private/armsoft-online/schedule.json \
  --state /var/lib/a1-suite-armsoft-online/online-state.sqlite3 \
  --inbox /var/lib/a1-suite-armsoft-online/inbox \
  --inbox-public-key /etc/a1-suite/private/armsoft-online/inbox-signing-public.pem \
  --output-dir /etc/a1-suite/private/armsoft-online/activation-evidence \
  --issued-at "$A1_ISSUED_AT" --expires-at "$A1_EXPIRES_AT"
```

The command creates gate templates only. Copy the exact canonical
`profile-admission-request.json` and `profile-admission-receipt.json` already
bound by the schema-v2 source selection into that evidence directory, preserving
mode `0600`. Issuance revalidates them and refuses a substituted, expired, or
identity-mismatched pair.

Replace every distinct source-evidence digest, verify each attestation, and set
a gate to `APPROVED` only when its exact contract is satisfied. Online mode
requires contract/entitlement, read-only principal, production H5, secret
store, native Linux, and owner-activation files. Hybrid mode also requires the
independent-control file.

Inspect acquisition and production readiness without loading the API key:

```sh
python3 scripts/armsoft_online_activation.py readiness \
  --profile /etc/a1-suite/private/armsoft-online/profile.json \
  --selection /etc/a1-suite/private/armsoft-online/source-selection.json \
  --schedule /etc/a1-suite/private/armsoft-online/schedule.json \
  --state /var/lib/a1-suite-armsoft-online/online-state.sqlite3 \
  --inbox /var/lib/a1-suite-armsoft-online/inbox \
  --inbox-public-key /etc/a1-suite/private/armsoft-online/inbox-signing-public.pem
```

Generate a dedicated keypair and issue only the non-publishing acquisition
scope. Issuance validates the exact signed A1 successor tuple, connector tree,
Linux lock, evidence set, and full signed baseline:

```sh
python3 scripts/armsoft_online_activation.py keygen \
  --private-key /secure/offline/armsoft-online-activation-private.pem \
  --public-key /etc/a1-suite/private/armsoft-online/activation-public.pem

python3 scripts/armsoft_online_activation.py issue \
  --profile /etc/a1-suite/private/armsoft-online/profile.json \
  --selection /etc/a1-suite/private/armsoft-online/source-selection.json \
  --schedule /etc/a1-suite/private/armsoft-online/schedule.json \
  --state /var/lib/a1-suite-armsoft-online/online-state.sqlite3 \
  --inbox /var/lib/a1-suite-armsoft-online/inbox \
  --inbox-public-key /etc/a1-suite/private/armsoft-online/inbox-signing-public.pem \
  --evidence-dir /etc/a1-suite/private/armsoft-online/activation-evidence \
  --private-key /secure/offline/armsoft-online-activation-private.pem \
  --output /etc/a1-suite/private/armsoft-online/activation-receipt.json \
  --actor customer-owner --issued-at "$A1_ISSUED_AT" \
  --expires-at "$A1_EXPIRES_AT" --approve-online-acquisition
```

The packaged services revalidate this receipt and every bound inbox signature,
manifest, checksum, and page hash with `ExecStartPre` before every enqueue and
worker run. Do not bypass it. Production finance publication stays
blocked until the readiness report has no exact-mapping, projection, cursor, or
source-to-A1 reconciliation blocker.

The schedule must list exactly the profile datasets, use `Asia/Yerevan`, bind
the profile and source-selection hashes, and keep
`publication_enabled=false`. A `hybrid` selection may run this acquisition
plane, but remains blocked until its independent SQL/export control snapshot
also reconciles. No automatic fallback or row coalescing is permitted.

Before provisioning, inspect the shipped capability state without loading any
customer profile or secret:

```sh
PYTHONPATH=connectors/a1_armsoft_mirror \
  python3 -m a1_armsoft_mirror --source-mode-status
```

For every new profile, copy
`packaging/systemd/a1-suite-armsoft-source-selection.example.json` to the
owner-only configuration directory, set mode `0600`, assign a unique selection
and profile identity, and bind `source_profile_sha256` to the exact adapter
profile. Set `A1_ARMSOFT_SOURCE_SELECTION_FILE` to that path. Never put a
password or API key in the selection file. Schema v2 must bind the exact
profile-admission policy, request, receipt, and source-identity hashes. Existing
SQL installations without this variable continue in legacy-compatible
`database_mirror` mode for migration/lab use only; inferred and schema-v1
selections cannot pass reconciliation or signed activation.

Do not use a normal Armsoft administrator account as a runtime identity. For
Accountant 9, an administrator creates the API key and binds it to a dedicated
least-privilege user. For SQL mode, a DBA provisions the dedicated object-scoped
reader described below. A mode change requires a new profile, full baseline,
and signed cutover; never reuse the old cursor or fail over silently.

## 1. Provision identities

Create a dedicated `a1-armsoft` service account. The mirror database, source
profile, display-label catalog, and ODBC secret must be owned by that account.
Directories are mode `0700`; JSON and SQLite files are mode `0600`. Add the
service account and the Odoo process to the dedicated `a1suite` socket group,
without granting Odoo access to the source secret or mirror file. The socket
directory is mode `0750` so the Odoo group can traverse it but cannot replace
the gateway socket; the socket itself is mode `0660`. Record the dedicated
Odoo service account's numeric UID as `A1_ARMSOFT_ODOO_PEER_UID`. The gateway
accepts a request only when the kernel-reported Unix peer UID matches it, so a
different socket-group member cannot impersonate an allowlisted Odoo user ID.

The source profile records only the exact customer/version binding:

```json
{
  "profile_id": "customer-exact-profile",
  "source_company_code": "CUSTOMER-CODE",
  "source_product": "Armsoft Accountant on-premise",
  "source_version": "EXACT-VISIBLE-VERSION",
  "source_database_identity_sha256": "64-lowercase-hex",
  "source_schema_sha256": "64-lowercase-hex",
  "allow_privileged_restore_lab": false,
  "approved_read_only": true,
  "network_exposed": false
}
```

The separate ODBC secret contains the driver, private server, database,
dedicated username, password, and TLS policy. Use verified TLS in production.
The principal must have database `VIEW DEFINITION`, explicit object `SELECT`
on the 18 imported tables only, and no database-wide `SELECT`. It must have no
row access to any non-imported table and no database or object `INSERT`,
`UPDATE`, `DELETE`, `ALTER`, `CONTROL`, database-role membership, `db_owner`,
or `sysadmin`. This includes `db_datareader` and custom roles: use only direct
grants on the dedicated database user. The worker checks every physical table
before reading business rows. Non-imported table coverage uses metadata row
counts; exact `COUNT_BIG` is limited to imported tables.

Create an owner-only working directory, render the deterministic permission
script, and have the source DBA review and run it while connected to the exact
approved Armsoft database. The login and database user must already exist; A1
does not create either and never handles the DBA credential.

```sh
install -d -m 0700 /var/lib/a1-suite-armsoft/principal-evidence
PYTHONPATH=connectors/a1_armsoft_mirror \
  python3 scripts/armsoft_sql_principal.py render \
  --principal a1_armsoft_reader \
  --output /var/lib/a1-suite-armsoft/principal-evidence/provision.sql
```

After the DBA applies the script, connect as the dedicated reader and capture
the live value-free proof. This command reads the normal mode-0600 source
profile and ODBC secret, emits no source row or credential, and refuses a
privileged restore-lab profile.

```sh
PYTHONPATH=connectors/a1_armsoft_mirror \
  python3 scripts/armsoft_sql_principal.py certify \
  --profile /etc/a1-suite/armsoft-profile.json \
  --secret /etc/a1-suite/armsoft-odbc-secret.json \
  --output /var/lib/a1-suite-armsoft/principal-evidence/principal-receipt.json

PYTHONPATH=connectors/a1_armsoft_mirror \
  python3 scripts/armsoft_sql_principal.py validate \
  --profile /etc/a1-suite/armsoft-profile.json \
  --receipt /var/lib/a1-suite-armsoft/principal-evidence/principal-receipt.json
```

The receipt proves this principal/profile/schema/contract binding only. Its
`production_certified` field remains false until H5, first reconciliation,
native Linux, H2, and the separately signed connector tuple all pass. Stage
the receipt SHA-256 as release evidence; never copy the private receipt into
Git.

## 2. Install and validate

```sh
python3 -m pip install -r connectors/a1_armsoft_mirror/requirements.txt
make armsoft-principal-validate
make armsoft-h2-validate
make armsoft-mirror-validate
```

`make armsoft-h2-validate` reproduces the exact 184-decision packet in
`data/review/armsoft_trace_h2_*`: 92 Armenian and 92 Russian decisions. The
automated gate proves POT/PO identity, non-empty and non-fuzzy catalogs,
placeholder/markup integrity, expected scripts, and prohibited-wording absence.
It deliberately leaves `PENDING_H2/HOLD`. Copy the CSV and signoff template to
an owner-only review directory, obtain qualified Armenian and Russian review,
mark every accepted row `Approved`, and validate the completed copies:

```sh
install -d -m 0700 /etc/a1-suite/private/armsoft/h2-review
cp data/review/armsoft_trace_h2_review.csv \
  /etc/a1-suite/private/armsoft/h2-review/reviewed.csv
cp data/review/armsoft_trace_h2_signoff_template.json \
  /etc/a1-suite/private/armsoft/h2-review/signoff.json
# Reviewers complete only the mutable review/status and signoff fields.
python3 scripts/build_armsoft_trace_h2_packet.py validate-reviewed \
  --reviewed-csv /etc/a1-suite/private/armsoft/h2-review/reviewed.csv \
  --signoff /etc/a1-suite/private/armsoft/h2-review/signoff.json \
  --receipt /etc/a1-suite/private/armsoft/armenian-russian-h2-evidence.json
```

Corrections are never accepted only in the workbook. Apply them to the PO
catalog, regenerate the packet, and repeat review so the receipt remains bound
to exactly what Odoo ships.

Before any customer certification, run the value-free Linux engineering matrix
from an owner-only temporary directory. The runner constructs a minimal Docker
context, verifies the pinned official base-image manifests, and executes both
`linux/amd64` and `linux/arm64` with no network, no source configuration, no
bind mounts, a read-only root filesystem, and bounded non-root resources.

```sh
make armsoft-linux-validate
install -d -m 0700 /tmp/a1-armsoft-linux-evidence
make armsoft-linux-certify \
  ARMSOFT_LINUX_EVIDENCE=/tmp/a1-armsoft-linux-evidence/matrix-receipt.json
```

This canonical mode-0600 receipt is generic engineering evidence only. Its
customer, source, SQL, Microsoft-driver, private-data, and production flags all
remain false. Production activation still requires a separate native-Linux
receipt bound to the exact customer profile, schema, read-only principal,
chosen ODBC driver and signed connector tuple. Never use the generic receipt to
claim that Microsoft ODBC Driver 18 or a live customer database was tested.

The current development lock binds the successful value-free matrix by its
receipt SHA-256, Linux lock SHA-256, and exact connector-tree SHA-256. The
receipt remains in the ignored owner-only evidence store. Any connector-tree
change makes the public development status stale until the full matrix is run
again; the static validator fails closed instead of carrying the result forward.

Set a canonical UTC approval window before issuing any production evidence:

```sh
A1_ISSUED_AT=REPLACE_WITH_CURRENT_UTC_TIMESTAMP
A1_EXPIRES_AT=REPLACE_WITH_UTC_EXPIRY_WITHIN_120_DAYS
```

Generate a separate connector-release Ed25519 key and sign the exact
customer/profile/distribution tuple. The tuple binds every runtime file, the
connector and contract hashes, H2 catalog identities, Linux lock, source
revision, and customer schema. Keep the private key offline.

```sh
python3 scripts/armsoft_release_tuple.py keygen \
  --private-key /secure/offline/armsoft-release-private.pem \
  --public-key /etc/a1-suite/private/armsoft/connector-release-public.pem

python3 scripts/armsoft_release_tuple.py issue \
  --profile /etc/a1-suite/private/armsoft/source-profile.json \
  --private-key /secure/offline/armsoft-release-private.pem \
  --output /etc/a1-suite/private/armsoft/signed-connector-tuple.json \
  --distribution-root /opt/a1-suite/current \
  --odbc-driver-name FreeTDS \
  --odbc-driver-version REPLACE_EXACT \
  --odbc-driver-package-sha256 REPLACE_EXACT_SHA256 \
  --odbc-driver-license-evidence /etc/a1-suite/private/armsoft/odbc-driver-license.json \
  --issued-at "$A1_ISSUED_AT" \
  --expires-at "$A1_EXPIRES_AT" \
  --approve-production-release
```

The source-rights and production-H5 decisions must be wrapped in exact,
profile-bound semantic receipts. The referenced decision files stay private;
the wrapper stores only their SHA-256 and the approved/prohibited operation
sets.

```sh
python3 scripts/armsoft_gate_evidence.py issue-profile-gate \
  --gate ARMSOFT_SOURCE_RIGHTS \
  --profile /etc/a1-suite/private/armsoft/source-profile.json \
  --decision-evidence /etc/a1-suite/private/armsoft/source-rights-decision.json \
  --authority-basis "REPLACE_WITH_APPROVED_RIGHTS_BASIS" \
  --approved-at "$A1_ISSUED_AT" --expires-at "$A1_EXPIRES_AT" \
  --output /etc/a1-suite/private/armsoft/source-rights-evidence.json \
  --approve-production-gate

python3 scripts/armsoft_gate_evidence.py issue-profile-gate \
  --gate H5_PRODUCTION_DATA \
  --profile /etc/a1-suite/private/armsoft/source-profile.json \
  --decision-evidence /etc/a1-suite/private/armsoft/production-h5-decision.json \
  --authority-basis "REPLACE_WITH_APPROVED_H5_AUTHORITY" \
  --approved-at "$A1_ISSUED_AT" --expires-at "$A1_EXPIRES_AT" \
  --output /etc/a1-suite/private/armsoft/production-h5-evidence.json \
  --approve-production-gate
```

After live principal, full/incremental, retry, restart, recovery, and endurance
evidence passes on the customer Linux target, issue the customer-specific
native receipt. Every attestation flag is mandatory. The generic engineering
matrix is structurally rejected here.

```sh
python3 scripts/armsoft_gate_evidence.py issue-native-linux \
  --profile /etc/a1-suite/private/armsoft/source-profile.json \
  --principal-receipt /etc/a1-suite/private/armsoft/principal-receipt.json \
  --release-tuple /etc/a1-suite/private/armsoft/signed-connector-tuple.json \
  --release-public-key /etc/a1-suite/private/armsoft/connector-release-public.pem \
  --distribution-root /opt/a1-suite/current \
  --evidence-bundle /etc/a1-suite/private/armsoft/native-linux-live-evidence.json \
  --platform linux/arm64 \
  --certified-at "$A1_ISSUED_AT" --expires-at "$A1_EXPIRES_AT" \
  --output /etc/a1-suite/private/armsoft/native-linux-evidence.json \
  --attest-source-read-only --attest-full-reconciliation \
  --attest-incremental-correction --attest-retry --attest-restart \
  --attest-backup-restore --attest-endurance \
  --approve-production-customer-certification
```

Copy the environment template to `/etc/a1-suite/armsoft-mirror.env`, replace
identities and paths, set `A1_ARMSOFT_ODOO_OWNER_USER_IDS` to only the Odoo
users holding the isolated Armsoft owner group, set
`A1_ARMSOFT_ODOO_PEER_UID` to the numeric UID reported by `id -u odoo`, and leave
`A1_ARMSOFT_SCHEDULED_SYNC_APPROVED=false`. Install the three services and two
timers from `packaging/systemd/`; do not create the enable marker yet.

## 3. First full synchronization

Create the empty owner-only mirror database through the connector bootstrap or
a controlled Python provisioning command. Install the seven production evidence
files from the environment template, keep scheduled synchronization false, set
`A1_ARMSOFT_INITIAL_RECONCILIATION_APPROVED=true`, enqueue one explicitly
confirmed request, and run the worker once. The one-time mode is rejected for a
restore-lab profile and after the first publication. Immediately restore it to
false. The expected path is:

```text
queued -> running -> staging -> validating -> reconciling -> published
```

Do not schedule or connect reports if the state is `failed` or `quarantined`.
Inspect `unmapped_records` and reconciliation results. A source-table schema
change, unknown populated table, missing exact link, total mismatch, or partial
read is a blocker. Correct the source/profile/contract through a new reviewed
version; never edit raw evidence or current cursors manually.

The first publication must also pass exact received-invoice line controls by
`fISN` + `fROWNUM`, grouped invoice totals by source document, and grouped
product totals by source document/item. Matching only global totals is not
sufficient.

Outbound `MTINVOICELIST` rows must independently pass exact `(fISN, fROWID)`
cardinality and immutable-lineage controls. They are trace evidence only and
must not change journal, payable, P&L, received-invoice, or product-total gates.

The environment-driven worker has no ungated maintenance mode. Before the
first publication it requires the one-time approval plus all six evidence
files and the validated principal receipt. After the first publication it
requires the signed activation receipt even for an owner-enqueued `sync_now`.
Direct restore-lab replay uses the separate controlled lab tooling, never the
production worker service.

`unmapped_records` returns the complete physical table inventory (bounded with
an explicit total/truncation marker), each disposition and reason, all issue
counts, and the latest request/run failure code. A backwards source cursor is a
hard failure, not an invitation to reset A1 state manually.

## 4. Business acceptance

From the owner-only Odoo app, select a supplier payable and verify:

```text
supplier -> balance dimension -> paired journal -> business document
         -> received invoice -> item/service line -> unit -> warehouse history
```

Confirm that the balance trace says it is matched by account, supplier,
analytics, and currency, and that its journal net reconciles. Do not interpret
that dimensional history as invoice settlement or open-item allocation unless
a future source-version contract adds and reconciles an authoritative Armsoft
allocation table.

Deleted source documents remain visible historical evidence. In an exact
document trace, verify `document_state=99`, `is_deleted=true`, and
`financial_reporting_eligible=false`; every linked invoice, service, material,
party, and warehouse-history entity must also be finance-ineligible. A missing
historical partner master must have `partner_key=null` and retain only its exact
`source_partner_id`. Never create a partner from the inline document name. A
non-registered document with journal rows is a blocking source inconsistency.

Confirm that source names and values are preserved. Optional translated labels
must be in a mode-0600 JSON catalog, bind the exact profile/entity/content hash,
and cite an owner approval SHA-256. A changed source entity deliberately drops
the old label until it is reviewed again.

If a displayed document number exists in more than one disconnected Armsoft
document graph, search by the exact source `fISN`. A1 deliberately refuses to
combine records by document number or amount.

## 5. Issue the activation receipt

Generate the activation keypair once in an owner-only directory. Keep the
private key offline after issuance; the service receives only the public key.

```sh
PYTHONPATH=connectors/a1_armsoft_mirror \
  python3 scripts/armsoft_sync_activation.py keygen \
  --private-key /secure/offline/armsoft-activation-private.pem \
  --public-key /etc/a1-suite/private/armsoft/activation-public.pem
```

After every listed production gate is independently signed, issue the receipt
with the exact evidence files. The command refuses a restore-lab profile, a
stale or failed latest run, an incomplete full baseline, failed reconciliation,
duplicate evidence, another source/profile/contract tuple, or a validity window
longer than the bound profile-admission receipt (currently at most 31 days).
`--approve-scheduled-sync` is the explicit owner action.

```sh
A1_ISSUED_AT=REPLACE_WITH_CURRENT_UTC_TIMESTAMP
A1_EXPIRES_AT=REPLACE_WITH_UTC_EXPIRY_WITHIN_ADMISSION_RECEIPT
PYTHONPATH=connectors/a1_armsoft_mirror \
  python3 scripts/armsoft_sync_activation.py issue \
  --profile /etc/a1-suite/private/armsoft/source-profile.json \
  --selection /etc/a1-suite/private/armsoft/source-selection.json \
  --mirror /var/lib/a1-suite-armsoft/mirror.sqlite3 \
  --principal-receipt /etc/a1-suite/private/armsoft/principal-receipt.json \
  --source-rights /etc/a1-suite/private/armsoft/source-rights-evidence.json \
  --production-h5 /etc/a1-suite/private/armsoft/production-h5-evidence.json \
  --native-linux /etc/a1-suite/private/armsoft/native-linux-evidence.json \
  --signed-tuple /etc/a1-suite/private/armsoft/signed-connector-tuple.json \
  --release-public-key /etc/a1-suite/private/armsoft/connector-release-public.pem \
  --h2 /etc/a1-suite/private/armsoft/armenian-russian-h2-evidence.json \
  --profile-admission-request /etc/a1-suite/private/armsoft/profile-admission-request.json \
  --profile-admission-receipt /etc/a1-suite/private/armsoft/profile-admission-receipt.json \
  --distribution-root /opt/a1-suite/current \
  --private-key /secure/offline/armsoft-activation-private.pem \
  --output /etc/a1-suite/private/armsoft/activation-receipt.json \
  --actor armsoft-owner \
  --issued-at "$A1_ISSUED_AT" \
  --expires-at "$A1_EXPIRES_AT" \
  --approve-scheduled-sync
```

Validate the installed receipt with the same profile, selection, mirror, public
key, and nine evidence paths before creating the enable marker. The receipt and every
evidence file must be a regular, non-symlink, owner-owned mode-0600 file.

```sh
PYTHONPATH=connectors/a1_armsoft_mirror \
  python3 scripts/armsoft_sync_activation.py validate \
  --profile /etc/a1-suite/private/armsoft/source-profile.json \
  --selection /etc/a1-suite/private/armsoft/source-selection.json \
  --mirror /var/lib/a1-suite-armsoft/mirror.sqlite3 \
  --principal-receipt /etc/a1-suite/private/armsoft/principal-receipt.json \
  --source-rights /etc/a1-suite/private/armsoft/source-rights-evidence.json \
  --production-h5 /etc/a1-suite/private/armsoft/production-h5-evidence.json \
  --native-linux /etc/a1-suite/private/armsoft/native-linux-evidence.json \
  --signed-tuple /etc/a1-suite/private/armsoft/signed-connector-tuple.json \
  --release-public-key /etc/a1-suite/private/armsoft/connector-release-public.pem \
  --h2 /etc/a1-suite/private/armsoft/armenian-russian-h2-evidence.json \
  --profile-admission-request /etc/a1-suite/private/armsoft/profile-admission-request.json \
  --profile-admission-receipt /etc/a1-suite/private/armsoft/profile-admission-receipt.json \
  --distribution-root /opt/a1-suite/current \
  --receipt /etc/a1-suite/private/armsoft/activation-receipt.json \
  --public-key /etc/a1-suite/private/armsoft/activation-public.pem
```

## 6. Enable daily requests

After the signed activation receipt validates, set
`A1_ARMSOFT_SCHEDULED_SYNC_APPROVED=true`, configure all activation paths from
the environment template, create
`/etc/a1-suite/armsoft-mirror.enabled`, and enable:

```sh
systemctl enable --now a1-suite-armsoft-gateway.service
systemctl enable --now a1-suite-armsoft-worker.timer
systemctl enable --now a1-suite-armsoft-daily.timer
```

The daily timer verifies the signature, exact source/contract/component tuple,
all evidence hashes, the signed full-reconciliation baseline, and the latest
published gate set before it enqueues one date-keyed request. The boolean flag
alone is insufficient. The worker timer drains one request at a time. Manual
`sync_now` also only enqueues and requires an explicit confirmation plus
idempotency key.

Only one request can hold an active lease for a profile. The worker renews its
30-minute lease every five minutes. Publication and request completion are
bound to the exact attempt inside one transaction, so a lease-expired worker
cannot publish after a retry has started.

## 7. Monitor and recover

- Alert when the latest request is failed/quarantined, publication freshness
  exceeds policy, a lease expires or its heartbeat fails, retries are
  exhausted, any reconciliation gate fails, or the activation receipt is
  within 30 days of expiry.
- Back up the mode-0600 mirror and display catalog with the normal encrypted A1
  backup. The source database remains backed up by the source owner.
- On transient failure, allow the bounded retry. On schema/source identity
  drift, disable both timers and certify a new tuple.
- Never delete or update raw/entity/reconciliation/audit versions. Recovery
  restores the complete mirror or rebuilds a new mirror from the immutable
  source under a new profile/run sequence.
- Rotate ODBC credentials outside Odoo. Restart only the worker after rotation;
  the Unix gateway never reads the source credential.

## 8. Disable

Stop and disable both timers and the gateway, remove the enable marker, and
set `A1_ARMSOFT_SCHEDULED_SYNC_APPROVED=false`. To revoke an issued receipt,
point the corresponding evidence path to a new signed revocation record or
remove the activation receipt; never overwrite the previously approved
evidence. The next enqueue fails closed and records a value-safe denial. Leave
the mirror intact for audit/retention. Disabling synchronization does not
authorize deletion or rewriting of evidence.
