# Part of l10n_am_demo. See LICENSE for copyright/license details.
#
# End-to-end demo run tests.
#
# The fixture checksum is the simplest invariant: bundled data
# files should hash to a stable value. The wizard's cross-module
# exercise tests live in `l10n_am_external_finance/tests/test_integration.py`
# and are not duplicated here; this module's tests focus on the demo
# infrastructure itself.

import json

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_demo")
class TestDemoRun(TransactionCase):
    """Smoke tests for the demo infrastructure."""

    def test_fixture_checksum_is_deterministic(self):
        run = self.env["l10n_am.demo.run"].create({
            "name": "checksum test",
        })
        run.action_load_fixtures()
        self.assertTrue(
            run.fixture_checksum,
            "Fixture checksum should be populated after action_load_fixtures",
        )
        # Re-run; checksum must be identical (no I/O drift).
        first = run.fixture_checksum
        run.action_load_fixtures()
        self.assertEqual(run.fixture_checksum, first)

    def test_record_step_appends_to_audit_trail(self):
        run = self.env["l10n_am.demo.run"].create({
            "name": "step trail test",
        })
        run.action_record_step("chart_loaded", True, "test message 1")
        run.action_record_step("trial_balance_imported", False, "test message 2")
        trail = json.loads(run.step_results_json)
        self.assertEqual(len(trail), 2)
        self.assertEqual(trail[0]["step"], "chart_loaded")
        self.assertTrue(trail[0]["success"])
        self.assertFalse(trail[1]["success"])
        # The corresponding flag fields were also written.
        self.assertTrue(run.chart_loaded)
        self.assertFalse(run.trial_balance_imported)

    def test_finalize_writes_state_and_message(self):
        run = self.env["l10n_am.demo.run"].create({
            "name": "finalize test",
        })
        run.action_finalize("succeeded", "all good")
        self.assertEqual(run.state, "succeeded")
        self.assertEqual(run.result_message, "all good")
        self.assertTrue(run.finished_at)

    def test_wizard_persists_demo_run(self):
        before_moves = self.env["account.move"].search_count([])
        before_accounts = self.env["account.account"].search_count([])
        wizard = self.env["l10n_am.demo.run.wizard"].create({
            "name": "wizard persist test",
        })
        action = wizard.action_run()
        run = self.env["l10n_am.demo.run"].browse(action["res_id"])
        self.assertTrue(run.exists())
        # State can be succeeded or partial depending on whether the
        # Armenian chart is loaded in this deployment.
        self.assertIn(run.state, ("succeeded", "partial"))
        self.assertTrue(run.fixture_checksum)
        # Non-mutation invariant.
        self.assertEqual(
            self.env["account.move"].search_count([]), before_moves,
        )
        self.assertEqual(
            self.env["account.account"].search_count([]), before_accounts,
        )
