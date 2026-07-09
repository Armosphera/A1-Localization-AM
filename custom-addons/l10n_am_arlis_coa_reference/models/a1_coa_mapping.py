"""Source-system-to-reference mappings; CPA-approved (approved_by required)."""

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class A1CoaMapping(models.Model):
    _name = "a1.coa.mapping"
    _description = "Source-system \u2194 ARLIS N 39-\u0546 reference mapping"
    _order = "source_system, source_account_code, id"

    source_system = fields.Selection(
        [
            ("armsoft", "Armsoft / Armenian Software"),
            ("armenian_software", "Armenian Software (generic)"),
            ("legacy_erp", "Legacy ERP"),
            ("odoo", "Odoo / l10n_am"),
            ("manual", "Manual entry"),
        ],
        required=True,
        index=True,
    )
    source_account_code = fields.Char(required=True, index=True)
    a1_reporting_account_code = fields.Char(
        required=True,
        help="Code in the l10n_am chart (the A1 reporting chart).",
    )
    official_coa_account_code = fields.Char(
        required=True,
        help="Code in a1.coa.account (the ARLIS reference chart).",
    )
    official_coa_account_id = fields.Many2one(
        "a1.coa.account",
        string="ARLIS Account",
        compute="_compute_official_coa_account_id",
        store=True,
        index=True,
    )
    mapping_confidence = fields.Selection(
        [
            ("exact", "Exact"),
            ("manual_review", "Manual review"),
            ("inferred", "Inferred"),
            ("unknown", "Unknown"),
        ],
        default="manual_review",
        required=True,
    )
    active_from = fields.Date(required=True)
    active_to = fields.Date()
    approved_by = fields.Many2one(
        "res.users",
        required=False,
        string="Approved By",
        help="CPA or delegated accountant who signed off on this mapping.",
    )
    approved_date = fields.Datetime(default=fields.Datetime.now)
    notes = fields.Text()

    _mapping_source_unique = models.Constraint(
        "UNIQUE(source_system, source_account_code, official_coa_account_code, active_from)",
        "Duplicate mapping for the same source account / ARLIS account / active_from.",
    )

    @api.depends("official_coa_account_code")
    def _compute_official_coa_account_id(self):
        Account = self.env["a1.coa.account"]
        for mapping in self:
            if not mapping.official_coa_account_code:
                mapping.official_coa_account_id = False
                continue
            account = Account.search(
                [
                    ("account_code", "=", mapping.official_coa_account_code),
                ],
                limit=1,
            )
            mapping.official_coa_account_id = account.id if account else False

    @api.constrains("approved_by")
    def _check_approved_by(self):
        """No silent mapping overwrite \u2014 every record needs approved_by."""
        for mapping in self:
            if not mapping.approved_by:
                raise ValidationError(
                    _(
                        "a1.coa.mapping requires approved_by (CPA signoff) "
                        "before write. See docs/arlis-coa-extraction-spec.md \u00a74.4."
                    )
                )

    @api.constrains("active_from", "active_to")
    def _check_active_window(self):
        for mapping in self:
            if (
                mapping.active_from
                and mapping.active_to
                and mapping.active_to < mapping.active_from
            ):
                raise ValidationError(
                    _(
                        "Mapping active_to (%(to)s) cannot be before active_from (%(from_)s)."
                    )
                    % {
                        "to": mapping.active_to,
                        "from_": mapping.active_from,
                    }
                )