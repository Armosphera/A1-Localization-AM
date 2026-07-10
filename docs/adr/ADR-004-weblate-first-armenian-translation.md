# ADR-004: Weblate-first Armenian translation governance

## Status
Accepted.

## Decision
A1 first checks Odoo/OCA Weblate translations for Armenian and only then uses A1 fallback `hy` / `hy_AM` packs.

## Consequences
- Partial translations may be used as translation memory, not accepted as complete.
- PO QA remains mandatory.
- Glossary and human review are required for accounting, legal and logistics terminology.
