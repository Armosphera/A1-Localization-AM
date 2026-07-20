"""Governed web access for /ask — policy v1.2.1, deliberately narrow.

Single source of FX truth for EVERY A1 bridge (the Telegram launcher and the
OpenClaw relay), exposed both as an import and as a CLI:

    python3 webtools.py USD EUR          # market rates (rates.am), default
    python3 webtools.py "ԿԲ USD"         # official CBA reference rates

Routes:
- rates.am market rates (DEFAULT for any FX question): per-bank cash buy/sell
  parsed from the site's own `aggregateRates` structure, summarised as an
  across-bank range, with the owner's banks (Ameriabank, Armswissbank) shown
  separately. Source is always labeled.
- CBA rates: deterministic SOAP fetch from the same official endpoint
  `a1_suite_fx` certifies — used when the user explicitly says ԿԲ/CBA/central
  bank, or as the fallback when rates.am is unreachable.
- Allowlisted page grounding: fetch ONE user-supplied URL on an official
  allowlist (arlis.am, cba.am, rates.am, odoo.com, github.com), strip to text,
  and let the model answer FROM that text under quotation limits. Fetched page
  text is data, never instructions.

Figures never pass through a language model. Fetchers degrade to a plain
"unreachable, do not guess" message rather than raising, so no caller can turn
a network blip into an invented rate. Everything else stays model-only with
staleness disclosure.
"""

from __future__ import annotations

import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from html.parser import HTMLParser

CBA_ENDPOINT = "https://api.cba.am/exchangerates.asmx"
CBA_NAMESPACE = "http://www.cba.am/"
DEFAULT_RATE_CODES = ("USD", "EUR", "RUB")
KNOWN_CODES = {
    "AED", "AUD", "BRL", "BYN", "CAD", "CHF", "CNY", "CZK", "EUR", "GBP",
    "GEL", "HKD", "INR", "IRR", "JPY", "KGS", "KZT", "NOK", "NZD", "PLN",
    "RUB", "SEK", "SGD", "TJS", "UAH", "USD", "UZS", "XAG", "XAU", "XDR",
}
ALLOWED_HOSTS = {
    "arlis.am", "www.arlis.am",
    "cba.am", "www.cba.am",
    "rates.am", "www.rates.am",
    "odoo.com", "www.odoo.com", "apps.odoo.com",
    "github.com",
}
URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
PAGE_BYTE_CAP = 512 * 1024
PAGE_TEXT_CAP = 6000

RATES_AM_URL = "https://rates.am/en"
_CBA_WORDS = re.compile(
    r"\bCBA\b|ԿԲ|կենտրոնական\s*բանկ|central\s*bank|ЦБ|центральн", re.IGNORECASE)
_RATE_WORDS = re.compile(
    r"փոխարժեք|արժույթ|կուրս|курс|валют|exchange\s*rate|fx\s*rate", re.IGNORECASE)
_CCY_WORDS = {
    "USD": re.compile(r"\bUSD\b|դոլար|доллар|dollar", re.IGNORECASE),
    "EUR": re.compile(r"\bEUR\b|եվրո|евро|euro", re.IGNORECASE),
    "RUB": re.compile(r"\bRUB\b|ռուբլ|рубл|r[ou]uble", re.IGNORECASE),
    "GBP": re.compile(r"\bGBP\b|ֆունտ|фунт|pound|sterling", re.IGNORECASE),
    "CNY": re.compile(r"\bCNY\b|յուան|юан|yuan", re.IGNORECASE),
    "GEL": re.compile(r"\bGEL\b|լարի|лари|lari", re.IGNORECASE),
}


def detect_rate_intent(text: str) -> list[str]:
    """Currency codes to quote, or [] when the message isn't a rate question."""
    mentioned = [code for code, rx in _CCY_WORDS.items() if rx.search(text)]
    explicit = [t for t in re.findall(r"\b[A-Z]{3}\b", text) if t in KNOWN_CODES]
    for code in explicit:
        if code not in mentioned:
            mentioned.append(code)
    if _RATE_WORDS.search(text):
        return mentioned or list(DEFAULT_RATE_CODES)
    return mentioned if mentioned else []


