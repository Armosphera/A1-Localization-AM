from odoo.tests import TransactionCase, tagged


@tagged(
    "post_install",
    "-at_install",
    "a1_install",
    "a1_suite_pack_sales_procurement_warehouse",
)
class TestSalesProcurementWarehousePack(TransactionCase):
    def test_stable_operations_modules_are_installed(self):
        expected = {"purchase_security", "stock_warehouse_calendar"}
        installed = set(
            self.env["ir.module.module"]
            .sudo()
            .search([("name", "in", sorted(expected)), ("state", "=", "installed")])
            .mapped("name")
        )

        self.assertEqual(installed, expected)
        self.assertIn("purchase.order", self.env.registry)
        self.assertIn("stock.warehouse", self.env.registry)

    def test_native_bridges_are_installed_only_behind_the_a1_guard(self):
        bridge_names = {"purchase_stock", "sale_stock", "stock_account"}
        bridges = self.env["ir.module.module"].sudo().search(
            [("name", "in", sorted(bridge_names))]
        )

        self.assertEqual(set(bridges.mapped("name")), bridge_names)
        self.assertFalse(any(bridges.mapped("auto_install")))
        self.assertTrue(all(module.state == "installed" for module in bridges))
        self.assertEqual(
            self.env["ir.module.module"].search(
                [("name", "=", "a1_suite_stock_account_lockdown")], limit=1
            ).state,
            "installed",
        )
        self.assertIn("product.value", self.env.registry)
        self.assertFalse(self.env["product.value"].sudo().search_count([]))

    def test_prerelease_modules_are_installed_only_by_optional_profile(self):
        safe_optional = {
            "purchase_order_type",
            "purchase_tier_validation",
            "sale_delivery_state",
            "sale_exception",
            "stock_inventory",
            "stock_no_negative",
            "stock_picking_tier_validation",
            "stock_request",
        }
        held = {"base_revision", "sale_order_revision"}
        optional = safe_optional | held
        modules = self.env["ir.module.module"].sudo().search(
            [("name", "in", sorted(optional))]
        )

        self.assertEqual(set(modules.mapped("name")), optional)
        installed = {
            module.name for module in modules if module.state == "installed"
        }
        optional_profile = self.env["ir.module.module"].sudo().search(
            [
                (
                    "name",
                    "=",
                    "a1_suite_pack_sales_procurement_warehouse_optional",
                )
            ],
            limit=1,
        )

        self.assertFalse(installed & held)
        if optional_profile.state == "installed":
            self.assertEqual(installed, safe_optional)
        else:
            self.assertFalse(installed)
