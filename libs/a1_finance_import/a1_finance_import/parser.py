from __future__ import annotations

import csv
import hashlib
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Iterable, Mapping, Sequence

from .models import ImportBatch, JournalLine

# source_row_no is deliberately optional: many XML/XLSX exports do not include it.
REQUIRED_COLUMNS = {
    "account_debit",
    "account_credit",
    "debit_amount",
    "credit_amount",
}

OPTIONAL_COLUMNS = {
    "source_row_no",
    "journal_code",
    "document_no",
    "document_date",
    "currency",
    "fx_rate",
    "partner_code",
    "cost_center",
    "department",
    "project",
    "memo",
}

HEADER_ALIASES: dict[str, tuple[str, ...]] = {
    "source_row_no": ("source_row_no", "row_no", "row", "line", "line_no", "source_row", "տող"),
    "journal_code": ("journal_code", "journal", "journalcode", "journal_id", "մատյան"),
    "document_no": ("document_no", "doc_no", "document", "document_number", "docnumber", "փաստաթուղթ"),
    "document_date": ("document_date", "doc_date", "date", "operation_date", "posting_date", "ամսաթիվ"),
    "account_debit": ("account_debit", "debit_account", "debet_account", "dt_account", "debit", "debitaccount", "դեբետ"),
    "account_credit": ("account_credit", "credit_account", "kt_account", "credit", "creditaccount", "կրեդիտ"),
    "debit_amount": ("debit_amount", "amount_debit", "debit_value", "dt_amount", "debit_sum", "debitamount", "դեբետ_գումար"),
    "credit_amount": ("credit_amount", "amount_credit", "credit_value", "kt_amount", "credit_sum", "creditamount", "կրեդիտ_գումար"),
    "currency": ("currency", "currency_code", "ccy", "արժույթ"),
    "fx_rate": ("fx_rate", "rate", "exchange_rate", "փոխարժեք"),
    "partner_code": ("partner_code", "partner", "counterparty", "counterparty_code", "գործընկեր"),
    "cost_center": ("cost_center", "costcenter", "cost_centre", "ծախսակենտրոն"),
    "department": ("department", "dept", "department_code", "բաժին"),
    "project": ("project", "project_code", "նախագիծ"),
    "memo": ("memo", "description", "comment", "note", "narration", "նկարագրություն"),
}

ALIAS_TO_CANONICAL = {
    re.sub(r"[^0-9a-zա-ֆ]+", "_", alias.strip().lower()).strip("_"): canonical
    for canonical, aliases in HEADER_ALIASES.items()
    for alias in aliases
}

SUPPORTED_FORMATS = {"auto", "csv", "xml", "xlsx"}


def file_sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _normalize_header(name: str | None) -> str:
    return re.sub(r"[^0-9a-zա-ֆ]+", "_", str(name or "").strip().lower()).strip("_")


def canonicalize_row(row: Mapping[str, object]) -> dict[str, str]:
    """Map Armenian Software/Armsoft/Excel/XML column aliases to canonical A1 fields."""
    canonical: dict[str, str] = {}
    for key, value in row.items():
        normalized_key = _normalize_header(str(key))
        target = ALIAS_TO_CANONICAL.get(normalized_key, normalized_key)
        if target in REQUIRED_COLUMNS or target in OPTIONAL_COLUMNS:
            if value is None:
                canonical[target] = ""
            elif isinstance(value, datetime):
                canonical[target] = value.date().isoformat()
            elif isinstance(value, date):
                canonical[target] = value.isoformat()
            else:
                canonical[target] = str(value).strip()
    return canonical


def _parse_decimal(value: str | None, *, row: int, field: str) -> Decimal:
    text = (value or "0").strip().replace(" ", "")
    # Accept both Armenian/Russian decimal commas (1000,25) and thousand commas (1,000.25).
    if "," in text and "." not in text:
        text = text.replace(",", ".")
    elif "," in text and "." in text:
        text = text.replace(",", "")
    try:
        return Decimal(text or "0")
    except InvalidOperation as exc:
        raise ValueError(f"Row {row}: invalid decimal in {field}: {value!r}") from exc


def _parse_date(value: str | None, *, row: int) -> date | None:
    text = (value or "").strip()
    if not text:
        return None
    # ISO datetime exported from XML/Excel.
    if "T" in text:
        try:
            return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
        except ValueError:
            pass
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Row {row}: invalid date: {value!r}; expected YYYY-MM-DD, DD.MM.YYYY, DD/MM/YYYY, or ISO datetime")


def _normalize_account(code: str | None) -> str:
    # ARLIS PDF/HTML and Excel exports can contain spacing inside codes, e.g. "1 34".
    return "".join((code or "").split())


