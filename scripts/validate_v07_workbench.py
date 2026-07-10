#!/usr/bin/env python3
"""Validate the v0.7 developer workbench and CI control files."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REQUIRED_FILES = [
    'Makefile',
    'pyproject.toml',
    '.pre-commit-config.yaml',
    '.devcontainer/devcontainer.json',
    'tools/mock_odoo_json2_server.py',
    'tools/mock_legacy_erp_server.py',
    'scripts/run_json2_contract_tests.py',
    'scripts/generate_implementation_sprint_board.py',
    'scripts/generate_translation_coverage_report.py',
    'scripts/validate_v07_workbench.py',
    'docs/deliverable_007_developer_workbench_and_ci.md',
    'docs/developer_workbench_quickstart.md',
    'docs/ci_quality_gates_v0.7.md',
    'docs/mock_services_and_contract_tests_v0.7.md',
    'docs/implementation_sprint_plan_v0.7.md',
    'data/governance/developer_workbench_matrix.json',
    'data/governance/ci_quality_gates_v0.7.json',
    'data/governance/integration_contract_tests_v0.7.json',
]

REQUIRED_MAKE_TARGETS = ['doctor', 'test', 'pytest', 'no-secrets', 'contract-test', 'sprint-board', 'translation-report']
ACCOUNTING_DENYLIST = {'account.move', 'account.move.line', 'account.account', 'account.journal', 'account.tax'}


def load_json(path: Path):
    with path.open('r', encoding='utf-8') as f:
        return json.load(f)


def fail(msg: str) -> None:
    raise AssertionError(msg)


def validate(root: Path) -> list[str]:
    messages: list[str] = []
    for rel in REQUIRED_FILES:
        path = root / rel
        if not path.exists():
            fail(f'missing v0.7 required file: {rel}')
        if path.is_file() and path.stat().st_size < 50:
            fail(f'v0.7 required file is too small: {rel}')
    messages.append(f'{len(REQUIRED_FILES)} v0.7 required files present')

    makefile = (root / 'Makefile').read_text(encoding='utf-8')
    for target in REQUIRED_MAKE_TARGETS:
        if f'{target}:' not in makefile:
            fail(f'Makefile target missing: {target}')
    messages.append(f'{len(REQUIRED_MAKE_TARGETS)} Makefile targets present')

    matrix = load_json(root / 'data/governance/developer_workbench_matrix.json')
    profiles = {p['id']: p for p in matrix.get('workbench_profiles', [])}
    if 'offline-default' not in profiles:
        fail('offline-default workbench profile missing')
    if profiles['offline-default'].get('lan_access') is not False:
        fail('offline-default profile must not require LAN access')
    if profiles['offline-default'].get('real_credentials_required') is not False:
        fail('offline-default profile must not require real credentials')
    messages.append(f'{len(profiles)} workbench profiles validated')

    ci = load_json(root / 'data/governance/ci_quality_gates_v0.7.json')
    gates = ci.get('gates', [])
    if not gates:
        fail('v0.7 CI gate list is empty')
    if not all(g.get('mandatory') for g in gates):
        fail('all v0.7 CI gates must be mandatory')
    if any(g.get('live_system_access') for g in gates):
        fail('v0.7 CI gates must not require live system access')
    messages.append(f'{len(gates)} v0.7 CI gates validated')

    contracts = load_json(root / 'data/governance/integration_contract_tests_v0.7.json')
    denylist = set(contracts.get('accounting_denylist', []))
    if not ACCOUNTING_DENYLIST.issubset(denylist):
        fail('integration contract denylist does not include core accounting models')
    messages.append('integration contract denylist validated')

    odoo_contract = load_json(root / 'data/governance/odoo_json2_contract.json')
    if odoo_contract.get('base') != '/json/2':
        fail('Odoo JSON-2 contract base must remain /json/2')
    for endpoint in odoo_contract.get('endpoints', []):
        if set(endpoint.get('allowed_targets', [])) & ACCOUNTING_DENYLIST:
            fail(f"endpoint {endpoint.get('name')} allows accounting target")
    messages.append(f"{len(odoo_contract.get('endpoints', []))} Odoo JSON-2 endpoints checked against accounting denylist")
    return messages


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('root', nargs='?', default='.')
    args = parser.parse_args(argv)
    try:
        for message in validate(Path(args.root).resolve()):
            print(f'[A1] {message}')
    except AssertionError as exc:
        print(f'[A1] v0.7 workbench validation failed: {exc}', file=sys.stderr)
        return 2
    print('[A1] v0.7 developer workbench validation OK')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
