#!/usr/bin/env python3
"""Validate the v0.6 offline production governance/control pack."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REQUIRED_DOCS = [
    'docs/deliverable_006_offline_hardening_and_implementation_control.md',
    'docs/production_readiness_checklist.md',
    'docs/backup_restore_dr_runbook.md',
    'docs/release_upgrade_governance.md',
    'docs/environment_matrix.md',
    'docs/implementation_backlog_epics.md',
    'docs/odoo_json2_contract.md',
    'docs/finance_import_governance.md',
    'docs/legal_rag_governance.md',
    'docs/translation_governance.md',
    'docs/acceptance_gate_matrix.md',
    'docs/deployment_hardening_checklist.md',
]
REQUIRED_JSON = [
    'data/governance/acceptance_gates.json',
    'data/governance/implementation_epics.json',
    'data/governance/security_threat_catalog.json',
    'data/governance/odoo_json2_contract.json',
    'data/governance/backup_restore_drills.json',
    'data/governance/source_governance_registry.json',
]
ACCOUNTING_DENYLIST = {'account.move', 'account.move.line', 'account.account', 'account.journal', 'account.tax'}


def load_json(path: Path):
    with path.open('r', encoding='utf-8') as f:
        return json.load(f)


def fail(msg: str) -> None:
    raise AssertionError(msg)


def validate(root: Path) -> list[str]:
    messages: list[str] = []
    for rel in REQUIRED_DOCS:
        path = root / rel
        if not path.exists():
            fail(f'missing required doc: {rel}')
        if path.stat().st_size < 500:
            fail(f'doc too small to be useful: {rel}')
    messages.append(f'{len(REQUIRED_DOCS)} required docs present')

    payloads = {}
    for rel in REQUIRED_JSON:
        path = root / rel
        if not path.exists():
            fail(f'missing required JSON: {rel}')
        payloads[rel] = load_json(path)
    messages.append(f'{len(REQUIRED_JSON)} governance JSON files parse')

    gates = payloads['data/governance/acceptance_gates.json']['gates']
    gate_ids = [g['id'] for g in gates]
    if len(gate_ids) != len(set(gate_ids)):
        fail('duplicate gate IDs')
    if not all(g.get('mandatory') for g in gates):
        fail('all gates must be mandatory in v0.6 control pack')
    messages.append(f'{len(gates)} mandatory acceptance gates validated')

    epics = payloads['data/governance/implementation_epics.json']['epics']
    for epic in epics:
        if epic.get('acceptance_gate') not in gate_ids:
            fail(f"epic {epic.get('id')} points to unknown gate {epic.get('acceptance_gate')}")
    messages.append(f'{len(epics)} implementation epics mapped to valid gates')

    contract = payloads['data/governance/odoo_json2_contract.json']
    if contract.get('base') != '/json/2':
        fail('Odoo integration contract must target /json/2')
    for endpoint in contract['endpoints']:
        allowed = set(endpoint.get('allowed_targets', []))
        if allowed & ACCOUNTING_DENYLIST:
            fail(f"endpoint {endpoint['name']} allows denied accounting targets: {sorted(allowed & ACCOUNTING_DENYLIST)}")
        if endpoint.get('mode') in {'staging', 'controlled_apply', 'finance_import'} and endpoint.get('default_enabled') is True:
            fail(f"write-like endpoint {endpoint['name']} must not be enabled by default")
    messages.append(f"{len(contract['endpoints'])} JSON-2 endpoints validated")

    threats = payloads['data/governance/security_threat_catalog.json']['threats']
    threat_ids = [t['id'] for t in threats]
    if len(threat_ids) != len(set(threat_ids)):
        fail('duplicate threat IDs')
    for threat in threats:
        if threat.get('gate') not in gate_ids:
            fail(f"threat {threat.get('id')} points to unknown gate {threat.get('gate')}")
        if not threat.get('controls'):
            fail(f"threat {threat.get('id')} has no controls")
    messages.append(f'{len(threats)} security threats mapped to controls')

    sources = payloads['data/governance/source_governance_registry.json']['sources']
    if not any(s['id'] == 'SRC-ARLIS' for s in sources):
        fail('ARLIS source governance entry missing')
    if not all(s.get('requires_citation') for s in sources):
        fail('all v0.6 governed sources must require citations')
    messages.append(f'{len(sources)} governed source entries validated')
    return messages


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('root', nargs='?', default='.')
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    try:
        for msg in validate(root):
            print(f'[A1] {msg}')
    except AssertionError as exc:
        print(f'[A1] control pack validation failed: {exc}', file=sys.stderr)
        return 2
    print('[A1] v0.6 control pack validation OK')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
