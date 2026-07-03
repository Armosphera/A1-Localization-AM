# Part of l10n_am_tax. See LICENSE for copyright/license details.

from datetime import date

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_tax")
class TestEmployeeWithholding(TransactionCase):
    """Verify the employee withholding wizard + report action registration."""

    def test_employee_wizard_creates_return_with_zero_lines(self):
        # No payslips in the test fixture; the return should still
        # compute (with zero lines) so the operator can attach manual
        # adjustments via the form.
        wizard = self.env["l10n_am_tax.employee.wizard"].create({
            "name": "Withholding smoke",
            "period_start": date(2026, 6, 1),
            "period_end": date(2026, 6, 30),
        })
        action = wizard.action_run()
        return_obj = self.env["l10n_am.tax.return"].browse(action["res_id"])
        self.assertEqual(return_obj.state, "computed")
        self.assertEqual(return_obj.type, "employee_income")
        self.assertEqual(return_obj.employee_count, 0)
        self.assertEqual(return_obj.gross_wages, 0.0)
        self.assertEqual(return_obj.withheld_tax, 0.0)

    def test_employee_report_action_registered(self):
        report = self.env["ir.actions.report"].search([
            ("model", "=", "l10n_am.tax.return"),
            ("report_name", "=", "l10n_am_tax.report_tax_return_employee"),
        ], limit=1)
        self.assertTrue(report.exists(),
                        "Employee withholding PDF report action must be registered")
