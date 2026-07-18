from pathlib import Path

from scripts.extract_arlis_coa import extract_accounts, parse_accounts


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


def test_html_table_preserves_conflicts_and_range_parentage():
    class_rows = "".join(
        f"<tr><td colspan='4'>ԴԱՍ {class_code}. ԴԱՍ {class_code}</td></tr>"
        for class_code in range(2, 10)
    )
    html = f"""
    <html><body>
      <table><tr><td>unrelated</td></tr></table>
      <table>
        <tr><td>Հաշիվների խմբի ծածկագիր</td><td>I կարգի հաշիվների ծածկագիր</td><td>II կարգի հաշիվների ծածկագիր</td><td></td></tr>
        <tr><td colspan='4'>ԴԱՍ 1. ՈՉ ԸՆԹԱՑԻԿ ԱԿՏԻՎՆԵՐ</td></tr>
        <tr><td>11-12</td><td></td><td></td><td>ՈՉ ԸՆԹԱՑԻԿ ՆՅՈՒԹԱԿԱՆ ԱԿՏԻՎՆԵՐ</td></tr>
        <tr><td></td><td>111</td><td></td><td>Մաշվող հիմնական միջոցներ</td></tr>
        <tr><td></td><td></td><td>1111</td><td>Շենքեր</td></tr>
        {class_rows}
        <tr><td></td><td></td><td>6222</td><td>Առաջին անուն</td></tr>
        <tr><td></td><td></td><td>6222</td><td>Երկրորդ անուն</td></tr>
      </table>
      <table><tr><td>Տնտեսական գործառնությունների բովանդակությունը</td><td>1111</td></tr></table>
    </body></html>
    """
    result = extract_accounts(
        html,
        source_url="https://www.arlis.am/hy/acts/222875",
        source_document_sha256="a" * 64,
    )

    row111 = next(row for row in result.rows if row.account_code == "111")
    row1111 = next(row for row in result.rows if row.account_code == "1111")
    duplicate_rows = [row for row in result.rows if row.account_code == "6222"]
    duplicate_review_items = [row for row in result.rejected_rows if row.normalized_code == "6222"]

    assert result.source_table_index == 2
    assert row111.parent_code == "11-12"
    assert row1111.parent_code == "111"
    assert len(duplicate_rows) == 2
    assert all("duplicate_account_code" in row.extraction_issues for row in duplicate_rows)
    assert len(duplicate_review_items) == 2
    assert len({row.issue_fingerprint for row in duplicate_review_items}) == 2


def test_html_issue_fingerprints_are_deterministic():
    class_rows = "".join(
        f"<tr><td colspan='4'>ԴԱՍ {class_code}. ԴԱՍ {class_code}</td></tr>"
        for class_code in range(1, 10)
    )
    html = f"""
    <table>
      <tr><td>Հաշիվների խմբի ծածկագիր</td><td>I կարգի հաշիվների ծածկագիր</td><td>II կարգի հաշիվների ծածկագիր</td><td></td></tr>
      {class_rows}
      <tr><td></td><td></td><td>719</td><td>Սխալ լայնությամբ ծածկագիր</td></tr>
    </table>
    """
    first = extract_accounts(html, source_url="u", source_document_sha256="b" * 64)
    second = extract_accounts(html, source_url="u", source_document_sha256="b" * 64)
    assert [row.issue_fingerprint for row in first.rejected_rows] == [
        row.issue_fingerprint for row in second.rejected_rows
    ]
