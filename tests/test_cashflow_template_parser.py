from __future__ import annotations

import io
import sys
from datetime import date
from pathlib import Path

import pytest
from openpyxl import Workbook


MODULE_ROOT = Path(__file__).parents[1] / "addons_a1" / "a1_suite_dynamic_cashflow"
sys.path.insert(0, str(MODULE_ROOT))
from lib.template_parser import parse_cashflow_workbook  # noqa: E402


def _workbook_bytes(*, mismatch=False, external_formula=False):
    workbook = Workbook()
    creditors = workbook.active
    creditors.title = "Kreditor"
    creditor_headers = {
        "A2": "N",
        "B2": "Ամսաթիվ",
        "C2": "Կազմակերպություն",
        "D2": "Նպատակ",
        "E2": "Նշում",
        "F2": "Արժույթ",
        "G2": "Կուրս",
        "H2": "Պարտք",
        "I2": "Վճարում",
        "J2": "Մնացորդ",
        "K2": "Վճարման ենթակա",
        "L2": "Մարման ամսաթիվ",
        "M2": date(2027, 1, 15),
    }
    for coordinate, value in creditor_headers.items():
        creditors[coordinate] = value
    creditor_values = {
        "A3": 1,
        "B3": date(2027, 1, 3),
        "C3": "Universal Supplier",
        "D3": "Approved input",
        "E3": "DOC-001",
        "F3": "AMD",
        "G3": 1,
        "H3": 100,
        "I3": 0,
        "J3": 100,
        "K3": "=[Other.xlsx]Sheet1!A1" if external_formula else 100,
        "L3": date(2027, 1, 15),
        "M3": 90 if mismatch else 100,
    }
    for coordinate, value in creditor_values.items():
        creditors[coordinate] = value

    loans = workbook.create_sheet("Varker 2026")
    loan_headers = {
        "B1": "N",
        "C1": "Վարկատու",
        "D1": "Վարկառու",
        "F1": "Գործը.կոդ",
        "G1": "Պայմանագիր",
        "H1": "%",
        "I1": "Արժույթ",
        "J1": "Տրման ամսաթիվ",
        "K1": "Մարման ամսաթիվ",
        "L1": "Պայմանագրի գումարը",
        "O1": "Հունվար 2027",
    }
    for coordinate, value in loan_headers.items():
        loans[coordinate] = value
    loan_values = {
        "B2": 1,
        "C2": "Universal Bank",
        "D2": "Universal Borrower",
        "F2": "OP-001",
        "G2": "LOAN-001",
        "H2": 7.5,
        "I2": "AMD",
        "J2": date(2026, 1, 1),
        "K2": date(2028, 12, 31),
        "L2": 1000,
        "N2": date(2027, 1, 20),
        "O2": 50,
    }
    for coordinate, value in loan_values.items():
        loans[coordinate] = value

    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def test_parses_creditor_and_loan_profiles_without_customer_specific_names():
    result = parse_cashflow_workbook(_workbook_bytes(), profile="both")
    assert not result.has_blocking_issues
    assert len(result.events) == 2
    assert len(result.facilities) == 1
    creditor = next(event for event in result.events if event.source_kind == "creditor_schedule")
    assert creditor.event_date == date(2027, 1, 15)
    assert creditor.amount_company_currency == 100
    loan = next(event for event in result.events if event.source_kind == "loan_installment")
    assert loan.document_reference == "LOAN-001"
    assert loan.amount_company_currency == 50
    assert result.facilities[0].original_principal == 1000


def test_rejects_allocation_that_does_not_reconcile_to_payable():
    result = parse_cashflow_workbook(_workbook_bytes(mismatch=True), profile="creditor")
    assert result.has_blocking_issues
    assert "payable_allocation_mismatch" in {issue.code for issue in result.issues}
    assert not result.events


def test_external_formula_is_never_guessed_or_evaluated():
    result = parse_cashflow_workbook(_workbook_bytes(external_formula=True), profile="creditor")
    assert result.has_blocking_issues
    assert "external_formula_reference" in {issue.code for issue in result.issues}


@pytest.mark.parametrize("payload", [b"not-an-xlsx", b"PK\x03\x04"])
def test_rejects_invalid_workbook_containers(payload):
    with pytest.raises(ValueError, match="workbook_"):
        parse_cashflow_workbook(payload)
