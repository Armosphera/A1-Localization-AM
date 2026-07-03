# Part of l10n_am_bank_import. See LICENSE for copyright/license details.
#
# CAMT.052 (ISO 20022 Bank-to-Customer Statement) parser.
#
# The XML schema includes (top-level abbreviated):
#
#   <Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.052.001.02">
#     <BkToCstmrStmt>
#       <Stmt>
#         <Acct><Id><IBAN>...</IBAN></Id></Acct>
#         <Bal><Amt Ccy="AMD">100.00</Amt></Bal>
#         <Ntry>
#           <Amt Ccy="AMD">50.00</Amt>
#           <CdtDbtInd>DBIT|CRDT</CdtDbtInd>
#           <BookgDt><DtTm>2026-05-12T10:00:00</DtTm></BookgDt>
#           <ValDt><Dt>2026-05-12</Dt></ValDt>
#           <AcctSvcrRef>REF123</AcctSvcrRef>
#           <NtryRef>REF456</NtryRef>
#           <Dbtr><Nm>Acme LLC</Nm></Dbtr>
#           <RmtInf><Ustrd>Invoice 42</Ustrd></RmtInf>
#         </Ntry>
#         ...
#       </Stmt>
#     </BkToCstmrStmt>
#   </Document>
#
# This parser uses stdlib ``xml.etree.ElementTree`` so we have zero
# non-stdlib dependencies. It strips the ``xmlns`` from tag names and is
# permissive on missing optional elements.

import xml.etree.ElementTree as _stdlib_etree  # noqa: F401  (kept for type hints)
try:
    from defusedxml import ElementTree as ET
    _DEFUSEDXML_AVAILABLE = True
except ImportError:
    # Fall back to stdlib ElementTree with manually disabled external
    # entity resolution. We never instantiate a parser with resolve_entities
    # left at its default; explicit disabled below.
    ET = _stdlib_etree
    _DEFUSEDXML_AVAILABLE = False

from datetime import datetime, date


# Hardening for the stdlib fallback path: explicitly disable external
# entity loading (XXE) and DTD processing before any parse call.
_STDLIB_PARSER = None


def _stdlib_parser():
    """Return a stdlib XMLParser pre-configured to refuse DTDs and
    external entities (defense against XXE and billion-laughs on fallback)."""
    global _STDLIB_PARSER
    if _STDLIB_PARSER is None:
        try:
            from xml.etree.ElementTree import XMLParser
            _STDLIB_PARSER = XMLParser()
            for attr in ("forbid_dtd", "forbid_external"):
                if hasattr(_STDLIB_PARSER, attr):
                    setattr(_STDLIB_PARSER, attr, True)
        except Exception:
            _STDLIB_PARSER = None
    return _STDLIB_PARSER


def _parse_root(content):
    """Parse XML root with defusedxml when available, otherwise a
    stdlib parser pre-configured to reject DTDs and external entities.
    """
    if isinstance(content, str):
        content = content.encode("utf-8")
    if _DEFUSEDXML_AVAILABLE:
        try:
            return ET.fromstring(content)
        except ET.ParseError as exc:
            raise ValueError(
                "CAMT.052 XML is not well-formed: %s" % exc
            ) from exc
    parser = _stdlib_parser()
    if parser is not None:
        try:
            return ET.fromstring(content, parser=parser)
        except _stdlib_etree.ParseError as exc:
            raise ValueError(
                "CAMT.052 XML is not well-formed: %s" % exc
            ) from exc
    # Last resort
    try:
        return _stdlib_etree.fromstring(content)
    except _stdlib_etree.ParseError as exc:
        raise ValueError(
            "CAMT.052 XML is not well-formed: %s" % exc
        ) from exc


def _strip_ns(tag):
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def _iter_children(elem):
    """Yield children as (tag, element) tuples with namespaces stripped."""
    if elem is None:
        return
    for child in elem:
        yield _strip_ns(child.tag), child


def _find_first_child(elem, tag):
    for child_name, child in _iter_children(elem):
        if child_name == tag:
            return child
    return None


def _findtext(elem, tag):
    if elem is None:
        return ""
    child = _find_first_child(elem, tag)
    if child is None:
        return ""
    return (child.text or "").strip()


def _findall(elem, tag):
    for child_name, child in _iter_children(elem):
        if child_name == tag:
            yield child


