# Codex 5.6 Implementation Prompt — A1 Suite by Odoo

Use this as the implementation prompt for a future coding agent.

```text
PROJECT TITLE
Build “A1 Suite by Odoo” — an Armenian on-premise ERP distribution based on Odoo 19 Community, with OCA/custom enterprise-parity modules, full Armenian localization, local legacy ERP MCP integration, official Armenian chart of accounts reference, import-only finance reporting, and a separate Armenian legislation RAG MCP.

PRIMARY GOAL
Create a production-grade repository skeleton and first implementation foundation for A1 Suite by Odoo.

The product must be an on-premise/self-hosted package for Armenian businesses. It must use Odoo 19 Community as the ERP core, OCA modules where legally and technically suitable, and A1 custom modules where OCA does not provide required functionality. Do not use or copy Odoo Enterprise source code.

CRITICAL ACCOUNTING RULE
A1 Suite by Odoo must NOT replace Armenian Software/Armsoft or any existing official Armenian accounting system. Accounting in Odoo must be restricted to import-only/read-only reporting and analytics.

The official legal accounting source of truth remains Armenian Software/Armsoft or the client’s existing official accounting package. A1/Odoo may import daily journal entries and account mappings only to produce management reports, financial statement views, dashboards, reconciliations, and financial analysis.

Do not implement manual posting, manual journal editing, tax filing, or official accounting workflows in Odoo.

REPOSITORY STRUCTURE
Create and maintain this structure:

a1-suite-by-odoo/
├── README.md
├── .env.example
├── docker-compose.yml
├── addons_a1/
├── addons_oca/
├── mcp/
│   ├── a1-legacy-erp-mcp/
│   └── a1-legal-rag-mcp/
├── rag/
├── packaging/
├── scripts/
├── tests/
└── docs/

PHASE 1 — ODOO 19 COMMUNITY FOUNDATION
- Use Odoo 19 Community.
- Provide Docker/local deployment.
- PostgreSQL is required.
- Add addons_a1 and addons_oca paths.
- Never include Enterprise repository.
- Add smoke tests for startup/config structure.

PHASE 2 — OCA PARITY MATRIX
- Maintain docs/oca_parity_matrix.md.
- Do not install modules blindly.
- Pin only approved OCA repos/commits in addons_oca/pins.yml.
- Each module must pass license, install, upgrade, translation, security, performance, rollback gates.

PHASE 3 — ARMENIAN TRANSLATION
- Use Odoo/OCA Weblate first.
- If Armenian translations are missing/partial, build A1-controlled PO files.
- Verify final language code in Odoo 19 res.lang before locking hy or hy_AM.
- Run msgfmt and placeholder/tag checks.
- Build glossary for ERP/finance/legal/export/agriculture.

PHASE 4 — OFFICIAL ARMENIAN CHART OF ACCOUNTS
- Use ARLIS N 39-Ն as source metadata.
- Store as reference and mapping layer only.
- Implement models: a1.coa.source, a1.coa.version, a1.coa.account, a1.coa.mapping.
- Use scripts/extract_arlis_coa.py for offline-first extraction.
- Require human review before production fixture loading.

PHASE 5 — IMPORT-ONLY FINANCE
Implement:
- a1_armsoft_import
- a1_finance_reporting_readonly
- a1_security_lockdown

Rules:
- file hash unique
- debit total equals credit total
- period not locked unless reversal workflow
- all accounts mapped
- invalid rows quarantined
- imported batches immutable
- normal users cannot create/post accounting moves

Reports:
- Trial Balance
- General Ledger view
- P&L
- Balance Sheet
- Cash Flow
- XLSX exports
- dashboards

PHASE 6 — LEGACY ERP MCP
Build TypeScript MCP at mcp/a1-legacy-erp-mcp.
- Start with stdio transport.
- Optional HTTP transport binds to 127.0.0.1 only.
- Use env variables; never commit credentials.
- Browser automation disabled by default.
- Phase 1 read-only tools only.
- Add audit logging.
- Use mock server/tests before touching real ERP.

Tools:
legacy.health_check
legacy.login_check
legacy.discover_current_screen
legacy.get_record_by_fragment
legacy.search_partner
legacy.get_partner
legacy.search_product
legacy.get_product
legacy.get_stock_balance
legacy.get_sales_orders
legacy.get_shipments
legacy.get_invoices_readonly
legacy.export_table
legacy.delta_since
legacy.map_preview
odoo.stage_records
odoo.preview_batch
odoo.apply_batch

PHASE 7 — LEGAL RAG MCP
Build separate MCP at mcp/a1-legal-rag-mcp.
- Use PostgreSQL + pgvector for production.
- SQLite/FTS fallback is acceptable for local dev.
- Sources: ARLIS, SRC tax/customs, Ministry of Economy, Food Safety Inspection Body, National Single Window, trade.gov.am.
- Every answer must cite source metadata.
- Refuse uncited legal answers.

Tools:
legal.list_sources
legal.search
legal.answer
legal.get_act
legal.compare_versions
legal.check_export_requirements
legal.refresh_source
legal.validate_citations

PHASE 8 — ODOO JSON-2 INTEGRATION
- Use Odoo 19 JSON-2 for new external integrations.
- Use bearer API key and X-Odoo-Database when required.
- Avoid XML-RPC/legacy JSON-RPC for new code except explicit fallback.

PHASE 9 — TESTING
Required gates:
- Python syntax/test for Odoo modules and scripts.
- TypeScript lint/test for MCP servers.
- Translation QA.
- Import validation tests.
- COA extraction tests.
- Legal RAG citation tests.
- No real secrets committed.

NON-NEGOTIABLE RULES
1. Do not use Odoo Enterprise code.
2. Do not commit real credentials.
3. Do not run destructive actions against legacy ERP.
4. Do not implement official accounting in Odoo.
5. Do not expose local services directly to public internet.
6. Do not answer legal questions without citations.
7. Do not silently accept invalid financial imports.
8. Do not overwrite mappings without approval/audit.
9. Do not hardcode Armenian language code before checking Odoo/OCA.
10. Do not treat partial translations as complete.

FIRST OUTPUT EXPECTED
Produce a working skeleton with docs, tests, module manifests, MCP skeletons, COA extraction, Legal RAG schema/source registry, and CI/smoke test scripts. Do not connect to the real local ERP until the project owner explicitly approves local discovery.
```


