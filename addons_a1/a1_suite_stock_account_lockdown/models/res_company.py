from collections import defaultdict

from odoo import api, models

from odoo.addons.a1_suite_accounting_lockdown.models.mixins import (
    block_accounting_operation,
)


class ResCompany(models.Model):
    _inherit = "res.company"

    def write(self, vals):
        valuation_fields = {"inventory_period", "inventory_valuation", "cost_method"}
        if valuation_fields.intersection(vals):
            return block_accounting_operation(self, "valuation")
        return super().write(vals)

    def action_close_stock_valuation(self, at_date=None, auto_post=False):
        return block_accounting_operation(self, "valuation")

    def _action_close_stock_valuation(self, at_date=None):
        return block_accounting_operation(self, "valuation")

    @api.model
    def _cron_post_stock_valuation(self):
        return False

    def stock_value(self, accounts_by_product=None, at_date=None):
        self.ensure_one()
        return defaultdict(float)

    def stock_accounting_value(self, accounts_by_product=None, at_date=None):
        self.ensure_one()
        return defaultdict(float)
