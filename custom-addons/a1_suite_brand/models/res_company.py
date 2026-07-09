# Part of the A1 Suite by Odoo brand layer.
#
# This module extends `res.company` with branding fields consumed by:
#   * the backend SCSS asset bundle (a1_brand_color_primary / accent become
#     CSS custom properties at runtime),
#   * the login view (a1_logo / a1_mark_image — sourced from
#     web_debranding.icon_url system parameter), and
#   * the report letterhead (a1_document_footer_text appended below the
#     standard Odoo footer).
#
# Defaults are defined here, NOT hardcoded in views, so the SCSS and view
# inheritances can be re-themed without editing XML. This is also the
# boundary the test suite asserts against (see
# ``tests/test_brand.py::test_defaults_come_from_system_parameters``).

from odoo import api, fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    a1_logo = fields.Binary(
        string="A1 Logo",
        attachment=True,
        help="Logo binary shown on the A1 login screen and letterhead. "
             "If empty, the A1 mark in `static/src/img/a1-mark.svg` is used.",
    )
    a1_brand_color_primary = fields.Char(
        string="A1 Brand Color — Primary",
        size=7,
        default="#1E3A3A",
        help="Primary brand color (HEX). Used as `--a1-brand-primary` in CSS.",
    )
    a1_brand_color_accent = fields.Char(
        string="A1 Brand Color — Accent",
        size=7,
        default="#6D28D9",
        help="Accent brand color (HEX). Used as `--a1-brand-accent` in CSS.",
    )
    a1_document_footer_text = fields.Char(
        string="A1 Document Footer",
        default="A1 Suite by Odoo",
        translate=True,
        help="Footer line printed on A1 letterheads. Defaults to "
             "'A1 Suite by Odoo'. Override per-company if needed.",
    )

    @api.model
    def _a1_default_system_parameter(self, key, fallback):
        """Read a default from `ir.config_parameter` when available.

        Lets us move defaults to system parameters without changing the
        field defaults above (the field defaults keep schema migrations
        safe; the SCSS / login view reads from system parameters).
        """
        return (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param(key, fallback)
        )

    @api.model
    def _a1_default_brand_color_primary(self):
        return self._a1_default_system_parameter(
            "a1_suite_brand.color_primary", "#1E3A3A"
        )

    @api.model
    def _a1_default_brand_color_accent(self):
        return self._a1_default_system_parameter(
            "a1_suite_brand.color_accent", "#6D28D9"
        )
