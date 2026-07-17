# A1 Suite, built on Odoo Community 19 — Release Notes v1.0.0

## Conclusion

**v1.0.0** is the first final release of A1 Suite, built on Odoo Community 19 for **production pilot** operation under known limits. Production pilot GO was recorded on 2026-07-11 by project owner Samvel Stepanyan after RC1 evidence closure.

## Decision

- Decision: **GO** (production pilot)
- Decision record: `data/release/rc1_go_no_go_decision_record.json`
- Signoffs: `docs/rc1_uat_signoff_forms_v1.0.md` (six roles, sole-owner pilot)
- Runtime UAT: `data/evidence/runtime/20260710_190852_a1_runtime_uat/`
- Backup drill: `data/evidence/backup/DRILL-001_20260711-174011/`
- Restore drill: `data/evidence/runtime/20260711_a1_restore_drill/`

## Highlights

- Odoo 19 Community + A1 custom modules + pinned OCA path only (no Enterprise).
- Import-only finance reporting; Armenian accounting never posted into Odoo.
- Disposable Odoo 19 runtime UAT evidence with all four runtime checks true.
- Real pilot backup + restore drill (pg_dump `a1_dev` → isolated restore DB, 785 tables, smoke pass).
- MCP local-first / read-only legacy discovery defaults preserved.
- Legal RAG citation-required policy preserved.
- Reproducible release ZIP packaging (`SOURCE_DATE_EPOCH` / Git commit time).

## Known limits still in force

See `docs/known_limits_rc1_v1.0.md`. Notably:

- Full Armenian translation human review continues post-GO.
- Full ARLIS COA post-by-post production seed review continues; COA remains reference/mapping.
- Real legacy ERP LAN discovery is not part of this release gate.
- Public internet exposure is not approved.
- Official accounting system remains outside A1/Odoo.

## Not included

- No Odoo Enterprise code.
- No Odoo accounting write/posting workflow.
- No real credentials in the repository.
- No public MCP exposure.
