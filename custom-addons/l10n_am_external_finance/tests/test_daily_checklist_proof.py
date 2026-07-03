# Part of l10n_am_external_finance. See LICENSE for copyright/license details.

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_external_finance")
class TestExternalFinanceDailyChecklistProof(TransactionCase):
    """Verify the synthetic daily-checklist proof is self-cleaning."""

    def test_daily_checklist_proof_persists_counters_only(self):
        tracked_models = {
            "profiles": "l10n_am.external.source.profile",
            "intakes": "l10n_am.external.source.intake",
            "runs": "l10n_am.external.import.run",
            "batches": "l10n_am.external.import.batch",
            "lines": "l10n_am.external.import.line",
            "moves": "account.move",
            "move_lines": "account.move.line",
        }
        before = {
            key: self.env[model].search_count([])
            for key, model in tracked_models.items()
        }

        action = self.env["l10n_am.external.daily.checklist.proof"].action_run_daily_checklist_proof()
        proof = self.env["l10n_am.external.daily.checklist.proof"].browse(action["res_id"])

        self.assertEqual(proof.state, "passed")
        self.assertTrue(proof.cleanup_confirmed)
        self.assertFalse(proof.journal_posting_attempted)
        self.assertGreaterEqual(proof.temporary_profiles_created, 5)
        self.assertGreaterEqual(proof.temporary_intakes_created, 4)
        self.assertEqual(proof.source_profile_count_delta, 0)
        self.assertEqual(proof.source_intake_count_delta, 0)
        self.assertEqual(proof.import_run_count_delta, 0)
        self.assertEqual(proof.import_batch_count_delta, 0)
        self.assertEqual(proof.import_line_count_delta, 0)
        self.assertEqual(proof.account_move_count_delta, 0)
        self.assertEqual(proof.account_move_line_count_delta, 0)
        self.assertGreaterEqual(proof.checklist_rows, 4)
        self.assertGreaterEqual(proof.complete_source_answers_rows, 1)
        self.assertGreaterEqual(proof.owner_review_rows, 1)
        self.assertGreaterEqual(proof.import_first_dataset_rows, 2)
        self.assertGreaterEqual(proof.safe_to_import_rows, 2)
        self.assertGreaterEqual(proof.package_backed_rows, 4)
        self.assertEqual(proof.unsafe_rows, 0)
        self.assertGreaterEqual(proof.missing_answer_intakes, 1)
        self.assertGreaterEqual(proof.owner_review_intakes, 1)
        self.assertGreaterEqual(proof.ready_for_profile_intakes, 1)
        self.assertGreaterEqual(proof.profile_created_intakes, 1)

        after = {
            key: self.env[model].search_count([])
            for key, model in tracked_models.items()
        }
        self.assertEqual(after, before)
