import base64

from odoo.addons.l10n_am_external_finance.models.external_finance import (
    SOURCE_INTAKE_OWNER_APPROVAL_PHRASE,
)
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_external_finance")
class TestImportWizardGuard(TransactionCase):
    """Verify manual imports obey the daily source-of-record checklist."""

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

    def _approved_profile_from_intake(self, source_family, import_mode, extra_values=None):
        values = {
            "name": "TEMP import guard %s %s intake" % (source_family, import_mode),
            "source_family": source_family,
            "software_name": "TEMP %s source" % source_family,
            "import_mode": import_mode,
            "expected_import_frequency": "daily",
            "freshness_tolerance_days": 1,
            "delivery_method": "manual_upload",
            "file_format": "csv",
            "delimiter": ",",
            "language": "mixed",
            "has_sample_file": True,
            "sample_file_name": "sample.csv",
            "sample_file_checksum": "sha256:test-%s-%s" % (source_family, import_mode),
            "header_row_status": "yes",
            "account_code_sample": "1110",
            "currency_source": "single_company_currency",
            "chart_alignment_status": "needs_mapping",
            "approval_status": "answers_collected",
        }
        values.update(extra_values or {})
        intake = self.env["l10n_am.external.source.intake"].create(values)
        self.env["l10n_am.external.source.intake.approval.wizard"].create({
            "intake_id": intake.id,
            "reviewer_name": "TEMP import guard",
            "approval_phrase": SOURCE_INTAKE_OWNER_APPROVAL_PHRASE,
            "safety_acknowledged": True,
        }).action_approve_source_intake()
        intake.action_create_source_profile()
        self.env.flush_all()
        return intake.profile_id

    def test_trial_balance_import_blocks_until_daily_checklist_safe(self):
        profile = self.env.ref("l10n_am_external_finance.external_source_profile_generic_csv_excel")
        checklist = self.env["l10n_am.external.daily.import.checklist.line"].search([
            ("profile_id", "=", profile.id),
        ], limit=1)
        self.assertTrue(checklist)
        self.assertEqual(checklist.action_status, "collect_first_source_answers")
        self.assertFalse(checklist.safe_to_import)

        before = self._snapshot_counts()
        wizard = self.env["l10n_am.external.trial.balance.import.wizard"].create({
            "profile_id": profile.id,
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
            "source_file_name": "blocked-tb.csv",
            "source_file": self._csv_payload(
                "account_code,account_name,period_debit,period_credit,closing_debit,closing_credit\n"
                "1110,Cash,100.00,0,100.00,0\n"
                "6110,Revenue,0,100.00,0,100.00\n"
            ),
        })

        with self.assertRaisesRegex(UserError, "Daily import is not safe"):
            wizard.action_import_trial_balance()
        self._assert_counts_unchanged(before)

    def test_general_ledger_import_blocks_until_daily_checklist_safe(self):
        profile = self.env.ref("l10n_am_external_finance.external_source_profile_generic_csv_excel")
        before = self._snapshot_counts()
        wizard = self.env["l10n_am.external.general.ledger.import.wizard"].create({
            "profile_id": profile.id,
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
            "source_file_name": "blocked-gl.csv",
            "source_file": self._csv_payload(
                "posting_date,document_ref,account_code,line_label,debit,credit\n"
                "2026-07-03,DOC-001,1110,Cash receipt,100.00,0\n"
                "2026-07-03,DOC-001,6110,Revenue,0,100.00\n"
            ),
        })

        with self.assertRaisesRegex(UserError, "Daily import is not safe"):
            wizard.action_import_general_ledger()
        self._assert_counts_unchanged(before)

    def test_trial_balance_import_allowed_after_approved_source_intake(self):
        intake = self.env["l10n_am.external.source.intake"].create({
            "name": "TEMP import guard approved intake",
            "source_family": "generic",
            "software_name": "TEMP approved CSV source",
            "import_mode": "trial_balance",
            "expected_import_frequency": "daily",
            "freshness_tolerance_days": 1,
            "delivery_method": "manual_upload",
            "file_format": "csv",
            "delimiter": ",",
            "language": "en",
            "has_sample_file": True,
            "sample_file_name": "sample.csv",
            "sample_file_checksum": "sha256:test",
            "header_row_status": "yes",
            "account_code_sample": "1110",
            "currency_source": "single_company_currency",
            "chart_alignment_status": "needs_mapping",
            "trial_balance_headers": (
                "account_code,account_name,opening_debit,opening_credit,"
                "period_debit,period_credit,closing_debit,closing_credit"
            ),
            "approval_status": "answers_collected",
        })
        self.env["l10n_am.external.source.intake.approval.wizard"].create({
            "intake_id": intake.id,
            "reviewer_name": "TEMP import guard",
            "approval_phrase": SOURCE_INTAKE_OWNER_APPROVAL_PHRASE,
            "safety_acknowledged": True,
        }).action_approve_source_intake()
        intake.action_create_source_profile()
        profile = intake.profile_id
        self.env.flush_all()

        checklist = self.env["l10n_am.external.daily.import.checklist.line"].search([
            ("profile_id", "=", profile.id),
        ], limit=1)
        self.assertEqual(checklist.action_status, "import_first_dataset")
        self.assertTrue(checklist.safe_to_import)

        before = self._snapshot_counts()
        wizard = self.env["l10n_am.external.trial.balance.import.wizard"].create({
            "profile_id": profile.id,
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
            "source_file_name": "approved-tb.csv",
            "source_file": self._csv_payload(
                "account_code,account_name,period_debit,period_credit,closing_debit,closing_credit\n"
                "1110,Cash,100.00,0,100.00,0\n"
                "6110,Revenue,0,100.00,0,100.00\n"
            ),
        })

        action = wizard.action_import_trial_balance()
        batch = self.env["l10n_am.external.import.batch"].browse(action["res_id"])

        self.assertEqual(action["res_model"], "l10n_am.external.import.batch")
        self.assertEqual(batch.profile_id, profile)
        self.assertEqual(batch.import_kind, "trial_balance")
        self.assertEqual(len(batch.line_ids), 2)
        after = self._snapshot_counts()
        self.assertEqual(after["runs"], before["runs"] + 1)
        self.assertEqual(after["batches"], before["batches"] + 1)
        self.assertEqual(after["lines"], before["lines"] + 2)
        self.assertEqual(after["moves"], before["moves"])
        self.assertEqual(after["move_lines"], before["move_lines"])

    def test_trial_balance_import_uses_one_c_default_aliases_without_column_maps(self):
        profile = self._approved_profile_from_intake(
            "one_c",
            "trial_balance",
            {
                "language": "ru",
                "account_code_sample": "01.01",
                "trial_balance_headers": (
                    "Счет,Наименование счета,Сальдо начальное Дт,Сальдо начальное Кт,"
                    "Оборот Дт,Оборот Кт,Сальдо конечное Дт,Сальдо конечное Кт"
                ),
            },
        )
        self.assertFalse(profile.column_mapping_ids)

        before = self._snapshot_counts()
        wizard = self.env["l10n_am.external.trial.balance.import.wizard"].create({
            "profile_id": profile.id,
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
            "source_file_name": "one-c-tb.csv",
            "source_file": self._csv_payload(
                "Счет,Наименование счета,Оборот Дт,Оборот Кт,Сальдо конечное Дт,Сальдо конечное Кт\n"
                "01.01,Cash,100.00,0,100.00,0\n"
                "90.01,Revenue,0,100.00,0,100.00\n"
            ),
        })

        action = wizard.action_import_trial_balance()
        batch = self.env["l10n_am.external.import.batch"].browse(action["res_id"])

        self.assertEqual(batch.import_kind, "trial_balance")
        self.assertEqual(len(batch.line_ids), 2)
        self.assertEqual(batch.line_ids[0].account_code, "01.01")
        after = self._snapshot_counts()
        self.assertEqual(after["runs"], before["runs"] + 1)
        self.assertEqual(after["batches"], before["batches"] + 1)
        self.assertEqual(after["lines"], before["lines"] + 2)
        self.assertEqual(after["moves"], before["moves"])
        self.assertEqual(after["move_lines"], before["move_lines"])

    def test_trial_balance_import_blocks_ambiguous_custom_column_maps(self):
        profile = self._approved_profile_from_intake(
            "generic",
            "trial_balance",
            {
                "language": "en",
                "trial_balance_headers": "account_code,account_name,movement,closing_debit,closing_credit",
            },
        )
        self.env["l10n_am.external.column.map"].create([
            {
                "profile_id": profile.id,
                "import_kind": "trial_balance",
                "normalized_field": "period_debit",
                "source_header": "movement",
            },
            {
                "profile_id": profile.id,
                "import_kind": "trial_balance",
                "normalized_field": "period_credit",
                "source_header": "movement",
            },
        ])

        before = self._snapshot_counts()
        wizard = self.env["l10n_am.external.trial.balance.import.wizard"].create({
            "profile_id": profile.id,
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
            "source_file_name": "ambiguous-tb.csv",
            "source_file": self._csv_payload(
                "account_code,account_name,movement,closing_debit,closing_credit\n"
                "1110,Cash,100.00,100.00,0\n"
            ),
        })

        with self.assertRaisesRegex(UserError, "ambiguous source headers.*movement"):
            wizard.action_import_trial_balance()

        self._assert_counts_unchanged(before)

    def test_general_ledger_import_uses_armenian_default_aliases_without_column_maps(self):
        profile = self._approved_profile_from_intake(
            "armenian_software",
            "general_ledger",
            {
                "language": "hy",
                "general_ledger_headers": (
                    "ամսաթիվ,գրանցում,մատյան,փաստաթուղթ,գործընկեր,հաշիվ,"
                    "հաշվի անվանում,նկարագրություն,դեբետ,կրեդիտ"
                ),
            },
        )
        self.assertFalse(profile.column_mapping_ids)

        before = self._snapshot_counts()
        wizard = self.env["l10n_am.external.general.ledger.import.wizard"].create({
            "profile_id": profile.id,
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
            "source_file_name": "armenian-gl.csv",
            "source_file": self._csv_payload(
                "ամսաթիվ,գրանցում,մատյան,փաստաթուղթ,գործընկեր,հաշիվ,"
                "հաշվի անվանում,նկարագրություն,դեբետ,կրեդիտ\n"
                "2026-07-03,ԳՐ-001,ԳՄ,Փ-001,Գործընկեր,1110,Դրամարկղ,Տող,50.00,0\n"
                "2026-07-03,ԳՐ-001,ԳՄ,Փ-001,Գործընկեր,6110,Հասույթ,Տող,0,50.00\n"
            ),
        })

        action = wizard.action_import_general_ledger()
        batch = self.env["l10n_am.external.import.batch"].browse(action["res_id"])

        self.assertEqual(batch.import_kind, "general_ledger")
        self.assertEqual(len(batch.line_ids), 2)
        self.assertEqual(batch.line_ids[0].document_ref, "Փ-001")
        after = self._snapshot_counts()
        self.assertEqual(after["runs"], before["runs"] + 1)
        self.assertEqual(after["batches"], before["batches"] + 1)
        self.assertEqual(after["lines"], before["lines"] + 2)
        self.assertEqual(after["moves"], before["moves"])
        self.assertEqual(after["move_lines"], before["move_lines"])

    def test_general_ledger_import_blocks_ambiguous_default_header(self):
        profile = self._approved_profile_from_intake(
            "generic",
            "general_ledger",
            {
                "language": "en",
                "general_ledger_headers": (
                    "posting_date,entry_ref,journal_ref,document_ref,partner_ref,"
                    "account_code,description,debit,credit"
                ),
            },
        )

        before = self._snapshot_counts()
        wizard = self.env["l10n_am.external.general.ledger.import.wizard"].create({
            "profile_id": profile.id,
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
            "source_file_name": "ambiguous-gl.csv",
            "source_file": self._csv_payload(
                "posting_date,entry_ref,journal_ref,document_ref,partner_ref,"
                "account_code,description,debit,credit\n"
                "2026-07-03,ENTRY-1,SALES,DOC-1,Partner,1110,Private row text,100.00,0\n"
            ),
        })

        with self.assertRaisesRegex(UserError, "ambiguous source headers.*description"):
            wizard.action_import_general_ledger()

        self._assert_counts_unchanged(before)
