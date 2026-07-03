from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_ai")
class TestArmeniaAISourceApprovalPackets(TransactionCase):
    """Verify RAG source approval packets stay explicit and side-effect free."""

    def test_seeded_source_approval_packets_block_without_side_effects(self):
        Packet = self.env["l10n_am.ai.source.approval.packet"]
        source_urls = {
            "https://www.arlis.am",
            "https://www.petekamutner.am",
            "https://www.datalex.am",
            "https://www.accountant.am",
        }
        packets = Packet.search([("source_id.url", "in", list(source_urls))])
        self.assertEqual(len(packets), 4)

        before = {
            packet.source_id.id: (
                packet.source_id.approval_status,
                packet.source_id.robots_review_status,
                packet.source_id.storage_policy,
                packet.source_id.crawl_allowed,
                packet.source_id.index_allowed,
            )
            for packet in packets
        }

        packets.action_evaluate_packet()

        for packet in packets:
            self.assertEqual(packet.state, "blocked")
            self.assertIn("owner approval", packet.approval_blockers)
            self.assertFalse(packet.source_write_applied)
            self.assertFalse(packet.crawl_attempted)
            self.assertFalse(packet.index_attempted)
            self.assertFalse(packet.model_calls_attempted)
            self.assertFalse(packet.credentials_stored)
            self.assertFalse(packet.accounting_record_mutation_allowed)
            self.assertFalse(packet.journal_posting_allowed)
            self.assertFalse(packet.filing_submission_allowed)
            with self.assertRaises(UserError):
                packet.action_apply_to_source()

        after = {
            packet.source_id.id: (
                packet.source_id.approval_status,
                packet.source_id.robots_review_status,
                packet.source_id.storage_policy,
                packet.source_id.crawl_allowed,
                packet.source_id.index_allowed,
            )
            for packet in packets
        }
        self.assertEqual(after, before)

    def test_ready_packet_applies_source_metadata_only(self):
        source = self.env["l10n_am.ai.source"].create({
            "name": "Temporary approved RAG source",
            "url": "https://example.test/approved-rag-source",
            "source_type": "law",
            "authority_rank": 1,
        })
        packet = self.env["l10n_am.ai.source.approval.packet"].create({
            "name": "Temporary ready source approval",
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
            "allowed_url_patterns": "https://example.test/approved-rag-source/*",
        })

        packet.action_evaluate_packet()
        self.assertEqual(packet.state, "ready_for_source_update")

        packet.action_apply_to_source()
        self.assertEqual(packet.state, "applied_to_source")
        self.assertTrue(packet.source_write_applied)
        self.assertEqual(source.approval_status, "approved")
        self.assertEqual(source.robots_review_status, "not_required")
        self.assertEqual(source.storage_policy, "snippets")
        self.assertTrue(source.crawl_allowed)
        self.assertTrue(source.index_allowed)
        self.assertEqual(source.readiness_status, "ready")
        self.assertFalse(packet.crawl_attempted)
        self.assertFalse(packet.index_attempted)
        self.assertFalse(packet.model_calls_attempted)
        self.assertFalse(packet.credentials_stored)
        self.assertFalse(packet.accounting_record_mutation_allowed)
        self.assertFalse(packet.journal_posting_allowed)
        self.assertFalse(packet.filing_submission_allowed)
