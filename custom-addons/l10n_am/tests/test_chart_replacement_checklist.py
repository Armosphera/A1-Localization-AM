from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am")
class TestArmeniaChartReplacementChecklist(TransactionCase):
    """Verify the Armenia chart replacement checklist stays read-only."""

    def _prepare_current_blocked_row(self):
        proof = self.env["l10n_am.chart.load.proof"].create({
            "name": "Checklist chart replacement proof",
        })
        proof.action_run_rollback_proof()
        self.assertEqual(proof.state, "passed", proof.error_message or proof.proof_message)
        packet = self.env.ref("l10n_am.chart_approval_packet_am_draft")
        packet.write({
            "accountant_approval_status": "pending",
            "cpa_review_status": "pending",
            "tax_mapping_review_status": "pending",
            "source_document_reference": False,
            "approval_reference": False,
        })
        packet.action_evaluate_packet()
        self.env.flush_all()
        return self.env["l10n_am.chart.replacement.checklist.line"].search([
            ("chart_template_code", "=", "am"),
        ])

    def test_blocked_replacement_checklist_proves_development_chart_only(self):
        row = self._prepare_current_blocked_row()

        self.assertEqual(len(row), 1)
        self.assertEqual(row.chart_template_code, "am")
        self.assertEqual(row.proof_state, "passed")
        self.assertEqual(row.packet_state, "blocked")
        self.assertTrue(row.development_replacement_proven)
        self.assertFalse(row.production_replacement_ready)
        self.assertEqual(row.next_action, "accountant_approval")
        self.assertGreater(row.blocker_count, 0)
        self.assertEqual(row.country_code, "AM")
        self.assertEqual(row.fiscal_country_code, "AM")
        self.assertGreaterEqual(row.account_count, 90)
        self.assertGreaterEqual(row.tax_count, 4)
        self.assertGreaterEqual(row.account_template_rows, 90)
        self.assertGreaterEqual(row.tax_template_rows, 4)
        self.assertEqual(row.missing_required_code_count, 0)
        self.assertEqual(row.non_digit_code_count, 0)
        self.assertEqual(row.non_4_digit_code_count, 0)
        self.assertEqual(row.duplicate_code_count, 0)
        self.assertEqual(row.pos_receivable_code, "1310")
        self.assertTrue(row.rollback_confirmed)
        self.assertFalse(row.source_write_applied)
        self.assertEqual(row.account_account_count_delta, 0)
        self.assertEqual(row.account_tax_count_delta, 0)
        self.assertFalse(row.journal_posting_attempted)

    def test_approved_packet_marks_production_replacement_ready_without_accounting_delta(self):
        proof = self.env["l10n_am.chart.load.proof"].create({
            "name": "Checklist approved chart replacement proof",
        })
        proof.action_run_rollback_proof()
        packet = self.env.ref("l10n_am.chart_approval_packet_am_draft")
        packet.write({
            "accountant_approval_status": "approved",
            "cpa_review_status": "approved",
            "tax_mapping_review_status": "approved",
            "source_document_reference": "temporary-checklist-chart-source",
            "approval_reference": "temporary-checklist-approval",
        })
        packet.action_evaluate_packet()
        packet.action_apply_to_source()
        self.env.flush_all()

        row = self.env["l10n_am.chart.replacement.checklist.line"].search([
            ("chart_template_code", "=", "am"),
        ])

        self.assertEqual(len(row), 1)
        self.assertTrue(row.development_replacement_proven)
        self.assertTrue(row.production_replacement_ready)
        self.assertEqual(row.packet_state, "applied_to_source")
        self.assertEqual(row.next_action, "production_ready")
        self.assertEqual(row.account_account_count_delta, 0)
        self.assertEqual(row.account_tax_count_delta, 0)
        self.assertFalse(row.journal_posting_attempted)
        self.assertTrue(row.chart_source_id)
        self.assertEqual(row.chart_source_id.state, "validated")

    def test_replacement_checklist_lines_are_read_only(self):
        row = self._prepare_current_blocked_row()
        self.assertTrue(row)

        with self.assertRaises(UserError):
            row.write({"chart_template_code": "xx"})
        with self.assertRaises(UserError):
            row.unlink()
        with self.assertRaises(UserError):
            self.env["l10n_am.chart.replacement.checklist.line"].create({
                "chart_template_code": "am",
            })
