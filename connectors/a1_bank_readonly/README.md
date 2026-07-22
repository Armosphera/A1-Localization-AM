# A1 Read-Only Bank Connector

This independently versioned connector provides the deterministic data plane
for an exact bank-supplied contract. Version 0.5.0 adds an explicit,
network-capable but sandbox-only certification runner to the separate signed,
customer/profile/release-bound production activation receipt and existing
GET-only sandbox client, canonical Ed25519-signed normalized projection,
bounded retry/rate controls, overlap-window incremental synchronization,
owner-only SQLite cursor/read model, expiring run leases with attempt fencing,
atomic signed raw-page bundles, immutable account and transaction versions, and
source-control reconciliation.

The runner is intentionally not a guessed production adapter. It accepts only
the exact, already certified sandbox profile and response contract; requires an
explicit network approval flag; reads OAuth bearer and optional mTLS material
from owner-only files or systemd credentials; hash-binds the mTLS certificate;
appends value-free launcher audit events; and still publishes only after the
existing source reconciliation passes. The packaged systemd unit denies all
non-local network destinations until a customer-specific drop-in admits the
exact approved bank and DNS IPs. It has no `[Install]` section and cannot become
a recurring production scheduler.

The exact connector runtime also passes a provider-off native-Linux matrix on
`linux/amd64` and `linux/arm64`. The locked containers run non-root with a
read-only root filesystem, no network, no ports or mounts, dropped
capabilities, bounded memory/CPU/PIDs, no bank or credential environment, and
an Ed25519 runtime self-test. This proves portable packaging only; it is not a
live Ameriabank certification.

The current Ameriabank Business API remains activation-blocked because its
account-data endpoint, schema, authentication contract, and sandbox are
bank-supplied rather than public. A1 never guesses those values and never uses
VPOS/payment endpoints. The private onboarding receipt and mapping contract bind
the exact bank materials to a GET-only path allowlist and an owner-controlled
credential reference.

The complete path is:

1. Validate the owner-only onboarding receipt.
2. Validate an owner-only exact response-mapping contract against that receipt.
3. Fetch accounts and transactions through an injected authentication-header
   provider; credentials are never persisted or logged.
4. Publish every complete raw response page atomically as deterministic gzip
   with a canonical manifest, checksums, and Ed25519 signature.
5. Reconcile account inventory, row counts, debit/credit totals, opening and
   closing balances, currencies, and the balance equation.
6. Append immutable normalized versions and advance the persisted cursor only
   in the same successful SQLite transaction.
7. Export one deterministic signed normalized bundle from an eligible completed
   run without modifying the source mirror or exposing credentials.
8. Stage and verify that bundle in Odoo against the exact public key, profile,
   and contract hashes before appending cash-flow evidence and derived actuals.

Failures, schema drift, duplicate identities, partial pagination, and failed
reconciliation retain evidence but never advance the cursor or publish the
normalized read model. Repeated daily runs are idempotent; the certified overlap
window detects supported backdated corrections as new immutable versions.

Validate a private mode-0600 canonical receipt with:

```bash
PYTHONPATH=connectors/a1_bank_readonly \
  python3 -m a1_bank_readonly validate-onboarding \
  --receipt /absolute/private/path/ameriabank-onboarding.json
```

Output is value-free. A passing receipt means only that the exact bank contract,
signed sandbox launcher, secret-store receipt, and sandbox reconciliation
evidence form a coherent candidate. It never enables customer production.

Validate the private response-mapping contract:

```bash
PYTHONPATH=connectors/a1_bank_readonly \
  python3 -m a1_bank_readonly validate-contract \
  --onboarding /absolute/private/path/ameriabank-onboarding.json \
  --contract /absolute/private/path/ameriabank-contract.json
```

Inspect the value-free cursor/run status:

```bash
PYTHONPATH=connectors/a1_bank_readonly \
  python3 -m a1_bank_readonly sync-status \
  --state /absolute/private/path/bank-sync.sqlite3 \
  --profile-binding-sha256 <validated-profile-sha256>
```

Export one completed run for governed Odoo intake. Both paths must be absolute;
the private Ed25519 key must be an owner-only mode-0600 regular file, and the
output directory must be owner-only mode 0700:

