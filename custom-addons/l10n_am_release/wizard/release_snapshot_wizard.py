# Part of l10n_am_release. See LICENSE for copyright/license details.
#
# Release snapshot wizard.
#
# Operator runs this to take a fresh snapshot of the project. The
# wizard calls ``ArmeniaRelease.action_recompute`` which:
#   1. Discovers all installed `l10n_am*` modules.
#   2. For each, reads the manifest version and counts files / Python
#      LOC / test method count.
#   3. Writes one ``l10n_am.release.line`` per module.
#   4. Computes totals on the parent ``l10n_am.release``.

from odoo import _, fields, models


class ArmeniaReleaseSnapshotWizard(models.TransientModel):
    _name = "l10n_am.release.snapshot.wizard"
    _description = "Armenia Project Release Snapshot Wizard"

    name = fields.Char(default="Armenia project release")
    version = fields.Char(default="0.1.0")
    notes = fields.Text()

    def action_run(self):
        self.ensure_one()
        release = self.env["l10n_am.release"].create({
            "name": self.name,
            "version": self.version,
            "state": "draft",
            "notes": self.notes,
        })
        release.action_recompute()
        return {
            "type": "ir.actions.act_window",
            "name": _("Project Release"),
            "res_model": "l10n_am.release",
            "res_id": release.id,
            "view_mode": "form",
            "target": "current",
        }
