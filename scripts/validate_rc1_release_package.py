#!/usr/bin/env python3
"""Validate the v1.0-rc1 control pack without requiring Docker or LAN access."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT_REQUIRED = [
    "VERSION",
    "README.md",
    "Makefile",
    "data/governance/rc1_release_gate_matrix_v1.0.json",
    "data/governance/release_blockers_v1.0.json",
    "data/release/rc1_runtime_evidence_intake_template.json",
    "data/release/rc1_go_no_go_decision_record.json",
    "data/release/rc1_deployment_checklist.json",
    "docs/release_candidate_rc1_plan_v1.0.md",
    "docs/release_gate_report_rc1.md",
    "docs/production_cutover_runbook_v1.0.md",
    "docs/rc1_uat_signoff_forms_v1.0.md",
    "docs/known_limits_rc1_v1.0.md",
    "docs/operator_quickstart_v1.0.md",
    "docs/developer_handoff_v1.0.md",
    "docs/release_notes_v1.0.md",
]

FORBIDDEN_TARGETS = {"account.move", "account.move.line", "account.account", "account.journal", "account.tax"}


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def validate(root: Path) -> list[str]:
    errors: list[str] = []
    for rel in ROOT_REQUIRED:
        if not (root / rel).exists():
            errors.append(f"missing required RC1 file: {rel}")
    if errors:
        return errors

    version = (root / "VERSION").read_text(encoding="utf-8").strip()
    if version != "1.0.0-rc1":
        errors.append("VERSION must be 1.0.0-rc1")

    matrix = load_json(root / "data/governance/rc1_release_gate_matrix_v1.0.json")
    if matrix.get("release") != "1.0.0-rc1":
        errors.append("release gate matrix must target 1.0.0-rc1")
    policy = matrix.get("policy", {})
    if policy.get("enterprise_code_allowed") is not False:
        errors.append("enterprise_code_allowed must be false")
    if policy.get("accounting_write_allowed") is not False:
        errors.append("accounting_write_allowed must be false")
    if policy.get("real_credentials_allowed") is not False:
        errors.append("real_credentials_allowed must be false")
    if len(matrix.get("gates", [])) < 10:
        errors.append("expected at least 10 RC1 gates")

    blockers = load_json(root / "data/governance/release_blockers_v1.0.json")
    critical = [b for b in blockers.get("blockers", []) if b.get("severity") == "critical"]
    if len(critical) < 4:
        errors.append("expected at least four critical release blockers")

    contract_path = root / "data/governance/odoo_json2_contract.json"
    if contract_path.exists():
        contract_text = contract_path.read_text(encoding="utf-8")
        for target in FORBIDDEN_TARGETS:
            # Forbidden targets are allowed only in blocklist/governance context, not contract endpoints.
            if f'"model": "{target}"' in contract_text:
                errors.append(f"forbidden accounting target present as JSON-2 contract model: {target}")

    decision = load_json(root / "data/release/rc1_go_no_go_decision_record.json")
    if decision.get("decision") != "pending":
        errors.append("RC1 decision record must start as pending")
    if "restore drill evidence attached" not in decision.get("go_conditions", []):
        errors.append("RC1 go conditions must require restore drill evidence")

    report_text = (root / "docs/release_gate_report_rc1.md").read_text(encoding="utf-8")
    if "v1.0 RC1 Release Gate Report" not in report_text:
        errors.append("RC1 release gate report missing expected title")
    if "Decision:" not in report_text:
        errors.append("RC1 release gate report missing decision section")

    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", nargs="?", default=".")
    args = parser.parse_args(argv)
    errors = validate(Path(args.root).resolve())
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 2
    print("A1 v1.0-rc1 release package validation OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