```bash
PYTHONPATH=connectors/a1_bank_readonly \
  python3 -m a1_bank_readonly export-projection \
  --state /absolute/private/path/bank-sync.sqlite3 \
  --run-id <completed-run-id> \
  --signing-key /absolute/private/path/projection-signing-key.pem \
  --output /absolute/private/path/inbox/<completed-run-id>.zip
```

The command emits only the projection SHA-256, approved public-key SHA-256, and
row counts. The canonical ZIP contains deterministic gzipped account and
transaction rows, a manifest, checksums, public key, and signature. Odoo keeps
the bundle and normalized versions immutable, quarantines any contract,
currency, chronology, or reconciliation failure, and never creates native
accounting, payment, or bank-statement rows.

There is intentionally no generic production CLI that accepts a token on the
command line. `sync-sandbox` accepts only a credential-file path or systemd
credential directory and requires `--approve-networked-sandbox-sync`. It never
prints the credential, endpoint, account, or transaction content. This command
is for provider certification only; production stays disabled until the exact
private contract, customer evidence, network-enabled Linux receipts, and signed
provider tuple exist.

Run a reviewed sandbox profile manually with:

```bash
PYTHONPATH=connectors/a1_bank_readonly \
  python3 -m a1_bank_readonly sync-sandbox \
  --onboarding /absolute/private/sandbox-onboarding.json \
  --contract /absolute/private/sandbox-contract.json \
  --state /absolute/private/state/bank.sqlite3 \
  --inbox /absolute/private/inbox \
  --signing-key /absolute/private/inbox-signing-key.pem \
  --credential-file /absolute/private/runtime-credential.json \
  --audit-log /absolute/private/launcher-audit.jsonl \
  --through-date 2026-07-22 \
  --initial-start-date 2026-01-01 \
  --approve-networked-sandbox-sync
```

For mTLS, add `--client-certificate` and `--client-private-key`. The certificate
must match the SHA-256 in the signed profile and every credential/key file must
be an owner-only mode `0400` or `0600` regular file. The credential JSON is
canonical and exact-profile-bound; OAuth profiles accept only a bearer
`Authorization` header. Systemd uses `LoadCredential` instead of command-line
secret values.

## Signed customer/provider activation

The activation certifier consumes one owner-only mode-0700 directory. It
requires `sandbox-onboarding.json`, `sandbox-contract.json`, and ten distinct
canonical mode-0600 gate receipts:

- `bank-contract-entitlement.json`;
- `read-only-confirmation.json`;
- `production-h5.json`;
- `secret-store.json`;
- `network-allowlist.json`;
- `sandbox-tie-out.json`;
- `customer-reconciliation.json`;
- `linux-amd64.json`;
- `linux-arm64.json`;
- `owner-activation.json`.

Every gate is bound to the exact customer profile and sandbox contract. The
Linux gates must explicitly prove a native, network-enabled, exact launcher
that made only approved reads, emitted no secrets, exposed no write method, and
cleaned up. Provider-off receipts cannot satisfy them. The final signed body
also binds the current A1 release tuple, connector tree, Linux lock, latest
completed reconciliation, and exported projection. A failed or later run,
changed projection, changed evidence, stale receipt, wrong public key, or
connector/release drift invalidates activation.

Create customer-specific activation keys only inside that private directory:

```bash
PYTHONPATH=.:connectors/a1_bank_readonly \
  python3 scripts/bank_provider_activation.py keygen \
  --cert-dir /absolute/private/customer/bank-cert
```

After all external evidence exists and the latest sandbox/customer run is
reconciled and projected, issue the short-lived receipt with an explicit
approval flag:

```bash
PYTHONPATH=.:connectors/a1_bank_readonly \
  python3 scripts/bank_provider_activation.py issue \
  --cert-dir /absolute/private/customer/bank-cert \
  --state /absolute/private/customer/bank-sync.sqlite3 \
  --issued-at 2026-07-20T04:00:00Z \
  --expires-at 2026-08-10T04:00:00Z \
  --approve-production-activation
```

The command is deliberately unusable with the current provider-off evidence.
No production receipt is stored in this repository, and version 0.5.0 still
opens no live network path by itself.

Validate the provider-off Linux lock and its adversarial tests with:

```bash
make bank-linux-validate
```

An authorized release engineer can rebuild the dual-architecture evidence into
a new owner-only path with `make bank-linux-certify BANK_LINUX_EVIDENCE=...`.
The resulting receipt explicitly records that no credential was loaded, no
network/provider operation was attempted, no write capability was present, and
production/provider activation remained false.
