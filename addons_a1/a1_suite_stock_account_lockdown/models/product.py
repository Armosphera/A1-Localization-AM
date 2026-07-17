from odoo import api, models

from odoo.addons.a1_suite_accounting_lockdown.models.mixins import (
    block_accounting_operation,
)


def _contains_nonzero(values, field_name):
    value = values.get(field_name)
    return field_name in values and value not in (False, None, 0, 0.0, "0", "0.0")


class ProductTemplate(models.Model):
    _inherit = "product.template"

    @api.model_create_multi
    def create(self, vals_list):
        if any(
            _contains_nonzero(values, "standard_price")
            or values.get("lot_valuated") is True
            for values in vals_list
        ):
            return block_accounting_operation(
                self, "valuation", attempt_size=len(vals_list)
            )
        return super().create(vals_list)

    def write(self, vals):
        if _contains_nonzero(vals, "standard_price") or vals.get("lot_valuated") is True:
            return block_accounting_operation(self, "valuation")
        return super().write(vals)


class ProductProduct(models.Model):
    _inherit = "product.product"

    @api.model_create_multi
    def create(self, vals_list):
        if any(_contains_nonzero(values, "standard_price") for values in vals_list):
            return block_accounting_operation(
                self, "valuation", attempt_size=len(vals_list)
            )
        return super().create(vals_list)

    def write(self, vals):
        if _contains_nonzero(vals, "standard_price"):
            return block_accounting_operation(self, "valuation")
        return super().write(vals)

    def _change_standard_price(self, old_price):
        return None

    def _update_standard_price(self, extra_value=None, extra_quantity=None):
        return None

    def _compute_value(self):
        for product in self:
            product.company_currency_id = product.env.company.currency_id
            product.total_value = 0.0
            product.avg_cost = 0.0


class ProductCategory(models.Model):
    _inherit = "product.category"

    def write(self, vals):
        if {"property_cost_method", "property_valuation"}.intersection(vals):
            return block_accounting_operation(self, "valuation")
        return super().write(vals)
