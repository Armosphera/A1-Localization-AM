"""Publication gate for bank source controls and normalized rows."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from decimal import Decimal

from .client import BankFetchResult
from .errors import BankSyncError
from .onboarding import canonical_json


@dataclass(frozen=True)
class BankReconciliation:
    account_count: int
    transaction_count: int
    debit_total: Decimal
    credit_total: Decimal
    opening_balance_total: Decimal
    closing_balance_total: Decimal
    sha256: str

    def as_payload(self) -> dict[str, object]:
        return {
            "account_count": self.account_count,
            "closing_balance_total": format(self.closing_balance_total, "f"),
            "credit_total": format(self.credit_total, "f"),
            "debit_total": format(self.debit_total, "f"),
            "opening_balance_total": format(self.opening_balance_total, "f"),
            "sha256": self.sha256,
            "status": "PASS_SOURCE_RECONCILIATION",
            "transaction_count": self.transaction_count,
        }


def reconcile(result: BankFetchResult, *, to_date: str) -> BankReconciliation:
    accounts = {item.source_account_id: item for item in result.accounts}
    if set(accounts) != set(result.controls_by_account):
        raise BankSyncError(
            "reconciliation_account_inventory",
            "bank account and statement-control inventories differ",
        )
    transactions_by_account = {account_id: [] for account_id in accounts}
    for transaction in result.transactions:
        if transaction.source_account_id not in accounts:
            raise BankSyncError(
                "reconciliation_account_link",
                "bank transaction references an unknown account identity",
            )
        transactions_by_account[transaction.source_account_id].append(transaction)

    account_results: dict[str, dict[str, object]] = {}
    debit_total = Decimal("0")
    credit_total = Decimal("0")
    opening_total = Decimal("0")
    closing_total = Decimal("0")
    for account_id, account in sorted(accounts.items()):
        controls = result.controls_by_account[account_id]
        rows = transactions_by_account[account_id]
        if account.as_of != to_date:
            raise BankSyncError(
                "reconciliation_balance_date",
                "bank account balance is not for the requested through date",
            )
        if any(row.currency != account.currency for row in rows):
            raise BankSyncError(
                "reconciliation_currency",
                "bank statement transaction currency differs from its account",
            )
        debit = sum((item.debit for item in rows), Decimal("0"))
        credit = sum((item.credit for item in rows), Decimal("0"))
        if len(rows) != controls.source_row_count:
            raise BankSyncError("reconciliation_row_count", "bank statement row count does not reconcile")
        if debit != controls.source_debit_total or credit != controls.source_credit_total:
            raise BankSyncError("reconciliation_turnover", "bank statement debit or credit total does not reconcile")
        if controls.opening_balance + credit - debit != controls.closing_balance:
            raise BankSyncError("reconciliation_balance_equation", "bank statement balance equation does not reconcile")
        if (
            account.opening_balance != controls.opening_balance
            or account.closing_balance != controls.closing_balance
        ):
            raise BankSyncError(
                "reconciliation_account_balance",
                "bank account and statement balances do not reconcile",
            )
        account_results[account_id] = {
            "closing_balance": format(controls.closing_balance, "f"),
            "credit_total": format(credit, "f"),
            "currency": account.currency,
            "debit_total": format(debit, "f"),
            "opening_balance": format(controls.opening_balance, "f"),
            "row_count": len(rows),
        }
        debit_total += debit
        credit_total += credit
        opening_total += controls.opening_balance
        closing_total += controls.closing_balance

    payload = {
        "accounts": account_results,
        "closing_balance_total": format(closing_total, "f"),
        "credit_total": format(credit_total, "f"),
        "debit_total": format(debit_total, "f"),
        "opening_balance_total": format(opening_total, "f"),
        "status": "PASS_SOURCE_RECONCILIATION",
        "transaction_count": len(result.transactions),
    }
    return BankReconciliation(
        account_count=len(accounts),
        transaction_count=len(result.transactions),
        debit_total=debit_total,
        credit_total=credit_total,
        opening_balance_total=opening_total,
        closing_balance_total=closing_total,
        sha256=hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest(),
    )
