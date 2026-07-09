"""Versioned snapshots of an ARLIS source chart."""

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class A1CoaVersion(models.Model):
    _name = "a1.coa.version"
    _description = "ARLIS chart version"
    _order = "valid_from desc, id desc"

    source_id = fields.Many2one(
        "a1.coa.source",
        required=True,
        ondelete="restrict",
        index=True,
    )
    version_code = fields.Char(required=True, index=True)
    valid_from = fields.Date(required=True)
    valid_to = fields.Date()
    is_active = fields.Boolean(default=True)
    applicability = fields.Selection(
        [
            ("reference", "Reference (exemplary, not authoritative)"),
            ("draft", "Draft"),
            ("approved", "CPA-approved"),
        ],
        default="reference",
        required=True,
    )
    account_ids = fields.One2many(
        "a1.coa.account", "version_id", string="Accounts"
    )
    account_count = fields.Integer(
        compute="_compute_account_count", store=True
    )

    _version_code_unique = models.Constraint(
        "UNIQUE(source_id, version_code)",
        "Version code must be unique per source.",
    )

    @api.depends("account_ids")
    def _compute_account_count(self):
        for version in self:
            version.account_count = len(version.account_ids)

    @api.constrains("valid_from", "valid_to")
    def _check_validity(self):
        for version in self:
            if (
                version.valid_from
                and version.valid_to
                and version.valid_to < version.valid_from
            ):
                raise ValidationError(
                    _(
                        "Version %(code)s: valid_to (%(to)s) cannot be "
                        "before valid_from (%(from_)s)."
                    )
                    % {
                        "code": version.version_code,
                        "to": version.valid_to,
                        "from_": version.valid_from,
                    }
                )