def _iter_lines(rows: Iterable[Mapping[str, object]]) -> list[JournalLine]:
    parsed: list[JournalLine] = []
    for index, raw_row in enumerate(rows, start=2):
        row = canonicalize_row(raw_row)
        missing = REQUIRED_COLUMNS - set(row)
        if missing:
            raise ValueError(f"Row {index}: missing required fields after normalization: {sorted(missing)}")
        source_row_no_raw = (row.get("source_row_no") or str(index - 1)).strip()
        try:
            source_row_no = int(source_row_no_raw)
        except ValueError as exc:
            raise ValueError(f"Row {index}: invalid source_row_no: {source_row_no_raw!r}") from exc
        parsed.append(
            JournalLine(
                source_row_no=source_row_no,
                journal_code=(row.get("journal_code") or "").strip(),
                document_no=(row.get("document_no") or "").strip(),
                document_date=_parse_date(row.get("document_date"), row=index),
                account_debit=_normalize_account(row.get("account_debit")),
                account_credit=_normalize_account(row.get("account_credit")),
                debit_amount=_parse_decimal(row.get("debit_amount"), row=index, field="debit_amount"),
                credit_amount=_parse_decimal(row.get("credit_amount"), row=index, field="credit_amount"),
                currency=(row.get("currency") or "AMD").strip().upper(),
                fx_rate=_parse_decimal(row.get("fx_rate") or "1", row=index, field="fx_rate"),
                partner_code=(row.get("partner_code") or "").strip(),
                cost_center=(row.get("cost_center") or "").strip(),
                department=(row.get("department") or "").strip(),
                project=(row.get("project") or "").strip(),
                memo=(row.get("memo") or "").strip(),
                raw_payload=dict(raw_row),
            )
        )
    return parsed


def _make_batch(
    path: Path,
    rows: Sequence[Mapping[str, object]],
    *,
    source_system: str,
    accounting_date: date,
    period: str,
    currency: str = "AMD",
) -> ImportBatch:
    return ImportBatch(
        source_system=source_system,
        file_name=path.name,
        file_hash=file_sha256(path),
        accounting_date=accounting_date,
        period=period,
        lines=_iter_lines(rows),
        currency=currency.upper(),
    )


def parse_journal_csv(
    path: str | Path,
    *,
    source_system: str,
    accounting_date: date,
    period: str,
    currency: str = "AMD",
) -> ImportBatch:
    path = Path(path)
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("CSV file has no header row")
        rows = list(reader)
    return _make_batch(path, rows, source_system=source_system, accounting_date=accounting_date, period=period, currency=currency)


def _local_name(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def parse_journal_xml(
    path: str | Path,
    *,
    source_system: str,
    accounting_date: date,
    period: str,
    currency: str = "AMD",
) -> ImportBatch:
    path = Path(path)
    root = ET.parse(path).getroot()
    rows: list[dict[str, object]] = []
    for elem in root.iter():
        row: dict[str, object] = dict(elem.attrib)
        child_count = 0
        for child in list(elem):
            # Only flatten simple child elements. Complex/nested rows should be exported with a stable schema.
            if list(child):
                continue
            child_count += 1
            row[_local_name(child.tag)] = child.text or ""
        canonical = canonicalize_row(row)
        if child_count and REQUIRED_COLUMNS.issubset(set(canonical)):
            rows.append(row)
    if not rows:
        raise ValueError("XML file contains no journal line elements with the required debit/credit fields")
    return _make_batch(path, rows, source_system=source_system, accounting_date=accounting_date, period=period, currency=currency)


def parse_journal_xlsx(
    path: str | Path,
    *,
    source_system: str,
    accounting_date: date,
    period: str,
    currency: str = "AMD",
    sheet_name: str | None = None,
) -> ImportBatch:
    path = Path(path)
    try:
        from openpyxl import load_workbook  # type: ignore
    except Exception as exc:  # pragma: no cover - depends on runtime packaging
        raise RuntimeError("XLSX import requires optional Python dependency: openpyxl") from exc
    workbook = load_workbook(path, read_only=True, data_only=True)
    sheet = workbook[sheet_name] if sheet_name else workbook[workbook.sheetnames[0]]
    rows_iter = sheet.iter_rows(values_only=True)
    try:
        headers = [str(value or "").strip() for value in next(rows_iter)]
    except StopIteration as exc:
        raise ValueError("XLSX sheet is empty") from exc
    if not any(headers):
        raise ValueError("XLSX first row must contain headers")
    rows: list[dict[str, object]] = []
    for values in rows_iter:
        if not values or not any(value not in (None, "") for value in values):
            continue
        rows.append({headers[index]: value for index, value in enumerate(values) if index < len(headers) and headers[index]})
    return _make_batch(path, rows, source_system=source_system, accounting_date=accounting_date, period=period, currency=currency)


def detect_journal_format(path: str | Path, requested: str = "auto") -> str:
    requested = (requested or "auto").lower()
    if requested not in SUPPORTED_FORMATS:
        raise ValueError(f"Unsupported journal format {requested!r}. Expected one of {sorted(SUPPORTED_FORMATS)}")
    if requested != "auto":
        return requested
    suffix = Path(path).suffix.lower().lstrip(".")
    if suffix in {"csv", "xml", "xlsx"}:
        return suffix
    with Path(path).open("rb") as handle:
        head = handle.read(16).lstrip()
    if head.startswith(b"PK"):
        return "xlsx"
    if head.startswith(b"<"):
        return "xml"
    return "csv"


def parse_journal_file(
    path: str | Path,
    *,
    source_system: str,
    accounting_date: date,
    period: str,
    currency: str = "AMD",
    input_format: str = "auto",
) -> ImportBatch:
    fmt = detect_journal_format(path, input_format)
    if fmt == "csv":
        return parse_journal_csv(path, source_system=source_system, accounting_date=accounting_date, period=period, currency=currency)
    if fmt == "xml":
        return parse_journal_xml(path, source_system=source_system, accounting_date=accounting_date, period=period, currency=currency)
    if fmt == "xlsx":
        return parse_journal_xlsx(path, source_system=source_system, accounting_date=accounting_date, period=period, currency=currency)
    raise AssertionError(f"unreachable format: {fmt}")
