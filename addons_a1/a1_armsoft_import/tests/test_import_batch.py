import base64

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install", "a1_install")
class TestA1ArmsoftImportBatch(TransactionCase):
    def test_unbalanced_batch_quarantines(self):
        batch = self.env["a1.armsoft.import.batch"].create({
            "source_system": "manual_fixture",
            "company_id": self.env.company.id,
            "file_name": "unbalanced.csv",
            "file_hash": "test-unbalanced-hash",
            "accounting_date": "2026-01-31",
            "period": "2026-01",
        })
        self.env["a1.armsoft.import.line.raw"].create({
            "batch_id": batch.id,
            "source_row_no": 1,
            "document_date": "2026-01-31",
            "account_debit": "111",
            "account_credit": "521",
            "debit_amount": 100.0,
            "credit_amount": 90.0,
        })
        action = batch.action_validate()
        self.assertEqual(batch.status, "quarantined")
        self.assertEqual(action["tag"], "display_notification")
        self.assertEqual(action["params"]["type"], "danger")
        self.assertTrue(action["params"]["sticky"])
        self.assertEqual(len(batch.error_ids), 1)
        self.assertEqual(batch.error_ids.severity, "blocking")

        batch.action_validate()
        self.assertEqual(len(batch.error_ids), 1, "Repeated validation must not duplicate the same quarantine error")

    def test_malformed_file_staging_persists_quarantine(self):
        csv_data = b"account_debit,debit_amount,credit_amount\n111,100,100\n"
        wizard = self.env["a1.armsoft.import.wizard"].create({
            "source_system": "manual_fixture",
            "company_id": self.env.company.id,
            "accounting_date": "2026-01-31",
            "period": "2026-01",
            "input_format": "csv",
            "file_name": "missing-credit-account.csv",
            "file_data": base64.b64encode(csv_data),
        })

        action = wizard.action_stage_file()
        batch = self.env["a1.armsoft.import.batch"].browse(action["res_id"])

        self.assertEqual(batch.status, "quarantined")
        self.assertFalse(batch.line_ids)
        self.assertEqual(len(batch.error_ids), 1)
        self.assertIn("missing required fields: account_credit", batch.error_ids.message)

    def test_armenian_action_and_python_error_translations_are_loaded(self):
        action = self.env.ref("a1_armsoft_import.a1_armsoft_batch_action").with_context(
            lang="hy_AM"
        )
        self.assertEqual(action.name, "Օրական մատյանի ներմուծումներ")

        batch = self.env["a1.armsoft.import.batch"].create({
            "source_system": "manual_fixture",
            "company_id": self.env.company.id,
            "file_name": "empty-hy.csv",
            "file_hash": "test-empty-hy-translation-hash",
            "accounting_date": "2026-01-31",
            "period": "2026-01",
        })
        with self.assertRaisesRegex(
            UserError,
            "Դատարկ ներմուծման փաթեթը հնարավոր չէ վավերացնել",
        ):
            batch.with_context(lang="hy_AM").action_validate()
