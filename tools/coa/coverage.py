#!/usr/bin/env python3
"""Generate ``docs/armenian-coa-coverage-latest.md`` for the A1 ARLIS
reference + mapping layer.

The report quantifies, per ARLIS N 39-\u0546 chart class:

- How many ``account.account.template`` rows in the l10n_am DRAFT chart
  (``custom-addons/l10n_am/data/template/account.account-am.csv``) map
  to an ARLIS reference account via ``a1.coa.mapping``.
- How many ARLIS reference accounts are referenced by any
  ``a1.coa.mapping`` row.
- Per-class coverage breakdown.

This tool is **read-only** with respect to the Odoo database \u2014 it
reads the curated XML fixture for the ARLIS side and the CSV chart
template for the l10n_am side, and renders Markdown. It does not import
Odoo, post journals, or call AI models.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable


SCHEMA_VERSION = "odoo_armenia_arlis_coa_coverage.v1"

# Files we read (paths relative to repo root).
L10N_AM_CSV = (
    "custom-addons/l10n_am/data/template/account.account-am.csv"
)
ARLIS_FIXTURE_XML = (
    "custom-addons/l10n_am_arlis_coa_reference/data/arlis_chart_39n.xml"
)
ARLIS_SOURCE_XML = (
    "custom-addons/l10n_am_arlis_coa_reference/data/arlis_source.xml"
)
DEFAULT_MARKDOWN_OUT = "docs/armenian-coa-coverage-latest.md"
DEFAULT_JSON_OUT = "docs/armenian-coa-coverage-latest.json"


# ---------------------------------------------------------------------------
# l10n_am DRAFT chart (CSV)
# ---------------------------------------------------------------------------


def read_l10n_am_accounts(root: Path) -> list[dict]:
    path = root / L10N_AM_CSV
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def summarize_l10n_am(rows: list[dict]) -> dict:
    counter = Counter()
    for row in rows:
        code = (row.get("code") or "").strip()
        if code and code[0].isdigit():
            counter[code[0]] += 1
    return {
        "total_accounts": len(rows),
        "by_class": counter_rows(counter),
    }


def counter_rows(counter: Counter) -> list[dict]:
    return [
        {"class": cls, "count": int(counter.get(cls, 0))}
        for cls in (str(i) for i in range(1, 10))
    ]


# ---------------------------------------------------------------------------
# ARLIS reference chart (XML)
# ---------------------------------------------------------------------------


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[1] if "}" in tag else tag


def read_arlis_accounts(root: Path) -> list[dict]:
    """Parse the seeded ARLIS chart fixture XML.

    Reads the file as plain text (no XML parser) because Odoo's XML
    record fixtures are not standalone XML documents; they're a series
    of <record> elements. We grep them with a permissive regex instead.
    """
    path = root / ARLIS_FIXTURE_XML
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    # Match <record id="..." model="...">...</record> capturing model.
    pattern = (
        r'<record\s+id="(?P<xml_id>[^"]+)"\s+model="(?P<model>[^"]+)"[^>]*>'
        r"(?P<body>.*?)"
        r"</record>"
    )
    accounts = []
    for match in re.finditer(pattern, text, flags=re.DOTALL):
        if match.group("model") != "a1.coa.account":
            continue
        body = match.group("body")
        account = {"xml_id": match.group("xml_id")}
        for fname in (
            "class_code",
            "account_code",
            "account_name_hy",
            "account_name_ru",
            "account_name_en",
            "parent_code",
            "level",
            "normal_balance",
            "account_type",
            "statement_section",
        ):
            field_match = re.search(
                r'<field\s+name="%s">(.*?)</field>' % re.escape(fname),
                body,
                flags=re.DOTALL,
            )
            if field_match:
                account[fname] = field_match.group(1).strip()
        accounts.append(account)
    return accounts


def read_arlis_source(root: Path) -> dict:
    """Read the ARLIS source metadata XML for the document hash."""
    path = root / ARLIS_SOURCE_XML
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8")
    out = {}
    for fname in (
        "source_name",
        "arlis_act_number",
        "source_url",
        "adopted_date",
        "effective_date",
        "document_hash",
    ):
        match = re.search(
            r'<field\s+name="%s">(.*?)</field>' % re.escape(fname), text
        )
        if match:
            out[fname] = match.group(1).strip()
    return out


def summarize_arlis(accounts: list[dict]) -> dict:
    counter = Counter()
    for account in accounts:
        cls = (account.get("class_code") or "").strip()
        if cls:
            counter[cls] += 1
    return {
        "total_accounts": len(accounts),
        "by_class": counter_rows(counter),
    }


# ---------------------------------------------------------------------------
# Mapping synthesis
# ---------------------------------------------------------------------------
#
# We have no real ``a1.coa.mapping`` rows yet (the ARLIS module ships
# only the seed). We compute a *best-effort* mapping for the coverage
# report by comparing l10n_am codes against ARLIS reference codes:
#
# - ``exact_match``: l10n_am code == ARLIS reference code (rare, since
#   the l10n_am chart has 4-digit codes 1xxx/2xxx/... and the ARLIS
#   chart has 3-4 digit codes 1xx-1xxx).
# - ``parent_match``: l10n_am 4-digit code starts with the same first
#   3 digits as an ARLIS reference code (1:1-ish linkage to a class
#   sub-account).
#
# This is intentionally approximate \u2014 the spec says CPA approves the
# final mappings. The coverage tool surfaces the comparison so the
# operator can see where the gaps are.

EXACT_MATCH = "exact_match"
PARENT_MATCH = "parent_match"
NO_MATCH = "no_match"


def classify_l10n_am_to_arlis(
    l10n_am_rows: list[dict], arlis_accounts: list[dict]
) -> dict:
    arlis_codes = {
        (a.get("account_code") or "").strip(): a
        for a in arlis_accounts
    }
    buckets = defaultdict(list)
    counts = Counter()
    for row in l10n_am_rows:
        code = (row.get("code") or "").strip()
        if not code:
            buckets[NO_MATCH].append(code)
            counts[NO_MATCH] += 1
            continue
        if code in arlis_codes:
            buckets[EXACT_MATCH].append(code)
            counts[EXACT_MATCH] += 1
            continue
        # 4-digit l10n_am code matches an ARLIS 3-digit parent.
        if len(code) >= 3 and code[:3] in arlis_codes:
            buckets[PARENT_MATCH].append(code)
            counts[PARENT_MATCH] += 1
            continue
        buckets[NO_MATCH].append(code)
        counts[NO_MATCH] += 1

    # Per-class breakdown of l10n_am coverage.
    per_class = defaultdict(lambda: Counter())
    for row in l10n_am_rows:
        code = (row.get("code") or "").strip()
        cls = code[0] if code and code[0].isdigit() else "?"
        if code in arlis_codes:
            per_class[cls][EXACT_MATCH] += 1
        elif len(code) >= 3 and code[:3] in arlis_codes:
            per_class[cls][PARENT_MATCH] += 1
        else:
            per_class[cls][NO_MATCH] += 1

    return {
        "counts": {
            "exact_match": counts[EXACT_MATCH],
            "parent_match": counts[PARENT_MATCH],
            "no_match": counts[NO_MATCH],
            "total": sum(counts.values()),
        },
        "buckets": {
            "exact_match_sample": sorted(buckets[EXACT_MATCH])[:20],
            "parent_match_sample": sorted(buckets[PARENT_MATCH])[:20],
            "no_match_sample": sorted(buckets[NO_MATCH])[:20],
            "no_match_count": counts[NO_MATCH],
        },
        "per_class": {cls: dict(c) for cls, c in sorted(per_class.items())},
    }


def arlis_reference_coverage(arlis_accounts: list[dict]) -> dict:
    """Since we ship no real mapping rows, every ARLIS reference code is
    flagged as ``mapping_pending``. Once the operator seeds
    ``a1.coa.mapping`` rows the same coverage logic will tighten.
    """
    total = len(arlis_accounts)
    return {
        "total_accounts": total,
        "mapped_count": 0,
        "mapping_pending_count": total,
        "percent_mapped": 0.0,
    }


# ---------------------------------------------------------------------------
# Markdown
# ---------------------------------------------------------------------------


def percent(numerator: int, denominator: int) -> str:
    if not denominator:
        return "0.0%"
    return f"{(100.0 * numerator / denominator):.1f}%"


def render_markdown(package: dict) -> str:
    l10n_summary = package["l10n_am_summary"]
    arlis_summary = package["arlis_summary"]
    mapping_summary = package["mapping_summary"]
    source_meta = package["arlis_source"]

    lines = [
        "# Armenian COA Coverage — A1 DRAFT \u2194 ARLIS N 39-\u0546",
        "",
        f"_Schema: `{package['schema']}`_  ",
        f"_Generated at: `{package['generated_at']}`_  ",
        f"_Repo root: `{package['root']}`_",
        "",
        "## ARLIS Source",
        "",
        f"- Act number: `{source_meta.get('arlis_act_number', 'n/a')}`",
        f"- Source name: `{source_meta.get('source_name', 'n/a')}`",
        f"- URL: `{source_meta.get('source_url', 'n/a')}`",
        f"- Adopted: `{source_meta.get('adopted_date', 'n/a')}`",
        f"- Effective: `{source_meta.get('effective_date', 'n/a')}`",
        f"- Document SHA-256: `{source_meta.get('document_hash', 'n/a')}`",
        "",
        "## Totals",
        "",
        "| Side | Total Accounts |",
        "| --- | ---: |",
        f"| A1 DRAFT (`l10n_am`) | `{l10n_summary['total_accounts']}` |",
        f"| ARLIS N 39-\u0546 reference (this module) | `{arlis_summary['total_accounts']}` |",
        "",
        "## A1 DRAFT \u2192 ARLIS Best-Effort Mapping",
        "",
        "| Bucket | Count | % of DRAFT |",
        "| --- | ---: | ---: |",
        f"| Exact code match | `{mapping_summary['counts']['exact_match']}` | `{percent(mapping_summary['counts']['exact_match'], mapping_summary['counts']['total'])}` |",
        f"| 4-digit parent overlaps a 3-digit ARLIS code | `{mapping_summary['counts']['parent_match']}` | `{percent(mapping_summary['counts']['parent_match'], mapping_summary['counts']['total'])}` |",
        f"| No automated match | `{mapping_summary['counts']['no_match']}` | `{percent(mapping_summary['counts']['no_match'], mapping_summary['counts']['total'])}` |",
        f"| **Total** | **`{mapping_summary['counts']['total']}`** | `100.0%` |",
        "",
        "## ARLIS Reference Coverage (Mappings)",
        "",
        f"- ARLIS reference accounts referenced by `a1.coa.mapping`: "
        f"`{package['arlis_coverage']['mapped_count']}` / "
        f"`{package['arlis_coverage']['total_accounts']}` "
        f"({percent(package['arlis_coverage']['mapped_count'], package['arlis_coverage']['total_accounts'])})",
        f"- Pending mapping review: `{package['arlis_coverage']['mapping_pending_count']}`",
        "",
        "> No `a1.coa.mapping` rows ship in v0.1.0 \u2014 CPA approval is the gate. "
        "Until seeded, every ARLIS reference account is *pending review*.",
        "",
        "## Per-Class Coverage",
        "",
        "| Class | A1 DRAFT | ARLIS | A1 Exact | A1 Parent | A1 Unmapped |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    per_class = mapping_summary["per_class"]
    for cls in (str(i) for i in range(1, 10)):
        l10n_count = next(
            (
                row["count"]
                for row in l10n_summary["by_class"]
                if row["class"] == cls
            ),
            0,
        )
        arlis_count = next(
            (
                row["count"]
                for row in arlis_summary["by_class"]
                if row["class"] == cls
            ),
            0,
        )
        exact = per_class.get(cls, {}).get(EXACT_MATCH, 0)
        parent = per_class.get(cls, {}).get(PARENT_MATCH, 0)
        unmapped = per_class.get(cls, {}).get(NO_MATCH, 0)
        lines.append(
            f"| `{cls}` | `{l10n_count}` | `{arlis_count}` | `{exact}` | "
            f"`{parent}` | `{unmapped}` |"
        )
    lines.extend([
        "",
        "## Samples (Bounded)",
        "",
        f"- Exact-match codes (first 20): `{', '.join(mapping_summary['buckets']['exact_match_sample']) or 'none'}`",
        f"- Parent-match codes (first 20): `{', '.join(mapping_summary['buckets']['parent_match_sample']) or 'none'}`",
        f"- Unmapped codes (first 20): `{', '.join(mapping_summary['buckets']['no_match_sample']) or 'none'}`",
        "",
        "## How to read this",
        "",
        "- **A1 DRAFT \u2192 ARLIS Best-Effort Mapping**: A heuristic \u2014 it is NOT a substitute for CPA-reviewed `a1.coa.mapping` rows.",
        "- **ARLIS Reference Coverage**: Pending until `a1.coa.mapping` rows are seeded (requires `approved_by`).",
        "- **Per-Class Coverage**: Highlights which ARLIS classes need operator attention.",
        "",
        "## Safety",
        "",
        "- Read-only with respect to the Odoo database.",
        "- Reads the curated XML fixture for the ARLIS chart and the CSV chart template for `l10n_am`.",
        "- Does not import Odoo, post journals, create accounts, call AI models, or contact external systems.",
        "",
    ])
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def build_package(root: Path) -> dict:
    l10n_rows = read_l10n_am_accounts(root)
    arlis_accounts = read_arlis_accounts(root)
    source_meta = read_arlis_source(root)
    mapping_summary = classify_l10n_am_to_arlis(l10n_rows, arlis_accounts)
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": str(root),
        "arlis_source": source_meta,
        "l10n_am_summary": summarize_l10n_am(l10n_rows),
        "arlis_summary": summarize_arlis(arlis_accounts),
        "mapping_summary": mapping_summary,
        "arlis_coverage": arlis_reference_coverage(arlis_accounts),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        default=Path(__file__).resolve().parents[1],
        type=Path,
        help="Repository root (default: parent of this script).",
    )
    parser.add_argument("--markdown-out", type=Path, default=Path(DEFAULT_MARKDOWN_OUT))
    parser.add_argument("--json-out", type=Path, default=Path(DEFAULT_JSON_OUT))
    args = parser.parse_args()
    root = args.root.resolve()
    package = build_package(root)
    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(
        json.dumps(package, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    markdown = render_markdown(package)
    args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
    args.markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())