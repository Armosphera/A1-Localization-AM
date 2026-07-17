# Deliverable 007 — Developer Workbench and CI Integration Harness

## Conclusion

v0.7 converts the approved A1 Suite, built on Odoo Community 19 foundation into a repeatable developer workbench. It adds local developer commands, CI quality gates, mock service contracts, JSON-2 contract tests, sprint board generation, translation coverage reporting, and a controlled way to test integrations without connecting to the real legacy ERP or enabling accounting writes in Odoo.

## Scope

This deliverable is intentionally offline-safe. It does not connect to the internal ERP server, does not use real credentials, does not install Odoo Enterprise code, and does not enable official accounting workflows inside Odoo.

## Added capabilities

1. Developer command surface through `Makefile`.
2. Python quality configuration through `pyproject.toml`.
3. Pre-commit hooks for local checks.
4. Devcontainer template for a consistent development environment.
5. CI gate definition as both documentation and machine-readable JSON.
6. Mock Odoo JSON-2 server for contract testing.
7. JSON-2 contract test runner with accounting-target denylist enforcement.
8. Translation coverage report generator for `.po` files.
9. Implementation sprint board generator from governance epics.
10. Workbench validator that checks all v0.7 controls are present.

## Design assumptions

Odoo integrations should target `/json/2` for Odoo 19 and later. Legacy XML-RPC and JSON-RPC endpoints are not used for new A1 code. Local MCP integrations remain stdio-first, with HTTP variants allowed only behind a separate security review and localhost/private-network binding. Armenian translations remain Weblate-first with A1 fallback language packs.

## Non-negotiable controls retained

- No real credentials in the repository.
- No destructive legacy ERP tools.
- No automatic staging apply.
- No accounting write targets in Odoo JSON-2 contract tests.
- Legal RAG answers must include citations.
- Production COA seed must come only after extract-review-approve workflow.

## Acceptance criteria

Run:

```bash
bash scripts/test.sh
python3 scripts/validate_v07_workbench.py .
python3 scripts/run_json2_contract_tests.py --contract data/governance/odoo_json2_contract.json --mock
python3 scripts/generate_implementation_sprint_board.py --output /tmp/a1_sprint_board.md
python3 scripts/generate_translation_coverage_report.py --root addons_a1 --output /tmp/a1_translation_coverage.md
```

All commands must complete without requiring LAN access or real credentials.
