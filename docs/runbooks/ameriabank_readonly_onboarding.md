# Ameriabank Read-Only API Onboarding

## Current Status

Ameriabank publicly documents Internet Bank transaction XML export and its
corporate tariff identifies a business Internet Banking API. The public
materials do not provide the account-data endpoint, OpenAPI/schema,
authentication contract, sandbox, or redistribution terms. A1 therefore
supports certified file intake now. A complete contract-driven sandbox data
plane and a signed normalized Odoo projection intake are implemented in
`connectors/a1_bank_readonly` and `a1_suite_dynamic_cashflow`. The live launcher
and scheduler remain disabled until the bank supplies the private contract and
sandbox evidence. Connector 0.5.0 implements the separate signed
customer/provider activation receipt that must bind those materials before
either can start.

The generic provider-off bank connector now passes a pinned native-Linux
`amd64`/`arm64` matrix. That matrix runs without network, credentials, provider
configuration, mounts, ports, write capability, or customer data. It proves the
portable connector package and hardened container controls, but it cannot
replace the exact network-enabled launcher and provider tuple required for a
real customer.

Connector 0.5.0 also packages a separate sandbox-certification runner and a
hardened systemd one-shot unit. The runner is explicit, value-free, GET-only,
reconciliation-gated, OAuth/mTLS profile-bound, and auditable. The base unit
denies every non-local destination; an owner-reviewed customer drop-in must add
the exact approved provider and DNS IPs. This closes the generic launcher
implementation gap, not either customer-native network certification gate.

Official public references:

- https://online.ameriabank.am/InternetBank/Resources/Files/Help/hy-AM/AccountsList.htm
- https://ameriabank.am/Portals/0/files/Business/green/Corporate_tariffs_03.04.26_eng.pdf

The dated tariff identifies the business Internet Banking API as a contracted
feature and says requests use the customer's own IP through a private link. It
does not disclose the API schema, so it is discovery evidence only and cannot
substitute for the customer-specific bank packet.

Never infer an endpoint from VPOS, card-acquiring, browser traffic, or a nearby
API version. Payment/acquiring APIs are a different product and are outside the
A1 read-only cash-flow scope.

## What Is Implemented

`connectors/a1_bank_readonly` validates the private evidence packet after the
bank-approved sandbox run and before that candidate can enter release review.
The validator itself never reads a credential or connects to the bank. It:

- opens one absolute, owner-owned, mode-0600, non-symlink regular file;
- rejects duplicate JSON keys and non-canonical serialization;
- accepts only the exact `ameriabank_business_api` sandbox profile;
- requires `production_enabled: false`;
- permits only exact HTTPS port-443 origins and GET request paths;
- rejects wildcard, traversal, credential-bearing URL, and write-capable paths;
- binds the exact bank contract/API version, schema and evidence hashes,
  authentication method, globally routable egress IPs, IP allowlist evidence,
  secret-store receipt, sandbox tie-out, launcher tuple, and owner approval;
- enforces bounded timeout, response, rate, page, overlap, and validity values;
- outputs hashes and status only, never endpoints, account identifiers, secret
  references, credential values, or sandbox evidence values.

A passing onboarding receipt is not an API activation. It proves that the
exact bank-supplied sandbox adapter and its evidence are internally bound and
ready for release review. Customer production requires a separate signed
production receipt and reconciliation gate.

Connector 0.5.0 also provides:

- an exact private JSON response-mapping contract bound to the onboarding
  profile and API schema hashes;
- GET-only transport with no inherited proxy, no redirects, bounded TLS,
  response, retry, rate, page, row, and cumulative-byte controls;
- persisted owner-only SQLite run state, idempotency keys, retry attempts,
  expiring crash-recovery leases, stale-attempt fencing, overlap-window
  acquisition cursor, immutable audit events, and deterministic issue
  fingerprints;
- atomic raw evidence bundles containing deterministic gzipped API pages,
  canonical manifest, checksums, pinned Ed25519 signature, and no credential;
