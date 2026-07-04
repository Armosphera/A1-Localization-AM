import base64

from odoo.addons.l10n_am_external_finance.models.external_finance import (
    SOURCE_INTAKE_OWNER_APPROVAL_PHRASE,
)
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_external_finance")
class TestFilePairImportWizard(TransactionCase):
    def _csv_payload(self, text):
        return base64.b64encode(text.encode("utf-8-sig"))

    def _snapshot_counts(self):
        return {
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }

    def _assert_counts_unchanged(self, before):
        self.assertEqual(self._snapshot_counts(), before)

    def _approved_both_profile(self):
        intake = self.env["l10n_am.external.source.intake"].create({
            "name": "TEMP pair import Armenian source intake",
            "source_family": "armenian_software",
            "software_name": "TEMP Armenian TB/GL source",
            "import_mode": "both",
            "expected_import_frequency": "daily",
            "freshness_tolerance_days": 1,
            "delivery_method": "manual_upload",
            "file_format": "csv",
            "delimiter": ",",
            "language": "hy",
            "has_sample_file": True,
            "sample_file_name": "armenian-pair.csv",
            "sample_file_checksum": "sha256:test-armenian-pair",
            "header_row_status": "yes",
            "account_code_sample": "1110",
            "currency_source": "single_company_currency",
            "chart_alignment_status": "needs_mapping",
            "trial_balance_headers": (
                "հաշիվ,հաշվի անվանում,սկզբնական դեբետ,սկզբնական կրեդիտ,"
                "դեբետ,կրեդիտ,վերջնական դեբետ,վերջնական կրեդիտ"
            ),
            "general_ledger_headers": (
                "ամսաթիվ,գրանցում,մատյան,փաստաթուղթ,գործընկեր,հաշիվ,"
                "հաշվի անվանում,նկարագրություն,դեբետ,կրեդիտ"
            ),
            "approval_status": "answers_collected",
        })
        self.env["l10n_am.external.source.intake.approval.wizard"].create({
            "intake_id": intake.id,
            "reviewer_name": "TEMP pair import test",
            "approval_phrase": SOURCE_INTAKE_OWNER_APPROVAL_PHRASE,
            "safety_acknowledged": True,
        }).action_approve_source_intake()
        intake.action_create_source_profile()
        self.env.flush_all()
        return intake.profile_id

    def _ready_private_receipt(self, profile):
        return self.env["l10n_am.external.private.export.receipt"].create({
            "name": "TEMP ready private export receipt",
            "dataset_owner": "Armosphera LLC",
            "profile_id": profile.id,
            "source_family": profile.source_family,
            "import_mode": "both",
            "receipt_status": "private_exports_ready_for_guarded_import_review",
            "required_file_count": 2,
            "supplied_file_count": 2,
            "missing_file_count": 0,
            "header_ready_count": 2,
            "sample_ready_count": 2,
            "can_proceed_to_guarded_import_review": True,
            "odoo_pair_preflight_status": "odoo_pair_preflight_ready",
            "odoo_pair_preflight_ready": True,
            "odoo_pair_preflight_header_ready_count": 2,
            "odoo_pair_preflight_sample_ready_count": 2,
            "public_pending_receipt": False,
            "reads_private_files": True,
            "next_action_code": "run_guarded_pair_import",
        })

    def _trial_balance_csv(self):
        return (
            "հաշիվ,հաշվի անվանում,սկզբնական դեբետ,սկզբնական կրեդիտ,"
            "դեբետ,կրեդիտ,վերջնական դեբետ,վերջնական կրեդիտ\n"
            "1110,Դրամարկղ,0,0,100.00,0,100.00,0\n"
            "6110,Հասույթ,0,0,0,100.00,0,100.00\n"
        )

    def _general_ledger_csv(self):
        return (
            "ամսաթիվ,գրանցում,մատյան,փաստաթուղթ,գործընկեր,հաշիվ,"
            "հաշվի անվանում,նկարագրություն,դեբետ,կրեդիտ\n"
            "2026-07-03,ԳՐ-001,ԳՄ,Փ-001,Գործընկեր,1110,Դրամարկղ,Տող,100.00,0\n"
            "2026-07-03,ԳՐ-001,ԳՄ,Փ-001,Գործընկեր,6110,Հասույթ,Տող,0,100.00\n"
        )

    def _bad_general_ledger_csv(self):
        return (
            "ամսաթիվ,գրանցում,մատյան,փաստաթուղթ,գործընկեր,հաշիվ,"
            "հաշվի անվանում,նկարագրություն,դեբետ,կրեդիտ\n"
            "2026-07-03,ԳՐ-001,ԳՄ,Փ-001,Գործընկեր,1110,Դրամարկղ,Տող,100.00,100.00\n"
        )

    def _pair_wizard(self, profile, general_ledger_csv=None):
        return self.env["l10n_am.external.file.pair.import.wizard"].create({
            "profile_id": profile.id,
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
            "trial_balance_file_name": "armenian-tb.csv",
            "trial_balance_file": self._csv_payload(self._trial_balance_csv()),
            "general_ledger_file_name": "armenian-gl.csv",
            "general_ledger_file": self._csv_payload(general_ledger_csv or self._general_ledger_csv()),
        })

    def _add_synthetic_statement_mappings(self, profile):
        self.env["l10n_am.external.account.map"].create({
            "profile_id": profile.id,
            "external_account_code": "1110",
            "external_account_name": "Դրամարկղ",
            "mapping_status": "synthetic",
            "statement_section": "asset_current",
            "normal_balance": "debit",
        })
        self.env["l10n_am.external.account.map"].create({
            "profile_id": profile.id,
            "external_account_code": "6110",
            "external_account_name": "Հասույթ",
            "mapping_status": "synthetic",
            "statement_section": "income",
            "normal_balance": "credit",
        })

    def test_pair_import_blocks_until_daily_checklist_safe(self):
        profile = self.env["l10n_am.external.source.profile"].create({
            "name": "TEMP pair import blocked profile",
            "source_family": "generic",
            "import_mode": "both",
            "source_of_record_role": "primary_external",
            "expected_import_frequency": "daily",
            "freshness_tolerance_days": 1,
            "allow_odoo_journal_posting": False,
        })
        before = self._snapshot_counts()
        wizard = self._pair_wizard(profile)

        with self.assertRaisesRegex(UserError, "Daily import is not safe"):
            wizard.action_import_pair_for_review()
        self._assert_counts_unchanged(before)

    def test_pair_import_blocks_linked_receipt_before_pair_preflight_ready(self):
        receipt = self.env.ref(
            "l10n_am_external_finance.external_private_export_receipt_armosphera_pending"
        )
        before = self._snapshot_counts()
        wizard = self._pair_wizard(receipt.profile_id)
        wizard.private_export_receipt_id = receipt

        with self.assertRaisesRegex(UserError, "private export pair is not ready"):
            wizard.action_import_pair_for_review()
        self._assert_counts_unchanged(before)

    def test_pair_import_creates_two_draft_review_batches_without_accounting_moves(self):
        profile = self._approved_both_profile()
        before = self._snapshot_counts()
        wizard = self._pair_wizard(profile)

        action = wizard.action_import_pair_for_review()
        batch_ids = action["domain"][0][2]
        batches = self.env["l10n_am.external.import.batch"].browse(batch_ids)
        runs = batches.mapped("run_id")

        self.assertEqual(action["res_model"], "l10n_am.external.import.batch")
        self.assertEqual(set(batches.mapped("import_kind")), {"trial_balance", "general_ledger"})
        self.assertEqual(set(batches.mapped("state")), {"draft"})
        self.assertEqual(sum(len(batch.line_ids) for batch in batches), 4)
        self.assertEqual(set(runs.mapped("state")), {"parsed"})
        self.assertEqual(set(runs.mapped("report_publication_status")), {"blocked"})
        self.assertEqual(set(batches.mapped("review_queue_status")), {"needs_account_mapping"})
        self.assertEqual(set(batches.mapped("review_next_action_code")), {"prepare_account_mappings"})
        self.assertFalse(any(batches.mapped("ready_for_review_signoff")))
        self.assertFalse(any(batches.mapped("ready_for_read_only_confirmation")))
        self.assertFalse(wizard.trial_balance_file)
        self.assertFalse(wizard.general_ledger_file)

        self._add_synthetic_statement_mappings(profile)
        batches.action_recompute_validation()
        batches.invalidate_recordset()
        self.assertEqual(set(batches.mapped("review_queue_status")), {"ready_for_review"})
        self.assertEqual(set(batches.mapped("review_next_action_code")), {"mark_reviewed"})
        self.assertTrue(all(batches.mapped("ready_for_review_signoff")))

        batches.action_mark_reviewed()
        batches.invalidate_recordset()
        self.assertEqual(set(batches.mapped("state")), {"reviewed"})
        self.assertEqual(set(batches.mapped("review_queue_status")), {"ready_for_read_only_confirmation"})
        self.assertEqual(set(batches.mapped("review_next_action_code")), {"confirm_read_only"})
        self.assertTrue(all(batches.mapped("ready_for_read_only_confirmation")))

        batches.action_confirm_read_only()
        batches.invalidate_recordset()
        self.assertEqual(set(batches.mapped("state")), {"confirmed"})
        self.assertEqual(set(batches.mapped("review_queue_status")), {"confirmed_read_only"})
        after = self._snapshot_counts()
        self.assertEqual(after["runs"], before["runs"] + 2)
        self.assertEqual(after["batches"], before["batches"] + 2)
        self.assertEqual(after["lines"], before["lines"] + 4)
        self.assertEqual(after["moves"], before["moves"])
        self.assertEqual(after["move_lines"], before["move_lines"])

    def test_pair_import_links_ready_private_receipt_to_review_batches(self):
        profile = self._approved_both_profile()
        receipt = self._ready_private_receipt(profile)
        before = self._snapshot_counts()
        wizard = self._pair_wizard(profile)
        wizard.private_export_receipt_id = receipt

        action = wizard.action_import_pair_for_review()
        batch_ids = action["domain"][0][2]
        batches = self.env["l10n_am.external.import.batch"].browse(batch_ids)
        pair_keys = set(batches.mapped("pair_import_group_key"))
        receipt.invalidate_recordset()

        self.assertEqual(len(batches), 2)
        self.assertEqual(set(batches.mapped("private_export_receipt_id").ids), {receipt.id})
        self.assertEqual(len(pair_keys), 1)
        self.assertTrue(next(iter(pair_keys)).startswith("private-receipt-%s-" % receipt.id))
        self.assertEqual(set(receipt.review_batch_ids.ids), set(batches.ids))
        self.assertEqual(receipt.review_batch_count, 2)
        review_action = receipt.action_open_review_batches()
        self.assertEqual(review_action["res_model"], "l10n_am.external.import.batch")
        self.assertEqual(review_action["domain"], [("private_export_receipt_id", "=", receipt.id)])
        after = self._snapshot_counts()
        self.assertEqual(after["runs"], before["runs"] + 2)
        self.assertEqual(after["batches"], before["batches"] + 2)
        self.assertEqual(after["lines"], before["lines"] + 4)
        self.assertEqual(after["moves"], before["moves"])
        self.assertEqual(after["move_lines"], before["move_lines"])

    def test_pair_import_rolls_back_trial_balance_when_general_ledger_fails(self):
        profile = self._approved_both_profile()
        before = self._snapshot_counts()
        wizard = self._pair_wizard(profile, self._bad_general_ledger_csv())

        with self.assertRaisesRegex(UserError, "both debit and credit"):
            wizard.action_import_pair_for_review()
        self._assert_counts_unchanged(before)
