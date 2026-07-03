# Part of l10n_am_demo. See LICENSE for copyright/license details.
#
# End-to-end demo run.
#
# A `l10n_am.demo.run` record captures one complete cross-module
# exercise. It does NOT mutate any data outside the demo run; it
# READS from the l10n_am_external_finance, l10n_am_bank_import,
# l10n_am_tax, and l10n_am_einvoice modules to assert that an end-to-end
# flow can be observed.
#
# The companion wizard `l10n_am.demo.run.wizard` triggers the exercise
# in Odoo and persists a record of which steps succeeded.

import logging
import hashlib
import json
from pathlib import Path

from odoo import _, fields, models
from odoo.modules.module import get_module_path


_logger = logging.getLogger(__name__)


_DEMO_STATE = [
    ("draft", "Draft"),
    ("in_progress", "In progress"),
    ("succeeded", "Succeeded"),
    ("partial", "Partial"),
    ("failed", "Failed"),
]


class ArmeniaDemoRun(models.Model):
    _name = "l10n_am.demo.run"
    _description = "Armenia End-to-End Demo Run"
    _order = "started_at desc, id desc"

    name = fields.Char(required=True, default=lambda self: _("Armenia end-to-end demo"))
    state = fields.Selection(
        _DEMO_STATE, default="draft", required=True, index=True,
    )
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company,
    )
    started_at = fields.Datetime(default=fields.Datetime.now, required=True)
    finished_at = fields.Datetime(readonly=True)
    notes = fields.Text()

    # Module-completion flags. Each is set when the corresponding step
    # in the cross-module flow succeeded.
    chart_loaded = fields.Boolean(default=False, readonly=True)
    trial_balance_imported = fields.Boolean(default=False, readonly=True)
    bank_statement_imported = fields.Boolean(default=False, readonly=True)
    tax_return_computed = fields.Boolean(default=False, readonly=True)
    e_invoice_generated = fields.Boolean(default=False, readonly=True)
    ai_copilot_blocked_default = fields.Boolean(default=False, readonly=True)

    # Audit trail
    step_results_json = fields.Text(readonly=True)
    fixture_checksum = fields.Char(readonly=True, index=True)
    result_message = fields.Text(readonly=True)

    def action_record_step(self, step, success, message):
        """Append a step result to the JSON audit trail.

        Steps: chart_loaded, trial_balance_imported, bank_statement_imported,
        tax_return_computed, e_invoice_generated, ai_copilot_blocked_default.
        """
        for record in self:
            trail = []
            if record.step_results_json:
                try:
                    trail = json.loads(record.step_results_json)
                except (ValueError, TypeError):
                    trail = []
            trail.append({
                "step": step,
                "success": success,
                "message": message,
            })
            record.write({
                "step_results_json": json.dumps(trail, indent=2),
                step: success,
            })
        return True

    def action_finalize(self, state, result_message):
        for record in self:
            record.write({
                "state": state,
                "result_message": result_message,
                "finished_at": fields.Datetime.now(),
            })
        return True

    def action_load_fixtures(self):
        """Compute the checksum of the bundled sample data files.

        Bundled fixtures (under ``l10n_am_demo/data/``):
          * ``sample_camt_052.xml``         — bank statement
          * ``sample_trial_balance.csv``    — TB import
          * ``sample_mt940.txt``            — SWIFT statement
          * ``sample_invoice_data.json``    — customer invoice
        """
        for record in self:
            base = Path(get_module_path("l10n_am_demo")) / "data"
            checksum = hashlib.sha256()
            for name in (
                "sample_camt_052.xml",
                "sample_trial_balance.csv",
                "sample_mt940.txt",
                "sample_invoice_data.json",
            ):
                path = base / name
                if path.exists():
                    checksum.update(path.read_bytes())
            record.write({
                "fixture_checksum": checksum.hexdigest(),
                "name": record.name + " (fixtures: %s)" % checksum.hexdigest()[:12],
            })
        return True
