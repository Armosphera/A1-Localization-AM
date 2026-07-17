from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree


MAX_XML_BYTES = 20 * 1024 * 1024
MAX_XML_NODES = 100_000
MAX_XML_TEXT = 4_096
TAG_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{0,127}\Z")


@dataclass(frozen=True)
class BankIssue:
    code: str
    severity: str
    record_index: int
    field: str
    message: str


@dataclass(frozen=True)
class BankTransaction:
    source_identity: str
    booking_date: date
    value_date: date | None
    direction: str
    amount: Decimal
    currency: str
    fx_rate: Decimal | None
    amount_company_currency: Decimal | None
    counterparty: str
    purpose: str
    document_reference: str
    account_reference_masked: str
    content_hash: str


@dataclass
class BankParseResult:
    schema_fingerprint: str
    root_tag: str
    tag_paths: tuple[str, ...]
    transactions: list[BankTransaction] = field(default_factory=list)
    issues: list[BankIssue] = field(default_factory=list)
    opening_balance: Decimal | None = None
    closing_balance: Decimal | None = None
    debit_total: Decimal = Decimal("0")
    credit_total: Decimal = Decimal("0")

    @property
    def has_blocking_issues(self):
        return any(issue.severity == "blocking" for issue in self.issues)


def _local_name(tag):
    return str(tag).rsplit("}", 1)[-1]


def _safe_text(value, *, limit=500):
    return str(value or "").strip()[:limit]


def _decimal(value):
    text = _safe_text(value).replace("\u00a0", "").replace(" ", "")
    if not text:
        return None
    if text.count(",") == 1 and "." not in text:
        text = text.replace(",", ".")
    else:
        text = text.replace(",", "")
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def _date(value):
    text = _safe_text(value)
    for pattern in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%d.%m.%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(text[:19], pattern).date()
        except ValueError:
            pass
    return None


def _parse_root(content):
    if not isinstance(content, bytes) or not 1 <= len(content) <= MAX_XML_BYTES:
        raise ValueError("bank_xml_size_invalid")
    upper = content[: min(len(content), 1_000_000)].upper()
    if any(token in upper for token in (b"<!DOCTYPE", b"<!ENTITY", b" SYSTEM ", b" PUBLIC ")):
        raise ValueError("bank_xml_active_content_forbidden")
    try:
        root = ElementTree.fromstring(content)
    except ElementTree.ParseError as exc:
        raise ValueError("bank_xml_invalid") from exc
    nodes = list(root.iter())
    if not nodes or len(nodes) > MAX_XML_NODES:
        raise ValueError("bank_xml_node_count_invalid")
    if any(len(element.text or "") > MAX_XML_TEXT for element in nodes):
        raise ValueError("bank_xml_text_too_large")
    return root


