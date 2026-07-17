from __future__ import annotations

import calendar
import hashlib
import io
import re
import unicodedata
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from openpyxl import load_workbook


MAX_WORKBOOK_BYTES = 20 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 200 * 1024 * 1024
MAX_ZIP_ENTRIES = 2_000
MAX_ROWS = 100_000
MAX_EVENTS = 100_000


HEADER_ALIASES = {
    "sequence": {"n", "no", "number", "համար"},
    "source_date": {"ամսաթ", "ամսաթիվ", "date", "дата"},
    "organization": {
        "կազմակերպություն",
        "մատակարար",
        "organization",
        "supplier",
        "counterparty",
        "организация",
        "поставщик",
    },
    "purpose": {"նպատակ", "purpose", "назначение"},
    "note": {"նշում", "note", "comment", "примечание"},
    "currency": {"արժույթ", "currency", "валюта"},
    "fx_rate": {"կուրս", "փոխարժեք", "rate", "fxrate", "курс"},
    "debt": {"պարտք", "debt", "obligation", "долг"},
    "paid": {"վճարում", "paid", "payment", "оплата"},
    "remaining": {"մնացորդ", "remaining", "balance", "остаток"},
    "payable": {"վճարմանենթակա", "payable", "amountdue", "к оплате"},
    "due_date": {"մարմանամսաթիվ", "վճարմանամսաթիվ", "duedate", "срокплатежа"},
    "lender": {"վարկատու", "lender", "кредитор"},
    "borrower": {"վարկառու", "borrower", "заемщик"},
    "operation_code": {"գործըկոդ", "գործառնությանկոդ", "operationcode", "кодоперации"},
    "contract": {"պայմանագիր", "contract", "договор"},
    "interest_rate": {"%", "տոկոս", "interestrate", "ставка"},
    "issue_date": {"տրմանամսաթիվ", "issuedate", "датавыдачи"},
    "maturity_date": {"մարմանամսաթիվ", "maturitydate", "датапогашения"},
    "principal": {"պայմանագրիգումարը", "principal", "contractamount", "суммадоговора"},
}

MONTHS = {
    "հունվար": 1,
    "փետրվար": 2,
    "մարտ": 3,
    "ապրիլ": 4,
    "մայիս": 5,
    "հունիս": 6,
    "հուլիս": 7,
    "օգոստոս": 8,
    "սեպտեմբեր": 9,
    "հոկտեմբեր": 10,
    "նոյեմբեր": 11,
    "դեկտեմբեր": 12,
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
    "январь": 1,
    "февраль": 2,
    "март": 3,
    "апрель": 4,
    "май": 5,
    "июнь": 6,
    "июль": 7,
    "август": 8,
    "сентябрь": 9,
    "октябрь": 10,
    "ноябрь": 11,
    "декабрь": 12,
}


@dataclass(frozen=True)
class ParseIssue:
    code: str
    severity: str
    sheet: str
    row: int
    field: str
    message: str


@dataclass(frozen=True)
class CashflowEvent:
    source_kind: str
    source_identity: str
    source_version: str
    source_sheet: str
    source_row: int
    event_date: date
    direction: str
    amount_currency: Decimal
    currency: str
    fx_rate: Decimal
    amount_company_currency: Decimal
    counterparty: str
    purpose: str = ""
    document_reference: str = ""
    facility_identity: str = ""
    bucket_precision: str = "exact"


@dataclass(frozen=True)
class Facility:
    source_identity: str
    source_version: str
    source_sheet: str
    source_row: int
    lender: str
    borrower: str
    operation_code: str
    contract_reference: str
    interest_rate: Decimal
    currency: str
    issue_date: date | None
    maturity_date: date | None
    original_principal: Decimal | None


@dataclass
class ParseResult:
    workbook_sha256: str
    events: list[CashflowEvent] = field(default_factory=list)
    facilities: list[Facility] = field(default_factory=list)
    issues: list[ParseIssue] = field(default_factory=list)

    @property
    def has_blocking_issues(self):
        return any(issue.severity == "blocking" for issue in self.issues)


def _normalized(value) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).strip().casefold()
    return "".join(character for character in text if character.isalnum() or character == "%")


def _safe_text(value, *, limit=500) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).strip()
    return text[:limit]


