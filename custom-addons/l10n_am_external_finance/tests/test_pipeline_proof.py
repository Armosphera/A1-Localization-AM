# Part of l10n_am_external_finance. See LICENSE for copyright/license details.

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_external_finance")
class TestExternalFinancePipelineProof(TransactionCase):
    """Verify the synthetic external-finance pipeline proof is self-cleaning."""

    def test_sample_pipeline_proof_persists_counters_only(self):
        tracked_models = {
            "profiles": "l10n_am.external.source.profile",
            "runs": "l10n_am.external.import.run",
            "batches": "l10n_am.external.import.batch",
            "lines": "l10n_am.external.import.line",
            "mappings": "l10n_am.external.account.map",
            "moves": "account.move",
            "move_lines": "account.move.line",
        }
        before = {
            key: self.env[model].search_count([])
            for key, model in tracked_models.items()
        }

        action = self.env["l10n_am.external.pipeline.proof"].action_run_sample_pipeline_proof()
        proof = self.env["l10n_am.external.pipeline.proof"].browse(action["res_id"])

        self.assertEqual(proof.state, "passed")
        self.assertTrue(proof.cleanup_confirmed)
        self.assertFalse(proof.journal_posting_attempted)
        self.assertEqual(proof.profile_count_delta, 0)
        self.assertEqual(proof.run_count_delta, 0)
        self.assertEqual(proof.batch_count_delta, 0)
        self.assertEqual(proof.line_count_delta, 0)
        self.assertEqual(proof.mapping_count_delta, 0)
        self.assertEqual(proof.account_move_count_delta, 0)
        self.assertEqual(proof.account_move_line_count_delta, 0)
        self.assertGreaterEqual(proof.trial_balance_batches_confirmed, 2)
        self.assertGreaterEqual(proof.general_ledger_batches_confirmed, 1)
        self.assertGreater(proof.trial_balance_report_rows, 0)
        self.assertGreater(proof.general_ledger_report_rows, 0)
        self.assertGreater(proof.statement_summary_rows, 0)
        self.assertGreaterEqual(proof.reporting_ready_rows, 2)
        self.assertGreater(proof.balance_sheet_rows, 0)
        self.assertGreater(proof.balance_sheet_presentation_rows, 0)
        self.assertGreater(proof.profit_loss_rows, 0)
        self.assertGreater(proof.financial_analysis_metric_rows, 0)
        self.assertGreater(proof.financial_ratio_rows, 0)
        self.assertGreater(proof.financial_trend_rows, 0)
        self.assertGreaterEqual(proof.finance_dashboard_rows, 2)
        self.assertGreater(proof.finance_dashboard_ready_rows, 0)
        self.assertTrue(proof.external_source_only_confirmed)
        self.assertTrue(proof.statement_consumer_confirmed)
        self.assertTrue(proof.balance_sheet_presentation_confirmed)
        self.assertTrue(proof.analysis_consumer_confirmed)
        self.assertTrue(proof.ratio_consumer_confirmed)
        self.assertTrue(proof.trend_consumer_confirmed)
        self.assertTrue(proof.dashboard_consumer_confirmed)
        self.assertTrue(proof.balance_sheet_balance_check_ok)
        self.assertAlmostEqual(proof.total_assets_amount, 10000.0)
        self.assertAlmostEqual(proof.total_liabilities_amount, 1500.0)
        self.assertAlmostEqual(proof.equity_before_current_result_amount, 6000.0)
        self.assertAlmostEqual(proof.current_period_result_amount, 2500.0)
        self.assertAlmostEqual(proof.equity_including_current_result_amount, 8500.0)
        self.assertAlmostEqual(proof.balance_gap_after_current_result_amount, 0.0)
        self.assertAlmostEqual(proof.current_ratio_value, 7000.0 / 1500.0)
        self.assertAlmostEqual(proof.debt_to_equity_value, 1500.0 / 8500.0)
        self.assertAlmostEqual(proof.net_profit_margin_value, 2500.0 / 3000.0)
        self.assertGreaterEqual(proof.trend_rows_with_previous_value, 10)
        self.assertGreater(proof.trend_rows_with_delta, 0)
        self.assertGreater(proof.gl_document_groups, 0)
        self.assertEqual(proof.gl_unbalanced_document_groups, 0)

        after = {
            key: self.env[model].search_count([])
            for key, model in tracked_models.items()
        }
        self.assertEqual(after, before)
