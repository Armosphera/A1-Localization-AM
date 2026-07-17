# ADR-002: Finance is import-only and read-only

## Status
Accepted.

## Decision
A1 Suite, built on Odoo Community 19 does not become the official Armenian accounting system. Armenian Software/Armsoft or the client-approved accounting package remains source of truth. A1 imports daily journals only for reporting and financial analytics.

## Consequences
- Accounting write models remain blocked for normal staging and MCP tools.
- Journal imports must be immutable after import.
- Reimport requires reversal/quarantine governance.
