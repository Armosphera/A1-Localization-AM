import logging

from odoo import api, models

from .constants import PROTECTED_ACL_MODEL_NAMES


_logger = logging.getLogger(__name__)
MUTATION_PERMISSION_FIELDS = ("perm_create", "perm_write", "perm_unlink")


class IrModelAccess(models.Model):
    _inherit = "ir.model.access"

    @api.model
    def _a1_sanitize_access_values(self, values, model_name):
        values = dict(values)
        if model_name in PROTECTED_ACL_MODEL_NAMES:
            if any(values.get(field) for field in MUTATION_PERMISSION_FIELDS):
                _logger.warning(
                    "A1 accounting lockdown stripped mutation permissions from ACL for %s",
                    model_name,
                )
            values.update({field: False for field in MUTATION_PERMISSION_FIELDS})
        return values

    @api.model_create_multi
    def create(self, vals_list):
        model_names = {
            model.id: model.model
            for model in self.env["ir.model"].sudo().browse(
                [values.get("model_id") for values in vals_list if values.get("model_id")]
            )
        }
        sanitized = [
            self._a1_sanitize_access_values(
                values, model_names.get(values.get("model_id"))
            )
            for values in vals_list
        ]
        return super().create(sanitized)

    def write(self, values):
        for access in self:
            target_model = self.env["ir.model"].sudo().browse(
                values.get("model_id") or access.model_id.id
            )
            sanitized = self._a1_sanitize_access_values(values, target_model.model)
            super(IrModelAccess, access).write(sanitized)
        return True

    @api.model
    def _a1_apply_accounting_lockdown(self):
        protected_models = self.env["ir.model"].sudo().search(
            [("model", "in", list(PROTECTED_ACL_MODEL_NAMES))]
        )
        self.sudo().search([("model_id", "in", protected_models.ids)]).write(
            {
                "perm_create": False,
                "perm_write": False,
                "perm_unlink": False,
            }
        )
        return True


class IrModuleModule(models.Model):
    _inherit = "ir.module.module"

    def _register_hook(self):
        if hasattr(self.env.registry, "_auto_install_template"):
            del self.env.registry._auto_install_template
            _logger.info(
                "A1 external-finance mode suppressed Odoo chart-template provisioning"
            )
        return super()._register_hook()
