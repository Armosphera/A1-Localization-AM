from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "a1_install")
class TestA1VoiceReceptionist(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        user_group = cls.env.ref("a1_suite_copilot.group_a1_copilot_user")
        owner_group = cls.env.ref("a1_suite_copilot.group_a1_copilot_owner")
        gateway_group = cls.env.ref("a1_suite_copilot.group_a1_voice_gateway")
        cls.user = cls.env["res.users"].create(
            {
                "name": "Voice User",
                "login": "a1_voice_user",
                "email": "voice-user@example.invalid",
                "group_ids": [Command.set([user_group.id])],
            }
        )
        cls.owner = cls.env["res.users"].create(
            {
                "name": "Voice Owner",
                "login": "a1_voice_owner",
                "email": "voice-owner@example.invalid",
                "group_ids": [Command.set([owner_group.id])],
            }
        )
        cls.gateway = cls.env["res.users"].create(
            {
                "name": "Voice Gateway",
                "login": "a1_voice_gateway",
                "email": "voice-gateway@example.invalid",
                "group_ids": [Command.set([gateway_group.id])],
            }
        )

    def test_only_owner_configures_evaluation_profiles(self):
        profiles = self.env["a1.voice.receptionist.profile"]
        with self.assertRaises(AccessError):
            profiles.with_user(self.user).create({"name": "Denied"})

        with self.assertRaises(ValidationError):
            profiles.with_user(self.owner).create(
                {
                    "name": "Cloud without opt-in",
                    "provider_route": "gemini_live",
                    "state": "evaluation",
                }
            )

        profile = profiles.with_user(self.owner).create(
            {
                "name": "Local Armenian evaluation",
                "provider_route": "a1_sovereign",
                "state": "evaluation",
            }
        )
        self.assertFalse(profile.raw_audio_retention)
        self.assertEqual(
            profile.selection_sha256,
            "3e35773e0c9916c6e7d55c7668666e1ec1bf501160e822513a13aa2aea2d100d",
        )
        self.assertNotIn("certified", dict(profile._fields["state"].selection))
        with self.assertRaises(AccessError):
            profile.write({"selection_sha256": "f" * 64})
        with self.assertRaises(AccessError):
            profile.unlink()

    def test_gateway_only_sessions_keep_digest_only_evidence(self):
        profile = self.env["a1.voice.receptionist.profile"].with_user(self.owner).create(
            {"name": "Public reception"}
        )
        sessions = self.env["a1.voice.receptionist.session"].with_user(self.gateway)
        values = {
            "session_key": "voice-session-001",
            "profile_id": profile.id,
            "channel": "web",
            "language": "hy",
            "caller_hash": "a" * 64,
            "transcript_digest": "b" * 64,
        }
        with self.assertRaises(AccessError):
            sessions.create(values)
        with self.assertRaises(AccessError):
            sessions.with_user(self.owner).with_context(a1_voice_receptionist_ingress=True).create(values)
        session = sessions.with_context(a1_voice_receptionist_ingress=True).create(values)
        self.assertNotIn("transcript_text", session._fields)
        self.assertNotIn("audio", session._fields)
        with self.assertRaises(AccessError):
            session.with_context(a1_voice_receptionist_ingress=False).write({"state": "completed"})
        session.with_context(a1_voice_receptionist_ingress=True).write({"state": "completed"})
        with self.assertRaises(AccessError):
            session.unlink()

    def test_accounting_and_raw_actions_remain_blocked_at_orm_boundary(self):
        profile = self.env["a1.voice.receptionist.profile"].with_user(self.owner).create(
            {"name": "Owner assistant", "audience": "internal_assistant"}
        )
        session = (
            self.env["a1.voice.receptionist.session"]
            .with_user(self.gateway)
            .with_context(a1_voice_receptionist_ingress=True)
            .create(
                {
                    "session_key": "voice-session-002",
                    "profile_id": profile.id,
                    "channel": "odoo",
                    "language": "hy",
                }
            )
        )
        actions = (
            self.env["a1.voice.receptionist.action"]
            .with_user(self.gateway)
            .with_context(a1_voice_receptionist_ingress=True)
        )
        with self.assertRaises(AccessError):
            actions.create(
                {
                    "session_id": session.id,
                    "action_key": "action-001",
                    "capability": "account.move.create",
                    "idempotency_key": "action-key-001",
                    "payload_digest": "c" * 64,
                    "state": "ready_to_enqueue",
                }
            )

        action = actions.create(
            {
                "session_id": session.id,
                "action_key": "action-002",
                "capability": "armsoft.sync_status",
                "idempotency_key": "action-key-002",
                "payload_digest": "d" * 64,
                "state": "ready_to_enqueue",
            }
        )
        with self.assertRaises(AccessError):
            action.write({"state": "completed"})
        action.with_context(a1_voice_receptionist_executor=True).write(
            {"state": "completed", "result_digest": "e" * 64}
        )
        self.assertEqual(action.state, "completed")
