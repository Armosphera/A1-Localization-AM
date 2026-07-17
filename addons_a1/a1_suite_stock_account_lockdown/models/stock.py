from odoo import api, models

from odoo.addons.a1_suite_accounting_lockdown.models.mixins import (
    block_accounting_operation,
)


class StockLocation(models.Model):
    _inherit = "stock.location"

    def _compute_is_valued(self):
        for location in self:
            location.is_valued_internal = False
            location.is_valued_external = False

    def _should_be_valued(self):
        self.ensure_one()
        return False


class StockMove(models.Model):
    _inherit = "stock.move"

    def _compute_standard_price(self):
        self.standard_price = 0.0

    def _compute_is_in(self):
        self.is_in = False

    def _compute_is_out(self):
        self.is_out = False

    def _compute_is_dropship(self):
        self.is_dropship = False

    def _compute_is_valued(self):
        self.is_valued = False

    def _compute_remaining_value(self):
        self.remaining_value = 0.0

    def _inverse_value_manual(self):
        return block_accounting_operation(self, "valuation")

    def action_adjust_valuation(self):
        return block_accounting_operation(self, "valuation")

    def _set_value(self, correction_quantity=None):
        return None

    def _create_account_move(self):
        return self.env["account.move"]

    def _create_analytic_move(self):
        return None


class StockMoveLine(models.Model):
    _inherit = "stock.move.line"

    def _update_stock_move_value(self, old_qty_by_ml=None):
        return None


class StockQuant(models.Model):
    _inherit = "stock.quant"

    @api.depends("company_id", "location_id", "owner_id", "product_id", "quantity")
    def _compute_value(self):
        self.value = 0.0


class StockLot(models.Model):
    _inherit = "stock.lot"

    @api.depends(
        "product_id.lot_valuated",
        "product_id.product_tmpl_id.lot_valuated",
        "product_id.stock_move_ids.value",
        "standard_price",
    )
    def _compute_value(self):
        for lot in self:
            lot.company_currency_id = lot.env.company.currency_id
            lot.total_value = 0.0
            lot.avg_cost = 0.0

    def write(self, vals):
        value = vals.get("standard_price")
        if "standard_price" in vals and value not in (
            False,
            None,
            0,
            0.0,
            "0",
            "0.0",
        ):
            return block_accounting_operation(self, "valuation")
        return super().write(vals)

    def _update_standard_price(self):
        return None

    def _change_standard_price(self, old_price):
        return None
