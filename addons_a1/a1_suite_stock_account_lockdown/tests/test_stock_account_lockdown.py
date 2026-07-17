from odoo import Command, SUPERUSER_ID, api
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged


@tagged(
    "post_install",
    "-at_install",
    "a1_install",
    "a1_suite_stock_account_lockdown",
)
class TestStockAccountLockdown(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin = cls.env.ref("base.user_admin")

    def _fresh_audit_count(self):
        with self.env.registry.cursor() as cursor:
            audit_env = api.Environment(cursor, SUPERUSER_ID, {})
            return audit_env["a1.lockdown.audit"].search_count([])

    def _native_row_counts(self):
        return {
            model_name: self.env[model_name].sudo().search_count([])
            for model_name in (
                "account.move",
                "account.move.line",
                "account.payment",
                "account.analytic.line",
                "product.value",
            )
        }

    def test_guarded_bridges_are_installed_but_not_auto_installable(self):
        modules = self.env["ir.module.module"].sudo().search(
            [("name", "in", ["purchase_stock", "sale_stock", "stock_account"])]
        )

        self.assertEqual(len(modules), 3)
        self.assertTrue(all(module.state == "installed" for module in modules))
        self.assertFalse(any(modules.mapped("auto_install")))

    def test_late_sale_override_cannot_bypass_account_move_unlink_guard(self):
        before = self.env["account.move"].sudo().search_count([])
        audit_before = self._fresh_audit_count()

        with self.assertRaises(AccessError):
            self.env["account.move"].with_user(self.admin).browse(-1).unlink()

        self.assertEqual(self.env["account.move"].sudo().search_count([]), before)
        self.assertEqual(self._fresh_audit_count(), audit_before + 1)
        with self.env.registry.cursor() as cursor:
            audit_env = api.Environment(cursor, SUPERUSER_ID, {})
            audit = audit_env["a1.lockdown.audit"].search(
                [], order="id desc", limit=1
            )
            self.assertEqual(
                (audit.model_name, audit.operation), ("account.move", "unlink")
            )

    def test_bootstrap_values_are_removed_and_receipt_is_immutable(self):
        self.assertFalse(self.env["product.value"].sudo().search_count([]))
        receipt = self.env["a1.stock.lockdown.receipt"].sudo().search([])

        self.assertEqual(len(receipt), 1)
        self.assertEqual(len(receipt.bootstrap_rows_sha256), 64)
        self.assertTrue(receipt.source_module_version)
        with self.assertRaises(AccessError):
            receipt.write({"bootstrap_row_count": 999})
        with self.assertRaises(AccessError):
            receipt.unlink()

    def test_product_value_and_manual_cost_attempts_are_blocked_and_audited(self):
        product = self.env["product.product"].create(
            {"name": "A1 no-native-valuation product", "is_storable": True}
        )
        attempts = (
            lambda: self.env["product.value"].with_user(self.admin).create(
                {"product_id": product.id, "value": 1.0}
            ),
            lambda: product.with_user(self.admin).write({"standard_price": 10.0}),
            lambda: self.env.company.with_user(self.admin).action_close_stock_valuation(),
        )

        for attempt in attempts:
            audit_before = self._fresh_audit_count()
            with self.assertRaises(AccessError):
                attempt()
            self.assertEqual(self._fresh_audit_count(), audit_before + 1)

        self.assertFalse(self.env["product.value"].sudo().search_count([]))
        self.assertEqual(product.standard_price, 0.0)

    def test_supplier_receipt_changes_quantity_without_native_finance(self):
        product = self.env["product.product"].create(
            {"name": "A1 guarded warehouse product", "is_storable": True}
        )
        warehouse = self.env["stock.warehouse"].search(
            [("company_id", "=", self.env.company.id)], limit=1
        )
        supplier = self.env.ref("stock.stock_location_suppliers")
        before = self._native_row_counts()

        move = self.env["stock.move"].create(
            {
                "product_id": product.id,
                "product_uom_qty": 6.0,
                "product_uom": product.uom_id.id,
                "location_id": supplier.id,
                "location_dest_id": warehouse.lot_stock_id.id,
            }
        )
        move._action_confirm()
        move.quantity = 6.0
        move.picked = True
        move._action_done()

        product.invalidate_recordset()
        move.invalidate_recordset()
        self.assertEqual(product.qty_available, 6.0)
        self.assertEqual(move.value, 0.0)
        self.assertFalse(move.account_move_id)
        self.assertFalse(move.is_valued)
        quants = self.env["stock.quant"].search(
            [("product_id", "=", product.id), ("quantity", "!=", 0)]
        )
        self.assertTrue(quants)
        self.assertFalse(any(quants.mapped("value")))
        self.assertEqual(self._native_row_counts(), before)

    def test_purchase_and_sale_confirmation_create_pickings_without_finance(self):
        product = self.env["product.product"].create(
            {"name": "A1 guarded order product", "is_storable": True}
        )
        vendor = self.env["res.partner"].create({"name": "A1 Test Vendor"})
        customer = self.env["res.partner"].create({"name": "A1 Test Customer"})
        before = self._native_row_counts()

        purchase = self.env["purchase.order"].create(
            {
                "partner_id": vendor.id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": product.id,
                            "product_qty": 4.0,
                            "price_unit": 12.0,
                        }
                    )
                ],
            }
        )
        purchase.button_confirm()

        sale = self.env["sale.order"].create(
            {
                "partner_id": customer.id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": product.id,
                            "product_uom_qty": 2.0,
                            "price_unit": 20.0,
                        }
                    )
                ],
            }
        )
        sale.action_confirm()

        self.assertTrue(purchase.picking_ids)
        self.assertTrue(sale.picking_ids)
        self.assertEqual(self._native_row_counts(), before)

    def test_valuation_cron_surfaces_and_acl_are_disabled(self):
        cron = self.env.ref("stock_account.ir_cron_post_stock_valuation")
        server_action = self.env.ref(
            "stock_account.stock_move_action_adjust_valuation"
        )
        hidden_views = (
            "stock_account.res_config_settings_view_form",
            "stock_account.stock_move_view_list",
            "stock_account.product_template_tree_view",
            "stock_account.view_location_form_inherit",
        )

        self.assertFalse(cron.active)
        self.assertFalse(server_action.binding_model_id)
        for xmlid in hidden_views:
            with self.subTest(view=xmlid):
                self.assertFalse(self.env.ref(xmlid).active)

        model = self.env["ir.model"].sudo().search(
            [("model", "=", "product.value")], limit=1
        )
        accesses = self.env["ir.model.access"].sudo().search(
            [("model_id", "=", model.id)]
        )
        self.assertTrue(accesses)
        self.assertFalse(any(accesses.mapped("perm_create")))
        self.assertFalse(any(accesses.mapped("perm_write")))
        self.assertFalse(any(accesses.mapped("perm_unlink")))
