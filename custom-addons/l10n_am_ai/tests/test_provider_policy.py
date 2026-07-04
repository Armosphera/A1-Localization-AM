from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_ai")
class TestArmeniaAIProviderPolicy(TransactionCase):
    """Verify provider policy evaluation remains gated and side-effect free."""

    def test_seeded_policy_evaluates_blocked_without_side_effects(self):
        policy = self.env["l10n_am.ai.provider.policy"].search([], limit=1)
        self.assertTrue(policy, "Seeded provider policy should exist")

        policy.action_evaluate_policy()

        self.assertIn(policy.state, ("blocked", "ready_metadata_only", "ready_for_activation"))
        if policy.state == "ready_for_activation":
            self.assertEqual(policy.source_policy_status, "ready_for_ingestion")
            self.assertEqual(policy.backend_policy_status, "ready_for_model_calls")
            self.assertGreaterEqual(policy.ready_source_count, 1)
            self.assertGreaterEqual(policy.ready_embedding_backend_count, 1)
            self.assertGreaterEqual(policy.ready_generation_backend_count, 1)
        elif policy.state == "ready_metadata_only":
            self.assertEqual(policy.source_policy_status, "approved_metadata_only")
            self.assertEqual(policy.backend_policy_status, "approved_metadata_only")
            self.assertEqual(policy.ready_source_count, 0)
            self.assertEqual(policy.ready_embedding_backend_count, 0)
            self.assertEqual(policy.ready_generation_backend_count, 0)
        else:
            self.assertEqual(policy.source_policy_status, "blocked")
            self.assertEqual(policy.backend_policy_status, "blocked")
            self.assertEqual(policy.ready_source_count, 0)
            self.assertEqual(policy.ready_embedding_backend_count, 0)
            self.assertEqual(policy.ready_generation_backend_count, 0)
        self.assertFalse(policy.crawl_attempted)
        self.assertFalse(policy.index_attempted)
        self.assertFalse(policy.model_calls_attempted)
        self.assertFalse(policy.credentials_stored)
        self.assertFalse(policy.accounting_record_mutation_allowed)
        self.assertFalse(policy.journal_posting_allowed)
        self.assertFalse(policy.filing_submission_allowed)

    def test_approved_metadata_only_stays_before_activation(self):
        self.env["l10n_am.ai.source"].search([
            ("readiness_status", "=", "ready"),
        ]).write({"active": False})
        self.env["l10n_am.ai.backend"].search([
            ("readiness_status", "=", "ready"),
        ]).write({"active": False})

        self.env["l10n_am.ai.source"].create({
            "name": "Temporary approved metadata source",
            "url": "https://example.test/metadata-source",
            "source_type": "law",
            "authority_rank": 1,
            "approval_status": "approved",
            "robots_review_status": "pending",
            "storage_policy": "metadata_only",
        })
        self.env["l10n_am.ai.backend"].create({
            "name": "Temporary approved embedding metadata",
            "backend_type": "local_model",
            "role": "embedding",
            "model_id": "temporary/embedding-metadata",
            "approval_status": "approved",
        })
        self.env["l10n_am.ai.backend"].create({
            "name": "Temporary approved generation metadata",
            "backend_type": "local_model",
            "role": "generation",
            "model_id": "temporary/generation-metadata",
            "approval_status": "approved",
        })
        policy = self.env["l10n_am.ai.provider.policy"].create({
            "name": "Temporary metadata-only policy",
            "provider_kind": "community_rag",
        })

        policy.action_evaluate_policy()

        self.assertEqual(policy.state, "ready_metadata_only")
        self.assertEqual(policy.source_policy_status, "approved_metadata_only")
        self.assertEqual(policy.backend_policy_status, "approved_metadata_only")
        self.assertGreaterEqual(policy.approved_source_count, 1)
        self.assertGreaterEqual(policy.approved_embedding_backend_count, 1)
        self.assertGreaterEqual(policy.approved_generation_backend_count, 1)
        self.assertEqual(policy.ready_source_count, 0)
        self.assertEqual(policy.ready_embedding_backend_count, 0)
        self.assertEqual(policy.ready_generation_backend_count, 0)
        self.assertFalse(policy.crawl_attempted)
        self.assertFalse(policy.index_attempted)
        self.assertFalse(policy.model_calls_attempted)
        self.assertFalse(policy.credentials_stored)

    def test_approved_ready_records_only_mark_activation_ready(self):
        self.env["l10n_am.ai.source"].create({
            "name": "Temporary approved ready source",
            "url": "https://example.test/ready-source",
            "source_type": "law",
            "authority_rank": 1,
            "crawl_allowed": True,
            "index_allowed": True,
            "approval_status": "approved",
            "robots_review_status": "not_required",
            "storage_policy": "snippets",
        })
        self.env["l10n_am.ai.backend"].create({
            "name": "Temporary ready embedding backend",
            "backend_type": "local_model",
            "role": "embedding",
            "model_id": "temporary/ready-embedding",
            "approval_status": "approved",
            "model_calls_allowed": True,
        })
        self.env["l10n_am.ai.backend"].create({
            "name": "Temporary ready generation backend",
            "backend_type": "local_model",
            "role": "generation",
            "model_id": "temporary/ready-generation",
            "approval_status": "approved",
            "model_calls_allowed": True,
        })
        policy = self.env["l10n_am.ai.provider.policy"].create({
            "name": "Temporary activation-ready policy",
            "provider_kind": "community_rag",
        })

        policy.action_evaluate_policy()

        self.assertEqual(policy.state, "ready_for_activation")
        self.assertEqual(policy.source_policy_status, "ready_for_ingestion")
        self.assertEqual(policy.backend_policy_status, "ready_for_model_calls")
        self.assertGreaterEqual(policy.ready_source_count, 1)
        self.assertGreaterEqual(policy.ready_embedding_backend_count, 1)
        self.assertGreaterEqual(policy.ready_generation_backend_count, 1)
        self.assertFalse(policy.crawl_attempted)
        self.assertFalse(policy.index_attempted)
        self.assertFalse(policy.model_calls_attempted)
        self.assertFalse(policy.credentials_stored)
        self.assertFalse(policy.accounting_record_mutation_allowed)
        self.assertFalse(policy.journal_posting_allowed)
        self.assertFalse(policy.filing_submission_allowed)
