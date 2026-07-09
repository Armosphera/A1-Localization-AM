from __future__ import annotations

from datetime import date
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pytest

from a1_finance_import.parser import detect_journal_format, parse_journal_file, parse_journal_xml, parse_journal_xlsx
from a1_finance_import.validator import load_account_mapping, validate_batch
from scripts.project_journal_file_to_ledger import project_file

ROOT = Path(__file__).resolve().parents[1]

HEADERS = [
    "source_row_no", "journal_code", "document_no", "document_date", "account_debit", "account_credit",
    "debit_amount", "credit_amount", "currency", "fx_rate", "partner_code", "department", "project", "memo",
]
ROW = ["1", "GJ", "AS-XLSX-1", "2026-07-01", "1111", "521", "1000.00", "1000.00", "AMD", "1", "P001", "FIN", "A1", "XLSX fixture"]


def _col_name(index: int) -> str:
    result = ""
    while index:
        index, rem = divmod(index - 1, 26)
        result = chr(65 + rem) + result
    return result


def _cell_xml(col: int, row: int, value: str) -> str:
    ref = f"{_col_name(col)}{row}"
    escaped = value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return f'<c r="{ref}" t="inlineStr"><is><t>{escaped}</t></is></c>'


def write_minimal_xlsx(path: Path) -> None:
    rows_xml = []
    for row_index, values in enumerate([HEADERS, ROW], start=1):
        cells = "".join(_cell_xml(col, row_index, value) for col, value in enumerate(values, start=1))
        rows_xml.append(f'<row r="{row_index}">{cells}</row>')
    sheet_xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>' + "".join(rows_xml) + '</sheetData></worksheet>'
    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        archive.writestr('[Content_Types].xml', '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
</Types>''')
        archive.writestr('_rels/.rels', '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>''')
        archive.writestr('xl/workbook.xml', '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
<sheets><sheet name="Journal" sheetId="1" r:id="rId1"/></sheets>
</workbook>''')
        archive.writestr('xl/_rels/workbook.xml.rels', '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
</Relationships>''')
        archive.writestr('xl/worksheets/sheet1.xml', sheet_xml)


def test_xml_import_validates_with_aliases():
    mapping = load_account_mapping(ROOT / "tests/fixtures/armsoft_accounts_mapping.csv")
    batch = parse_journal_xml(
        ROOT / "tests/fixtures/armsoft_balanced_journal.xml",
        source_system="armsoft",
        accounting_date=date(2026, 7, 1),
        period="2026-07",
    )
    report = validate_batch(batch, account_mapping=mapping)
    assert report.ok()
    assert batch.lines[0].account_debit == "1111"
    assert batch.lines[0].account_credit == "521"


def test_xlsx_import_validates(tmp_path):
    pytest.importorskip("openpyxl", reason="XLSX import requires the optional openpyxl runtime dep")
    path = tmp_path / "armsoft.xlsx"
    write_minimal_xlsx(path)
    assert detect_journal_format(path) == "xlsx"
    mapping = load_account_mapping(ROOT / "tests/fixtures/armsoft_accounts_mapping.csv")
    batch = parse_journal_xlsx(path, source_system="armsoft", accounting_date=date(2026, 7, 1), period="2026-07")
    report = validate_batch(batch, account_mapping=mapping)
    assert report.ok()
    assert batch.file_name == "armsoft.xlsx"


def test_auto_parser_and_ledger_projection_for_xml(tmp_path):
    input_path = ROOT / "tests/fixtures/armsoft_balanced_journal.xml"
    assert detect_journal_format(input_path) == "xml"
    batch = parse_journal_file(input_path, source_system="armsoft", accounting_date=date(2026, 7, 1), period="2026-07")
    assert len(batch.lines) == 1
    output = tmp_path / "ledger.csv"
    count = project_file(input_path, output, accounting_date="2026-07-01", period="2026-07")
    assert count == 2
    text = output.read_text(encoding="utf-8")
    assert "debit" in text and "credit" in text