def _validate_container(content: bytes):
    if not isinstance(content, bytes) or not 1_024 <= len(content) <= MAX_WORKBOOK_BYTES:
        raise ValueError("workbook_size_invalid")
    if not content.startswith(b"PK\x03\x04"):
        raise ValueError("workbook_container_invalid")
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            entries = archive.infolist()
            if not entries or len(entries) > MAX_ZIP_ENTRIES:
                raise ValueError("workbook_entry_count_invalid")
            total_size = 0
            for entry in entries:
                name = entry.filename.replace("\\", "/")
                if name.startswith("/") or "../" in name or name.endswith("vbaProject.bin"):
                    raise ValueError("workbook_entry_invalid")
                total_size += entry.file_size
                if total_size > MAX_UNCOMPRESSED_BYTES:
                    raise ValueError("workbook_uncompressed_size_invalid")
                if entry.compress_size and entry.file_size / entry.compress_size > 200:
                    raise ValueError("workbook_compression_ratio_invalid")
    except zipfile.BadZipFile as exc:
        raise ValueError("workbook_container_invalid") from exc


def _find_sheet(workbook, requested: str | None, aliases: tuple[str, ...]):
    if requested:
        if requested not in workbook.sheetnames:
            raise ValueError("workbook_sheet_missing")
        return workbook[requested]
    normalized = {_normalized(name): name for name in workbook.sheetnames}
    for alias in aliases:
        if _normalized(alias) in normalized:
            return workbook[normalized[_normalized(alias)]]
    return None


def _header_map(sheet, fields, *, first_rows=20):
    best = None
    for row in range(1, min(first_rows, sheet.max_row) + 1):
        mapping = {}
        for column in range(1, min(sheet.max_column, 256) + 1):
            normalized = _normalized(sheet.cell(row=row, column=column).value)
            if not normalized:
                continue
            for field_name in fields:
                if normalized in {_normalized(item) for item in HEADER_ALIASES[field_name]}:
                    mapping.setdefault(field_name, column)
        if best is None or len(mapping) > len(best[1]):
            best = (row, mapping)
    return best or (0, {})


def _date_value(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        text = value.strip()
        for pattern in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y"):
            try:
                return datetime.strptime(text, pattern).date()
            except ValueError:
                pass
    return None


def _decimal_value(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float, Decimal)):
        return Decimal(str(value))
    if isinstance(value, str):
        text = value.strip().replace("\u00a0", "").replace(" ", "")
        if not text or text.startswith("="):
            return None
        if text.count(",") == 1 and "." not in text:
            text = text.replace(",", ".")
        else:
            text = text.replace(",", "")
        try:
            return Decimal(text)
        except InvalidOperation:
            return None
    return None


def _cell_value(formula_sheet, value_sheet, row, column, issues, field_name):
    formula_value = formula_sheet.cell(row=row, column=column).value
    value = value_sheet.cell(row=row, column=column).value
    if isinstance(formula_value, str) and formula_value.startswith("="):
        if "[" in formula_value or "]" in formula_value:
            issues.append(
                ParseIssue(
                    "external_formula_reference",
                    "blocking",
                    formula_sheet.title,
                    row,
                    field_name,
                    "An external workbook formula must be replaced by approved evaluated source data.",
                )
            )
            return None
        if value is None:
            issues.append(
                ParseIssue(
                    "formula_value_missing",
                    "blocking",
                    formula_sheet.title,
                    row,
                    field_name,
                    "A formula has no cached evaluated value and cannot be imported deterministically.",
                )
            )
            return None
    return value if formula_value is not None else value


def _identity(prefix, values):
    payload = "\x1f".join(_safe_text(value).casefold() for value in values).encode("utf-8")
    return f"{prefix}:{hashlib.sha256(payload).hexdigest()}"


def _month_header(value):
    if isinstance(value, datetime):
        return value.year, value.month
    if isinstance(value, date):
        return value.year, value.month
    text = unicodedata.normalize("NFKC", str(value or "")).strip().casefold()
    year_match = re.search(r"(20\d{2})", text)
    for name, month in MONTHS.items():
        if name in text:
            return (int(year_match.group(1)) if year_match else None), month
    return None


def _weekly_header(value, year):
    text = unicodedata.normalize("NFKC", str(value or "")).strip()
    match = re.fullmatch(r"\s*(\d{1,2})\s*-\s*(\d{1,2})[.]([01]?\d)(?:[.](20\d{2}))?\s*", text)
    if not match:
        return None
    day = int(match.group(2))
    month = int(match.group(3))
    resolved_year = int(match.group(4) or year)
    try:
        return date(resolved_year, month, day)
    except ValueError:
        return None


