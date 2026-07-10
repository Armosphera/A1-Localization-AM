# Implementation Sprint Plan v0.7

## Conclusion

The project is now ready to be split into controlled engineering sprints. Each sprint maps to governance gates and has a narrow definition of done.

## Suggested sprint sequence

### Sprint 1 — Repository and CI stabilization

- Makefile, pyproject, pre-commit and CI workflow.
- Workbench validator.
- Secret hygiene checks.

### Sprint 2 — Odoo module installation smoke tests

- Install A1 modules on a clean Odoo 19 Community database.
- Verify manifests, dependencies, menus and access rules.
- No Enterprise code.

### Sprint 3 — Finance import UAT fixtures

- Expand CSV/XML/XLSX edge cases.
- Validate quarantine behavior.
- Tie out reporting ledger totals.

### Sprint 4 — Armenian translation QA

- Run Weblate audit.
- Import A1 fallback translations.
- Generate coverage report.
- Review finance and legal terms.

### Sprint 5 — COA extraction and review

- Extract ARLIS source into review CSV.
- Human review.
- Approved seed generation.
- Mapping validation.

### Sprint 6 — Legacy ERP discovery inside LAN

- Run redacted discovery probe.
- Generate field map.
- Approve non-accounting mapping.
- Build staging payload.

### Sprint 7 — Odoo staging bridge UAT

- Run JSON-2 staging in test DB.
- Preview batches.
- Do not auto-apply.
- Confirm audit log.

### Sprint 8 — Legal RAG MVP

- Ingest approved source fixtures.
- Validate citations.
- Build export checklist responses.

### Sprint 9 — Backup/restore and release dry-run

- Run backup drill.
- Restore to clean environment.
- Generate release gate report.

### Sprint 10 — Pilot release candidate

- Freeze scope.
- Run all acceptance gates.
- Prepare pilot deployment package.
