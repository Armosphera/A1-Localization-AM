# Deliverable 006 — Offline Production Governance & Implementation Control

## Conclusion

v0.6 converts the A1 Suite, built on Odoo Community 19 prototype into an implementation-control package. It does not connect to the live LAN ERP, does not add real credentials, and does not introduce any accounting write workflow. The deliverable adds production readiness, release gates, backup/restore governance, MCP threat modeling, JSON-2 integration contracts, translation governance, finance-import governance, Legal RAG governance, UAT scenarios, and Codex work breakdown.

## Scope

The package remains based on Odoo 19 Community plus approved OCA/custom A1 modules. Odoo is used for ERP operations and read-only/import-only finance analysis. Armenian Software/Armsoft or the client's approved accounting package remains the source of truth for official accounting.

## New control layers

1. Production readiness checklist.
2. Backup and restore rehearsal procedure.
3. Disaster recovery plan.
4. System sizing template.
5. Environment profile validator.
6. Release gates and blocked-action registry.
7. MCP security threat model v0.6.
8. Odoo JSON-2 integration contract v0.6.
9. Armenian translation governance pack.
10. Finance import governance pack.
11. Legal RAG governance pack.
12. UAT scenarios and implementation epics for Codex.

## Acceptance criteria

- `scripts/test.sh` passes offline.
- `scripts/check_no_secrets.py .` passes.
- `scripts/validate_env_profile.py packaging/profiles/.env.production.example --profile production` passes in template mode.
- `scripts/validate_governance_gates.py data/governance/release_gates.yml` passes.
- Finance import tests still reject invalid accounting data.
- Legal RAG still refuses uncited answers.
- Legacy ERP real discovery remains disabled by default.

## Out of scope

- No live call to `172.16.10.111`.
- No real Odoo production database migration.
- No public exposure of MCP services.
- No Odoo Enterprise source code.
- No official accounting implementation inside Odoo.
