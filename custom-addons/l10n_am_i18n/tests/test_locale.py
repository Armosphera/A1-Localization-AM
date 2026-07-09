# Part of A1 Suite by Odoo — Armenian locale tests.
#
# Acceptance criteria from the Track-1 spec:
#   - hy_AM locale is registered in res.lang
#   - default date format is DD.MM.YYYY
#   - decimal point is "." and thousands sep is ","
#
# Tests are tagged post_install because locale registration happens
# during module upgrade and we need the base data to be loaded.

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_i18n")
class TestArmenianLocale(TransactionCase):
    """Verify the hy_AM locale row is present and well-formed."""

    def _get_lang(self):
        lang = self.env["res.lang"].search(
            [("code", "=", "hy_AM"), ("iso_code", "=", "hy_AM")], limit=1
        )
        self.assertTrue(lang, "hy_AM locale not registered by l10n_am_i18n")
        return lang

    def test_hy_am_locale_registered(self):
        lang = self._get_lang()
        # Active by default so users can pick it.
        self.assertTrue(lang.active)

    def test_default_date_format_dd_mm_yyyy(self):
        lang = self._get_lang()
        self.assertEqual(lang.date_format, "%d.%m.%Y")

    def test_decimal_point_dot_thousands_sep_comma(self):
        lang = self._get_lang()
        self.assertEqual(lang.decimal_point, ".")
        self.assertEqual(lang.thousands_sep, ",")

    def test_direction_is_ltr(self):
        # Armenian is LTR — guard against an accidental flip if the CSV
        # gets re-edited.
        lang = self._get_lang()
        self.assertEqual(lang.direction, "ltr")
