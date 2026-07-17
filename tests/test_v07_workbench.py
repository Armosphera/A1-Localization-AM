from pathlib import Path

from scripts.generate_implementation_sprint_board import load_json, render
from scripts.generate_translation_coverage_report import find_po_files, parse_po
from scripts.run_json2_contract_tests import run_mock_tests, validate_contract
from scripts.validate_v07_workbench import validate


def test_v07_workbench_validator_passes():
    messages = validate(Path('.'))
    assert any('required files present' in message for message in messages)


def test_v07_json2_contract_static_and_mock():
    import json

    contract = json.loads(Path('data/governance/odoo_json2_contract.json').read_text(encoding='utf-8'))
    static_messages = validate_contract(contract)
    mock_messages = run_mock_tests(contract)
    assert static_messages
    assert any('declared endpoints respond' in message for message in mock_messages)


def test_v07_sprint_board_generation():
    payload = load_json(Path('data/governance/implementation_epics.json'))
    text = render(payload)
    assert 'Implementation Sprint Board' in text
    assert 'EPIC-' in text
    assert 'Do not use Odoo Enterprise source code' in text


def test_v07_translation_coverage_parses_po_files():
    root = Path('addons_a1')
    files = find_po_files(root)
    expected_files = {
        path.with_name('hy.po')
        for path in root.glob('*/i18n/*.pot')
        if path.stat().st_size
    }
    assert set(files) == expected_files, 'expected one Armenian PO for each translatable A1 module'
    stats = [parse_po(path, root) for path in files]
    assert all(item.language == 'hy' for item in stats)
    assert sum(item.strings for item in stats) > 0
    assert sum(item.translated for item in stats) == sum(item.strings for item in stats)
    assert sum(item.empty for item in stats) == 0
    assert sum(item.fuzzy for item in stats) == 0
