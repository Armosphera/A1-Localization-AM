# Part of l10n_am_external_finance. See LICENSE for copyright/license details.

from collections import Counter

from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_external_finance")
class TestOpeningStatementCases(TransactionCase):
    """Verify synthetic external TB/GL statement cases stay review-only."""

    def test_case_catalog_covers_statement_flow(self):
        cases = self.env["l10n_am.external.opening.statement.case"].search([])
        self.assertEqual(len(cases), 8)
        self.assertEqual(cases.filtered("active"), cases)

        self.assertEqual(
            set(cases.mapped("key")),
            {
                "armenian_tb_opening_current_assets",
                "armenian_tb_opening_current_liabilities",
                "one_c_gl_income_activity",
                "uae_gl_expense_activity",
                "generic_balance_sheet_consumer",
                "generic_profit_loss_consumer",
                "one_c_ratio_trend_consumer",
                "uae_dashboard_consumer",
            },
        )

        family_counts = Counter(cases.mapped("case_family"))
        self.assertEqual(family_counts["opening_balance"], 2)
        self.assertEqual(family_counts["current_period_activity"], 2)
        self.assertEqual(family_counts["statement_consumer"], 2)
        self.assertEqual(family_counts["analysis_ratio_trend"], 1)
        self.assertEqual(family_counts["dashboard"], 1)

        self.assertEqual(
            set(cases.mapped("source_family")),
            {"armenian_software", "one_c", "uae", "generic"},
        )
        self.assertIn("trial_balance", set(cases.mapped("import_kind")))
        self.assertIn("general_ledger", set(cases.mapped("import_kind")))
        self.assertIn("both", set(cases.mapped("import_kind")))
        self.assertIn(
            "l10n_am.external.financial.statement.summary.line",
            set(cases.mapped("target_model")),
        )
        self.assertIn("l10n_am.external.profit.loss.line", set(cases.mapped("target_model")))
        self.assertIn(
            "l10n_am.external.balance.sheet.presentation.line",
            set(cases.mapped("target_model")),
        )
        self.assertIn("l10n_am.external.financial.ratio", set(cases.mapped("target_model")))
        self.assertIn("l10n_am.external.finance.dashboard", set(cases.mapped("target_model")))

        for case in cases:
            self.assertTrue(case.metadata_only)
            self.assertTrue(case.synthetic_only)
            self.assertTrue(case.review_only)
            self.assertFalse(case.uses_private_data)
            self.assertFalse(case.imports_files)
            self.assertFalse(case.stores_source_rows)
            self.assertFalse(case.stores_amounts_or_totals)
            self.assertFalse(case.creates_import_runs)
            self.assertFalse(case.confirms_batches)
            self.assertFalse(case.publishes_reports)
            self.assertFalse(case.creates_odoo_accounting_records)
            self.assertFalse(case.posts_journals)
            self.assertFalse(case.calls_external_services)
            self.assertFalse(case.calls_ai_models)
            self.assertFalse(case.clears_external_freshness_gate)
            self.assertFalse(case.clears_owner_gates)
            self.assertFalse(case.production_ready)

    def test_case_catalog_has_read_only_surface(self):
        model = self.env["ir.model"].search(
            [("model", "=", "l10n_am.external.opening.statement.case")],
            limit=1,
        )
        self.assertTrue(model)
        access = self.env["ir.model.access"].search([
            ("model_id", "=", model.id),
            ("perm_read", "=", True),
            ("perm_create", "=", False),
            ("perm_write", "=", False),
            ("perm_unlink", "=", False),
        ])
        self.assertTrue(access)
        self.assertGreaterEqual(
            self.env["ir.ui.view"].search_count(
                [("model", "=", "l10n_am.external.opening.statement.case")]
            ),
            3,
        )
        self.assertTrue(
            self.env["ir.actions.act_window"].search(
                [("res_model", "=", "l10n_am.external.opening.statement.case")],
                limit=1,
            )
        )

    def test_case_catalog_rejects_unsafe_rows(self):
        with self.assertRaises(ValidationError):
            self.env["l10n_am.external.opening.statement.case"].create({
                "key": "unsafe_posting_case",
                "name": "Unsafe posting case",
                "case_family": "opening_balance",
                "source_family": "generic",
                "import_kind": "trial_balance",
                "statement_section": "asset_current",
                "target_model": "l10n_am.external.financial.statement.summary.line",
                "proof_gate_name": "external_finance_reporting_readiness_gate",
                "opening_balance_policy": "Unsafe test opening policy.",
                "current_period_policy": "Unsafe test period policy.",
                "statement_output_text": "Unsafe test statement output.",
                "expected_consumer_text": "Unsafe test consumer output.",
                "target_model_text": "Unsafe test target model.",
                "safety_message": "Unsafe test row should be rejected.",
                "posts_journals": True,
            })