- immutable normalized account and transaction versions, including corrected
  content under the same exact source identity without rewriting history;
- a mandatory publication gate for account inventory, transaction identity,
  row count, debit/credit totals, currency, opening/closing balances, and the
  balance equation;
- a deterministic `export-projection` command that packages every normalized
  version linked to one completed run as a canonical Ed25519-signed ZIP;
- an owner-only Odoo intake that verifies the exact key, profile, contract,
  file inventory, hashes, signature, row counts, currencies, and totals before
  appending immutable account/transaction versions and derived cash-flow
  actuals;
- deterministic quarantine with stable issue fingerprints for invalid bundles,
  stale or ambiguous corrections, unsupported currencies, and locked plans;
- value-free `validate-contract`, `sync-status`, and `export-projection`
  command output.
- a hash-locked provider-off Linux certification harness for `linux/amd64` and
  `linux/arm64`, with canonical owner-only evidence and explicit false claims
  for credentials, network/provider use, source writes, and production.
- an Ed25519-signed, short-lived production activation receipt bound to the
  exact A1 successor tuple, connector tree, Linux lock, customer profile,
  bank contract, ten distinct external gate receipts, latest reconciled run,
  and exported normalized projection.
- an explicit `sync-sandbox` runner with an owner-only canonical runtime
  credential, exact OAuth bearer/mTLS matching, certificate hash binding,
  value-free append-only audit events, and no production mode;
- a systemd one-shot launcher using `LoadCredential`, no `[Install]` section,
  non-secret environment fields, and `IPAddressDeny=any` until an exact
  customer network drop-in is reviewed.

The full pipeline runs without MCP or any language model. No listener is
opened, no payment operation exists, and no native Odoo accounting record is
created. Signed projection transport can be exercised offline while live bank
access remains disabled.

## Evidence Needed From Ameriabank

Request these items from the bank relationship/API manager:

1. The exact API product and entitlement granted to the customer.
2. The current API version/build and official OpenAPI, JSON schema, or equivalent
   machine-readable contract.
3. The sandbox tenant and official HTTPS origin.
4. The exact authentication method, token lifetime, rotation process, and any
   mTLS certificate requirements.
5. The exact read-only account, balance, statement, and transaction endpoints,
   pagination/cursor rules, date semantics, correction behavior, and rate limits.
6. The public egress IP allowlist procedure and confirmation receipt.
7. Data-use, retention, redistribution, support, incident, and deprecation terms.
8. Written confirmation that the granted identity cannot initiate, approve,
   cancel, refund, or otherwise mutate a payment or bank record.

Do not provide an Internet Banking username/password as a substitute for an API
entitlement. Do not use browser automation or screen scraping.

## Credential Handoff Point

Credentials are needed only after items 1-8 are received, the exact schema and
GET allowlist are reviewed, and a sandbox launcher has been built. At that
point the operator creates the credential directly in one approved local store:

- Docker secret;
- systemd credential;
- macOS Keychain for development only.

The A1 receipt contains only the store backend, a reference name, and a
SHA-256 receipt. The value is never pasted into chat, committed to Git, stored
in an Odoo field, written to fixtures, included in a command line, or emitted in
logs. The connector process will receive the value at launch time from the
approved store, and only after its exact launcher tuple is signed.

## Validation Command

```bash
PYTHONPATH=connectors/a1_bank_readonly \
  python3 -m a1_bank_readonly validate-onboarding \
  --receipt /absolute/private/path/ameriabank-onboarding.json
```

Expected status for the metadata gate:

```json
{"credential_values_loaded":false,"production_enabled":false,"status":"PASS_SANDBOX_ONBOARDING_METADATA"}
```

The actual output also includes the receipt/profile hashes and validity window.
It intentionally omits the private contract values.

## Activation Sequence

1. Validate the private onboarding receipt.
2. Implement the exact bank-supplied schema adapter without generic fallbacks.
3. Build the exact mode-0600 mapping contract and run the adapter against the
   sandbox with every write method absent.
