#!/usr/bin/env python3
"""Discover Armosphera LLC TB/GL candidate files without reading source rows.

This is a metadata-only local discovery tool for the first external-finance
source. It records file paths, checksums, sheet dimensions, and keyword-based
classification signals only. It does not export or store workbook/csv row
values, amounts, partner names, source rows, or accounting lines.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

try:
    from openpyxl import load_workbook
except Exception:  # pragma: no cover - checker still reports metadata.
    load_workbook = None


SCHEMA_VERSION = "odoo_armenia_armosphera_tb_gl_file_discovery.v1"
DEFAULT_SOURCE_ROOT = (
    Path.home()
    / "Library/CloudStorage/OneDrive-Personal/Personal/Armosphera/Accounting"
)
SUPPORTED_SUFFIXES = {".csv", ".xls", ".xlsx"}
MAX_TEXT_ROWS_PER_SHEET = 80
MAX_TEXT_COLS_PER_SHEET = 80


KEYWORDS = {
    "trial_balance": (
        "trial balance",
        "turnover balance",
        "оборотно",
        "сальд",
        "обороты",
        "մնացորդային",
        "շրջանառ",
    ),
    "general_ledger": (
        "general ledger",
        "գլխավոր գիրք",
        "главная книга",
        "journal",
        "document",
        "փաստաթուղթ",
        "документ",
    ),
    "account_fields": (
        "account code",
        "account name",
        "հաշվի կոդ",
        "հաշիվ",
        "հաշվեհամար",
        "счет",
        "счёт",
    ),
    "amount_fields": (
        "debit",
        "credit",
        "դեբետ",
        "կրեդիտ",
        "դտ",
        "կտ",
        "opening",
        "closing",
        "սկզբնական",
        "վերջնական",
    ),
    "bank_statement": (
        "accountstatement",
        "account statement",
        "հաշիվ n",
        "սկզբնական մնացորդ",
        "ընդհանուր շարժ դեբետով",
        "ընդհանուր շարժ կրեդիտով",
        "վերջնական մնացորդ",
    ),
    "tax_schedule": (
        "հարկատեսակ",
        "շահութահարկ",
        "եկամտային հարկ",
        "դրոշմ",
        "սոցիալական վճար",
        "աահ",
        "vat",
        "taxes",
        "հարկեր",
    ),
    "management_balance": (
        "balans",
        "balance",
        "եկամուտ",
        "ծախսեր",
        "հունվար",
        "փետրվար",
        "մարտ",
        "ապրիլ",
        "մայիս",
        "հունիս",
    ),
    "inventory": (
        "պահեստ",
        "warehouse",
        "inventory",
    ),
    "partner_balance": (
        "գործընկեր",
        "կրեդիտորական",
        "դեբիտորական",
        "partner balance",
    ),
    "payroll": (
        "աշխատավարձ",
        "salary",
        "payroll",
    ),
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _normalize(value: object) -> str:
    return str(value or "").strip().casefold()


def _iter_candidate_files(source_root: Path) -> list[Path]:
    if not source_root.exists():
        return []
    files = [
        path
        for path in source_root.rglob("*")
        if path.is_file()
        and path.suffix.casefold() in SUPPORTED_SUFFIXES
        and not path.name.startswith("~$")
    ]
    return sorted(files, key=lambda item: str(item).casefold())


def _keyword_hits(text_values: Iterable[str], path: Path) -> dict[str, int]:
    haystack = "\n".join([path.name, str(path), *text_values]).casefold()
    return {
        category: sum(1 for keyword in keywords if keyword.casefold() in haystack)
        for category, keywords in KEYWORDS.items()
    }


def _safe_relpath(path: Path, source_root: Path) -> str:
    try:
        return str(path.relative_to(source_root))
    except ValueError:
        return path.name


def _empty_analysis() -> dict:
    return {
        "read_status": "metadata_only_unread",
        "sheet_count": 0,
        "sheet_shapes": [],
        "encoding": "",
        "delimiter": "",
        "observed_row_count_limited": 0,
        "observed_column_count_max": 0,
        "observed_numeric_cell_count_limited": 0,
        "text_value_count_limited": 0,
        "keyword_hits": {category: 0 for category in KEYWORDS},
        "raw_text_values_stored": False,
        "numeric_values_stored": False,
    }


def _xlsx_analysis(path: Path, source_root: Path) -> dict:
    analysis = _empty_analysis()
    if load_workbook is None:
        analysis["read_status"] = "blocked_openpyxl_unavailable"
        analysis["keyword_hits"] = _keyword_hits([], path)
        return analysis
    try:
        workbook = load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:
        analysis["read_status"] = f"blocked_xlsx_read_error:{type(exc).__name__}"
        analysis["keyword_hits"] = _keyword_hits([], path)
        return analysis

    text_values: list[str] = []
    numeric_count = 0
    row_count = 0
    max_cols = 0
    sheet_shapes = []
    for sheet in workbook.worksheets:
        sheet_shapes.append({
            "sheet_name": sheet.title,
            "max_row": int(sheet.max_row or 0),
            "max_column": int(sheet.max_column or 0),
        })
        max_cols = max(max_cols, int(sheet.max_column or 0))
        for row_index, row in enumerate(sheet.iter_rows(values_only=True), start=1):
            if row_index > MAX_TEXT_ROWS_PER_SHEET:
                break
            row_count += 1
            for value in list(row)[:MAX_TEXT_COLS_PER_SHEET]:
                if value is None or value == "":
                    continue
                if isinstance(value, (int, float)):
                    numeric_count += 1
                else:
                    text_values.append(str(value))

    analysis.update({
        "read_status": "metadata_only_read",
        "sheet_count": len(workbook.worksheets),
        "sheet_shapes": sheet_shapes,
        "observed_row_count_limited": row_count,
        "observed_column_count_max": max_cols,
        "observed_numeric_cell_count_limited": numeric_count,
        "text_value_count_limited": len(text_values),
        "keyword_hits": _keyword_hits(text_values, path),
    })
    return analysis


def _csv_analysis(path: Path, source_root: Path) -> dict:
    analysis = _empty_analysis()
    raw = path.read_bytes()[:65536]
    text = ""
    encoding = ""
    for candidate in ("utf-8-sig", "utf-16", "cp1251"):
        try:
            text = raw.decode(candidate)
            encoding = candidate
            break
        except UnicodeDecodeError:
            continue
    if not text:
        analysis["read_status"] = "blocked_csv_encoding"
        analysis["keyword_hits"] = _keyword_hits([], path)
        return analysis

    try:
        delimiter = csv.Sniffer().sniff(text[:4096], delimiters=",;\t").delimiter
    except csv.Error:
        delimiter = ","
    rows = list(csv.reader(text.splitlines()[:MAX_TEXT_ROWS_PER_SHEET], delimiter=delimiter))
    text_values: list[str] = []
    numeric_count = 0
    max_cols = 0
    for row in rows:
        max_cols = max(max_cols, len(row))
        for value in row[:MAX_TEXT_COLS_PER_SHEET]:
            normalized = _normalize(value)
            if not normalized:
                continue
            try:
                float(normalized.replace(",", ""))
            except ValueError:
                text_values.append(value)
            else:
                numeric_count += 1
    analysis.update({
        "read_status": "metadata_only_read",
        "encoding": encoding,
        "delimiter": {"\t": "tab", ",": "comma", ";": "semicolon"}.get(delimiter, delimiter),
        "observed_row_count_limited": len(rows),
        "observed_column_count_max": max_cols,
        "observed_numeric_cell_count_limited": numeric_count,
        "text_value_count_limited": len(text_values),
        "keyword_hits": _keyword_hits(text_values, path),
    })
    return analysis


def _legacy_xls_analysis(path: Path, source_root: Path) -> dict:
    analysis = _empty_analysis()
    analysis["read_status"] = "metadata_only_legacy_xls_requires_conversion"
    analysis["keyword_hits"] = _keyword_hits([], path)
    return analysis


def _classify(path: Path, analysis: dict) -> tuple[str, str]:
    hits = analysis.get("keyword_hits") or {}
    suffix = path.suffix.casefold()
    if suffix == ".xls":
        return "legacy_excel_needs_conversion", "legacy_xls_not_import_ready"
    if hits.get("bank_statement", 0) >= 2:
        return "bank_statement_candidate", "not_general_ledger"
    if hits.get("tax_schedule", 0) >= 2:
        return "tax_schedule_or_tax_workbook", "not_tb_or_gl"
    if hits.get("inventory", 0) >= 1:
        return "inventory_or_warehouse_workbook", "not_tb_or_gl"
    if hits.get("partner_balance", 0) >= 1:
        return "partner_balance_workbook", "not_full_tb_or_gl"
    tb_ready = (
        hits.get("trial_balance", 0) >= 1
        and hits.get("account_fields", 0) >= 1
        and hits.get("amount_fields", 0) >= 2
    )
    gl_ready = (
        hits.get("general_ledger", 0) >= 1
        and hits.get("account_fields", 0) >= 1
        and hits.get("amount_fields", 0) >= 2
    )
    if tb_ready:
        return "probable_trial_balance_export", "candidate_needs_header_preflight"
    if gl_ready:
        return "probable_general_ledger_export", "candidate_needs_header_preflight"
    if hits.get("management_balance", 0) >= 1:
        return "management_balance_workbook", "not_canonical_trial_balance"
    return "accounting_file_candidate", "needs_operator_classification"


def analyze_file(path: Path, source_root: Path) -> dict:
    suffix = path.suffix.casefold()
    if suffix == ".xlsx":
        analysis = _xlsx_analysis(path, source_root)
    elif suffix == ".csv":
        analysis = _csv_analysis(path, source_root)
    elif suffix == ".xls":
        analysis = _legacy_xls_analysis(path, source_root)
    else:
        analysis = _empty_analysis()
        analysis["read_status"] = "unsupported_suffix"
        analysis["keyword_hits"] = _keyword_hits([], path)
    classification, import_readiness = _classify(path, analysis)
    stat = path.stat()
    return {
        "path": str(path),
        "relative_path": _safe_relpath(path, source_root),
        "file_name": path.name,
        "suffix": suffix,
        "size_bytes": stat.st_size,
        "mtime_utc": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
        "sha256": _sha256(path),
        "classification": classification,
        "import_readiness": import_readiness,
        **analysis,
    }


def _best_file(files: list[dict], classifications: tuple[str, ...]) -> dict:
    matches = [row for row in files if row.get("classification") in classifications]
    if not matches:
        return {}
    return sorted(matches, key=lambda row: (row.get("mtime_utc", ""), row.get("size_bytes", 0)), reverse=True)[0]


def build_report(root: Path, source_root: Path | None = None) -> dict:
    source_root = (source_root or DEFAULT_SOURCE_ROOT).expanduser()
    source_root_exists = source_root.exists()
    files = [analyze_file(path, source_root) for path in _iter_candidate_files(source_root)]
    class_counts: dict[str, int] = {}
    for row in files:
        class_counts[row["classification"]] = class_counts.get(row["classification"], 0) + 1
    probable_tb = [row for row in files if row["classification"] == "probable_trial_balance_export"]
    probable_gl = [row for row in files if row["classification"] == "probable_general_ledger_export"]
    management = _best_file(files, ("management_balance_workbook",))
    bank = _best_file(files, ("bank_statement_candidate",))
    canonical_ready = bool(probable_tb and probable_gl)
    discovery_status = (
        "canonical_tb_gl_candidates_found"
        if canonical_ready
        else "real_armosphera_accounting_files_found_canonical_tb_gl_missing"
        if files
        else "armosphera_accounting_source_root_missing_or_empty"
    )
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": _now(),
        "workspace_root": str(root),
        "source_root": str(source_root),
        "source_root_exists": source_root_exists,
        "discovery_status": discovery_status,
        "summary": {
            "candidate_file_count": len(files),
            "readable_metadata_file_count": sum(1 for row in files if row["read_status"] == "metadata_only_read"),
            "legacy_xls_file_count": sum(1 for row in files if row["suffix"] == ".xls"),
            "classification_counts": class_counts,
            "probable_trial_balance_export_count": len(probable_tb),
            "probable_general_ledger_export_count": len(probable_gl),
            "canonical_tb_gl_ready": canonical_ready,
            "best_management_balance_candidate": {
                key: management.get(key, "")
                for key in ("relative_path", "sha256", "classification", "import_readiness", "mtime_utc")
            },
            "best_bank_statement_candidate": {
                key: bank.get(key, "")
                for key in ("relative_path", "sha256", "classification", "import_readiness", "mtime_utc")
            },
            "recommended_next_action": (
                "Export a true Armosphera LLC trial balance and general ledger from the source accounting software "
                "with account code/name, debit/credit, opening/closing, date, document, partner, and description columns."
            ),
        },
        "files": files,
        "safety": {
            "metadata_only": True,
            "local_filesystem_only": True,
            "stores_raw_rows": False,
            "stores_numeric_amounts": False,
            "stores_partner_names": False,
            "stores_credentials": False,
            "creates_odoo_records": False,
            "creates_source_intake": False,
            "creates_source_profile": False,
            "creates_mappings": False,
            "imports_files": False,
            "imports_source_rows": False,
            "posts_journals": False,
            "calls_external_services": False,
            "runs_model_calls": False,
            "raw_text_values_stored": False,
        },
    }


def render_markdown(report: dict) -> str:
    summary = report["summary"]
    lines = [
        "# Odoo Armenia Armosphera TB/GL File Discovery",
        "",
        f"Generated: `{report['generated_at']}`",
        f"Schema: `{report['schema']}`",
        f"Source root exists: `{str(report['source_root_exists']).lower()}`",
        f"Discovery status: `{report['discovery_status']}`",
        f"Candidate files: `{summary['candidate_file_count']}`",
        f"Readable metadata files: `{summary['readable_metadata_file_count']}`",
        f"Probable trial-balance exports: `{summary['probable_trial_balance_export_count']}`",
        f"Probable general-ledger exports: `{summary['probable_general_ledger_export_count']}`",
        f"Canonical TB/GL ready: `{str(summary['canonical_tb_gl_ready']).lower()}`",
        "",
        "## Current Finding",
        "",
        (
            "Armosphera accounting files were found locally, but no canonical TB/GL export "
            "is proven by metadata-only discovery yet."
            if not summary["canonical_tb_gl_ready"]
            else "Metadata-only discovery found probable trial-balance and general-ledger candidates."
        ),
        "",
        f"Recommended next action: {summary['recommended_next_action']}",
        "",
        "## Best Available Non-Canonical Candidates",
        "",
        "| Role | Relative Path | Classification | Import Readiness | SHA-256 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for role, row in (
        ("management_balance", summary.get("best_management_balance_candidate") or {}),
        ("bank_statement", summary.get("best_bank_statement_candidate") or {}),
    ):
        if not row.get("relative_path"):
            continue
        lines.append(
            f"| `{role}` | `{row['relative_path']}` | `{row['classification']}` | "
            f"`{row['import_readiness']}` | `{row['sha256']}` |"
        )
    lines.extend([
        "",
        "## Classification Counts",
        "",
        "| Classification | Count |",
        "| --- | ---: |",
    ])
    for classification, count in sorted(summary["classification_counts"].items()):
        lines.append(f"| `{classification}` | `{count}` |")
    lines.extend([
        "",
        "## Safety",
        "",
        "- Metadata-only local filesystem discovery.",
        "- Stores file names, paths, sizes, checksums, sheet dimensions, and keyword categories only.",
        "- Does not store raw rows, numeric amounts, partner names, source rows, credentials, or answer bodies.",
        "- Does not create Odoo records, source intakes, profiles, mappings, imports, or journal entries.",
        "- Does not call external services or AI models.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--source-root", type=Path, default=DEFAULT_SOURCE_ROOT)
    parser.add_argument("--json-out", type=Path, default=Path("docs/odoo-armenia-armosphera-tb-gl-file-discovery-latest.json"))
    parser.add_argument("--markdown-out", type=Path, default=Path("docs/odoo-armenia-armosphera-tb-gl-file-discovery-latest.md"))
    args = parser.parse_args()

    root = args.root.resolve()
    report = build_report(root, args.source_root)
    json_out = root / args.json_out
    markdown_out = root / args.markdown_out
    json_out.parent.mkdir(parents=True, exist_ok=True)
    markdown_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown = render_markdown(report)
    markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
