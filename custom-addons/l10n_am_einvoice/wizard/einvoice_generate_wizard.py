# Part of l10n_am_einvoice. See LICENSE for copyright/license details.
#
# E-invoice generation wizard.
#
# Operator picks a posted customer invoice; the wizard creates a
# ``l10n_am.einvoice.document`` in ``draft`` state, then triggers
# ``action_generate`` to render the UBL 2.1 XML locally. The XML never
# leaves the Odoo database through this module: no PKI signing, provider
# upload, or SRC submission adapter is implemented here.

from odoo import _, fields, models
from odoo.exceptions import UserError


class ArmeniaEInvoiceGenerateWizard(models.TransientModel):
    _name = "l10n_am.einvoice.generate.wizard"
    _description = "Armenia E-Invoice Generate Wizard"

    move_id = fields.Many2one(
        "account.move", required=True,
        domain="[('move_type', '=', 'out_invoice'), ('state', '=', 'posted')]",
    )
    name = fields.Char(default="E-invoice")

    def action_run(self):
        self.ensure_one()
        document = self.env["l10n_am.einvoice.document"].create({
            "name": self.name,
            "move_id": self.move_id.id,
            "partner_id": self.move_id.partner_id.id,
        })
        document.action_generate()
        return {
            "type": "ir.actions.act_window",
            "name": _("E-Invoice Document"),
            "res_model": "l10n_am.einvoice.document",
            "res_id": document.id,
            "view_mode": "form",
            "target": "current",
        }
