# Part of l10n_am_tax. See LICENSE for copyright/license details.

from datetime import date

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_tax")
class TestProfitTax(TransactionCase):
    """Verify the profit tax return wizard + report action registration."""

    def test_profit_wizard_creates_return(self):
        wizard = self.env["l10n_am_tax.profit.wizard"].create({
            "name": "Profit smoke",
            "period_start": date(2026, 1, 1),
            "period_end": date(2026, 12, 31),
        })
        action = wizard.action_run()
        return_obj = self.env["l10n_am.tax.return"].browse(action["res_id"])
        self.assertEqual(return_obj.state, "computed")
        self.assertEqual(return_obj.type, "profit")
        self.assertEqual(len(return_obj.line_ids), 3)
        codes = sorted(return_obj.line_ids.mapped("code"))
        self.assertEqual(codes, ["1.1", "2.1", "3.1"])

    def test_profit_report_action_registered(self):
        report = self.env["ir.actions.report"].search([
            ("model", "=", "l10n_am.tax.return"),
            ("report_name", "=", "l10n_am_tax.report_tax_return_profit"),
        ], limit=1)
        self.assertTrue(report.exists(), "Profit-tax PDF report action must be registered")

    def test_profit_tax_due_uses_draft_rate(self):
        wizard = self.env["l10n_am_tax.profit.wizard"].create({
            "name": "Profit rate test",
            "period_start": date(2026, 1, 1),
            "period_end": date(2026, 12, 31),
        })
        action = wizard.action_run()
        return_obj = self.env["l10n_am.tax.return"].browse(action["res_id"])
        # The DRAFT rate is 18%; with no posted move lines, revenue=expense=0
        # so taxable_profit and profit_tax_due should both be 0.
        self.assertEqual(return_obj.profit_tax_due, 0.0)
        self.assertEqual(return_obj.taxable_profit, 0.0)
        self.assertEqual(return_obj.gross_revenue, 0.0)
        self.assertEqual(return_obj.deductible_expenses, 0.0)
