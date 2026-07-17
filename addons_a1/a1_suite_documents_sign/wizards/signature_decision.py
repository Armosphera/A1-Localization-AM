from odoo import fields, models
from odoo.exceptions import ValidationError


class A1DocumentSignatureDecisionWizard(models.TransientModel):
    _name = "a1.document.signature.decision.wizard"
    _description = "A1 Document Sign-Off Decision"

    request_id = fields.Many2one(
        "a1.document.signature.request",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    decision = fields.Selection(
        [("sign", "Sign"), ("decline", "Decline")],
        required=True,
        readonly=True,
    )
    typed_name = fields.Char()
    consent = fields.Boolean(
        help="I acknowledge that I reviewed the exact document version shown in this request."
    )
    decline_reason = fields.Text()

    def action_confirm(self):
        self.ensure_one()
        if self.decision == "sign":
            self.request_id._apply_signature(self.typed_name, self.consent)
        elif self.decision == "decline":
            self.request_id._apply_decline(self.decline_reason)
        else:
            raise ValidationError(self.env._("A valid sign-off decision is required."))
        return {"type": "ir.actions.act_window_close"}
