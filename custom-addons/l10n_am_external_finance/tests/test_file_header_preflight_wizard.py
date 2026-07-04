import base64
import json

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_external_finance")
class TestFileHeaderPreflightWizard(TransactionCase):
    """Verify header-only source-file preflight before import runs."""

    def _csv_payload(self, text):
        return base64.b64encode(text.encode("utf-8-sig"))

    def _snapshot_counts(self):
        return {
            "profiles": self.env["l10n_am.external.source.profile"].search_count([]),
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }

    def _assert_counts_unchanged(self, before):
        after = self._snapshot_counts()
        self.assertEqual(after, before)

    def test_trial_balance_preflight_ready_without_import_records(self):
        profile = self.env.ref("l10n_am_external_finance.external_source_profile_generic_csv_excel")
        before = self._snapshot_counts()
        wizard = self.env["l10n_am.external.file.header.preflight.wizard"].create({
            "profile_id": profile.id,
            "import_kind": "trial_balance",
            "source_file_name": "generic-tb.csv",
            "source_file": self._csv_payload(
                "account_code,account_name,opening_debit,opening_credit,period_debit,"
                "period_credit,closing_debit,closing_credit\n"
                "1110,Cash,0,0,100.00,0,100.00,0\n"
            ),
        })

        result = wizard.action_run_header_preflight()

        self.assertEqual(result["res_model"], "l10n_am.external.file.header.preflight.wizard")
        self.assertEqual(result["res_id"], wizard.id)
        self.assertEqual(wizard.preflight_status, "ready")
        self.assertTrue(wizard.wizard_parse_ready)
        self.assertTrue(wizard.full_statement_ready)
        self.assertEqual(wizard.matched_field_count, 8)
        self.assertEqual(wizard.expected_field_count, 8)
        self.assertFalse(wizard.source_file)
        payload = json.loads(wizard.result_json)
        self.assertEqual(payload["headers"][0], "account_code")
        self.assertNotIn("100.00", wizard.result_json)
        self.assertFalse(payload["safety"]["creates_import_runs"])
        self.assertFalse(payload["safety"]["creates_import_batches"])
        self.assertFalse(payload["safety"]["creates_import_lines"])
        self.assertFalse(payload["safety"]["creates_source_profiles"])
        self.assertFalse(payload["safety"]["posts_journals"])
        self._assert_counts_unchanged(before)

    def test_general_ledger_preflight_blocks_missing_required_header(self):
        profile = self.env.ref("l10n_am_external_finance.external_source_profile_generic_csv_excel")
        before = self._snapshot_counts()
        wizard = self.env["l10n_am.external.file.header.preflight.wizard"].create({
            "profile_id": profile.id,
            "import_kind": "general_ledger",
            "source_file_name": "generic-gl-missing-date.csv",
            "source_file": self._csv_payload(
                "document_ref,account_code,line_label,debit,credit\n"
                "DOC-1,6110,Revenue,0,250.00\n"
            ),
        })

        wizard.action_run_header_preflight()

        self.assertEqual(wizard.preflight_status, "blocked")
        self.assertFalse(wizard.wizard_parse_ready)
        self.assertFalse(wizard.full_statement_ready)
        self.assertIn("posting_date", wizard.missing_required_summary)
        self.assertNotIn("250.00", wizard.result_json)
        self._assert_counts_unchanged(before)

    def test_armenian_general_ledger_headers_are_supported(self):
        profile = self.env.ref("l10n_am_external_finance.external_source_profile_armenian_software")
        before = self._snapshot_counts()
        wizard = self.env["l10n_am.external.file.header.preflight.wizard"].create({
            "profile_id": profile.id,
            "import_kind": "general_ledger",
            "source_file_name": "armenian-gl.csv",
            "source_file": self._csv_payload(
                "ամսաթիվ,գրանցում,մատյան,փաստաթուղթ,գործընկեր,հաշիվ,"
                "հաշվի անվանում,նկարագրություն,դեբետ,կրեդիտ\n"
                "2026-07-01,ԳՐ-1,ԳՄ,Փ-1,Գործընկեր,1110,Դրամարկղ,Տող,50.00,0\n"
            ),
        })

        wizard.action_run_header_preflight()

        self.assertEqual(wizard.preflight_status, "ready")
        self.assertTrue(wizard.wizard_parse_ready)
        self.assertTrue(wizard.full_statement_ready)
        self.assertEqual(wizard.matched_field_count, 10)
        self.assertEqual(wizard.expected_field_count, 10)
        self.assertNotIn("ԳՐ-1", wizard.result_json)
        self._assert_counts_unchanged(before)

    def test_general_ledger_preflight_blocks_ambiguous_selected_header(self):
        profile = self.env.ref("l10n_am_external_finance.external_source_profile_generic_csv_excel")
        before = self._snapshot_counts()
        wizard = self.env["l10n_am.external.file.header.preflight.wizard"].create({
            "profile_id": profile.id,
            "import_kind": "general_ledger",
            "source_file_name": "generic-gl-ambiguous.csv",
            "source_file": self._csv_payload(
                "posting_date,entry_ref,journal_ref,document_ref,partner_ref,account_code,"
                "description,debit,credit\n"
                "2026-07-01,ENTRY-1,SALES,DOC-1,Partner,1110,Private row text,50.00,0\n"
            ),
        })

        wizard.action_run_header_preflight()

        self.assertEqual(wizard.preflight_status, "blocked")
        self.assertFalse(wizard.wizard_parse_ready)
        self.assertFalse(wizard.full_statement_ready)
        self.assertEqual(wizard.matched_field_count, 10)
        self.assertIn("description", wizard.ambiguous_header_summary)
        self.assertIn("account_name", wizard.ambiguous_header_summary)
        self.assertIn("line_label", wizard.ambiguous_header_summary)
        payload = json.loads(wizard.result_json)
        self.assertEqual(len(payload["ambiguous_headers"]), 1)
        self.assertEqual(
            payload["ambiguous_headers"][0]["matched_fields"],
            ["account_name", "line_label"],
        )
        self.assertNotIn("Private row text", wizard.result_json)
        self._assert_counts_unchanged(before)
