import base64

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install", "a1_install")
class TestA1ArmsoftImportBatch(TransactionCase):
    def test_unbalanced_batch_quarantines(self):
        batch = self.env["a1.armsoft.import.batch"].create({
            "source_system": "manual_fixture",
            "company_id": self.env.company.id,
            "file_name": "unbalanced.csv",
            "file_hash": "test-unbalanced-hash",
            "accounting_date": "2026-01-31",
            "period": "2026-01",
        })
        self.env["a1.armsoft.import.line.raw"].create({
            "batch_id": batch.id,
            "source_row_no": 1,
            "document_date": "2026-01-31",
            "account_debit": "111",
            "account_credit": "521",
            "debit_amount": 100.0,
            "credit_amount": 90.0,
        })
        action = batch.action_validate()
        self.assertEqual(batch.status, "quarantined")
        self.assertEqual(action["tag"], "display_notification")
        self.assertEqual(action["params"]["type"], "danger")
        self.assertTrue(action["params"]["sticky"])
        self.assertEqual(len(batch.error_ids), 1)
        self.assertEqual(batch.error_ids.severity, "blocking")

        batch.action_validate()
        self.assertEqual(len(batch.error_ids), 1, "Repeated validation must not duplicate the same quarantine error")

    def test_malformed_file_staging_persists_quarantine(self):
        csv_data = b"account_debit,debit_amount,credit_amount\n111,100,100\n"
        wizard = self.env["a1.armsoft.import.wizard"].create({
            "source_system": "manual_fixture",
            "company_id": self.env.company.id,
            "accounting_date": "2026-01-31",
            "period": "2026-01",
            "input_format": "csv",
            "file_name": "missing-credit-account.csv",
            "file_data": base64.b64encode(csv_data),
        })

        action = wizard.action_stage_file()
        batch = self.env["a1.armsoft.import.batch"].browse(action["res_id"])

        self.assertEqual(batch.status, "quarantined")
        self.assertFalse(batch.line_ids)
        self.assertEqual(len(batch.error_ids), 1)
        self.assertIn("missing required fields: account_credit", batch.error_ids.message)

    def test_armenian_action_and_python_error_translations_are_loaded(self):
        action = self.env.ref("a1_armsoft_import.a1_armsoft_batch_action").with_context(
            lang="hy_AM"
        )
        self.assertEqual(action.name, "Օրական մատյանի ներմուծումներ")

        batch = self.env["a1.armsoft.import.batch"].create({
            "source_system": "manual_fixture",
            "company_id": self.env.company.id,
            "file_name": "empty-hy.csv",
            "file_hash": "test-empty-hy-translation-hash",
            "accounting_date": "2026-01-31",
            "period": "2026-01",
        })
        with self.assertRaisesRegex(
            UserError,
            "Դատարկ ներմուծման փաթեթը հնարավոր չէ վավերացնել",
        ):
            batch.with_context(lang="hy_AM").action_validate()

    def test_partner_identity_flows_from_file_to_ledger(self):
        # Armsoft identifies a counterparty by code, but people ask for it by
        # name. Without the name reaching the ledger, a counterparty question
        # can only be answered by code, which nobody uses in conversation.
        csv_data = (
            "source_row_no,journal_code,document_no,document_date,"
            "account_debit,account_credit,debit_amount,credit_amount,currency,"
            "partner_code,partner_name,partner_tin,memo\n"
            "1,GL,D-1,2026-01-31,221,521,1000,1000,AMD,"
            "P-01,Սպայկա ՍՊԸ,01234567,sale\n"
        ).encode("utf-8")
        wizard = self.env["a1.armsoft.import.wizard"].create({
            "source_system": "manual_fixture",
            "company_id": self.env.company.id,
            "accounting_date": "2026-01-31",
            "period": "2026-01",
            "input_format": "csv",
            "file_name": "partners.csv",
            "file_data": base64.b64encode(csv_data),
        })
        wizard.action_stage_file()
        batch = self.env["a1.armsoft.import.batch"].search(
            [("file_name", "=", "partners.csv")], limit=1)
        self.assertEqual(batch.line_ids.partner_name, "Սպայկա ՍՊԸ")
        self.assertEqual(batch.line_ids.partner_tin, "01234567")

        batch.action_validate()
        self.assertEqual(batch.status, "validated")
        batch.action_import_to_reporting_ledger()
        sides = self.env["a1.finance.ledger.line"].search(
            [("source_batch_id", "=", batch.id)])
        self.assertEqual(len(sides), 2, "one journal line projects to two sides")
        # Both sides carry the same counterparty: in the correspondence model
        # the partner belongs to the line, not to one side of it.
        self.assertEqual(set(sides.mapped("partner_name")), {"Սպայկա ՍՊԸ"})
        self.assertEqual(set(sides.mapped("partner_tin")), {"01234567"})
        self.assertEqual(set(sides.mapped("partner_code")), {"P-01"})

    def test_partner_name_is_optional(self):
        # Existing journals have no partner_name column and must still import.
        csv_data = (
            "source_row_no,account_debit,account_credit,debit_amount,"
            "credit_amount,partner_code\n1,221,521,50,50,P-02\n"
        ).encode("utf-8")
        wizard = self.env["a1.armsoft.import.wizard"].create({
            "source_system": "manual_fixture",
            "company_id": self.env.company.id,
            "accounting_date": "2026-01-31",
            "period": "2026-01",
            "input_format": "csv",
            "file_name": "no-name.csv",
            "file_data": base64.b64encode(csv_data),
        })
        wizard.action_stage_file()
        batch = self.env["a1.armsoft.import.batch"].search(
            [("file_name", "=", "no-name.csv")], limit=1)
        self.assertFalse(batch.error_ids)
        self.assertEqual(batch.line_ids.partner_code, "P-02")
        self.assertFalse(batch.line_ids.partner_name)

    def test_partner_name_does_not_enter_the_immutable_hash(self):
        # The hash is the dedup key for an accounting fact. partner_name and
        # partner_tin describe the party identified by partner_code, so
        # including them would let one corrected name re-import the same fact.
        Ledger = self.env["a1.finance.ledger.line"]
        base = {
            "company_id": self.env.company.id, "source_batch_id": 1,
            "accounting_date": "2026-01-31", "entry_side": "debit",
            "reporting_account_code": "221", "partner_code": "P-01",
            "amount_debit": 100.0, "amount_credit": 0.0,
        }
        self.assertEqual(
            Ledger._hash_vals({**base, "partner_name": "Սպայկա ՍՊԸ"}),
            Ledger._hash_vals({**base, "partner_name": "Spayka LLC"}),
        )
