# Architecture — A1 Suite by Odoo

**Conclusion:** A1 Suite by Odoo is split into Odoo ERP, A1 custom modules, local MCP integration, and a separate legal RAG MCP so accounting, legacy integration, and legal knowledge remain isolated and auditable.

## Components

```text
A1 Suite by Odoo
├── Odoo 19 Community
├── OCA add-ons, pinned and approved only
├── A1 custom Odoo modules
├── a1-legacy-erp-mcp
├── a1-legal-rag-mcp
└── on-premise packaging
```

## Core constraints

- Odoo Community is the only Odoo base.
- Odoo Enterprise code is not used.
- Armenian accounting remains outside Odoo.
- Odoo finance is import-only/read-only.
- Legal RAG is separate from ERP and always cites sources.
- Legacy ERP integration is local-only and read-only during discovery.

## Data flow

```text
Armenian Software / Armsoft / approved source
  -> daily journal export
  -> A1 import validation
  -> immutable reporting ledger
  -> finance reports and dashboards

Legacy ERP / SPAYKACRM
  -> local MCP bridge
  -> staging tables
  -> preview
  -> controlled sync into Odoo non-accounting objects

ARLIS/SRC/export authorities
  -> Legal RAG ingestion
  -> vector/full-text indexes
  -> cited answers/checklists
```
