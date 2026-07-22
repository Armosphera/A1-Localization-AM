# Telegram Bridge Onboarding

## Status

The A1 Telegram bridge is an optional outbound-only long-poll channel. Version
0.3.0 includes the hardened privacy boundary and a fail-closed signed
customer-bound activation receipt. The shipped runtime is `disabled`, no
provider credential or customer registry is included, and no production
receipt exists in the distribution. The signed customer-bound activation receipt
is therefore a deployment artifact, never a packaged default.

Owner authorization can satisfy only the `owner_activation` gate. It cannot
replace bot registration, sender review, privacy/retention review, native Linux
execution, bounded egress, sidecar certification, secret custody, rollback, or
the voice-specific model and consent evidence. Every production receipt is
short-lived and bound to the exact customer, bot ID, registry hash, contract,
release tuple, enabled features, retention, gateway socket, and gate receipts.

The bridge never opens a listener. It accepts private chats only and binds each
chat to an existing A1 actor, company, gateway role, locale, and channel role.
Financial values come from governed gateway or reporting-ledger reads. Model
prose is never accepted as a financial tool result.

## Required Private Files

Create these directly on the customer host. Never commit them or paste their
contents into chat, shell history, Odoo, or a ticket.

| File | Required mode | Purpose |
|---|---:|---|
| `telegram-bot-token` | `0400` or `0600` | Exact Telegram Bot API token. |
| `telegram-odoo-api-key` | `0400` or `0600` | Least-privilege Odoo JSON-2 key when reporting/tasks are enabled. |
| `telegram-audit-hmac.key` | `0400` or `0600` | Exactly 32 random bytes for local pseudonyms. |
| `telegram-identities.json` | `0600` | Reviewed chat-to-A1 identity registry. |
| `telegram-activation-private.pem` | `0600` | Offline/customer activation signer; not required by the service. |
| `telegram-activation-public.pem` | `0600` or `0644` | Activation verifier used by the service. |
| `telegram-activation.json` | `0600` | Exact signed production activation. |
| `telegram-evidence/` | directory `0700`, files `0600` | Exact current activation gate receipts. |

Create the audit key without printing it:

```bash
openssl rand -out /etc/a1-suite/telegram-audit-hmac.key 32
chmod 0600 /etc/a1-suite/telegram-audit-hmac.key
```

The HMAC key is customer-specific. Rotating it changes every audit and
preference pseudonym; treat rotation as an explicit state-migration event.

## Registry Contract

The registry is strict JSON. Duplicate keys, symlinks, extra Telegram fields,
duplicate chat IDs, invalid roles, and unsafe permissions fail startup.

Each Telegram entry may contain only:

- `channel`: exactly `telegram`;
- `chat_id`, `actor_id`, `company_id`: positive integers;
- `role`: `viewer` or `owner`;
- `locale`: `auto`, `hy_AM`, `ru_RU`, `en_US`, or `ar`;
- `roles`: a unique subset of `reporting` and `tasks`.

An empty Telegram registry refuses to start. Group, supergroup, channel,
edited, oversized, and unsupported message payloads are discarded before the
agent or audit path.

## Activation Evidence

Text-only production requires exactly these nine files in the evidence
directory:

```text
bot-registration.json
sender-allowlist-review.json
privacy-retention-review.json
native-linux-runtime.json
egress-policy.json
sidecar-certification.json
secret-store.json
rollback-test.json
owner-activation.json
```

Voice adds exactly `model-voice-tuple.json` and `voice-consent-review.json`.
Each file is canonical JSON, current for no more than 31 days, and bound to the
same customer profile, bot ID, registry, contract, release tuple, feature hash,
and retention period. Each gate must carry a distinct source-artifact SHA-256;
copying one approval across gates fails validation. Unsupported or missing
files fail closed.

Generate the keypair in one new owner-only directory:

```bash
install -d -m 0700 /etc/a1-suite/telegram-activation
python3 scripts/telegram_activation.py keygen \
  --private-key /etc/a1-suite/telegram-activation/activation-private.pem \
  --public-key /etc/a1-suite/telegram-activation/activation-public.pem
```

After the independent gate tools have produced every required receipt, issue
the activation. The command validates the signed A1 release tuple and all gate
bindings before creating a new receipt:

```bash
python3 scripts/telegram_activation.py issue \
  --registry /etc/a1-suite/telegram-identities.json \
  --bot-token-file /etc/a1-suite/telegram-bot-token \
  --customer-profile-id CUSTOMER_PROFILE_ID \
  --audit-retention-days 30 \
  --gateway-socket /run/a1-suite-copilot/copilot.sock \
  --evidence-dir /etc/a1-suite/telegram-evidence \
  --activation-public-key /etc/a1-suite/telegram-activation/activation-public.pem \
  --private-key /etc/a1-suite/telegram-activation/activation-private.pem \
  --output /etc/a1-suite/telegram-activation/activation.json \
  --issued-at YYYY-MM-DDTHH:MM:SSZ \
  --expires-at YYYY-MM-DDTHH:MM:SSZ \
  --approve-production-activation
```

Add `--voice-enabled` only when the two voice gates are present and passing.
The activation private key should be removed from the runtime host or returned
to the approved offline secret store after issuance.

## Local State Boundary

Create the state directory before launch:

```bash
install -d -m 0700 /var/lib/a1-telegram-bridge
```

The bridge creates `offset`, `prefs.json`, and `audit.jsonl` as mode-0600
regular files. Cursor and preference updates use fsync-backed atomic
replacement. Preferences are keyed by chat HMAC, not raw chat ID. Audit rows
contain only a keyed chat HMAC, keyed message HMAC, bounded outcome, UTC time,
and schema version. Message text and voice payloads are not persisted by this
state layer.

Audit retention defaults to 30 days and accepts 1-365 days. Expired records
are logically removed on startup. This does not claim physical erasure from
filesystem snapshots, copy-on-write history, backups, or SSD remapping.

## Runtime Modes

The package example uses `A1_TELEGRAM_RUNTIME_MODE=disabled`. Disposable local
development requires both `development` mode and
`A1_TELEGRAM_ALLOW_DEVELOPMENT_RUNTIME=true`. Plain token or Odoo-key
environment values additionally require the development-only secret override.
Neither override is accepted in production.

Production uses
`packaging/systemd/a1-suite-telegram-bridge.service` and the matching
environment contract. The unit has no `[Install]` target, so it cannot be
enabled accidentally. Its `ExecStartPre` validates the exact signed release
tuple, activation, evidence, state permissions, local service endpoints, and
voice guard before the process may open a provider connection.

Run the same preflight manually before an explicit service start:

```bash
set -a
. /etc/a1-suite/telegram-bridge.env
set +a
python3 scripts/telegram_activation.py validate-env \
  --distribution-root /opt/a1-suite/current --extracted-source
```

## Upgrade From 0.2.0

1. Stop the bridge and keep it disabled.
2. Preserve the mode-0700 state directory and mode-0600 state files.
3. Set the package runtime to `disabled`; remove any direct production boolean.
4. Validate the exact registry, bot, contract, release, retention, and feature set.
5. Produce the independent evidence gates and signed activation receipt.
6. Install the service/environment contract and run `validate-env`.
7. Start the unit explicitly only after the preflight reports PASS.

## Verification

```bash
make telegram-bridge-validate
```

The repository contains no bot token, customer chat ID, production registry,
production gate evidence, or signed production activation. Provider and
customer deployment remain disabled until those external facts are certified.