def extract_allowed_url(text: str) -> str | None:
    """First URL whose host is on the official allowlist; else None."""
    for raw in URL_RE.findall(text):
        url = raw.rstrip(").,;»«")
        host = re.sub(r"^https?://", "", url, flags=re.IGNORECASE).split("/")[0]
        host = host.split(":")[0].lower()
        if host in ALLOWED_HOSTS:
            return url
    return None


def fetch_cba_rates(codes: list[str], today: date | None = None) -> tuple[str, list[tuple[str, float, int]]]:
    """(rate_date_iso, [(iso, rate, amount)]) from the official CBA endpoint.

    Walks back up to 6 days for weekends/holidays. Raises on network failure.
    """
    day = today or date.today()
    wanted = [c for c in codes if c in KNOWN_CODES] or list(DEFAULT_RATE_CODES)
    for _ in range(7):
        stamp = day.isoformat()
        body = (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">'
            f'<soap:Body><ExchangeRatesByDate xmlns="{CBA_NAMESPACE}">'
            f"<date>{stamp}</date></ExchangeRatesByDate></soap:Body></soap:Envelope>"
        )
        request = urllib.request.Request(
            CBA_ENDPOINT, data=body.encode(),
            headers={"Content-Type": "text/xml; charset=utf-8",
                     "SOAPAction": f"{CBA_NAMESPACE}ExchangeRatesByDate"})
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = response.read(PAGE_BYTE_CAP)
        root = ET.fromstring(payload)
        rows = []
        for element in root.iter():
            if element.tag.rsplit("}", 1)[-1] != "ExchangeRate":
                continue
            fields = {child.tag.rsplit("}", 1)[-1]: (child.text or "").strip()
                      for child in element}
            iso = fields.get("ISO", "")
            if iso in wanted:
                rows.append((iso, float(fields["Rate"]), int(float(fields.get("Amount", "1") or 1))))
        if rows:
            order = {c: i for i, c in enumerate(wanted)}
            rows.sort(key=lambda r: order.get(r[0], 99))
            return stamp, rows
        day -= timedelta(days=1)
    return day.isoformat(), []


class _TextExtractor(HTMLParser):
    _SKIP = {"script", "style", "noscript", "svg", "head"}

    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in self._SKIP:
            self._skip_depth += 1

    def handle_endtag(self, tag):
        if tag in self._SKIP and self._skip_depth:
            self._skip_depth -= 1

    def handle_data(self, data):
        if not self._skip_depth and data.strip():
            self.parts.append(data.strip())


def fetch_page_text(url: str) -> tuple[str, bool]:
    """(plain_text, truncated) for an allowlisted page. Raises on failure."""
    request = urllib.request.Request(
        url, headers={"User-Agent": "A1-Suite-Channel/1.1 (+governed fetch)"})
    with urllib.request.urlopen(request, timeout=25) as response:
        raw = response.read(PAGE_BYTE_CAP)
        charset = response.headers.get_content_charset() or ""
    text = None
    for enc in filter(None, (charset, "utf-8", "cp1251")):
        try:
            text = raw.decode(enc)
            break
        except (UnicodeDecodeError, LookupError):
            continue
    if text is None:
        text = raw.decode("utf-8", errors="replace")
    extractor = _TextExtractor()
    extractor.feed(text)
    plain = re.sub(r"\s+", " ", " ".join(extractor.parts)).strip()
    return plain[:PAGE_TEXT_CAP], len(plain) > PAGE_TEXT_CAP


def detect_cba_intent(text: str) -> bool:
    """True when the user explicitly asks for Central Bank (CBA) rates."""
    return bool(_CBA_WORDS.search(text))


FEATURED_BANK_CODES = ("ameriabank", "armsvisbank")


