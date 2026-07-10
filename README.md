# A1 Suite by Odoo

Current package: **v0.7 developer workbench, CI, supply-chain & offline mock E2E pack**

**Conclusion:** this repository is the approved implementation foundation for **A1 Suite by Odoo**, an Armenian on-premise ERP distribution based on **Odoo 19 Community**, OCA-compatible extensions, A1 custom modules, Armenian localization, import-only finance reporting, a local legacy ERP MCP bridge, and a separate Armenian legal RAG MCP.

The package is designed so that official accounting remains in Armenian Software/Armsoft or the client’s current accounting package. Odoo is used for ERP operations, imports, reporting, dashboards, financial analysis, and management views only.

## Non-negotiable constraints

1. No Odoo Enterprise source code is used or copied.
2. Finance in Odoo is import-only/read-only for accounting data.
3. Armenian Software/Armsoft or the existing official accounting system remains the source of truth.
4. Legacy ERP integration starts as read-only discovery through a local MCP server.
5. Legal RAG is a separate MCP service and must cite source documents.
6. Real credentials must never be committed.
7. Local services must not be exposed directly to the public internet.

## Repository layout

```text
a1-suite-by-odoo/
├── addons_a1/                  # A1 custom Odoo modules
├── addons_oca/                 # pinned OCA repositories go here
├── docs/                       # architecture and implementation specs
├── mcp/                        # local MCP services
├── packaging/                  # deployment templates
├── rag/                        # legal RAG schemas and ingestion notes
├── scripts/                    # build/test/backup/import helpers
└── tests/                      # fixtures and acceptance tests
```

## First local development flow

```bash
cp .env.example .env
bash scripts/build.sh
bash scripts/test.sh
docker compose up -d
```

The provided `docker-compose.yml` is a starter template. Before production, pin exact image digests, configure TLS/reverse proxy, backups, restore tests, and local network allowlists.

## Current deliverable status

This is not a finished ERP product. It is the approved project foundation plus the v0.5 supervised discovery and safe-staging scaffold containing:

- architecture documents;
- Odoo A1 module skeletons;
- import-only finance model skeleton;
- Armenian COA reference model and seed classes;
- Odoo/OCA Armenian translation audit and fallback plan;
- OCA Enterprise-parity candidate matrix;
- ARLIS N 39-Ն COA extraction specification;
- offline-first ARLIS parser skeleton and tests;
- legacy ERP MCP discovery checklist;
- legal RAG MCP skeleton and answer contract;
- Codex-ready implementation prompt.
- offline Armsoft/Armenian Software journal validator;
- Armenian `.po` QA validator;
- Odoo JSON-2 client foundation;
- ASP.NET WebForms legacy ERP adapter scaffold behind explicit env gates;
- Legal RAG citation store scaffold.

- supervised LAN discovery probe for ASP.NET WebForms-style legacy ERP pages;
- strict redaction for hidden fields, tokens, PII and sample values;
- source-to-Odoo field mapping template generator and validator;
- non-accounting Odoo staging payload builder and validator;
- v0.5 local discovery and Odoo staging UAT runbooks.

## Security note

The internal ERP URL may be configured in `.env`, but the real password must not be stored in this repository. The initial service account password should be rotated after the discovery prototype.

## Deliverable 002

The v0.2 package adds implementation specifications for Armenian translation audit, OCA parity gating, ARLIS chart-of-accounts extraction, Legacy ERP MCP discovery, and Legal RAG MCP. Run `bash scripts/test.sh` from any directory to execute skeleton checks.

## Deliverable 003

The v0.3 package adds offline finance import validation, Armenian translation QA, Odoo JSON-2 client scaffolding, safe ASP.NET WebForms discovery helpers for the local ERP MCP, and a Legal RAG citation store. Run `bash scripts/test.sh` from the repository root to execute offline validation checks.


## Deliverable 004

The v0.4 package adds CSV/XML/XLSX finance import adapters, a generic multi-format validator, two-sided immutable reporting-ledger projection, Odoo wizard support for daily journal files, JSON-2 staging methods in `a1_legacy_bridge`, gated MCP tools for Odoo staging, and an ARLIS COA review workflow. Run `bash scripts/test.sh` from the repository root to execute v0.4 validation checks.


## Deliverable 005

The v0.5 package adds the first operator-run LAN discovery toolchain: redacted HTML/page-structure probe, field map generator, field map validator, non-accounting Odoo staging payload builder, staging payload validator, MCP adapter factory cleanup, and runbooks for local discovery plus Odoo staging UAT. Run `bash scripts/test.sh` from the repository root to execute v0.5 validation checks.
