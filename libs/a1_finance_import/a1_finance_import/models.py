from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any


@dataclass(frozen=True)
class JournalLine:
    source_row_no: int
    journal_code: str
    document_no: str
    document_date: date | None
    account_debit: str
    account_credit: str
    debit_amount: Decimal
    credit_amount: Decimal
    currency: str = "AMD"
    fx_rate: Decimal = Decimal("1")
    partner_code: str = ""
    cost_center: str = ""
    department: str = ""
    project: str = ""
    memo: str = ""
    raw_payload: dict[str, Any] = field(default_factory=dict)

    def to_jsonable(self) -> dict[str, Any]:
        data = asdict(self)
        data["document_date"] = self.document_date.isoformat() if self.document_date else None
        data["debit_amount"] = str(self.debit_amount)
        data["credit_amount"] = str(self.credit_amount)
        data["fx_rate"] = str(self.fx_rate)
        return data


@dataclass(frozen=True)
class ImportBatch:
    source_system: str
    file_name: str
    file_hash: str
    accounting_date: date
    period: str
    lines: list[JournalLine]
    currency: str = "AMD"

    def total_debit(self) -> Decimal:
        return sum((line.debit_amount for line in self.lines), Decimal("0"))

    def total_credit(self) -> Decimal:
        return sum((line.credit_amount for line in self.lines), Decimal("0"))

    def to_jsonable(self) -> dict[str, Any]:
        return {
            "source_system": self.source_system,
            "file_name": self.file_name,
            "file_hash": self.file_hash,
            "accounting_date": self.accounting_date.isoformat(),
            "period": self.period,
            "currency": self.currency,
            "line_count": len(self.lines),
            "debit_total": str(self.total_debit()),
            "credit_total": str(self.total_credit()),
            "lines": [line.to_jsonable() for line in self.lines],
        }


@dataclass(frozen=True)
class ValidationErrorItem:
    code: str
    message: str
    row: int | None = None
    severity: str = "error"

    def to_jsonable(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ValidationReport:
    status: str
    batch: ImportBatch
    errors: list[ValidationErrorItem]
    warnings: list[ValidationErrorItem]
    duplicate_known: bool = False

    def ok(self) -> bool:
        return self.status == "validated" and not self.errors

    def to_jsonable(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "duplicate_known": self.duplicate_known,
            "batch": self.batch.to_jsonable(),
            "errors": [item.to_jsonable() for item in self.errors],
            "warnings": [item.to_jsonable() for item in self.warnings],
        }
