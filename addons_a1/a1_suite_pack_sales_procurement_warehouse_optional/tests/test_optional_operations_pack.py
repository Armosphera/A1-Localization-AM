from odoo.tests import TransactionCase, tagged


@tagged(
    "post_install",
    "-at_install",
    "a1_install",
    "a1_optional_install",
    "a1_suite_pack_sales_procurement_warehouse_optional",
)
class TestOptionalOperationsPack(TransactionCase):
    def test_only_safe_prerelease_modules_are_installed(self):
        expected = {
            "purchase_order_type",
            "purchase_tier_validation",
            "sale_delivery_state",
            "sale_exception",
            "stock_inventory",
            "stock_no_negative",
            "stock_picking_tier_validation",
            "stock_request",
        }
        installed = set(
            self.env["ir.module.module"]
            .sudo()
            .search([("name", "in", sorted(expected)), ("state", "=", "installed")])
            .mapped("name")
        )

        self.assertEqual(installed, expected)

    def test_native_valuation_is_guarded_and_uncertified_dependencies_are_held(self):
        held = {
            "base_revision",
            "mrp_account",
            "purchase_reception_status",
            "purchase_request",
            "purchase_request_tier_validation",
            "sale_order_revision",
            "sale_order_type",
            "stock_request_purchase",
        }
        bridges = {"purchase_stock", "sale_stock", "stock_account"}
        modules = self.env["ir.module.module"].sudo().search(
            [("name", "in", sorted(held | bridges))]
        )

        self.assertEqual(set(modules.mapped("name")), held | bridges)
        held_modules = modules.filtered(lambda module: module.name in held)
        bridge_modules = modules.filtered(lambda module: module.name in bridges)
        self.assertFalse(any(module.state == "installed" for module in held_modules))
        self.assertTrue(all(module.state == "installed" for module in bridge_modules))
        self.assertFalse(any(bridge_modules.mapped("auto_install")))
        guard = self.env["ir.module.module"].sudo().search(
            [("name", "=", "a1_suite_stock_account_lockdown")], limit=1
        )
        self.assertEqual(guard.state, "installed")
        self.assertIn("product.value", self.env.registry)
        self.assertFalse(self.env["product.value"].sudo().search_count([]))
