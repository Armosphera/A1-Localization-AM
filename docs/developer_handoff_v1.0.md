# A1 Suite, built on Odoo Community 19 — Developer Handoff v1.0 RC1

## Conclusion

The developer handoff package provides a controlled starting point for implementation. Development must proceed through epics, gates and tests rather than ad hoc changes.

## First developer tasks

1. Run `make test`.
2. Run `make pytest`.
3. Run `make odoo-static`.
4. Run `make odoo-runtime-dry-run`.
5. On Docker-enabled machine, run `make odoo-runtime-uat`.
6. Attach runtime evidence.
7. Review any registry/import/security errors.
8. Keep finance import-only controls intact.

## Files to review first

- `docs/architecture.md`
- `docs/release_candidate_rc1_plan_v1.0.md`
- `data/governance/rc1_release_gate_matrix_v1.0.json`
- `data/governance/release_blockers_v1.0.json`
- `docs/armsoft_import_only_finance.md`
- `docs/legacy_erp_mcp.md`
- `docs/legal_rag_mcp.md`
- `docs/odoo_runtime_uat_runbook_v0.9.md`

## Coding rules

- Do not use Odoo Enterprise source.
- Do not implement official accounting in Odoo.
- Do not add write tools to legacy ERP MCP without a new approval gate.
- Do not remove citation requirements from Legal RAG.
- Do not hardcode secrets.
- Do not promote ARLIS COA extraction without review.
