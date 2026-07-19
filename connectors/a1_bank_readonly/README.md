# A1 Read-Only Bank Connector

This independently versioned connector provides the deterministic data plane
for an exact bank-supplied sandbox contract. Version 0.2.0 adds a GET-only
client, bounded retry/rate controls, overlap-window incremental synchronization,
an owner-only SQLite cursor/read model, expiring run leases with attempt fencing,
atomic signed raw-page bundles, immutable account and transaction versions, and
source-control reconciliation.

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

There is intentionally no generic live-sync CLI that accepts a token on the
command line. The separately signed launcher must inject authentication headers
from Docker secrets or systemd credentials after the real bank sandbox contract
is certified. Production stays disabled until that evidence exists.