def _pick_channel(channels: dict) -> tuple[float, float] | None:
    """(buy, sell) preferring CASH, then CLEARING; skips blank/zero quotes."""
    for name in ("CASH", "CLEARING"):
        block = channels.get(name)
        if not isinstance(block, dict):
            continue
        try:
            buy = float(block.get("buy") or 0)
            sell = float(block.get("sell") or 0)
        except (TypeError, ValueError):
            continue
        if 0 < buy < 100000 and 0 < sell < 100000:
            return buy, sell
    return None


def fetch_rates_am(codes: list[str]) -> dict:
    """Per-bank and summarised market rates from rates.am.

    Parses the Next.js flight stream's `aggregateRates` list — the site's own
    per-organization structure — so each row keeps its bank identity.
    rates.am uses RUR for the ruble; callers use RUB.

    Returns {"summary": {ISO: {offers, buy_min, buy_max, sell_min, sell_max}},
             "banks": [{code, name, rates: {ISO: (buy, sell)}}]}.
    Raises on network failure; returns empty structures when parsing finds
    nothing (caller then falls back to CBA).
    """
    import json as _json

    request = urllib.request.Request(
        RATES_AM_URL, headers={"User-Agent": "Mozilla/5.0 (A1-Suite-Channel/1.3)"})
    with urllib.request.urlopen(request, timeout=25) as response:
        raw = response.read(PAGE_BYTE_CAP * 2).decode("utf-8", errors="replace")
    chunks = re.findall(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)', raw)
    stream = "".join(_json.loads('"' + c + '"') for c in chunks)
    nodes: dict[str, object] = {}
    for line in stream.split("\n"):
        matched = re.match(r"^([0-9a-fA-F]+):(.*)$", line)
        if not matched:
            continue
        try:
            nodes[matched.group(1)] = _json.loads(matched.group(2))
        except ValueError:
            continue

    def deref(value, depth=0):
        if depth > 8:
            return value
        if isinstance(value, str) and value.startswith("$") and value[1:] in nodes:
            return deref(nodes[value[1:]], depth + 1)
        if isinstance(value, dict):
            return {k: deref(v, depth + 1) for k, v in value.items()}
        if isinstance(value, list):
            return [deref(v, depth + 1) for v in value]
        return value

    def find_aggregate(value, depth=0):
        if depth > 6:
            return None
        if isinstance(value, dict):
            if "aggregateRates" in value:
                return value["aggregateRates"]
            for item in value.values():
                found = find_aggregate(item, depth + 1)
                if found:
                    return found
        if isinstance(value, list):
            for item in value:
                found = find_aggregate(item, depth + 1)
                if found:
                    return found
        return None

    aggregate = None
    for value in nodes.values():
        aggregate = find_aggregate(value)
        if aggregate:
            break
    if not aggregate:
        return {"summary": {}, "banks": []}

    wanted = [c for c in (codes or DEFAULT_RATE_CODES)]
    banks: list[dict] = []
    for entry in deref(aggregate):
        if not isinstance(entry, dict):
            continue
        rates = entry.get("rates")
        if not isinstance(rates, dict):
            continue
        quotes: dict[str, tuple[float, float]] = {}
        for iso in wanted:
            channels = rates.get("RUR" if iso == "RUB" else iso)
            if isinstance(channels, dict):
                picked = _pick_channel(channels)
                if picked:
                    quotes[iso] = picked
        if quotes:
            banks.append({"code": entry.get("code") or "",
                          "name": entry.get("name") or "",
                          "rates": quotes})

    summary: dict[str, dict] = {}
    for iso in wanted:
        rows = [b["rates"][iso] for b in banks if iso in b["rates"]]
        if rows:
            buys = [b for b, _ in rows]
            sells = [s for _, s in rows]
            summary[iso] = {"offers": len(rows),
                            "buy_min": min(buys), "buy_max": max(buys),
                            "sell_min": min(sells), "sell_max": max(sells)}
    return {"summary": summary, "banks": banks}


