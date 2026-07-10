# Deliverable 007 — Execution Automation & Mock E2E Pack

## Purpose
v0.7 converts the governance pack into an executable developer control layer that can be used by Codex or a human engineering team before LAN access is available.

## Added Controls
- Makefile commands for test, policy, E2E, governance and packaging.
- GitHub Actions CI workflow.
- Mock Odoo JSON-2 server.
- Offline E2E simulation from legacy fixture to Odoo JSON-2 staging.
- MCP/Odoo tool policy validator.
- Codex sprint backlog and prompt generator.
- ADRs for core architectural decisions.

## Non-negotiable Safety
- No live call to `172.16.10.111`.
- No real credentials.
- No Odoo Enterprise source code.
- No official accounting workflow in Odoo.
- No destructive MCP tools.

## Acceptance
```bash
make test
make policy
make e2e
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=. python3 -m pytest -q
python3 scripts/check_no_secrets.py .
```
