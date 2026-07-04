# Part of l10n_am_external_finance. See LICENSE for copyright/license details.
#
# Phase 2 tests:
#   - financial_ratio view (1 row per (batch_id, ratio_code), reporting-ready only)
#   - finance_dashboard view (1 row per primary source profile)
#   - daily import checklist view (1 operator row per source-of-record profile)
#   - daily import runbook view (one no-posting operational row per source-of-record profile)
#   - daily import adapter queue view (one expected dataset row per source/import kind)
#   - daily TB/GL pair readiness view (one paired readiness row per both-mode source profile)
#   - daily freshness-check cron entrypoint
#
# These tests assert structural correctness against the ready Odoo views
# without requiring a fully seeded confirmed batch (the existing module
# already has 4 starter source profiles loaded from source_profiles.xml,
# which is enough to validate the dashboard shape).

from odoo import fields
from odoo.exceptions import UserError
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
                'l10n_am_external_adapter_contract',
                'l10n_am_external_daily_import_checklist_line',
                'l10n_am_external_daily_import_runbook_line',
                'l10n_am_external_daily_import_adapter_line',
                'l10n_am_external_daily_import_pair_line'
              )
            UNION
            SELECT table_name FROM information_schema.tables
            WHERE table_schema = 'public'
              AND table_name = 'l10n_am_external_adapter_contract'
        """)
        existing = {row[0] for row in cls.cr.fetchall()}
        cls.ratio_view_exists = "l10n_am_external_financial_ratio" in existing
        cls.dashboard_view_exists = "l10n_am_external_finance_dashboard" in existing
        cls.adapter_contract_table_exists = "l10n_am_external_adapter_contract" in existing
        cls.daily_checklist_view_exists = "l10n_am_external_daily_import_checklist_line" in existing
        cls.daily_runbook_view_exists = "l10n_am_external_daily_import_runbook_line" in existing
        cls.daily_adapter_view_exists = "l10n_am_external_daily_import_adapter_line" in existing
        cls.daily_pair_view_exists = "l10n_am_external_daily_import_pair_line" in existing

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

    def test_daily_import_runbook_view_present(self):
        self.assertTrue(
            self.daily_runbook_view_exists,
            "l10n_am_external_daily_import_runbook_line SQL view should exist after upgrade",
        )

    def test_daily_import_adapter_view_present(self):
        self.assertTrue(
            self.daily_adapter_view_exists,
            "l10n_am_external_daily_import_adapter_line SQL view should exist after upgrade",
        )

    def test_daily_import_pair_view_present(self):
        self.assertTrue(
            self.daily_pair_view_exists,
            "l10n_am_external_daily_import_pair_line SQL view should exist after upgrade",
        )

    def test_source_adapter_contracts_cover_supported_families(self):
        """Adapter contracts expose guarded manual upload for every supported TB/GL family."""
        self.assertTrue(
            self.adapter_contract_table_exists,
            "l10n_am_external_adapter_contract table should exist after upgrade",
        )
        contracts = self.env["l10n_am.external.adapter.contract"].search([])
        self.assertEqual(len(contracts), 8)
        self.assertEqual(
            set(contracts.mapped("source_family")),
            {"armenian_software", "one_c", "uae", "generic"},
        )
        self.assertEqual(set(contracts.mapped("import_kind")), {"trial_balance", "general_ledger"})
        self.assertEqual(set(contracts.mapped("contract_status")), {"manual_upload_ready"})
        for contract in contracts:
            self.assertTrue(contract.supports_daily_import)
            self.assertTrue(contract.supports_manual_upload)
            self.assertIn(contract.required_header_count, (8, 10))
            self.assertFalse(contract.automatic_fetch_enabled)
            self.assertFalse(contract.network_fetch_attempted)
            self.assertFalse(contract.stores_credentials)
            self.assertFalse(contract.creates_odoo_accounting_records)
            self.assertFalse(contract.posts_journals)
            self.assertFalse(contract.clears_external_freshness_gate)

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

    def test_daily_import_runbook_returns_one_row_per_primary_profile(self):
        """Runbook joins first-source, checklist, freshness, and reporting posture."""
        if not self.daily_runbook_view_exists:
            self.skipTest("daily runbook view not present")
        primary_count = self.env["l10n_am.external.source.profile"].search_count(
            [("source_of_record_role", "=", "primary_external"), ("active", "=", True)]
        )
        runbook_rows = self.env["l10n_am.external.daily.import.runbook.line"].search([])
        self.assertEqual(
            len(runbook_rows),
            primary_count,
            "Runbook row count should equal primary profile count; got %d (expected %d)"
            % (len(runbook_rows), primary_count),
        )
        for row in runbook_rows:
            self.assertTrue(row.profile_id)
            self.assertTrue(row.onboarding_package_id)
            self.assertTrue(row.has_answer_template)
            self.assertTrue(row.has_starter_csv)
            self.assertTrue(row.external_source_only)
            self.assertFalse(row.allow_odoo_journal_posting)
            self.assertFalse(row.creates_odoo_accounting_records)
            self.assertFalse(row.posts_journals)
            self.assertFalse(row.confirms_batches)

    def test_daily_import_runbook_blocks_until_source_answers_exist(self):
        """With no source intake packets, the runbook exposes answer collection as next action."""
        if not self.daily_runbook_view_exists:
            self.skipTest("daily runbook view not present")
        source_intakes = self.env["l10n_am.external.source.intake"].search_count([])
        if source_intakes:
            self.skipTest("source intake packets already exist")
        runbook_rows = self.env["l10n_am.external.daily.import.runbook.line"].search([])
        self.assertTrue(runbook_rows, "Runbook should expose source-of-record rows")
        for row in runbook_rows:
            self.assertEqual(row.next_action_code, "collect_first_source_answers")
            self.assertEqual(row.checklist_action_status, "collect_first_source_answers")
            self.assertEqual(row.first_source_request_status, "collect_answers")
            self.assertTrue(row.checklist_answer_needed)
            self.assertFalse(row.checklist_owner_review_needed)
            self.assertFalse(row.checklist_import_needed)
            self.assertFalse(row.checklist_safe_to_import)
            self.assertFalse(row.first_source_safe_to_import)
            self.assertFalse(row.safe_to_import)
            self.assertEqual(row.freshness_status, "missing")
            self.assertEqual(row.reporting_readiness_status, "missing_source_data")
            self.assertFalse(row.reporting_ready)
            self.assertIn("first filled source-answer JSON", row.next_action_message)

    def test_daily_import_runbook_query_has_no_accounting_side_effects(self):
        """Reading the runbook does not create source data or accounting records."""
        if not self.daily_runbook_view_exists:
            self.skipTest("daily runbook view not present")
        before = {
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }
        self.env["l10n_am.external.daily.import.runbook.line"].search([]).mapped("next_action_code")
        after = {
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }
        self.assertEqual(after, before)

    def test_daily_import_adapter_returns_dataset_rows_per_primary_profile(self):
        """Adapter queue expands each primary profile into expected TB/GL daily datasets."""
        if not self.daily_adapter_view_exists:
            self.skipTest("daily adapter view not present")
        profiles = self.env["l10n_am.external.source.profile"].search([
            ("source_of_record_role", "=", "primary_external"),
            ("active", "=", True),
        ])
        expected_rows = sum(2 if profile.import_mode == "both" else 1 for profile in profiles)
        adapter_rows = self.env["l10n_am.external.daily.import.adapter.line"].search([])
        self.assertEqual(
            len(adapter_rows),
            expected_rows,
            "Adapter queue should emit one row per expected dataset; got %d (expected %d)"
            % (len(adapter_rows), expected_rows),
        )
        self.assertEqual(set(adapter_rows.mapped("import_kind")), {"trial_balance", "general_ledger"})
        for row in adapter_rows:
            self.assertIn(row.import_wizard_model, (
                "l10n_am.external.trial.balance.import.wizard",
                "l10n_am.external.general.ledger.import.wizard",
            ))
            self.assertTrue(row.adapter_contract_id)
            self.assertEqual(row.adapter_contract_status, "manual_upload_ready")
            self.assertTrue(row.adapter_contract_manual_upload_ready)
            self.assertFalse(row.adapter_contract_automatic_fetch_enabled)
            self.assertIn(row.adapter_contract_required_header_count, (8, 10))
            self.assertTrue(row.onboarding_package_id)
            self.assertTrue(row.has_answer_template)
            self.assertTrue(row.has_starter_csv)

    def test_daily_import_adapter_blocks_until_source_answers_exist(self):
        """No-intake steady state never enables fetches or upload preparation."""
        if not self.daily_adapter_view_exists:
            self.skipTest("daily adapter view not present")
        source_intakes = self.env["l10n_am.external.source.intake"].search_count([])
        if source_intakes:
            self.skipTest("source intake packets already exist")
        adapter_rows = self.env["l10n_am.external.daily.import.adapter.line"].search([])
        self.assertTrue(adapter_rows, "Adapter queue should expose expected dataset rows")
        for row in adapter_rows:
            self.assertEqual(row.adapter_kind, "pending_source_answers")
            self.assertEqual(row.next_action_code, "collect_source_answers")
            self.assertEqual(row.delivery_method, "unknown")
            self.assertTrue(row.adapter_contract_id)
            self.assertEqual(row.adapter_contract_status, "manual_upload_ready")
            self.assertTrue(row.adapter_contract_manual_upload_ready)
            self.assertFalse(row.adapter_contract_automatic_fetch_enabled)
            self.assertFalse(row.safe_to_prepare_file)
            self.assertFalse(row.connector_contract_required)
            self.assertFalse(row.automatic_fetch_enabled)
            self.assertFalse(row.network_fetch_attempted)
            self.assertFalse(row.creates_import_run)
            self.assertFalse(row.creates_import_batch)
            self.assertFalse(row.posts_journals)
            self.assertFalse(row.stores_credentials)
            self.assertIn("Collect first-source answers", row.next_action_message)

    def test_daily_import_adapter_open_wizard_blocks_until_safe(self):
        """Adapter action does not open import wizards before source answers and approval."""
        if not self.daily_adapter_view_exists:
            self.skipTest("daily adapter view not present")
        row = self.env["l10n_am.external.daily.import.adapter.line"].search([], limit=1)
        self.assertTrue(row)
        with self.assertRaisesRegex(UserError, "not ready for manual upload"):
            row.action_open_manual_import_wizard()

    def test_daily_import_adapter_opens_linked_contract(self):
        """Queue rows navigate to their read-only adapter contract."""
        if not self.daily_adapter_view_exists:
            self.skipTest("daily adapter view not present")
        row = self.env["l10n_am.external.daily.import.adapter.line"].search([], limit=1)
        self.assertTrue(row)
        action = row.action_open_adapter_contract()
        self.assertEqual(action["res_model"], "l10n_am.external.adapter.contract")
        self.assertEqual(action["res_id"], row.adapter_contract_id.id)

    def test_daily_import_adapter_query_has_no_accounting_side_effects(self):
        """Reading adapter rows does not create imports, source rows, or accounting records."""
        if not self.daily_adapter_view_exists:
            self.skipTest("daily adapter view not present")
        before = {
            "contracts": self.env["l10n_am.external.adapter.contract"].search_count([]),
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }
        rows = self.env["l10n_am.external.daily.import.adapter.line"].search([])
        rows.mapped("next_action_code")
        rows.mapped("adapter_contract_id.contract_status")
        after = {
            "contracts": self.env["l10n_am.external.adapter.contract"].search_count([]),
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }
        self.assertEqual(after, before)

    def test_daily_import_pair_returns_one_row_per_both_primary_profile(self):
        """Pair readiness aggregates TB and GL adapter rows into one operator row."""
        if not self.daily_pair_view_exists:
            self.skipTest("daily pair view not present")
        profiles = self.env["l10n_am.external.source.profile"].search([
            ("source_of_record_role", "=", "primary_external"),
            ("import_mode", "=", "both"),
            ("active", "=", True),
        ])
        pair_rows = self.env["l10n_am.external.daily.import.pair.line"].search([])
        self.assertEqual(
            len(pair_rows),
            len(profiles),
            "Pair readiness row count should equal both-mode primary profiles; got %d (expected %d)"
            % (len(pair_rows), len(profiles)),
        )
        for row in pair_rows:
            self.assertEqual(row.import_mode, "both")
            self.assertTrue(row.trial_balance_adapter_id)
            self.assertTrue(row.general_ledger_adapter_id)
            self.assertTrue(row.trial_balance_contract_id)
            self.assertTrue(row.general_ledger_contract_id)
            self.assertGreaterEqual(row.trial_balance_required_header_count, 8)
            self.assertGreaterEqual(row.general_ledger_required_header_count, 10)
            self.assertTrue(row.trial_balance_manual_upload_ready)
            self.assertTrue(row.general_ledger_manual_upload_ready)
            self.assertTrue(row.pair_contracts_ready)
            self.assertIn(
                row.published_pair_status,
                {
                    "missing_pair",
                    "missing_trial_balance",
                    "missing_general_ledger",
                    "period_mismatch",
                    "ready",
                },
            )
            self.assertLessEqual(row.published_pair_batch_count, 2)
            if row.published_pair_status != "ready":
                self.assertFalse(row.published_pair_ready)
            self.assertFalse(row.automatic_fetch_enabled)
            self.assertFalse(row.network_fetch_attempted)
            self.assertFalse(row.stores_credentials)
            self.assertFalse(row.creates_odoo_accounting_records)
            self.assertFalse(row.posts_journals)
            self.assertFalse(row.clears_external_freshness_gate)

    def test_daily_import_pair_private_receipt_blocks_until_exports_are_ready(self):
        """Armosphera private receipt is visible but cannot open guarded import yet."""
        if not self.daily_pair_view_exists:
            self.skipTest("daily pair view not present")
        row = self.env["l10n_am.external.daily.import.pair.line"].search([
            ("latest_private_export_receipt_id", "!=", False),
        ], limit=1)
        if not row:
            self.skipTest("no private export receipt is linked in this database")
        self.assertEqual(row.private_receipt_next_action_code, "export_canonical_pair")
        self.assertFalse(row.private_export_pair_ready)
        self.assertFalse(row.odoo_pair_preflight_ready)
        self.assertFalse(row.safe_to_open_pair_preflight)
        self.assertFalse(row.safe_to_open_pair_import)
        self.assertEqual(row.pair_next_action_code, "export_canonical_pair")
        action = row.action_open_private_export_receipt()
        self.assertEqual(action["res_model"], "l10n_am.external.private.export.receipt")
        self.assertEqual(action["res_id"], row.latest_private_export_receipt_id.id)
        with self.assertRaisesRegex(UserError, "not ready for preflight"):
            row.action_open_pair_preflight_wizard()
        with self.assertRaisesRegex(UserError, "not ready for guarded import review"):
            row.action_open_pair_import_wizard()

    def test_daily_import_pair_marks_same_period_published_pair_ready(self):
        """Published pair readiness requires confirmed TB and GL batches for the same period."""
        if not self.daily_pair_view_exists:
            self.skipTest("daily pair view not present")
        row = self.env["l10n_am.external.daily.import.pair.line"].search([], limit=1)
        self.assertTrue(row, "Need at least one both-mode primary profile for pair readiness")
        profile = row.profile_id
        Batch = self.env["l10n_am.external.import.batch"]
        Run = self.env["l10n_am.external.import.run"]
        before_moves = self.env["account.move"].search_count([])
        before_move_lines = self.env["account.move.line"].search_count([])
        period_start = "2026-06-01"
        period_end = "2026-06-30"

        def create_confirmed_pair_side(import_kind):
            batch = Batch.create({
                "name": "%s published pair test" % import_kind,
                "profile_id": profile.id,
                "import_date": period_end,
                "period_start": period_start,
                "period_end": period_end,
                "state": "confirmed",
                "import_kind": import_kind,
                "validation_status": "balanced",
                "mapping_coverage_status": "complete",
                "classification_coverage_status": "complete",
                "gl_document_balance_status": (
                    "complete" if import_kind == "general_ledger" else "not_applicable"
                ),
            })
            run = Run.create({
                "name": "%s published pair test" % import_kind,
                "profile_id": profile.id,
                "import_kind": import_kind,
                "run_type": "manual_upload",
                "state": "parsed",
                "period_start": period_start,
                "period_end": period_end,
                "finished_at": fields.Datetime.now(),
                "batch_id": batch.id,
            })
            batch.write({"run_id": run.id})
            return batch

        trial_balance_batch = create_confirmed_pair_side("trial_balance")
        general_ledger_batch = create_confirmed_pair_side("general_ledger")
        self.env.invalidate_all()

        published_row = self.env["l10n_am.external.daily.import.pair.line"].search([
            ("profile_id", "=", profile.id),
        ], limit=1)
        self.assertEqual(published_row.published_pair_status, "ready")
        self.assertTrue(published_row.published_pair_ready)
        self.assertEqual(published_row.published_pair_batch_count, 2)
        self.assertEqual(published_row.published_pair_period_end.isoformat(), period_end)
        self.assertEqual(published_row.latest_trial_balance_batch_id, trial_balance_batch)
        self.assertEqual(published_row.latest_general_ledger_batch_id, general_ledger_batch)
        self.assertEqual(self.env["account.move"].search_count([]), before_moves)
        self.assertEqual(self.env["account.move.line"].search_count([]), before_move_lines)

    def test_daily_import_pair_query_has_no_accounting_side_effects(self):
        """Reading pair readiness does not create receipts, imports, source rows, or journals."""
        if not self.daily_pair_view_exists:
            self.skipTest("daily pair view not present")
        before = {
            "receipts": self.env["l10n_am.external.private.export.receipt"].search_count([]),
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }
        rows = self.env["l10n_am.external.daily.import.pair.line"].search([])
        rows.mapped("pair_next_action_code")
        rows.mapped("latest_private_export_receipt_id.receipt_status")
        after = {
            "receipts": self.env["l10n_am.external.private.export.receipt"].search_count([]),
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }
        self.assertEqual(after, before)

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
