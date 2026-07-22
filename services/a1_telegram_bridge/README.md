# A1 Telegram Bridge

Serves the governed [A1 Agent](../a1_agent/README.md) over Telegram. The bridge
owns transport, identity, and channel privacy. Financial and operational data
answers remain deterministic and gateway-bound; optional ordinary conversation
is clearly labelled local-model text with no A1 data access.

## Boundaries

- **Governed data path.** Every message first goes to `A1Agent.handle()`, which
  plans deterministically and calls only governed Copilot gateway capabilities.
  Counterparty figures come verbatim from the reporting ledger; prose from a
  model that fails to make a tool call is discarded.
- **DM-only ingestion.** Any update whose `chat.type` is not `private` is
  dropped before it is parsed, logged, or audited.
- **Identity-bound.** A chat is served only if it is in the registry with an
  explicit Odoo actor/company/role. Identity never comes from the message,
  so a sender cannot influence the `AgentContext` the agent receives.
- **Outbound only.** Long-polling; the bridge never binds a port, so no
  inbound webhook has to be exposed from an on-premise host.
- **Pseudonymous audit.** Message bodies can carry counterparties and amounts;
  the trail records only keyed HMACs for the chat and message plus an outcome.
  Raw chat IDs remain only in the required mode-0600 identity allowlist.
- **Owner-only state.** Registry, token, Odoo key, audit key, cursor,
  preferences, and audit files are no-follow and owner-only. Cursor and
  preferences use atomic replacement; malformed state fails closed.
- **Bounded retention.** Audit records older than the configured 1-365 day
  period are logically removed at startup. This is an application-level
  guarantee, not a claim of physical erasure from snapshots or storage media.

## Run

```bash
install -d -m 0700 /var/lib/a1-telegram-bridge
install -m 0600 a1-telegram-identities.example.json /etc/a1-suite/telegram-identities.json
openssl rand -out /etc/a1-suite/telegram-audit-hmac.key 32
chmod 0600 /etc/a1-suite/telegram-audit-hmac.key
cp a1-telegram-bridge.env.example /etc/a1-suite/a1-telegram-bridge.env
# Fill in the registry. Place bot and Odoo API tokens directly in their
# configured mode-0400/0600 files; never put either value on a command line.
set -a && . /etc/a1-suite/a1-telegram-bridge.env && set +a
./bin/a1-telegram-bridge --once     # one poll batch, for smoke testing
./bin/a1-telegram-bridge            # long-poll
```

An empty, unreadable, symlinked, over-permissive, duplicated, or malformed
registry refuses to start. Plain environment tokens are rejected unless the
explicit development-only override is enabled.

## Tests

`pytest tests/test_telegram_bridge.py` from the repo root.
