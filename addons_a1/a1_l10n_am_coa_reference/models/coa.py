from odoo import api, fields, models
from odoo.exceptions import UserError


class A1CoaSource(models.Model):
    _name = "a1.coa.source"
    _description = "A1 COA Source"
    _inherit = ["mail.thread"]

    source_name = fields.Char(required=True, tracking=True)
    source_url = fields.Char(required=True)
    arlis_act_number = fields.Char(index=True)
    ministry = fields.Char()
    adopted_date = fields.Date()
    effective_date = fields.Date()
    status = fields.Char(index=True)
    document_hash = fields.Char(index=True)
    notes = fields.Text()
    version_ids = fields.One2many("a1.coa.version", "source_id")


class A1CoaVersion(models.Model):
    _name = "a1.coa.version"
    _description = "A1 COA Version"
    _order = "valid_from desc, id desc"

    source_id = fields.Many2one("a1.coa.source", required=True, ondelete="restrict")
    version_code = fields.Char(required=True, index=True)
    valid_from = fields.Date(required=True)
    valid_to = fields.Date()
    is_active = fields.Boolean(default=False, index=True)
    applicability = fields.Text()
    account_ids = fields.One2many("a1.coa.account", "version_id")

    _version_code_unique = models.Constraint(
        "UNIQUE (version_code)",
        "COA version code must be unique.",
    )

    @api.constrains("is_active")
    def _check_only_one_active(self):
        for rec in self:
            if rec.is_active:
                domain = [("is_active", "=", True), ("id", "!=", rec.id)]
                if self.search_count(domain):
                    raise UserError(self.env._("Only one official COA version may be active at a time."))


class A1CoaAccount(models.Model):
    _name = "a1.coa.account"
    _description = "A1 COA Account Reference"
    _order = "account_code"

    version_id = fields.Many2one("a1.coa.version", required=True, ondelete="restrict")
    class_code = fields.Char(required=True, index=True)
    account_code = fields.Char(required=True, index=True)
    account_name_hy = fields.Char(required=True)
    account_name_ru = fields.Char()
    account_name_en = fields.Char()
    parent_code = fields.Char(index=True)
    level = fields.Integer(default=1)
    normal_balance = fields.Selection([
        ("debit", "Debit"),
        ("credit", "Credit"),
        ("both", "Both"),
        ("off_balance", "Off-balance"),
    ], default="both", required=True)
    account_type = fields.Char(index=True)
    statement_section = fields.Char(index=True)

    _version_account_unique = models.Constraint(
        "UNIQUE (version_id, account_code)",
        "Account code must be unique per COA version.",
    )


class A1CoaMapping(models.Model):
    _name = "a1.coa.mapping"
    _description = "A1 COA Mapping"
    _inherit = ["mail.thread"]

    source_system = fields.Selection([
        ("armsoft", "Armenian Software / Armsoft"),
        ("legacy_erp", "Legacy ERP/CRM"),
        ("odoo_reporting", "Odoo Reporting Ledger"),
        ("other", "Other"),
    ], required=True, index=True, tracking=True)
    source_account_code = fields.Char(required=True, index=True, tracking=True)
    a1_reporting_account_code = fields.Char(required=True, index=True, tracking=True)
    official_coa_account_code = fields.Many2one("a1.coa.account", required=True, ondelete="restrict")
    mapping_confidence = fields.Selection([
        ("manual_approved", "Manual approved"),
        ("high", "High"),
        ("medium", "Medium"),
        ("low", "Low"),
    ], default="manual_approved", required=True, tracking=True)
    active_from = fields.Date(required=True)
    active_to = fields.Date()
    approved_by = fields.Many2one("res.users", readonly=True)

    _mapping_unique = models.Constraint(
        "UNIQUE (source_system, source_account_code, active_from)",
        "Mapping already exists for this system, account and start date.",
    )

    def write(self, vals):
        sensitive = {"source_account_code", "a1_reporting_account_code", "official_coa_account_code"}
        if sensitive.intersection(vals) and not self.env.context.get("a1_mapping_approval"):
            raise UserError(self.env._("COA mappings cannot be overwritten without approval context."))
        return super().write(vals)
