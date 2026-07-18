# Architecture — A1 Suite, built on Odoo Community 19

**Conclusion:** A1 Suite, built on Odoo Community 19 is split into Odoo ERP, A1 custom modules, local MCP integration, and a separate legal RAG MCP so accounting, legacy integration, and legal knowledge remain isolated and auditable.

## Components

```text
A1 Suite, built on Odoo Community 19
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
- Sales, purchase, and warehouse quantity flows run behind
  `a1_suite_stock_account_lockdown`; native stock valuation remains disabled.
- Legal RAG is separate from ERP and always cites sources.
- Legacy ERP integration is local-only and read-only during discovery.

## Data flow

```text
Armenian Software / Armsoft / approved source
  -> customer-selected certified adapter
     (file import | private SQL mirror | online API | explicit hybrid)
  -> immutable source receipt
     (online: atomic signed page inbox; SQL/file: immutable raw versions)
  -> receipt-only acquisition state
     (online requests/retries/leases; never a reporting cursor)
  -> verified source-neutral classification
     (signed-page reconstruction; exact candidates, controls, or quarantine)
  -> A1 import validation
  -> quarantine and reconciliation
  -> immutable reporting ledger
  -> finance reports and dashboards

Odoo Community Sales / Purchase / Warehouse
  -> guarded order and picking workflows
  -> operational quantities and traceability
  -> zero native valuation, accounting, analytic, or cost-revaluation rows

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

The Armsoft mode is selected during onboarding after an exact
product/version/entitlement probe. Switching modes creates a new profile and a
new full reconciliation baseline; A1 never silently fails over or merges rows
from different source adapters. See `armsoft_connection_modes.md`.
