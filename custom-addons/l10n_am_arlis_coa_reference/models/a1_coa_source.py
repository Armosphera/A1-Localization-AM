"""ARLIS source metadata: act number, dates, document hash."""

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class A1CoaSource(models.Model):
    _name = "a1.coa.source"
    _description = "ARLIS chart-of-accounts source metadata"
    _order = "source_name, id"

    source_name = fields.Char(required=True, index=True)
    source_url = fields.Char()
    arlis_act_number = fields.Char(index=True)
    ministry = fields.Char()
    adopted_date = fields.Date()
    effective_date = fields.Date()
    status = fields.Selection(
        [
            ("in_force", "In force"),
            ("superseded", "Superseded"),
            ("draft", "Draft"),
        ],
        default="in_force",
        required=True,
    )
    document_hash = fields.Char(
        help="SHA-256 of the fetched ARLIS HTML, or 'unreachable-YYYY-MM-DD' if unreachable.",
    )
    notes = fields.Text()
    active = fields.Boolean(default=True)
    version_ids = fields.One2many(
        "a1.coa.version",
        "source_id",
        string="Versions",
    )
    version_count = fields.Integer(
        compute="_compute_version_count", store=True
    )

    _arlis_act_number_unique = models.Constraint(
        "UNIQUE(arlis_act_number)",
        "ARLIS act number must be unique across sources.",
    )

    @api.depends("version_ids")
    def _compute_version_count(self):
        for source in self:
            source.version_count = len(source.version_ids)

    @api.constrains("adopted_date", "effective_date")
    def _check_dates(self):
        for source in self:
            if (
                source.adopted_date
                and source.effective_date
                and source.effective_date < source.adopted_date
            ):
                raise ValidationError(
                    _(
                        "Source %(name)s: effective_date (%(eff)s) cannot be "
                        "before adopted_date (%(adopt)s)."
                    )
                    % {
                        "name": source.source_name,
                        "eff": source.effective_date,
                        "adopt": source.adopted_date,
                    }
                )