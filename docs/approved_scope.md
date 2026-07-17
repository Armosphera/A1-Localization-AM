# Approved Scope — A1 Suite, built on Odoo Community 19

## Conclusion

This scope was approved by the project owner and is the controlling design baseline for implementation.

## Product

```text
Name: A1 Suite
Public attribution: A1 Suite, built on Odoo Community 19
Base: Odoo 19 Community
Deployment: on-premise/private-network first
Localization: full Armenian UI and Armenian business context
Enterprise parity: Community + OCA + A1 custom modules only
```

## Non-negotiable accounting boundary

Official accounting remains in Armenian Software/Armsoft or the client's approved accounting system. A1/Odoo imports daily journal entries and related mappings only for reporting, financial statements, dashboards, and management analysis.

A1/Odoo must not:

```text
post official accounting entries manually
replace Armenian Software/Armsoft
file taxes as the legal accounting system
edit source accounting data
interfere with official accounting periods
```

## Approved additions

```text
1. Odoo/OCA Weblate-first Armenian translation audit; A1 fallback if Armenian is absent or incomplete.
2. Local-only MCP to integrate with existing internal ERP/CRM.
3. Official Armenian COA reference from ARLIS N 39-Ն.
4. Separate Legal RAG MCP for Armenian legislation and export-oriented legal documentation.
5. Codex-ready implementation prompt.
6. Guarded Community/OCA sales, procurement, and warehouse operations with
   native stock valuation disabled and external finance remaining authoritative.
```

## Secrets policy

Legacy ERP credentials are never stored in repository files. Use `.env`/vault only and rotate the initial service account password after discovery.
