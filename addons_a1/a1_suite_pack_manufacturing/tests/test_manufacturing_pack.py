from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged(
    "post_install",
    "-at_install",
    "a1_install",
    "a1_suite_pack_manufacturing",
)
class TestManufacturingPack(TransactionCase):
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

    def test_manufacturing_profile_is_installed_without_mrp_account(self):
        expected = {
            "maintenance",
            "mrp",
            "mrp_bom_tracking",
            "mrp_warehouse_calendar",
            "repair",
        }
        installed = set(
            self.env["ir.module.module"]
            .sudo()
            .search([("name", "in", sorted(expected)), ("state", "=", "installed")])
            .mapped("name")
        )

        self.assertEqual(installed, expected)
        self.assertIn("mrp.production", self.env.registry)
        self.assertIn("maintenance.request", self.env.registry)
        self.assertIn("repair.order", self.env.registry)
        mrp_account = self.env["ir.module.module"].sudo().search(
            [("name", "=", "mrp_account")], limit=1
        )
        self.assertNotEqual(mrp_account.state, "installed")
        self.assertFalse(mrp_account.auto_install)

    def test_bom_changes_are_audited_without_native_finance(self):
        finished = self.env["product.product"].create(
            {"name": "A1 guarded manufactured product", "is_storable": True}
        )
        component = self.env["product.product"].create(
            {"name": "A1 guarded component", "is_storable": True}
        )
        before = self._native_finance_counts()
        bom = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": finished.product_tmpl_id.id,
                "product_qty": 1.0,
                "bom_line_ids": [
                    Command.create(
                        {
                            "product_id": component.id,
                            "product_qty": 2.0,
                        }
                    )
                ],
            }
        )

        messages_before = bom.message_ids
        bom.bom_line_ids.write({"product_qty": 3.0})

        self.assertEqual(len(bom.message_ids - messages_before), 1)
        self.assertEqual(self._native_finance_counts(), before)

    def test_manufacturing_completion_moves_quantity_without_native_finance(self):
        finished = self.env["product.product"].create(
            {"name": "A1 completed manufactured product", "is_storable": True}
        )
        component = self.env["product.product"].create(
            {"name": "A1 consumed manufacturing component", "is_storable": True}
        )
        warehouse = self.env["stock.warehouse"].search(
            [("company_id", "=", self.env.company.id)], limit=1
        )
        supplier = self.env.ref("stock.stock_location_suppliers")
        receipt = self.env["stock.move"].create(
            {
                "product_id": component.id,
                "product_uom_qty": 2.0,
                "product_uom": component.uom_id.id,
                "location_id": supplier.id,
                "location_dest_id": warehouse.lot_stock_id.id,
            }
        )
        receipt._action_confirm()
        receipt.quantity = 2.0
        receipt.picked = True
        receipt._action_done()

        bom = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": finished.product_tmpl_id.id,
                "product_qty": 1.0,
                "bom_line_ids": [
                    Command.create(
                        {
                            "product_id": component.id,
                            "product_qty": 2.0,
                        }
                    )
                ],
            }
        )
        before = self._native_finance_counts()
        production = self.env["mrp.production"].create(
            {
                "product_id": finished.id,
                "product_qty": 1.0,
                "product_uom_id": finished.uom_id.id,
                "bom_id": bom.id,
                "picking_type_id": self.env["mrp.production"]._get_default_picking_type_id(
                    self.env.company.id
                ),
            }
        )
        production.action_confirm()
        production.action_assign()
        production.with_context(skip_redirection=True).button_mark_done()

        finished.invalidate_recordset()
        production.invalidate_recordset()
        self.assertEqual(production.state, "done")
        self.assertEqual(finished.qty_available, 1.0)
        self.assertFalse(any(production.move_raw_ids.mapped("is_valued")))
        self.assertFalse(any(production.move_finished_ids.mapped("is_valued")))
        self.assertEqual(self._native_finance_counts(), before)
