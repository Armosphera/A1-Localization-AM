# A1 Telegram Bridge

Serves the governed [A1 Agent](../a1_agent/README.md) over Telegram. The bridge
owns transport, identity, and channel privacy. Financial and operational data
answers remain deterministic and gateway-bound; optional ordinary conversation
is clearly labelled local-model text with no A1 data access.

Version `0.3.0` ships disabled. Production requires a short-lived Ed25519
activation bound to the exact customer, bot, identity registry, transport
contract, A1 release tuple, feature set, retention period, local gateway, and
independent evidence gates. The repository contains no production receipt or
provider credential.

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
- **Fail-closed activation.** Owner approval is one required gate, not a
  substitute for provider registration, privacy, Linux, egress, sidecar,
  secret-store, rollback, or optional voice certification.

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
A1_TELEGRAM_RUNTIME_MODE=development \
A1_TELEGRAM_ALLOW_DEVELOPMENT_RUNTIME=true \
  ./bin/a1-telegram-bridge --once
```

An empty, unreadable, symlinked, over-permissive, duplicated, or malformed
registry refuses to start. Plain environment tokens are rejected unless the
explicit development-only override is enabled.

Production uses the systemd unit and environment contract under
`packaging/systemd/`. Its preflight validates the signed A1 release tuple and
the customer activation before any provider request. See
`docs/runbooks/telegram_bridge_onboarding.md` for evidence and issuance steps.

## Tests

Run `make telegram-bridge-validate` from the repo root.
