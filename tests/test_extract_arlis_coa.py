from pathlib import Path

from scripts.extract_arlis_coa import parse_accounts


def test_parse_fixture_extracts_classes_and_accounts():
    fixture = Path('tests/fixtures/arlis_coa_39n_excerpt.txt').read_text(encoding='utf-8')
    rows = parse_accounts(fixture, source_url='https://old.arlis.am/DocumentView.aspx?docid=222875')
    codes = {r.account_code for r in rows}
    assert {'1', '2', '3', '4', '5', '6', '7', '8', '9'}.issubset(codes)
    assert '111' in codes
    assert '1111' in codes
    row1111 = next(r for r in rows if r.account_code == '1111')
    assert row1111.parent_code == '111'
    assert row1111.class_code == '1'
    assert row1111.statement_section == 'balance_sheet_asset'


def test_no_duplicate_codes():
    fixture = Path('tests/fixtures/arlis_coa_39n_excerpt.txt').read_text(encoding='utf-8')
    rows = parse_accounts(fixture, source_url='https://old.arlis.am/DocumentView.aspx?docid=222875')
    codes = [r.account_code for r in rows]
    assert len(codes) == len(set(codes))
