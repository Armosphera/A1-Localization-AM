SHELL := /usr/bin/env bash
PYTHON ?= python3
ROOT := $(CURDIR)

.PHONY: help test smoke pytest secrets control e2e policy release-report codex-plan package clean odoo-static odoo-install-plan odoo-install-docker odoo-runtime-dry-run odoo-runtime-uat runtime-evidence-sample rc1-report rc1-validate rc1-checksums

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
	@echo "  make odoo-static   Run offline Odoo addon install-readiness lint"
	@echo "  make odoo-install-plan Generate Odoo install plan"
	@echo "  make odoo-install-docker Run optional disposable Odoo 19 install test"
	@echo "  make odoo-runtime-dry-run Generate runtime UAT dry-run plan"
	@echo "  make odoo-runtime-uat Run optional disposable Odoo runtime UAT"
	@echo "  make runtime-evidence-sample Validate sample runtime UAT evidence"
	@echo "  make rc1-report    Generate v1.0 RC1 release gate report"
	@echo "  make rc1-validate  Validate v1.0 RC1 control package"
	@echo "  make rc1-checksums Build v1.0 RC1 checksum manifest"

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


odoo-static:
	$(PYTHON) scripts/static_odoo_addon_lint.py --root .

odoo-install-plan:
	$(PYTHON) scripts/generate_odoo_install_plan.py --output docs/odoo_install_plan_generated_v0.8.md

odoo-install-docker:
	$(PYTHON) scripts/run_odoo_install_harness.py --mode docker


odoo-runtime-dry-run:
	$(PYTHON) scripts/run_odoo_runtime_uat.py --mode dry-run --evidence-dir /tmp/a1_runtime_uat_dry_run

odoo-runtime-uat:
	$(PYTHON) scripts/run_odoo_runtime_uat.py --mode docker --evidence-dir data/evidence/runtime/$$(date +%Y%m%d_%H%M%S)

runtime-evidence-sample:
	$(PYTHON) scripts/parse_odoo_runtime_logs.py data/evidence/sample_v0.9/docker-compose.full.log --json-out /tmp/a1_runtime_log_parse_sample.json
	$(PYTHON) scripts/validate_runtime_evidence.py data/evidence/sample_v0.9/runtime_evidence_manifest.json


rc1-report:
	$(PYTHON) scripts/generate_rc1_gate_report.py --output docs/release_gate_report_rc1.md

rc1-validate:
	$(PYTHON) scripts/validate_rc1_release_package.py .

rc1-checksums:
	$(PYTHON) scripts/build_rc1_checksum_manifest.py --root . --output data/release/rc1_checksum_manifest.json
