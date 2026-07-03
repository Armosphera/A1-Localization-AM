from collections import Counter

from odoo import _, api, fields, models


ACCOUNT_TYPE_SELECTION = [
    ("asset_receivable", "Receivable"),
    ("asset_cash", "Bank and Cash"),
    ("asset_current", "Current Assets"),
    ("asset_non_current", "Non-current Assets"),
    ("asset_prepayments", "Prepayments"),
    ("asset_fixed", "Fixed Assets"),
    ("liability_payable", "Payable"),
    ("liability_credit_card", "Credit Card"),
    ("liability_current", "Current Liabilities"),
    ("liability_non_current", "Non-current Liabilities"),
    ("equity", "Equity"),
    ("equity_unaffected", "Current Year Earnings"),
    ("income", "Income"),
    ("income_other", "Other Income"),
    ("expense", "Expenses"),
    ("expense_depreciation", "Depreciation"),
    ("expense_direct_cost", "Cost of Revenue"),
    ("off_balance", "Off-Balance Sheet"),
]

ALLOWED_ACCOUNT_TYPES = {account_type for account_type, _label in ACCOUNT_TYPE_SELECTION}

REQUIRED_FAMILIES = {
    "receivable": ("asset_receivable",),
    "payable": ("liability_payable",),
    "income": ("income", "income_other"),
    "expense": ("expense", "expense_depreciation", "expense_direct_cost"),
    "equity": ("equity", "equity_unaffected"),
}


def _as_bool(value):
    if isinstance(value, bool):
        return value
    normalized = str(value or "").strip().casefold()
    return normalized in {"1", "true", "yes", "y", "да", "այո"}


