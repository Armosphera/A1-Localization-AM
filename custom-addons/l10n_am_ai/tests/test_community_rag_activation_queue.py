from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_ai")
class TestArmeniaAICommunityRAGActivationQueue(TransactionCase):
    """Verify the Community RAG activation queue is complete and no-op."""

    def test_queue_routes_recommended_rag_path_without_activation(self):
        self.env["l10n_am.ai.source.approval.packet"].action_record_recommended_metadata_only_owner_approval_for_sources()
        self.env.flush_all()

        rows = self.env["l10n_am.ai.community.rag.activation.queue"].search([])

        self.assertEqual(len(rows), 8)
        self.assertEqual(len(rows.filtered(lambda row: row.lane == "source_policy")), 4)
        self.assertEqual(len(rows.filtered(lambda row: row.lane == "embedding_backend")), 1)
        self.assertEqual(len(rows.filtered(lambda row: row.lane == "generation_backend")), 1)
        self.assertEqual(len(rows.filtered(lambda row: row.lane == "provider_policy")), 1)
        self.assertEqual(len(rows.filtered(lambda row: row.lane == "synthetic_proof")), 1)
        self.assertEqual(len(rows.filtered("community_rag_primary")), 8)

        source_rows = rows.filtered(lambda row: row.lane == "source_policy")
        self.assertEqual(
            set(source_rows.mapped("source_domain")),
            {"arlis.am", "petekamutner.am", "datalex.am", "accountant.am"},
        )
        self.assertEqual(len(source_rows.filtered("recommended_public_source")), 4)
        self.assertEqual(len(source_rows.filtered("owner_metadata_approved")), 4)
        self.assertFalse(any(source_rows.mapped("legal_approved")))
        self.assertFalse(any(source_rows.mapped("robots_allowed")))
        self.assertFalse(any(source_rows.mapped("storage_policy_allows_content")))
        self.assertFalse(any(source_rows.mapped("crawl_allowed")))
        self.assertFalse(any(source_rows.mapped("index_allowed")))
        self.assertFalse(any(source_rows.mapped("source_write_applied")))
        self.assertFalse(any(source_rows.mapped("source_safe_to_ingest")))
        self.assertEqual(set(source_rows.mapped("activation_status")), {"waiting_legal_review"})
        self.assertEqual(set(source_rows.mapped("next_action")), {"legal_review"})

        ate2 = rows.filtered(lambda row: row.step_key == "ate2_embedding_backend")
        self.assertEqual(len(ate2), 1)
        self.assertEqual(ate2.model_id, "Metric-AI/armenian-text-embeddings-2-base")
        self.assertTrue(ate2.backend_candidate_present)
        self.assertIn(
            ate2.activation_status,
            ("waiting_backend_approval", "waiting_model_call_approval", "ready_for_model_calls"),
        )
        self.assertIn(
            ate2.next_action,
            ("backend_approval", "model_call_approval", "ready_for_model_calls"),
        )

        generation = rows.filtered(lambda row: row.step_key == "armenian_generation_backend")
        self.assertEqual(len(generation), 1)
        self.assertEqual(generation.model_id, "Tweeties/tweety-7b-armenian-v24a")
        self.assertTrue(generation.backend_candidate_present)
        self.assertIn(
            generation.activation_status,
            ("waiting_backend_approval", "waiting_model_call_approval", "ready_for_model_calls"),
        )

        policy = rows.filtered(lambda row: row.step_key == "community_rag_provider_policy")
        self.assertEqual(len(policy), 1)
        self.assertEqual(policy.provider_kind, "community_rag")
        self.assertEqual(policy.next_action, "evaluate_provider_policy")
        self.assertFalse(policy.activation_ready)

        proof = rows.filtered(lambda row: row.step_key == "synthetic_rag_pipeline_proof")
        self.assertEqual(len(proof), 1)
        self.assertIn(proof.activation_status, ("waiting_synthetic_proof", "synthetic_proof_passed"))
        self.assertEqual(proof.next_action, "run_synthetic_proof")

        self.assertFalse(any(rows.mapped("activation_ready")))
        self.assertFalse(any(rows.mapped("production_ready")))
        self.assertFalse(any(rows.mapped("crawl_attempted")))
        self.assertFalse(any(rows.mapped("index_attempted")))
        self.assertFalse(any(rows.mapped("model_calls_attempted")))
        self.assertFalse(any(rows.mapped("credentials_stored")))
        self.assertFalse(any(rows.mapped("accounting_record_mutation_allowed")))
        self.assertFalse(any(rows.mapped("journal_posting_allowed")))
        self.assertFalse(any(rows.mapped("filing_submission_allowed")))
        self.assertFalse(any(rows.mapped("content_stored")))
        self.assertFalse(any(rows.mapped("embeddings_built")))

    def test_queue_lines_are_read_only(self):
        row = self.env["l10n_am.ai.community.rag.activation.queue"].search([], limit=1)
        self.assertTrue(row)

        with self.assertRaises(UserError):
            row.write({"name": "Changed"})
        with self.assertRaises(UserError):
            row.unlink()
        with self.assertRaises(UserError):
            self.env["l10n_am.ai.community.rag.activation.queue"].create({
                "name": "Manual row",
            })
