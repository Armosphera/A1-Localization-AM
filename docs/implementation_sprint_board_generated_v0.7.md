# A1 Suite, built on Odoo Community 19 - Implementation Sprint Board v0.7

## Conclusion

This board converts approved governance epics into implementation work that Codex or developers can execute in controlled increments. Live LAN discovery, real credentials and accounting writes remain outside the offline board.

| Sprint | Epic | Objective | Gate | Status | Definition of Done |
|---:|---|---|---|---|---|
| 1 | EPIC-001: Odoo 19 Community base package | Create a reproducible on-premise Odoo 19 Community base with A1/OCA add-on paths, PostgreSQL, filestore, backup hooks and smoke tests. | GATE-01-BASE-BUILD | Planned | Gate passes and tests are updated. |
| 2 | EPIC-002: OCA parity governance | Convert the OCA candidate matrix into explicit approvals, pins and compatibility test decisions for Odoo 19. | GATE-02-OCA | Planned | Gate passes and tests are updated. |
| 3 | EPIC-003: Armenian localization | Produce reviewed Armenian translation pack using Odoo/OCA Weblate as baseline and A1 fallback PO files for missing strings. | GATE-03-TRANSLATION | Planned | Gate passes and tests are updated. |
| 4 | EPIC-004: Official Armenian COA reference | Extract, review and approve ARLIS N 39-Ն chart of accounts as a reference/mapping layer only. | GATE-04-COA | Planned | Gate passes and tests are updated. |
| 5 | EPIC-005: Import-only finance | Implement canonical CSV/XML/XLSX daily journal import, validation, quarantine, immutable ledger projection and reporting views. | GATE-05-IMPORT | Planned | Gate passes and tests are updated. |
| 6 | EPIC-006: Legacy ERP MCP | Run local read-only discovery against the existing ASP.NET WebForms ERP/CRM, produce redacted field maps and staged non-accounting payloads. | GATE-06-LEGACY-DISCOVERY | Planned | Gate passes and tests are updated. |
| 7 | EPIC-007: Odoo JSON-2 integration contract | Use Odoo 19 JSON-2 for staging and read-only reporting integrations, avoiding new XML-RPC/legacy JSON-RPC implementation. | GATE-07-ODOO-STAGING | Planned | Gate passes and tests are updated. |
| 8 | EPIC-008: Legal RAG MCP | Build separate cited Armenian legislation RAG for business operations, tax/customs/export documents and source version tracking. | GATE-08-LEGAL-RAG | Planned | Gate passes and tests are updated. |
| 9 | EPIC-009: Security and operations hardening | Implement deployment hardening, MCP threat controls, backup encryption, audit logging, release gates and rollback procedures. | GATE-09-SECURITY | Planned | Gate passes and tests are updated. |
| 10 | EPIC-010: UAT and controlled release | Execute UAT scripts, reconcile finance imports, validate translations, validate staging and approve go-live with rollback plan. | GATE-10-UAT | Planned | Gate passes and tests are updated. |

## Guardrails

- Do not use Odoo Enterprise source code.
- Do not commit secrets.
- Do not connect to the real legacy ERP from CI.
- Do not enable accounting write models in Odoo.
- Do not answer Legal RAG questions without citations.
