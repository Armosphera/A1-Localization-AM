import json

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


APPROVAL_PHRASE = "I approve this external source intake"


@tagged("post_install", "-at_install", "l10n_am_external_finance")
class TestSourceIntakeApprovalWizard(TransactionCase):
    """Verify source-intake owner approval is explicit and side-effect free."""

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

    def _create_intake(self):
        template = self.env.ref("l10n_am_external_finance.source_answer_template_armenian_software")
        wizard = self.env["l10n_am.external.source.answer.import.wizard"].create({
            "template_id": template.id,
            "answer_template_json": self._filled_payload(template),
        })
        action = wizard.action_create_source_intake()
        return self.env["l10n_am.external.source.intake"].browse(action["res_id"])

    def test_direct_owner_approval_is_blocked(self):
        intake = self._create_intake()
        try:
            with self.assertRaises(UserError):
                intake.write({"approval_status": "owner_approved"})
            self.assertEqual(intake.approval_status, "answers_collected")
            self.assertEqual(intake.readiness_status, "needs_owner_review")
            self.assertFalse(intake.profile_creation_allowed)

            with self.assertRaises(UserError):
                self.env["l10n_am.external.source.intake"].create({
                    "name": "Direct owner-approved intake",
                    "approval_status": "owner_approved",
                })
        finally:
            intake.unlink()

    def test_owner_approval_wizard_requires_phrase_and_acknowledgement(self):
        intake = self._create_intake()
        try:
            with self.assertRaises(UserError):
                self.env["l10n_am.external.source.intake.approval.wizard"].create({
                    "intake_id": intake.id,
                    "reviewer_name": "Owner",
                    "approval_phrase": "approve",
                    "safety_acknowledged": True,
                }).action_approve_source_intake()

            with self.assertRaises(UserError):
                self.env["l10n_am.external.source.intake.approval.wizard"].create({
                    "intake_id": intake.id,
                    "reviewer_name": "Owner",
                    "approval_phrase": APPROVAL_PHRASE,
                    "safety_acknowledged": False,
                }).action_approve_source_intake()

            self.assertEqual(intake.approval_status, "answers_collected")
            self.assertEqual(intake.readiness_status, "needs_owner_review")
        finally:
            intake.unlink()

    def test_owner_approval_wizard_enables_profile_creation_without_side_effects(self):
        intake = self._create_intake()
        tracked_models = {
            "profiles": "l10n_am.external.source.profile",
            "runs": "l10n_am.external.import.run",
            "batches": "l10n_am.external.import.batch",
            "lines": "l10n_am.external.import.line",
            "moves": "account.move",
            "move_lines": "account.move.line",
        }
        before = {
            key: self.env[model].search_count([])
            for key, model in tracked_models.items()
        }
        try:
            action = self.env["l10n_am.external.source.intake.approval.wizard"].create({
                "intake_id": intake.id,
                "reviewer_name": "Owner",
                "approval_phrase": APPROVAL_PHRASE,
                "safety_acknowledged": True,
                "decision_notes": "Approved for source profile creation only.",
            }).action_approve_source_intake()

            self.assertEqual(action["res_model"], "l10n_am.external.source.intake")
            self.assertEqual(action["res_id"], intake.id)
            self.assertEqual(intake.approval_status, "owner_approved")
            self.assertEqual(intake.readiness_status, "ready_for_profile")
            self.assertTrue(intake.profile_creation_allowed)
            self.assertFalse(intake.profile_id)
            self.assertIn("Owner-approved source intake by Owner", intake.notes)

            after = {
                key: self.env[model].search_count([])
                for key, model in tracked_models.items()
            }
            self.assertEqual(after, before)
        finally:
            intake.unlink()
