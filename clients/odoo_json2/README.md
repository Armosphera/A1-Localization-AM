# A1 Odoo JSON-2 client

Small stdlib-only Python client for Odoo 19 JSON-2 integration. It is intended for staging calls from MCP services and offline smoke tests.

Rules:

- use `/json/2/{model}/{method}` only;
- use bearer API key authentication;
- send `X-Odoo-Database` when one domain serves multiple databases;
- do not add XML-RPC or legacy JSON-RPC fallback without explicit migration approval.
