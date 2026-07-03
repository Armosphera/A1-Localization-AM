from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_external_finance")
class TestSourceIntakeQuestions(TransactionCase):
    """Verify the first-source question packet covers the profile gate."""

    def test_question_packet_covers_required_intake_fields(self):
        Question = self.env["l10n_am.external.source.question"]
        questions = Question.search([("active", "=", True)])
        self.assertEqual(len(questions), 17)

        required_fields = set(questions.filtered("required_for_profile").mapped("target_field"))
        for field_name in (
            "software_name",
            "delivery_method",
            "file_format",
            "delimiter",
            "language",
            "has_sample_file",
            "header_row_status",
            "account_code_sample",
            "currency_source",
            "chart_alignment_status",
            "trial_balance_headers",
            "general_ledger_headers",
            "freshness_tolerance_days",
        ):
            self.assertIn(field_name, required_fields)

        self.assertEqual(
            len(questions.filtered(lambda question: question.required_for_profile)),
            13,
        )
        self.assertEqual(
            len(questions.filtered(lambda question: question.blocks_profile_creation)),
            13,
        )

    def test_question_packet_has_family_specific_guidance(self):
        Question = self.env["l10n_am.external.source.question"]
        family_questions = Question.search([("source_family", "!=", "all"), ("active", "=", True)])
        self.assertEqual(
            set(family_questions.mapped("source_family")),
            {"armenian_software", "one_c", "uae", "generic"},
        )
        self.assertTrue(all(not question.blocks_profile_creation for question in family_questions))
        self.assertTrue(all(not question.required_for_profile for question in family_questions))

    def test_question_packet_does_not_create_intakes_or_profiles(self):
        Question = self.env["l10n_am.external.source.question"]
        before_intakes = self.env["l10n_am.external.source.intake"].search_count([])
        before_profiles = self.env["l10n_am.external.source.profile"].search_count([])

        questions = Question.search([])
        self.assertTrue(questions)
        self.assertTrue(all("Do not" in question.safety_message for question in questions))

        self.assertEqual(
            self.env["l10n_am.external.source.intake"].search_count([]),
            before_intakes,
        )
        self.assertEqual(
            self.env["l10n_am.external.source.profile"].search_count([]),
            before_profiles,
        )
