from odoo import _, fields, models
from odoo.exceptions import UserError


class ArmeniaExternalFilePairImportWizard(models.TransientModel):
    _name = "l10n_am.external.file.pair.import.wizard"
    _description = "Armenia External TB/GL Pair Import Wizard"

    profile_id = fields.Many2one("l10n_am.external.source.profile", required=True)
    private_export_receipt_id = fields.Many2one(
        "l10n_am.external.private.export.receipt",
        readonly=True,
    )
    period_start = fields.Date(required=True)
    period_end = fields.Date(required=True)
    delimiter = fields.Selection(
        [
            ("auto", "Auto"),
            ("comma", "Comma"),
            ("semicolon", "Semicolon"),
            ("tab", "Tab"),
        ],
        required=True,
        default="auto",
    )
    trial_balance_file = fields.Binary(required=True)
    trial_balance_file_name = fields.Char(required=True)
    general_ledger_file = fields.Binary(required=True)
    general_ledger_file_name = fields.Char(required=True)
    safety_message = fields.Text(
        readonly=True,
        default=lambda self: _(
            "Creates draft read-only review batches only. Does not confirm batches, publish reports, "
            "clear freshness, post journals, call external services, or call AI models."
        ),
    )

    def action_import_pair_for_review(self):
        self.ensure_one()
        self._validate_inputs()
        Batch = self.env["l10n_am.external.import.batch"]
        pair_import_group_key = self._pair_import_group_key()
        with self.env.cr.savepoint():
            trial_balance_wizard = self.env["l10n_am.external.trial.balance.import.wizard"].create(
                self._single_import_values("trial_balance")
            )
            general_ledger_wizard = self.env["l10n_am.external.general.ledger.import.wizard"].create(
                self._single_import_values("general_ledger")
            )
            trial_balance_action = trial_balance_wizard.action_import_trial_balance()
            general_ledger_action = general_ledger_wizard.action_import_general_ledger()
            trial_balance_batch = Batch.browse(trial_balance_action["res_id"])
            general_ledger_batch = Batch.browse(general_ledger_action["res_id"])
            if self.private_export_receipt_id:
                (trial_balance_batch | general_ledger_batch).write({
                    "private_export_receipt_id": self.private_export_receipt_id.id,
                    "pair_import_group_key": pair_import_group_key,
                })
            trial_balance_wizard.unlink()
            general_ledger_wizard.unlink()

        self.write({
            "trial_balance_file": False,
            "general_ledger_file": False,
        })
        return {
            "type": "ir.actions.act_window",
            "name": _("External TB/GL Review Batches"),
            "res_model": "l10n_am.external.import.batch",
            "view_mode": "list,form",
            "domain": [("id", "in", [trial_balance_batch.id, general_ledger_batch.id])],
            "context": {
                "search_default_profile_id": self.profile_id.id,
                "default_profile_id": self.profile_id.id,
            },
            "target": "current",
        }

    def _validate_inputs(self):
        self.ensure_one()
        if self.profile_id.import_mode != "both":
            raise UserError(_("Paired TB/GL import requires a source profile with import mode set to both."))
        if self.private_export_receipt_id:
            receipt = self.private_export_receipt_id
            if receipt.profile_id != self.profile_id:
                raise UserError(_("The private export receipt must belong to the selected source profile."))
            if not receipt.can_proceed_to_guarded_import_review:
                raise UserError(_("The private export pair is not ready for guarded import review yet."))
            if not receipt.odoo_pair_preflight_ready:
                raise UserError(_("The Odoo TB/GL pair preflight is not ready for this private export receipt yet."))
            if receipt.next_action_code != "run_guarded_pair_import":
                raise UserError(_("This private export receipt is not waiting for guarded pair import review."))
        if self.period_start > self.period_end:
            raise UserError(_("The period start must be on or before the period end."))
        self.profile_id._ensure_manual_import_allowed("trial_balance")
        self.profile_id._ensure_manual_import_allowed("general_ledger")

    def _pair_import_group_key(self):
        self.ensure_one()
        if not self.private_export_receipt_id:
            return False
        timestamp = fields.Datetime.to_string(fields.Datetime.now()).replace(" ", "T")
        return "private-receipt-%s-%s" % (self.private_export_receipt_id.id, timestamp)

    def _single_import_values(self, import_kind):
        self.ensure_one()
        if import_kind == "trial_balance":
            return {
                "profile_id": self.profile_id.id,
                "period_start": self.period_start,
                "period_end": self.period_end,
                "delimiter": self.delimiter,
                "source_file": self.trial_balance_file,
                "source_file_name": self.trial_balance_file_name,
            }
        return {
            "profile_id": self.profile_id.id,
            "period_start": self.period_start,
            "period_end": self.period_end,
            "delimiter": self.delimiter,
            "source_file": self.general_ledger_file,
            "source_file_name": self.general_ledger_file_name,
        }