class ArmeniaChartSource(models.Model):
    _name = "l10n_am.chart.source"
    _description = "Armenia Chart of Accounts Source Candidate"
    _order = "create_date desc, id desc"

    name = fields.Char(required=True)
    source_kind = fields.Selection(
        [
            ("unknown", "Unknown"),
            ("accountant_approved", "Accountant approved"),
            ("development_draft", "Development draft"),
        ],
        required=True,
        default="unknown",
    )
    approval_reference = fields.Char()
    source_file_name = fields.Char()
    source_checksum = fields.Char(index=True)
    chart_template_code = fields.Char(required=True, default="am")
    code_digits = fields.Integer(readonly=True)
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("validated", "Validated"),
            ("invalid", "Invalid"),
        ],
        required=True,
        default="draft",
    )
    row_count = fields.Integer(readonly=True)
    valid_line_count = fields.Integer(readonly=True)
    invalid_line_count = fields.Integer(readonly=True)
    warning_line_count = fields.Integer(readonly=True)
    duplicate_code_count = fields.Integer(readonly=True)
    missing_required_count = fields.Integer(readonly=True)
    unsupported_type_count = fields.Integer(readonly=True)
    has_receivable = fields.Boolean(readonly=True)
    has_payable = fields.Boolean(readonly=True)
    has_income = fields.Boolean(readonly=True)
    has_expense = fields.Boolean(readonly=True)
    has_equity = fields.Boolean(readonly=True)
    validation_message = fields.Text(readonly=True)
    line_ids = fields.One2many("l10n_am.chart.source.line", "source_id")

    def action_validate(self):
        for source in self:
            code_counts = Counter(line.code for line in source.line_ids if line.code)
            code_lengths = Counter(len(line.code) for line in source.line_ids if line.code and line.code.isdigit())
            code_digits = code_lengths.most_common(1)[0][0] if code_lengths else 0

            valid_count = invalid_count = warning_count = duplicate_count = unsupported_count = 0
            seen_required = {family: False for family in REQUIRED_FAMILIES}

            for line in source.line_ids:
                messages = []
                status = "valid"

                if not line.template_xml_id:
                    messages.append(_("Missing Odoo template id."))
                    status = "invalid"
                if not line.code:
                    messages.append(_("Missing account code."))
                    status = "invalid"
                elif not line.code.isdigit():
                    messages.append(_("Account code must be numeric."))
                    status = "invalid"
                elif code_digits and len(line.code) != code_digits:
                    messages.append(_("Account code length differs from the dominant chart length."))
                    if status == "valid":
                        status = "warning"

                if line.code and code_counts[line.code] > 1:
                    messages.append(_("Duplicate account code."))
                    status = "invalid"
                    duplicate_count += 1

                if not line.name:
                    messages.append(_("Missing English/account name."))
                    status = "invalid"

                if line.account_type not in ALLOWED_ACCOUNT_TYPES:
                    messages.append(_("Unsupported account type."))
                    status = "invalid"
                    unsupported_count += 1

                if line.account_type in ("asset_receivable", "liability_payable") and not line.reconcile:
                    messages.append(_("Receivable and payable accounts must be reconcilable."))
                    status = "invalid"

                for family, account_types in REQUIRED_FAMILIES.items():
                    if line.account_type in account_types:
                        seen_required[family] = True

                line.write({
                    "validation_status": status,
                    "validation_message": " ".join(messages),
                })

                if status == "valid":
                    valid_count += 1
                elif status == "warning":
                    warning_count += 1
                else:
                    invalid_count += 1

            missing_families = [family for family, seen in seen_required.items() if not seen]
            missing_required_count = len(missing_families)
            if missing_families:
                message = _(
                    "Chart source is missing required account families: %(families)s.",
                    families=", ".join(missing_families),
                )
            elif invalid_count:
                message = _("Chart source has invalid rows. Review line messages before using it as an Odoo template.")
            else:
                message = _("Chart source validates as an Odoo-format Armenia chart candidate.")

            source.write({
                "code_digits": code_digits,
                "state": "validated" if not invalid_count and not missing_required_count else "invalid",
                "row_count": len(source.line_ids),
                "valid_line_count": valid_count,
                "invalid_line_count": invalid_count,
                "warning_line_count": warning_count,
                "duplicate_code_count": duplicate_count,
                "missing_required_count": missing_required_count,
                "unsupported_type_count": unsupported_count,
                "has_receivable": seen_required["receivable"],
                "has_payable": seen_required["payable"],
                "has_income": seen_required["income"],
                "has_expense": seen_required["expense"],
                "has_equity": seen_required["equity"],
                "validation_message": message,
            })
        return True

    def action_reset_to_draft(self):
        self.write({"state": "draft"})
        return True

    def action_open_lines(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Chart Source Lines"),
            "res_model": "l10n_am.chart.source.line",
            "view_mode": "list,form",
            "domain": [("source_id", "=", self.id)],
            "context": {"default_source_id": self.id},
            "target": "current",
        }


class ArmeniaChartSourceLine(models.Model):
    _name = "l10n_am.chart.source.line"
    _description = "Armenia Chart of Accounts Source Candidate Line"
    _order = "source_id, sequence, code, id"

    source_id = fields.Many2one("l10n_am.chart.source", required=True, ondelete="cascade")
    sequence = fields.Integer()
    template_xml_id = fields.Char(required=True)
    code = fields.Char(required=True, index=True)
    name = fields.Char(required=True)
    name_hy = fields.Char()
    account_type = fields.Char(required=True)
    reconcile = fields.Boolean()
    non_trade = fields.Boolean()
    tag_ids_text = fields.Char()
    tax_ids_text = fields.Char()
    validation_status = fields.Selection(
        [
            ("valid", "Valid"),
            ("warning", "Warning"),
            ("invalid", "Invalid"),
        ],
        required=True,
        default="valid",
        readonly=True,
    )
    validation_message = fields.Text(readonly=True)
    raw_payload = fields.Json()

    @api.onchange("account_type")
    def _onchange_account_type(self):
        for line in self:
            if line.account_type in ("asset_receivable", "liability_payable"):
                line.reconcile = True
