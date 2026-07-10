# ADR-001: Use Odoo JSON-2 for new integrations

## Status
Accepted for A1 Suite v0.7.

## Decision
All new A1 external integration code must target Odoo 19 JSON-2 endpoints. XML-RPC and legacy JSON-RPC may only be used for temporary migration tooling with explicit approval.

## Rationale
Odoo 19 documentation identifies XML-RPC and JSON-RPC endpoints as deprecated and scheduled for removal in Odoo 20. JSON-2 is the replacement integration path.

## Consequences
- A1 MCP staging client uses `/json/2/{model}/{method}`.
- API calls must use bearer API keys and database header where needed.
- CI must reject accidental legacy endpoint references in new integration code when a future checker is added.
