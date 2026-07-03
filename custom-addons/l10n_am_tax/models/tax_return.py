# Part of l10n_am_tax. See LICENSE for copyright/license details.
#
# Tax return models for Armenian VAT, profit tax, and employee
# withholding declarations.
#
# Design notes
# -------------
#
# All return types share a single ``l10n_am_tax.return`` abstract record
# with a ``type`` selection field (``vat`` / ``profit`` /
# ``employee_income``). Period bounds are required; the return is
# computed from ``account.move.line`` rows filtered by date and by
# account.tag references registered on Armenian tax accounts.
#
# DRAFT marker
# ------------
#
# **This module is DRAFT.** Tax rates, account tag references, and PDF
# layouts reflect an approximation of the Armenian Tax Code as of 2026.
# CPA review and SRC schema verification are required before any of these
# declarations are submitted to the SRC. The PDFs render a
# "DRAFT — NOT FOR FILING" watermark on every page. Reviewed means
# accountant/operator review only; it does not certify or file the return.
#
# The module never contacts SRC. There is no submitter; no API calls.
# Audit-only.

import logging
from datetime import date

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)


RETURN_TYPE_SELECTION = [
    ("vat", "VAT return (monthly / quarterly)"),
    ("profit", "Profit tax return (annual)"),
    ("employee_income", "Employee income tax withholding declaration"),
]

RETURN_STATE_SELECTION = [
    ("draft", "Draft"),
    ("computed", "Computed"),
    ("reviewed", "Reviewed"),
]


class ArmeniaTaxReturn(models.Model):
    _name = "l10n_am.tax.return"
    _description = "Armenia Tax Return"
    _order = "period_end desc, type, id desc"

    name = fields.Char(required=True, default="Armenia tax return")
    type = fields.Selection(RETURN_TYPE_SELECTION, required=True, index=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    currency_id = fields.Many2one(
        "res.currency", required=True,
        default=lambda self: self.env.company.currency_id,
    )
    period_start = fields.Date(required=True)
    period_end = fields.Date(required=True)
    state = fields.Selection(
        RETURN_STATE_SELECTION, default="draft", required=True, index=True,
    )
    # Aggregated totals
    taxable_base = fields.Monetary(
        currency_field="currency_id", compute="_compute_totals",
        store=True, readonly=True,
    )
    output_tax = fields.Monetary(
        currency_field="currency_id", compute="_compute_totals",
        store=True, readonly=True,
    )
    input_tax = fields.Monetary(
        currency_field="currency_id", compute="_compute_totals",
        store=True, readonly=True,
    )
    net_tax_payable = fields.Monetary(
        currency_field="currency_id", compute="_compute_totals",
        store=True, readonly=True,
    )
    # Profit-tax specifics
    gross_revenue = fields.Monetary(
        currency_field="currency_id", compute="_compute_totals",
        store=True, readonly=True,
    )
    deductible_expenses = fields.Monetary(
        currency_field="currency_id", compute="_compute_totals",
        store=True, readonly=True,
    )
    taxable_profit = fields.Monetary(
        currency_field="currency_id", compute="_compute_totals",
        store=True, readonly=True,
    )
    profit_tax_due = fields.Monetary(
        currency_field="currency_id", compute="_compute_totals",
        store=True, readonly=True,
    )
    # Employee-income specifics
    employee_count = fields.Integer(
        compute="_compute_totals", store=True, readonly=True,
    )
    gross_wages = fields.Monetary(
        currency_field="currency_id", compute="_compute_totals",
        store=True, readonly=True,
    )
    withheld_tax = fields.Monetary(
        currency_field="currency_id", compute="_compute_totals",
        store=True, readonly=True,
    )

    line_ids = fields.One2many("l10n_am.tax.return.line", "return_id")
    notes = fields.Text()
    computed_at = fields.Datetime(readonly=True)
    certification_status = fields.Selection(
        [
            ("development_draft", "Development draft"),
            ("cpa_review_required", "CPA review required"),
            ("certified", "Certified"),
        ],
        default="development_draft",
        required=True,
        readonly=True,
    )
    src_submission_blocked = fields.Boolean(
        default=True,
        readonly=True,
        help="This module has no SRC submission adapter. Filing stays blocked inside Odoo.",
    )
    filing_submission_attempted = fields.Boolean(default=False, readonly=True)

    @api.depends("line_ids")
    def _compute_totals(self):
        for record in self:
            lines = record.line_ids
            if record.type == "vat":
                record.taxable_base = sum(lines.mapped("taxable_base"))
                record.output_tax = sum(lines.mapped("output_tax"))
                record.input_tax = sum(lines.mapped("input_tax"))
                record.net_tax_payable = record.output_tax - record.input_tax
            elif record.type == "profit":
                record.gross_revenue = sum(lines.mapped("revenue"))
                record.deductible_expenses = sum(lines.mapped("expense"))
                record.taxable_profit = record.gross_revenue - record.deductible_expenses
                record.profit_tax_due = sum(lines.mapped("tax_due"))
            elif record.type == "employee_income":
                record.employee_count = len(lines.mapped("employee_id"))
                record.gross_wages = sum(lines.mapped("wages"))
                record.withheld_tax = sum(lines.mapped("tax_due"))

    def action_recompute(self):
        for record in self:
            self.env["l10n_tax.computation"].compute(record)
            record.write({"state": "computed", "computed_at": fields.Datetime.now()})
        return True

    def action_mark_reviewed(self):
        for record in self:
            if record.state != "computed":
                raise UserError(_(
                    "Only computed returns can be marked as reviewed."
                ))
            record.state = "reviewed"
        return True

    def action_mark_filed(self):
        raise UserError(_(
            "Filing is intentionally disabled in Odoo for Armenia tax returns. "
            "Export/review only: obtain CPA/legal approval and use the official SRC process outside this module."
        ))

    def action_reset_to_draft(self):
        for record in self:
            record.write({"state": "draft", "computed_at": False})
            record.line_ids.unlink()
        return True


class ArmeniaTaxReturnLine(models.Model):
    _name = "l10n_am.tax.return.line"
    _description = "Armenia Tax Return Line"
    _order = "sequence, id"

    return_id = fields.Many2one(
        "l10n_am.tax.return", required=True, ondelete="cascade", index=True,
    )
    currency_id = fields.Many2one(
        "res.currency", related="return_id.currency_id", store=True,
    )
    sequence = fields.Integer(default=10)
    label = fields.Char(required=True)
    code = fields.Char(help="SRC line code or label, e.g., 'A.1', 'B.4', 'FORM-001'.")
    # VAT
    taxable_base = fields.Monetary(currency_field="currency_id", default=0.0)
    output_tax = fields.Monetary(currency_field="currency_id", default=0.0)
    input_tax = fields.Monetary(currency_field="currency_id", default=0.0)
    # Profit
    revenue = fields.Monetary(currency_field="currency_id", default=0.0)
    expense = fields.Monetary(currency_field="currency_id", default=0.0)
    tax_due = fields.Monetary(currency_field="currency_id", default=0.0)
    # Employee-income
    employee_id = fields.Char(
        help="Employee reference (res.partner if hr_payroll is not installed; "
             "otherwise hr.employee ID).",
    )
    wages = fields.Monetary(currency_field="currency_id", default=0.0)
    notes = fields.Char()
