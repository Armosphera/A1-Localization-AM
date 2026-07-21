import base64
import hashlib

from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install", "a1_install")
class TestA1ArmsoftImportBatch(TransactionCase):
    def test_unbalanced_batch_quarantines(self):
        batch = self.env["a1.armsoft.import.batch"].create(
            {
                "source_system": "manual_fixture",
                "company_id": self.env.company.id,
                "file_name": "unbalanced.csv",
                "file_hash": "test-unbalanced-hash",
                "accounting_date": "2026-01-31",
                "period": "2026-01",
            }
        )
        batch._stage_raw_lines(
            [
                {
                    "source_row_no": 1,
                    "document_date": "2026-01-31",
                    "account_debit": "111",
                    "account_credit": "521",
                    "debit_amount": 100.0,
                    "credit_amount": 90.0,
                }
            ]
        )
        action = batch.action_validate()
        self.assertEqual(batch.status, "quarantined")
        self.assertEqual(action["tag"], "display_notification")
        self.assertEqual(action["params"]["type"], "danger")
        self.assertTrue(action["params"]["sticky"])
        self.assertEqual(len(batch.error_ids), 1)
        self.assertEqual(batch.error_ids.severity, "blocking")

        fingerprint = batch.error_ids.fingerprint
        with self.assertRaisesRegex(UserError, "Only a draft import batch"):
            batch.action_validate()
        self.assertEqual(batch.error_ids.fingerprint, fingerprint)

    def test_malformed_file_staging_persists_quarantine(self):
        csv_data = b"account_debit,debit_amount,credit_amount\n111,100,100\n"
        wizard = self.env["a1.armsoft.import.wizard"].create(
            {
                "source_system": "manual_fixture",
                "company_id": self.env.company.id,
                "accounting_date": "2026-01-31",
                "period": "2026-01",
                "input_format": "csv",
                "file_name": "missing-credit-account.csv",
                "file_data": base64.b64encode(csv_data),
            }
        )

        action = wizard.action_stage_file()
        batch = self.env["a1.armsoft.import.batch"].browse(action["res_id"])

        self.assertEqual(batch.status, "quarantined")
        self.assertTrue(batch.evidence_hash)
        self.assertEqual(len(batch.line_ids), 1, "Malformed rows remain immutable source evidence")
        self.assertFalse(batch.line_ids.account_credit)
        self.assertEqual(len(batch.error_ids), 1)
        self.assertEqual(batch.error_ids.code, "missing_required_field")
        self.assertEqual(batch.error_ids.field_name, "account_credit")
        self.assertEqual(batch.error_ids.line_id, batch.line_ids)

    def test_armenian_action_and_python_error_translations_are_loaded(self):
        action = self.env.ref("a1_armsoft_import.a1_armsoft_batch_action").with_context(lang="hy_AM")
        self.assertEqual(action.name, "Օրական մատյանի ներմուծումներ")

        batch = self.env["a1.armsoft.import.batch"].create(
            {
                "source_system": "manual_fixture",
                "company_id": self.env.company.id,
                "file_name": "empty-hy.csv",
                "file_hash": "test-empty-hy-translation-hash",
                "accounting_date": "2026-01-31",
                "period": "2026-01",
            }
        )
        result = batch.with_context(lang="hy_AM").action_validate()
        self.assertEqual(
            result["params"]["message"],
            "Դատարկ ներմուծման փաթեթը հնարավոր չէ վավերացնել։",
        )
        self.assertEqual(batch.status, "quarantined")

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
        ).encode()
        wizard = self.env["a1.armsoft.import.wizard"].create(
            {
                "source_system": "manual_fixture",
                "company_id": self.env.company.id,
                "accounting_date": "2026-01-31",
                "period": "2026-01",
                "input_format": "csv",
                "file_name": "partners.csv",
                "file_data": base64.b64encode(csv_data),
            }
        )
        wizard.action_stage_file()
        batch = self.env["a1.armsoft.import.batch"].search([("file_name", "=", "partners.csv")], limit=1)
        self.assertEqual(batch.line_ids.partner_name, "Սպայկա ՍՊԸ")
        self.assertEqual(batch.line_ids.partner_tin, "01234567")

        batch.action_validate()
        self.assertEqual(batch.status, "validated")
        batch.action_import_to_reporting_ledger()
        sides = self.env["a1.finance.ledger.line"].search([("source_batch_id", "=", batch.id)])
        self.assertEqual(len(sides), 2, "one journal line projects to two sides")
        # Both sides carry the same counterparty: in the correspondence model
        # the partner belongs to the line, not to one side of it.
        self.assertEqual(set(sides.mapped("partner_name")), {"Սպայկա ՍՊԸ"})
        self.assertEqual(set(sides.mapped("partner_tin")), {"01234567"})
        self.assertEqual(set(sides.mapped("partner_code")), {"P-01"})

    def test_partner_name_is_optional(self):
        # Existing journals have no partner_name column and must still import.
        csv_data = (
            b"source_row_no,account_debit,account_credit,debit_amount,"
            b"credit_amount,partner_code\n1,221,521,50,50,P-02\n"
        )
        wizard = self.env["a1.armsoft.import.wizard"].create(
            {
                "source_system": "manual_fixture",
                "company_id": self.env.company.id,
                "accounting_date": "2026-01-31",
                "period": "2026-01",
                "input_format": "csv",
                "file_name": "no-name.csv",
                "file_data": base64.b64encode(csv_data),
            }
        )
        wizard.action_stage_file()
        batch = self.env["a1.armsoft.import.batch"].search([("file_name", "=", "no-name.csv")], limit=1)
        self.assertFalse(batch.error_ids)
        self.assertEqual(batch.line_ids.partner_code, "P-02")
        self.assertFalse(batch.line_ids.partner_name)

    def test_partner_name_does_not_enter_the_immutable_hash(self):
        # The hash is the dedup key for an accounting fact. partner_name and
        # partner_tin describe the party identified by partner_code, so
        # including them would let one corrected name re-import the same fact.
        Ledger = self.env["a1.finance.ledger.line"]
        base = {
            "company_id": self.env.company.id,
            "source_batch_id": 1,
            "accounting_date": "2026-01-31",
            "entry_side": "debit",
            "reporting_account_code": "221",
            "partner_code": "P-01",
            "amount_debit": 100.0,
            "amount_credit": 0.0,
        }
        self.assertEqual(
            Ledger._hash_vals({**base, "partner_name": "Սպայկա ՍՊԸ"}),
            Ledger._hash_vals({**base, "partner_name": "Spayka LLC"}),
        )

    def test_wizard_computes_file_hash_and_seals_valid_rows(self):
        csv_data = b"account_debit,account_credit,debit_amount,credit_amount\n111,521,10,10\n"
        wizard = self.env["a1.armsoft.import.wizard"].create(
            {
                "source_system": "armsoft",
                "company_id": self.env.company.id,
                "accounting_date": "2026-01-31",
                "period": "2026-01",
                "input_format": "csv",
                "file_name": "sealed.csv",
                "file_data": base64.b64encode(csv_data),
            }
        )

        action = wizard.action_stage_file()
        batch = self.env["a1.armsoft.import.batch"].browse(action["res_id"])

        self.assertEqual(batch.file_hash, hashlib.sha256(csv_data).hexdigest())
        self.assertTrue(batch.evidence_hash)
        self.assertTrue(batch.evidence_sealed_at)
        self.assertFalse(batch.evidence_legacy_gap)
        batch._assert_evidence_integrity()

    def test_malformed_row_keeps_multiple_stable_issues(self):
        csv_data = b"source_row_no,account_debit,debit_amount,credit_amount\n1,,bad,10\n"
        wizard = self.env["a1.armsoft.import.wizard"].create(
            {
                "source_system": "armsoft",
                "company_id": self.env.company.id,
                "accounting_date": "2026-01-31",
                "period": "2026-01",
                "input_format": "csv",
                "file_name": "multiple-issues.csv",
                "file_data": base64.b64encode(csv_data),
            }
        )

        action = wizard.action_stage_file()
        batch = self.env["a1.armsoft.import.batch"].browse(action["res_id"])

        self.assertEqual(batch.status, "quarantined")
        self.assertEqual(len(batch.line_ids), 1)
        self.assertEqual(len(batch.error_ids), 3)
        self.assertEqual(
            set(batch.error_ids.mapped(lambda error: (error.code, error.field_name))),
            {
                ("missing_required_field", "account_credit"),
                ("missing_required_field", "account_debit"),
                ("invalid_amount", "debit_amount"),
            },
        )
        self.assertEqual(len(set(batch.error_ids.mapped("fingerprint"))), 3)

        with self.assertRaises(AccessError):
            batch.error_ids[0].sudo().write({"message": "changed"})
        with self.assertRaises(AccessError):
            batch.error_ids[0].sudo().unlink()
