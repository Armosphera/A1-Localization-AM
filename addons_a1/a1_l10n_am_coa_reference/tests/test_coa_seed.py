from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install", "a1_install")
class TestA1CoaSeed(TransactionCase):
    def test_active_coa_version_and_classes_exist(self):
        version = self.env["a1.coa.version"].search([("is_active", "=", True)], limit=1)
        self.assertTrue(version, "An active Armenian COA reference version must be loaded")
        classes = self.env["a1.coa.account"].search([("version_id", "=", version.id)]).mapped("class_code")
        self.assertEqual(set(classes), set(str(i) for i in range(1, 10)))

    def test_armenian_coa_action_translation_is_loaded(self):
        action = self.env.ref(
            "a1_l10n_am_coa_reference.a1_coa_account_action"
        ).with_context(lang="hy_AM")

        self.assertEqual(action.name, "A1 պաշտոնական հաշվային պլանի տեղեկատու")
