import json

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_external_finance")
class TestSourceAnswerTemplates(TransactionCase):
    """Verify blank source-answer templates are complete and non-operational."""

    def test_seeded_templates_cover_all_source_families(self):
        Template = self.env["l10n_am.external.source.answer.template"]
        templates = Template.search([("active", "=", True)])

        self.assertEqual(len(templates), 4)
        self.assertEqual(
            set(templates.mapped("source_family")),
            {"armenian_software", "one_c", "uae", "generic"},
        )
        self.assertTrue(all(template.import_mode == "both" for template in templates))
        self.assertTrue(all(template.question_count == 14 for template in templates))
        self.assertTrue(all(template.required_question_count == 13 for template in templates))
        self.assertTrue(all(template.blocking_question_count == 13 for template in templates))
        self.assertTrue(all(template.family_guidance_count == 1 for template in templates))

    def test_template_json_is_blank_and_covers_required_fields(self):
        template = self.env.ref(
            "l10n_am_external_finance.source_answer_template_armenian_software"
        )
        payload = json.loads(template.template_json)

        self.assertEqual(
            payload["schema"],
            "odoo_armenia_external_source_intake_answers.v1",
        )
        self.assertEqual(payload["source_family"], "armenian_software")
        self.assertEqual(payload["import_mode"], "both")
        self.assertFalse(payload["safety"]["creates_source_profile"])
        self.assertFalse(payload["safety"]["imports_source_rows"])
        self.assertFalse(payload["safety"]["posts_journals"])
        self.assertFalse(payload["safety"]["owner_approval"])

        answers = payload["answers"]
        self.assertEqual(len(answers), 14)
        self.assertTrue(all(answer["answer"] is None for answer in answers))

        required_fields = {
            answer["target_field"]
            for answer in answers
            if answer["required_for_profile"]
        }
        self.assertEqual(
            required_fields,
            {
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
            },
        )

    def test_template_records_do_not_create_operational_records(self):
        before_intakes = self.env["l10n_am.external.source.intake"].search_count([])
        before_profiles = self.env["l10n_am.external.source.profile"].search_count([])
        before_runs = self.env["l10n_am.external.import.run"].search_count([])
        before_batches = self.env["l10n_am.external.import.batch"].search_count([])

        templates = self.env["l10n_am.external.source.answer.template"].search([])
        self.assertTrue(templates)
        for template in templates:
            json.loads(template.template_json)

        self.assertEqual(
            self.env["l10n_am.external.source.intake"].search_count([]),
            before_intakes,
        )
        self.assertEqual(
            self.env["l10n_am.external.source.profile"].search_count([]),
            before_profiles,
        )
        self.assertEqual(
            self.env["l10n_am.external.import.run"].search_count([]),
            before_runs,
        )
        self.assertEqual(
            self.env["l10n_am.external.import.batch"].search_count([]),
            before_batches,
        )