def _allocation_columns(formula_sheet, value_sheet, header_row, base_year):
    groups = {"day": [], "week": [], "month": []}
    for column in range(1, min(formula_sheet.max_column, 256) + 1):
        day_value = value_sheet.cell(row=header_row, column=column).value
        day = _date_value(day_value)
        if day:
            groups["day"].append((column, day))
            continue
        week = _weekly_header(formula_sheet.cell(row=max(1, header_row - 1), column=column).value, base_year)
        if week:
            groups["week"].append((column, week))
            continue
        month_value = formula_sheet.cell(row=header_row, column=column).value
        parsed_month = _month_header(month_value)
        if parsed_month:
            year, month = parsed_month
            year = year or base_year
            groups["month"].append((column, date(year, month, calendar.monthrange(year, month)[1])))
    return groups


def _parse_creditors(formula_sheet, value_sheet, result):
    fields = (
        "sequence",
        "source_date",
        "organization",
        "purpose",
        "note",
        "currency",
        "fx_rate",
        "debt",
        "paid",
        "remaining",
        "payable",
        "due_date",
    )
    header_row, mapping = _header_map(formula_sheet, fields)
    if not header_row or "organization" not in mapping or "currency" not in mapping:
        result.issues.append(
            ParseIssue(
                "creditor_headers_missing",
                "blocking",
                formula_sheet.title,
                header_row,
                "headers",
                "The creditor sheet does not contain the required header contract.",
            )
        )
        return
    date_headers = [
        _date_value(value_sheet.cell(row=header_row, column=column).value)
        for column in range(1, min(formula_sheet.max_column, 256) + 1)
    ]
    base_year = next((item.year for item in date_headers if item), date.today().year)
    allocation_groups = _allocation_columns(formula_sheet, value_sheet, header_row, base_year)
    fixed_columns = set(mapping.values())
    for group_name in allocation_groups:
        allocation_groups[group_name] = [
            item for item in allocation_groups[group_name] if item[0] not in fixed_columns
        ]
    for row in range(header_row + 1, min(formula_sheet.max_row, MAX_ROWS) + 1):
        organization = _safe_text(value_sheet.cell(row=row, column=mapping["organization"]).value)
        if not organization:
            continue
        row_issues = result.issues
        debt = _decimal_value(
            _cell_value(formula_sheet, value_sheet, row, mapping.get("debt", 0), row_issues, "debt")
        ) if mapping.get("debt") else None
        paid = _decimal_value(
            _cell_value(formula_sheet, value_sheet, row, mapping.get("paid", 0), row_issues, "paid")
        ) if mapping.get("paid") else None
        payable = None
        for candidate in ("payable", "remaining"):
            if mapping.get(candidate):
                payable = _decimal_value(
                    _cell_value(formula_sheet, value_sheet, row, mapping[candidate], row_issues, candidate)
                )
                if payable is not None:
                    break
        if payable is None and debt is not None:
            payable = debt - (paid or Decimal("0"))
        if payable is None or payable <= 0:
            continue
        currency = _safe_text(value_sheet.cell(row=row, column=mapping["currency"]).value, limit=8).upper()
        if not re.fullmatch(r"[A-Z]{3}", currency):
            result.issues.append(
                ParseIssue(
                    "currency_invalid",
                    "blocking",
                    formula_sheet.title,
                    row,
                    "currency",
                    "A three-letter currency code is required.",
                )
            )
            continue
        fx_rate = Decimal("1")
        if currency != "AMD":
            fx_rate = _decimal_value(
                _cell_value(formula_sheet, value_sheet, row, mapping.get("fx_rate", 0), row_issues, "fx_rate")
            ) if mapping.get("fx_rate") else None
            if fx_rate is None or fx_rate <= 0:
                result.issues.append(
                    ParseIssue(
                        "fx_rate_missing",
                        "blocking",
                        formula_sheet.title,
                        row,
                        "fx_rate",
                        "A positive approved FX rate is required for a non-AMD payable.",
                    )
                )
                continue
        source_date = _date_value(value_sheet.cell(row=row, column=mapping.get("source_date", 0)).value) if mapping.get("source_date") else None
        due_date = _date_value(value_sheet.cell(row=row, column=mapping.get("due_date", 0)).value) if mapping.get("due_date") else None
        purpose = _safe_text(value_sheet.cell(row=row, column=mapping.get("purpose", 0)).value) if mapping.get("purpose") else ""
        note = _safe_text(value_sheet.cell(row=row, column=mapping.get("note", 0)).value) if mapping.get("note") else ""
        sequence = _safe_text(value_sheet.cell(row=row, column=mapping.get("sequence", 0)).value) if mapping.get("sequence") else ""
        source_identity = _identity(
            "creditor",
            [organization, sequence, source_date, due_date, purpose, note],
        )
        allocations = []
        precision = "due_date"
        for group_name in ("day", "week", "month"):
            candidates = []
            for column, event_date in allocation_groups[group_name]:
                amount = _decimal_value(
                    _cell_value(formula_sheet, value_sheet, row, column, row_issues, f"allocation_{group_name}")
                )
                if amount is not None and amount != 0:
                    candidates.append((event_date, amount))
            if candidates:
                allocations = candidates
                precision = group_name
                break
        if not allocations:
            if not due_date:
                result.issues.append(
                    ParseIssue(
                        "payable_date_missing",
                        "blocking",
                        formula_sheet.title,
                        row,
                        "due_date",
                        "A payable requires a due date or an explicit allocation date.",
                    )
                )
                continue
            allocations = [(due_date, payable)]
        allocated_total = sum((amount for _event_date, amount in allocations), Decimal("0"))
        if abs(allocated_total - payable) > Decimal("0.01"):
            result.issues.append(
                ParseIssue(
                    "payable_allocation_mismatch",
                    "blocking",
                    formula_sheet.title,
                    row,
                    "allocation",
                    "The scheduled allocations do not reconcile to the payable amount.",
                )
            )
            continue
        for index, (event_date, amount) in enumerate(allocations, start=1):
            event_identity = _identity("creditor_event", [source_identity, event_date, index])
            result.events.append(
                CashflowEvent(
                    source_kind="creditor_schedule",
                    source_identity=event_identity,
                    source_version=result.workbook_sha256,
                    source_sheet=formula_sheet.title,
                    source_row=row,
                    event_date=event_date,
                    direction="outflow",
                    amount_currency=amount,
                    currency=currency,
                    fx_rate=fx_rate,
                    amount_company_currency=amount * fx_rate,
                    counterparty=organization,
                    purpose=purpose,
                    document_reference=note,
                    bucket_precision=precision,
                )
            )
            if len(result.events) > MAX_EVENTS:
                raise ValueError("workbook_event_count_invalid")


