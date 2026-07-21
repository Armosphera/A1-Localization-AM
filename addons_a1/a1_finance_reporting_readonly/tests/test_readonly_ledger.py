from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, tagged
from odoo.tools.safe_eval import safe_eval


@tagged("post_install", "-at_install", "a1_install")
class TestA1ReadonlyLedger(TransactionCase):
    def test_ledger_requires_import_context(self):
        batch = self.env["a1.armsoft.import.batch"].create({
            "source_system": "manual_fixture",
            "company_id": self.env.company.id,
            "file_name": "balanced.csv",
            "file_hash": "test-ledger-context-hash",
            "accounting_date": "2026-01-31",
            "period": "2026-01",
        })
        with self.assertRaises(AccessError):
            self.env["a1.finance.ledger.line"].create({
                "company_id": self.env.company.id,
                "source_batch_id": batch.id,
                "accounting_date": "2026-01-31",
                "entry_side": "debit",
                "reporting_account_code": "111",
                "amount_debit": 100.0,
                "amount_credit": 0.0,
            })

    def test_armenian_reporting_action_translation_is_loaded(self):
        action = self.env.ref(
            "a1_finance_reporting_readonly.a1_finance_ledger_action"
        ).with_context(lang="hy_AM")

        self.assertEqual(action.name, "Միայն ընթերցման հաշվետվական մատյան")

    def test_reporting_action_excludes_withdrawn_evidence_by_default(self):
        action = self.env.ref("a1_finance_reporting_readonly.a1_finance_ledger_action")

        self.assertIn(("reporting_enabled", "=", True), safe_eval(action.domain))
