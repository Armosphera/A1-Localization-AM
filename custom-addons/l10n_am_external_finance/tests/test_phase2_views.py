# Part of l10n_am_external_finance. See LICENSE for copyright/license details.
#
# Phase 2 tests:
#   - financial_ratio view (1 row per (batch_id, ratio_code), reporting-ready only)
#   - finance_dashboard view (1 row per primary source profile)
#   - daily import checklist view (1 operator row per source-of-record profile)
#   - daily import runbook view (one no-posting operational row per source-of-record profile)
#   - daily import SLA queue view (one due/overdue checkpoint per source-of-record profile)
#   - daily import adapter queue view (one expected dataset row per source/import kind)
#   - daily TB/GL pair readiness view (one paired readiness row per both-mode source profile)
#   - reporting activation queue view (one activation row per external reporting blocker)
#   - current data action plan view (one route row per consumer proof row)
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
                'l10n_am_external_daily_import_sla_line',
                'l10n_am_external_daily_import_adapter_line',
                'l10n_am_external_daily_import_pair_line',
                'l10n_am_external_reporting_activation_line',
                'l10n_am_external_reporting_consumer_proof_line',
                'l10n_am_external_reporting_current_data_action_line'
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
        cls.daily_sla_view_exists = "l10n_am_external_daily_import_sla_line" in existing
        cls.daily_adapter_view_exists = "l10n_am_external_daily_import_adapter_line" in existing
        cls.daily_pair_view_exists = "l10n_am_external_daily_import_pair_line" in existing
        cls.reporting_activation_view_exists = "l10n_am_external_reporting_activation_line" in existing
        cls.reporting_consumer_proof_view_exists = "l10n_am_external_reporting_consumer_proof_line" in existing
        cls.reporting_current_data_action_view_exists = (
            "l10n_am_external_reporting_current_data_action_line" in existing
        )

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

    def test_daily_import_sla_view_present(self):
        self.assertTrue(
            self.daily_sla_view_exists,
            "l10n_am_external_daily_import_sla_line SQL view should exist after upgrade",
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

    def test_reporting_activation_view_present(self):
        self.assertTrue(
            self.reporting_activation_view_exists,
            "l10n_am_external_reporting_activation_line SQL view should exist after upgrade",
        )

    def test_reporting_consumer_proof_view_present(self):
        self.assertTrue(
            self.reporting_consumer_proof_view_exists,
            "l10n_am_external_reporting_consumer_proof_line SQL view should exist after upgrade",
        )

    def test_reporting_current_data_action_view_present(self):
        self.assertTrue(
            self.reporting_current_data_action_view_exists,
            "l10n_am_external_reporting_current_data_action_line SQL view should exist after upgrade",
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

    def test_daily_import_sla_returns_one_row_per_primary_profile(self):
        """SLA queue emits one daily checkpoint per primary source profile."""
        if not self.daily_sla_view_exists:
            self.skipTest("daily SLA view not present")
        primary_count = self.env["l10n_am.external.source.profile"].search_count(
            [("source_of_record_role", "=", "primary_external"), ("active", "=", True)]
        )
        sla_rows = self.env["l10n_am.external.daily.import.sla.line"].search([])
        self.assertEqual(
            len(sla_rows),
            primary_count,
            "SLA row count should equal primary profile count; got %d (expected %d)"
            % (len(sla_rows), primary_count),
        )
        for row in sla_rows:
            self.assertTrue(row.profile_id)
            self.assertTrue(row.external_source_only)
            self.assertTrue(row.daily_schedule_active)
            self.assertIn(row.sla_status, {
                "not_required",
                "unsafe_configuration",
                "missing_setup",
                "collect_answers",
                "owner_review",
                "first_import_waiting",
                "refresh_due",
                "review_statement_summary",
                "reporting_ready",
            })
            self.assertGreaterEqual(row.adapter_row_count, 1)
            self.assertGreaterEqual(row.days_overdue, 0)
            self.assertFalse(row.imports_files)
            self.assertFalse(row.creates_import_runs)
            self.assertFalse(row.confirms_batches)
            self.assertFalse(row.publishes_reports)
            self.assertFalse(row.posts_journals)
            self.assertFalse(row.calls_external_services)
            self.assertFalse(row.stores_credentials)
            self.assertFalse(row.clears_freshness_gate)

    def test_daily_import_sla_blocks_until_source_answers_exist(self):
        """No-intake rows stay in answer collection and never become due/importing."""
        if not self.daily_sla_view_exists:
            self.skipTest("daily SLA view not present")
        source_intakes = self.env["l10n_am.external.source.intake"].search_count([])
        if source_intakes:
            self.skipTest("source intake packets already exist")
        sla_rows = self.env["l10n_am.external.daily.import.sla.line"].search([])
        self.assertTrue(sla_rows, "SLA queue should expose source-of-record rows")
        for row in sla_rows:
            self.assertEqual(row.sla_status, "collect_answers")
            self.assertEqual(row.runbook_next_action_code, "collect_first_source_answers")
            self.assertFalse(row.safe_to_import)
            self.assertFalse(row.import_due_today)
            self.assertEqual(row.days_overdue, 0)
            self.assertEqual(row.manual_upload_ready_count, 0)
            self.assertGreaterEqual(row.collect_answers_adapter_count, 1)
            self.assertEqual(row.unsafe_adapter_count, 0)
            self.assertFalse(row.reporting_ready)
            self.assertIn("first-source answer packet", row.sla_message)

    def test_daily_import_sla_actions_open_related_queues(self):
        """SLA rows navigate to the existing runbook, adapter, and pair queues."""
        if not self.daily_sla_view_exists:
            self.skipTest("daily SLA view not present")
        row = self.env["l10n_am.external.daily.import.sla.line"].search([], limit=1)
        self.assertTrue(row)
        runbook_action = row.action_open_runbook()
        self.assertEqual(runbook_action["res_model"], "l10n_am.external.daily.import.runbook.line")
        self.assertEqual(runbook_action["res_id"], row.profile_id.id)
        adapter_action = row.action_open_adapter_queue()
        self.assertEqual(adapter_action["res_model"], "l10n_am.external.daily.import.adapter.line")
        self.assertEqual(adapter_action["domain"], [("profile_id", "=", row.profile_id.id)])
        pair_action = row.action_open_pair_readiness()
        self.assertEqual(pair_action["res_model"], "l10n_am.external.daily.import.pair.line")
        self.assertEqual(pair_action["domain"], [("profile_id", "=", row.profile_id.id)])

    def test_daily_import_sla_query_has_no_accounting_side_effects(self):
        """Reading SLA rows does not create imports, reports, or accounting records."""
        if not self.daily_sla_view_exists:
            self.skipTest("daily SLA view not present")
        before = {
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "summaries": self.env["l10n_am.external.financial.statement.summary.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }
        rows = self.env["l10n_am.external.daily.import.sla.line"].search([])
        rows.mapped("sla_status")
        rows.mapped("adapter_row_count")
        rows.mapped("pair_row_count")
        after = {
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "summaries": self.env["l10n_am.external.financial.statement.summary.line"].search_count([]),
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
        self.assertEqual(row.private_evidence_directory_status, "waiting_for_canonical_pair_files")
        self.assertEqual(row.private_evidence_directory_next_action_code, "place_canonical_private_exports")
        self.assertTrue(row.private_evidence_directory_exists)
        self.assertTrue(row.private_evidence_directory_is_directory)
        self.assertTrue(row.private_evidence_directory_gitignored)
        self.assertEqual(row.private_evidence_directory_file_count, 0)
        self.assertEqual(row.canonical_trial_balance_candidate_count, 0)
        self.assertEqual(row.canonical_general_ledger_candidate_count, 0)
        self.assertFalse(row.canonical_pair_candidate_ready)
        self.assertFalse(row.odoo_pair_preflight_ready)
        self.assertFalse(row.safe_to_open_pair_preflight)
        self.assertFalse(row.safe_to_open_pair_import)
        self.assertEqual(row.pair_next_action_code, "export_canonical_pair")
        profile_action = row.action_open_source_profile()
        action = row.action_open_private_export_receipt()
        request_action = row.action_open_canonical_export_request()
        request_lines_action = row.action_open_private_export_request_lines()
        self.assertEqual(profile_action["res_model"], "l10n_am.external.source.profile")
        self.assertEqual(profile_action["res_id"], row.profile_id.id)
        self.assertEqual(action["res_model"], "l10n_am.external.private.export.receipt")
        self.assertEqual(action["res_id"], row.latest_private_export_receipt_id.id)
        self.assertEqual(request_action["res_model"], "l10n_am.external.canonical.export.request")
        self.assertEqual(
            request_action["res_id"],
            row.latest_private_export_receipt_id.canonical_export_request_id.id,
        )
        self.assertEqual(
            request_lines_action["res_model"],
            "l10n_am.external.private.export.request.line",
        )
        self.assertEqual(
            request_lines_action["domain"],
            [("receipt_id", "=", row.latest_private_export_receipt_id.id)],
        )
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

    def test_reporting_activation_queue_tracks_blocked_consumers_safely(self):
        """Activation queue connects external reporting gates to the private TB/GL review path."""
        if not self.reporting_activation_view_exists:
            self.skipTest("reporting activation view not present")
        rows = self.env["l10n_am.external.reporting.activation.line"].search([])
        self.assertEqual(len(rows), 7)
        self.assertEqual(set(rows.mapped("gate_name")), {
            "external_finance_freshness_gate",
            "external_finance_reporting_readiness_gate",
            "external_finance_statement_consumer_gate",
            "external_finance_balance_sheet_presentation_gate",
            "external_finance_analysis_metric_gate",
            "external_finance_ratio_gate",
            "external_finance_trend_gate",
        })
        self.assertEqual(sum(rows.mapped("required_private_evidence_count")), 35)
        self.assertEqual(sum(rows.mapped("blocked_gate_count")), 7)
        self.assertEqual(len(rows.filtered("private_data_required")), 7)
        self.assertEqual(len(rows.filtered("regulated_approval_required")), 7)
        self.assertEqual(len(rows.filtered("owner_review_required")), 7)
        self.assertEqual(len(rows.filtered("can_clear_gate_from_queue")), 0)
        self.assertEqual(len(rows.filtered("production_ready")), 0)
        self.assertEqual(len(rows.filtered(lambda r: r.private_evidence_bundle_id == "armosphera_current_tb_gl_bundle")), 7)
        self.assertEqual(len(rows.filtered(lambda r: r.private_evidence_location_template == "private/armosphera-llc-tb-gl/")), 7)
        self.assertTrue(rows.filtered(lambda r: r.consumer_key == "statement_consumers"))
        self.assertTrue(rows.filtered(lambda r: r.consumer_key == "financial_ratios"))
        for row in rows:
            self.assertGreaterEqual(row.source_of_record_profile_count, 1)
            self.assertIn(row.activation_status, {
                "waiting_for_current_tb_gl",
                "waiting_for_reporting_readiness",
                "waiting_for_reporting_consumer",
                "ready_for_reporting_activation",
            })
            self.assertIn("private preflight", row.required_private_evidence_text)
            self.assertIn("sync-check", row.public_refresh_artifact_text)
            self.assertFalse(row.stores_private_file_paths)
            self.assertFalse(row.stores_private_file_names)
            self.assertFalse(row.stores_private_hashes)
            self.assertFalse(row.stores_source_rows)
            self.assertFalse(row.stores_amounts_or_totals)
            self.assertFalse(row.imports_files)
            self.assertFalse(row.confirms_batches)
            self.assertFalse(row.publishes_reports)
            self.assertFalse(row.posts_journals)
            self.assertFalse(row.creates_odoo_accounting_records)
            self.assertFalse(row.calls_external_services)
            self.assertFalse(row.calls_ai_models)
            self.assertFalse(row.clears_owner_gates)

    def test_reporting_activation_query_has_no_accounting_side_effects(self):
        """Reading activation rows does not create imports, source rows, reports, or journals."""
        if not self.reporting_activation_view_exists:
            self.skipTest("reporting activation view not present")
        before = {
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }
        rows = self.env["l10n_am.external.reporting.activation.line"].search([])
        rows.mapped("activation_status")
        rows.mapped("next_action")
        after = {
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }
        self.assertEqual(after, before)

    def test_reporting_consumer_proof_checklist_tracks_missing_consumer_rows_safely(self):
        """Consumer proof checklist explains downstream reporting blockers without clearing them."""
        if not self.reporting_consumer_proof_view_exists:
            self.skipTest("reporting consumer proof view not present")
        rows = self.env["l10n_am.external.reporting.consumer.proof.line"].search([])
        self.assertEqual(len(rows), 10)
        self.assertEqual(set(rows.mapped("proof_key")), {
            "current_source_profiles",
            "reporting_ready_profiles",
            "statement_summary_rows",
            "balance_sheet_rows",
            "profit_loss_rows",
            "balance_sheet_presentation_rows",
            "financial_analysis_metrics",
            "financial_ratio_rows",
            "financial_trend_rows",
            "dashboard_ready_rows",
        })
        self.assertEqual(len(rows.filtered("private_data_required")), 10)
        self.assertEqual(len(rows.filtered("owner_review_required")), 10)
        self.assertEqual(len(rows.filtered(lambda r: r.private_evidence_bundle_id == "armosphera_current_tb_gl_bundle")), 10)
        self.assertEqual(len(rows.filtered(lambda r: r.private_evidence_location_template == "private/armosphera-llc-tb-gl/")), 10)
        self.assertEqual(len(rows.filtered("can_clear_gate_from_proof")), 0)
        self.assertEqual(len(rows.filtered("production_ready")), 0)
        source_row = rows.filtered(lambda r: r.proof_key == "current_source_profiles")
        self.assertEqual(len(source_row), 1)
        self.assertEqual(source_row.expected_row_count, source_row.source_of_record_profile_count)
        self.assertEqual(source_row.current_row_count, source_row.current_source_profile_count)
        dashboard_row = rows.filtered(lambda r: r.proof_key == "dashboard_ready_rows")
        self.assertEqual(len(dashboard_row), 1)
        self.assertEqual(dashboard_row.expected_row_count, dashboard_row.source_of_record_profile_count)
        self.assertIn(dashboard_row.proof_status, {
            "waiting_for_current_tb_gl",
            "waiting_for_reporting_readiness",
            "waiting_for_consumer_rows",
            "proof_available",
        })
        for row in rows:
            self.assertGreaterEqual(row.expected_row_count, 1)
            self.assertGreaterEqual(row.missing_row_count, 0)
            self.assertEqual(
                row.missing_row_count,
                max(row.expected_row_count - row.current_row_count, 0),
            )
            self.assertIn("Read-only checklist", row.safety_message)
            self.assertFalse(row.stores_private_file_paths)
            self.assertFalse(row.stores_private_file_names)
            self.assertFalse(row.stores_private_hashes)
            self.assertFalse(row.stores_source_rows)
            self.assertFalse(row.stores_amounts_or_totals)
            self.assertFalse(row.stores_credentials)
            self.assertFalse(row.stores_certificates)
            self.assertFalse(row.stores_private_keys)
            self.assertFalse(row.imports_files)
            self.assertFalse(row.confirms_batches)
            self.assertFalse(row.publishes_reports)
            self.assertFalse(row.posts_journals)
            self.assertFalse(row.creates_odoo_accounting_records)
            self.assertFalse(row.calls_external_services)
            self.assertFalse(row.calls_ai_models)
            self.assertFalse(row.clears_owner_gates)

    def test_reporting_consumer_proof_surfaces_sample_pipeline_development_proof(self):
        """A sample proof can prove the engine without clearing private-data gates."""
        if not self.reporting_consumer_proof_view_exists:
            self.skipTest("reporting consumer proof view not present")
        proof = self.env["l10n_am.external.pipeline.proof"].sudo().create({
            "name": "Synthetic external consumer proof",
            "run_at": fields.Datetime.now(),
            "company_id": self.env.company.id,
            "state": "passed",
            "external_source_only_confirmed": True,
            "statement_consumer_confirmed": True,
            "balance_sheet_presentation_confirmed": True,
            "analysis_consumer_confirmed": True,
            "ratio_consumer_confirmed": True,
            "trend_consumer_confirmed": True,
            "dashboard_consumer_confirmed": True,
            "reporting_ready_rows": 2,
            "statement_summary_rows": 6,
            "balance_sheet_rows": 2,
            "profit_loss_rows": 2,
            "balance_sheet_presentation_rows": 2,
            "financial_analysis_metric_rows": 2,
            "financial_ratio_rows": 2,
            "financial_trend_rows": 2,
            "finance_dashboard_ready_rows": 2,
        })
        self.env.flush_all()

        rows = self.env["l10n_am.external.reporting.consumer.proof.line"].search([])
        self.assertEqual(len(rows), 10)
        self.assertEqual(len(rows.filtered("development_engine_proof_available")), 10)
        self.assertEqual(len(rows.filtered(lambda row: row.sample_pipeline_proof_id == proof)), 10)
        self.assertEqual(set(rows.mapped("sample_pipeline_state")), {"passed"})
        for row in rows:
            self.assertIn("Development sample pipeline proof", row.development_engine_proof_message)
            self.assertFalse(row.proof_available)
            self.assertFalse(row.can_clear_gate_from_proof)
            self.assertFalse(row.production_ready)
            self.assertTrue(row.private_data_required)
            self.assertTrue(row.owner_review_required)

    def test_reporting_consumer_proof_query_has_no_accounting_side_effects(self):
        """Reading consumer proof rows remains a read-only readiness check."""
        if not self.reporting_consumer_proof_view_exists:
            self.skipTest("reporting consumer proof view not present")
        before = {
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }
        rows = self.env["l10n_am.external.reporting.consumer.proof.line"].search([])
        rows.mapped("proof_status")
        rows.mapped("next_action")
        after = {
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }
        self.assertEqual(after, before)

    def test_reporting_current_data_action_plan_tracks_private_handoff_route(self):
        """Action plan bridges consumer proof rows to the current private TB/GL handoff."""
        if not self.reporting_current_data_action_view_exists:
            self.skipTest("current data action view not present")
        proof_rows = self.env["l10n_am.external.reporting.consumer.proof.line"].search([])
        action_rows = self.env["l10n_am.external.reporting.current.data.action.line"].search([])
        self.assertEqual(len(action_rows), len(proof_rows))
        self.assertEqual(len(action_rows), 10)
        self.assertEqual(set(action_rows.mapped("proof_key")), set(proof_rows.mapped("proof_key")))
        self.assertEqual(len(action_rows.filtered("action_plan_safe")), len(action_rows))
        self.assertEqual(len(action_rows.filtered("current_private_data_available")), 0)
        self.assertEqual(len(action_rows.filtered("can_clear_gate_from_action_plan")), 0)
        self.assertEqual(len(action_rows.filtered("production_ready")), 0)
        self.assertEqual(
            len(action_rows.filtered(lambda row: row.private_evidence_bundle_id == "armosphera_current_tb_gl_bundle")),
            len(action_rows),
        )
        self.assertEqual(
            len(action_rows.filtered(lambda row: row.private_evidence_location_template == "private/armosphera-llc-tb-gl/")),
            len(action_rows),
        )
        self.assertIn(
            "waiting_for_private_exports",
            set(action_rows.mapped("action_status")),
        )
        for row in action_rows:
            self.assertTrue(row.proof_line_id)
            self.assertGreaterEqual(row.private_export_receipt_count, 1)
            self.assertGreaterEqual(row.waiting_private_export_receipt_count, 1)
            self.assertEqual(row.private_export_pair_ready_count, 0)
            self.assertEqual(row.odoo_pair_preflight_ready_count, 0)
            self.assertEqual(row.guarded_review_batch_count, 0)
            self.assertEqual(row.public_validation_unsafe_key_count, 0)
            self.assertTrue(row.recommended_period_start)
            self.assertTrue(row.recommended_period_end)
            self.assertIn("canonical trial balance", row.required_private_evidence_text)
            self.assertIn("public aggregate bridge", row.required_public_receipt_text)
            self.assertIn("Reporting Consumer Proof Checklist", row.safe_odoo_surface_text)
            self.assertIn("odoo_armosphera_private_export_preflight.py", row.private_preflight_command_template)
            self.assertIn("docs/odoo-armenia-", row.public_receipt_validation_path)
            self.assertTrue(row.requires_private_exports)
            self.assertTrue(row.requires_private_preflight)
            self.assertTrue(row.requires_public_receipt_validation)
            self.assertTrue(row.requires_odoo_pair_preflight)
            self.assertTrue(row.requires_guarded_import_review)
            self.assertTrue(row.requires_reporting_publication_review)
            self.assertFalse(row.stores_private_file_paths)
            self.assertFalse(row.stores_private_file_names)
            self.assertFalse(row.stores_private_hashes)
            self.assertFalse(row.stores_source_rows)
            self.assertFalse(row.stores_amounts_or_totals)
            self.assertFalse(row.stores_credentials)
            self.assertFalse(row.stores_certificates)
            self.assertFalse(row.stores_private_keys)
            self.assertFalse(row.imports_files)
            self.assertFalse(row.confirms_batches)
            self.assertFalse(row.publishes_reports)
            self.assertFalse(row.posts_journals)
            self.assertFalse(row.creates_odoo_accounting_records)
            self.assertFalse(row.calls_external_services)
            self.assertFalse(row.calls_ai_models)
            self.assertFalse(row.clears_owner_gates)

    def test_reporting_current_data_action_plan_actions_open_safe_surfaces(self):
        """Action-plan buttons navigate only to existing read-only review surfaces."""
        if not self.reporting_current_data_action_view_exists:
            self.skipTest("current data action view not present")
        row = self.env["l10n_am.external.reporting.current.data.action.line"].search([], limit=1)
        self.assertTrue(row)
        before = {
            "receipts": self.env["l10n_am.external.private.export.receipt"].search_count([]),
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }

        proof_action = row.action_open_proof_line()
        receipt_action = row.action_open_private_export_receipts()
        handoff_action = row.action_open_private_export_handoff_queue()
        pair_action = row.action_open_daily_pair_readiness()

        self.assertEqual(proof_action["res_model"], "l10n_am.external.reporting.consumer.proof.line")
        self.assertEqual(proof_action["res_id"], row.proof_line_id.id)
        self.assertEqual(receipt_action["res_model"], "l10n_am.external.private.export.receipt")
        self.assertIn(("dataset_owner", "=", "Armosphera LLC"), receipt_action["domain"])
        self.assertIn(("source_family", "=", "armenian_software"), receipt_action["domain"])
        self.assertEqual(handoff_action["res_model"], "l10n_am.external.private.export.handoff.line")
        self.assertIn(("dataset_owner", "=", "Armosphera LLC"), handoff_action["domain"])
        self.assertEqual(pair_action["res_model"], "l10n_am.external.daily.import.pair.line")
        self.assertIn(("latest_private_export_receipt_id", "!=", False), pair_action["domain"])

        after = {
            "receipts": self.env["l10n_am.external.private.export.receipt"].search_count([]),
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }
        self.assertEqual(after, before)

    def test_reporting_current_data_action_plan_query_has_no_accounting_side_effects(self):
        """Reading action-plan rows does not create imports, receipts, reports, or journals."""
        if not self.reporting_current_data_action_view_exists:
            self.skipTest("current data action view not present")
        before = {
            "receipts": self.env["l10n_am.external.private.export.receipt"].search_count([]),
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "summaries": self.env["l10n_am.external.financial.statement.summary.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }
        rows = self.env["l10n_am.external.reporting.current.data.action.line"].search([])
        rows.mapped("action_status")
        rows.mapped("public_receipt_validation_path")
        rows.mapped("private_preflight_command_template")
        after = {
            "receipts": self.env["l10n_am.external.private.export.receipt"].search_count([]),
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "summaries": self.env["l10n_am.external.financial.statement.summary.line"].search_count([]),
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
