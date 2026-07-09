"""Tests for the l10n_am_external_finance_contract runtime contract."""

from unittest import mock

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

# Modules used by the contract guard. Mock paths target the location
# that `account_move.py` and `account_journal.py` actually import from.
_CONTRACT_GUARD = (
    "odoo.addons.l10n_am_external_finance_contract.models.contract_guard"
)
_ACCOUNT_MOVE = (
    "odoo.addons.l10n_am_external_finance_contract.models.account_move"
)
_ACCOUNT_JOURNAL = (
    "odoo.addons.l10n_am_external_finance_contract.models.account_journal"
)


@tagged("post_install", "-at_install", "l10n_am_external_finance_contract")
class TestAccountingContract(TransactionCase):
    """Acceptance tests for the import-only accounting contract."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.AuditLog = cls.env["a1.accounting.audit.log"]
        # Pre-create the general journal so super().create() can resolve
        # journal_id via _search_default_journal. MISC is on the contract
        # allowlist, so it's safe to use.
        existing = cls.env["account.journal"].with_company(cls.company).search(
            [("code", "=", "MISC"), ("type", "=", "general")], limit=1
        )
        if not existing:
            cls.test_journal = cls.env["account.journal"].with_company(
                cls.company
            ).create(
                {"name": "Test General", "code": "MISC", "type": "general"}
            )
        else:
            cls.test_journal = existing
        cls.AccountMove = cls.env["account.move"].with_company(cls.company)
        cls.AccountJournal = cls.env["account.journal"].with_company(
            cls.company
        )
        # Ensure import_only mode is on for the test company.
        cls.company.write({"a1_accounting_mode": "import_only"})

    def _journal(self, code, name="Test Journal"):
        # Helper that creates a journal assuming the contract allows it.
        return self.AccountJournal.create(
            {"name": name, "code": code, "type": "general"}
        )

    def _account(self, code, name="Test Account"):
        """Create or fetch a chart account for the test company."""
        Account = self.env["account.account"].with_company(self.company)
        existing = Account.search([("code", "=", code)], limit=1)
        if existing:
            return existing
        return Account.create(
            {
                "name": name,
                "code": code,
                "account_type": "asset_current",
            }
        )

    def _audit_count(self):
        return self.AuditLog.sudo().search_count([])

    # ---- helpers used by trusted-caller tests -------------------
    def _trusted_patch(self):
        """Patch both import-site references to the trust check."""
        p1 = mock.patch(
            _CONTRACT_GUARD + ".is_external_finance_caller",
            return_value=True,
        )
        p2 = mock.patch(
            _ACCOUNT_MOVE + ".is_external_finance_caller",
            return_value=True,
        )
        p3 = mock.patch(
            _ACCOUNT_JOURNAL + ".is_external_finance_caller",
            return_value=True,
        )
        p1.start()
        p2.start()
        p3.start()
        self.addCleanup(p1.stop)
        self.addCleanup(p2.stop)
        self.addCleanup(p3.stop)

    # 1. account.move.create from a non-trusted caller is rejected.
    def test_manual_account_move_create_is_rejected_in_import_only(self):
        before = self._audit_count()
        account = self._account("99001", name="Reject Test")
        with self.assertRaisesRegex(UserError, "A1 accounting contract"):
            self.AccountMove.with_context(
                default_journal_id=self.test_journal.id
            ).create(
                {
                    "move_type": "entry",
                    "date": "2026-07-09",
                    "journal_id": self.test_journal.id,
                    "line_ids": [
                        (
                            0,
                            0,
                            {
                                "name": "Test",
                                "account_id": account.id,
                                "debit": 100.0,
                                "credit": 0.0,
                            },
                        ),
                        (
                            0,
                            0,
                            {
                                "name": "Test",
                                "account_id": account.id,
                                "debit": 0.0,
                                "credit": 100.0,
                            },
                        ),
                    ],
                }
            )
        # Exactly 1 new audit row.
        self.assertEqual(self._audit_count(), before + 1)

    # 2. account.move.create from a trusted caller succeeds.
    def test_account_move_create_from_trusted_caller_succeeds(self):
        before = self._audit_count()
        self._trusted_patch()
        account = self._account("99002", name="Trusted Test")
        move = self.AccountMove.with_context(
            default_journal_id=self.test_journal.id
        ).create(
            {
                "move_type": "entry",
                "date": "2026-07-09",
                "journal_id": self.test_journal.id,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "name": "Trusted",
                            "account_id": account.id,
                            "debit": 1.0,
                            "credit": 0.0,
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "name": "Trusted",
                            "account_id": account.id,
                            "debit": 0.0,
                            "credit": 1.0,
                        },
                    ),
                ],
            }
        )
        self.assertTrue(move.id)
        # No audit row written for successful whitelisted write.
        self.assertEqual(self._audit_count(), before)

    # 3. account.journal.create is blocked unless code is allowlisted.
    def test_account_journal_create_blocked_unless_allowlisted(self):
        before = self._audit_count()
        with self.assertRaisesRegex(UserError, "manual journal creation"):
            self.AccountJournal.create(
                {"name": "Manual", "code": "MANUAL", "type": "general"}
            )
        self.assertEqual(self._audit_count(), before + 1)

    def test_account_journal_create_allowlisted_codes_succeed(self):
        before = self._audit_count()
        # EXFIN-IMPORT is on the seed allowlist and not pre-created in
        # setUpClass (only MISC is).
        self._trusted_patch()
        journal = self._journal("EXFIN-IMPORT", name="Allowlisted Import")
        self.assertTrue(journal.id)
        self.assertEqual(self._audit_count(), before)

    # 4. CPA override: switching mode to 'dual' lifts the contract.
    def test_cpa_override_dual_mode_permits_account_move_create(self):
        before = self._audit_count()
        self.company.write({"a1_accounting_mode": "dual"})
        account = self._account("99003", name="Dual Mode")
        move = self.AccountMove.with_context(
            default_journal_id=self.test_journal.id
        ).create(
            {
                "move_type": "entry",
                "date": "2026-07-09",
                "journal_id": self.test_journal.id,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "name": "Dual mode",
                            "account_id": account.id,
                            "debit": 1.0,
                            "credit": 0.0,
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "name": "Dual mode",
                            "account_id": account.id,
                            "debit": 0.0,
                            "credit": 1.0,
                        },
                    ),
                ],
            }
        )
        self.assertTrue(move.id)
        self.assertEqual(self._audit_count(), before)
        # Restore import_only for downstream tests.
        self.company.write({"a1_accounting_mode": "import_only"})

    # 5. Audit row contains the caller module extracted via
    #    sys._getframe().f_globals.get('__name__').
    def test_audit_row_records_caller_module(self):
        before = self._audit_count()
        account = self._account("99004", name="Caller")
        try:
            self.AccountMove.with_context(
                default_journal_id=self.test_journal.id
            ).create(
                {
                    "move_type": "entry",
                    "date": "2026-07-09",
                    "journal_id": self.test_journal.id,
                    "line_ids": [
                        (
                            0,
                            0,
                            {
                                "name": "Caller",
                                "account_id": account.id,
                                "debit": 1.0,
                                "credit": 0.0,
                            },
                        ),
                        (
                            0,
                            0,
                            {
                                "name": "Caller",
                                "account_id": account.id,
                                "debit": 0.0,
                                "credit": 1.0,
                            },
                        ),
                    ],
                }
            )
        except UserError:
            pass
        new_rows = self.AuditLog.sudo().search(
            [], order="id desc", limit=1
        )
        self.assertEqual(self._audit_count(), before + 1)
        self.assertEqual(new_rows.attempted_model, "account.move")
        self.assertEqual(new_rows.attempted_operation, "create")
        self.assertTrue(new_rows.caller_module)
        self.assertFalse(
            new_rows.caller_module.startswith(
                "odoo.addons.l10n_am_external_finance"
            ),
            "Audit row must NOT mark a non-trusted caller as trusted",
        )

    # 6. No audit row on successful whitelisted writes — covered by
    #    test_account_move_create_from_trusted_caller_succeeds and
    #    test_account_journal_create_allowlisted_codes_succeed above.

    # 7. Bulk import (1000 lines) in import_only mode with 0 audit rows
    #    when the caller is trusted. We pair each debit line with a
    #    matching credit line so the move balances — the contract doesn't
    #    touch accounting logic, only the call gate.
    def test_bulk_import_thousand_lines_zero_audit_rows(self):
        before = self._audit_count()
        self._trusted_patch()
        debit_account = self._account("99005", name="Bulk Debit")
        credit_account = self._account("99006", name="Bulk Credit")
        lines = []
        for i in range(1000):
            amount = 1.0 + (i % 7) * 0.01
            lines.append(
                (
                    0,
                    0,
                    {
                        "name": "Bulk-D-%d" % i,
                        "account_id": debit_account.id,
                        "debit": amount,
                        "credit": 0.0,
                    },
                )
            )
            lines.append(
                (
                    0,
                    0,
                    {
                        "name": "Bulk-C-%d" % i,
                        "account_id": credit_account.id,
                        "debit": 0.0,
                        "credit": amount,
                    },
                )
            )
        move = self.AccountMove.with_context(
            default_journal_id=self.test_journal.id
        ).create(
            {
                "move_type": "entry",
                "date": "2026-07-09",
                "journal_id": self.test_journal.id,
                "line_ids": lines,
            }
        )
        self.assertTrue(move.id)
        self.assertEqual(self._audit_count(), before)

    # 8. Manual account.move.create blocked 100 times → exactly 100
    #    audit rows (one per attempt).
    def test_hundred_blocked_attempts_yield_hundred_audit_rows(self):
        before = self._audit_count()
        account = self._account("99006", name="Loop")
        for _ in range(100):
            try:
                self.AccountMove.with_context(
                    default_journal_id=self.test_journal.id
                ).create(
                    {
                        "move_type": "entry",
                        "date": "2026-07-09",
                        "journal_id": self.test_journal.id,
                        "line_ids": [
                            (
                                0,
                                0,
                                {
                                    "name": "Loop",
                                    "account_id": account.id,
                                    "debit": 1.0,
                                    "credit": 0.0,
                                },
                            ),
                            (
                                0,
                                0,
                                {
                                    "name": "Loop",
                                    "account_id": account.id,
                                    "debit": 0.0,
                                    "credit": 1.0,
                                },
                            ),
                        ],
                    }
                )
            except UserError:
                pass
        self.assertEqual(self._audit_count(), before + 100)