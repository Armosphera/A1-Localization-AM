# ADR-004: Weblate-first Armenian translation governance

## Status
Accepted.

## Decision
A1 first checks Odoo/OCA Weblate translations for Armenian and then closes verified gaps with module-owned A1 catalogs. Odoo users select locale `hy_AM`; each owning module stores translations in `i18n/hy.po` because the locale ISO code is `hy`.

## Consequences
- Partial translations may be used as translation memory, not accepted as complete.
- The aggregate translation module stores shared terminology, not cross-module PO entries.
- `hy_AM.po` is rejected to prevent two drifting Armenian catalog variants.
- PO QA remains mandatory.
- Glossary and human review are required for accounting, legal and logistics terminology.