def _parse_loans(formula_sheet, value_sheet, result):
    fields = (
        "lender",
        "borrower",
        "operation_code",
        "contract",
        "interest_rate",
        "currency",
        "issue_date",
        "maturity_date",
        "principal",
    )
    header_row, mapping = _header_map(formula_sheet, fields)
    required = {"lender", "borrower", "contract", "currency"}
    if not header_row or not required.issubset(mapping):
        result.issues.append(
            ParseIssue(
                "loan_headers_missing",
                "blocking",
                formula_sheet.title,
                header_row,
                "headers",
                "The loan sheet does not contain the required header contract.",
            )
        )
        return
    amount_columns = []
    for column in range(1, min(formula_sheet.max_column, 256) + 1):
        header = formula_sheet.cell(row=header_row, column=column).value
        parsed_month = _month_header(header)
        if parsed_month and parsed_month[0]:
            amount_columns.append(("month", column, parsed_month[0], parsed_month[1]))
        elif isinstance(header, int) and 2000 <= header <= 2100:
            amount_columns.append(("year", column, header, 12))
        elif isinstance(header, str) and re.fullmatch(r"20\d{2}", header.strip()):
            amount_columns.append(("year", column, int(header.strip()), 12))
    for row in range(header_row + 1, min(formula_sheet.max_row, MAX_ROWS) + 1):
        lender = _safe_text(value_sheet.cell(row=row, column=mapping["lender"]).value)
        borrower = _safe_text(value_sheet.cell(row=row, column=mapping["borrower"]).value)
        contract = _safe_text(value_sheet.cell(row=row, column=mapping["contract"]).value)
        if not lender and not borrower and not contract:
            continue
        if not lender or not borrower or not contract:
            result.issues.append(
                ParseIssue(
                    "loan_identity_incomplete",
                    "blocking",
                    formula_sheet.title,
                    row,
                    "facility",
                    "Lender, borrower, and contract are required for a loan facility.",
                )
            )
            continue
        operation_code = _safe_text(value_sheet.cell(row=row, column=mapping.get("operation_code", 0)).value) if mapping.get("operation_code") else ""
        currency = _safe_text(value_sheet.cell(row=row, column=mapping["currency"]).value, limit=8).upper()
        if not re.fullmatch(r"[A-Z]{3}", currency):
            result.issues.append(
                ParseIssue(
                    "currency_invalid",
                    "blocking",
                    formula_sheet.title,
                    row,
                    "currency",
                    "A three-letter currency code is required.",
                )
            )
            continue
        interest_rate = _decimal_value(value_sheet.cell(row=row, column=mapping.get("interest_rate", 0)).value) if mapping.get("interest_rate") else Decimal("0")
        principal = _decimal_value(
            _cell_value(formula_sheet, value_sheet, row, mapping.get("principal", 0), result.issues, "principal")
        ) if mapping.get("principal") else None
        issue_date = _date_value(value_sheet.cell(row=row, column=mapping.get("issue_date", 0)).value) if mapping.get("issue_date") else None
        maturity_date = _date_value(value_sheet.cell(row=row, column=mapping.get("maturity_date", 0)).value) if mapping.get("maturity_date") else None
        facility_identity = _identity("facility", [lender, borrower, operation_code, contract])
        result.facilities.append(
            Facility(
                source_identity=facility_identity,
                source_version=result.workbook_sha256,
                source_sheet=formula_sheet.title,
                source_row=row,
                lender=lender,
                borrower=borrower,
                operation_code=operation_code,
                contract_reference=contract,
                interest_rate=interest_rate or Decimal("0"),
                currency=currency,
                issue_date=issue_date,
                maturity_date=maturity_date,
                original_principal=principal,
            )
        )
        detailed_years = set()
        event_count = 0
        for precision, column, year, month in amount_columns:
            if precision == "year" and year in detailed_years:
                continue
            amount = _decimal_value(
                _cell_value(formula_sheet, value_sheet, row, column, result.issues, f"loan_{precision}_amount")
            )
            if amount is None or amount <= 0:
                continue
            if precision == "month":
                event_date = _date_value(value_sheet.cell(row=row, column=max(1, column - 1)).value)
                event_date = event_date or date(year, month, calendar.monthrange(year, month)[1])
                detailed_years.add(year)
            else:
                event_date = _date_value(formula_sheet.cell(row=header_row, column=min(column + 2, formula_sheet.max_column)).value)
                event_date = event_date or date(year, 12, 31)
            if currency != "AMD":
                result.issues.append(
                    ParseIssue(
                        "loan_fx_rate_missing",
                        "blocking",
                        formula_sheet.title,
                        row,
                        f"loan_{precision}_amount",
                        "A non-AMD loan installment requires an approved dated FX rate.",
                    )
                )
                continue
            event_count += 1
            result.events.append(
                CashflowEvent(
                    source_kind="loan_installment",
                    source_identity=_identity("loan_event", [facility_identity, event_date, event_count]),
                    source_version=result.workbook_sha256,
                    source_sheet=formula_sheet.title,
                    source_row=row,
                    event_date=event_date,
                    direction="outflow",
                    amount_currency=amount,
                    currency=currency,
                    fx_rate=Decimal("1"),
                    amount_company_currency=amount,
                    counterparty=lender,
                    purpose="Loan or lease installment",
                    document_reference=contract,
                    facility_identity=facility_identity,
                    bucket_precision=precision,
                )
            )
            if len(result.events) > MAX_EVENTS:
                raise ValueError("workbook_event_count_invalid")
        if not event_count:
            result.issues.append(
                ParseIssue(
                    "loan_schedule_empty",
                    "warning",
                    formula_sheet.title,
                    row,
                    "installments",
                    "The facility has no deterministic positive installment in the selected horizon.",
                )
            )


