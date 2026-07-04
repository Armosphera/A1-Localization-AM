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


def _domain_key(url):
    value = (url or "").rstrip("/").lower()
    for prefix in ("https://", "http://"):
        if value.startswith(prefix):
            value = value[len(prefix):]
            break
    value = value.split("/", 1)[0]
    if value.startswith("www."):
        value = value[4:]
    return value


@tagged("post_install", "-at_install", "l10n_am_ai")
class TestArmeniaAISourceApprovalPackets(TransactionCase):
    """Verify RAG source approval packets stay explicit and side-effect free."""

    def test_seeded_source_approval_packets_block_without_side_effects(self):
        Packet = self.env["l10n_am.ai.source.approval.packet"]
        packets = Packet.search([("source_id.url", "in", RECOMMENDED_SOURCE_URL_VARIANTS)])
        self.assertEqual(len(packets), 4)
        self.assertEqual(
            {_domain_key(packet.source_id.url) for packet in packets},
            {"arlis.am", "petekamutner.am", "datalex.am", "accountant.am"},
        )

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
            if packet.owner_approval_status == "approved":
                self.assertNotIn("owner approval", packet.approval_blockers)
                self.assertIn("legal review", packet.approval_blockers)
            else:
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

    def test_recommended_metadata_only_owner_approval_keeps_sources_blocked(self):
        Packet = self.env["l10n_am.ai.source.approval.packet"]
        packets = Packet.search([("source_id.url", "in", RECOMMENDED_SOURCE_URL_VARIANTS)])
        self.assertEqual(len(packets), 4)

        action = Packet.action_record_recommended_metadata_only_owner_approval_for_sources()
        self.assertEqual(action["res_model"], "l10n_am.ai.source.approval.packet")
        self.assertEqual(set(action["domain"][0][2]), set(packets.ids))

        packets.invalidate_recordset()
        packets.action_evaluate_packet()

        for packet in packets:
            self.assertEqual(packet.owner_approval_status, "approved")
            self.assertEqual(packet.state, "blocked")
            self.assertIn("legal review", packet.approval_blockers)
            self.assertIn("metadata-only", packet.approval_blockers)
            self.assertIn("crawl policy is disabled", packet.approval_blockers)
            self.assertIn("index policy is disabled", packet.approval_blockers)
            self.assertEqual(packet.storage_policy, "metadata_only")
            self.assertEqual(packet.crawl_policy, "disabled")
            self.assertEqual(packet.index_policy, "disabled")
            self.assertFalse(packet.source_write_applied)
            self.assertEqual(packet.source_id.approval_status, "pending")
            self.assertFalse(packet.source_id.crawl_allowed)
            self.assertFalse(packet.source_id.index_allowed)
            self.assertFalse(packet.crawl_attempted)
            self.assertFalse(packet.index_attempted)
            self.assertFalse(packet.model_calls_attempted)
            self.assertFalse(packet.credentials_stored)
            self.assertFalse(packet.accounting_record_mutation_allowed)
            self.assertFalse(packet.journal_posting_allowed)
            self.assertFalse(packet.filing_submission_allowed)
            with self.assertRaises(UserError):
                packet.action_apply_to_source()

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