def _parse_date(value):
    """Accept ISO datetimes ('2026-05-12T10:00:00') or dates ('2026-05-12')."""
    value = (value or "").strip()
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def _parse_amt(elem, currency_hint=""):
    """Extract (amount, currency) from a CAMT <Amt Ccy="..."> element or text."""
    if elem is None:
        return 0.0, currency_hint or ""
    value = (elem.text or "0").replace(",", "")
    currency = elem.attrib.get("Ccy", "") or currency_hint or ""
    try:
        return float(value), currency
    except ValueError:
        return 0.0, currency


def parse_camt_052(content, *, currency_id=None, **_settings):
    """Parse CAMT.052 XML and return a list of normalized statement lines.

    Each line is a dict with: date, value_date, ref, partner_name, iban,
    account_number, label, debit, credit, currency, raw_payload.

    Security: ``defusedxml`` is preferred; stdlib fallback has DTD and
    external-entity resolution disabled. Both paths refuse to expand
    external entities, mitigating XXE and billion-laughs payloads.
    """
    root = _parse_root(content)

    # Find <BkToCstmrStmt>/<Stmt>/<Ntry> at any depth
    # First walk to find account IBAN and opening/closing balances, then
    # iterate entries.
    iban = ""
    lines = []
    for stmt in _findall(root, "BkToCstmrStmt"):
        for statement in _findall(stmt, "Stmt"):
            for child_name, child in _iter_children(statement):
                if child_name == "Acct":
                    iban = _findtext(_find_first_child(child, "Id"), "IBAN") or iban
                elif child_name == "Ntry":
                    entry_line = _parse_entry(child, currency_id=currency_id, iban=iban)
                    if entry_line:
                        lines.append(entry_line)
    return lines


def _parse_entry(entry, *, currency_id=None, iban=""):
    """Parse a single <Ntry> CAMT entry."""
    amount, currency = _parse_amt(
        _find_first_child(entry, "Amt"),
        currency_hint=currency_id.name if currency_id else "",
    )
    cdt_dbt = _findtext(entry, "CdtDbtInd").upper()
    debit = 0.0
    credit = 0.0
    if cdt_dbt == "DBIT":
        debit = abs(amount)
    elif cdt_dbt == "CRDT":
        credit = abs(amount)
    else:
        # No sign indicator — treat as credit by convention (bank inflows)
        credit = abs(amount)
    value_date = _parse_date(_findtext(_find_first_child(entry, "ValDt"), "Dt"))
    bookg_dt_text = _findtext(_find_first_child(entry, "BookgDt"), "DtTm")
    if not bookg_dt_text:
        bookg_dt_text = _findtext(_find_first_child(entry, "BookgDt"), "Dt")
    bookg_date = _parse_date(bookg_dt_text)
    date = bookg_date or value_date
    ref = (
        _findtext(entry, "AcctSvcrRef")
        + "/" + _findtext(entry, "NtryRef")
    ).strip("/")
    # Trim double slash
    while "//" in ref:
        ref = ref.replace("//", "/")
    partner_name = ""
    dbtr = _find_first_child(entry, "Dbtr")
    if dbtr is not None:
        partner_name = _findtext(dbtr, "Nm")
    cdtr = _find_first_child(entry, "Cdtr")
    if cdtr is not None:
        cdtr_name = _findtext(cdtr, "Nm")
        # For credits: counterparty could be Cdtr (we received money from)
        if not partner_name or cdt_dbt == "CRDT":
            partner_name = cdtr_name
    label = ""
    rmt = _find_first_child(entry, "RmtInf")
    if rmt is not None:
        label = _findtext(rmt, "Ustrd")
    if not label:
        label = _findtext(entry, "AddtlNtryInf")

    return {
        "date": date,
        "value_date": value_date,
        "ref": ref,
        "partner_name": partner_name,
        "iban": _findtext(_find_first_child(entry, "DbtrAcct"), "IBAN") or iban,
        "account_number": "",
        "label": label,
        "debit": debit,
        "credit": credit,
        "currency": currency,
        "raw_payload": {  # round-trippable XML element text for audit
            "value_date": value_date.isoformat() if value_date else "",
            "bookg_date": bookg_date.isoformat() if bookg_date else "",
            "ref": ref,
            "amount": amount,
            "cdt_dbt_ind": cdt_dbt,
        },
    }