def inspect_bank_xml(content):
    root = _parse_root(content)
    paths = set()

    def visit(element, parent_path=""):
        name = _local_name(element.tag)
        path = f"{parent_path}/{name}" if parent_path else name
        paths.add(path)
        for child in element:
            visit(child, path)

    visit(root)
    canonical = json.dumps(
        {"root": _local_name(root.tag), "paths": sorted(paths)},
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return {
        "root_tag": _local_name(root.tag),
        "tag_paths": tuple(sorted(paths)),
        "schema_fingerprint": hashlib.sha256(canonical).hexdigest(),
    }


def _validate_mapping(mapping):
    if not isinstance(mapping, dict) or set(mapping) - {"record_tag", "fields", "summary"}:
        raise ValueError("bank_mapping_invalid")
    record_tag = mapping.get("record_tag")
    fields = mapping.get("fields")
    summary = mapping.get("summary", {})
    required = {"source_identity", "booking_date", "currency", "debit", "credit"}
    if not isinstance(record_tag, str) or not TAG_NAME.fullmatch(record_tag):
        raise ValueError("bank_mapping_record_tag_invalid")
    if not isinstance(fields, dict) or not required.issubset(fields):
        raise ValueError("bank_mapping_fields_invalid")
    allowed_fields = required | {
        "value_date",
        "counterparty",
        "purpose",
        "document_reference",
        "account_reference",
        "fx_rate",
        "amount_company_currency",
    }
    if set(fields) - allowed_fields:
        raise ValueError("bank_mapping_fields_invalid")
    for value in list(fields.values()) + list(summary.values()):
        if not isinstance(value, str) or not TAG_NAME.fullmatch(value):
            raise ValueError("bank_mapping_tag_invalid")
    if set(summary) - {"opening_balance", "closing_balance"}:
        raise ValueError("bank_mapping_summary_invalid")
    return record_tag, fields, summary


def validate_bank_mapping(mapping):
    _validate_mapping(mapping)
    return True


def _element_values(element):
    values = {}
    for item in element.iter():
        name = _local_name(item.tag)
        if name not in values and item.text is not None:
            values[name] = _safe_text(item.text)
    return values


def _first_value(root, tag_name):
    for element in root.iter():
        if _local_name(element.tag) == tag_name:
            return _safe_text(element.text)
    return ""


def _masked_account(value):
    compact = re.sub(r"\s+", "", _safe_text(value, limit=128))
    if not compact:
        return ""
    return f"***{compact[-4:]}"


def parse_bank_xml(content, mapping):
    inspection = inspect_bank_xml(content)
    root = _parse_root(content)
    record_tag, field_map, summary = _validate_mapping(mapping)
    result = BankParseResult(**inspection)
    if summary:
        result.opening_balance = _decimal(_first_value(root, summary.get("opening_balance", "")))
        result.closing_balance = _decimal(_first_value(root, summary.get("closing_balance", "")))
    seen = {}
    records = [element for element in root.iter() if _local_name(element.tag) == record_tag]
    if not records:
        result.issues.append(
            BankIssue("transaction_records_missing", "blocking", 0, "record_tag", "No mapped bank transaction record was found.")
        )
        return result
    for index, record in enumerate(records, start=1):
        values = _element_values(record)
        source_identity = _safe_text(values.get(field_map["source_identity"]), limit=128)
        booking_date = _date(values.get(field_map["booking_date"]))
        currency = _safe_text(values.get(field_map["currency"]), limit=8).upper()
        debit = _decimal(values.get(field_map["debit"])) or Decimal("0")
        credit = _decimal(values.get(field_map["credit"])) or Decimal("0")
        problems = []
        if not source_identity:
            problems.append(("bank_source_identity_missing", "source_identity", "An exact bank transaction identity is required."))
        if not booking_date:
            problems.append(("bank_booking_date_invalid", "booking_date", "A valid bank booking date is required."))
        if not re.fullmatch(r"[A-Z]{3}", currency):
            problems.append(("bank_currency_invalid", "currency", "A three-letter currency code is required."))
        if (debit > 0) == (credit > 0):
            problems.append(("bank_direction_ambiguous", "amount", "Exactly one positive debit or credit amount is required."))
        for code, field_name, message in problems:
            result.issues.append(BankIssue(code, "blocking", index, field_name, message))
        if problems:
            continue
        direction = "outflow" if debit > 0 else "inflow"
        amount = debit if debit > 0 else credit
        value_date = _date(values.get(field_map.get("value_date", "")))
        fx_rate = _decimal(values.get(field_map.get("fx_rate", "")))
        amount_company_currency = _decimal(
            values.get(field_map.get("amount_company_currency", ""))
        )
        counterparty = _safe_text(values.get(field_map.get("counterparty", "")))
        purpose = _safe_text(values.get(field_map.get("purpose", "")))
        document_reference = _safe_text(
            values.get(field_map.get("document_reference", "")), limit=128
        )
        account_reference_masked = _masked_account(
            values.get(field_map.get("account_reference", ""))
        )
        payload = {
            "amount": format(amount, "f"),
            "amount_company_currency": format(amount_company_currency, "f")
            if amount_company_currency is not None
            else "",
            "account_reference_masked": account_reference_masked,
            "booking_date": booking_date.isoformat(),
            "counterparty": counterparty,
            "currency": currency,
            "direction": direction,
            "document_reference": document_reference,
            "fx_rate": format(fx_rate, "f") if fx_rate is not None else "",
            "purpose": purpose,
            "source_identity": source_identity,
            "value_date": value_date.isoformat() if value_date else "",
        }
        content_hash = hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        if source_identity in seen:
            code = "bank_source_identity_conflict" if seen[source_identity] != content_hash else "bank_source_identity_duplicate"
            result.issues.append(
                BankIssue(code, "blocking", index, "source_identity", "The bank transaction identity is duplicated in the statement.")
            )
            continue
        seen[source_identity] = content_hash
        transaction = BankTransaction(
            source_identity=source_identity,
            booking_date=booking_date,
            value_date=value_date,
            direction=direction,
            amount=amount,
            currency=currency,
            fx_rate=fx_rate,
            amount_company_currency=amount_company_currency,
            counterparty=counterparty,
            purpose=purpose,
            document_reference=document_reference,
            account_reference_masked=account_reference_masked,
            content_hash=content_hash,
        )
        result.transactions.append(transaction)
        if direction == "outflow":
            result.debit_total += amount
        else:
            result.credit_total += amount
    if result.opening_balance is None or result.closing_balance is None:
        result.issues.append(
            BankIssue(
                "bank_control_balances_missing",
                "blocking",
                0,
                "summary",
                "Opening and closing control balances are required before bank publication.",
            )
        )
    elif abs(result.opening_balance + result.credit_total - result.debit_total - result.closing_balance) > Decimal("0.01"):
        result.issues.append(
            BankIssue(
                "bank_balance_reconciliation_failed",
                "blocking",
                0,
                "summary",
                "Opening balance plus credits minus debits does not equal closing balance.",
            )
        )
    return result
