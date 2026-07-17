from odoo import models


class TierDefinition(models.Model):
    _inherit = "tier.definition"

    def _get_tier_validation_model_names(self):
        return super()._get_tier_validation_model_names() + ["a1.approval.request"]