4. Reconcile source account counts, opening/closing balances, transaction
   counts, currencies, debit/credit totals, corrections, and cursor overlap.
5. Prove partial failure and retry do not advance the cursor or publish rows.
6. Export a signed normalized projection and reconcile its Odoo account,
   transaction, correction, quarantine, and cash-flow totals to the sandbox.
7. Starting from the passing provider-off Linux matrix and the packaged
   sandbox runner, execute and sign the exact network-enabled `amd64` and
   `arm64` launcher tuples bound to the bank
   contract, GET allowlist, egress policy, and secret-store receipt.
8. Perform H5/privacy review and owner approval for the customer profile.
9. Place the ten exact gate receipts in one owner-only mode-0700 certification
   directory. Provider-off Linux receipts are rejected by the live launcher
   gates.
10. Issue and revalidate the short-lived signed provider receipt with
    `scripts/bank_provider_activation.py`. Only that receipt may authorize a
    separately certified launcher and scheduler to load the secret reference.

## Production Activation Commands

Create the customer-specific signing key only after the evidence directory is
mode `0700`:

```bash
PYTHONPATH=.:connectors/a1_bank_readonly \
  python3 scripts/bank_provider_activation.py keygen \
  --cert-dir /absolute/private/customer/bank-cert
```

Issue only after every external gate and the latest reconciliation pass:

```bash
PYTHONPATH=.:connectors/a1_bank_readonly \
  python3 scripts/bank_provider_activation.py issue \
  --cert-dir /absolute/private/customer/bank-cert \
  --state /absolute/private/customer/bank-sync.sqlite3 \
  --issued-at 2026-07-20T04:00:00Z \
  --expires-at 2026-08-10T04:00:00Z \
  --approve-production-activation
```

Continuous validation uses:

```bash
make bank-provider-activation-validate \
  BANK_ACTIVATION_DIR=/absolute/private/customer/bank-cert \
  BANK_STATE=/absolute/private/customer/bank-sync.sqlite3
```

The value-free output contains only hashes, state, and expiry. It does not
print the endpoint, customer profile ID, secret-store reference, IP, account,
transaction, or credential. A later failed sync, changed baseline, expired
gate, release/connector drift, or altered evidence revokes the receipt.

## Current Credential Decision

Do not provide credentials yet. The next required input is the bank-issued
Business API entitlement packet: exact product/version, OpenAPI or equivalent
schema, sandbox origin, authentication/mTLS specification, GET-only account and
statement paths, pagination/correction semantics, rate limits, and written
read-only confirmation. After those materials pass contract review, the owner
places the credential directly in the approved local secret store. It is never
pasted into chat or entered into Odoo.

Payments, transfers, beneficiaries, refunds, approvals, and all other bank
writes remain excluded from A1 Suite.

## Provider-Off Linux Verification

```bash
make bank-linux-validate
install -d -m 0700 /tmp/a1-bank-linux-evidence
make bank-linux-certify \
  BANK_LINUX_EVIDENCE=/tmp/a1-bank-linux-evidence/matrix-receipt.json
```

The certification command must receive a new path in an owner-only directory.
It builds and runs both locked architectures with `--network none`, a read-only
root, UID/GID 10001, dropped capabilities, no mounts, no ports, and bounded
resources. Never pass a credential, provider profile, endpoint, account file,
or customer payload to this harness.

## Sandbox Runner Packaging

The provider-off matrix remains the reproducible package proof. The separate
networked runner is installed from:

- `packaging/systemd/a1-suite-ameriabank-sandbox-cert.service`;
- `packaging/systemd/a1-suite-ameriabank-sandbox-cert.env.example`;
- `packaging/systemd/a1-suite-ameriabank-sandbox-cert-mtls.conf.example`.

Do not enable or schedule the unit. Copy the environment template without
adding secret values, install exact owner-only systemd credentials, and add
only the signed customer IP allowlist as a drop-in. Start the one-shot service
manually for each approved sandbox certification run. A successful run is still
`production_enabled: false` and cannot satisfy the live customer tuple by
itself.
