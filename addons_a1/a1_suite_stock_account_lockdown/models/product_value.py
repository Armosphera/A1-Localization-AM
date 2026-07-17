from odoo import api, models

from odoo.addons.a1_suite_accounting_lockdown.models.mixins import (
    block_accounting_operation,
)


class ProductValue(models.Model):
    _inherit = "product.value"

    @api.model_create_multi
    def create(self, vals_list):
        return block_accounting_operation(
            self, "valuation", attempt_size=len(vals_list)
        )

    def write(self, vals):
        if not self:
            return super().write(vals)
        return block_accounting_operation(self, "valuation")

    def unlink(self):
        if not self:
            return super().unlink()
        return block_accounting_operation(self, "valuation")
