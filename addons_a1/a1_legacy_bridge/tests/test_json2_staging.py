from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install", "a1_install")
class TestA1Json2Staging(TransactionCase):
    def test_json2_stage_records_non_accounting_partner(self):
        result = self.env["a1.legacy.staging.batch"].json2_stage_records(
            entity="partner",
            records=[{"id": "P-001", "name": "Redacted Partner"}],
            source_fragment="#fixture",
            batch_name="Fixture partner staging",
        )
        self.assertEqual(result["record_count"], 1)
        self.assertEqual(result["records"][0]["target_model"], "res.partner")
