from odoo.exceptions import ValidationError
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
        with self.assertRaises(ValidationError):
            batch.action_validate()
        self.assertEqual(batch.status, "quarantined")
