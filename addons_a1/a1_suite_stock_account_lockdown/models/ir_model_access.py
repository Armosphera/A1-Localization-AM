from odoo import api, models


STOCK_VALUATION_MODEL_NAMES = frozenset({"product.value"})
MUTATION_PERMISSION_FIELDS = ("perm_create", "perm_write", "perm_unlink")


class IrModelAccess(models.Model):
    _inherit = "ir.model.access"

    @api.model
    def _a1_sanitize_access_values(self, values, model_name):
        values = super()._a1_sanitize_access_values(values, model_name)
        if model_name in STOCK_VALUATION_MODEL_NAMES:
            values.update({field: False for field in MUTATION_PERMISSION_FIELDS})
        return values

    @api.model
    def _a1_apply_accounting_lockdown(self):
        result = super()._a1_apply_accounting_lockdown()
        protected_models = self.env["ir.model"].sudo().search(
            [("model", "in", list(STOCK_VALUATION_MODEL_NAMES))]
        )
        self.sudo().search([("model_id", "in", protected_models.ids)]).write(
            {field: False for field in MUTATION_PERMISSION_FIELDS}
        )
        return result