def parse_cashflow_workbook(
    content: bytes,
    *,
    profile: str = "both",
    creditor_sheet: str | None = None,
    loan_sheet: str | None = None,
):
    if profile not in {"creditor", "loan", "both"}:
        raise ValueError("workbook_profile_invalid")
    _validate_container(content)
    workbook_sha256 = hashlib.sha256(content).hexdigest()
    formula_book = load_workbook(io.BytesIO(content), read_only=False, data_only=False)
    value_book = load_workbook(io.BytesIO(content), read_only=False, data_only=True)
    result = ParseResult(workbook_sha256=workbook_sha256)
    if profile in {"creditor", "both"}:
        formula_sheet = _find_sheet(formula_book, creditor_sheet, ("Kreditor", "Creditors", "Կրեդիտոր"))
        if formula_sheet is None:
            result.issues.append(
                ParseIssue(
                    "creditor_sheet_missing",
                    "blocking",
                    creditor_sheet or "",
                    0,
                    "sheet",
                    "The creditor schedule sheet is missing.",
                )
            )
        else:
            _parse_creditors(formula_sheet, value_book[formula_sheet.title], result)
    if profile in {"loan", "both"}:
        formula_sheet = _find_sheet(formula_book, loan_sheet, ("Varker 2026", "Loans", "Վարկեր"))
        if formula_sheet is None:
            result.issues.append(
                ParseIssue(
                    "loan_sheet_missing",
                    "blocking",
                    loan_sheet or "",
                    0,
                    "sheet",
                    "The loan schedule sheet is missing.",
                )
            )
        else:
            _parse_loans(formula_sheet, value_book[formula_sheet.title], result)
    return result
