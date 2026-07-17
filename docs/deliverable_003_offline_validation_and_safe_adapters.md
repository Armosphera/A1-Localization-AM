# Deliverable 003 — Offline validation and safe adapter scaffold

## Conclusion

v0.3 moves A1 Suite, built on Odoo Community 19 from pure specification into the first implementation-grade offline validation layer. The package still does **not** connect to the live legacy ERP and still does **not** implement official accounting in Odoo. It adds pre-flight validators, safer MCP adapter scaffolding, JSON-2 client foundation, and RAG citation controls.

## Added in v0.3

### 1. Armsoft / Armenian Software daily journal validator

File: `scripts/validate_armsoft_journal.py`

Purpose:

- validate CSV exports before Odoo import;
- calculate file SHA-256;
- normalize headers;
- parse dates and amounts;
- verify debit total equals credit total;
- verify account code format;
- optionally verify account codes against an approved mapping CSV;
- output a JSON validation report;
- return non-zero status in CI when a file must be quarantined.

This supports the import-only/read-only accounting rule.

### 2. Armenian translation QA validator

File: `scripts/validate_translations.py`

Purpose:

- check Armenian `.po` files before release;
- detect missing printf placeholders such as `%(name)s`;
- detect missing brace placeholders such as `{name}`;
- detect broken HTML/XML tag preservation;
- warn on empty critical ERP strings.

This does not replace Odoo/OCA Weblate. It is an additional A1 release gate.

### 3. Odoo JSON-2 client foundation

Path: `clients/odoo_json2/`

Purpose:

- standardize Odoo 19 external integration through `/json/2/{model}/{method}`;
- use bearer API key authentication;
- optionally send `X-Odoo-Database`;
- reject invalid model/method names;
- avoid legacy XML-RPC/JSON-RPC fallback by default.

### 4. Legacy ERP MCP ASP.NET WebForms adapter scaffold

Path: `mcp/a1-legacy-erp-mcp/src/adapters/AspNetWebFormsAdapter.ts`

Purpose:

- prepare safe local discovery for the existing `main.aspx` ERP/CRM;
- parse ASP.NET hidden fields such as `__VIEWSTATE` and `__EVENTVALIDATION`;
- extract navigation links from downloaded HTML;
- redact sensitive fields from previews;
- require `LEGACY_ERP_REAL_DISCOVERY_ENABLED=true` before any real network access;
- leave browser automation disabled by default.

### 5. Legal RAG citation store scaffold

Path: `mcp/a1-legal-rag-mcp/src/store/LegalStore.ts`

Purpose:

- represent legal documents with metadata and citation URLs;
- support fixture-mode search;
- refuse answers when no grounded citations are found;
- keep legal RAG separate from ERP/MCP integration.

### 6. Expanded tests

`bash scripts/test.sh` now checks the Python implementation through pytest and fallback smoke checks:

- Python syntax;
- ARLIS COA parser smoke;
- balanced Armsoft journal acceptance;
- unbalanced Armsoft journal quarantine;
- `.po` placeholder/tag validation;
- Python unit tests if `pytest` is installed.

## Acceptance status

| Area | Status |
|---|---|
| Real legacy ERP connection | Not performed |
| Real credentials in repository | Not present |
| Official accounting in Odoo | Not implemented |
| Import-only finance validator | Added |
| Armenian translation QA | Added |
| Odoo JSON-2 client | Added |
| Legal RAG citation enforcement | Added |
| Full production ARLIS COA | Not yet loaded; extraction workflow only |

## Next implementation step

Deliverable 004 should focus on **Odoo module hardening and supervised discovery readiness**:

1. harden the preliminary Odoo CSV import wizard so it reuses the standalone validator/library behavior exactly;
2. add XML/XLSX parsing paths after sample Armenian Software/Armsoft exports are provided;
3. create mapping approval views for source accounts → official COA → A1 reporting accounts;
4. add read-only financial report views and XLSX exports;
5. prepare a supervised local legacy ERP discovery runbook with operator sign-off and screenshots redaction.
