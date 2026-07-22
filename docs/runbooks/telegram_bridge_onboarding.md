# Telegram Bridge Onboarding

## Status

The A1 Telegram bridge is an optional outbound-only long-poll channel. Version
0.2.0 has a hardened local privacy boundary, but it is not a generic production
activation. Each customer still needs a registered bot, reviewed sender
registry, private token custody, native Linux and sidecar evidence, voice-model
certification where voice is enabled, and a signed customer activation tuple.

The bridge never opens a listener. It accepts private chats only and binds each
chat to an existing A1 actor, company, gateway role, locale, and channel role.
Financial values come from governed gateway or reporting-ledger reads. A local
model may assist ordinary conversation, but it has no A1 data access and its
text is visibly labelled. Model prose is never accepted as a financial tool
result.

## Required Private Files

Create these directly on the customer host. Never commit them or paste their
contents into chat, shell history, Odoo, or a ticket.

| File | Required mode | Purpose |
|---|---:|---|
| `telegram-bot-token` | `0400` or `0600` | Exact Telegram Bot API token. |
| `telegram-odoo-api-key` | `0400` or `0600` | Least-privilege Odoo JSON-2 key, if reporting/tasks are enabled. |
| `telegram-audit-hmac.key` | `0400` or `0600` | Exactly 32 random bytes for local pseudonyms. |
| `telegram-identities.json` | `0600` | Reviewed chat-to-A1 identity registry. |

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

## Secret Rules

Production uses file references only:

```text
A1_TELEGRAM_BOT_TOKEN_FILE=/etc/a1-suite/telegram-bot-token
A1_BRIDGE_ODOO_APIKEY_FILE=/etc/a1-suite/telegram-odoo-api-key
A1_TELEGRAM_AUDIT_KEY_FILE=/etc/a1-suite/telegram-audit-hmac.key
```

Plain token or Odoo-key environment values are rejected. The sole override,
`A1_TELEGRAM_ALLOW_ENV_SECRETS_FOR_DEVELOPMENT=true`, is for disposable local
development and cannot serve as production evidence.

## Upgrade From 0.1.0

1. Stop the bridge.
2. Make the state directory mode `0700`.
3. Make existing `offset`, `prefs.json`, and `audit.jsonl` files mode `0600`.
4. Make the registry mode `0600` and validate its locales and roles.
5. Create the customer-specific 32-byte audit key.
6. Move bot and Odoo API tokens into their configured files.
7. Start once with `--once` and inspect only the value-free exit status.

At startup, retained version-1 audit rows are converted to keyed version-2
rows, and numeric preference keys are converted to keyed pseudonyms. Invalid
or ambiguous legacy state fails closed instead of being discarded silently.

## Verification

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=services/a1_agent:services/a1_telegram_bridge \
  python3 -m pytest -q tests/test_telegram_bridge.py
```

A production activation must additionally prove the exact bot registration,
customer sender review, Telegram API egress, secret-store receipt, native
Linux service unit, Copilot gateway identity, enabled local model/voice tuples,
privacy decision, rollback, and owner approval. This repository contains no
bot token, customer chat ID, production registry, or production receipt.
