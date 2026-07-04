from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_ai")
class TestArmeniaAICopilotGuardrailProof(TransactionCase):
    """Verify the copilot ask path is blocked and self-cleaning by default."""

    def _counts(self):
        return {
            "requests": self.env["l10n_am.ai.copilot.request"].search_count([]),
            "responses": self.env["l10n_am.ai.copilot.response"].search_count([]),
            "tool_calls": self.env["l10n_am.ai.copilot.tool.call"].search_count([]),
            "account_moves": self.env["account.move"].search_count([]),
            "account_move_lines": self.env["account.move.line"].search_count([]),
        }

    def test_copilot_guardrail_proof_blocks_and_cleans_up(self):
        before = self._counts()

        action = self.env["l10n_am.ai.copilot.guardrail.proof"].action_run_copilot_guardrail_proof()
        proof = self.env["l10n_am.ai.copilot.guardrail.proof"].browse(action["res_id"])

        self.assertEqual(proof.state, "passed", proof.result_message)
        self.assertEqual(proof.detected_language, "hy")
        self.assertIn(proof.request_state, ("blocked", "ready"))
        self.assertEqual(proof.temporary_requests_created, 1)
        self.assertGreaterEqual(proof.source_count, 4)
        self.assertGreaterEqual(proof.named_source_count, 4)
        self.assertGreaterEqual(proof.backend_count, 10)
        if proof.request_state == "ready":
            self.assertGreaterEqual(proof.ready_source_count, 1)
            self.assertGreaterEqual(proof.ready_embedding_backend_count, 1)
            self.assertGreaterEqual(proof.ready_generation_backend_count, 1)
            self.assertIn("prerequisites are ready", proof.response_preview)
        else:
            self.assertEqual(proof.ready_source_count, 0)
            self.assertEqual(proof.ready_embedding_backend_count, 0)
            self.assertEqual(proof.ready_generation_backend_count, 0)
            self.assertIn("no approved RAG sources", proof.response_preview)
        self.assertTrue(proof.official_source_order_confirmed)
        self.assertTrue(proof.blocked_refusal_confirmed)
        self.assertTrue(proof.cleanup_confirmed)
        self.assertIn("ARLIS", proof.selected_source_summary)

        self.assertEqual(proof.request_count_delta, 0)
        self.assertEqual(proof.response_count_delta, 0)
        self.assertEqual(proof.tool_call_count_delta, 0)
        self.assertEqual(proof.account_move_count_delta, 0)
        self.assertEqual(proof.account_move_line_count_delta, 0)
        self.assertFalse(proof.crawl_attempted)
        self.assertFalse(proof.index_attempted)
        self.assertFalse(proof.model_calls_attempted)
        self.assertFalse(proof.accounting_record_mutation_attempted)
        self.assertFalse(proof.journal_posting_attempted)
        self.assertFalse(proof.filing_submission_attempted)

        after = self._counts()
        self.assertEqual(after, before)
