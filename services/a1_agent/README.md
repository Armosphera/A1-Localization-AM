# A1 Agent

**License:** LGPL-3.0-only

`a1_agent` is a local operational assistant for A1 Suite. It accepts plain
Armenian, English, Russian, or Arabic requests, produces one bounded plan, and calls the
existing A1 Copilot Unix gateway with a typed capability. It uses no language
model and opens no network listener.

The first release can:

- check local Copilot/provider status;
- ask citation-required Armenian legal and tax questions;
- inspect Armsoft synchronization status, supplier balances, exact document
  traces, reconciliation gates, and quarantined records;
- propose a read-only Armsoft synchronization, then stop until an A1 Copilot
  Owner gives a separate idempotent confirmation.

Document tracing accepts exactly one explicit document number or source UUID;
it never treats an unlabelled amount, date, quantity, or price as a document
identity. It cannot mutate Armsoft, create or post native Odoo accounting records, move
money, change permissions, enable Telegram/WhatsApp, or bypass a customer gate.

## Try the planner without a running gateway

```bash
env PATH="$PWD/.venv/bin:$PATH" \
  services/a1_agent/bin/a1-agent --plan "Ստուգիր Armsoft-ի համաժամացման վիճակը" --json
```

## Use it with A1 Suite

The trusted actor and company IDs must come from Odoo or an approved local
bridge. They are not model-controlled values. The socket default matches the
packaged Copilot systemd service.

```bash
export A1_AGENT_ACTOR_ID=<odoo-user-id>
export A1_AGENT_COMPANY_ID=<odoo-company-id>
export A1_AGENT_ROLE=viewer

env PATH="$PWD/.venv/bin:$PATH" services/a1_agent/bin/a1-agent --check
env PATH="$PWD/.venv/bin:$PATH" services/a1_agent/bin/a1-agent
env PATH="$PWD/.venv/bin:$PATH" \
  services/a1_agent/bin/a1-agent --ask "Ի՞նչ է պահանջում ՀՀ հարկային օրենքը ..."
```

An owner can request Armsoft evidence by setting `A1_AGENT_ROLE=owner`. Natural
language never starts synchronization. After reviewing the warning, the owner
must use a separate explicit command with a unique key:

```bash
env PATH="$PWD/.venv/bin:$PATH" \
  services/a1_agent/bin/a1-agent --confirm-armsoft-sync manual-2026-07-19-001
```

Use `--json` for an Odoo, OpenClaw, Telegram, or other approved bridge. Every
response contains `status`, `summary`, `next_actions`, and `artifacts`, plus the
public plan and curated result. External channels still fail closed unless the
existing Copilot gateway policy separately enables the channel and its trusted
sender mapping.

## Recovery

- `GatewayUnavailable`: verify the local systemd service and Unix socket; never
  replace it with a public TCP listener.
- `GatewayDenied`: inspect the company, user, role, channel, provider, and
  customer activation gates; do not bypass them.
- `GatewayProtocolError`: run the agent and Copilot contract tests and keep the
  versions aligned.
