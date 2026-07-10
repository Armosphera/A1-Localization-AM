# Research Validation Snapshot v0.7

Checked topics for this stage:

- Odoo 19 external integration direction: JSON-2 replacement path; legacy XML-RPC/JSON-RPC are deprecated and scheduled for Odoo 20 removal.
- MCP transport policy: stdio and Streamable HTTP are supported transports; A1 keeps stdio/local-first by default.
- OCA/Odoo translations: Weblate is the correct translation governance path for OCA and current Odoo community translations.

Implementation consequence:

- A1 CI and mock E2E target JSON-2 only.
- MCP tool policy assumes local stdio by default.
- Armenian localization remains Weblate-first, A1 fallback second.
