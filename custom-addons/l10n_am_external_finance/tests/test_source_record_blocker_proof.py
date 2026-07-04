# Part of l10n_am_external_finance. See LICENSE for copyright/license details.

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_external_finance")
class TestExternalFinanceSourceRecordBlockerProof(TransactionCase):
    """Verify the real source-record blocker proof is read-only."""

    def test_source_record_blocker_proof_persists_current_counters_only(self):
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

        action = self.env[
            "l10n_am.external.source.record.blocker.proof"
        ].action_run_source_record_blocker_proof()
        proof = self.env["l10n_am.external.source.record.blocker.proof"].browse(action["res_id"])

        self.assertEqual(proof.state, "passed")
        self.assertTrue(proof.cleanup_confirmed)
        self.assertFalse(proof.journal_posting_attempted)
        self.assertGreaterEqual(proof.primary_source_profile_rows, 4)
        self.assertGreaterEqual(proof.checklist_rows, proof.primary_source_profile_rows)
        self.assertGreaterEqual(proof.package_backed_rows, proof.primary_source_profile_rows)
        self.assertEqual(proof.operator_action_rows, proof.checklist_rows)
        self.assertEqual(proof.not_operator_action_rows, 0)
        self.assertEqual(proof.unsafe_rows, 0)
        self.assertEqual(proof.source_profile_count_delta, 0)
        self.assertEqual(proof.source_intake_count_delta, 0)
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
