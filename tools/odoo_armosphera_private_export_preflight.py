#!/usr/bin/env python3
"""Build a no-row Armosphera private TB/GL export preflight receipt.

The default receipt is a public, pending handoff: it proves the canonical
export request is ready and records that no private files were supplied yet.
When private trial-balance and general-ledger CSV paths are supplied, this tool
checks headers and a bounded in-memory row sample, then discards row values.

It never creates Odoo records, imports source rows, publishes reports, clears
freshness, posts journals, calls external services, or calls AI models.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from odoo_external_file_preflight import (
    MODEL_PY,
    analyze_headers,
    load_literal_constant,
    merged_aliases,
    normalize_header,
)


SCHEMA_VERSION = "odoo_armenia_armosphera_private_export_preflight.v1"
CANONICAL_EXPORT_REQUEST_JSON = "docs/odoo-armenia-armosphera-canonical-export-request-latest.json"
DATASET_OWNER = "Armosphera LLC"
SOURCE_FAMILY = "armenian_software"
IMPORT_KINDS = ("trial_balance", "general_ledger")
DEFAULT_SAMPLE_ROW_LIMIT = 25
MAX_SAMPLE_ROW_LIMIT = 200
PRIVATE_EVIDENCE_LOCATION = "private/armosphera-llc-tb-gl/"
PRIVATE_PREFLIGHT_COMMAND_TEMPLATE = (
    'python3 tools/odoo_armosphera_private_export_preflight.py --root "$ODOO_ARMENIA_ROOT" '
    '--trial-balance-file "$PRIVATE_TB_CSV" --general-ledger-file "$PRIVATE_GL_CSV" '
    '--period-start YYYY-MM-DD --period-end YYYY-MM-DD '
    '--json-out "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.json" '
    '--markdown-out "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.md"'
)
PRIVATE_AUTO_DETECT_PREFLIGHT_COMMAND_TEMPLATE = (
    'python3 tools/odoo_armosphera_private_export_preflight.py --root "$ODOO_ARMENIA_ROOT" '
    "--auto-detect-private-pair --period-start YYYY-MM-DD --period-end YYYY-MM-DD "
    '--json-out "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.json" '
    '--markdown-out "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.md"'
)
PRIVATE_EVIDENCE_DIRECTORY_COMMAND = 'mkdir -p "$ODOO_ARMENIA_ROOT/private/armosphera-llc-tb-gl"'


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _decode_content(content: bytes) -> tuple[str, str]:
    for encoding in ("utf-8-sig", "utf-16", "cp1251"):
        try:
            return content.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    return "", ""


def _get_delimiter(text: str, preferred: str = "auto") -> tuple[str, str]:
    delimiters = {
        "comma": ",",
        "semicolon": ";",
        "tab": "\t",
    }
    if preferred in delimiters:
        return delimiters[preferred], preferred
    try:
        delimiter = csv.Sniffer().sniff(text[:4096], delimiters=",;\t").delimiter
    except csv.Error:
        delimiter = ","
    return delimiter, {"\t": "tab", ",": "comma", ";": "semicolon"}.get(delimiter, delimiter)


def _header_summary(analysis: dict) -> dict:
    return {
        "status": analysis.get("status"),
        "header_count": int(analysis.get("header_count") or 0),
        "expected_field_count": int(analysis.get("expected_field_count") or 0),
        "matched_field_count": int(analysis.get("matched_field_count") or 0),
        "missing_fields": analysis.get("missing_fields") or [],
        "missing_required_fields": analysis.get("missing_required_fields") or [],
        "unknown_header_count": len(analysis.get("unknown_headers") or []),
        "alias_ambiguous_header_count": len(analysis.get("alias_ambiguous_headers") or []),
        "ambiguous_header_count": len(analysis.get("ambiguous_headers") or []),
        "amount_group_matched": bool(analysis.get("amount_group_matched")),
        "wizard_parse_ready": bool(analysis.get("wizard_parse_ready")),
        "full_statement_ready": bool(analysis.get("full_statement_ready")),
    }


def _gitignore_covers_private_location(root: Path) -> bool:
    gitignore = root / ".gitignore"
    if not gitignore.exists():
        return False
    lines = [
        line.strip()
        for line in gitignore.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    return "/private/" in lines or "private/" in lines or "private/*" in lines


def _file_name_pattern_regex(pattern: str) -> re.Pattern:
    escaped = re.escape(pattern or "")
    escaped = escaped.replace("YYYY\\-MM\\-DD", r"\d{4}-\d{2}-\d{2}")
    return re.compile(f"^{escaped}$", re.IGNORECASE)


def _private_evidence_directory_status(root: Path, canonical_request: dict) -> dict:
    directory = root / PRIVATE_EVIDENCE_LOCATION
    exists = directory.exists()
    is_directory = directory.is_dir() if exists else False
    top_level_file_count = 0
    candidate_counts = {import_kind: 0 for import_kind in IMPORT_KINDS}
    if is_directory:
        patterns = {
            import_kind: _file_name_pattern_regex(
                (canonical_request.get(import_kind) or {}).get("file_name_pattern", "")
            )
            for import_kind in IMPORT_KINDS
        }
        for child in directory.iterdir():
            if not child.is_file():
                continue
            top_level_file_count += 1
            for import_kind, pattern in patterns.items():
                if pattern.match(child.name):
                    candidate_counts[import_kind] += 1

    pair_candidate_ready = all(candidate_counts[import_kind] > 0 for import_kind in IMPORT_KINDS)
    if not exists:
        status = "missing_private_evidence_directory"
        next_action_code = "create_private_evidence_directory"
    elif not is_directory:
        status = "blocked_private_evidence_location_not_directory"
        next_action_code = "replace_private_evidence_location_with_directory"
    elif pair_candidate_ready:
        status = "canonical_pair_candidates_present"
        next_action_code = "run_private_preflight_with_explicit_paths"
    else:
        status = "waiting_for_canonical_pair_files"
        next_action_code = "place_canonical_private_exports"

    return {
        "location": PRIVATE_EVIDENCE_LOCATION,
        "location_is_gitignored": _gitignore_covers_private_location(root),
        "directory_exists": bool(exists),
        "directory_is_directory": bool(is_directory),
        "top_level_file_count": top_level_file_count,
        "canonical_trial_balance_candidate_count": candidate_counts["trial_balance"],
        "canonical_general_ledger_candidate_count": candidate_counts["general_ledger"],
        "canonical_pair_candidate_ready": bool(pair_candidate_ready),
        "status": status,
        "next_action_code": next_action_code,
        "create_directory_command": PRIVATE_EVIDENCE_DIRECTORY_COMMAND,
        "stores_directory_path": False,
        "stores_file_names": False,
        "stores_file_hashes": False,
        "reads_file_bodies": False,
        "stores_source_rows": False,
        "stores_row_values": False,
        "stores_numeric_totals": False,
        "stores_partner_names": False,
    }


def _canonical_candidate_paths(root: Path, canonical_request: dict) -> tuple[Path, dict[str, list[Path]]]:
    directory = root / PRIVATE_EVIDENCE_LOCATION
    candidates = {import_kind: [] for import_kind in IMPORT_KINDS}
    if not directory.exists() or not directory.is_dir():
        return directory, candidates
    patterns = {
        import_kind: _file_name_pattern_regex(
            (canonical_request.get(import_kind) or {}).get("file_name_pattern", "")
        )
        for import_kind in IMPORT_KINDS
    }
    for child in sorted(directory.iterdir(), key=lambda item: item.name.casefold()):
        if not child.is_file():
            continue
        for import_kind, pattern in patterns.items():
            if pattern.match(child.name):
                candidates[import_kind].append(child)
    return directory, candidates


def _auto_detect_private_pair(
    root: Path,
    canonical_request: dict,
    enabled: bool,
) -> tuple[dict[str, Path | None], dict]:
    directory, candidates = _canonical_candidate_paths(root, canonical_request)
    candidate_counts = {
        import_kind: len(paths)
        for import_kind, paths in candidates.items()
    }
    result = {
        "enabled": bool(enabled),
        "location": PRIVATE_EVIDENCE_LOCATION,
        "directory_exists": directory.exists(),
        "directory_is_directory": directory.is_dir() if directory.exists() else False,
        "candidate_counts": candidate_counts,
        "selected_file_count": 0,
        "status": "disabled",
        "next_action_code": "use_explicit_paths_or_enable_auto_detect",
        "stores_selected_file_names": False,
        "stores_selected_full_paths": False,
        "stores_selected_file_hashes": False,
        "stores_source_rows": False,
        "stores_row_values": False,
        "stores_numeric_totals": False,
        "stores_partner_names": False,
    }
    files: dict[str, Path | None] = {import_kind: None for import_kind in IMPORT_KINDS}
    if not enabled:
        return files, result
    if not directory.exists():
        result.update({
            "status": "missing_private_evidence_directory",
            "next_action_code": "create_private_evidence_directory",
        })
        return files, result
    if not directory.is_dir():
        result.update({
            "status": "blocked_private_evidence_location_not_directory",
            "next_action_code": "replace_private_evidence_location_with_directory",
        })
        return files, result

    missing = [import_kind for import_kind, count in candidate_counts.items() if count == 0]
    ambiguous = [import_kind for import_kind, count in candidate_counts.items() if count > 1]
    if missing:
        result.update({
            "status": "waiting_for_canonical_pair_files",
            "next_action_code": "place_canonical_private_exports",
            "missing_import_kinds": missing,
        })
        return files, result
    if ambiguous:
        result.update({
            "status": "blocked_ambiguous_canonical_pair_candidates",
            "next_action_code": "leave_exactly_one_canonical_file_per_kind",
            "ambiguous_import_kinds": ambiguous,
        })
        return files, result

    files = {
        import_kind: paths[0]
        for import_kind, paths in candidates.items()
    }
    result.update({
        "status": "canonical_pair_auto_detected",
        "next_action_code": "run_private_preflight",
        "selected_file_count": len(files),
        "stores_selected_file_names": True,
    })
    return files, result


def _candidate_headers(aliases_by_field: dict, *fields: str) -> list[str]:
    headers = []
    for field in fields:
        headers.append(field)
        headers.extend(aliases_by_field.get(field, []))
    return headers


def _get_value(row: dict, aliases_by_field: dict, *fields: str) -> str:
    normalized_row = {
        normalize_header(key): value
        for key, value in row.items()
        if key is not None
    }
    seen = set()
    for candidate in _candidate_headers(aliases_by_field, *fields):
        normalized = normalize_header(candidate)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        value = normalized_row.get(normalized)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def _parse_amount(value: str) -> Decimal:
    if not value:
        return Decimal("0")
    cleaned = str(value).strip().replace("\xa0", "").replace(" ", "")
    if "," in cleaned and "." not in cleaned:
        cleaned = cleaned.replace(",", ".")
    elif "," in cleaned and "." in cleaned:
        cleaned = cleaned.replace(",", "")
    cleaned = re.sub(r"[^0-9.\-]", "", cleaned)
    if cleaned in ("", "-", ".", "-."):
        return Decimal("0")
    return Decimal(cleaned)


def _parse_date(value: str):
    if not value:
        return None
    cleaned = str(value).strip()
    for date_format in ("%Y-%m-%d", "%Y/%m/%d", "%d.%m.%Y", "%d/%m/%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(cleaned, date_format).date()
        except ValueError:
            continue
    return None


def _validate_trial_balance_row(row: dict, row_number: int, aliases_by_field: dict) -> tuple[Decimal, Decimal, str]:
    if not _get_value(row, aliases_by_field, "account_code"):
        return Decimal("0"), Decimal("0"), "missing_account_code"
    try:
        period_debit = _parse_amount(_get_value(row, aliases_by_field, "period_debit"))
        period_credit = _parse_amount(_get_value(row, aliases_by_field, "period_credit"))
        closing_debit = _parse_amount(_get_value(row, aliases_by_field, "closing_debit"))
        closing_credit = _parse_amount(_get_value(row, aliases_by_field, "closing_credit"))
    except InvalidOperation:
        return Decimal("0"), Decimal("0"), "amount_parse_error"
    if not any((period_debit, period_credit, closing_debit, closing_credit)):
        return Decimal("0"), Decimal("0"), "missing_debit_or_credit_amount"
    if period_debit or period_credit:
        return period_debit, period_credit, ""
    return closing_debit, closing_credit, ""


def _validate_general_ledger_row(
    row: dict,
    row_number: int,
    aliases_by_field: dict,
    period_start,
    period_end,
) -> tuple[Decimal, Decimal, tuple | None, str]:
    if not _get_value(row, aliases_by_field, "account_code"):
        return Decimal("0"), Decimal("0"), None, "missing_account_code"
    posting_date = _parse_date(_get_value(row, aliases_by_field, "posting_date"))
    if not posting_date:
        return Decimal("0"), Decimal("0"), None, "missing_or_invalid_posting_date"
    if period_start and period_end and (posting_date < period_start or posting_date > period_end):
        return Decimal("0"), Decimal("0"), None, "posting_date_outside_period"
    document_ref = _get_value(row, aliases_by_field, "document_ref")
    entry_ref = _get_value(row, aliases_by_field, "entry_ref")
    effective_document_ref = document_ref or entry_ref
    if not effective_document_ref:
        return Decimal("0"), Decimal("0"), None, "missing_document_ref"
    try:
        debit = _parse_amount(_get_value(row, aliases_by_field, "debit"))
        credit = _parse_amount(_get_value(row, aliases_by_field, "credit"))
    except InvalidOperation:
        return Decimal("0"), Decimal("0"), None, "amount_parse_error"
    if not debit and not credit:
        return Decimal("0"), Decimal("0"), None, "missing_debit_or_credit_amount"
    if debit and credit:
        return Decimal("0"), Decimal("0"), None, "both_debit_and_credit_amounts"
    document_key = (
        entry_ref or effective_document_ref,
        effective_document_ref,
        posting_date.isoformat(),
        _get_value(row, aliases_by_field, "partner_ref") or "",
    )
    return debit, credit, document_key, ""


def _sample_preflight(
    text: str,
    delimiter: str,
    import_kind: str,
    aliases_by_field: dict,
    period_start: str,
    period_end: str,
    sample_row_limit: int,
) -> dict:
    if sample_row_limit < 1 or sample_row_limit > MAX_SAMPLE_ROW_LIMIT:
        return {
            "status": "blocked",
            "data_row_count": 0,
            "sampled_row_count": 0,
            "sample_row_limit": sample_row_limit,
            "sample_complete": False,
            "error_count": 1,
            "warning_count": 0,
            "parse_ready": False,
            "balance_ready": False,
            "balance_difference_is_zero": False,
            "gl_document_group_count": 0,
            "gl_unbalanced_document_count": 0,
            "errors": ["invalid_sample_row_limit"],
            "warnings": [],
        }

    parsed_start = _parse_date(period_start) if period_start else None
    parsed_end = _parse_date(period_end) if period_end else None
    if import_kind == "general_ledger" and (not parsed_start or not parsed_end):
        return {
            "status": "blocked",
            "data_row_count": 0,
            "sampled_row_count": 0,
            "sample_row_limit": sample_row_limit,
            "sample_complete": False,
            "error_count": 1,
            "warning_count": 0,
            "parse_ready": False,
            "balance_ready": False,
            "balance_difference_is_zero": False,
            "gl_document_group_count": 0,
            "gl_unbalanced_document_count": 0,
            "errors": ["period_start_and_period_end_required_for_general_ledger"],
            "warnings": [],
        }
    if parsed_start and parsed_end and parsed_start > parsed_end:
        return {
            "status": "blocked",
            "data_row_count": 0,
            "sampled_row_count": 0,
            "sample_row_limit": sample_row_limit,
            "sample_complete": False,
            "error_count": 1,
            "warning_count": 0,
            "parse_ready": False,
            "balance_ready": False,
            "balance_difference_is_zero": False,
            "gl_document_group_count": 0,
            "gl_unbalanced_document_count": 0,
            "errors": ["period_start_after_period_end"],
            "warnings": [],
        }

    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    total_rows = 0
    sampled_rows = 0
    errors = []
    warnings = []
    total_debit = Decimal("0")
    total_credit = Decimal("0")
    gl_document_groups = {}

    for row in reader:
        if not any((value or "").strip() for value in row.values()):
            continue
        total_rows += 1
        if sampled_rows >= sample_row_limit:
            continue
        sampled_rows += 1
        if import_kind == "trial_balance":
            debit, credit, error = _validate_trial_balance_row(row, total_rows, aliases_by_field)
            document_key = None
        else:
            debit, credit, document_key, error = _validate_general_ledger_row(
                row,
                total_rows,
                aliases_by_field,
                parsed_start,
                parsed_end,
            )
        if error:
            errors.append(f"row_{total_rows}_{error}")
            continue
        total_debit += debit
        total_credit += credit
        if document_key:
            amounts = gl_document_groups.setdefault(document_key, {"debit": Decimal("0"), "credit": Decimal("0")})
            amounts["debit"] += debit
            amounts["credit"] += credit

    sample_complete = total_rows == sampled_rows
    if total_rows > sampled_rows:
        warnings.append("sample_truncated_to_row_limit")
    if not total_rows:
        errors.append("no_non_empty_data_rows")

    balance_difference = total_debit - total_credit
    gl_unbalanced = 0
    if import_kind == "general_ledger":
        gl_unbalanced = sum(1 for amounts in gl_document_groups.values() if amounts["debit"] != amounts["credit"])
        if gl_unbalanced and sample_complete:
            errors.append("unbalanced_general_ledger_document_groups")
        elif gl_unbalanced:
            warnings.append("partial_sample_contains_unbalanced_document_groups")
    elif balance_difference and sample_complete:
        errors.append("trial_balance_sample_does_not_balance")
    elif balance_difference:
        warnings.append("partial_trial_balance_sample_does_not_balance")

    parse_ready = total_rows > 0 and not errors
    balance_ready = not errors
    return {
        "status": "ready" if parse_ready and balance_ready else "blocked",
        "data_row_count": total_rows,
        "sampled_row_count": sampled_rows,
        "sample_row_limit": sample_row_limit,
        "sample_complete": sample_complete,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "parse_ready": parse_ready,
        "balance_ready": balance_ready,
        "balance_difference_is_zero": balance_difference == 0,
        "gl_document_group_count": len(gl_document_groups),
        "gl_unbalanced_document_count": gl_unbalanced,
        "errors": errors,
        "warnings": warnings,
    }


def _analyze_private_file(
    root: Path,
    file_path: Path | None,
    import_kind: str,
    base_aliases: dict,
    family_aliases: dict,
    period_start: str,
    period_end: str,
    delimiter: str,
    sample_row_limit: int,
    include_private_file_hash: bool,
) -> dict:
    if not file_path:
        return {
            "supplied": False,
            "status": "pending_private_export",
            "file_metadata": {
                "stored_full_path": False,
                "stored_file_name": False,
                "stored_file_hash": False,
            },
            "header_preflight": {
                "status": "pending",
                "wizard_parse_ready": False,
                "full_statement_ready": False,
            },
            "sample_preflight": {
                "status": "pending",
                "parse_ready": False,
                "balance_ready": False,
            },
        }

    resolved = file_path.expanduser()
    metadata = {
        "stored_full_path": False,
        "stored_file_name": True,
        "stored_file_hash": bool(include_private_file_hash),
        "file_name": resolved.name,
        "suffix": resolved.suffix.casefold(),
        "exists": resolved.exists(),
        "is_file": resolved.is_file() if resolved.exists() else False,
    }
    if include_private_file_hash and resolved.exists() and resolved.is_file():
        metadata["sha256"] = hashlib.sha256(resolved.read_bytes()).hexdigest()
    if not resolved.exists() or not resolved.is_file():
        return {
            "supplied": True,
            "status": "blocked_private_file_missing",
            "file_metadata": metadata,
            "header_preflight": {
                "status": "blocked",
                "wizard_parse_ready": False,
                "full_statement_ready": False,
                "missing_reason": "private_file_missing",
            },
            "sample_preflight": {
                "status": "blocked",
                "parse_ready": False,
                "balance_ready": False,
                "missing_reason": "private_file_missing",
            },
        }

    content = resolved.read_bytes()
    text, encoding = _decode_content(content)
    metadata["encoding_detected"] = encoding or "unsupported"
    if not text:
        return {
            "supplied": True,
            "status": "blocked_private_file_encoding",
            "file_metadata": metadata,
            "header_preflight": {
                "status": "blocked",
                "wizard_parse_ready": False,
                "full_statement_ready": False,
                "missing_reason": "unsupported_encoding",
            },
            "sample_preflight": {
                "status": "blocked",
                "parse_ready": False,
                "balance_ready": False,
                "missing_reason": "unsupported_encoding",
            },
        }

    delimiter_char, delimiter_name = _get_delimiter(text, delimiter)
    metadata["delimiter_detected"] = delimiter_name
    reader = csv.reader(io.StringIO(text), delimiter=delimiter_char)
    try:
        headers = [str(header or "").strip() for header in next(reader)]
    except StopIteration:
        headers = []
    if not any(headers):
        return {
            "supplied": True,
            "status": "blocked_empty_header",
            "file_metadata": metadata,
            "header_preflight": {
                "status": "blocked",
                "header_count": 0,
                "wizard_parse_ready": False,
                "full_statement_ready": False,
                "missing_reason": "empty_header",
            },
            "sample_preflight": {
                "status": "blocked",
                "parse_ready": False,
                "balance_ready": False,
                "missing_reason": "empty_header",
            },
        }

    header_analysis = analyze_headers(headers, base_aliases, family_aliases, SOURCE_FAMILY, import_kind)
    header_preflight = _header_summary(header_analysis)
    aliases_by_field = merged_aliases(base_aliases, family_aliases, SOURCE_FAMILY, import_kind)
    if header_preflight["wizard_parse_ready"]:
        sample_preflight = _sample_preflight(
            text,
            delimiter_char,
            import_kind,
            aliases_by_field,
            period_start,
            period_end,
            sample_row_limit,
        )
    else:
        sample_preflight = {
            "status": "blocked",
            "parse_ready": False,
            "balance_ready": False,
            "missing_reason": "header_preflight_not_parse_ready",
        }
    status = (
        "ready_for_guarded_import_review"
        if header_preflight["full_statement_ready"]
        and sample_preflight.get("parse_ready")
        and sample_preflight.get("balance_ready")
        else "blocked_private_export_preflight_failed"
    )
    return {
        "supplied": True,
        "status": status,
        "file_metadata": metadata,
        "header_preflight": header_preflight,
        "sample_preflight": sample_preflight,
    }


def _overall_status(slots: dict) -> str:
    supplied = [slot for slot in slots.values() if slot.get("supplied")]
    if not supplied:
        return "waiting_for_private_exports"
    if len(supplied) < len(IMPORT_KINDS):
        return "waiting_for_complete_private_export_pair"
    if all(slot.get("status") == "ready_for_guarded_import_review" for slot in slots.values()):
        return "private_exports_ready_for_guarded_import_review"
    return "blocked_private_export_preflight_failed"


def _operator_export_checklist(slots: dict, canonical_request: dict) -> list[dict]:
    checklist = []
    for sequence, import_kind in enumerate(IMPORT_KINDS, start=1):
        template = canonical_request.get(import_kind) or {}
        slot = slots.get(import_kind) or {}
        header_preflight = slot.get("header_preflight") or {}
        sample_preflight = slot.get("sample_preflight") or {}
        checklist.append({
            "sequence": sequence,
            "import_kind": import_kind,
            "expected_file_name_pattern": template.get("file_name_pattern", ""),
            "expected_header_count": int(template.get("header_count") or 0),
            "expected_headers": template.get("headers") or [],
            "expected_encoding": template.get("encoding", ""),
            "expected_delimiter": template.get("delimiter", ""),
            "requires_closed_period": True,
            "requires_same_company_and_period_pair": True,
            "current_slot_status": slot.get("status") or "pending_private_export",
            "private_file_supplied": bool(slot.get("supplied")),
            "header_ready": bool(header_preflight.get("full_statement_ready")),
            "sample_ready": bool(
                sample_preflight.get("parse_ready")
                and sample_preflight.get("balance_ready")
            ),
            "next_action_code": (
                "run_odoo_pair_preflight"
                if slot.get("status") == "ready_for_guarded_import_review"
                else "export_private_file"
                if not slot.get("supplied")
                else "review_private_preflight_errors"
            ),
            "next_action": (
                "Run Odoo TB/GL pair preflight with this private file and its matching pair."
                if slot.get("status") == "ready_for_guarded_import_review"
                else "Export this private CSV outside git using the canonical filename pattern and headers."
                if not slot.get("supplied")
                else "Review private preflight errors, regenerate the export, and rerun private preflight."
            ),
            "stores_private_file_path": False,
            "stores_private_file_name": bool(slot.get("supplied")),
            "stores_private_file_hash": bool((slot.get("file_metadata") or {}).get("stored_file_hash")),
            "stores_source_rows": False,
            "stores_row_values": False,
            "stores_numeric_totals": False,
            "stores_partner_names": False,
            "can_import_now": False,
            "can_clear_freshness_gate": False,
            "can_publish_reports": False,
            "can_post_journals": False,
        })
    return checklist


def build_packet(
    root: Path,
    trial_balance_file: Path | None = None,
    general_ledger_file: Path | None = None,
    auto_detect_private_pair: bool = False,
    period_start: str = "",
    period_end: str = "",
    delimiter: str = "auto",
    sample_row_limit: int = DEFAULT_SAMPLE_ROW_LIMIT,
    include_private_file_hash: bool = False,
) -> dict:
    canonical_path = root / CANONICAL_EXPORT_REQUEST_JSON
    canonical = read_json(canonical_path)
    canonical_request = canonical.get("export_request") or {}
    base_aliases = load_literal_constant(root / MODEL_PY, "BASE_COLUMN_ALIASES")
    family_aliases = load_literal_constant(root / MODEL_PY, "SOURCE_FAMILY_COLUMN_ALIASES")
    auto_detected_files, auto_detect_result = _auto_detect_private_pair(
        root,
        canonical_request,
        enabled=auto_detect_private_pair,
    )
    files = {
        "trial_balance": trial_balance_file or auto_detected_files["trial_balance"],
        "general_ledger": general_ledger_file or auto_detected_files["general_ledger"],
    }
    slots = {}
    for import_kind in IMPORT_KINDS:
        template = canonical_request.get(import_kind) or {}
        slot = _analyze_private_file(
            root,
            files[import_kind],
            import_kind,
            base_aliases,
            family_aliases,
            period_start,
            period_end,
            delimiter,
            sample_row_limit,
            include_private_file_hash,
        )
        slot.update({
            "import_kind": import_kind,
            "expected_file_name_pattern": template.get("file_name_pattern", ""),
            "expected_header_count": int(template.get("header_count") or 0),
            "expected_template_sha256": template.get("template_sha256", ""),
        })
        slots[import_kind] = slot

    overall_status = _overall_status(slots)
    supplied_count = sum(1 for slot in slots.values() if slot.get("supplied"))
    header_ready_count = sum(
        1 for slot in slots.values()
        if (slot.get("header_preflight") or {}).get("full_statement_ready")
    )
    sample_ready_count = sum(
        1 for slot in slots.values()
        if (slot.get("sample_preflight") or {}).get("parse_ready")
        and (slot.get("sample_preflight") or {}).get("balance_ready")
    )
    private_evidence_directory = _private_evidence_directory_status(root, canonical_request)
    can_proceed_to_guarded_import_review = overall_status == "private_exports_ready_for_guarded_import_review"
    operator_export_checklist = _operator_export_checklist(slots, canonical_request)
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": _now(),
        "dataset_owner": DATASET_OWNER,
        "source_family": SOURCE_FAMILY,
        "canonical_export_request_path": CANONICAL_EXPORT_REQUEST_JSON,
        "canonical_export_request_ready": canonical.get("request_status") == "ready_for_source_system_export",
        "canonical_production_status": canonical.get("production_status", ""),
        "private_evidence_location": PRIVATE_EVIDENCE_LOCATION,
        "private_evidence_directory": private_evidence_directory,
        "private_preflight_command_template": PRIVATE_PREFLIGHT_COMMAND_TEMPLATE,
        "private_auto_detect_preflight_command_template": PRIVATE_AUTO_DETECT_PREFLIGHT_COMMAND_TEMPLATE,
        "auto_detect_private_pair": auto_detect_result,
        "preflight_status": overall_status,
        "period": {
            "period_start": period_start or "",
            "period_end": period_end or "",
            "required_for_sample_preflight": True,
        },
        "sample_row_limit": sample_row_limit,
        "summary": {
            "required_file_count": len(IMPORT_KINDS),
            "supplied_file_count": supplied_count,
            "missing_file_count": len(IMPORT_KINDS) - supplied_count,
            "header_ready_count": header_ready_count,
            "sample_ready_count": sample_ready_count,
            "can_proceed_to_guarded_import_review": can_proceed_to_guarded_import_review,
            "can_import_now": False,
            "can_clear_freshness_gate": False,
            "can_publish_reports": False,
            "can_post_journals": False,
        },
        "private_export_slots": slots,
        "operator_export_checklist": operator_export_checklist,
        "next_steps": [
            "Create the private evidence directory if it is missing.",
            "Place the private Armosphera LLC trial-balance and general-ledger CSV exports outside git.",
            "Run this preflight tool with both private file paths, or use auto-detect after placing exactly one canonical TB file and one canonical GL file in the private directory.",
            "If both files are ready, run the Odoo header preflight wizard for the same files.",
            "Then run bounded Odoo sample preflight, guarded manual import, mapping/classification review, and read-only confirmation.",
            "Only a confirmed published import can clear external-finance freshness/reporting gates.",
        ],
        "recommended_private_receipt": {
            "store_real_file_receipts_outside_git": True,
            "example_directory": PRIVATE_EVIDENCE_LOCATION,
            "example_json_receipt": "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.json",
            "example_markdown_receipt": "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.md",
        },
        "safety": {
            "public_pending_receipt": supplied_count == 0,
            "reads_private_files": supplied_count > 0,
            "stores_full_private_paths": False,
            "stores_private_file_names": supplied_count > 0,
            "stores_private_file_hashes": bool(include_private_file_hash and supplied_count > 0),
            "stores_source_rows": False,
            "renders_source_rows": False,
            "stores_row_values": False,
            "stores_numeric_totals": False,
            "stores_partner_names": False,
            "creates_odoo_records": False,
            "creates_source_intake": False,
            "creates_source_profile": False,
            "creates_mappings": False,
            "creates_import_runs": False,
            "creates_import_batches": False,
            "creates_import_lines": False,
            "imports_source_rows": False,
            "publishes_reports": False,
            "posts_journals": False,
            "calls_external_services": False,
            "calls_ai_models": False,
            "clears_external_freshness_gate": False,
            "scans_private_evidence_directory_names": True,
            "stores_private_evidence_directory_names": False,
            "stores_private_evidence_directory_counts_only": True,
            "auto_detects_private_pair_only_when_enabled": True,
            "auto_detect_requires_single_candidate_per_kind": True,
            "production_ready": False,
        },
    }


def _path_is_under(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _private_file_metadata_output_allowed(root: Path, *output_paths: Path) -> bool:
    private_root = root / "private"
    return all(_path_is_under(output_path, private_root) for output_path in output_paths)


def render_markdown(packet: dict) -> str:
    summary = packet["summary"]
    directory = packet["private_evidence_directory"]
    auto_detect = packet["auto_detect_private_pair"]
    lines = [
        "# Odoo Armenia Armosphera Private Export Preflight",
        "",
        f"Generated: `{packet['generated_at']}`",
        f"Schema: `{packet['schema']}`",
        f"Dataset owner: `{packet['dataset_owner']}`",
        f"Source family: `{packet['source_family']}`",
        f"Preflight status: `{packet['preflight_status']}`",
        f"Canonical export request ready: `{str(packet['canonical_export_request_ready']).lower()}`",
        f"Canonical production status: `{packet['canonical_production_status']}`",
        f"Private evidence location: `{packet['private_evidence_location']}`",
        f"Private evidence directory status: `{directory['status']}`",
        f"Auto-detect private pair: `{auto_detect['status']}`",
        f"Supplied files: `{summary['supplied_file_count']}` / `{summary['required_file_count']}`",
        f"Headers ready: `{summary['header_ready_count']}` / `{summary['required_file_count']}`",
        f"Samples ready: `{summary['sample_ready_count']}` / `{summary['required_file_count']}`",
        f"Can proceed to guarded import review: `{str(summary['can_proceed_to_guarded_import_review']).lower()}`",
        f"Can clear freshness gate: `{str(summary['can_clear_freshness_gate']).lower()}`",
        "",
        "## Operator Export Checklist",
        "",
        "| Step | Kind | Expected File | Headers | Supplied | Header Ready | Sample Ready | Next Action |",
        "| ---: | --- | --- | ---: | --- | --- | --- | --- |",
    ]
    for item in packet["operator_export_checklist"]:
        lines.append(
            f"| `{item['sequence']}` | `{item['import_kind']}` | "
            f"`{item['expected_file_name_pattern']}` | `{item['expected_header_count']}` | "
            f"`{str(item['private_file_supplied']).lower()}` | "
            f"`{str(item['header_ready']).lower()}` | "
            f"`{str(item['sample_ready']).lower()}` | "
            f"`{item['next_action_code']}` |"
        )

    lines.extend([
        "",
        "## Private Drop Directory",
        "",
        "| Location | Git Ignored | Exists | Top-Level Files | TB Candidates | GL Candidates | Pair Candidate | Next Action |",
        "| --- | --- | --- | ---: | ---: | ---: | --- | --- |",
        (
            f"| `{directory['location']}` | `{str(directory['location_is_gitignored']).lower()}` | "
            f"`{str(directory['directory_exists']).lower()}` | `{directory['top_level_file_count']}` | "
            f"`{directory['canonical_trial_balance_candidate_count']}` | "
            f"`{directory['canonical_general_ledger_candidate_count']}` | "
            f"`{str(directory['canonical_pair_candidate_ready']).lower()}` | "
            f"`{directory['next_action_code']}` |"
        ),
        "",
        "## Auto-Detect Private Pair",
        "",
        "| Enabled | Status | Selected Files | TB Candidates | GL Candidates | Next Action |",
        "| --- | --- | ---: | ---: | ---: | --- |",
        (
            f"| `{str(auto_detect['enabled']).lower()}` | `{auto_detect['status']}` | "
            f"`{auto_detect['selected_file_count']}` | "
            f"`{auto_detect['candidate_counts'].get('trial_balance', 0)}` | "
            f"`{auto_detect['candidate_counts'].get('general_ledger', 0)}` | "
            f"`{auto_detect['next_action_code']}` |"
        ),
        "",
        "## Slots",
        "",
        "| Kind | Expected File | Supplied | Status | Header Ready | Sample Ready |",
        "| --- | --- | --- | --- | --- | --- |",
    ])
    for import_kind in IMPORT_KINDS:
        slot = packet["private_export_slots"][import_kind]
        header = slot.get("header_preflight") or {}
        sample = slot.get("sample_preflight") or {}
        lines.append(
            f"| `{import_kind}` | `{slot['expected_file_name_pattern']}` | "
            f"`{str(slot.get('supplied')).lower()}` | `{slot.get('status')}` | "
            f"`{str(header.get('full_statement_ready')).lower()}` | "
            f"`{str(bool(sample.get('parse_ready') and sample.get('balance_ready'))).lower()}` |"
        )

    lines.extend([
        "",
        "## Next Steps",
        "",
    ])
    lines.extend(f"- {step}" for step in packet["next_steps"])
    lines.extend([
        "",
        "## Private Preflight Command Template",
        "",
        "```bash",
        directory["create_directory_command"],
        packet["private_preflight_command_template"],
        packet["private_auto_detect_preflight_command_template"],
        "```",
        "",
        "## Safety",
        "",
        "- Public pending receipt stores no private file names, paths, hashes, source rows, row values, numeric totals, partner names, credentials, or private exports.",
        "- Private drop-directory scan stores only counts and expected-pattern status; it does not store file names or read file bodies.",
        "- Auto-detect mode is opt-in and only selects files when exactly one canonical trial-balance candidate and one canonical general-ledger candidate exist.",
        "- Real file mode inspects headers and bounded sample rows in memory, then discards row values.",
        "- Does not create Odoo records, source profiles, mappings, import runs, batches, reports, journal entries, external calls, AI calls, staging, or commits.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--trial-balance-file", type=Path)
    parser.add_argument("--general-ledger-file", type=Path)
    parser.add_argument("--auto-detect-private-pair", action="store_true")
    parser.add_argument("--period-start", default="")
    parser.add_argument("--period-end", default="")
    parser.add_argument("--delimiter", choices=("auto", "comma", "semicolon", "tab"), default="auto")
    parser.add_argument("--sample-row-limit", type=int, default=DEFAULT_SAMPLE_ROW_LIMIT)
    parser.add_argument("--include-private-file-hash", action="store_true")
    parser.add_argument("--allow-non-private-output-for-private-file-metadata", action="store_true")
    parser.add_argument("--json-out", type=Path, default=Path("docs/odoo-armenia-armosphera-private-export-preflight-latest.json"))
    parser.add_argument("--markdown-out", type=Path, default=Path("docs/odoo-armenia-armosphera-private-export-preflight-latest.md"))
    args = parser.parse_args()
    if args.auto_detect_private_pair and (args.trial_balance_file or args.general_ledger_file):
        parser.error("--auto-detect-private-pair cannot be combined with explicit private file paths")

    root = args.root.resolve()
    packet = build_packet(
        root=root,
        trial_balance_file=args.trial_balance_file,
        general_ledger_file=args.general_ledger_file,
        auto_detect_private_pair=args.auto_detect_private_pair,
        period_start=args.period_start,
        period_end=args.period_end,
        delimiter=args.delimiter,
        sample_row_limit=args.sample_row_limit,
        include_private_file_hash=args.include_private_file_hash,
    )
    json_out = root / args.json_out
    markdown_out = root / args.markdown_out
    supplied_file_count = int((packet.get("summary") or {}).get("supplied_file_count") or 0)
    if (
        supplied_file_count
        and not args.allow_non_private_output_for_private_file_metadata
        and not _private_file_metadata_output_allowed(root, json_out, markdown_out)
    ):
        print(
            "Refusing to write private file metadata outside the private/ evidence tree. "
            "Use --json-out/--markdown-out under private/ or pass "
            "--allow-non-private-output-for-private-file-metadata after review.",
            file=sys.stderr,
        )
        return 2
    json_out.parent.mkdir(parents=True, exist_ok=True)
    markdown_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(packet, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown = render_markdown(packet)
    markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
