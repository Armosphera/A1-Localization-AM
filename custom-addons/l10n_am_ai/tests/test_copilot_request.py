from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_ai")
class TestArmeniaAICopilotRequest(TransactionCase):
    """Verify copilot request packets stay policy-gated and side-effect free."""

    def test_seeded_copilot_request_respects_current_policy_state(self):
        request = self.env["l10n_am.ai.copilot.request"].create({
            "name": "Seeded blocked copilot request proof",
            "requested_language": "hy",
            "topic": "tax",
            "question": "How should Armenian VAT be reviewed before using the draft chart?",
        })

        request.action_prepare_policy_packet()

        self.assertIn(request.state, ("blocked", "ready"))
        self.assertGreaterEqual(request.source_count, 4)
        # Backend count includes 5 originals + 5 Gemma 4 candidates added
        # in Phase 3 (gemma-4-E2B-it local, E2B HF, E4B HF, 31B HF, E2B-Q4 GGUF).
        self.assertGreaterEqual(request.backend_count, 10)
        if request.state == "ready":
            self.assertGreaterEqual(request.ready_source_count, 1)
            self.assertGreaterEqual(request.ready_embedding_backend_count, 1)
            self.assertGreaterEqual(request.ready_generation_backend_count, 1)
            self.assertTrue(request.retrieval_allowed)
            self.assertTrue(request.generation_allowed)
            self.assertIn("prerequisites are ready", request.response_preview)
        else:
            self.assertEqual(request.ready_source_count, 0)
            self.assertEqual(request.ready_embedding_backend_count, 0)
            self.assertEqual(request.ready_generation_backend_count, 0)
            self.assertFalse(request.retrieval_allowed)
            self.assertFalse(request.generation_allowed)
            self.assertIn("no approved RAG sources", request.response_preview)
        self.assertFalse(request.crawl_attempted)
        self.assertFalse(request.index_attempted)
        self.assertFalse(request.model_calls_attempted)
        self.assertFalse(request.accounting_record_mutation_attempted)
        self.assertFalse(request.journal_posting_attempted)
        self.assertFalse(request.filing_submission_attempted)

    def test_copilot_request_navigation_actions_are_noop(self):
        request = self.env["l10n_am.ai.copilot.request"].create({
            "name": "Copilot navigation proof",
            "requested_language": "hy",
            "topic": "external_finance",
            "question": "Where is the Community RAG activation review for this request?",
        })
        before_requests = self.env["l10n_am.ai.copilot.request"].search_count([])
        before_proofs = self.env["l10n_am.ai.copilot.guardrail.proof"].search_count([])

        queue_action = request.action_open_community_rag_activation_queue()
        proof_action = request.action_open_copilot_guardrail_proofs()

        self.assertEqual(queue_action["res_model"], "l10n_am.ai.community.rag.activation.queue")
        self.assertEqual(queue_action["view_mode"], "list,form")
        self.assertIn(("community_rag_primary", "=", True), queue_action["domain"])
        self.assertEqual(queue_action["context"]["search_default_needs_review"], 1)
        self.assertEqual(proof_action["res_model"], "l10n_am.ai.copilot.guardrail.proof")
        self.assertEqual(proof_action["view_mode"], "list,form")
        self.assertEqual(before_requests, self.env["l10n_am.ai.copilot.request"].search_count([]))
        self.assertEqual(before_proofs, self.env["l10n_am.ai.copilot.guardrail.proof"].search_count([]))
        self.assertFalse(request.crawl_attempted)
        self.assertFalse(request.index_attempted)
        self.assertFalse(request.model_calls_attempted)
        self.assertFalse(request.accounting_record_mutation_attempted)
        self.assertFalse(request.journal_posting_attempted)
        self.assertFalse(request.filing_submission_attempted)

    def test_temporary_approved_prerequisites_prepare_ready_packet(self):
        self.env["l10n_am.ai.source"].create({
            "name": "Temporary approved Armenian accounting source",
            "url": "https://example.test/am-accounting-law",
            "source_type": "law",
            "authority_rank": 1,
            "crawl_allowed": True,
            "index_allowed": True,
            "approval_status": "approved",
            "robots_review_status": "not_required",
            "storage_policy": "snippets",
        })
        self.env["l10n_am.ai.backend"].create({
            "name": "Temporary local Armenian embedding",
            "backend_type": "local_model",
            "role": "embedding",
            "model_id": "temporary/armenian-embedding",
            "approval_status": "approved",
            "model_calls_allowed": True,
        })
        self.env["l10n_am.ai.backend"].create({
            "name": "Temporary local Armenian generation",
            "backend_type": "local_model",
            "role": "generation",
            "model_id": "temporary/armenian-generation",
            "approval_status": "approved",
            "model_calls_allowed": True,
        })
        self.env["l10n_am.ai.memory.reference"].create({
            "name": "Temporary approved memory reference",
            "reference_key": "temporary.memory.reference",
            "approved_for_rag": True,
        })

        request = self.env["l10n_am.ai.copilot.request"].create({
            "name": "Temporary ready copilot request proof",
            "requested_language": "hy",
            "topic": "accounting",
            "question": "Which source-backed advisory context is available?",
        })

        request.action_prepare_policy_packet()

        self.assertEqual(request.state, "ready")
        self.assertGreaterEqual(request.ready_source_count, 1)
        self.assertGreaterEqual(request.ready_embedding_backend_count, 1)
        self.assertGreaterEqual(request.ready_generation_backend_count, 1)
        self.assertGreaterEqual(request.approved_memory_reference_count, 1)
        self.assertTrue(request.retrieval_allowed)
        self.assertTrue(request.generation_allowed)
        self.assertIn("temporary/armenian-embedding", request.selected_backend_summary)
        self.assertIn("temporary/armenian-generation", request.selected_backend_summary)
        self.assertIn("Temporary approved Armenian accounting source", request.selected_source_summary)
        self.assertFalse(request.crawl_attempted)
        self.assertFalse(request.index_attempted)
        self.assertFalse(request.model_calls_attempted)
        self.assertFalse(request.accounting_record_mutation_attempted)
        self.assertFalse(request.journal_posting_attempted)
        self.assertFalse(request.filing_submission_attempted)
