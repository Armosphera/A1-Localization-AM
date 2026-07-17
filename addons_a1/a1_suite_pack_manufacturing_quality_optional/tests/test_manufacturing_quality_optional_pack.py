from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged(
    "post_install",
    "-at_install",
    "a1_install",
    "a1_optional_install",
    "a1_suite_pack_manufacturing_quality_optional",
)
class TestManufacturingQualityOptionalPack(TransactionCase):
    def _native_finance_counts(self):
        return {
            model_name: self.env[model_name].sudo().search_count([])
            for model_name in (
                "account.move",
                "account.move.line",
                "account.analytic.line",
                "product.value",
            )
        }

    def test_quality_profile_is_explicit_and_installed(self):
        module = self.env["ir.module.module"].sudo().search(
            [("name", "=", "quality_control_oca")], limit=1
        )

        self.assertEqual(module.state, "installed")
        self.assertFalse(module.auto_install)
        self.assertIn("qc.test", self.env.registry)
        self.assertIn("qc.inspection", self.env.registry)

    def test_successful_quality_inspection_creates_no_native_finance(self):
        product = self.env["product.product"].create(
            {"name": "A1 inspected manufactured product", "is_storable": True}
        )
        category = self.env.ref(
            "quality_control_oca.qc_test_template_category_generic"
        )
        test = self.env["qc.test"].create(
            {
                "name": "A1 dimensional inspection",
                "category": category.id,
                "test_lines": [
                    Command.create(
                        {
                            "name": "Length",
                            "type": "quantitative",
                            "min_value": 9.0,
                            "max_value": 11.0,
                            "uom_id": self.env.ref("uom.product_uom_unit").id,
                        }
                    )
                ],
            }
        )
        before = self._native_finance_counts()
        inspection_model = self.env["qc.inspection"]
        inspection = inspection_model.create(
            {
                "name": "A1 completed quality inspection",
                "object_id": f"{product._name},{product.id}",
                "test": test.id,
                "inspection_lines": inspection_model._prepare_inspection_lines(test),
            }
        )
        inspection.action_todo()
        inspection.inspection_lines.quantitative_value = 10.0
        inspection.action_confirm()
        inspection.action_approve()

        self.assertEqual(inspection.state, "success")
        self.assertEqual(inspection.product_id, product)
        self.assertEqual(self._native_finance_counts(), before)
