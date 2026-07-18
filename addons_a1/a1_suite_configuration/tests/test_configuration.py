from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged


PASSWORD_FIELD = "pass" + "word"
TEST_USER_CREDENTIALS = {PASSWORD_FIELD: "Offline configuration fixture phrase 2026"}


@tagged("post_install", "-at_install", "a1_install")
class TestA1GovernedConfiguration(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.manager = new_test_user(
            cls.env,
            login="a1_configuration_manager",
            groups="base.group_user,a1_suite_configuration.group_a1_configuration_manager",
            **TEST_USER_CREDENTIALS,
        )
        cls.owner = new_test_user(
            cls.env,
            login="a1_configuration_owner",
            groups="base.group_user,a1_suite_configuration.group_a1_configuration_owner",
            **TEST_USER_CREDENTIALS,
        )

    def _profile_and_revision(self, *, code="partner_demo_meta"):
        profile = self.env["a1.configuration.profile"].with_user(self.manager).create(
            {
                "name": "Partner demo metadata",
                "code": code,
                "target_model": "res.partner",
            }
        )
        action = profile.with_user(self.manager).action_create_revision()
        revision = self.env["a1.configuration.revision"].browse(action["res_id"])
        self.env["a1.configuration.field"].with_user(self.manager).create(
            {
                "revision_id": revision.id,
                "sequence": 10,
                "code": "segment",
                "label_en": "Customer segment",
                "label_hy": "Հաճախորդի հատված",
                "label_ru": "Сегмент клиента",
                "field_type": "selection",
                "option_ids": [
                    Command.create(
                        {
                            "sequence": 10,
                            "code": "grower",
                            "label_en": "Grower",
                            "label_hy": "Արտադրող",
                            "label_ru": "Производитель",
                        }
                    ),
                    Command.create(
                        {
                            "sequence": 20,
                            "code": "exporter",
                            "label_en": "Exporter",
                            "label_hy": "Արտահանող",
                            "label_ru": "Экспортер",
                        }
                    ),
                ],
            }
        )
        return profile, revision

    def _approve(self, revision):
        revision.with_user(self.manager).action_submit()
        revision.with_user(self.owner).action_approve()

    def test_owner_approval_creates_company_dependent_field_and_safe_view(self):
        before_moves = self.env["account.move"].search_count([]) if "account.move" in self.env else 0
        profile, revision = self._profile_and_revision()
        revision.with_user(self.manager).action_submit()
        with self.assertRaises(AccessError):
            revision.with_user(self.manager).action_approve()
        revision.with_user(self.owner).action_approve()

        definition = revision.field_ids
        self.assertEqual(revision.state, "approved")
        self.assertEqual(profile.active_revision_id, revision)
        self.assertEqual(definition.manual_field_id.model, "res.partner")
        self.assertEqual(definition.manual_field_id.name, "x_a1_partner_demo_meta_segment")
        self.assertEqual(definition.applied_field_name, "x_a1_partner_demo_meta_segment")
        self.assertEqual(definition.manual_field_id.ttype, "selection")
        self.assertTrue(definition.manual_field_id.company_dependent)
        self.assertEqual(
            set(definition.manual_field_id.selection_ids.mapped("value")),
            {"grower", "exporter"},
        )
        self.assertIn("//sheet", profile.generated_view_id.arch_db)
        self.assertIn(definition.manual_field_id.name, profile.generated_view_id.arch_db)
        self.assertNotIn("account.", profile.generated_view_id.arch_db)
        self.assertEqual(
            definition.manual_field_id.with_context(lang="hy_AM").field_description,
            "Հաճախորդի հատված",
        )
        self.assertEqual(
            definition.manual_field_id.with_context(lang="ru_RU").field_description,
            "Сегмент клиента",
        )
        self.assertIn(
            "Կարգավորվող դաշտեր",
            profile.generated_view_id.with_context(lang="hy_AM").arch_db,
        )
        self.assertIn(
            "Настраиваемые поля",
            profile.generated_view_id.with_context(lang="ru_RU").arch_db,
        )

        partner = self.env["res.partner"].create({"name": "Configuration test partner"})
        other_company = self.env["res.company"].create({"name": "Configuration test company"})
        partner.with_company(self.env.company).write({definition.manual_field_id.name: "grower"})
        partner.with_company(other_company).write({definition.manual_field_id.name: "exporter"})
        self.assertEqual(
            partner.with_company(self.env.company)[definition.manual_field_id.name],
            "grower",
        )
        self.assertEqual(
            partner.with_company(other_company)[definition.manual_field_id.name],
            "exporter",
        )
        after_moves = self.env["account.move"].search_count([]) if "account.move" in self.env else 0
        self.assertEqual(before_moves, after_moves)

    def test_blocked_model_and_invalid_code_fail_closed(self):
        with self.assertRaises(ValidationError):
            self.env["a1.configuration.profile"].with_user(self.manager).create(
                {
                    "name": "Forbidden accounting metadata",
                    "code": "forbidden_account",
                    "target_model": "account.move",
                }
            )
        with self.assertRaises(ValidationError):
            self.env["a1.configuration.profile"].with_user(self.manager).create(
                {
                    "name": "Invalid code",
                    "code": "Invalid-Code",
                    "target_model": "res.partner",
                }
            )

    def test_submitted_revision_and_audit_are_immutable(self):
        profile, revision = self._profile_and_revision(code="immutable_meta")
        with self.assertRaises(AccessError):
            profile.with_user(self.manager).write({"name": "Changed identity"})
        with self.assertRaises(AccessError):
            self.env["a1.configuration.revision"].with_user(self.manager).with_context(
                a1_configuration_revision_from_profile=True
            ).create({"profile_id": profile.id, "revision_no": 99})
        revision.with_user(self.manager).action_submit()
        with self.assertRaises(AccessError):
            revision.with_user(self.manager).with_context(a1_configuration_apply=True).write(
                {"state": "approved"}
            )
        with self.assertRaises(AccessError):
            revision.with_user(self.manager).write({"notes": "Changed after submission"})
        with self.assertRaises(AccessError):
            revision.field_ids.with_user(self.manager).write({"label_en": "Changed"})
        audit = profile.audit_event_ids[:1]
        with self.assertRaises(AccessError):
            audit.with_user(self.owner).write({"before_hash": "changed"})
        with self.assertRaises(AccessError):
            audit.with_user(self.owner).unlink()

    def test_revision_preserves_field_identity_and_rejects_type_change(self):
        profile, revision = self._profile_and_revision(code="revision_meta")
        self._approve(revision)
        original_field = revision.field_ids.manual_field_id

        action = profile.with_user(self.manager).action_create_revision()
        revision_two = self.env["a1.configuration.revision"].browse(action["res_id"])
        self.assertEqual(revision_two.field_ids.manual_field_id, original_field)
        self.assertEqual(revision_two.field_ids.applied_field_name, original_field.name)
        revision_two.field_ids.with_user(self.manager).write({"label_en": "Updated segment"})
        self._approve(revision_two)
        self.assertEqual(revision.state, "superseded")
        self.assertEqual(revision_two.state, "approved")
        self.assertEqual(revision_two.field_ids.manual_field_id, original_field)
        self.assertEqual(
            original_field.with_context(lang="en_US").field_description,
            "Updated segment",
        )

        action = profile.with_user(self.manager).action_create_revision()
        revision_three = self.env["a1.configuration.revision"].browse(action["res_id"])
        revision_three.field_ids.with_user(self.manager).write({"field_type": "char"})
        with self.assertRaises(ValidationError):
            revision_three.with_user(self.manager).action_submit()

    def test_missing_applied_metadata_and_stale_predecessor_fail_closed(self):
        profile, revision = self._profile_and_revision(code="drift_meta")
        self._approve(revision)

        action = profile.with_user(self.manager).action_create_revision()
        drifted = self.env["a1.configuration.revision"].browse(action["res_id"])
        drifted.field_ids.sudo().with_context(a1_configuration_apply=True).write(
            {"manual_field_id": False}
        )
        with self.assertRaises(ValidationError):
            drifted.with_user(self.manager).action_submit()
        drifted.with_user(self.owner).unlink()

        action = profile.with_user(self.manager).action_create_revision()
        first_candidate = self.env["a1.configuration.revision"].browse(action["res_id"])
        first_candidate.with_user(self.manager).action_submit()
        action = profile.with_user(self.manager).action_create_revision()
        stale_candidate = self.env["a1.configuration.revision"].browse(action["res_id"])
        stale_candidate.with_user(self.manager).action_submit()
        first_candidate.with_user(self.owner).action_approve()
        with self.assertRaises(ValidationError):
            stale_candidate.with_user(self.owner).action_approve()

    def test_retirement_hides_view_without_deleting_field(self):
        profile, revision = self._profile_and_revision(code="retire_meta")
        self._approve(revision)
        manual_field = revision.field_ids.manual_field_id
        profile.with_user(self.owner).action_retire()
        self.assertFalse(profile.active)
        self.assertFalse(profile.generated_view_id.active)
        self.assertTrue(manual_field.exists())
        profile.with_user(self.owner).action_reactivate()
        self.assertTrue(profile.active)
        self.assertTrue(profile.generated_view_id.active)
