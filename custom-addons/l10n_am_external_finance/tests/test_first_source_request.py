# Part of l10n_am_external_finance. See LICENSE for copyright/license details.

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_external_finance")
class TestExternalFinanceFirstSourceRequest(TransactionCase):
    """Verify first-source answer requests are complete and read-only."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cr.execute("""
            SELECT table_name FROM information_schema.views
            WHERE table_schema = 'public'
              AND table_name = 'l10n_am_external_first_source_request_line'
        """)
        cls.request_view_exists = bool(cls.cr.fetchone())

    def test_first_source_request_view_present(self):
        self.assertTrue(
            self.request_view_exists,
            "l10n_am_external_first_source_request_line SQL view should exist after upgrade",
        )

    def test_first_source_requests_cover_primary_profiles(self):
        if not self.request_view_exists:
            self.skipTest("first source request view not present")
        primary_count = self.env["l10n_am.external.source.profile"].search_count([
            ("source_of_record_role", "=", "primary_external"),
            ("active", "=", True),
        ])
        request_rows = self.env["l10n_am.external.first.source.request.line"].search([])

        self.assertEqual(len(request_rows), primary_count)
        self.assertGreaterEqual(len(request_rows), 4)
        self.assertEqual(
            set(request_rows.mapped("source_family")),
            {"armenian_software", "one_c", "uae", "generic"},
        )
        import_ready_rows = self.env["l10n_am.external.first.source.request.line"]
        collect_answer_rows = self.env["l10n_am.external.first.source.request.line"]
        for row in request_rows:
            self.assertIn(row.request_status, ("collect_answers", "import_ready"))
            if row.request_status == "collect_answers":
                collect_answer_rows |= row
                self.assertEqual(row.action_status, "collect_first_source_answers")
                self.assertTrue(row.answer_needed)
                self.assertFalse(row.import_needed)
                self.assertFalse(row.safe_to_import)
            else:
                import_ready_rows |= row
                self.assertEqual(row.action_status, "import_first_dataset")
                self.assertFalse(row.answer_needed)
                self.assertTrue(row.import_needed)
                self.assertTrue(row.safe_to_import)
            self.assertFalse(row.owner_review_needed)
            self.assertTrue(row.onboarding_package_id)
            self.assertTrue(row.answer_template_id)
            self.assertTrue(row.has_answer_template)
            self.assertTrue(row.has_starter_csv)
            self.assertGreaterEqual(row.question_count, 14)
            self.assertGreaterEqual(row.required_question_count, 13)
            self.assertGreaterEqual(row.blocking_question_count, 13)
            self.assertGreaterEqual(row.trial_balance_template_header_count, 8)
            self.assertGreaterEqual(row.general_ledger_template_header_count, 10)
            self.assertIn("software_name", row.required_answer_fields)
            self.assertIn("trial_balance_headers", row.required_answer_fields)
            self.assertIn("general_ledger_headers", row.required_answer_fields)
            self.assertFalse(row.creates_source_profile)
            self.assertFalse(row.imports_source_rows)
            self.assertFalse(row.creates_mappings)
            self.assertFalse(row.confirms_batches)
            self.assertFalse(row.publishes_reports)
            self.assertFalse(row.posts_journals)
            self.assertFalse(row.owner_approval)
            self.assertFalse(row.profile_id.allow_odoo_journal_posting)

        self.assertGreaterEqual(len(collect_answer_rows), 3)
        for row in import_ready_rows:
            checklist = self.env["l10n_am.external.daily.import.checklist.line"].search([
                ("profile_id", "=", row.profile_id.id),
            ])
            self.assertEqual(len(checklist), 1)
            self.assertGreater(checklist.profile_created_source_intake_count, 0)
            self.assertEqual(checklist.missing_answer_source_intake_count, 0)
            self.assertFalse(checklist.allow_odoo_journal_posting)

    def test_request_actions_are_handoffs_only(self):
        if not self.request_view_exists:
            self.skipTest("first source request view not present")
        request = self.env["l10n_am.external.first.source.request.line"].search([
            ("source_family", "=", "armenian_software"),
        ], limit=1)
        self.assertTrue(request)
        before = {
            "intakes": self.env["l10n_am.external.source.intake"].search_count([]),
            "profiles": self.env["l10n_am.external.source.profile"].search_count([]),
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
        }

        template_action = request.action_open_answer_template()
        package_action = request.action_open_onboarding_package()
        questions_action = request.action_open_questions()
        import_action = request.action_import_answer_template()

        self.assertEqual(template_action["res_model"], "l10n_am.external.source.answer.template")
        self.assertEqual(package_action["res_model"], "l10n_am.external.onboarding.package")
        self.assertEqual(questions_action["res_model"], "l10n_am.external.source.question")
        self.assertEqual(import_action["res_model"], "l10n_am.external.source.answer.import.wizard")
        self.assertEqual(import_action["target"], "new")

        after = {
            "intakes": self.env["l10n_am.external.source.intake"].search_count([]),
            "profiles": self.env["l10n_am.external.source.profile"].search_count([]),
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
        }
        self.assertEqual(after, before)
