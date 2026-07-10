# Implementation Backlog Epics

Conclusion: the project is now organized as ten controlled epics. Each epic has a machine-readable definition in `data/governance/implementation_epics.json` and maps to a mandatory acceptance gate.

## How to use this file

1. Review `data/governance/implementation_epics.json`.
2. Generate the Codex task plan:

```bash
python3 scripts/generate_codex_task_plan.py --output docs/codex_task_plan_generated.md
```

3. Assign one epic at a time to Codex or a developer.
4. Require tests and evidence before moving to the next gate.

## Epic list

- EPIC-001 — Odoo 19 Community base package.
- EPIC-002 — OCA parity governance.
- EPIC-003 — Armenian localization.
- EPIC-004 — Official Armenian COA reference.
- EPIC-005 — Import-only finance.
- EPIC-006 — Legacy ERP MCP.
- EPIC-007 — Odoo JSON-2 integration contract.
- EPIC-008 — Legal RAG MCP.
- EPIC-009 — Security and operations hardening.
- EPIC-010 — UAT and controlled release.

## Non-negotiable backlog rule

No task may add a feature that:

- copies Odoo Enterprise source code;
- turns Odoo into official Armenian accounting system;
- bypasses import validation;
- writes to the legacy ERP during Phase 1;
- answers legal questions without citations;
- stores real credentials in Git.
