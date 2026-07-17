from odoo.tests import TransactionCase, tagged


@tagged(
    "post_install",
    "-at_install",
    "a1_install",
    "a1_optional_install",
    "a1_suite_pack_barcode_optional",
)
class TestBarcodeOptionalPack(TransactionCase):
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

    def test_reviewed_barcode_modules_are_explicit_and_installed(self):
        expected = {"barcodes_generator_abstract", "barcodes_generator_product"}
        modules = self.env["ir.module.module"].sudo().search(
            [("name", "in", sorted(expected))]
        )

        self.assertEqual(set(modules.mapped("name")), expected)
        self.assertTrue(all(module.state == "installed" for module in modules))
        self.assertFalse(any(modules.mapped("auto_install")))
        self.assertIn("barcode.rule", self.env.registry)
        self.assertIn("product.template", self.env.registry)

    def test_product_barcode_generation_is_deterministic_and_finance_neutral(self):
        rule = self.env["barcode.rule"].create(
            {
                "name": "A1 manual EAN-13 rule",
                "barcode_nomenclature_id": self.env.ref(
                    "barcodes.default_barcode_nomenclature"
                ).id,
                "type": "product",
                "sequence": 998,
                "encoding": "ean13",
                "pattern": "20.....{NNNDD}",
                "generate_type": "manual",
                "generate_model": "product.product",
            }
        )
        product = self.env["product.template"].create(
            {
                "name": "A1 barcode certification product",
                "barcode_rule_id": rule.id,
                "barcode_base": 54321,
            }
        )
        before = self._native_finance_counts()

        product.generate_barcode()

        self.assertEqual(product.barcode, "2054321000001")
        self.assertEqual(self._native_finance_counts(), before)