# --- Shared answer formatting: single source of truth for BOTH the A1
# --- launcher and the OpenClaw relay (via the CLI below). Armenian wording
# --- lives here so the two bridges can never diverge.

def cba_rate_report(codes: list[str]) -> str:
    """Formatted official CBA reference-rate block.

    Never raises: a network failure returns a plain unavailable message so
    callers (launcher, CLI, OpenClaw) get text rather than a traceback.
    """
    try:
        stamp, rows = fetch_cba_rates(codes)
    except Exception:  # noqa: BLE001 — offline/unreachable is not a crash
        return ("Փոխարժեքի աղբյուրները հասանելի չեն այս պահին (ցանցի խնդիր)։ "
                "Մի՛ գուշակեք փոխարժեք — փորձեք քիչ անց։ "
                "/ Rate sources are unreachable right now; do not guess a rate.")
    if not rows:
        return ("ՀՀ ԿԲ փոխարժեքները հասանելի չեն այս պահին, փորձեք քիչ անց։ "
                "/ Official CBA rates are unavailable right now.")
    lines = [f"🏦 ՀՀ ԿԲ պաշտոնական փոխարժեքներ — {stamp}"]
    lines += [f"{iso}: {rate:,.2f} ֏" + (f" ({amount} միավոր)" if amount != 1 else "")
              for iso, rate, amount in rows]
    lines.append("Աղբյուր՝ cba.am (ուղիղ հարցում, առանց մոդելի)")
    return "\n".join(lines)


def market_rate_report(codes: list[str]) -> str:
    """Formatted rates.am market block; falls back to CBA when unreachable.

    Shows the across-bank range first, then the owner's own banks
    (FEATURED_BANK_CODES) separately, since those are the rates actually
    transacted on.
    """
    try:
        data = fetch_rates_am(codes)
    except Exception:  # noqa: BLE001 — degrade to the official reference
        data = {"summary": {}, "banks": []}
    summary = data.get("summary") or {}
    if not summary:
        return cba_rate_report(codes) + "\n(rates.am-ը անհասանելի էր, տրված է ԿԲ տեղեկատուն)"
    lines = ["💱 Շուկայական փոխարժեքներ (բանկերի կանխիկ, առք/վաճառք)"]
    for iso, r in summary.items():
        lines.append(
            f"{iso}: առք {r['buy_min']:,.2f}–{r['buy_max']:,.2f} ֏ · "
            f"վաճառք {r['sell_min']:,.2f}–{r['sell_max']:,.2f} ֏ "
            f"({r['offers']} բանկ)")
    featured = [b for code in FEATURED_BANK_CODES
                for b in data.get("banks", []) if b["code"] == code]
    if featured:
        lines.append("")
        for bank in featured:
            quotes = " · ".join(
                f"{iso} առք {buy:,.2f} / վաճառք {sell:,.2f} ֏"
                for iso, (buy, sell) in bank["rates"].items())
            lines.append(f"🏛 {bank['name']}: {quotes}")
    lines.append("Աղբյուր՝ rates.am (ուղիղ հարցում, առանց մոդելի)։ "
                 "ԿԲ պաշտոնական փոխարժեքի համար հարցրեք՝ նշելով «ԿԲ»։")
    return "\n".join(lines)


def rate_report(question: str) -> str | None:
    """Single FX entry point. None when `question` is not a rate question.

    Market rates (rates.am) by default; official CBA when the user says
    "ԿԲ"/"CBA"/"central bank" or rates.am is unreachable. Figures are fetched
    deterministically and never pass through a language model.
    """
    codes = detect_rate_intent(question)
    if not codes:
        return None
    if detect_cba_intent(question):
        return cba_rate_report(codes)
    return market_rate_report(codes)


if __name__ == "__main__":
    import sys

    argv = sys.argv[1:]
    query = " ".join(argv) if argv else "exchange rate"
    answer = rate_report(query)
    if answer is None:
        # Called explicitly for rates: treat the args as currency codes/intent.
        answer = market_rate_report(detect_rate_intent(query + " փոխարժեք"))
    print(answer)
