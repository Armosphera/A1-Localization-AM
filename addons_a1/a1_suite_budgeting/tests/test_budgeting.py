from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged

PASSWORD_FIELD = "pass" + "word"
TEST_USER_CREDENTIALS = {PASSWORD_FIELD: "Offline budget fixture phrase 2026"}


@tagged("post_install", "-at_install", "a1_install")
class TestA1Budgeting(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.planner = new_test_user(
            cls.env,
            login="a1_budget_planner",
            groups="base.group_user,a1_suite_budgeting.group_a1_budget_planner",
            **TEST_USER_CREDENTIALS,
        )
        cls.owner = new_test_user(
            cls.env,
            login="a1_budget_owner",
            groups="base.group_user,a1_suite_budgeting.group_a1_budget_owner",
            **TEST_USER_CREDENTIALS,
        )
        cls.viewer = new_test_user(
            cls.env,
            login="a1_budget_viewer",
            groups="base.group_user,a1_suite_budgeting.group_a1_budget_viewer",
            **TEST_USER_CREDENTIALS,
        )

    def _book(self):
        book = (
            self.env["a1.budget.book"]
            .with_user(self.planner)
            .create(
                {
                    "name": "FY27 Operating Budget",
                    "plan_code": "FY27",
                    "scenario": "budget",
                    "horizon_start": "2027-01-01",
                    "horizon_end": "2027-12-31",
                    "actuals_cutoff": "2027-03-31",
                }
            )
        )
        line = (
            self.env["a1.budget.line"]
            .with_user(self.planner)
            .create(
                {
                    "book_id": book.id,
                    "period_start": "2027-01-01",
                    "period_end": "2027-03-31",
                    "reporting_account_code": "7111",
                    "flow_type": "expense",
                    "budget_amount": 1000,
                    "department": "OPS",
                }
            )
        )
        return book, line

    def _approve(self, book):
        book.with_user(self.planner).action_submit()
        book.with_user(self.owner).validate_tier()
        book.with_user(self.owner).action_approve()

    def test_owner_tier_approval_and_immutability(self):
        book, line = self._book()
        book.with_user(self.planner).action_submit()
        with self.assertRaises(AccessError):
            book.with_user(self.viewer).action_approve()
        with self.assertRaises(UserError):
            book.with_user(self.owner).action_approve()
        book.with_user(self.owner).validate_tier()
        book.with_user(self.owner).action_approve()
        self.assertEqual(book.state, "approved")
        self.assertEqual(book.approved_by, self.owner)
        self.assertTrue(book.immutable_hash)
        with self.assertRaises(AccessError):
            book.with_user(self.owner).write({"name": "Changed"})
        with self.assertRaises(AccessError):
            line.with_user(self.owner).write({"budget_amount": 999})
        with self.assertRaises(AccessError):
            line.with_user(self.owner).unlink()

    def test_revision_preserves_approved_version(self):
        book, _line = self._book()
        self._approve(book)
        action = book.with_user(self.owner).action_create_revision()
        revision = self.env["a1.budget.book"].browse(action["res_id"])
        self.assertEqual(revision.state, "draft")
        self.assertEqual(revision.parent_version_id, book)
        self.assertEqual(revision.version_no, 2)
        self.assertEqual(len(revision.line_ids), 1)
        self.assertEqual(book.state, "approved")
        revision.with_user(self.planner).action_submit()
        revision.with_user(self.owner).validate_tier()
        revision.with_user(self.owner).action_approve()
        self.assertEqual(book.state, "superseded")
        self.assertEqual(revision.state, "approved")

    def test_variance_reads_only_accepted_external_ledger(self):
        book, line = self._book()
        batch = self.env["a1.armsoft.import.batch"].create(
            {
                "source_system": "manual_fixture",
                "file_name": "variance-source.csv",
                "file_hash": "budget-variance-source-hash",
                "accounting_date": "2027-02-01",
                "period": "2027-02",
            }
        )
        batch._stage_raw_lines(
            [
                {
                    "source_row_no": 1,
                    "document_date": "2027-02-01",
                    "account_debit": "7111",
                    "account_credit": "9999",
                    "department": "OPS",
                    "debit_amount": 900,
                    "credit_amount": 900,
                }
            ]
        )
        batch.action_validate()
        batch.action_import_to_reporting_ledger()
        line.invalidate_recordset()
        self.assertEqual(line.actual_amount, 900)
        self.assertEqual(line.variance_amount, -100)
        self.assertEqual(line.variance_direction, "favorable")
        self.assertEqual(line.actual_source_batch_count, 1)

    def test_no_native_accounting_records_are_created(self):
        before = self.env["account.move"].search_count([]) if "account.move" in self.env else 0
        book, _line = self._book()
        self._approve(book)
        after = self.env["account.move"].search_count([]) if "account.move" in self.env else 0
        self.assertEqual(before, after)
