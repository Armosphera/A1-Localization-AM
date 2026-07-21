"""Seal historical Armsoft evidence and bind deterministic legacy issues."""

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    errors = env["a1.armsoft.import.error"].search([])
    errors._bind_legacy_identity()

    batches = env["a1.armsoft.import.batch"].search([], order="id")
    for batch in batches:
        if not batch.evidence_hash:
            batch._seal_evidence(migration=True)
