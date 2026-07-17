from odoo import fields, models
from odoo.exceptions import AccessError, UserError


class A1CashflowImportWizard(models.TransientModel):
    _name = "a1.cashflow.import.wizard"
    _description = "Import Cash-Flow Workbook"

    plan_id = fields.Many2one("a1.cashflow.plan", required=True)
    profile = fields.Selection(
        [("creditor", "Creditor calendar"), ("loan", "Loan schedule"), ("both", "Creditor and loan schedules")],
        required=True,
        default="both",
    )
    file_name = fields.Char(required=True)
    file_data = fields.Binary(required=True, attachment=False)
    creditor_sheet = fields.Char(help="Leave empty to use the certified sheet-name aliases.")
    loan_sheet = fields.Char(help="Leave empty to use the certified sheet-name aliases.")

    def action_import(self):
        self.ensure_one()
        if not self.env.user.has_group("a1_suite_dynamic_cashflow.group_a1_cashflow_evidence_owner"):
            raise AccessError(self.env._("Cash-flow evidence owner access is required."))
        if self.plan_id.state not in {"draft", "rejected"}:
            raise UserError(self.env._("Workbook evidence may be imported only into a draft or rejected plan."))
        batch = self.env["a1.cashflow.import.batch"].create(
            {
                "plan_id": self.plan_id.id,
                "profile": self.profile,
                "file_name": self.file_name,
                "file_data": self.file_data,
                "creditor_sheet": self.creditor_sheet,
                "loan_sheet": self.loan_sheet,
            }
        )
        batch.action_parse()
        return {
            "type": "ir.actions.act_window",
            "res_model": "a1.cashflow.import.batch",
            "res_id": batch.id,
            "view_mode": "form",
        }
