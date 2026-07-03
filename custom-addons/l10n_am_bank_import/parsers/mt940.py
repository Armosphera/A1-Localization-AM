# Part of l10n_am_bank_import. See LICENSE for copyright/license details.
#
# SWIFT MT940 / STA text-format bank statement parser.
#
# MT940 records are arranged as colon-delimited tags:
#
#   :01:STATEMENT_HEADER
#   :20:STATEMENT_REFERENCE
#   :25:ACCOUNT_ID
#   :28C:STATEMENT_NUMBER
#   :60F:OPENING_BALANCE
#   :61:STATEMENT_LINE  (mandatory)
#   :86:NARRATIVE
#   :62F:CLOSING_BALANCE
#
# The :61: tag carries the transaction: YYMMDD[MMDD]D(C/D/Rc/Rd)[N|F][amount]…
# We don't try to fully parse every variant, just enough to extract
# amount, date, ref, and label.

import re
from datetime import datetime, date


_61_TAG_RE = re.compile(r"^:61:")


def _parse_61_line(line, currency_hint, day_format_year_first=False):
    """Parse the body of a :61: tag.

    Sample: '2401150115D100,00NTRFREF542//545 INVOICE 42'
    """
    body = line
    if body.startswith(":61:"):
        body = body[4:]
    if day_format_year_first and len(body) >= 6:
        year = int(body[0:2])
        if year < 70:
            year += 2000
        else:
            year += 1900
        try:
            month = int(body[2:4])
            day = int(body[4:6])
            entry_date = date(year, month, day)
            body = body[6:]
        except ValueError:
            return None
    else:
        # YYMMDD (6 chars)
        try:
            yy = int(body[0:2])
            mm = int(body[2:4])
            dd = int(body[4:6])
            year = 2000 + yy if yy < 70 else 1900 + yy
            entry_date = date(year, mm, dd)
            body = body[6:]
        except (ValueError, IndexError):
            return None
    # Optional MMDD (entry date offset). Strip if present.
    if len(body) >= 4 and body[0:2].isdigit() and body[2:4].isdigit():
        # MMDD may be the entry date (different from booking); only strip
        # if next char is not alphanumeric (avoids eating amount digits).
        if len(body) > 4 and body[4] in ("D", "C", "R"):
            body = body[4:]
    # Debit/Credit marker
    if not body:
        return None
    if body[0] not in ("D", "C", "R"):
        # Skip optional leading whitespace
        if body.lstrip() and body.lstrip()[0] in ("D", "C", "R"):
            body = body.lstrip()
        else:
            return None
    marker = body[0]
    body = body[1:]
    # Optional funds code (R followed by 1, 3rd position 1, etc.)
    if body and body[0] in ("R", "E", "F"):
        # Actually MT940 uses DR/CR/RC/RD for reversal markers. We accept
        # RCD/RDC and treat them as R.
        if body[1:3] in ("CD", "DC"):
            body = body[3:]
        else:
            body = body[1:]
    # Optional non-transaction indicator (N/F) and bank reference prefix
    if body and body[0] in ("N", "F"):
        body = body[1:]
    # Amount: comma-separated decimal (e.g., "100,00"). Optional currency.
    amount_str = ""
    for ch in body:
        if ch.isdigit() or ch in (",", "."):
            amount_str += ch
        elif ch in ("N", "F"):
            # Transaction-type identifier — amount is over
            break
        elif ch == " ":
            break
        else:
            break
    if not amount_str:
        return None
    amount_str = amount_str.replace(",", ".")
    try:
        amount_val = float(amount_str)
    except ValueError:
        return None
    debit = 0.0
    credit = 0.0
    if marker in ("D", "R") and marker != "C":
        debit = abs(amount_val)
    elif marker == "C":
        credit = abs(amount_val)
    elif marker in ("R", "RC", "RD"):
        # Reversal — apply opposite sign of underlying
        # Assume the underlying was indicated by the marker preceding 'R';
        # for simplicity treat as the negative of the prior figure.
        credit = abs(amount_val)
    # Reference / narrative (rest of the line)
    narrative = body[len(amount_str) + 1:] if body[len(amount_str):len(amount_str)+1] in ("N", "F") else body[len(amount_str):]
    return {
        "date": entry_date,
        "ref": narrative.strip(),
        "label": narrative.strip(),
        "debit": debit,
        "credit": credit,
        "currency": currency_hint,
        "raw_payload": {"mt940_body": line},
    }


def parse_mt940(content, *, currency_id=None, **_settings):
    """Parse a single-account MT940 / STA statement.

    Returns a list of normalized lines. The first account block only —
    most Armenian bank exports are one-account-per-file.
    """
    if isinstance(content, bytes):
        content = content.decode("utf-8", errors="replace")
    lines = content.splitlines()
    currency_hint = currency_id.name if currency_id else ""
    iban = ""
    parsed = []
    pending = None  # for :86: continuation lines
    expect_continuation = False
    for line in lines:
        line = line.rstrip("\r")
        if line.startswith(":25:"):
            iban = line[4:].strip()
            pending = None
            expect_continuation = False
            continue
        if line.startswith(":60F:") or line.startswith(":60M:"):
            pending = None
            expect_continuation = False
            continue
        if _61_TAG_RE.match(line):
            entry = _parse_61_line(line, currency_hint)
            if entry:
                entry["iban"] = iban
                entry["partner_name"] = ""
                parsed.append(entry)
                pending = entry
                expect_continuation = True
            else:
                pending = None
                expect_continuation = False
            continue
        if line.startswith(":86:") and expect_continuation and pending:
            narrative = line[4:].strip()
            # Split narrative into ref/label heuristically.
            if ">" in narrative:
                ref_part, _, label_part = narrative.partition(">")
                pending["ref"] = ref_part.lstrip("?") + ">" + label_part.split()[0] if label_part else ref_part
                pending["label"] = narrative
            else:
                # Preserve prior narrative for continuation lines
                pending["label"] = (
                    (pending.get("label") or "") + " " + narrative
                ).strip()
            # Try to extract a counterparty name heuristically.
            if not pending.get("partner_name"):
                pending["partner_name"] = _best_counterparty(narrative)
        elif expect_continuation and pending and line.startswith("-"):
            # Tag terminator
            pending = None
            expect_continuation = False
        elif expect_continuation and pending and line.startswith(":"):
            # New tag — close out
            pending = None
            expect_continuation = False
    return parsed


def _best_counterparty(narrative):
    """Best-effort: return the first plausible 'Acme LLC' style token."""
    if not narrative:
        return ""
    # Skip "20-digit SWIFT reference" segments and assume the longest
    # segment >= 4 uppercase chars / mixed is a company name.
    candidates = [
        seg for seg in narrative.split("/")
        if 4 <= len(seg) <= 80 and not seg.isdigit()
    ]
    return candidates[0].strip() if candidates else ""
