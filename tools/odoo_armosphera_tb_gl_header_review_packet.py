#!/usr/bin/env python3
"""Build a shape-only Armosphera TB/GL header review packet.

This packet is the next step after file discovery. It inspects only candidate
CSV/XLSX headers and temporary-converted legacy XLS headers to decide whether
any local Armosphera file is structurally close enough to enter Odoo's guarded
header/sample preflight lane.

It does not persist workbook cells, row values, numeric amounts, partner names,
converted workbooks, Odoo records, source rows, imports, reports, or journals.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from odoo_external_file_preflight import (
    MODEL_PY,
    analyze_headers,
    load_literal_constant,
)

try:
    from openpyxl import load_workbook
except Exception:  # pragma: no cover - optional local dependency.
    load_workbook = None


SCHEMA_VERSION = "odoo_armenia_armosphera_tb_gl_header_review.v1"
DISCOVERY_JSON = "docs/odoo-armenia-armosphera-tb-gl-file-discovery-latest.json"
SOURCE_FAMILY = "armenian_software"
IMPORT_KINDS = ("trial_balance", "general_ledger")
MAX_HEADER_ROWS_PER_SHEET = 25
MAX_HEADER_COLUMNS = 40
CSV_READ_BYTES = 1024 * 1024
CODEX_SOFFICE = (
    Path.home()
    / ".cache/codex-runtimes/codex-primary-runtime/dependencies/bin/soffice"
)

REVIEW_CLASSIFICATIONS = {
    "accounting_file_candidate",
    "management_balance_workbook",
    "partner_balance_workbook",
    "probable_trial_balance_export",
    "probable_general_ledger_export",
    "legacy_excel_needs_conversion",
}

EXCLUDED_PATH_MARKERS = (
    "personnel documents",
    "ակտ",
    "աշխատավարձ",
    "salary",
    "payroll",
    "պահեստ",
    "warehouse",
    "taxes/",
    "/taxes",
    "հարկեր",
    "շահութահարկ",
    "աահ",
    "vat",
    "bankstatement",
    "accountstatement",
    "depositstatement",
    "creditstatement",
    "leasingstatement",
    "wches",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _resolve_soffice(explicit_path: str | None = None) -> str:
    candidates = [
        explicit_path or "",
        os.environ.get("SOFFICE", ""),
        str(CODEX_SOFFICE) if CODEX_SOFFICE.exists() else "",
        shutil.which("soffice") or "",
        shutil.which("libreoffice") or "",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return candidate
    return ""


def _is_excluded(row: dict) -> tuple[bool, str]:
    rel = str(row.get("relative_path") or "").casefold()
    for marker in EXCLUDED_PATH_MARKERS:
        if marker.casefold() in rel:
            return True, marker
    if row.get("classification") not in REVIEW_CLASSIFICATIONS:
        return True, row.get("classification") or "unsupported_classification"
    return False, ""


def _skipped_row(row: dict, reason: str) -> dict:
    return {
        "relative_path": row.get("relative_path", ""),
        "suffix": str(row.get("suffix") or Path(row.get("relative_path", "")).suffix).casefold(),
        "classification": row.get("classification", ""),
        "skip_reason": reason,
    }


def _select_candidates(discovery: dict, max_files: int | None = None) -> tuple[list[dict], list[dict]]:
    selected = []
    skipped = []
    for row in discovery.get("files") or []:
        excluded, reason = _is_excluded(row)
        if excluded:
            skipped.append(_skipped_row(row, reason))
            continue
        selected.append(row)
    selected = sorted(
        selected,
        key=lambda row: (
            row.get("classification") != "probable_trial_balance_export",
            row.get("classification") != "probable_general_ledger_export",
            row.get("suffix") == ".xls",
            row.get("relative_path", "").casefold(),
        ),
    )
    if max_files is not None and max_files > 0:
        skipped.extend(
            _skipped_row(row, "max_files_limit")
            for row in selected[max_files:]
        )
        selected = selected[:max_files]
    return selected, skipped


def _decode_csv(raw: bytes) -> tuple[str, str]:
    for encoding in ("utf-8-sig", "utf-16", "cp1251"):
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    return "", ""


def _csv_rows(path: Path) -> tuple[str, str, Iterable[tuple[int, int, int, list[object]]]]:
    raw = path.read_bytes()[:CSV_READ_BYTES]
    text, encoding = _decode_csv(raw)
    if not text:
        return "blocked_csv_encoding", "", []
    try:
        delimiter = csv.Sniffer().sniff(text[:4096], delimiters=",;\t").delimiter
    except csv.Error:
        delimiter = ","
    rows = csv.reader(text.splitlines()[:MAX_HEADER_ROWS_PER_SHEET], delimiter=delimiter)
    delimiter_name = {"\t": "tab", ",": "comma", ";": "semicolon"}.get(delimiter, delimiter)
    return (
        f"csv_header_rows_read:{encoding}:{delimiter_name}",
        delimiter_name,
        (
            (1, 0, row_index, list(row)[:MAX_HEADER_COLUMNS])
            for row_index, row in enumerate(rows, start=1)
        ),
    )


def _workbook_rows(path: Path) -> tuple[str, Iterable[tuple[int, int, int, list[object]]], list[dict]]:
    if load_workbook is None:
        return "blocked_openpyxl_unavailable", [], []
    try:
        workbook = load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:
        return f"blocked_xlsx_read_error:{type(exc).__name__}", [], []
    sheet_shapes = []
    rows = []
    for sheet_ordinal, sheet in enumerate(workbook.worksheets, start=1):
        sheet_shapes.append({
            "sheet_ordinal": sheet_ordinal,
            "max_row": int(sheet.max_row or 0),
            "max_column": int(sheet.max_column or 0),
        })
        for row_index, row in enumerate(sheet.iter_rows(values_only=True), start=1):
            if row_index > MAX_HEADER_ROWS_PER_SHEET:
                break
            rows.append((sheet_ordinal, int(sheet.max_row or 0), row_index, list(row)[:MAX_HEADER_COLUMNS]))
    return "xlsx_header_rows_read", rows, sheet_shapes


def _convert_legacy_xls(path: Path, soffice_path: str) -> tuple[str, Path | None, dict, dict]:
    if not soffice_path:
        return "blocked_soffice_unavailable", None, {
            "attempted": False,
            "succeeded": False,
            "error": "soffice_unavailable",
        }, {}
    tmpdir = tempfile.TemporaryDirectory(prefix="odoo_arm_xls_")
    profile = tempfile.TemporaryDirectory(prefix="odoo_arm_soffice_profile_")
    outdir = Path(tmpdir.name)
    cmd = [
        soffice_path,
        "--headless",
        f"-env:UserInstallation=file://{profile.name}",
        "--convert-to",
        "xlsx",
        "--outdir",
        str(outdir),
        str(path),
    ]
    try:
        result = subprocess.run(
            cmd,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=30,
        )
    except Exception as exc:
        tmpdir.cleanup()
        profile.cleanup()
        return f"blocked_legacy_conversion_error:{type(exc).__name__}", None, {
            "attempted": True,
            "succeeded": False,
            "error": type(exc).__name__,
        }, {}
    converted = sorted(outdir.glob("*.xlsx"))
    if result.returncode != 0 or not converted:
        tmpdir.cleanup()
        profile.cleanup()
        return "blocked_legacy_conversion_failed", None, {
            "attempted": True,
            "succeeded": False,
            "returncode": result.returncode,
            "stdout_len": len(result.stdout or ""),
            "stderr_len": len(result.stderr or ""),
        }, {}
    converted_path = converted[0]
    return "legacy_xls_converted_to_temp_xlsx", converted_path, {
        "attempted": True,
        "succeeded": True,
        "returncode": result.returncode,
        "stdout_len": len(result.stdout or ""),
        "stderr_len": len(result.stderr or ""),
    }, {
        "tmpdir": tmpdir,
        "profile": profile,
    }


def _cleanup_temp_converted(cleanup_refs: dict) -> None:
    tmpdir = cleanup_refs.get("tmpdir")
    profile = cleanup_refs.get("profile")
    if tmpdir is not None:
        tmpdir.cleanup()
    if profile is not None:
        profile.cleanup()


def _row_has_text(row: list[object]) -> bool:
    return any(str(value or "").strip() for value in row)


def _candidate_summary(analysis: dict, sheet_ordinal: int, row_index: int) -> dict:
    matched_fields = [
        match["matched_fields"][0]
        for match in analysis.get("header_matches") or []
        if match.get("matched_fields")
    ]
    matched_fields = sorted(set(matched_fields))
    return {
        "import_kind": analysis["import_kind"],
        "sheet_ordinal": sheet_ordinal,
        "header_row_index": row_index,
        "header_count": analysis["header_count"],
        "expected_field_count": analysis["expected_field_count"],
        "matched_field_count": analysis["matched_field_count"],
        "matched_fields": matched_fields,
        "missing_field_count": len(analysis.get("missing_fields") or []),
        "missing_required_fields": analysis.get("missing_required_fields") or [],
        "unknown_header_count": len(analysis.get("unknown_headers") or []),
        "amount_group_matched": bool(analysis.get("amount_group_matched")),
        "wizard_parse_ready": bool(analysis.get("wizard_parse_ready")),
        "full_statement_ready": bool(analysis.get("full_statement_ready")),
        "headers_stored": False,
        "row_values_stored": False,
    }


def _score(candidate: dict) -> tuple[int, int, int, int, int]:
    return (
        1 if candidate["full_statement_ready"] else 0,
        1 if candidate["wizard_parse_ready"] else 0,
        candidate["matched_field_count"],
        1 if candidate["amount_group_matched"] else 0,
        -candidate["missing_field_count"],
    )


def _best_header_candidates(
    rows: Iterable[tuple[int, int, int, list[object]]],
    base_aliases: dict,
    family_aliases: dict,
) -> dict:
    best = {kind: None for kind in IMPORT_KINDS}
    reviewed_rows = 0
    non_empty_rows = 0
    for sheet_ordinal, _sheet_max_row, row_index, row_values in rows:
        reviewed_rows += 1
        if not _row_has_text(row_values):
            continue
        non_empty_rows += 1
        headers = [str(value or "").strip() for value in row_values]
        for import_kind in IMPORT_KINDS:
            analysis = analyze_headers(
                headers,
                base_aliases,
                family_aliases,
                SOURCE_FAMILY,
                import_kind,
            )
            candidate = _candidate_summary(analysis, sheet_ordinal, row_index)
            current = best[import_kind]
            if current is None or _score(candidate) > _score(current):
                best[import_kind] = candidate
    return {
        "reviewed_header_row_count": reviewed_rows,
        "reviewed_non_empty_header_row_count": non_empty_rows,
        "best": best,
    }


def _review_file(row: dict, source_root: Path, base_aliases: dict, family_aliases: dict, soffice_path: str) -> dict:
    path = source_root / row["relative_path"]
    suffix = str(row.get("suffix") or path.suffix).casefold()
    conversion = {
        "attempted": False,
        "succeeded": False,
    }
    sheet_shapes = []
    delimiter = ""
    converted_path = None
    cleanup_refs = {}
    if suffix == ".csv":
        read_status, delimiter, rows = _csv_rows(path)
    elif suffix == ".xlsx":
        read_status, rows, sheet_shapes = _workbook_rows(path)
    elif suffix == ".xls":
        read_status, converted_path, conversion, cleanup_refs = _convert_legacy_xls(path, soffice_path)
        if converted_path:
            converted_status, rows, sheet_shapes = _workbook_rows(converted_path)
            read_status = f"{read_status};{converted_status}"
        else:
            rows = []
    else:
        read_status = "blocked_unsupported_suffix"
        rows = []
    try:
        header_result = _best_header_candidates(rows, base_aliases, family_aliases)
    finally:
        _cleanup_temp_converted(cleanup_refs)

    best = header_result["best"]
    best_tb = best["trial_balance"] or {}
    best_gl = best["general_ledger"] or {}
    return {
        "relative_path": row.get("relative_path", ""),
        "suffix": suffix,
        "sha256": row.get("sha256", ""),
        "classification": row.get("classification", ""),
        "discovery_import_readiness": row.get("import_readiness", ""),
        "read_status": read_status,
        "delimiter": delimiter,
        "sheet_count": len(sheet_shapes),
        "sheet_shapes": sheet_shapes,
        "legacy_conversion": conversion,
        "reviewed_header_row_count": header_result["reviewed_header_row_count"],
        "reviewed_non_empty_header_row_count": header_result["reviewed_non_empty_header_row_count"],
        "best_trial_balance_header": best_tb,
        "best_general_ledger_header": best_gl,
        "trial_balance_wizard_parse_ready": bool(best_tb.get("wizard_parse_ready")),
        "general_ledger_wizard_parse_ready": bool(best_gl.get("wizard_parse_ready")),
        "trial_balance_full_statement_ready": bool(best_tb.get("full_statement_ready")),
        "general_ledger_full_statement_ready": bool(best_gl.get("full_statement_ready")),
        "allowed_for_header_preflight": bool(
            best_tb.get("wizard_parse_ready") or best_gl.get("wizard_parse_ready")
        ),
        "allowed_for_sample_preflight": False,
        "allowed_for_import": False,
        "allowed_for_report_publication": False,
        "headers_stored": False,
        "source_rows_stored": False,
        "numeric_amounts_stored": False,
    }


def _compact_candidate(row: dict, kind: str) -> dict:
    header = row.get(f"best_{kind}_header") or {}
    if not header:
        return {}
    return {
        "relative_path": row.get("relative_path", ""),
        "suffix": row.get("suffix", ""),
        "sha256": row.get("sha256", ""),
        "classification": row.get("classification", ""),
        "read_status": row.get("read_status", ""),
        "sheet_ordinal": header.get("sheet_ordinal", 0),
        "header_row_index": header.get("header_row_index", 0),
        "matched_field_count": header.get("matched_field_count", 0),
        "missing_field_count": header.get("missing_field_count", 0),
        "missing_required_fields": header.get("missing_required_fields") or [],
        "amount_group_matched": bool(header.get("amount_group_matched")),
        "wizard_parse_ready": bool(header.get("wizard_parse_ready")),
        "full_statement_ready": bool(header.get("full_statement_ready")),
        "headers_stored": False,
        "row_values_stored": False,
    }


def _best_file(rows: list[dict], kind: str) -> dict:
    candidates = [
        row for row in rows
        if row.get(f"best_{kind}_header")
    ]
    if not candidates:
        return {}
    return _compact_candidate(
        sorted(
            candidates,
            key=lambda row: _score(row[f"best_{kind}_header"]),
            reverse=True,
        )[0],
        kind,
    )


def _is_legacy_xls(row: dict) -> bool:
    suffix = str(row.get("suffix") or Path(row.get("relative_path", "")).suffix).casefold()
    return suffix == ".xls"


def _reason_counts(rows: list[dict]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in rows:
        reason = str(row.get("skip_reason") or "unspecified")
        counts[reason] = counts.get(reason, 0) + 1
    return dict(sorted(counts.items()))


def build_packet(root: Path, soffice_path: str | None = None, max_files: int | None = None) -> dict:
    discovery = read_json(root / DISCOVERY_JSON)
    source_root = Path(discovery.get("source_root") or "")
    base_aliases = load_literal_constant(root / MODEL_PY, "BASE_COLUMN_ALIASES")
    family_aliases = load_literal_constant(root / MODEL_PY, "SOURCE_FAMILY_COLUMN_ALIASES")
    selected, skipped = _select_candidates(discovery, max_files=max_files)
    resolved_soffice = _resolve_soffice(soffice_path)

    reviewed = []
    for row in selected:
        reviewed.append(_review_file(row, source_root, base_aliases, family_aliases, resolved_soffice))

    tb_wizard = [row for row in reviewed if row["trial_balance_wizard_parse_ready"]]
    gl_wizard = [row for row in reviewed if row["general_ledger_wizard_parse_ready"]]
    tb_full = [row for row in reviewed if row["trial_balance_full_statement_ready"]]
    gl_full = [row for row in reviewed if row["general_ledger_full_statement_ready"]]
    discovery_files = discovery.get("files") or []
    legacy_files = [row for row in discovery_files if _is_legacy_xls(row)]
    selected_legacy = [row for row in selected if _is_legacy_xls(row)]
    reviewed_legacy = [row for row in reviewed if _is_legacy_xls(row)]
    skipped_legacy = [row for row in skipped if _is_legacy_xls(row)]
    legacy_coverage_complete = len(legacy_files) == len(selected_legacy) + len(skipped_legacy)
    status = (
        "canonical_header_pair_candidates_found"
        if tb_full and gl_full
        else "candidate_headers_need_bounded_sample_preflight"
        if tb_wizard or gl_wizard
        else "no_canonical_tb_gl_headers_found"
    )
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": _now(),
        "discovery_path": DISCOVERY_JSON,
        "source_root": str(source_root),
        "source_root_exists": bool(source_root.exists()),
        "source_family": SOURCE_FAMILY,
        "header_review_status": status,
        "summary": {
            "discovery_candidate_file_count": int((discovery.get("summary") or {}).get("candidate_file_count") or 0),
            "selected_file_count": len(selected),
            "skipped_file_count": len(skipped),
            "reviewed_file_count": len(reviewed),
            "legacy_xls_file_count": len(legacy_files),
            "legacy_xls_selected_file_count": len(selected_legacy),
            "legacy_xls_reviewed_file_count": len(reviewed_legacy),
            "legacy_xls_skipped_file_count": len(skipped_legacy),
            "legacy_xls_unreviewed_unskipped_count": max(
                len(legacy_files) - len(selected_legacy) - len(skipped_legacy),
                0,
            ),
            "legacy_xls_coverage_complete": legacy_coverage_complete,
            "legacy_conversion_attempted_count": sum(1 for row in reviewed if row["legacy_conversion"].get("attempted")),
            "legacy_conversion_success_count": sum(1 for row in reviewed if row["legacy_conversion"].get("succeeded")),
            "legacy_xls_conversion_attempted_count": sum(
                1 for row in reviewed_legacy if row["legacy_conversion"].get("attempted")
            ),
            "legacy_xls_conversion_success_count": sum(
                1 for row in reviewed_legacy if row["legacy_conversion"].get("succeeded")
            ),
            "readable_header_file_count": sum(1 for row in reviewed if "read" in row["read_status"]),
            "skipped_reason_counts": _reason_counts(skipped),
            "legacy_xls_skipped_reason_counts": _reason_counts(skipped_legacy),
            "trial_balance_wizard_parse_ready_count": len(tb_wizard),
            "general_ledger_wizard_parse_ready_count": len(gl_wizard),
            "trial_balance_full_statement_ready_count": len(tb_full),
            "general_ledger_full_statement_ready_count": len(gl_full),
            "canonical_header_pair_ready": bool(tb_full and gl_full),
            "any_header_preflight_candidate": bool(tb_wizard or gl_wizard),
            "can_import_now": False,
            "can_clear_freshness_gate": False,
        },
        "best_trial_balance_candidate": _best_file(reviewed, "trial_balance"),
        "best_general_ledger_candidate": _best_file(reviewed, "general_ledger"),
        "reviewed_files": reviewed,
        "skipped_files": skipped,
        "next_steps": [
            "If a header candidate exists, run Odoo header preflight on the private file without storing rows in git.",
            "Run bounded sample preflight only after header preflight is clean.",
            "Do not import, confirm, publish, or clear freshness until full TB/GL sample preflight and mapping review pass.",
            "If no candidate exists, export canonical trial balance and general ledger CSV files from the source accounting software.",
        ],
        "safety": {
            "shape_only": True,
            "local_filesystem_only": True,
            "opens_private_source_files_for_header_shape": True,
            "temporary_legacy_conversion_only": True,
            "deletes_converted_legacy_files": True,
            "stores_header_values": False,
            "stores_raw_rows": False,
            "stores_numeric_amounts": False,
            "stores_partner_names": False,
            "stores_credentials": False,
            "creates_odoo_records": False,
            "creates_source_intake": False,
            "approves_source_intake": False,
            "creates_source_profile": False,
            "creates_mappings": False,
            "imports_files": False,
            "imports_source_rows": False,
            "runs_sample_preflight": False,
            "confirms_batches": False,
            "publishes_reports": False,
            "posts_journals": False,
            "calls_external_services": False,
            "runs_model_calls": False,
            "clears_external_freshness_gate": False,
            "production_ready": False,
        },
    }


def render_markdown(packet: dict) -> str:
    summary = packet["summary"]
    lines = [
        "# Odoo Armenia Armosphera TB/GL Header Review",
        "",
        f"Generated: `{packet['generated_at']}`",
        f"Schema: `{packet['schema']}`",
        f"Status: `{packet['header_review_status']}`",
        f"Source root exists: `{str(packet['source_root_exists']).lower()}`",
        f"Selected files: `{summary['selected_file_count']}`",
        f"Reviewed files: `{summary['reviewed_file_count']}`",
        f"Legacy XLS coverage: `{summary['legacy_xls_reviewed_file_count']}` reviewed, "
        f"`{summary['legacy_xls_skipped_file_count']}` skipped, "
        f"`{summary['legacy_xls_unreviewed_unskipped_count']}` unaccounted "
        f"of `{summary['legacy_xls_file_count']}`",
        f"Legacy conversions: `{summary['legacy_conversion_success_count']}` / `{summary['legacy_conversion_attempted_count']}`",
        f"Trial-balance wizard-ready headers: `{summary['trial_balance_wizard_parse_ready_count']}`",
        f"General-ledger wizard-ready headers: `{summary['general_ledger_wizard_parse_ready_count']}`",
        f"Full TB/GL header candidates: `{summary['trial_balance_full_statement_ready_count']}` / `{summary['general_ledger_full_statement_ready_count']}`",
        f"Can import now: `{str(summary['can_import_now']).lower()}`",
        f"Can clear freshness gate: `{str(summary['can_clear_freshness_gate']).lower()}`",
        "",
        "## Best Candidates",
        "",
        "| Role | Relative Path | Matched Fields | Missing Fields | Wizard Ready | Full Statement Ready |",
        "| --- | --- | ---: | ---: | --- | --- |",
    ]
    for role, candidate in (
        ("trial_balance", packet.get("best_trial_balance_candidate") or {}),
        ("general_ledger", packet.get("best_general_ledger_candidate") or {}),
    ):
        if not candidate:
            lines.append(f"| `{role}` | `none` | `0` | `0` | `false` | `false` |")
            continue
        lines.append(
            f"| `{role}` | `{candidate['relative_path']}` | `{candidate['matched_field_count']}` | "
            f"`{candidate['missing_field_count']}` | `{str(candidate['wizard_parse_ready']).lower()}` | "
            f"`{str(candidate['full_statement_ready']).lower()}` |"
        )
    lines.extend([
        "",
        "## Reviewed File Summary",
        "",
        "| Relative Path | Status | TB Matched | GL Matched | Header Candidate |",
        "| --- | --- | ---: | ---: | --- |",
    ])
    for row in packet["reviewed_files"]:
        tb = (row.get("best_trial_balance_header") or {}).get("matched_field_count", 0)
        gl = (row.get("best_general_ledger_header") or {}).get("matched_field_count", 0)
        lines.append(
            f"| `{row['relative_path']}` | `{row['read_status']}` | `{tb}` | `{gl}` | "
            f"`{str(row['allowed_for_header_preflight']).lower()}` |"
        )
    lines.extend([
        "",
        "## Skipped Legacy XLS Coverage",
        "",
        "| Skip Reason | Count |",
        "| --- | ---: |",
    ])
    for reason, count in (summary.get("legacy_xls_skipped_reason_counts") or {}).items():
        lines.append(f"| `{reason}` | `{count}` |")
    lines.extend([
        "",
        "## Safety",
        "",
        "- Shape-only local filesystem review.",
        "- Header values, source rows, numeric amounts, partner names, and converted legacy files are not stored.",
        "- Legacy `.xls` files are converted only in a temporary directory and deleted immediately.",
        "- Does not create Odoo records, source intakes, profiles, mappings, imports, report rows, journals, filings, external calls, or model calls.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--soffice-path", default=None)
    parser.add_argument("--max-files", type=int, default=0)
    parser.add_argument("--json-out", type=Path, default=Path("docs/odoo-armenia-armosphera-tb-gl-header-review-latest.json"))
    parser.add_argument("--markdown-out", type=Path, default=Path("docs/odoo-armenia-armosphera-tb-gl-header-review-latest.md"))
    args = parser.parse_args()

    root = args.root.resolve()
    max_files = args.max_files if args.max_files and args.max_files > 0 else None
    packet = build_packet(root, soffice_path=args.soffice_path, max_files=max_files)
    json_out = root / args.json_out
    markdown_out = root / args.markdown_out
    json_out.parent.mkdir(parents=True, exist_ok=True)
    markdown_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(packet, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown = render_markdown(packet)
    markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
