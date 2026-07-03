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
        self.assertGreater(proof.gl_document_groups, 0)
        self.assertEqual(proof.gl_unbalanced_document_groups, 0)

        after = {
            key: self.env[model].search_count([])
            for key, model in tracked_models.items()
        }
        self.assertEqual(after, before)

