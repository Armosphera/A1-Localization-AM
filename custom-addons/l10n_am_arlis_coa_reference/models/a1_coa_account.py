"""Reference ARLIS chart accounts (curated from N 39-\u0546)."""

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class A1CoaAccount(models.Model):
    _name = "a1.coa.account"
    _description = "ARLIS N 39-\u0546 reference account (curated)"
    _order = "account_code, id"

    version_id = fields.Many2one(
        "a1.coa.version",
        required=True,
        ondelete="cascade",
        index=True,
    )
    class_code = fields.Char(required=True, index=True, size=1)
    account_code = fields.Char(required=True, index=True, size=4)
    account_name_hy = fields.Char(string="Name (Armenian)")
    account_name_ru = fields.Char(string="Name (Russian)")
    account_name_en = fields.Char(string="Name (English)")
    parent_code = fields.Char(index=True, size=4)
    level = fields.Integer(default=4)
    normal_balance = fields.Selection(
        [
            ("debit", "Debit (active)"),
            ("credit", "Credit (passive)"),
            ("active_passive", "Active-passive"),
        ],
        required=True,
    )
    account_type = fields.Selection(
        [
            ("fixed_asset", "Fixed asset"),
            ("intangible_asset", "Intangible asset"),
            ("current_asset", "Current asset"),
            ("liability", "Liability"),
            ("equity", "Equity"),
            ("income", "Income"),
            ("expense", "Expense"),
            ("administrative", "Administrative"),
            ("off_balance", "Off-balance"),
        ],
        required=True,
    )
    statement_section = fields.Selection(
        [
            ("non_current_assets", "Non-current assets"),
            ("current_assets", "Current assets"),
            ("equity", "Equity"),
            ("non_current_liabilities", "Non-current liabilities"),
            ("current_liabilities", "Current liabilities"),
            ("income", "Income"),
            ("expenses", "Expenses"),
            ("off_balance", "Off-balance"),
        ],
        required=True,
    )

    _account_code_unique_per_version = models.Constraint(
        "UNIQUE(version_id, account_code)",
        "Account code must be unique within a chart version.",
    )

    @api.constrains("class_code")
    def _check_class_code(self):
        for account in self:
            if account.class_code not in {str(i) for i in range(1, 10)}:
                raise ValidationError(
                    _("Invalid class_code %(code)s; must be 1..9.")
                    % {"code": account.class_code}
                )

    @api.constrains("account_code")
    def _check_account_code(self):
        for account in self:
            code = account.account_code or ""
            if not code.isdigit() or not (3 <= len(code) <= 4):
                raise ValidationError(
                    _(
                        "account_code %(code)s must be 3-4 digits per \u00a711 of N 39-\u0546."
                    )
                    % {"code": code}
                )

    @api.constrains("account_code", "class_code", "level", "parent_code")
    def _check_hierarchy(self):
        for account in self:
            code = account.account_code or ""
            if not code:
                continue
            if not code.startswith(account.class_code or ""):
                raise ValidationError(
                    _(
                        "Account %(code)s class_code (%(cls)s) does not match "
                        "the first digit of account_code."
                    )
                    % {
                        "code": code,
                        "cls": account.class_code,
                    }
                )
            # level 4 -> 4-digit code; level 3 -> 3-digit code; etc.
            if account.level == 4 and len(code) != 4:
                raise ValidationError(
                    _(
                        "Account %(code)s has level=4 but account_code has "
                        "%(n)d digits; expected 4."
                    )
                    % {"code": code, "n": len(code)}
                )
            if account.level == 3 and len(code) != 3:
                raise ValidationError(
                    _(
                        "Account %(code)s has level=3 but account_code has "
                        "%(n)d digits; expected 3."
                    )
                    % {"code": code, "n": len(code)}
                )