SHELL := /usr/bin/env bash
PYTHON ?= python3
ROOT := $(CURDIR)

.PHONY: help test smoke pytest secrets control e2e policy release-report codex-plan package clean

help:
	@echo "A1 Suite by Odoo developer commands"
	@echo "  make test          Run offline smoke tests and governance checks"
	@echo "  make pytest        Run Python unit tests"
	@echo "  make e2e           Run offline mock Legacy -> Odoo JSON-2 staging E2E"
	@echo "  make secrets       Scan for obvious committed secrets"
	@echo "  make control       Validate governance/control pack"
	@echo "  make policy        Validate MCP/Odoo tool policy"
	@echo "  make codex-plan    Generate Codex task plan"
	@echo "  make release-report Generate release gate report"
	@echo "  make package       Build local zip release artifact"

smoke:
	bash scripts/test.sh

test: smoke policy e2e

pytest:
	PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=. $(PYTHON) -m pytest -q

secrets:
	$(PYTHON) scripts/check_no_secrets.py .

control:
	$(PYTHON) scripts/validate_control_pack.py .

policy:
	$(PYTHON) scripts/validate_tool_policy.py data/governance/tool_policy_v0.7.json

e2e:
	$(PYTHON) scripts/e2e_mock_legacy_to_odoo_staging.py --out /tmp/a1_v07_e2e_report.json
	@cat /tmp/a1_v07_e2e_report.json

codex-plan:
	$(PYTHON) scripts/generate_codex_task_plan.py --output docs/codex_task_plan_generated.md

release-report:
	$(PYTHON) scripts/render_release_gate_report.py --output docs/release_gate_report_generated.md

package:
	$(PYTHON) scripts/build_release_manifest.py --root . --out RELEASE_MANIFEST.json || true
	cd .. && zip -qr a1-suite-by-odoo-local.zip a1-suite-by-odoo

clean:
	rm -rf .pytest_cache **/__pycache__ /tmp/a1_v07_e2e_report.json

doctor:
	@$(PYTHON) --version
	@$(PYTHON) scripts/validate_v07_workbench.py .

no-secrets: secrets

contract-test:
	$(PYTHON) scripts/run_json2_contract_tests.py --contract data/governance/odoo_json2_contract.json --mock

sprint-board:
	$(PYTHON) scripts/generate_implementation_sprint_board.py --output docs/implementation_sprint_board_generated_v0.7.md

translation-report:
	$(PYTHON) scripts/generate_translation_coverage_report.py --root addons_a1 --output docs/translation_coverage_report_generated_v0.7.md
