# Part of l10n_am_release. See LICENSE for copyright/license details.
#
# Release manifest + project health tests.
#
# These tests run against the on-disk filesystem (no Odoo fixture needed
# beyond the standard install). They verify:
#   * The release snapshot wizard creates a `l10n_am.release` record.
#   * `action_recompute` discovers installed `l10n_am*` modules and
#     populates one line per module with non-zero file_count,
#     python_loc, test_count, manifest version, and alignment state.
#   * The non-mutation invariant: running snapshot twice does not
#     create additional `account.move` rows.

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_release")
class TestReleaseSnapshot(TransactionCase):
    """Smoke tests for the release manifest."""

    def test_snapshot_wizard_creates_release(self):
        before_moves = self.env["account.move"].search_count([])
        before_accounts = self.env["account.account"].search_count([])
        wizard = self.env["l10n_am.release.snapshot.wizard"].create({
            "name": "v0.1.0 release test",
            "version": "0.1.0",
        })
        action = wizard.action_run()
        release = self.env["l10n_am.release"].browse(action["res_id"])
        self.assertTrue(release.exists())
        self.assertEqual(release.version, "0.1.0")

    def test_recompute_discovers_l10n_am_modules(self):
        wizard = self.env["l10n_am.release.snapshot.wizard"].create({
            "name": "module discovery test",
            "version": "0.1.0",
        })
        action = wizard.action_run()
        release = self.env["l10n_am.release"].browse(action["res_id"])
        release.action_recompute()
        line_modules = set(release.line_ids.mapped("module_name"))
        # At minimum, the Armenia custom module suite should be present.
        expected = {
            "l10n_am", "l10n_am_external_finance", "l10n_am_ai",
            "l10n_am_bank_import", "l10n_am_tax", "l10n_am_einvoice",
            "l10n_am_release",
        }
        missing = expected - line_modules
        self.assertFalse(
            missing,
            "Module discovery missed: %s. Found: %s" % (
                sorted(missing), sorted(line_modules)
            ),
        )
        # Each line should have non-zero counts (any real module has >0).
        for line in release.line_ids:
            self.assertGreater(
                line.file_count, 0,
                "Module %s has file_count=0; is the path resolved correctly?" % line.module_name,
            )
            self.assertTrue(line.manifest_version)
            self.assertEqual(line.state, "aligned", line.module_name)

    def test_snapshot_does_not_create_accounting_records(self):
        before_moves = self.env["account.move"].search_count([])
        before_accounts = self.env["account.account"].search_count([])
        wizard = self.env["l10n_am.release.snapshot.wizard"].create({
            "name": "non-mutation test",
            "version": "0.1.0",
        })
        wizard.action_run()
        self.assertEqual(
            self.env["account.move"].search_count([]), before_moves,
        )
        self.assertEqual(
            self.env["account.account"].search_count([]), before_accounts,
        )
        release = self.env["l10n_am.release"].search([], order="snapshot_at desc, id desc", limit=1)
        self.assertEqual(release.account_move_count_delta, 0)
        self.assertEqual(release.account_account_count_delta, 0)
        self.assertEqual(release.account_tax_count_delta, 0)

    def test_release_totals_aggregate_correctly(self):
        wizard = self.env["l10n_am.release.snapshot.wizard"].create({
            "name": "totals test",
            "version": "0.1.0",
        })
        action = wizard.action_run()
        release = self.env["l10n_am.release"].browse(action["res_id"])
        # module_count == number of lines
        self.assertEqual(release.module_count, len(release.line_ids))
        # test_count_total == sum of line test_counts
        self.assertEqual(
            release.test_count_total,
            sum(release.line_ids.mapped("test_count")),
        )
        # source_file_count == sum of line file_counts
        self.assertEqual(
            release.source_file_count,
            sum(release.line_ids.mapped("file_count")),
        )
        self.assertEqual(
            release.version_aligned_count,
            len(release.line_ids.filtered(lambda line: line.state == "aligned")),
        )
        self.assertEqual(release.version_mismatch_count, 0)
        self.assertEqual(release.missing_filesystem_count, 0)

    def test_scan_module_handles_unknown_module(self):
        from odoo.addons.l10n_am_release.models.release import ArmeniaRelease
        file_count, python_loc, test_count, manifest_version = ArmeniaRelease._scan_module(
            "this_module_does_not_exist_anywhere"
        )
        self.assertIsNone(file_count)
        self.assertIsNone(python_loc)
        self.assertIsNone(test_count)
        self.assertIsNone(manifest_version)

    def test_state_transitions(self):
        wizard = self.env["l10n_am.release.snapshot.wizard"].create({
            "name": "state test",
            "version": "0.1.0",
        })
        action = wizard.action_run()
        release = self.env["l10n_am.release"].browse(action["res_id"])
        self.assertEqual(release.state, "draft")
        release.action_mark_ready()
        self.assertEqual(release.state, "ready_for_review")
        release.action_mark_shipped()
        self.assertEqual(release.state, "shipped")
        # Shipped is terminal
        release.action_mark_blocked()
        self.assertEqual(release.state, "shipped")
