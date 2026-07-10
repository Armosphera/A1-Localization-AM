from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install", "a1_install")
class TestA1SecurityTranslations(TransactionCase):
    def test_armenian_security_group_translation_is_loaded(self):
        group = self.env.ref(
            "a1_security_lockdown.group_a1_finance_analyst"
        ).with_context(lang="hy_AM")

        self.assertEqual(
            group.name,
            "A1 ֆինանսական վերլուծաբան (միայն ընթերցման)",
        )
