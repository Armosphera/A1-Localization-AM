from __future__ import annotations

import sys
from pathlib import Path

import pytest


MODULE_ROOT = Path(__file__).parents[1] / "addons_a1" / "a1_suite_dynamic_cashflow"
sys.path.insert(0, str(MODULE_ROOT))
from lib.bank_xml import inspect_bank_xml, parse_bank_xml  # noqa: E402


MAPPING = {
    "record_tag": "Transaction",
    "fields": {
        "source_identity": "TransactionId",
        "booking_date": "BookingDate",
        "value_date": "ValueDate",
        "currency": "Currency",
        "debit": "Debit",
        "credit": "Credit",
        "counterparty": "Counterparty",
        "purpose": "Purpose",
        "document_reference": "DocumentNumber",
        "account_reference": "AccountNumber",
    },
    "summary": {
        "opening_balance": "OpeningBalance",
        "closing_balance": "ClosingBalance",
    },
}


def _statement(*, duplicate=False, closing="125.00", first_purpose="Invoice"):
    second_identity = "TX-001" if duplicate else "TX-002"
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Statement>
  <OpeningBalance>100.00</OpeningBalance>
  <ClosingBalance>{closing}</ClosingBalance>
  <Transactions>
    <Transaction>
      <TransactionId>TX-001</TransactionId>
      <BookingDate>2027-01-02</BookingDate>
      <ValueDate>2027-01-02</ValueDate>
      <Currency>AMD</Currency>
      <Debit>25.00</Debit><Credit>0</Credit>
      <Counterparty>Supplier</Counterparty><Purpose>{first_purpose}</Purpose>
      <DocumentNumber>DOC-1</DocumentNumber><AccountNumber>1234567890</AccountNumber>
    </Transaction>
    <Transaction>
      <TransactionId>{second_identity}</TransactionId>
      <BookingDate>2027-01-03</BookingDate>
      <ValueDate>2027-01-03</ValueDate>
      <Currency>AMD</Currency>
      <Debit>0</Debit><Credit>50.00</Credit>
      <Counterparty>Customer</Counterparty><Purpose>Receipt</Purpose>
      <DocumentNumber>DOC-2</DocumentNumber><AccountNumber>1234567890</AccountNumber>
    </Transaction>
  </Transactions>
</Statement>""".encode()


def test_schema_fingerprint_and_balanced_statement_are_deterministic():
    first = inspect_bank_xml(_statement())
    second = inspect_bank_xml(_statement())
    assert first == second
    result = parse_bank_xml(_statement(), MAPPING)
    assert not result.has_blocking_issues
    assert len(result.transactions) == 2
    assert result.debit_total == 25
    assert result.credit_total == 50
    assert result.transactions[0].account_reference_masked == "***7890"


def test_duplicate_bank_identity_is_blocking():
    result = parse_bank_xml(_statement(duplicate=True), MAPPING)
    assert result.has_blocking_issues
    assert "bank_source_identity_conflict" in {issue.code for issue in result.issues}


def test_balance_control_failure_is_blocking():
    result = parse_bank_xml(_statement(closing="124.00"), MAPPING)
    assert result.has_blocking_issues
    assert "bank_balance_reconciliation_failed" in {issue.code for issue in result.issues}


def test_content_hash_covers_normalized_business_metadata():
    original = parse_bank_xml(_statement(), MAPPING).transactions[0]
    corrected = parse_bank_xml(_statement(first_purpose="Corrected invoice"), MAPPING).transactions[0]
    assert original.source_identity == corrected.source_identity
    assert original.content_hash != corrected.content_hash


@pytest.mark.parametrize(
    "payload",
    [
        b"<!DOCTYPE x [<!ENTITY y 'z'>]><x>&y;</x>",
        b"<Statement><Transaction></Statement>",
    ],
)
def test_active_or_invalid_xml_is_rejected(payload):
    with pytest.raises(ValueError, match="bank_xml_"):
        inspect_bank_xml(payload)