DELIVERABLE 003 CONTINUATION
When continuing from the v0.3 package, preserve these new components:
- scripts/validate_armsoft_journal.py as the offline pre-flight validator for finance imports;
- scripts/validate_translations.py as the Armenian PO QA release gate;
- clients/odoo_json2 as the only default external Odoo client path;
- mcp/a1-legacy-erp-mcp AspNetWebFormsAdapter behind explicit env approval;
- mcp/a1-legal-rag-mcp LegalStore and mandatory citation behavior.

Next coding priority is to wire the finance validator into an Odoo import wizard without enabling official accounting in Odoo.

---

## v0.3 Implementation Continuation Instructions

The repository now contains an implementation prototype. Continue from this point, not from scratch.

### Immediate next engineering tasks

1. Keep `scripts/test.sh` passing.
2. Do not connect to the real legacy ERP unless a local discovery window is explicitly approved.
3. Extend `a1_armsoft_import` from CSV-only staging to XML/XLSX adapters after receiving real Armenian Software/Armsoft sample exports.
4. Replace fixture COA excerpts with a reviewed full ARLIS N 39-Ն extracted CSV/JSON snapshot under `data/raw` and `data/processed`.
5. Implement Odoo-side unit tests using Odoo test framework after Odoo 19 source is added.
6. Implement OCA compatibility automation from `addons_oca/pins.yml.example`.
7. Replace Legal RAG fixture engine with PostgreSQL + pgvector while preserving mandatory citation refusal behavior.
8. Implement MCP resources/prompts only after confirming the exact SDK version; keep tools read-only.
9. Implement Odoo JSON-2 staging calls using `clients/odoo_json2` and only against a local test Odoo database.
10. Keep Odoo accounting legal-posting workflows disabled.

### Definition of done for v0.4

- Full ARLIS COA extraction reviewed and loaded as reference data.
- Real Armenian Software/Armsoft sample journal export validated offline.
- Odoo wizard handles at least CSV plus one real approved source format.
- Legacy MCP local discovery report completed using read-only methods.
- Legal RAG database indexes at least ARLIS and SRC fixtures with source hashes.
- All tests pass and no secrets are committed.
