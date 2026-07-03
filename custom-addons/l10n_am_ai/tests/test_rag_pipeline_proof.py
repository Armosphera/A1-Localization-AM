from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_ai")
class TestArmeniaAIRAGPipelineProof(TransactionCase):
    """Verify the synthetic RAG retrieval proof is self-cleaning and safe."""

    def _counts(self):
        return {
            "sources": self.env["l10n_am.ai.source"].search_count([]),
            "backends": self.env["l10n_am.ai.backend"].search_count([]),
            "snippets": self.env["l10n_am.ai.rag.snippet"].search_count([]),
            "requests": self.env["l10n_am.ai.copilot.request"].search_count([]),
            "responses": self.env["l10n_am.ai.copilot.response"].search_count([]),
            "tool_calls": self.env["l10n_am.ai.copilot.tool.call"].search_count([]),
            "account_moves": self.env["account.move"].search_count([]),
            "account_move_lines": self.env["account.move.line"].search_count([]),
        }

    def test_sample_rag_pipeline_proof_passes_and_cleans_up(self):
        before = self._counts()

        action = self.env["l10n_am.ai.rag.pipeline.proof"].action_run_sample_rag_pipeline_proof()
        proof = self.env["l10n_am.ai.rag.pipeline.proof"].browse(action["res_id"])

        self.assertEqual(proof.state, "passed", proof.result_message)
        self.assertEqual(proof.embedding_model_id, "Metric-AI/armenian-text-embeddings-2-base")
        self.assertEqual(proof.generation_model_id, "Tweeties/tweety-7b-armenian-v24a")
        self.assertGreaterEqual(proof.temporary_sources_created, 3)
        self.assertEqual(proof.temporary_backends_created, 2)
        self.assertGreaterEqual(proof.temporary_snippets_created, 3)
        self.assertEqual(proof.temporary_requests_created, 1)
        self.assertGreaterEqual(proof.retrieved_snippet_count, 2)
        self.assertTrue(proof.request_ready)
        self.assertTrue(proof.retrieval_executed)
        self.assertTrue(proof.official_source_first)
        self.assertTrue(proof.cleanup_confirmed)
        self.assertIn("synthetic official", proof.retrieved_source_summary)

        self.assertEqual(proof.source_count_delta, 0)
        self.assertEqual(proof.backend_count_delta, 0)
        self.assertEqual(proof.snippet_count_delta, 0)
        self.assertEqual(proof.request_count_delta, 0)
        self.assertEqual(proof.response_count_delta, 0)
        self.assertEqual(proof.tool_call_count_delta, 0)
        self.assertEqual(proof.account_move_count_delta, 0)
        self.assertEqual(proof.account_move_line_count_delta, 0)
        self.assertFalse(proof.crawl_attempted)
        self.assertFalse(proof.index_attempted)
        self.assertFalse(proof.embedding_model_call_attempted)
        self.assertFalse(proof.generation_model_call_attempted)
        self.assertFalse(proof.accounting_record_mutation_attempted)
        self.assertFalse(proof.journal_posting_attempted)
        self.assertFalse(proof.filing_submission_attempted)

        after = self._counts()
        self.assertEqual(after, before)
