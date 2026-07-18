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
7. Customer-selectable Armsoft intake: certified file import, private read-only
   database mirror, supported online API, or an explicit hybrid control mode.
   Selection is profile-bound; online credentials belong to a dedicated
   least-privilege Armsoft user, and every mode uses the same immutable intake,
   quarantine, reconciliation, and no-native-accounting boundary. See
   `armsoft_connection_modes.md`.
8. Disabled-by-default online acquisition scheduling with a network-isolated,
   secret-free enqueuer and a separate short-lived outbound worker. Scheduling
   can advance only signed source-receipt state; customer-specific publication,
   reporting cursors, and automatic mode fallback remain prohibited.
```

## Secrets policy

Legacy ERP credentials are never stored in repository files. Use `.env`/vault only and rotate the initial service account password after discovery.
