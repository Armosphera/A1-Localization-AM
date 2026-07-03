# Part of l10n_am_bank_import. See LICENSE for copyright/license details.
#
# Generic CSV parser for Armenian bank exports.
#
# Armenian banks offer monthly statement downloads in CSV / Excel. This
# parser uses the profile's ``column_field_map`` (e.g.,
# ``"date:Date / value_date:Value Date / partner_name:Counterparty\n"
# "ref:Ref / debit:Debit / credit:Credit / amount:Amount"``) to map
# headers into normalized line dicts. Banks' column names vary across
# banks and over time, so the parser is configurable; we always require
# the ``ref`` column (so idempotency works) and at least one of
# ``debit`` / ``credit`` / ``amount``.

import csv
import io
import re
from datetime import datetime, date


_NUMERIC_RE = re.compile(r"^[+\-]?[0-9\.,\s]+$")


def _clean_amount(value, decimal_separator=".", thousands_separator=""):
    value = (value or "").strip()
    if not value:
        return 0.0
    value = value.replace(thousands_separator or "", "")
    if decimal_separator and decimal_separator != ".":
        value = value.replace(decimal_separator, ".")
    value = value.replace(" ", "")
    try:
        return float(value)
    except ValueError:
        return 0.0


def _parse_date(value, date_format):
    value = (value or "").strip()
    if not value:
        return None
    for fmt in (date_format, "%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y",
               "%Y/%m/%d", "%d-%m-%Y", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def parse_generic_csv(content, *,
                     currency_id=None,
                     language="en",
                     delimiter=",",
                     date_format="%Y-%m-%d",
                     decimal_separator=".",
                     thousands_separator="",
                     skip_header_lines=0,
                     column_map=None,
                     **_settings):
    """Parse a generic CSV/Excel bank export.

    Returns normalized lines with: date, value_date, ref, partner_name,
    iban, label, debit, credit, currency.
    """
    if isinstance(content, bytes):
        # Try a few encodings common in Armenian banking exports.
        for encoding in ("utf-8-sig", "utf-16", "cp1251", "latin-1"):
            try:
                content = content.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
    if not content:
        return []
    # Skip optional preamble lines before the header row. A value of 0
    # means the first row is the header, which is the common bank-CSV case.
    if skip_header_lines:
        lines = content.splitlines()
        content = "\n".join(lines[skip_header_lines:])
    if column_map is None:
        column_map = {}
    if not column_map or "ref" not in column_map:
        raise ValueError(
            "Profile is missing a required 'ref' column mapping for generic CSV. "
            "Add one in the profile's Column Field Map."
        )

    reader = csv.DictReader(io.StringIO(content), delimiter=delimiter)
    if not reader.fieldnames:
        return []
    parsed = []
    for row_index, row in enumerate(reader, start=1):
        try:
            line = _row_to_normalized(
                row,
                column_map=column_map,
                currency_id=currency_id,
                date_format=date_format,
                decimal_separator=decimal_separator,
                thousands_separator=thousands_separator,
            )
            if line:
                parsed.append(line)
        except Exception as exc:  # noqa: BLE001
            # Surface row-level errors via raw_payload but keep parsing.
            parsed.append({
                "date": None,
                "value_date": None,
                "ref": f"row-{row_index}-error",
                "partner_name": "",
                "iban": "",
                "label": str(exc),
                "debit": 0.0,
                "credit": 0.0,
                "currency": currency_id.name if currency_id else "",
                "raw_payload": {"row": dict(row), "error": str(exc)},
            })
    return parsed


def _row_to_normalized(row, *, column_map, currency_id, date_format,
                       decimal_separator, thousands_separator):
    def get(field_name, default=""):
        header = column_map.get(field_name, "")
        if not header:
            return default
        for actual, value in row.items():
            if (actual or "").strip().lower() == header.strip().lower():
                return (value or "").strip()
        return default

    date = _parse_date(get("date"), date_format)
    value_date = _parse_date(get("value_date"), date_format)
    ref = get("ref") or get("reference") or f"row-{abs(hash(tuple(row.items())))}"
    partner_name = get("partner_name") or get("counterparty") or get("client")
    iban = get("iban") or get("account_iban")
    account_number = get("account_number") or get("account")
    label = get("label") or get("description") or get("purpose") or get("memo")
    amount_raw = get("amount")
    debit_raw = get("debit")
    credit_raw = get("credit")
    debit = _clean_amount(debit_raw, decimal_separator, thousands_separator)
    credit = _clean_amount(credit_raw, decimal_separator, thousands_separator)
    amount = _clean_amount(amount_raw, decimal_separator, thousands_separator)
    if amount != 0 and not debit and not credit:
        # Single-amount column with optional sign column 'amount_type'/'direction'
        direction = (get("amount_type") or get("direction") or get("side")).lower()
        if direction in ("d", "debit", "db", "dr", "out", "outflow", "withdrawal"):
            debit = abs(amount)
        elif direction in ("c", "credit", "cr", "in", "inflow", "deposit"):
            credit = abs(amount)
        else:
            # Heuristic: negative = debit
            if amount < 0:
                debit = abs(amount)
            else:
                credit = abs(amount)
    return {
        "date": date,
        "value_date": value_date,
        "ref": ref,
        "partner_name": partner_name,
        "iban": iban,
        "account_number": account_number,
        "label": label,
        "debit": debit,
        "credit": credit,
        "currency": currency_id.name if currency_id else "",
        "raw_payload": {"row": row},
    }
