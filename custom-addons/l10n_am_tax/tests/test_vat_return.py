# Part of l10n_am_tax. See LICENSE for copyright/license details.
#
# VAT return smoke tests.

from datetime import date

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_tax")
class TestVATReturn(TransactionCase):
    """Verify the VAT return wizard + report action registration."""

    def test_vat_wizard_creates_return_and_marks_computed(self):
        wizard = self.env["l10n_am_tax.vat.return.wizard"].create({
            "name": "VAT smoke test",
            "period_start": date(2026, 6, 1),
            "period_end": date(2026, 6, 30),
        })
        action = wizard.action_run()
        self.assertTrue(action.get("res_id"))
        return_obj = self.env["l10n_am.tax.return"].browse(action["res_id"])
        self.assertEqual(return_obj.state, "computed")
        self.assertEqual(return_obj.type, "vat")
        self.assertEqual(len(return_obj.line_ids), 2,
                         "Expected two-line DRAFT VAT return (base + input placeholder).")
        # First line is the AR/AP aggregated base
        first = return_obj.line_ids[0]
        self.assertEqual(first.code, "A.1")
        # Second line is the input VAT placeholder
        second = return_obj.line_ids[1]
        self.assertEqual(second.code, "B.4")

    def test_vat_report_action_registered(self):
        # ir.actions.report with model l10n_am.tax.return for VAT should exist
        report = self.env["ir.actions.report"].search([
            ("model", "=", "l10n_am.tax.return"),
            ("report_name", "=", "l10n_am_tax.report_tax_return_vat"),
        ], limit=1)
        self.assertTrue(report.exists(), "VAT PDF report action must be registered")

    def test_all_report_templates_registered(self):
        for xmlid in (
            "l10n_am_tax.report_tax_return_vat",
            "l10n_am_tax.report_tax_return_profit",
            "l10n_am_tax.report_tax_return_employee",
        ):
            view = self.env.ref(xmlid, raise_if_not_found=False)
            self.assertTrue(view and view.exists(), f"{xmlid} QWeb template must be registered")

    def test_vat_return_state_transitions(self):
        wizard = self.env["l10n_am_tax.vat.return.wizard"].create({
            "name": "VAT state test",
            "period_start": date(2026, 5, 1),
            "period_end": date(2026, 5, 31),
        })
        action = wizard.action_run()
        return_obj = self.env["l10n_am.tax.return"].browse(action["res_id"])
        return_obj.action_mark_reviewed()
        self.assertEqual(return_obj.state, "reviewed")
        self.assertTrue(return_obj.src_submission_blocked)
        self.assertFalse(return_obj.filing_submission_attempted)
        self.assertEqual(return_obj.certification_status, "development_draft")
        with self.assertRaises(UserError):
            return_obj.action_mark_filed()
        self.assertEqual(return_obj.state, "reviewed")
        # Reset to draft removes lines
        return_obj.action_reset_to_draft()
        self.assertEqual(return_obj.state, "draft")
        self.assertFalse(return_obj.line_ids)
