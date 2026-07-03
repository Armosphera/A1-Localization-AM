import json

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_external_finance")
class TestSourceAnswerImportWizard(TransactionCase):
    """Verify filled answer templates create intake packets only."""

    def _filled_payload(self, template):
        payload = json.loads(template.template_json)
        answers = {
            "software_name": "Armenian Accounting Software Pilot",
            "delivery_method": "manual_upload",
            "file_format": "csv",
            "csv_delimiter": ",",
            "export_language": "hy",
            "sample_export_file": {
                "provided": True,
                "file_name": "trial-balance-sample.csv",
                "checksum": "sample-checksum",
            },
            "header_row_status": "yes",
            "account_code_sample": "1110",
            "currency_source": "single_company_currency",
            "chart_alignment_status": "needs_mapping",
            "trial_balance_headers": "Account Code, Account Name, Debit, Credit",
            "general_ledger_headers": "Date, Document, Account, Debit, Credit",
            "freshness_tolerance_days": 1,
            "armenian_software_export_menu": "Accounting reports > Trial balance",
        }
        for row in payload["answers"]:
            row["answer"] = answers.get(row["question_key"])
        return json.dumps(payload, ensure_ascii=False)

    def test_blank_template_validation_does_not_create_records(self):
        template = self.env.ref(
            "l10n_am_external_finance.source_answer_template_armenian_software"
        )
        before_intakes = self.env["l10n_am.external.source.intake"].search_count([])
        before_profiles = self.env["l10n_am.external.source.profile"].search_count([])
        before_runs = self.env["l10n_am.external.import.run"].search_count([])
        before_batches = self.env["l10n_am.external.import.batch"].search_count([])

        wizard = self.env["l10n_am.external.source.answer.import.wizard"].create({
            "template_id": template.id,
            "answer_template_json": template.template_json,
        })
        with self.assertRaises(UserError):
            wizard.action_create_source_intake()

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

    def test_filled_template_creates_intake_only_for_owner_review(self):
        template = self.env.ref(
            "l10n_am_external_finance.source_answer_template_armenian_software"
        )
        before_profiles = self.env["l10n_am.external.source.profile"].search_count([])
        before_runs = self.env["l10n_am.external.import.run"].search_count([])
        before_batches = self.env["l10n_am.external.import.batch"].search_count([])

        wizard = self.env["l10n_am.external.source.answer.import.wizard"].create({
            "template_id": template.id,
            "answer_template_json": self._filled_payload(template),
        })
        result = wizard.action_create_source_intake()
        intake = self.env["l10n_am.external.source.intake"].browse(result["res_id"])
        try:
            self.assertTrue(intake.exists())
            self.assertEqual(intake.software_name, "Armenian Accounting Software Pilot")
            self.assertEqual(intake.source_family, "armenian_software")
            self.assertEqual(intake.import_mode, "both")
            self.assertEqual(intake.approval_status, "answers_collected")
            self.assertEqual(intake.readiness_status, "needs_owner_review")
            self.assertEqual(intake.missing_answer_count, 0)
            self.assertFalse(intake.profile_id)
            self.assertIn("Accounting reports > Trial balance", intake.notes)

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
        finally:
            intake.unlink()
