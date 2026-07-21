import base64

from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install", "a1_install")
class TestA1ArmsoftEvidenceImmutability(TransactionCase):
    def _fixture_batch(self, name="immutable-fixture.csv"):
        batch = self.env["a1.armsoft.import.batch"].create(
            {
                "source_system": "manual_fixture",
                "company_id": self.env.company.id,
                "file_name": name,
                "file_hash": f"hash-{name}",
                "accounting_date": "2026-01-31",
                "period": "2026-01",
            }
        )
        lines = batch._stage_raw_lines(
            [
                {
                    "source_row_no": 1,
                    "document_no": "D-1",
                    "document_date": "2026-01-31",
                    "account_debit": "111",
                    "account_credit": "521",
                    "debit_amount": 100.0,
                    "credit_amount": 100.0,
                }
            ]
        )
        return batch, lines

    def _file_batch(self):
        payload = b"account_debit,account_credit,debit_amount,credit_amount\n111,521,100,100\n"
        wizard = self.env["a1.armsoft.import.wizard"].create(
            {
                "source_system": "armsoft",
                "company_id": self.env.company.id,
                "accounting_date": "2026-01-31",
                "period": "2026-01",
                "input_format": "csv",
                "file_name": "immutable-file.csv",
                "file_data": base64.b64encode(payload),
            }
        )
        action = wizard.action_stage_file()
        return self.env["a1.armsoft.import.batch"].browse(action["res_id"])

    def test_raw_rows_require_private_staging_capability(self):
        batch = self.env["a1.armsoft.import.batch"].create(
            {
                "source_system": "manual_fixture",
                "file_name": "private-capability.csv",
                "file_hash": "private-capability-hash",
                "accounting_date": "2026-01-31",
                "period": "2026-01",
            }
        )
        values = {
            "batch_id": batch.id,
            "source_row_no": 1,
            "account_debit": "111",
            "account_credit": "521",
            "debit_amount": 10,
            "credit_amount": 10,
        }

        with self.assertRaises(AccessError):
            self.env["a1.armsoft.import.line.raw"].sudo().create(values)
        with self.assertRaises(AccessError):
            self.env["a1.armsoft.import.line.raw"].sudo().with_context(a1_armsoft_evidence_internal_token=True).create(
                values
            )

        line = batch._stage_raw_lines([values])
        self.assertEqual(line.batch_id, batch)

    def test_source_rows_and_batch_identity_are_never_rewritten(self):
        batch, line = self._fixture_batch()

        for values in (
            {"file_name": "changed.csv"},
            {"status": "imported"},
            {"evidence_hash": "f" * 64},
            {"line_ids": [(5, 0, 0)]},
        ):
            with self.assertRaises(AccessError):
                batch.sudo().with_context(a1_armsoft_evidence_internal_token=True).write(values)
        with self.assertRaises(AccessError):
            batch.sudo().unlink()
        with self.assertRaises(AccessError):
            batch.sudo().copy()
        with self.assertRaises(AccessError):
            line.sudo().write({"memo": "changed"})
        with self.assertRaises(AccessError):
            line.sudo().unlink()
        with self.assertRaises(AccessError):
            line.sudo().copy()

    def test_sealed_batch_refuses_appended_rows(self):
        batch, _line = self._fixture_batch("sealed-append.csv")
        batch._seal_evidence()

        with self.assertRaises(AccessError):
            batch._stage_raw_lines(
                [
                    {
                        "source_row_no": 2,
                        "account_debit": "111",
                        "account_credit": "521",
                        "debit_amount": 5,
                        "credit_amount": 5,
                    }
                ]
            )

    def test_direct_lifecycle_creation_is_refused(self):
        with self.assertRaises(AccessError):
            self.env["a1.armsoft.import.batch"].sudo().create(
                {
                    "source_system": "manual_fixture",
                    "file_name": "forged-imported.csv",
                    "file_hash": "forged-imported-hash",
                    "accounting_date": "2026-01-31",
                    "period": "2026-01",
                    "status": "imported",
                }
            )
        with self.assertRaises(UserError):
            self.env["a1.armsoft.import.batch"].sudo().create(
                {
                    "source_system": "armsoft",
                    "file_name": "missing-source.csv",
                    "file_hash": "f" * 64,
                    "accounting_date": "2026-01-31",
                    "period": "2026-01",
                }
            )

    def test_issues_require_private_validation_capability(self):
        batch, line = self._fixture_batch("issue-capability.csv")
        batch._seal_evidence()
        values = {
            "batch_id": batch.id,
            "line_id": line.id,
            "severity": "blocking",
            "code": "forged_issue",
            "field_name": "memo",
            "message": "forged",
            "fingerprint": "f" * 64,
        }

        with self.assertRaises(AccessError):
            self.env["a1.armsoft.import.error"].sudo().create(values)
        with self.assertRaises(AccessError):
            self.env["a1.armsoft.import.error"].sudo().with_context(a1_armsoft_evidence_internal_token=True).create(
                values
            )

        issue = batch._record_issue("test_issue", "Recorded by validator.", line=line, field_name="memo")
        self.assertTrue(issue.fingerprint)

    def test_attachment_is_immutable_after_staging(self):
        batch = self._file_batch()
        attachment = (
            self.env["ir.attachment"]
            .sudo()
            .search(
                [
                    ("res_model", "=", batch._name),
                    ("res_id", "=", batch.id),
                    ("res_field", "=", "file_data"),
                ]
            )
        )
        self.assertEqual(len(attachment), 1)

        with self.assertRaises(AccessError):
            attachment.write({"name": "changed.csv"})
        with self.assertRaises(AccessError):
            attachment.unlink()

    def test_partial_attachment_reassignment_cannot_bypass_evidence_guard(self):
        batch = self._file_batch()
        unrelated = self.env["ir.attachment"].sudo().create(
            {
                "name": "unrelated.txt",
                "datas": base64.b64encode(b"unrelated"),
                "res_model": "res.partner",
                "res_id": self.env.company.partner_id.id,
                "res_field": "file_data",
            }
        )

        with self.assertRaises(AccessError):
            unrelated.write({"res_model": batch._name, "res_id": batch.id})

    def test_integrity_check_detects_out_of_band_row_drift(self):
        batch, line = self._fixture_batch("drift.csv")
        batch.action_validate()
        self.env.cr.execute(
            "UPDATE a1_armsoft_import_line_raw SET memo = %s WHERE id = %s",
            ["out-of-band drift", line.id],
        )
        line.invalidate_recordset(["memo"])

        with self.assertRaisesRegex(UserError, "no longer matches its source rows"):
            batch.action_import_to_reporting_ledger()
        self.assertEqual(batch.status, "validated")
