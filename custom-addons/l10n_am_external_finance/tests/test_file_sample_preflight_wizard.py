import base64
import json

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_external_finance")
class TestFileSamplePreflightWizard(TransactionCase):
    """Verify bounded source-file row preflight before import runs."""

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

    def test_trial_balance_sample_preflight_ready_without_import_records(self):
        profile = self.env.ref("l10n_am_external_finance.external_source_profile_generic_csv_excel")
        before = self._snapshot_counts()
        wizard = self.env["l10n_am.external.file.sample.preflight.wizard"].create({
            "profile_id": profile.id,
            "import_kind": "trial_balance",
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
            "source_file_name": "generic-tb-sample.csv",
            "source_file": self._csv_payload(
                "account_code,account_name,opening_debit,opening_credit,period_debit,"
                "period_credit,closing_debit,closing_credit\n"
                "1110,HiddenCash,0,0,100.00,0,100.00,0\n"
                "6110,HiddenRevenue,0,0,0,100.00,0,100.00\n"
            ),
        })

        result = wizard.action_run_sample_preflight()

        self.assertEqual(result["res_model"], "l10n_am.external.file.sample.preflight.wizard")
        self.assertEqual(result["res_id"], wizard.id)
        self.assertEqual(wizard.preflight_status, "ready")
        self.assertTrue(wizard.parse_ready)
        self.assertTrue(wizard.balance_ready)
        self.assertTrue(wizard.sample_complete)
        self.assertEqual(wizard.data_row_count, 2)
        self.assertEqual(wizard.sampled_row_count, 2)
        self.assertEqual(wizard.error_count, 0)
        self.assertEqual(wizard.total_debit, 100.0)
        self.assertEqual(wizard.total_credit, 100.0)
        self.assertFalse(wizard.source_file)
        payload = json.loads(wizard.result_json)
        self.assertFalse(payload["safety"]["creates_import_runs"])
        self.assertFalse(payload["safety"]["creates_import_batches"])
        self.assertFalse(payload["safety"]["creates_import_lines"])
        self.assertFalse(payload["safety"]["creates_source_profiles"])
        self.assertFalse(payload["safety"]["creates_mappings"])
        self.assertFalse(payload["safety"]["stores_row_values"])
        self.assertNotIn("HiddenCash", wizard.result_json)
        self.assertNotIn("1110", wizard.result_json)
        self._assert_counts_unchanged(before)

    def test_general_ledger_sample_preflight_blocks_invalid_row_without_import_records(self):
        profile = self.env.ref("l10n_am_external_finance.external_source_profile_generic_csv_excel")
        before = self._snapshot_counts()
        wizard = self.env["l10n_am.external.file.sample.preflight.wizard"].create({
            "profile_id": profile.id,
            "import_kind": "general_ledger",
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
            "source_file_name": "generic-gl-invalid.csv",
            "source_file": self._csv_payload(
                "posting_date,document_ref,account_code,line_label,debit,credit\n"
                "2026-07-03,DOC-HIDDEN,1110,Bad both sides,10.00,10.00\n"
            ),
        })

        wizard.action_run_sample_preflight()

        self.assertEqual(wizard.preflight_status, "blocked")
        self.assertFalse(wizard.parse_ready)
        self.assertFalse(wizard.balance_ready)
        self.assertEqual(wizard.error_count, 1)
        self.assertIn("both debit and credit", wizard.error_summary)
        self.assertFalse(wizard.source_file)
        self.assertNotIn("DOC-HIDDEN", wizard.result_json)
        self.assertNotIn("Bad both sides", wizard.result_json)
        self._assert_counts_unchanged(before)

    def test_armenian_general_ledger_sample_preflight_ready(self):
        profile = self.env.ref("l10n_am_external_finance.external_source_profile_armenian_software")
        before = self._snapshot_counts()
        wizard = self.env["l10n_am.external.file.sample.preflight.wizard"].create({
            "profile_id": profile.id,
            "import_kind": "general_ledger",
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
            "source_file_name": "armenian-gl-sample.csv",
            "source_file": self._csv_payload(
                "ամսաթիվ,գրանցում,մատյան,փաստաթուղթ,գործընկեր,հաշիվ,"
                "հաշվի անվանում,նկարագրություն,դեբետ,կրեդիտ\n"
                "2026-07-03,ԳՐ-ԹԱՔՆՎԱԾ,ԳՄ,Փ-ԹԱՔՆՎԱԾ,Գործընկեր,1110,"
                "Դրամարկղ,Տող,50.00,0\n"
                "2026-07-03,ԳՐ-ԹԱՔՆՎԱԾ,ԳՄ,Փ-ԹԱՔՆՎԱԾ,Գործընկեր,6110,"
                "Հասույթ,Տող,0,50.00\n"
            ),
        })

        wizard.action_run_sample_preflight()

        self.assertEqual(wizard.preflight_status, "ready")
        self.assertTrue(wizard.parse_ready)
        self.assertTrue(wizard.balance_ready)
        self.assertTrue(wizard.sample_complete)
        self.assertEqual(wizard.gl_document_group_count, 1)
        self.assertEqual(wizard.gl_unbalanced_document_count, 0)
        self.assertFalse(wizard.source_file)
        self.assertNotIn("ԳՐ-ԹԱՔՆՎԱԾ", wizard.result_json)
        self.assertNotIn("Դրամարկղ", wizard.result_json)
        self._assert_counts_unchanged(before)
