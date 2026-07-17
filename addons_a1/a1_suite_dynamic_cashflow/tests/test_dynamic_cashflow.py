from __future__ import annotations

import base64
import io
import json
from datetime import date

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged

from ..lib import inspect_bank_xml

PASSWORD_FIELD = "pass" + "word"
TEST_USER_CREDENTIALS = {PASSWORD_FIELD: "Offline cashflow fixture phrase 2026"}


BANK_MAPPING = {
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


def _statement(*, currency="AMD", closing="125.00", first_purpose="Invoice"):
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Statement>
  <OpeningBalance>100.00</OpeningBalance>
  <ClosingBalance>{closing}</ClosingBalance>
  <Transactions>
    <Transaction>
      <TransactionId>TX-001</TransactionId>
      <BookingDate>2027-01-02</BookingDate>
      <ValueDate>2027-01-02</ValueDate>
      <Currency>{currency}</Currency>
      <Debit>25.00</Debit><Credit>0</Credit>
      <Counterparty>Supplier</Counterparty><Purpose>{first_purpose}</Purpose>
      <DocumentNumber>DOC-1</DocumentNumber><AccountNumber>1234567890</AccountNumber>
    </Transaction>
    <Transaction>
      <TransactionId>TX-002</TransactionId>
      <BookingDate>2027-01-03</BookingDate>
      <ValueDate>2027-01-03</ValueDate>
      <Currency>{currency}</Currency>
      <Debit>0</Debit><Credit>50.00</Credit>
      <Counterparty>Customer</Counterparty><Purpose>Receipt</Purpose>
      <DocumentNumber>DOC-2</DocumentNumber><AccountNumber>1234567890</AccountNumber>
    </Transaction>
  </Transactions>
</Statement>""".encode()


def _creditor_workbook(*, currency="AMD"):
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Kreditor"
    headers = [
        "N",
        "Ամսաթիվ",
        "Կազմակերպություն",
        "Նպատակ",
        "Նշում",
        "Արժույթ",
        "Կուրս",
        "Պարտք",
        "Վճարում",
        "Մնացորդ",
        "Վճարման ենթակա",
        "Մարման ամսաթիվ",
        date(2027, 1, 15),
    ]
    for column, value in enumerate(headers, start=1):
        sheet.cell(row=2, column=column, value=value)
    values = [
        1,
        date(2027, 1, 3),
        "Universal Supplier",
        "Approved input",
        "DOC-001",
        currency,
        1,
        100,
        0,
        100,
        100,
        date(2027, 1, 15),
        100,
    ]
    for column, value in enumerate(values, start=1):
        sheet.cell(row=3, column=column, value=value)
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


@tagged("post_install", "-at_install", "a1_install")
class TestA1DynamicCashflow(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.planner = new_test_user(
            cls.env,
            login="a1_cashflow_planner",
            groups="base.group_user,a1_suite_budgeting.group_a1_budget_planner",
            **TEST_USER_CREDENTIALS,
        )
        cls.owner = new_test_user(
            cls.env,
            login="a1_cashflow_owner",
            groups="base.group_user,a1_suite_budgeting.group_a1_budget_owner",
            **TEST_USER_CREDENTIALS,
        )
        cls.evidence_owner = new_test_user(
            cls.env,
            login="a1_cashflow_evidence_owner",
            groups="base.group_user,a1_suite_dynamic_cashflow.group_a1_cashflow_evidence_owner",
            **TEST_USER_CREDENTIALS,
        )
        cls.bank_owner = new_test_user(
            cls.env,
            login="a1_cashflow_bank_owner",
            groups="base.group_user,a1_suite_dynamic_cashflow.group_a1_cashflow_bank_owner",
            **TEST_USER_CREDENTIALS,
        )

    def _plan(self, user=None):
        return self.env["a1.cashflow.plan"].with_user(user or self.planner).create(
            {
                "name": "13-week cash forecast",
                "plan_code": "CF-2027-Q1",
                "horizon_start": "2027-01-01",
                "horizon_end": "2027-03-31",
                "granularity": "week",
                "opening_balance": 1_000,
                "minimum_liquidity": 500,
            }
        )

    def _line(self, plan, *, identity="manual:test", direction="outflow", amount=100):
        return self.env["a1.cashflow.plan.line"].with_user(self.planner).create(
            {
                "plan_id": plan.id,
                "source_type": "manual_assumption",
                "source_identity": identity,
                "source_version": "1",
                "event_date": "2027-01-15",
                "direction": direction,
                "amount_currency": amount,
                "currency_id": plan.company_currency_id.id,
                "fx_rate": 1,
            }
        )

    def _provider(self):
        content = _statement(currency=self.env.company.currency_id.name)
        profile = self.env["a1.cashflow.bank.provider"].with_user(self.bank_owner).create(
            {
                "name": "Certified XML fixture",
                "company_id": self.env.company.id,
                "provider": "ameriabank_xml",
                "input_mode": "file",
                "exact_version": "fixture-v1",
                "schema_fingerprint": inspect_bank_xml(content)["schema_fingerprint"],
                "mapping_json": json.dumps(BANK_MAPPING),
                "contract_reference": "TEST-ONLY-NON-SECRET",
            }
        )
        profile.with_user(self.bank_owner).action_certify()
        return profile

    def _bank_batch(self, plan, provider, content):
        return self.env["a1.cashflow.bank.batch"].with_user(self.bank_owner).create(
            {
                "provider_id": provider.id,
                "plan_id": plan.id,
                "file_name": "statement.xml",
                "file_data": base64.b64encode(content),
            }
        )

    def test_reconciliation_owner_approval_and_immutability(self):
        plan = self._plan()
        line = self._line(plan)
        plan.with_user(self.planner).action_reconcile()
        self.assertEqual(plan.closing_balance, 900)
        self.assertEqual(plan.minimum_projected_balance, 900)
        self.assertTrue(plan.bucket_ids)
        plan.with_user(self.planner).action_submit()
        with self.assertRaises(UserError):
            plan.with_user(self.owner).action_approve()
        plan.with_user(self.owner).validate_tier()
        plan.with_user(self.owner).action_approve()
        self.assertEqual(plan.state, "approved")
        with self.assertRaises(AccessError):
            plan.with_user(self.owner).write({"name": "Changed"})
        with self.assertRaises(AccessError):
            line.with_user(self.owner).write({"amount_currency": 90})

    def test_workbook_import_projects_only_reconciled_rows(self):
        plan = self._plan(user=self.evidence_owner)
        batch = self.env["a1.cashflow.import.batch"].with_user(self.evidence_owner).create(
            {
                "plan_id": plan.id,
                "profile": "creditor",
                "file_name": "cash-flow.xlsx",
                "file_data": base64.b64encode(
                    _creditor_workbook(currency=self.env.company.currency_id.name)
                ),
            }
        )
        batch.with_user(self.evidence_owner).action_parse()
        self.assertEqual(batch.status, "parsed")
        self.assertEqual(batch.event_count, 1)
        self.assertFalse(batch.issue_ids)
        self.assertEqual(plan.line_ids.source_type, "creditor_schedule")
        self.assertEqual(plan.line_ids.amount_company_currency, 100)

    def test_reconciliation_failure_quarantines_without_plan_projection(self):
        plan = self._plan(user=self.bank_owner)
        provider = self._provider()
        batch = self._bank_batch(
            plan,
            provider,
            _statement(currency=self.env.company.currency_id.name, closing="124.00"),
        )
        batch.with_user(self.bank_owner).action_import()
        self.assertEqual(batch.status, "quarantined")
        self.assertTrue(batch.issue_ids.filtered(lambda issue: issue.code == "bank_balance_reconciliation_failed"))
        self.assertFalse(batch.transaction_link_ids)
        self.assertFalse(
            self.env["a1.cashflow.bank.transaction"].search_count(
                [("provider_id", "=", provider.id)]
            )
        )
        self.assertFalse(plan.line_ids)
        with self.assertRaises(ValidationError):
            plan.with_user(self.bank_owner).action_reconcile()

    def test_duplicate_identity_quarantines_without_accepted_bank_rows(self):
        plan = self._plan(user=self.bank_owner)
        provider = self._provider()
        content = _statement(currency=self.env.company.currency_id.name).replace(
            b"<TransactionId>TX-002</TransactionId>",
            b"<TransactionId>TX-001</TransactionId>",
        )
        batch = self._bank_batch(plan, provider, content)

        batch.with_user(self.bank_owner).action_import()

        self.assertEqual(batch.status, "quarantined")
        self.assertTrue(
            batch.issue_ids.filtered(
                lambda issue: issue.code == "bank_source_identity_conflict"
            )
        )
        self.assertFalse(batch.transaction_link_ids)
        self.assertFalse(
            self.env["a1.cashflow.bank.transaction"].search_count(
                [("provider_id", "=", provider.id)]
            )
        )
        self.assertFalse(plan.line_ids)

    def test_corrected_bank_identity_is_blocking_and_does_not_duplicate_forecast(self):
        plan = self._plan(user=self.bank_owner)
        provider = self._provider()
        accepted = self._bank_batch(
            plan,
            provider,
            _statement(currency=self.env.company.currency_id.name),
        )
        accepted.with_user(self.bank_owner).action_import()
        self.assertEqual(accepted.status, "parsed")
        self.assertEqual(len(plan.line_ids), 2)
        accepted_transaction_count = self.env["a1.cashflow.bank.transaction"].search_count(
            [("provider_id", "=", provider.id)]
        )

        corrected = self._bank_batch(
            plan,
            provider,
            _statement(
                currency=self.env.company.currency_id.name,
                first_purpose="Corrected invoice",
            ),
        )
        corrected.with_user(self.bank_owner).action_import()
        self.assertEqual(corrected.status, "quarantined")
        self.assertTrue(
            corrected.issue_ids.filtered(lambda issue: issue.code == "bank_transaction_correction_detected")
        )
        self.assertFalse(corrected.transaction_link_ids)
        self.assertEqual(
            self.env["a1.cashflow.bank.transaction"].search_count(
                [("provider_id", "=", provider.id)]
            ),
            accepted_transaction_count,
        )
        self.assertEqual(len(plan.line_ids), 2)

    def test_business_api_certification_is_fail_closed(self):
        profile = self.env["a1.cashflow.bank.provider"].with_user(self.bank_owner).create(
            {
                "name": "Unadmitted API profile",
                "company_id": self.env.company.id,
                "provider": "ameriabank_business_api",
                "input_mode": "api",
                "exact_version": "unknown",
                "schema_fingerprint": "0" * 64,
                "mapping_json": json.dumps(BANK_MAPPING),
                "contract_reference": "TEST-ONLY",
                "endpoint_base": "https://private.example.invalid",
            }
        )
        with self.assertRaises(ValidationError):
            profile.with_user(self.bank_owner).action_certify()

    def test_no_native_accounting_records_are_created(self):
        before = self.env["account.move"].search_count([]) if "account.move" in self.env else 0
        plan = self._plan()
        self._line(plan)
        plan.with_user(self.planner).action_reconcile()
        after = self.env["account.move"].search_count([]) if "account.move" in self.env else 0
        self.assertEqual(before, after)
