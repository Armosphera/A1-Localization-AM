#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
finance_path = str(ROOT / 'libs/a1_finance_import')
if finance_path not in sys.path:
    sys.path.insert(0, finance_path)

from scripts.validate_control_pack import validate as validate_control_pack
from scripts.validate_tool_policy import validate as validate_tool_policy
from scripts.check_no_secrets import scan as scan_secrets
from scripts.e2e_mock_legacy_to_odoo_staging import run_e2e
from rag.engine.legal_rag_engine import answer, create_index, load_fixture
from datetime import datetime
from a1_finance_import.parser import parse_journal_file
from a1_finance_import.validator import load_account_mapping, validate_batch


def main() -> int:
    errors: list[str] = []
    print('[A1] Running consolidated v0.7 offline checks')

    # Finance balanced/unbalanced validation.
    accounting_date = datetime.strptime('2026-07-01', '%Y-%m-%d').date()
    mapping = load_account_mapping(ROOT / 'tests/fixtures/armsoft_accounts_mapping.csv')
    balanced = parse_journal_file(ROOT / 'tests/fixtures/armsoft_balanced_journal.xml', input_format='xml', source_system='armsoft', accounting_date=accounting_date, period='2026-07')
    balanced_report = validate_batch(balanced, account_mapping=mapping)
    if not balanced_report.ok():
        errors.append('Balanced XML journal fixture should validate')
    unbalanced = parse_journal_file(ROOT / 'tests/fixtures/armsoft_unbalanced_journal.csv', input_format='csv', source_system='armsoft', accounting_date=accounting_date, period='2026-07')
    unbalanced_report = validate_batch(unbalanced, account_mapping=mapping)
    if unbalanced_report.ok():
        errors.append('Unbalanced CSV journal fixture should fail validation')
    print('[A1] Finance import fixtures OK')

    policy_errors = validate_tool_policy(ROOT / 'data/governance/tool_policy_v0.7.json')
    if policy_errors:
        errors.extend(f'tool policy: {e}' for e in policy_errors)
    print('[A1] Tool policy OK')

    control_messages = validate_control_pack(ROOT)
    if not control_messages:
        errors.append('control pack returned no validation messages')
    print('[A1] Control pack OK')

    e2e_report = run_e2e(
        ROOT / 'tests/fixtures/legacy_records/partner_records.json',
        ROOT / 'tests/fixtures/legacy_mapping/field_map_partner_approved.csv',
        Path('/tmp/a1_v07_e2e_report.json'),
    )
    if not e2e_report.get('ok'):
        errors.append('mock E2E failed')
    print('[A1] Mock Legacy -> Odoo JSON-2 E2E OK')

    db = Path(tempfile.gettempdir()) / f'a1_legal_v07_{__import__("os").getpid()}.sqlite'
    for candidate in [db, Path(str(db) + '-wal'), Path(str(db) + '-shm')]:
        if candidate.exists():
            candidate.unlink()
    docs = load_fixture(ROOT / 'rag/fixtures/initial_legal_fixture.json')
    create_index(db, docs)
    legal_answer = answer(db, 'օրինակելի հաշվային պլան', risk_level='high')
    if not legal_answer.get('citations'):
        errors.append('Legal RAG fixture answer should include citations')
    print('[A1] Legal RAG fixture OK')

    secret_findings = scan_secrets(ROOT)
    if secret_findings:
        errors.extend(secret_findings[:20])
    print('[A1] Secret scan OK')

    result = {'ok': not errors, 'errors': errors}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not errors else 2


if __name__ == '__main__':
    raise SystemExit(main())
