import base64

from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install", "a1_install")
class TestA1ArmsoftBatchSupersede(TransactionCase):
    REASON = "Corrected source export approved after reconciliation."

    def _batch(
        self,
        name,
        lines,
        status="draft",
        *,
        company=None,
        source_system="manual_fixture",
        accounting_date="2026-01-31",
        period="2026-01",
    ):
        company = company or self.env.company
        values = {
            "source_system": source_system,
            "company_id": company.id,
            "file_name": name,
            "accounting_date": accounting_date,
            "period": period,
        }
        if source_system == "manual_fixture":
            values["file_hash"] = f"hash-{name}"
        else:
            values["file_data"] = base64.b64encode(f"source:{name}".encode())
        batch = self.env["a1.armsoft.import.batch"].create(values)
        batch._stage_raw_lines(
            [
                {
                    "source_row_no": index,
                    "document_no": doc,
                    "document_date": accounting_date,
                    "account_debit": debit,
                    "account_credit": credit,
                    "debit_amount": amount,
                    "credit_amount": amount,
                    "currency_id": company.currency_id.id,
                }
                for index, (doc, debit, credit, amount) in enumerate(lines, start=1)
            ]
        )
        if status in {"validated", "imported"}:
            batch.action_validate()
        if status == "imported":
            batch.action_import_to_reporting_ledger()
        return batch

    def _ledger(self, batch):
        return self.env["a1.finance.ledger.line"].search([("source_batch_id", "=", batch.id)])

    def _assert_still_active(self, batch):
        self.assertEqual(batch.status, "imported")
        self.assertTrue(all(self._ledger(batch).mapped("reporting_enabled")))

    def test_changed_and_removed_lines_are_valid_corrections(self):
        old = self._batch(
            "changed-old.csv",
            [("D1", "111", "521", 100.0), ("D2", "211", "521", 70.0)],
            status="imported",
        )
        corrected = self._batch(
            "changed-new.csv",
            [("D1", "111", "521", 125.0)],
            status="imported",
        )

        old.action_supersede(corrected, self.REASON)

        self.assertEqual(old.status, "superseded")
        self.assertEqual(old.superseded_by_id, corrected)
        self.assertEqual(old.superseded_by_user_id, self.env.user)
        self.assertEqual(old.supersession_reason, self.REASON)
        self.assertTrue(old.superseded_at)
        old_lines = self._ledger(old)
        self.assertTrue(old_lines, "evidence rows must be retained, never deleted")
        self.assertFalse(any(old_lines.mapped("reporting_enabled")))
        self.assertTrue(all(self._ledger(corrected).mapped("reporting_enabled")))

    def test_added_lines_are_valid_corrections(self):
        old = self._batch("added-old.csv", [("D1", "111", "521", 100.0)], status="imported")
        corrected = self._batch(
            "added-new.csv",
            [("D1", "111", "521", 100.0), ("D2", "111", "521", 50.0)],
            status="imported",
        )

        old.action_supersede(corrected, self.REASON)

        self.assertEqual(old.status, "superseded")
        self.assertEqual(len(self._ledger(old)), 2)
        self.assertEqual(len(self._ledger(corrected)), 4)

    def test_requires_imported_distinct_batches_and_reason(self):
        draft = self._batch("draft.csv", [("D1", "111", "521", 10.0)])
        imported = self._batch("imported.csv", [("D1", "111", "521", 10.0)], status="imported")
        validated = self._batch("validated.csv", [("D1", "111", "521", 10.0)], status="validated")

        with self.assertRaisesRegex(UserError, "at least 10 characters"):
            imported.action_supersede(draft, "short")
        with self.assertRaisesRegex(UserError, "must be imported"):
            imported.action_supersede(validated, self.REASON)
        with self.assertRaisesRegex(UserError, "must be imported"):
            draft.action_supersede(imported, self.REASON)
        with self.assertRaisesRegex(UserError, "cannot supersede itself"):
            imported.action_supersede(imported, self.REASON)
        with self.assertRaisesRegex(UserError, "must not exceed"):
            imported.action_supersede(draft, "x" * 1001)

    def test_cycle_identity_must_match(self):
        old = self._batch("identity-old.csv", [("D1", "111", "521", 10.0)], status="imported")
        other_period = self._batch(
            "identity-period.csv",
            [("D1", "111", "521", 10.0)],
            status="imported",
            period="2026-02",
        )
        other_date = self._batch(
            "identity-date.csv",
            [("D1", "111", "521", 10.0)],
            status="imported",
            accounting_date="2026-01-30",
        )
        other_source = self._batch(
            "identity-source.csv",
            [("D1", "111", "521", 10.0)],
            status="imported",
            source_system="legacy_erp",
        )
        other_company = self.env["res.company"].create({"name": "A1 Other Test Company"})
        cross_company = self._batch(
            "identity-company.csv",
            [("D1", "111", "521", 10.0)],
            status="imported",
            company=other_company,
        )

        with self.assertRaisesRegex(UserError, "same accounting date and period"):
            old.action_supersede(other_period, self.REASON)
        with self.assertRaisesRegex(UserError, "same accounting date and period"):
            old.action_supersede(other_date, self.REASON)
        with self.assertRaisesRegex(UserError, "different source system"):
            old.action_supersede(other_source, self.REASON)
        with self.assertRaisesRegex(UserError, "another company"):
            old.action_supersede(cross_company, self.REASON)
        self._assert_still_active(old)

    def test_replacement_projection_must_reconcile_before_withdrawal(self):
        old = self._batch("projection-old.csv", [("D1", "111", "521", 10.0)], status="imported")
        replacement = self._batch("projection-new.csv", [("D1", "111", "521", 20.0)], status="imported")
        source_line = replacement.line_ids[0]
        self.env["a1.finance.ledger.line"].with_context(a1_importer=True).create(
            {
                "company_id": replacement.company_id.id,
                "source_batch_id": replacement.id,
                "source_line_id": source_line.id,
                "accounting_date": replacement.accounting_date,
                "entry_side": "debit",
                "reporting_account_code": "999",
                "amount_debit": 1.0,
                "amount_credit": 0.0,
            }
        )

        with self.assertRaisesRegex(UserError, "projection is incomplete"):
            old.action_supersede(replacement, self.REASON)

        self._assert_still_active(old)

    def test_direct_ledger_mutation_and_override_context_are_refused(self):
        batch = self._batch("immutable.csv", [("D1", "111", "521", 10.0)], status="imported")
        ledger = self._ledger(batch)

        with self.assertRaises(AccessError):
            ledger.with_context(a1_admin_override=True).write({"reporting_enabled": False})
        with self.assertRaises(AccessError):
            ledger.sudo().with_context(a1_admin_override=True).unlink()

        self._assert_still_active(batch)

    def test_withdrawn_rows_cannot_be_reenabled_or_withdrawn_twice(self):
        old = self._batch("reenable-old.csv", [("D1", "111", "521", 10.0)], status="imported")
        new = self._batch("reenable-new.csv", [("D1", "111", "521", 12.0)], status="imported")
        old.action_supersede(new, self.REASON)

        with self.assertRaises(AccessError):
            self._ledger(old).sudo().write({"reporting_enabled": True})
        with self.assertRaisesRegex(UserError, "Only an imported batch"):
            self.env["a1.finance.ledger.line"]._withdraw_batch_for_supersession(old)

    def test_chain_is_allowed_but_cycle_is_impossible(self):
        first = self._batch("chain-1.csv", [("D1", "111", "521", 10.0)], status="imported")
        second = self._batch("chain-2.csv", [("D1", "111", "521", 12.0)], status="imported")
        third = self._batch("chain-3.csv", [("D1", "111", "521", 14.0)], status="imported")

        first.action_supersede(second, self.REASON)
        second.action_supersede(third, self.REASON)

        self.assertEqual(first.superseded_by_id, second)
        self.assertEqual(second.superseded_by_id, third)
        with self.assertRaisesRegex(UserError, "must be imported"):
            third.action_supersede(first, self.REASON)

    def test_non_admin_is_refused(self):
        old = self._batch("admin-old.csv", [("D1", "111", "521", 10.0)], status="imported")
        new = self._batch("admin-new.csv", [("D1", "111", "521", 12.0)], status="imported")
        user = self.env["res.users"].create(
            {
                "name": "A1 Test Viewer",
                "login": "a1-supersede-viewer",
                "group_ids": [(6, 0, [self.env.ref("base.group_user").id])],
            }
        )

        with self.assertRaises(AccessError):
            old.with_user(user).action_supersede(new, self.REASON)

    def test_status_and_line_filters_exclude_superseded_batches(self):
        old = self._batch("filter-old.csv", [("D1", "111", "521", 100.0)], status="imported")
        new = self._batch("filter-new.csv", [("D1", "111", "521", 125.0)], status="imported")
        old.action_supersede(new, self.REASON)

        status_domain = [("source_batch_id.status", "=", "imported")]
        line_domain = [("reporting_enabled", "=", True)]
        self.assertFalse(self._ledger(old) & self.env["a1.finance.ledger.line"].search(status_domain))
        self.assertFalse(self._ledger(old) & self.env["a1.finance.ledger.line"].search(line_domain))
        self.assertTrue(self._ledger(new) <= self.env["a1.finance.ledger.line"].search(status_domain))
        self.assertTrue(self._ledger(new) <= self.env["a1.finance.ledger.line"].search(line_domain))
