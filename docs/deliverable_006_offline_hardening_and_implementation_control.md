# Deliverable 006 — Offline Production Governance & Implementation Control

Conclusion: v0.6 turns the A1 Suite, built on Odoo Community 19 prototype into a controlled implementation program. It does not require LAN access, does not connect to the legacy ERP, does not store real credentials, and does not enable accounting write functions in Odoo. Its purpose is to prepare the project for disciplined development, review, UAT, release and operations.

## Scope of v0.6

This deliverable adds governance and hardening assets around the existing v0.5 implementation foundation:

- production readiness checklist;
- deployment hardening checklist;
- backup, restore and disaster recovery runbook;
- release, upgrade and rollback governance;
- environment matrix;
- implementation epics and Codex task plan generator;
- JSON-2 integration contract;
- finance import governance;
- Legal RAG source governance;
- translation governance;
- acceptance gate matrix;
- security threat catalog;
- release gate report generator.

## What remains unchanged

A1 Suite, built on Odoo Community 19 continues to follow the same approved constraints:

1. Odoo 19 Community is the ERP foundation.
2. OCA modules are used only after explicit compatibility and license review.
3. No Odoo Enterprise source code is copied.
4. Official accounting remains outside Odoo.
5. Odoo finance is import-only/read-only for accounting data.
6. The legacy ERP MCP is local-only and read-only until a later approval gate.
7. Legal RAG is a separate MCP and must cite source documents.
8. Real credentials are not committed.

## New validation commands

```bash
python3 scripts/validate_control_pack.py .
python3 scripts/generate_codex_task_plan.py --output /tmp/a1_codex_task_plan.md
python3 scripts/render_release_gate_report.py --output /tmp/a1_release_gate_report.md
bash scripts/test.sh
```

## New governance data

```text
data/governance/acceptance_gates.json
data/governance/implementation_epics.json
data/governance/security_threat_catalog.json
data/governance/odoo_json2_contract.json
data/governance/backup_restore_drills.json
data/governance/source_governance_registry.json
```

These files are machine-readable so that CI and future Codex sessions can verify that tasks, threats, integration endpoints and release gates remain aligned.

## Operator position before LAN discovery

Before the first local discovery run, the operator should complete only these offline items:

1. review `docs/local_discovery_runbook_v0.5.md`;
2. review `docs/mcp_security_threat_model.md` and `data/governance/security_threat_catalog.json`;
3. create a local `.env` from `.env.example`;
4. place real credentials only in local `.env` or a vault;
5. run `bash scripts/test.sh`;
6. confirm that discovery output will remain local-only.

## Exit criteria for v0.6

v0.6 is complete when:

- all required governance docs exist;
- all governance JSON files parse;
- each implementation epic maps to a release gate;
- each security threat maps to controls;
- the JSON-2 contract has no allowed accounting target models;
- the release gate report can be generated;
- the repository secret scan passes.
