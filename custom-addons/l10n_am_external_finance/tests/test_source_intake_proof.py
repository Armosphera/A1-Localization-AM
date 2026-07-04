# Part of l10n_am_external_finance. See LICENSE for copyright/license details.

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_external_finance")
class TestExternalFinanceSourceIntakeProof(TransactionCase):
    """Verify answer-template intake can become profiles without residue."""

    def test_source_intake_proof_persists_counters_only(self):
        tracked_models = {
            "profiles": "l10n_am.external.source.profile",
            "intakes": "l10n_am.external.source.intake",
            "column_maps": "l10n_am.external.column.map",
            "account_maps": "l10n_am.external.account.map",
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

        action = self.env["l10n_am.external.source.intake.proof"].action_run_source_intake_proof()
        proof = self.env["l10n_am.external.source.intake.proof"].browse(action["res_id"])

        self.assertEqual(proof.state, "passed")
        self.assertTrue(proof.cleanup_confirmed)
        self.assertFalse(proof.journal_posting_attempted)
        self.assertGreaterEqual(proof.answer_templates_used, 4)
        self.assertGreaterEqual(proof.temporary_intakes_created, 4)
        self.assertGreaterEqual(proof.owner_approved_intakes, 4)
        self.assertGreaterEqual(proof.ready_for_profile_intakes, 4)
        self.assertGreaterEqual(proof.profile_created_intakes, 4)
        self.assertEqual(proof.missing_answer_intakes, 0)
        self.assertGreaterEqual(proof.temporary_profiles_created, 4)
        self.assertGreaterEqual(proof.profiles_with_column_maps, 4)
        self.assertGreaterEqual(proof.column_maps_created, 200)
        self.assertGreaterEqual(proof.trial_balance_column_maps_created, 80)
        self.assertGreaterEqual(proof.general_ledger_column_maps_created, 100)
        self.assertEqual(proof.unsafe_profiles, 0)
        self.assertEqual(proof.source_profile_count_delta, 0)
        self.assertEqual(proof.source_intake_count_delta, 0)
        self.assertEqual(proof.column_map_count_delta, 0)
        self.assertEqual(proof.account_map_count_delta, 0)
        self.assertEqual(proof.import_run_count_delta, 0)
        self.assertEqual(proof.import_batch_count_delta, 0)
        self.assertEqual(proof.import_line_count_delta, 0)
        self.assertEqual(proof.account_move_count_delta, 0)
        self.assertEqual(proof.account_move_line_count_delta, 0)

        after = {
            key: self.env[model].search_count([])
            for key, model in tracked_models.items()
        }
        self.assertEqual(after, before)
