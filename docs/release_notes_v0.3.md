# A1 Suite, built on Odoo Community 19 — v0.3 Prototype Release Notes

## Purpose

v0.3 converts the v0.2 research/specification pack into a safer implementation prototype. It is still not a production ERP build.

## Added

- Standalone Python finance import validator under `libs/a1_finance_import`.
- Odoo CSV staging wizard for daily journal imports.
- Legacy ERP MCP safety gates: mock adapter by default, real discovery approval flag, write tools blocked.
- Legacy ERP staging batch/record Odoo models.
- Offline Legal RAG fixture engine with SQLite FTS5 and mandatory citation behavior.
- Tests for COA extraction, finance validation, Odoo JSON-2 client shape, and Legal RAG citations.
- v0.3 UAT plan, finance import data contract, MCP threat model and cutover plan.

## Still blocked by design

- No real connection to `172.16.10.111`.
- No real credentials in the repository.
- No Odoo accounting posting workflow.
- No write/destructive MCP tools.
- No automatic OCA module installation.
- No production legal advice generation without source review and citation validation.

## Acceptance gate for v0.4

v0.4 may start approved local discovery if all are true:

1. service-account password is rotated and stored in vault/.env only;
2. `LEGACY_ERP_ADAPTER=aspnet_webforms` or another approved adapter is selected locally;
3. `LEGACY_ERP_REAL_DISCOVERY_APPROVED=true` is set only during a scheduled discovery window;
4. discovery is read-only and audit logs are retained;
5. no screen scraping/browser automation is used unless explicitly approved.
