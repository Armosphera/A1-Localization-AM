# A1 Telegram Bridge

Serves the model-off [A1 Agent](../a1_agent/README.md) over Telegram. The
bridge owns transport and identity; it owns no reasoning.

## Boundaries

- **Model-off.** Every message goes to `A1Agent.handle()`, which plans
  deterministically and calls only governed Copilot gateway capabilities.
  No LLM sits on this path, so no answer can be invented — if the agent
  cannot serve a request, the bridge relays that refusal.
- **DM-only ingestion.** Any update whose `chat.type` is not `private` is
  dropped before it is parsed, logged, or audited.
- **Identity-bound.** A chat is served only if it is in the registry with an
  explicit Odoo actor/company/role. Identity never comes from the message,
  so a sender cannot influence the `AgentContext` the agent receives.
- **Outbound only.** Long-polling; the bridge never binds a port, so no
  inbound webhook has to be exposed from an on-premise host.
- **Digest-only audit.** Message bodies can carry counterparty names and
  amounts; the trail records only chat id, sha256, and outcome.

## Run

```bash
cp a1-telegram-bridge.env.example /etc/a1-suite/a1-telegram-bridge.env
cp a1-telegram-identities.example.json /etc/a1-suite/telegram-identities.json
# fill in the registry, put the bot token in a mode-0600 file
set -a && . /etc/a1-suite/a1-telegram-bridge.env && set +a
./bin/a1-telegram-bridge --once     # one poll batch, for smoke testing
./bin/a1-telegram-bridge            # long-poll
```

An empty or unreadable registry refuses to start rather than serving nobody
silently.

## Tests

`pytest tests/test_telegram_bridge.py` from the repo root.
