"""Deterministic normalization for exact bank API account and statement rows."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from .contract import BankApiOperation
from .errors import BankSyncError
from .onboarding import canonical_json

ISO_CURRENCY_RE = re.compile(r"[A-Z]{3}\Z")
SAFE_ID_RE = re.compile(r"[^\x00-\x1f\x7f]{1,128}\Z")
MAX_TEXT = 4096
MAX_ROWS_PER_PAGE = 5000


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise BankSyncError("api_json_duplicate_key", "bank API JSON contains a duplicate object key")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise BankSyncError("api_json_non_finite", f"bank API JSON contains non-finite value {value}")


def decode_page(payload: bytes) -> Any:
    try:
        return json.loads(
            payload,
            object_pairs_hook=_strict_object,
            parse_constant=_reject_constant,
        )
    except BankSyncError:
        raise
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise BankSyncError("api_json_invalid", "bank API response is not valid UTF-8 JSON") from exc


def pointer(value: Any, path: str) -> Any:
    current = value
    for token in path.split("/")[1:]:
        name = token.replace("~1", "/").replace("~0", "~")
        if isinstance(current, dict) and name in current:
            current = current[name]
        elif isinstance(current, list) and name.isdigit() and int(name) < len(current):
            current = current[int(name)]
        else:
            raise BankSyncError("api_schema_drift", f"bank API response is missing mapped pointer {path}")
    return current


def optional_pointer(value: Any, path: str | None) -> Any:
    if path is None:
        return None
    try:
        return pointer(value, path)
    except BankSyncError as exc:
        if exc.code == "api_schema_drift":
            return None
        raise


def _text(value: Any, *, field: str, required: bool = False, limit: int = MAX_TEXT) -> str:
    if value is None and not required:
        return ""
    if not isinstance(value, (str, int)) or isinstance(value, bool):
        raise BankSyncError("api_field_invalid", f"bank API field {field} is not text")
    result = str(value).strip()
    if (required and not result) or len(result) > limit or any(ord(character) < 32 for character in result):
        raise BankSyncError("api_field_invalid", f"bank API field {field} is invalid")
    return result


def _identity(value: Any, *, field: str) -> str:
    result = _text(value, field=field, required=True, limit=128)
    if not SAFE_ID_RE.fullmatch(result):
        raise BankSyncError("api_identity_invalid", f"bank API identity {field} is invalid")
    return result


def _currency(value: Any) -> str:
    result = _text(value, field="currency", required=True, limit=3).upper()
    if not ISO_CURRENCY_RE.fullmatch(result):
        raise BankSyncError("api_currency_invalid", "bank API currency is not an ISO three-letter code")
    return result


def _decimal(value: Any, *, field: str) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise BankSyncError("api_amount_invalid", f"bank API amount {field} is missing")
    if isinstance(value, float) and not math.isfinite(value):
        raise BankSyncError("api_amount_invalid", f"bank API amount {field} is not finite")
    try:
        result = Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise BankSyncError("api_amount_invalid", f"bank API amount {field} is invalid") from exc
    if not result.is_finite() or abs(result) > Decimal("1000000000000000000"):
        raise BankSyncError("api_amount_invalid", f"bank API amount {field} is outside bounds")
    return result


def _integer(value: Any, *, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0 or value > 5_000_000:
        raise BankSyncError("api_control_invalid", f"bank API control {field} is invalid")
    return value


def _date(value: Any, *, field: str, required: bool = True) -> str:
    if value in (None, "") and not required:
        return ""
    text = _text(value, field=field, required=True, limit=10)
    try:
        parsed = dt.date.fromisoformat(text)
    except ValueError as exc:
        raise BankSyncError("api_date_invalid", f"bank API date {field} is invalid") from exc
    if text != parsed.isoformat():
        raise BankSyncError("api_date_invalid", f"bank API date {field} is not canonical")
    return text


def _timestamp(value: Any, *, field: str) -> str:
    text = _text(value, field=field, required=True, limit=40)
    try:
        parsed = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise BankSyncError("api_timestamp_invalid", f"bank API timestamp {field} is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise BankSyncError("api_timestamp_invalid", f"bank API timestamp {field} lacks timezone")
    return parsed.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _masked_account(value: Any) -> str:
    compact = re.sub(r"\s+", "", _text(value, field="account_reference", required=True, limit=128))
    return f"***{compact[-4:]}"


def _hash(payload: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class AccountRecord:
    source_account_id: str
    account_reference_masked: str
    currency: str
    opening_balance: Decimal
    closing_balance: Decimal
    available_balance: Decimal
    as_of: str
    content_hash: str

    def as_payload(self) -> dict[str, Any]:
        return {
            "account_reference_masked": self.account_reference_masked,
            "as_of": self.as_of,
            "available_balance": format(self.available_balance, "f"),
            "closing_balance": format(self.closing_balance, "f"),
            "currency": self.currency,
            "opening_balance": format(self.opening_balance, "f"),
            "source_account_id": self.source_account_id,
        }


@dataclass(frozen=True)
class TransactionRecord:
    source_transaction_id: str
    source_account_id: str
    booking_date: str
    value_date: str
    currency: str
    debit: Decimal
    credit: Decimal
    counterparty: str
    purpose: str
    document_reference: str
    updated_at: str
    content_hash: str

    @property
    def direction(self) -> str:
        return "outflow" if self.debit > 0 else "inflow"

    @property
    def amount(self) -> Decimal:
        return self.debit if self.debit > 0 else self.credit

    def as_payload(self) -> dict[str, Any]:
        return {
            "booking_date": self.booking_date,
            "counterparty": self.counterparty,
            "credit": format(self.credit, "f"),
            "currency": self.currency,
            "debit": format(self.debit, "f"),
            "document_reference": self.document_reference,
            "purpose": self.purpose,
            "source_account_id": self.source_account_id,
            "source_transaction_id": self.source_transaction_id,
            "updated_at": self.updated_at,
            "value_date": self.value_date,
        }


@dataclass(frozen=True)
class StatementControls:
    source_row_count: int
    source_debit_total: Decimal
    source_credit_total: Decimal
    opening_balance: Decimal
    closing_balance: Decimal

    def as_payload(self) -> dict[str, Any]:
        return {
            "closing_balance": format(self.closing_balance, "f"),
            "opening_balance": format(self.opening_balance, "f"),
            "source_credit_total": format(self.source_credit_total, "f"),
            "source_debit_total": format(self.source_debit_total, "f"),
            "source_row_count": self.source_row_count,
        }


def _rows(document: Any, operation: BankApiOperation) -> list[dict[str, Any]]:
    value = pointer(document, operation.rows_pointer)
    if not isinstance(value, list) or len(value) > MAX_ROWS_PER_PAGE:
        raise BankSyncError("api_rows_invalid", "bank API rows are missing or exceed the page limit")
    if any(not isinstance(item, dict) for item in value):
        raise BankSyncError("api_rows_invalid", "bank API rows must be objects")
    return value


def parse_account_page(document: Any, operation: BankApiOperation) -> tuple[AccountRecord, ...]:
    result: list[AccountRecord] = []
    for row in _rows(document, operation):
        source_account_id = _identity(
            pointer(row, operation.field_pointers["source_account_id"]),
            field="source_account_id",
        )
        payload = {
            "account_reference_masked": _masked_account(
                pointer(row, operation.field_pointers["account_reference"])
            ),
            "as_of": _date(pointer(row, operation.field_pointers["as_of"]), field="as_of"),
            "available_balance": format(
                _decimal(
                    pointer(row, operation.field_pointers["available_balance"]),
                    field="available_balance",
                ),
                "f",
            ),
            "closing_balance": format(
                _decimal(pointer(row, operation.field_pointers["closing_balance"]), field="closing_balance"),
                "f",
            ),
            "currency": _currency(pointer(row, operation.field_pointers["currency"])),
            "opening_balance": format(
                _decimal(pointer(row, operation.field_pointers["opening_balance"]), field="opening_balance"),
                "f",
            ),
            "source_account_id": source_account_id,
        }
        result.append(
            AccountRecord(
                source_account_id=source_account_id,
                account_reference_masked=payload["account_reference_masked"],
                currency=payload["currency"],
                opening_balance=Decimal(payload["opening_balance"]),
                closing_balance=Decimal(payload["closing_balance"]),
                available_balance=Decimal(payload["available_balance"]),
                as_of=payload["as_of"],
                content_hash=_hash(payload),
            )
        )
    return tuple(result)


def parse_transaction_page(
    document: Any,
    operation: BankApiOperation,
) -> tuple[tuple[TransactionRecord, ...], StatementControls]:
    result: list[TransactionRecord] = []
    for row in _rows(document, operation):
        source_transaction_id = _identity(
            pointer(row, operation.field_pointers["source_transaction_id"]),
            field="source_transaction_id",
        )
        source_account_id = _identity(
            pointer(row, operation.field_pointers["source_account_id"]),
            field="source_account_id",
        )
        debit = _decimal(pointer(row, operation.field_pointers["debit"]), field="debit")
        credit = _decimal(pointer(row, operation.field_pointers["credit"]), field="credit")
        if debit < 0 or credit < 0 or (debit > 0) == (credit > 0):
            raise BankSyncError(
                "api_direction_ambiguous",
                "bank API transaction must contain exactly one positive debit or credit",
            )
        payload = {
            "booking_date": _date(
                pointer(row, operation.field_pointers["booking_date"]), field="booking_date"
            ),
            "counterparty": _text(
                optional_pointer(row, operation.field_pointers["counterparty"]), field="counterparty"
            ),
            "credit": format(credit, "f"),
            "currency": _currency(pointer(row, operation.field_pointers["currency"])),
            "debit": format(debit, "f"),
            "document_reference": _text(
                optional_pointer(row, operation.field_pointers["document_reference"]),
                field="document_reference",
                limit=256,
            ),
            "purpose": _text(optional_pointer(row, operation.field_pointers["purpose"]), field="purpose"),
            "source_account_id": source_account_id,
            "source_transaction_id": source_transaction_id,
            "updated_at": _timestamp(
                pointer(row, operation.field_pointers["updated_at"]), field="updated_at"
            ),
            "value_date": _date(
                optional_pointer(row, operation.field_pointers["value_date"]),
                field="value_date",
                required=False,
            ),
        }
        result.append(
            TransactionRecord(
                source_transaction_id=source_transaction_id,
                source_account_id=source_account_id,
                booking_date=payload["booking_date"],
                value_date=payload["value_date"],
                currency=payload["currency"],
                debit=debit,
                credit=credit,
                counterparty=payload["counterparty"],
                purpose=payload["purpose"],
                document_reference=payload["document_reference"],
                updated_at=payload["updated_at"],
                content_hash=_hash(payload),
            )
        )
    if operation.control_pointers is None:
        raise BankSyncError("api_controls_missing", "bank API transaction controls are not mapped")
    controls = StatementControls(
        source_row_count=_integer(
            pointer(document, operation.control_pointers["source_row_count"]),
            field="source_row_count",
        ),
        source_debit_total=_decimal(
            pointer(document, operation.control_pointers["source_debit_total"]),
            field="source_debit_total",
        ),
        source_credit_total=_decimal(
            pointer(document, operation.control_pointers["source_credit_total"]),
            field="source_credit_total",
        ),
        opening_balance=_decimal(
            pointer(document, operation.control_pointers["opening_balance"]), field="opening_balance"
        ),
        closing_balance=_decimal(
            pointer(document, operation.control_pointers["closing_balance"]), field="closing_balance"
        ),
    )
    return tuple(result), controls
