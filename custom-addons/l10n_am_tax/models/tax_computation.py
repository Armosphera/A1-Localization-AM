# Part of l10n_am_tax. See LICENSE for copyright/license details.
#
# Tax computation logic.
#
# All rates and tag references in this file are DRAFT and must be
# verified by a CPA before any of these declarations are submitted.
# See README "DRAFT marker" note.

import logging
from datetime import date

from odoo import _, api, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


# DRAFT tax rates — to be confirmed by CPA
_DRAFT_RATES = {
    "vat": 0.20,
    "vat_reduced": 0.00,           # exports, EAEU trade
    "profit": 0.18,
    "employee_income_tax": 0.214,   # employee withholding (could be graduated)
}


class ArmeniaTaxComputation(models.AbstractModel):
    _name = "l10n_tax.computation"
    _description = "Armenia Tax Computation Logic"

    @api.model
    def compute(self, record):
        """Compute and persist the lines for a tax return record.

        Aggregates from account.move.line rows whose date falls in
        ``record.period_start..period_end``. Tag-based filtering is
        intentionally ABSENT in v0.1.1 — the operator is expected to
        review the auto-aggregated lines before marking the return
        reviewed. Future versions will bind line_ids to
        ``account.account.tag`` records (e.g., tag ``am_vat_output_20``).
        """
        record.line_ids.unlink()
        if record.type == "vat":
            self._compute_vat(record)
        elif record.type == "profit":
            self._compute_profit(record)
        elif record.type == "employee_income":
            self._compute_employee_income(record)
        else:
            raise UserError(_("Unknown return type: %s") % record.type)

    @api.model
    def _lines_in_period(self, record, account_ids=None):
        domain = [
            ("date", ">=", record.period_start),
            ("date", "<=", record.period_end),
            ("company_id", "=", record.company_id.id),
            ("parent_state", "=", "posted"),
        ]
        if account_ids:
            domain.append(("account_id", "in", account_ids))
        return self.env["account.move.line"].search(domain)

    @api.model
    def _compute_vat(self, record):
        # DRAFT: pre-tag-filter aggregation.
        lines = self._lines_in_period(record)
        # Group by account to look at AR/AP/VAT accounts.
        line_vals = []
        taxable_total = 0.0
        output_total = 0.0
        input_total = 0.0
        for account in lines.mapped("account_id"):
            account_lines = lines.filtered(lambda l, a=account: l.account_id == a)
            amount = sum(account_lines.mapped("balance"))
            # DRAFT very simple: accounts whose user_type implies AR/AP/VAT
            # get classified output/input. Refine in a future version.
            account_type = account.account_type if hasattr(account, "account_type") else ""
            if account_type in ("asset_receivable", "liability_payable"):
                # AR/AP balance changes drive VAT base via invoices.
                taxable_total += abs(amount)
                output_total += abs(amount) * _DRAFT_RATES["vat"]
        # Plus a single input-VAT line aggregated from typical input accounts.
        for account in record.company_id.account_tax_cash_basis_all if hasattr(record.company_id, 'account_tax_cash_basis_all') else []:
            pass
        # Simplified: include a single synthetic input-VAT placeholder line.
        # Real values require explicit account tax-tag wiring, which is the
        # Phase 5 follow-up work.
        line_vals.append((0, 0, {
            "sequence": 10,
            "label": _("Aggregated AR/AP sales base"),
            "code": "A.1",
            "taxable_base": taxable_total,
            "output_tax": output_total,
            "input_tax": 0.0,
            "notes": _("DRAFT — auto-aggregated from posted move lines."),
        }))
        line_vals.append((0, 0, {
            "sequence": 20,
            "label": _("Aggregated input VAT (DRAFT placeholder)"),
            "code": "B.4",
            "taxable_base": 0.0,
            "output_tax": 0.0,
            "input_tax": 0.0,
            "notes": _(
                "DRAFT — operator must wire this to the Armenian "
                "input-VAT account and tag (e.g., account.account.tag "
                "id ``am_vat_input_20``) before filing."
            ),
        }))
        if line_vals:
            record.write({"line_ids": line_vals})

    @api.model
    def _compute_profit(self, record):
        # DRAFT: simple revenue - expense aggregation on accounts.
        revenue_account_ids = self._account_ids_of_type("income")
        expense_account_ids = self._account_ids_of_type(
            "expense_direct_cost", "expense", "expense_depreciation"
        )
        all_ids = list(set(revenue_account_ids + expense_account_ids))
        lines = self._lines_in_period(record, all_ids)
        revenue_lines = lines.filtered(
            lambda l: l.account_id.id in revenue_account_ids
        )
        expense_lines = lines.filtered(
            lambda l: l.account_id.id in expense_account_ids
        )
        revenue_total = abs(sum(revenue_lines.mapped("credit")) - sum(revenue_lines.mapped("debit")))
        expense_total = abs(sum(expense_lines.mapped("debit")) - sum(expense_lines.mapped("credit")))
        taxable_profit = revenue_total - expense_total
        profit_tax_due = max(taxable_profit, 0.0) * _DRAFT_RATES["profit"]
        line_vals = [
            (0, 0, {
                "sequence": 10,
                "label": _("Aggregated gross revenue"),
                "code": "1.1",
                "revenue": revenue_total,
                "notes": _("DRAFT — auto-aggregated from income accounts."),
            }),
            (0, 0, {
                "sequence": 20,
                "label": _("Aggregated deductible expenses"),
                "code": "2.1",
                "expense": expense_total,
                "notes": _("DRAFT — auto-aggregated from expense accounts."),
            }),
            (0, 0, {
                "sequence": 30,
                "label": _("Profit tax (%s × taxable profit). DRAFT") % (
                    "%.0f%%" % (_DRAFT_RATES["profit"] * 100)
                ),
                "code": "3.1",
                "tax_due": profit_tax_due,
                "notes": _("DRAFT — operator must adjust for non-deductible items and tax credits before filing."),
            }),
        ]
        if line_vals:
            record.write({"line_ids": line_vals})

    @api.model
    def _compute_employee_income(self, record):
        # DRAFT: aggregate payslip lines. Falls back to a zero-line
        # declaration when `hr_payroll` isn't installed in this deployment.
        if "hr.payslip" not in self.env:
            _logger.info(
                "hr.payroll is not installed; employee withholding declaration "
                "will have no aggregated lines. The operator is expected to "
                "add lines manually if applicable."
            )
            return
        payslips = self.env["hr.payslip"].search([
            ("date_from", ">=", record.period_start),
            ("date_to", "<=", record.period_end),
            ("company_id", "=", record.company_id.id),
            ("state", "in", ["done", "paid"]),
        ])
        line_vals = []
        for slip in payslips:
            wages = sum(slip.line_ids.filtered(
                lambda l: l.code == "NET" or l.category.code == "NET"
            ).mapped("total"))
            # Without a real payroll structure we don't have a precise
            # income-line code; we approximate.
            wages = sum(slip.line_ids.mapped("total"))
            withheld_tax = wages * _DRAFT_RATES["employee_income_tax"]
            line_vals.append((0, 0, {
                "sequence": 10 + len(line_vals) * 10,
                "label": _("Employee withholding %s") % slip.employee_id.display_name,
                "code": slip.number or "",
                "wages": wages,
                "tax_due": withheld_tax,
                "employee_id": str(slip.employee_id.id),
                "notes": _("DRAFT — based on total payslip amount."),
            }))
        if line_vals:
            record.write({"line_ids": line_vals})

    @api.model
    def _account_ids_of_type(self, *types):
        domain = [("account_type", "in", list(types))]
        accounts = self.env["account.account"].search(domain)
        return accounts.ids
