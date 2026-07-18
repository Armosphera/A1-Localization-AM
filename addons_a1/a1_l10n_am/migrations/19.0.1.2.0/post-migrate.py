"""Activate the A1 Suite Armenian, English, and Russian language baseline."""

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["res.lang"]._a1_ensure_armenian_language()
