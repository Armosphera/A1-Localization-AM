from odoo import api, models


class ResLang(models.Model):
    _inherit = "res.lang"

    @api.model
    def _a1_ensure_armenian_language(self):
        language = self.with_context(active_test=False).search([("code", "=", "hy_AM")], limit=1)
        values = {
            "name": "Armenian / Հայերեն",
            "iso_code": "hy",
            "url_code": "hy",
            "active": True,
            "direction": "ltr",
            "date_format": "%d.%m.%Y",
            "time_format": "%H:%M:%S",
            "week_start": "1",
            "grouping": "[3,0]",
            "decimal_point": ",",
            "thousands_sep": "\u00a0",
        }
        if language:
            language.write(values)
        else:
            language = self.create({"code": "hy_AM", **values})
        for code in ("en_US", "ru_RU"):
            product_language = self.with_context(active_test=False).search(
                [("code", "=", code)],
                limit=1,
            )
            if not product_language:
                raise RuntimeError(f"Required A1 Suite language is unavailable: {code}")
            if not product_language.active:
                product_language.write({"active": True})
        return language.id
