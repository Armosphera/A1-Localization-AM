from odoo import _, fields, models
from odoo.exceptions import UserError

from ..models.external_finance import SOURCE_INTAKE_OWNER_APPROVAL_PHRASE


class ArmeniaSourceIntakeApprovalWizard(models.TransientModel):
    _name = "l10n_am.external.source.intake.approval.wizard"
    _description = "Armenia External Source Intake Approval Wizard"

    intake_id = fields.Many2one(
        "l10n_am.external.source.intake",
        required=True,
    )
    reviewer_name = fields.Char(required=True)
    approval_phrase = fields.Char(required=True)
    safety_acknowledged = fields.Boolean()
    decision_notes = fields.Text()
    approval_phrase_required = fields.Char(
        default=SOURCE_INTAKE_OWNER_APPROVAL_PHRASE,
        readonly=True,
    )
    safety_message = fields.Text(
        default=lambda self: _(
            "Approves source-profile creation only. This does not import source rows, "
            "prepare account mappings, confirm batches, publish reports, post journals, "
            "or enable Odoo journal posting."
        ),
        readonly=True,
    )

    def action_approve_source_intake(self):
        self.ensure_one()
        if (self.approval_phrase or "").strip() != SOURCE_INTAKE_OWNER_APPROVAL_PHRASE:
            raise UserError(_("Approval phrase does not match the required phrase."))
        if not self.safety_acknowledged:
            raise UserError(_("Confirm the safety acknowledgement before approving the source intake."))
        reviewer_name = (self.reviewer_name or "").strip()
        if not reviewer_name:
            raise UserError(_("Reviewer name is required for source intake approval."))
        self.intake_id._approve_from_wizard(
            reviewer_name=reviewer_name,
            decision_notes=self.decision_notes,
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("External Source Intake"),
            "res_model": "l10n_am.external.source.intake",
            "res_id": self.intake_id.id,
            "view_mode": "form",
            "target": "current",
        }
