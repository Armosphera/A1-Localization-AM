from unittest.mock import patch

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged

from ..services.gateway_client import GatewayUnavailable


class FakeGatewayClient:
    calls = []

    def call(self, capability, payload, *, company_id, actor_id, role, channel="odoo"):
        self.calls.append((capability, payload, company_id, actor_id, role, channel))
        if capability == "copilot.status":
            data = {
                "ready": True,
                "legal_available": True,
                "armsoft_available": True,
                "model_required": False,
                "model_used": False,
                "external_channels": [],
            }
        elif capability == "legal.answer":
            data = {
                "refusal": False,
                "conclusion": "Grounded answer",
                "citations": [
                    {
                        "title": "Official act",
                        "source_url": "https://www.arlis.am/example",
                        "authority": "ARLIS",
                        "status": "active",
                    }
                ],
            }
        elif capability == "task.armsoft_sync":
            data = {
                "request_id": "sync-001",
                "queued": True,
                "created": True,
                "bulk_fetch_started_inline": False,
            }
        else:
            data = {"records": [], "passed": True}
        return (
            f"request-{len(self.calls)}",
            {
                "schema_version": 1,
                "capability": capability,
                "model_used": False,
                "display_text": "Deterministic response",
                "citations": data.get("citations", []),
                "data": data,
            },
        )


@tagged("post_install", "-at_install", "a1_install")
class TestA1Copilot(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        user_group = cls.env.ref("a1_suite_copilot.group_a1_copilot_user")
        owner_group = cls.env.ref("a1_suite_copilot.group_a1_copilot_owner")
        cls.user = cls.env["res.users"].create(
            {
                "name": "Copilot User",
                "login": "a1_copilot_user",
                "email": "copilot-user@example.invalid",
                "group_ids": [Command.set([user_group.id])],
            }
        )
        cls.owner = cls.env["res.users"].create(
            {
                "name": "Copilot Owner",
                "login": "a1_copilot_owner",
                "email": "copilot-owner@example.invalid",
                "group_ids": [Command.set([owner_group.id])],
            }
        )

    def setUp(self):
        super().setUp()
        FakeGatewayClient.calls = []
        patcher = patch(
            "odoo.addons.a1_suite_copilot.models.copilot.A1CopilotConversation._a1_copilot_client",
            return_value=FakeGatewayClient(),
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_user_gets_model_off_workspace_and_citation_first_answer(self):
        model = self.env["a1.copilot.conversation"].with_user(self.user)
        bootstrap = model.a1_copilot_bootstrap()
        response = model.a1_copilot_ask(
            bootstrap["conversation"]["id"],
            "legal.answer",
            "What does Armenian tax law require?",
        )

        self.assertFalse(bootstrap["status"]["model_required"])
        self.assertEqual(len(response["messages"]), 2)
        self.assertEqual(response["messages"][1]["citations"][0]["authority"], "ARLIS")
        messages = self.env["a1.copilot.message"].search([("conversation_id", "=", bootstrap["conversation"]["id"])])
        self.assertEqual(len(messages), 2)
        self.assertTrue(all(len(message.content_hash) == 64 for message in messages))
        with self.assertRaises(AccessError):
            messages[0].write({"content": "changed"})
        with self.assertRaises(AccessError):
            messages[0].unlink()

    def test_armsoft_and_sync_tasks_are_owner_only_and_idempotent(self):
        user_model = self.env["a1.copilot.conversation"].with_user(self.user)
        user_conversation = user_model.a1_copilot_bootstrap()["conversation"]
        with self.assertRaises(AccessError):
            user_model.a1_copilot_ask(
                user_conversation["id"],
                "armsoft.sync_status",
                "",
            )

        owner_model = self.env["a1.copilot.conversation"].with_user(self.owner)
        owner_model.a1_copilot_bootstrap()
        first = owner_model.a1_copilot_request_sync(True, "daily-2026-07-17")
        replay = owner_model.a1_copilot_request_sync(True, "daily-2026-07-17")
        self.assertTrue(first["created"])
        self.assertFalse(replay["created"])
        self.assertEqual(first["external_request_id"], "sync-001")
        self.assertEqual(
            len([call for call in FakeGatewayClient.calls if call[0] == "task.armsoft_sync"]),
            1,
        )

    def test_audit_is_value_free_and_conversation_identity_is_immutable(self):
        model = self.env["a1.copilot.conversation"].with_user(self.user)
        bootstrap = model.a1_copilot_bootstrap()
        prompt = "Explain an official tax rule"
        model.a1_copilot_ask(bootstrap["conversation"]["id"], "legal.answer", prompt)
        audit = (
            self.env["a1.copilot.audit.event"]
            .sudo()
            .search(
                [("actor_id", "=", self.user.id), ("capability", "=", "legal.answer")],
                limit=1,
            )
        )
        self.assertTrue(audit)
        self.assertNotIn(prompt, " ".join(audit.mapped("request_hash")))
        self.assertEqual(len(audit.request_hash), 64)
        conversation = self.env["a1.copilot.conversation"].browse(bootstrap["conversation"]["id"]).with_user(self.user)
        with self.assertRaises(AccessError):
            conversation.write({"user_id": self.owner.id})
        with self.assertRaises(AccessError):
            conversation.unlink()

    def test_gateway_unavailability_is_reported_without_relaxing_access(self):
        with patch(
            "odoo.addons.a1_suite_copilot.models.copilot.A1CopilotConversation._a1_copilot_client",
            side_effect=GatewayUnavailable("offline"),
        ):
            status = self.env["a1.copilot.conversation"].with_user(self.user)._a1_copilot_status()
        self.assertFalse(status["available"])
