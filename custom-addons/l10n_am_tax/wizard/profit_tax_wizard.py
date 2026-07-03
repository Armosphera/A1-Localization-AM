# Part of l10n_am_tax. See LICENSE for copyright/license details.

from odoo import _, fields, models
from odoo.exceptions import UserError


class ArmeniaProfitTaxWizard(models.TransientModel):
    _name = "l10n_am_tax.profit.wizard"
    _description = "Armenia Profit Tax Return Period Wizard"

    period_start = fields.Date(required=True)
    period_end = fields.Date(required=True)
    name = fields.Char(default="Profit tax return")

    def action_run(self):
        self.ensure_one()
        if self.period_start > self.period_end:
            raise UserError(_("Period start must be on or before period end."))
        return_obj = self.env["l10n_am.tax.return"].create({
            "name": self.name,
            "type": "profit",
            "period_start": self.period_start,
            "period_end": self.period_end,
            "state": "draft",
        })
        self.env["l10n_tax.computation"].compute(return_obj)
        return_obj.write({"state": "computed", "computed_at": fields.Datetime.now()})
        return {
            "type": "ir.actions.act_window",
            "name": _("Profit Tax Return"),
            "res_model": "l10n_am.tax.return",
            "res_id": return_obj.id,
            "view_mode": "form",
            "target": "current",
        }
