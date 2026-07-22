from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install", "a1_install")
class TestA1ArmenianLanguage(TransactionCase):
    def test_armenian_english_and_russian_are_the_default_active_languages(self):
        languages = self.env["res.lang"].with_context(active_test=False).search(
            [("code", "in", ["hy_AM", "en_US", "ru_RU"])]
        )

        self.assertEqual(set(languages.mapped("code")), {"hy_AM", "en_US", "ru_RU"})
        self.assertTrue(all(languages.mapped("active")))
        active_codes = self.env["res.lang"].search([], order="name").mapped("code")
        self.assertEqual(active_codes[:3], ["hy_AM", "en_US", "ru_RU"])

    def test_armenian_locale_is_active_and_release_controlled(self):
        language = self.env["res.lang"].with_context(active_test=False).search([("code", "=", "hy_AM")])

        self.assertEqual(len(language), 1)
        self.assertTrue(language.active)
        self.assertEqual(language.iso_code, "hy")
        self.assertEqual(language.url_code, "hy")
        self.assertEqual(language.direction, "ltr")
        self.assertEqual(language.date_format, "%d.%m.%Y")
        self.assertEqual(language.time_format, "%H:%M:%S")
        self.assertEqual(language.week_start, "1")
        self.assertEqual(language.grouping, "[3,0]")
        self.assertEqual(language.decimal_point, ",")
        self.assertEqual(language.thousands_sep, "\u00a0")

    def test_armenian_translation_is_loaded_for_locale_model(self):
        language_model = self.env.ref("base.model_res_lang").with_context(lang="hy_AM")

        self.assertEqual(language_model.name, "Լեզուներ")

    def test_english_and_russian_runtime_catalogs_are_selectable(self):
        language_model = self.env.ref("base.model_res_lang")

        self.assertEqual(language_model.with_context(lang="en_US").name, "Languages")
        self.assertEqual(language_model.with_context(lang="ru_RU").name, "Языки")
