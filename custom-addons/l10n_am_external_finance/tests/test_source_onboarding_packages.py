import base64
import csv
import io
import json

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_external_finance")
class TestSourceOnboardingPackages(TransactionCase):
    """Verify source onboarding packages are complete and non-operational."""

    def test_seeded_packages_cover_all_source_families(self):
        Package = self.env["l10n_am.external.onboarding.package"]
        packages = Package.search([("active", "=", True)])

        self.assertEqual(len(packages), 4)
        self.assertEqual(
            set(packages.mapped("source_family")),
            {"armenian_software", "one_c", "uae", "generic"},
        )
        self.assertTrue(all(package.import_mode == "both" for package in packages))
        self.assertTrue(all(package.onboarding_status == "ready_for_operator" for package in packages))
        self.assertTrue(all(package.question_count == 14 for package in packages))
        self.assertTrue(all(package.required_question_count == 13 for package in packages))
        self.assertTrue(all(package.blocking_question_count == 13 for package in packages))
        self.assertTrue(all(package.family_guidance_count == 1 for package in packages))
        self.assertTrue(all(package.trial_balance_template_header_count == 8 for package in packages))
        self.assertTrue(all(package.general_ledger_template_header_count == 10 for package in packages))

    def test_package_json_carries_template_and_safety_contract(self):
        package = self.env.ref(
            "l10n_am_external_finance.source_onboarding_package_armenian_software"
        )
        payload = json.loads(package.package_json)

        self.assertEqual(payload["schema"], "odoo_armenia_external_onboarding_package.v1")
        self.assertEqual(payload["source_family"], "armenian_software")
        self.assertEqual(payload["import_mode"], "both")
        self.assertEqual(payload["status"], "ready_for_operator")
        self.assertEqual(payload["counts"]["questions"], 14)
        self.assertEqual(payload["counts"]["required_questions"], 13)
        self.assertEqual(payload["counts"]["trial_balance_template_headers"], 8)
        self.assertEqual(payload["counts"]["general_ledger_template_headers"], 10)
        self.assertFalse(payload["safety"]["creates_source_profile"])
        self.assertFalse(payload["safety"]["imports_source_rows"])
        self.assertFalse(payload["safety"]["creates_mappings"])
        self.assertFalse(payload["safety"]["confirms_batches"])
        self.assertFalse(payload["safety"]["publishes_reports"])
        self.assertFalse(payload["safety"]["posts_journals"])
        self.assertFalse(payload["safety"]["owner_approval"])
        self.assertEqual(
            payload["answer_template"]["schema"],
            "odoo_armenia_external_source_intake_answers.v1",
        )
        self.assertEqual(
            payload["starter_templates"]["trial_balance"]["filename"],
            "odoo_armenia_armenian_software_trial_balance_template.csv",
        )
        self.assertEqual(payload["starter_templates"]["trial_balance"]["header_count"], 8)
        self.assertEqual(payload["starter_templates"]["general_ledger"]["header_count"], 10)
        self.assertFalse(payload["starter_templates"]["trial_balance"]["imports_source_rows"])
        self.assertFalse(payload["starter_templates"]["general_ledger"]["imports_source_rows"])
        self.assertIn("հաշիվ", payload["starter_templates"]["trial_balance"]["csv"])
        self.assertIn("ամսաթիվ", payload["starter_templates"]["general_ledger"]["csv"])
        self.assertTrue(payload["next_actions"])

    def test_starter_csv_templates_are_header_only_and_family_aware(self):
        package_expectations = {
            "source_onboarding_package_armenian_software": ("հաշիվ", "ամսաթիվ"),
            "source_onboarding_package_one_c": ("Счет", "Дата"),
            "source_onboarding_package_uae": ("account code", "posting date"),
            "source_onboarding_package_generic": ("account_code", "posting_date"),
        }

        for xml_id, (trial_balance_first_header, general_ledger_first_header) in package_expectations.items():
            package = self.env.ref("l10n_am_external_finance.%s" % xml_id)
            trial_balance_rows = list(csv.reader(io.StringIO(package.trial_balance_template_csv)))
            general_ledger_rows = list(csv.reader(io.StringIO(package.general_ledger_template_csv)))

            self.assertEqual(len(trial_balance_rows), 1)
            self.assertEqual(len(general_ledger_rows), 1)
            self.assertEqual(len(trial_balance_rows[0]), 8)
            self.assertEqual(len(general_ledger_rows[0]), 10)
            self.assertEqual(trial_balance_rows[0][0], trial_balance_first_header)
            self.assertEqual(general_ledger_rows[0][0], general_ledger_first_header)

    def test_package_actions_are_handoffs_only(self):
        package = self.env.ref(
            "l10n_am_external_finance.source_onboarding_package_armenian_software"
        )
        before_intakes = self.env["l10n_am.external.source.intake"].search_count([])
        before_profiles = self.env["l10n_am.external.source.profile"].search_count([])
        before_runs = self.env["l10n_am.external.import.run"].search_count([])
        before_batches = self.env["l10n_am.external.import.batch"].search_count([])

        template_action = package.action_open_answer_template()
        questions_action = package.action_open_questions()
        import_action = package.action_import_answer_template()
        trial_balance_template_action = package.action_open_trial_balance_template_csv()
        general_ledger_template_action = package.action_open_general_ledger_template_csv()

        self.assertEqual(template_action["res_model"], "l10n_am.external.source.answer.template")
        self.assertEqual(template_action["res_id"], package.answer_template_id.id)
        self.assertEqual(questions_action["res_model"], "l10n_am.external.source.question")
        self.assertEqual(import_action["res_model"], "l10n_am.external.source.answer.import.wizard")
        self.assertEqual(import_action["target"], "new")
        self.assertEqual(import_action["context"]["default_template_id"], package.answer_template_id.id)
        self.assertIn("default_answer_template_json", import_action["context"])
        self.assertEqual(trial_balance_template_action["type"], "ir.actions.act_url")
        self.assertEqual(general_ledger_template_action["type"], "ir.actions.act_url")
        self.assertIn("data:text/csv", trial_balance_template_action["url"])
        trial_balance_payload = trial_balance_template_action["url"].split(",", 1)[1]
        trial_balance_csv = base64.b64decode(trial_balance_payload).decode("utf-8-sig")
        self.assertEqual(list(csv.reader(io.StringIO(trial_balance_csv)))[0][0], "հաշիվ")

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
