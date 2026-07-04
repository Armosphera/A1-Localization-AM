import base64
import json

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_external_finance")
class TestFilePairPreflightWizard(TransactionCase):
    """Verify paired TB/GL preflight before guarded import runs."""

    def _csv_payload(self, text):
        return base64.b64encode(text.encode("utf-8-sig"))

    def _snapshot_counts(self):
        return {
            "profiles": self.env["l10n_am.external.source.profile"].search_count([]),
            "intakes": self.env["l10n_am.external.source.intake"].search_count([]),
            "mappings": self.env["l10n_am.external.account.map"].search_count([]),
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }

    def _assert_counts_unchanged(self, before):
        self.assertEqual(self._snapshot_counts(), before)

    def test_armenian_pair_preflight_ready_without_row_storage_or_imports(self):
        profile = self.env.ref("l10n_am_external_finance.external_source_profile_armenian_software")
        before = self._snapshot_counts()
        wizard = self.env["l10n_am.external.file.pair.preflight.wizard"].create({
            "profile_id": profile.id,
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
            "trial_balance_file_name": "armosphera-tb-private.csv",
            "trial_balance_file": self._csv_payload(
                "հաշիվ,հաշվի անվանում,սկզբնական դեբետ,սկզբնական կրեդիտ,դեբետ,կրեդիտ,"
                "վերջնական դեբետ,վերջնական կրեդիտ\n"
                "1110,Դրամարկղ,0,0,100.00,0,100.00,0\n"
                "6110,Հասույթ,0,0,0,100.00,0,100.00\n"
            ),
            "general_ledger_file_name": "armosphera-gl-private.csv",
            "general_ledger_file": self._csv_payload(
                "ամսաթիվ,գրանցում,մատյան,փաստաթուղթ,գործընկեր,հաշիվ,"
                "հաշվի անվանում,նկարագրություն,դեբետ,կրեդիտ\n"
                "2026-07-03,ԳՐ-ԹԱՔՆՎԱԾ,ԳՄ,Փ-ԹԱՔՆՎԱԾ,Գործընկեր,1110,"
                "Դրամարկղ,Տող,100.00,0\n"
                "2026-07-03,ԳՐ-ԹԱՔՆՎԱԾ,ԳՄ,Փ-ԹԱՔՆՎԱԾ,Գործընկեր,6110,"
                "Հասույթ,Տող,0,100.00\n"
            ),
        })

        result = wizard.action_run_pair_preflight()

        self.assertEqual(result["res_model"], "l10n_am.external.file.pair.preflight.wizard")
        self.assertEqual(result["res_id"], wizard.id)
        self.assertEqual(wizard.preflight_status, "ready")
        self.assertTrue(wizard.trial_balance_header_ready)
        self.assertTrue(wizard.general_ledger_header_ready)
        self.assertTrue(wizard.trial_balance_sample_ready)
        self.assertTrue(wizard.general_ledger_sample_ready)
        self.assertTrue(wizard.can_proceed_to_guarded_import_review)
        self.assertEqual(wizard.trial_balance_data_row_count, 2)
        self.assertEqual(wizard.general_ledger_data_row_count, 2)
        self.assertFalse(wizard.trial_balance_file)
        self.assertFalse(wizard.general_ledger_file)
        payload = json.loads(wizard.result_json)
        self.assertFalse(payload["can_import_now"])
        self.assertFalse(payload["can_clear_freshness_gate"])
        self.assertFalse(payload["safety"]["stores_source_rows"])
        self.assertFalse(payload["safety"]["stores_row_values"])
        self.assertFalse(payload["safety"]["stores_numeric_totals"])
        self.assertFalse(payload["safety"]["creates_import_runs"])
        self.assertNotIn("1110", wizard.result_json)
        self.assertNotIn("Դրամարկղ", wizard.result_json)
        self.assertNotIn("ԳՐ-ԹԱՔՆՎԱԾ", wizard.result_json)
        self.assertNotIn("Գործընկեր", wizard.result_json)
        self.assertNotIn("100.00", wizard.result_json)
        self._assert_counts_unchanged(before)

    def test_pair_preflight_blocks_bad_gl_without_import_records(self):
        profile = self.env.ref("l10n_am_external_finance.external_source_profile_armenian_software")
        before = self._snapshot_counts()
        wizard = self.env["l10n_am.external.file.pair.preflight.wizard"].create({
            "profile_id": profile.id,
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
            "trial_balance_file_name": "armosphera-tb-private.csv",
            "trial_balance_file": self._csv_payload(
                "հաշիվ,հաշվի անվանում,սկզբնական դեբետ,սկզբնական կրեդիտ,դեբետ,կրեդիտ,"
                "վերջնական դեբետ,վերջնական կրեդիտ\n"
                "1110,Դրամարկղ,0,0,100.00,0,100.00,0\n"
                "6110,Հասույթ,0,0,0,100.00,0,100.00\n"
            ),
            "general_ledger_file_name": "armosphera-gl-private.csv",
            "general_ledger_file": self._csv_payload(
                "ամսաթիվ,գրանցում,մատյան,փաստաթուղթ,գործընկեր,հաշիվ,"
                "հաշվի անվանում,նկարագրություն,դեբետ,կրեդիտ\n"
                "2026-07-03,ԳՐ-ԹԱՔՆՎԱԾ,ԳՄ,Փ-ԹԱՔՆՎԱԾ,Գործընկեր,1110,"
                "Դրամարկղ,Տող,100.00,100.00\n"
            ),
        })

        wizard.action_run_pair_preflight()

        self.assertEqual(wizard.preflight_status, "blocked")
        self.assertTrue(wizard.trial_balance_header_ready)
        self.assertTrue(wizard.trial_balance_sample_ready)
        self.assertTrue(wizard.general_ledger_header_ready)
        self.assertFalse(wizard.general_ledger_sample_ready)
        self.assertFalse(wizard.can_proceed_to_guarded_import_review)
        self.assertIn("both_debit_and_credit_amounts", wizard.error_summary)
        self.assertFalse(wizard.trial_balance_file)
        self.assertFalse(wizard.general_ledger_file)
        self.assertNotIn("ԳՐ-ԹԱՔՆՎԱԾ", wizard.result_json)
        self.assertNotIn("100.00", wizard.result_json)
        self._assert_counts_unchanged(before)

    def test_pair_preflight_blocks_ambiguous_gl_header_before_sample(self):
        profile = self.env.ref("l10n_am_external_finance.external_source_profile_generic_csv_excel")
        before = self._snapshot_counts()
        wizard = self.env["l10n_am.external.file.pair.preflight.wizard"].create({
            "profile_id": profile.id,
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
            "trial_balance_file_name": "generic-tb-private.csv",
            "trial_balance_file": self._csv_payload(
                "account_code,account_name,opening_debit,opening_credit,period_debit,"
                "period_credit,closing_debit,closing_credit\n"
                "1110,Cash,0,0,100.00,0,100.00,0\n"
                "6110,Revenue,0,0,0,100.00,0,100.00\n"
            ),
            "general_ledger_file_name": "generic-gl-private.csv",
            "general_ledger_file": self._csv_payload(
                "posting_date,entry_ref,journal_ref,document_ref,partner_ref,account_code,"
                "description,debit,credit\n"
                "2026-07-03,ENTRY-1,SALES,DOC-1,Partner,1110,Private text,100.00,0\n"
                "2026-07-03,ENTRY-1,SALES,DOC-1,Partner,6110,Private text,0,100.00\n"
            ),
        })

        wizard.action_run_pair_preflight()

        self.assertEqual(wizard.preflight_status, "blocked")
        self.assertTrue(wizard.trial_balance_header_ready)
        self.assertTrue(wizard.trial_balance_sample_ready)
        self.assertFalse(wizard.general_ledger_header_ready)
        self.assertFalse(wizard.general_ledger_sample_ready)
        self.assertEqual(wizard.general_ledger_data_row_count, 0)
        self.assertEqual(wizard.general_ledger_sampled_row_count, 0)
        self.assertIn("general_ledger_ambiguous_header_description", wizard.error_summary)
        payload = json.loads(wizard.result_json)
        self.assertEqual(payload["slots"]["general_ledger"]["ambiguous_header_count"], 1)
        self.assertFalse(payload["can_import_now"])
        self.assertNotIn("Private text", wizard.result_json)
        self.assertNotIn("100.00", wizard.result_json)
        self._assert_counts_unchanged(before)

    def test_pair_preflight_blocks_linked_receipt_before_private_ready(self):
        receipt = self.env.ref(
            "l10n_am_external_finance.external_private_export_receipt_armosphera_pending"
        )
        before = self._snapshot_counts()
        wizard = self.env["l10n_am.external.file.pair.preflight.wizard"].create({
            "profile_id": receipt.profile_id.id,
            "private_export_receipt_id": receipt.id,
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
            "trial_balance_file_name": "armosphera-tb-private.csv",
            "trial_balance_file": self._csv_payload(
                "հաշիվ,հաշվի անվանում,սկզբնական դեբետ,սկզբնական կրեդիտ,դեբետ,կրեդիտ,"
                "վերջնական դեբետ,վերջնական կրեդիտ\n"
                "1110,Դրամարկղ,0,0,100.00,0,100.00,0\n"
                "6110,Հասույթ,0,0,0,100.00,0,100.00\n"
            ),
            "general_ledger_file_name": "armosphera-gl-private.csv",
            "general_ledger_file": self._csv_payload(
                "ամսաթիվ,գրանցում,մատյան,փաստաթուղթ,գործընկեր,հաշիվ,"
                "հաշվի անվանում,նկարագրություն,դեբետ,կրեդիտ\n"
                "2026-07-03,ԳՐ-001,ԳՄ,Փ-001,Գործընկեր,1110,Դրամարկղ,Տող,100.00,0\n"
                "2026-07-03,ԳՐ-001,ԳՄ,Փ-001,Գործընկեր,6110,Հասույթ,Տող,0,100.00\n"
            ),
        })

        with self.assertRaisesRegex(UserError, "private export preflight receipt"):
            wizard.action_run_pair_preflight()

        receipt.invalidate_recordset()
        self.assertEqual(receipt.odoo_pair_preflight_status, "waiting_for_odoo_pair_preflight")
        self.assertFalse(receipt.odoo_pair_preflight_ready)
        self._assert_counts_unchanged(before)
