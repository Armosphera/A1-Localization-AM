# A1 Read-Only Bank Connector

This independently versioned connector provides the deterministic data plane
for an exact bank-supplied sandbox contract. Version 0.3.0 adds a canonical,
Ed25519-signed normalized projection bundle to the existing GET-only client,
bounded retry/rate controls, overlap-window incremental synchronization,
owner-only SQLite cursor/read model, expiring run leases with attempt fencing,
atomic signed raw-page bundles, immutable account and transaction versions, and
source-control reconciliation.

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

There is intentionally no generic live-sync CLI that accepts a token on the
command line. The separately signed launcher must inject authentication headers
from Docker secrets or systemd credentials after the real bank sandbox contract
is certified. Production stays disabled until that evidence exists.

Validate the provider-off Linux lock and its adversarial tests with:

```bash
make bank-linux-validate
```

An authorized release engineer can rebuild the dual-architecture evidence into
a new owner-only path with `make bank-linux-certify BANK_LINUX_EVIDENCE=...`.
The resulting receipt explicitly records that no credential was loaded, no
network/provider operation was attempted, no write capability was present, and
production/provider activation remained false.
