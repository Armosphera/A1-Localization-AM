# Part of l10n_am_external_finance. See LICENSE for copyright/license details.
#
# Phase 2 tests:
#   - financial_ratio view (1 row per (batch_id, ratio_code), reporting-ready only)
#   - finance_dashboard view (1 row per primary source profile)
#   - daily import checklist view (1 operator row per source-of-record profile)
#   - daily freshness-check cron entrypoint
#
# These tests assert structural correctness against the ready Odoo views
# without requiring a fully seeded confirmed batch (the existing module
# already has 4 starter source profiles loaded from source_profiles.xml,
# which is enough to validate the dashboard shape).

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_external_finance")
class TestPhase2Views(TransactionCase):
    """Verify Phase 2 financial-ratio and dashboard SQL views."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.imd = cls.env["ir.model.data"]
        cls.cr.execute("""
            SELECT table_name FROM information_schema.views
            WHERE table_schema = 'public'
              AND table_name IN (
                'l10n_am_external_financial_ratio',
                'l10n_am_external_finance_dashboard',
                'l10n_am_external_daily_import_checklist_line'
              )
        """)
        existing = {row[0] for row in cls.cr.fetchall()}
        cls.ratio_view_exists = "l10n_am_external_financial_ratio" in existing
        cls.dashboard_view_exists = "l10n_am_external_finance_dashboard" in existing
        cls.daily_checklist_view_exists = "l10n_am_external_daily_import_checklist_line" in existing

    def test_financial_ratio_view_present(self):
        self.assertTrue(
            self.ratio_view_exists,
            "l10n_am_external_financial_ratio SQL view should exist after upgrade",
        )

    def test_finance_dashboard_view_present(self):
        self.assertTrue(
            self.dashboard_view_exists,
            "l10n_am_external_finance_dashboard SQL view should exist after upgrade",
        )

    def test_daily_import_checklist_view_present(self):
        self.assertTrue(
            self.daily_checklist_view_exists,
            "l10n_am_external_daily_import_checklist_line SQL view should exist after upgrade",
        )

    def test_dashboard_returns_one_row_per_primary_profile(self):
        """Dashboard view emits one row per primary source profile."""
        if not self.dashboard_view_exists:
            self.skipTest("dashboard view not present")
        # Count primary source profiles in the DB
        primary_count = self.env["l10n_am.external.source.profile"].search_count(
            [("source_of_record_role", "=", "primary_external"), ("active", "=", True)]
        )
        # The dashboard view is queryable through ORM
        dashboard_rows = self.env["l10n_am.external.finance.dashboard"].search([])
        # Each primary profile produces exactly one dashboard row.
        self.assertEqual(
            len(dashboard_rows), primary_count,
            "Dashboard row count should equal primary profile count; got %d (expected %d)"
            % (len(dashboard_rows), primary_count),
        )

    def test_ratio_view_returns_only_when_reporting_ready(self):
        """Ratio view only surfaces ratios from reporting-ready batches."""
        if not self.ratio_view_exists:
            self.skipTest("ratio view not present")
        # Without seeded confirmed batches, the view should return zero rows.
        ratio_rows = self.env["l10n_am.external.financial.ratio"].search([])
        # Every row's reporting_ready flag should be True (the view filters).
        for row in ratio_rows:
            self.assertTrue(
                row.reporting_ready,
                "Ratio rows must be reporting-ready; got %s for ratio %s"
                % (row.reporting_readiness_status, row.ratio_code),
            )

    def test_dashboard_caches_dashboard_profile(self):
        """Dashboard has the four starter profiles from source_profiles.xml."""
        if not self.dashboard_view_exists:
            self.skipTest("dashboard view not present")
        sources_in_db = set(
            self.imd.search([
                ("module", "=", "l10n_am_external_finance"),
                ("model", "=", "l10n_am.external.source.profile"),
            ]).mapped("name")
        )
        self.assertEqual(
            len(sources_in_db), 4,
            "Expected 4 starter source profiles; got %s" % sorted(sources_in_db),
        )
        # Check that the dashboard view includes rows whose profile has the
        # source_family from the corresponding xml_id.
        dashboard_profile_ids = set(
            self.env["l10n_am.external.finance.dashboard"].search([]).mapped("profile_id.name")
        )
        # Each starter profile name should appear in the dashboard.
        for expected in (
            "Generic CSV/Excel daily finance source",
            "Armenian accounting software daily finance source",
            "1C daily finance source",
            "UAE accounting software daily finance source",
        ):
            self.assertIn(
                expected, dashboard_profile_ids,
                "Dashboard missing profile %s; got %s" % (expected, sorted(dashboard_profile_ids)),
            )

    def test_daily_import_checklist_returns_one_row_per_primary_profile(self):
        """Checklist emits one operator action row per primary source profile."""
        if not self.daily_checklist_view_exists:
            self.skipTest("daily checklist view not present")
        primary_count = self.env["l10n_am.external.source.profile"].search_count(
            [("source_of_record_role", "=", "primary_external"), ("active", "=", True)]
        )
        checklist_rows = self.env["l10n_am.external.daily.import.checklist.line"].search([])
        self.assertEqual(
            len(checklist_rows),
            primary_count,
            "Checklist row count should equal primary profile count; got %d (expected %d)"
            % (len(checklist_rows), primary_count),
        )
        for row in checklist_rows:
            self.assertTrue(
                row.onboarding_package_id,
                "Checklist row for %s should link to a source onboarding package" % row.profile_id.name,
            )
            self.assertTrue(
                row.has_starter_csv,
                "Checklist row for %s should be backed by starter CSV headers" % row.profile_id.name,
            )
            self.assertGreaterEqual(
                row.trial_balance_template_header_count,
                8,
                "TB header count should cover the starter contract for %s" % row.profile_id.name,
            )
            self.assertGreaterEqual(
                row.general_ledger_template_header_count,
                10,
                "GL header count should cover the starter contract for %s" % row.profile_id.name,
            )

    def test_daily_import_checklist_blocks_until_source_answers_exist(self):
        """With no source intake packets, the checklist asks for answers only."""
        if not self.daily_checklist_view_exists:
            self.skipTest("daily checklist view not present")
        source_intakes = self.env["l10n_am.external.source.intake"].search_count([])
        if source_intakes:
            self.skipTest("source intake packets already exist")
        checklist_rows = self.env["l10n_am.external.daily.import.checklist.line"].search([])
        self.assertTrue(checklist_rows, "Checklist should expose source-of-record rows")
        for row in checklist_rows:
            self.assertEqual(row.action_status, "collect_first_source_answers")
            self.assertTrue(row.answer_needed)
            self.assertFalse(row.owner_review_needed)
            self.assertFalse(row.import_needed)
            self.assertFalse(row.safe_to_import)
            self.assertFalse(row.allow_odoo_journal_posting)
            self.assertIn("source answer template", row.action_message)

    def test_cron_entrypoint_runs_without_error(self):
        """The cron entrypoint method exists and runs cleanly without external calls."""
        # The cron method is defined on l10n_am.external.source.profile and
        # only invalidates cache. It must NOT raise and must NOT fetch files,
        # call APIs, post journals, or create records.
        method = getattr(
            self.env["l10n_am.external.source.profile"],
            "_cron_check_stale_profiles",
            None,
        )
        self.assertTrue(
            callable(method),
            "_cron_check_stale_profiles method must be defined on the profile model",
        )
        profile_count = self.env["l10n_am.external.source.profile"].search_count([])
        before_run_count = self.env["l10n_am.external.import.run"].search_count([])
        # Run the cron method.
        result = method()
        self.assertTrue(result, "Cron method should return a truthy value")
        # Verify no run records were created (no auto-imports).
        after_run_count = self.env["l10n_am.external.import.run"].search_count([])
        self.assertEqual(
            before_run_count, after_run_count,
            "Cron must not create import runs; before=%d after=%d"
            % (before_run_count, after_run_count),
        )
        # Also verify profile count is unchanged.
        self.assertEqual(
            profile_count,
            self.env["l10n_am.external.source.profile"].search_count([]),
            "Cron must not create profiles",
        )

    def test_cron_registration_present(self):
        """The daily freshness-check cron is registered as ir.cron."""
        cron = self.env["ir.cron"].search([
            ("code", "like", "%_cron_check_stale_profiles%"),
        ], limit=1)
        self.assertTrue(
            cron.exists(),
            "ir.cron record invoking _cron_check_stale_profiles should be registered",
        )
        self.assertEqual(cron.interval_type, "days")
        self.assertEqual(cron.interval_number, 1)
