# Deliverable 002 — Research, Specifications, and Implementation Gate

## Conclusion

This deliverable moves **A1 Suite, built on Odoo Community 19** from approved concept to implementation-ready specification. It does not connect to the real local ERP/CRM, does not store real credentials, and does not attempt to replace Armenian accounting software. It defines the translation audit, OCA parity gate, ARLIS chart-of-accounts extraction path, local Legacy ERP MCP discovery checklist, and separate Armenian Legal RAG MCP.

## Approved scope

A1 Suite, built on Odoo Community 19 is an on-premise Armenian ERP package based on Odoo 19 Community.

Mandatory constraints:

```text
1. Use Odoo 19 Community as the ERP core.
2. Use OCA modules only after module-by-module approval and Odoo 19 test.
3. Do not use or copy Odoo Enterprise source code.
4. Provide Armenian localization through Weblate-first plus A1-controlled fallback PO files.
5. Finance is import-only/read-only for reporting and analytics.
6. Armenian Software/Armsoft or the client-approved accounting package remains the accounting source of truth.
7. Integrate with the existing local ERP/CRM through a LAN-only MCP, starting read-only.
8. Use the ARLIS official Armenian chart of accounts as reference/mapping data.
9. Build a separate Legal RAG MCP for Armenian legislation and export-oriented legal documentation.
```

## Files added or expanded in this deliverable

```text
docs/armenian_translation_audit.md
docs/oca_parity_matrix.md
docs/coa_extraction_spec.md
docs/legacy_erp_mcp_discovery_checklist.md
docs/legal_rag_mcp.md
docs/project_goal_prompt_codex_5_6.md
docs/sources.md
rag/schemas/legal_rag_postgres.sql
rag/sources/initial_legal_sources.yaml
scripts/extract_arlis_coa.py
tests/fixtures/arlis_coa_39n_excerpt.txt
tests/test_extract_arlis_coa.py
addons_oca/pins.yml.example
```

## Current engineering status

```text
Odoo/A1 skeleton: present
MCP skeletons: present
Translation pipeline: specified and scaffolded
OCA parity matrix: specified, not yet approved for installation
ARLIS COA parser: offline-first parser skeleton with smoke test
Legal RAG: source catalog and PostgreSQL schema skeleton added
Legacy ERP: discovery checklist added, real connection blocked until explicit local approval
Tests: skeleton smoke tests pass without external systems
```

## Next gate

Before any real integration work, collect these local inputs:

```text
1. A copy of the existing ERP/CRM screen flow or database/export documentation.
2. A sample read-only export from the legacy system.
3. A sample daily Armenian Software/Armsoft journal export in XML/XLSX/CSV.
4. A confirmed Armenian language code from a running Odoo 19 instance.
5. A legal decision on public product naming involving the word Odoo.
6. A1 brand graphics from the dev folder or uploaded asset archive.
```
