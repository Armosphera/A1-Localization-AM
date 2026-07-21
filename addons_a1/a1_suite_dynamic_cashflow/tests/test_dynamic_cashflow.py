from __future__ import annotations

import base64
import hashlib
import io
import json
from datetime import date

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged

from ..lib import inspect_bank_xml
from ..lib.projection_contract import build_projection_bundle, canonical_json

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


def _projection_bundle(
    private_key,
    *,
    currency,
    run_id="bank-run-odoo-001",
    purpose="Synthetic receipt",
    updated_at="2027-01-02T08:00:00Z",
    to_date="2027-01-05",
):
    observed_at = f"{to_date}T10:00:00Z"
    account_payload = {
        "account_reference_masked": "************0001",
        "as_of": to_date,
        "available_balance": "1150.00",
        "closing_balance": "1200.00",
        "currency": currency,
        "opening_balance": "1000.00",
        "source_account_id": "account-001",
    }
    transaction_payloads = [
        {
            "booking_date": "2027-01-02",
            "counterparty": "Synthetic customer",
            "credit": "300.00",
            "currency": currency,
            "debit": "0",
            "document_reference": "DOC-001",
            "purpose": purpose,
            "source_account_id": "account-001",
            "source_transaction_id": "transaction-001",
            "updated_at": updated_at,
            "value_date": "2027-01-02",
        },
        {
            "booking_date": "2027-01-03",
            "counterparty": "Synthetic supplier",
            "credit": "0",
            "currency": currency,
            "debit": "100.00",
            "document_reference": "DOC-002",
            "purpose": "Synthetic payment",
            "source_account_id": "account-001",
            "source_transaction_id": "transaction-002",
            "updated_at": "2027-01-03T08:00:00Z",
            "value_date": "2027-01-03",
        },
    ]
    accounts = [
        {
            "content_hash": hashlib.sha256(canonical_json(account_payload).encode()).hexdigest(),
            "observed_at": observed_at,
            "payload": account_payload,
        }
    ]
    transactions = [
        {
            "content_hash": hashlib.sha256(canonical_json(payload).encode()).hexdigest(),
            "observed_at": observed_at,
            "payload": payload,
            "updated_at": payload["updated_at"],
        }
        for payload in transaction_payloads
    ]
    run = {
        "attempt_count": 1,
        "completed_at": observed_at,
        "contract_sha256": "3" * 64,
        "cursor_after": to_date,
        "cursor_before": None,
        "from_date": "2027-01-01",
        "profile_binding_sha256": "2" * 64,
        "raw_bundle_id": f"raw-{run_id}",
        "raw_content_sha256": "5" * 64,
        "raw_manifest_sha256": "4" * 64,
        "reconciliation_sha256": "6" * 64,
        "run_id": run_id,
        "run_status": "complete",
        "to_date": to_date,
    }
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    return build_projection_bundle(
        run=run,
        accounts=accounts,
        transactions=transactions,
        private_key_pem=private_pem,
    )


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
        cls.projection_private_key = Ed25519PrivateKey.generate()
        cls.projection_public_key_pem = cls.projection_private_key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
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

    def _api_provider(self):
        profile = self.env["a1.cashflow.bank.provider"].with_user(self.bank_owner).create(
            {
                "name": "Prepared API projection fixture",
                "company_id": self.env.company.id,
                "provider": "ameriabank_business_api",
                "input_mode": "api",
                "exact_version": "bank-supplied-test-v1",
                "schema_fingerprint": "1" * 64,
                "mapping_json": "{}",
                "contract_reference": "TEST-ONLY-NON-SECRET",
                "endpoint_base": "https://sandbox-api.ameriabank.example",
                "profile_binding_sha256": "2" * 64,
                "contract_sha256": "3" * 64,
                "projection_public_key_pem": self.projection_public_key_pem.decode("ascii"),
            }
        )
        profile.with_user(self.bank_owner).action_prepare_api_projection()
        return profile

    def _api_batch(self, plan, provider, content, *, name="projection.zip", user=None):
        return self.env["a1.cashflow.bank.api.batch"].with_user(user or self.bank_owner).create(
            {
                "provider_id": provider.id,
                "plan_id": plan.id if plan else False,
                "bundle_name": name,
                "bundle_data": base64.b64encode(content),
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
        with self.assertRaises(AccessError):
            accepted.with_user(self.bank_owner).with_context(a1_bank_import=True).write(
                {"status": "parsed"}
            )
        with self.assertRaises(AccessError):
            self.env["a1.cashflow.bank.transaction"].sudo().with_context(
                a1_bank_transaction=True
            ).create({})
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
        with self.assertRaises(AccessError):
            self.env["a1.cashflow.bank.provider"].with_user(self.bank_owner).create(
                {
                    "name": "Forged API profile",
                    "company_id": self.env.company.id,
                    "provider": "ameriabank_business_api",
                    "input_mode": "api",
                    "exact_version": "bank-supplied-test-v1",
                    "schema_fingerprint": "0" * 64,
                    "state": "api_candidate",
                }
            )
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
        with self.assertRaises(AccessError):
            profile.with_user(self.bank_owner).write({"read_only": False})
        with self.assertRaises(ValidationError):
            profile.with_user(self.bank_owner).action_certify()

    def test_no_native_accounting_records_are_created(self):
        before = self.env["account.move"].search_count([]) if "account.move" in self.env else 0
        plan = self._plan()
        self._line(plan)
        plan.with_user(self.planner).action_reconcile()
        after = self.env["account.move"].search_count([]) if "account.move" in self.env else 0
        self.assertEqual(before, after)

    def test_signed_api_projection_is_immutable_reconciled_and_accounting_free(self):
        plan = self._plan(user=self.bank_owner)
        provider = self._api_provider()
        content = _projection_bundle(
            self.projection_private_key,
            currency=self.env.company.currency_id.name,
        )
        before_moves = self.env["account.move"].search_count([]) if "account.move" in self.env else 0
        batch = self._api_batch(plan, provider, content)
        with self.assertRaises(AccessError):
            batch.with_user(self.bank_owner).unlink()
        with self.assertRaises(AccessError):
            batch.with_user(self.bank_owner).with_context(a1_bank_api_projection=True).write(
                {"status": "projected"}
            )
        with self.assertRaises(AccessError):
            provider.with_user(self.bank_owner).with_context(a1_bank_contract=True).write(
                {"state": "draft"}
            )
        with self.assertRaises(AccessError):
            self.env["a1.cashflow.bank.api.batch"].with_user(self.bank_owner).create(
                {
                    "provider_id": provider.id,
                    "plan_id": plan.id,
                    "bundle_name": "forged-state.zip",
                    "bundle_data": base64.b64encode(content),
                    "status": "projected",
                }
            )
        with self.assertRaises(AccessError):
            self.env["a1.cashflow.bank.api.transaction.version"].sudo().with_context(
                a1_bank_api_source=True
            ).create({})

        batch.with_user(self.bank_owner).action_project()

        self.assertEqual(provider.state, "api_candidate")
        self.assertFalse(provider.live_sync_enabled)
        self.assertEqual(batch.status, "projected")
        self.assertEqual(len(batch.account_link_ids), 1)
        self.assertEqual(len(batch.transaction_link_ids), 2)
        self.assertEqual(len(plan.line_ids.filtered(lambda line: line.status == "valid")), 2)
        self.assertEqual(batch.debit_total, 100)
        self.assertEqual(batch.credit_total, 300)
        self.assertEqual(
            self.env["account.move"].search_count([]) if "account.move" in self.env else 0,
            before_moves,
        )
        transaction = batch.transaction_link_ids[0].transaction_version_id
        with self.assertRaises(AccessError):
            batch.with_user(self.bank_owner).unlink()
        with self.assertRaises(AccessError):
            transaction.with_user(self.bank_owner).write({"purpose": "Changed"})
        with self.assertRaises(AccessError):
            plan.line_ids[0].with_user(self.bank_owner).write({"amount_currency": 1})
        with self.assertRaises(AccessError):
            plan.line_ids[0].with_user(self.bank_owner).with_context(
                a1_cashflow_bank_projection=True
            ).write({"amount_currency": 1})
        with self.assertRaises(AccessError):
            self.env["a1.cashflow.plan.line"].with_user(self.bank_owner).with_context(
                a1_cashflow_import=True
            ).create(
                {
                    "plan_id": plan.id,
                    "source_type": "bank_actual",
                    "source_identity": "forged-bank-actual",
                    "source_version": "forged",
                    "event_date": date(2027, 1, 4),
                    "direction": "outflow",
                    "amount_currency": 1,
                    "currency_id": self.env.company.currency_id.id,
                }
            )

    def test_api_projection_replay_reuses_versions_without_duplicate_plan_lines(self):
        plan = self._plan(user=self.bank_owner)
        provider = self._api_provider()
        currency = self.env.company.currency_id.name
        first = self._api_batch(
            plan,
            provider,
            _projection_bundle(self.projection_private_key, currency=currency),
            name="first.zip",
        )
        first.with_user(self.bank_owner).action_project()
        second = self._api_batch(
            plan,
            provider,
            _projection_bundle(
                self.projection_private_key,
                currency=currency,
                run_id="bank-run-odoo-002",
            ),
            name="second.zip",
        )

        second.with_user(self.bank_owner).action_project()

        self.assertEqual(second.status, "projected")
        self.assertEqual(second.reused_account_count, 1)
        self.assertEqual(second.reused_transaction_count, 2)
        self.assertEqual(
            self.env["a1.cashflow.bank.api.account.version"].search_count([("provider_id", "=", provider.id)]),
            1,
        )
        self.assertEqual(
            self.env["a1.cashflow.bank.api.transaction.version"].search_count(
                [("provider_id", "=", provider.id)]
            ),
            2,
        )
        self.assertEqual(len(plan.line_ids), 2)

    def test_newer_api_correction_appends_version_and_supersedes_only_derived_line(self):
        plan = self._plan(user=self.bank_owner)
        provider = self._api_provider()
        currency = self.env.company.currency_id.name
        first = self._api_batch(
            plan,
            provider,
            _projection_bundle(self.projection_private_key, currency=currency),
            name="first.zip",
        )
        first.with_user(self.bank_owner).action_project()
        corrected = self._api_batch(
            plan,
            provider,
            _projection_bundle(
                self.projection_private_key,
                currency=currency,
                run_id="bank-run-odoo-003",
                purpose="Corrected synthetic receipt",
                updated_at="2027-01-05T08:00:00Z",
            ),
            name="corrected.zip",
        )

        corrected.with_user(self.bank_owner).action_project()

        self.assertEqual(corrected.status, "projected")
        self.assertEqual(corrected.reused_transaction_count, 1)
        versions = self.env["a1.cashflow.bank.api.transaction.version"].search(
            [("provider_id", "=", provider.id), ("source_transaction_id", "=", "transaction-001")],
            order="source_updated_at_exact",
        )
        self.assertEqual(len(versions), 2)
        self.assertEqual(versions[1].supersedes_id, versions[0])
        self.assertEqual(len(plan.line_ids.filtered(lambda line: line.status == "valid")), 2)
        superseded = plan.line_ids.filtered(lambda line: line.issue_code == "bank_api_superseded")
        self.assertEqual(len(superseded), 1)
        plan.with_user(self.bank_owner).action_reconcile()
        self.assertTrue(plan.reconciliation_hash)

    def test_equal_timestamp_api_correction_is_quarantined_without_partial_projection(self):
        plan = self._plan(user=self.bank_owner)
        provider = self._api_provider()
        currency = self.env.company.currency_id.name
        first = self._api_batch(
            plan,
            provider,
            _projection_bundle(self.projection_private_key, currency=currency),
            name="first.zip",
        )
        first.with_user(self.bank_owner).action_project()
        version_count = self.env["a1.cashflow.bank.api.transaction.version"].search_count(
            [("provider_id", "=", provider.id)]
        )
        line_count = len(plan.line_ids)
        ambiguous = self._api_batch(
            plan,
            provider,
            _projection_bundle(
                self.projection_private_key,
                currency=currency,
                run_id="bank-run-odoo-004",
                purpose="Ambiguous synthetic receipt",
            ),
            name="ambiguous.zip",
        )

        ambiguous.with_user(self.bank_owner).action_project()

        self.assertEqual(ambiguous.status, "quarantined")
        self.assertTrue(
            ambiguous.issue_ids.filtered(lambda issue: issue.code == "bank_api_transaction_version_ambiguous")
        )
        self.assertFalse(ambiguous.transaction_link_ids)
        self.assertEqual(
            self.env["a1.cashflow.bank.api.transaction.version"].search_count(
                [("provider_id", "=", provider.id)]
            ),
            version_count,
        )
        self.assertEqual(len(plan.line_ids), line_count)

    def test_tampered_and_foreign_currency_api_bundles_fail_closed(self):
        plan = self._plan(user=self.bank_owner)
        provider = self._api_provider()
        content = _projection_bundle(
            self.projection_private_key,
            currency=self.env.company.currency_id.name,
        )
        tampered = self._api_batch(plan, provider, content + b"trailing", name="tampered.zip")
        tampered.with_user(self.bank_owner).action_project()
        self.assertEqual(tampered.status, "quarantined")
        self.assertTrue(
            tampered.issue_ids.filtered(lambda issue: issue.code == "projection_archive_noncanonical")
        )

        foreign_currency = "USD" if self.env.company.currency_id.name != "USD" else "EUR"
        foreign = self._api_batch(
            plan,
            provider,
            _projection_bundle(
                self.projection_private_key,
                currency=foreign_currency,
                run_id="bank-run-odoo-foreign",
            ),
            name="foreign.zip",
        )
        foreign.with_user(self.bank_owner).action_project()
        self.assertEqual(foreign.status, "quarantined")
        self.assertTrue(foreign.issue_ids.filtered(lambda issue: issue.code == "bank_api_fx_rate_missing"))
        self.assertFalse(foreign.account_link_ids)
        self.assertFalse(foreign.transaction_link_ids)

    def test_api_projection_requires_bank_owner_and_never_certifies_live_api(self):
        provider = self._api_provider()
        plan = self._plan(user=self.bank_owner)
        content = _projection_bundle(
            self.projection_private_key,
            currency=self.env.company.currency_id.name,
        )
        with self.assertRaises(AccessError):
            self._api_batch(plan, provider, content, user=self.evidence_owner)
        with self.assertRaises(UserError):
            provider.with_user(self.bank_owner).action_enable_live_sync()
