"""Adds the per-company ``a1_accounting_mode`` field plus change tracking."""

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ResCompany(models.Model):
    _inherit = "res.company"

    A1_ACCOUNTING_MODE_SELECTION = [
        ("import_only", "Import-Only (recommended)"),
        ("dual", "Dual (CPA-approved override)"),
    ]

    a1_accounting_mode = fields.Selection(
        selection=A1_ACCOUNTING_MODE_SELECTION,
        default="import_only",
        required=True,
        help=(
            "When set to 'Import-Only' the runtime contract blocks any "
            "account.move or account.journal write whose caller is outside "
            "odoo.addons.l10n_am_external_finance. Flip to 'Dual' only with "
            "explicit CPA approval."
        ),
    )

    a1_accounting_mode_changed_by = fields.Many2one(
        "res.users",
        string="A1 Mode Changed By",
        readonly=True,
    )
    a1_accounting_mode_changed_date = fields.Datetime(
        string="A1 Mode Changed On",
        readonly=True,
    )

    a1_accounting_audit_ids = fields.One2many(
        "a1.accounting.audit.log",
        "company_id",
        string="A1 Accounting Audit (last 50)",
    )

    @api.model
    def _get_a1_accounting_mode(self, company):
        """Return the effective mode for a company (handles empty=False)."""
        if not company:
            return "import_only"
        return company.a1_accounting_mode or "import_only"

    def write(self, vals):
        if "a1_accounting_mode" in vals:
            mode = vals.get("a1_accounting_mode")
            if mode not in dict(self.A1_ACCOUNTING_MODE_SELECTION):
                raise ValidationError(
                    _("Invalid A1 accounting mode: %s") % mode
                )
            for company in self:
                if (
                    company.a1_accounting_mode
                    and company.a1_accounting_mode != mode
                ):
                    vals_inline = dict(vals)
                    vals_inline["a1_accounting_mode_changed_by"] = (
                        self.env.user.id
                    )
                    vals_inline["a1_accounting_mode_changed_date"] = fields.Datetime.now()
                    # Apply the audit fields only to the record being changed.
                    super(ResCompany, company).write(vals_inline)
                    # Persist the mode change for sibling records.
                    for sibling in self - company:
                        sibling_vals = dict(vals)
                        sibling_vals.pop(
                            "a1_accounting_mode_changed_by", None
                        )
                        sibling_vals.pop(
                            "a1_accounting_mode_changed_date", None
                        )
                        super(ResCompany, sibling).write(sibling_vals)
                    return True
        return super().write(vals)