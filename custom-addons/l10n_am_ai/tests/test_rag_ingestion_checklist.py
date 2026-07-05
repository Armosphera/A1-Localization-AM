from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


RECOMMENDED_SOURCE_URL_VARIANTS = [
    "https://www.arlis.am",
    "https://arlis.am",
    "https://www.petekamutner.am",
    "https://petekamutner.am",
    "https://www.datalex.am",
    "https://datalex.am",
    "https://www.accountant.am",
    "https://accountant.am",
]


@tagged("post_install", "-at_install", "l10n_am_ai")
class TestArmeniaAIRAGIngestionChecklist(TransactionCase):
    """Verify the RAG ingestion checklist is read-only and approval-driven."""

    def test_seeded_sources_are_blocked_without_side_effects(self):
        packets = self.env["l10n_am.ai.source.approval.packet"].search([
            ("source_id.url", "in", RECOMMENDED_SOURCE_URL_VARIANTS),
        ])
        packets.action_evaluate_packet()
        self.env.flush_all()

        rows = self.env["l10n_am.ai.rag.ingestion.checklist.line"].search([
            ("url", "in", RECOMMENDED_SOURCE_URL_VARIANTS),
        ])

        self.assertEqual(len(rows), 4)
        for row in rows:
            self.assertTrue(row.recommended_public_source)
            if row.owner_approval_status == "approved":
                self.assertTrue(row.metadata_only_owner_approved)
                self.assertEqual(row.recommended_metadata_policy_status, "metadata_only_approved")
            else:
                self.assertFalse(row.metadata_only_owner_approved)
                self.assertEqual(row.recommended_metadata_policy_status, "owner_pending")
            self.assertFalse(row.safe_to_ingest)
            self.assertEqual(row.packet_state, "blocked")
            if row.owner_approval_status == "approved":
                self.assertEqual(row.next_action, "legal_review")
            else:
                self.assertEqual(row.next_action, "owner_approval")
            self.assertGreater(row.blocker_count, 0)
            self.assertFalse(row.source_write_applied)
            self.assertFalse(row.crawl_allowed)
            self.assertFalse(row.index_allowed)
            self.assertFalse(row.crawl_attempted)
            self.assertFalse(row.index_attempted)
            self.assertFalse(row.model_calls_attempted)
            self.assertFalse(row.credentials_stored)
            self.assertFalse(row.accounting_record_mutation_allowed)
            self.assertFalse(row.journal_posting_allowed)
            self.assertFalse(row.filing_submission_allowed)

    def test_recommended_metadata_only_owner_approval_updates_checklist_next_action(self):
        self.env["l10n_am.ai.source.approval.packet"].action_record_recommended_metadata_only_owner_approval_for_sources()
        self.env.flush_all()

        rows = self.env["l10n_am.ai.rag.ingestion.checklist.line"].search([
            ("url", "in", RECOMMENDED_SOURCE_URL_VARIANTS),
        ])

        self.assertEqual(len(rows), 4)
        for row in rows:
            self.assertTrue(row.recommended_public_source)
            self.assertTrue(row.metadata_only_owner_approved)
            self.assertEqual(row.recommended_metadata_policy_status, "metadata_only_approved")
            self.assertFalse(row.safe_to_ingest)
            self.assertEqual(row.packet_state, "blocked")
            self.assertEqual(row.owner_approval_status, "approved")
            self.assertEqual(row.legal_review_status, "pending")
            self.assertEqual(row.next_action, "legal_review")
            self.assertEqual(row.storage_policy, "metadata_only")
            self.assertEqual(row.crawl_policy, "disabled")
            self.assertEqual(row.index_policy, "disabled")
            self.assertFalse(row.source_write_applied)
            self.assertFalse(row.crawl_allowed)
            self.assertFalse(row.index_allowed)
            self.assertFalse(row.crawl_attempted)
            self.assertFalse(row.index_attempted)
            self.assertFalse(row.model_calls_attempted)
            self.assertFalse(row.credentials_stored)
            self.assertFalse(row.accounting_record_mutation_allowed)
            self.assertFalse(row.journal_posting_allowed)
            self.assertFalse(row.filing_submission_allowed)

    def test_source_policy_preflight_queue_is_metadata_only(self):
        self.env["l10n_am.ai.source.approval.packet"].action_record_recommended_metadata_only_owner_approval_for_sources()
        self.env.flush_all()

        rows = self.env["l10n_am.ai.rag.source.policy.preflight.queue"].search([])

        self.assertEqual(len(rows), 4)
        self.assertEqual(
            set(rows.mapped("source_domain")),
            {"arlis.am", "petekamutner.am", "datalex.am", "accountant.am"},
        )
        self.assertEqual(len(rows.filtered("official_source")), 3)
        self.assertEqual(len(rows.filtered("secondary_context_source")), 1)
        self.assertEqual(set(rows.mapped("preflight_status")), {"metadata_only_owner_approved"})
        self.assertEqual(set(rows.mapped("next_action")), {"legal_review"})
        self.assertEqual(set(rows.mapped("storage_policy")), {"metadata_only"})
        self.assertEqual(set(rows.mapped("crawl_policy")), {"disabled"})
        self.assertEqual(set(rows.mapped("index_policy")), {"disabled"})
        self.assertEqual(set(rows.mapped("legal_review_status")), {"pending"})
        self.assertEqual(set(rows.mapped("robots_review_status")), {"pending"})
        self.assertTrue(all(rows.mapped("recommended_public_source")))
        self.assertTrue(all(rows.mapped("owner_metadata_approved")))
        self.assertTrue(all(rows.mapped("can_request_legal_review")))
        self.assertFalse(any(rows.mapped("source_write_applied")))
        self.assertFalse(any(rows.mapped("source_safe_to_ingest")))
        self.assertFalse(any(rows.mapped("can_start_crawl")))
        self.assertFalse(any(rows.mapped("can_start_index")))
        self.assertFalse(any(rows.mapped("can_call_model")))
        self.assertFalse(any(rows.mapped("crawl_attempted")))
        self.assertFalse(any(rows.mapped("index_attempted")))
        self.assertFalse(any(rows.mapped("model_calls_attempted")))
        self.assertFalse(any(rows.mapped("credentials_stored")))
        self.assertFalse(any(rows.mapped("accounting_record_mutation_allowed")))
        self.assertFalse(any(rows.mapped("journal_posting_allowed")))
        self.assertFalse(any(rows.mapped("filing_submission_allowed")))

        arlis = rows.filtered(lambda row: row.source_domain == "arlis.am")
        self.assertEqual(arlis.authority_tier, "official_law")
        self.assertEqual(arlis.robots_url, "https://www.arlis.am/robots.txt")
        self.assertIn("legal, robots/source, storage, crawl, index", arlis.policy_message)

        accountant = rows.filtered(lambda row: row.source_domain == "accountant.am")
        self.assertEqual(accountant.authority_tier, "professional_context")
        self.assertTrue(accountant.secondary_context_source)

        self.assertEqual(arlis.action_open_source()["res_model"], "l10n_am.ai.source")
        self.assertEqual(arlis.action_open_packet()["res_model"], "l10n_am.ai.source.approval.packet")
        checklist_action = arlis.action_open_ingestion_checklist()
        self.assertEqual(checklist_action["res_model"], "l10n_am.ai.rag.ingestion.checklist.line")

        with self.assertRaises(UserError):
            arlis.write({"name": "Changed"})
        with self.assertRaises(UserError):
            arlis.unlink()
        with self.assertRaises(UserError):
            self.env["l10n_am.ai.rag.source.policy.preflight.queue"].create({
                "name": "Manual policy row",
            })

    def test_ready_packet_creates_safe_metadata_only_checklist_row(self):
        source = self.env["l10n_am.ai.source"].create({
            "name": "Temporary checklist approved RAG source",
            "url": "https://example.test/checklist-approved-rag-source",
            "source_type": "law",
            "authority_rank": 1,
        })
        packet = self.env["l10n_am.ai.source.approval.packet"].create({
            "name": "Temporary checklist source approval",
            "source_id": source.id,
            "owner_approval_status": "approved",
            "legal_review_status": "approved",
            "robots_review_status": "not_required",
            "storage_policy": "snippets",
            "crawl_policy": "approved_limited",
            "index_policy": "approved",
            "max_pages": 25,
            "max_depth": 2,
            "retention_days": 30,
            "pii_policy_status": "approved",
            "copyright_policy_status": "approved",
            "allowed_url_patterns": "https://example.test/checklist-approved-rag-source/*",
        })

        packet.action_evaluate_packet()
        packet.action_apply_to_source()
        self.env.flush_all()

        row = self.env["l10n_am.ai.rag.ingestion.checklist.line"].search([
            ("source_id", "=", source.id),
        ])

        self.assertEqual(len(row), 1)
        self.assertTrue(row.safe_to_ingest)
        self.assertEqual(row.packet_state, "applied_to_source")
        self.assertFalse(row.recommended_public_source)
        self.assertFalse(row.metadata_only_owner_approved)
        self.assertEqual(row.recommended_metadata_policy_status, "not_recommended")
        self.assertEqual(row.next_action, "ready_for_ingestion")
        self.assertEqual(row.blocker_count, 0)
        self.assertTrue(row.source_write_applied)
        self.assertTrue(row.crawl_allowed)
        self.assertTrue(row.index_allowed)
        self.assertFalse(row.crawl_attempted)
        self.assertFalse(row.index_attempted)
        self.assertFalse(row.model_calls_attempted)
        self.assertFalse(row.accounting_record_mutation_allowed)
        self.assertFalse(row.journal_posting_allowed)
        self.assertFalse(row.filing_submission_allowed)

    def test_checklist_lines_are_read_only(self):
        row = self.env["l10n_am.ai.rag.ingestion.checklist.line"].search([], limit=1)
        self.assertTrue(row)

        with self.assertRaises(UserError):
            row.write({"name": "Changed"})
        with self.assertRaises(UserError):
            row.unlink()
        with self.assertRaises(UserError):
            self.env["l10n_am.ai.rag.ingestion.checklist.line"].create({
                "name": "Manual checklist line",
            })
