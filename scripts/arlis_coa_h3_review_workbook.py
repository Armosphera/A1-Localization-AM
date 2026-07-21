#!/usr/bin/env python3
"""Build, inspect, and export the exact ARLIS COA H3 accountant workbook.

The XLSX file is a reviewer surface, never approval evidence by itself. Static
cells are reconstructed from the exact pre-review CSV, editable decisions are
validated deterministically, and export remains blocked until every row is an
APPROVE or a structurally valid CORRECT decision.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import os
import re
import stat
import zipfile
from collections import Counter
from copy import deepcopy
from pathlib import Path
from typing import Any

# openpyxl emits different XML for the optional lxml backend. Pin its pure-Python
# writer so one reviewed packet has the same bytes on every certified runtime.
os.environ["OPENPYXL_LXML"] = "False"

if __package__:
    from .build_arlis_coa_h3_packet import EXTRA_FIELDNAMES, PENDING_STATUS
    from .extract_arlis_coa import ACCOUNT_FIELDNAMES
    from .promote_arlis_coa import DECLARATION, GATE, REVIEW_SCOPE, SIGNATURE_SCHEMA_VERSION
    from .review_arlis_coa import validate_rows
else:
    from build_arlis_coa_h3_packet import EXTRA_FIELDNAMES, PENDING_STATUS
    from extract_arlis_coa import ACCOUNT_FIELDNAMES
    from promote_arlis_coa import DECLARATION, GATE, REVIEW_SCOPE, SIGNATURE_SCHEMA_VERSION
    from review_arlis_coa import validate_rows

ROOT = Path(__file__).resolve().parents[1]
PRODUCT = "A1 Suite, built on Odoo Community 19"
FIXED_TIME = dt.datetime(2000, 1, 1)
MAX_CSV_BYTES = 16 * 1024 * 1024
MAX_JSON_BYTES = 2 * 1024 * 1024
MAX_WORKBOOK_BYTES = 32 * 1024 * 1024
MAX_UNCOMPRESSED_WORKBOOK_BYTES = 96 * 1024 * 1024
MAX_ZIP_MEMBERS = 512
MAX_CELL_TEXT = 32_767
MAX_REVIEW_NOTE = 5_000
SHEET_PROTECTION_MARKER = "A1Review"
SHEETS = ("Ուղեցույց", "Ամփոփում", "Վերանայում", "Փոփոխություններ", "Անոմալիաներ")
EXPECTED_CSV_FIELDS = tuple([*ACCOUNT_FIELDNAMES, *EXTRA_FIELDNAMES])
VALID_DECISIONS = {"APPROVE", "CORRECT", "REJECT"}
VALID_NORMAL_BALANCES = ("debit", "credit", "both", "off_balance")
VALID_STATEMENT_SECTIONS = (
    "balance_sheet_asset",
    "balance_sheet_equity",
    "balance_sheet_liability",
    "management_accounting",
    "off_balance_sheet",
    "profit_or_loss_expense",
    "profit_or_loss_income",
)
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
GROUP_RANGE_RE = re.compile(r"[1-9][0-9]-[1-9][0-9]\Z")

STATIC_FIELDS = (
    "row_number",
    "candidate_row_id",
    "review_tier",
    "review_reason",
    "class_code",
    "proposed_account_code",
    "proposed_parent_code",
    "proposed_account_kind",
    "proposed_name_hy",
    "proposed_normal_balance",
    "proposed_statement_section",
    "h3_suggestion_basis",
    "h3_source_correction",
    "extraction_issues",
    "instruction_ref",
    "source_account_code_raw",
    "source_name_raw",
    "source_locator",
    "source_row_sha256",
    "source_document_sha256",
    "static_row_sha256",
)
EDITABLE_FIELDS = (
    "decision",
    "final_account_code",
    "final_parent_code",
    "final_name_hy",
    "final_normal_balance",
    "final_statement_section",
    "reviewer_note",
)
REVIEW_FIELDS = (*STATIC_FIELDS, *EDITABLE_FIELDS)
CHANGE_FIELDS = ("candidate_row_id", "field", "from", "to", "evidence")
ANOMALY_FIELDS = (
    "row_number",
    "candidate_row_id",
    "account_code",
    "account_name_hy",
    "extraction_issues",
    "source_locator",
    "instruction_ref",
)


class H3WorkbookError(ValueError):
    """Raised when workbook input or review evidence is unsafe or ambiguous."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise H3WorkbookError(message)


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _read_regular(path: Path, *, maximum: int, owner_only: bool) -> bytes:
    candidate = path.expanduser().absolute()
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags)
    except OSError as exc:
        raise H3WorkbookError(f"input cannot be opened: {candidate}") from exc
    try:
        before = os.fstat(descriptor)
        _require(
            stat.S_ISREG(before.st_mode)
            and before.st_uid == os.getuid()
            and (not owner_only or stat.S_IMODE(before.st_mode) == 0o600)
            and 0 < before.st_size <= maximum,
            f"input must be an owner-controlled regular file within the size limit: {candidate}",
        )
        chunks: list[bytes] = []
        remaining = before.st_size
        while remaining:
            chunk = os.read(descriptor, min(1024 * 1024, remaining))
            _require(bool(chunk), f"input ended while being read: {candidate}")
            chunks.append(chunk)
            remaining -= len(chunk)
        payload = b"".join(chunks)
        after = os.fstat(descriptor)
        _require(
            len(payload) == before.st_size
            and (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
            == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns),
            f"input changed while being read: {candidate}",
        )
        return payload
    finally:
        os.close(descriptor)


def _strict_json_bytes(payload: bytes, *, label: str, canonical: bool = True) -> dict[str, Any]:
    duplicate = False

    def pairs_hook(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        nonlocal duplicate
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                duplicate = True
            result[key] = value
        return result

    try:
        value = json.loads(payload.decode("utf-8"), object_pairs_hook=pairs_hook)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise H3WorkbookError(f"{label} is not valid JSON") from exc
    _require(not duplicate and isinstance(value, dict), f"{label} must be a duplicate-free JSON object")
    if canonical:
        _require(payload == canonical_bytes(value), f"{label} is not canonical JSON")
    return value


def _parse_csv(payload: bytes) -> tuple[list[str], list[dict[str, str]]]:
    try:
        text = payload.decode("utf-8-sig")
    except UnicodeError as exc:
        raise H3WorkbookError("pre-review CSV is not UTF-8") from exc
    reader = csv.DictReader(io.StringIO(text, newline=""))
    fields = list(reader.fieldnames or [])
    _require(fields == list(EXPECTED_CSV_FIELDS), "pre-review CSV field inventory or order drifted")
    _require(len(fields) == len(set(fields)), "pre-review CSV contains duplicate fields")
    rows: list[dict[str, str]] = []
    for row_number, row in enumerate(reader, start=2):
        _require(None not in row, f"pre-review CSV row {row_number} contains extra cells")
        rows.append({field: row.get(field) or "" for field in fields})
    _require(bool(rows), "pre-review CSV contains no rows")
    return fields, rows


def _write_new(path: Path, payload: bytes, *, mode: int = 0o600) -> Path:
    candidate = path.expanduser().absolute()
    candidate.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    parent = candidate.parent.lstat()
    _require(
        stat.S_ISDIR(parent.st_mode)
        and not stat.S_ISLNK(parent.st_mode)
        and parent.st_uid == os.getuid()
        and not stat.S_IMODE(parent.st_mode) & 0o077
        and not candidate.exists()
        and not candidate.is_symlink(),
        f"output requires a new owner-only path: {candidate}",
    )
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags, mode)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(candidate, mode)
    except OSError as exc:
        candidate.unlink(missing_ok=True)
        raise H3WorkbookError(f"output cannot be written: {candidate}") from exc
    return candidate


def _xlsx_imports() -> dict[str, Any]:
    try:
        from openpyxl import LXML, Workbook, load_workbook
        from openpyxl.formatting.rule import FormulaRule
        from openpyxl.styles import Alignment, Font, PatternFill, Protection
        from openpyxl.worksheet.datavalidation import DataValidation
    except ImportError as exc:
        raise H3WorkbookError("openpyxl 3.1.5 is required; install requirements.txt") from exc
    _require(LXML is False, "openpyxl was imported before the deterministic XLSX backend was pinned")
    return {
        "Workbook": Workbook,
        "load_workbook": load_workbook,
        "FormulaRule": FormulaRule,
        "Alignment": Alignment,
        "Font": Font,
        "PatternFill": PatternFill,
        "Protection": Protection,
        "DataValidation": DataValidation,
    }


def _excel_text(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    _require(len(value) <= MAX_CELL_TEXT, "workbook cell exceeds the Excel text limit")
    _require(
        not any(ord(character) < 32 and character not in "\n\t\r" for character in value),
        "workbook cell contains an illegal control character",
    )
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


def _stored_excel_value(value: Any) -> Any:
    value = _excel_text(value)
    return None if value == "" else value


def _canonicalize_xlsx(raw: bytes) -> bytes:
    source = io.BytesIO(raw)
    output = io.BytesIO()
    with zipfile.ZipFile(source, "r") as archive:
        names = archive.namelist()
        _require(len(names) == len(set(names)), "generated workbook contains duplicate ZIP members")
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as target:
            for name in sorted(names):
                data = archive.read(name)
                if name == "docProps/core.xml":
                    data = re.sub(
                        rb"(<dcterms:modified[^>]*>)[^<]*(</dcterms:modified>)",
                        rb"\g<1>2000-01-01T00:00:00Z\g<2>",
                        data,
                    )
                info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 3
                info.external_attr = (0o700 if name.endswith("/") else 0o600) << 16
                target.writestr(info, data)
    payload = output.getvalue()
    _require(len(payload) <= MAX_WORKBOOK_BYTES, "generated workbook exceeds the size limit")
    return payload


def _inspect_xlsx_container(payload: bytes) -> None:
    _require(0 < len(payload) <= MAX_WORKBOOK_BYTES, "reviewed workbook size is invalid")
    try:
        with zipfile.ZipFile(io.BytesIO(payload), "r") as archive:
            members = archive.infolist()
            names = [item.filename for item in members]
            _require(len(members) <= MAX_ZIP_MEMBERS, "reviewed workbook has too many ZIP members")
            _require(len(names) == len(set(names)), "reviewed workbook contains duplicate ZIP members")
            _require(
                sum(item.file_size for item in members) <= MAX_UNCOMPRESSED_WORKBOOK_BYTES,
                "reviewed workbook expands beyond the bounded size",
            )
            forbidden = (
                "xl/externalLinks/",
                "xl/embeddings/",
                "xl/activeX/",
                "xl/connections.xml",
                "xl/vbaProject.bin",
            )
            for item in members:
                path = Path(item.filename)
                _require(
                    not path.is_absolute() and ".." not in path.parts,
                    "reviewed workbook contains an unsafe ZIP path",
                )
                _require(
                    not any(item.filename.startswith(prefix) for prefix in forbidden),
                    "reviewed workbook contains forbidden active or external content",
                )
                if item.filename.endswith(".rels"):
                    _require(
                        b'TargetMode="External"' not in archive.read(item),
                        "reviewed workbook contains an external relationship",
                    )
    except zipfile.BadZipFile as exc:
        raise H3WorkbookError("reviewed workbook is not a valid XLSX container") from exc


def _review_tier(row: dict[str, str]) -> tuple[str, str]:
    reasons: list[str] = []
    if row["extraction_issues"]:
        reasons.append("source_anomaly")
    if row["h3_source_correction"] == "yes":
        reasons.append("structural_correction")
    if reasons:
        return "P0", ";".join(reasons)
    basis = row["h3_suggestion_basis"]
    if basis in {
        "accounting_policy_fallback_requires_h3",
        "class_default_requires_h3",
        "official_instruction_subaccount_composite",
        "statutory_off_balance_class",
    }:
        return "P1", basis
    if basis == "inherited_from_first_order_requires_h3":
        return "P2", basis
    return "P3", basis


def _static_rows(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for row_number, row in enumerate(rows, start=1):
        tier, reason = _review_tier(row)
        record: dict[str, Any] = {
            "row_number": row_number,
            "candidate_row_id": row["candidate_row_id"],
            "review_tier": tier,
            "review_reason": reason,
            "class_code": row["class_code"],
            "proposed_account_code": row["account_code"],
            "proposed_parent_code": row["parent_code"],
            "proposed_account_kind": row["account_kind"],
            "proposed_name_hy": row["account_name_hy"],
            "proposed_normal_balance": row["normal_balance"],
            "proposed_statement_section": row["statement_section"],
            "h3_suggestion_basis": row["h3_suggestion_basis"],
            "h3_source_correction": row["h3_source_correction"],
            "extraction_issues": row["extraction_issues"],
            "instruction_ref": row["instruction_ref"],
            "source_account_code_raw": row["source_account_code_raw"],
            "source_name_raw": row["source_name_raw"],
            "source_locator": row["source_locator"],
            "source_row_sha256": row["source_row_sha256"],
            "source_document_sha256": row["source_document_sha256"],
        }
        record["static_row_sha256"] = sha256_bytes(canonical_bytes(record))
        result.append(record)
    return result


def _editable_defaults(row: dict[str, str]) -> dict[str, str]:
    return {
        "decision": "",
        "final_account_code": row["account_code"],
        "final_parent_code": row["parent_code"],
        "final_name_hy": row["account_name_hy"],
        "final_normal_balance": row["normal_balance"],
        "final_statement_section": row["statement_section"],
        "reviewer_note": "",
    }


def _load_packet_from_payloads(csv_payload: bytes, receipt_payload: bytes) -> dict[str, Any]:
    fields, rows = _parse_csv(csv_payload)
    receipt = _strict_json_bytes(receipt_payload, label="H3 pre-review receipt")
    _require(
        receipt.get("schema_version") == 1
        and receipt.get("status") == "PENDING_H3_ACCOUNTANT_REVIEW"
        and receipt.get("release_effect") == "HOLD"
        and receipt.get("gate") == GATE
        and receipt.get("product") == PRODUCT
        and receipt.get("pre_review_csv_sha256") == sha256_bytes(csv_payload)
        and receipt.get("row_count") == len(rows) == 961
        and receipt.get("unique_account_code_count") == 961
        and receipt.get("source_correction_count") == 19
        and receipt.get("source_review_item_count") == 11
        and receipt.get("promotion_probe_error_counts") == {"not_approved": 961}
        and receipt.get("promotion_authorized") is False
        and receipt.get("native_odoo_accounting_authorized") is False
        and receipt.get("ai_pre_review_is_h3_approval") is False,
        "H3 pre-review receipt is incomplete, stale, or over-claims approval",
    )
    for field in (
        "source_document_sha256",
        "candidate_manifest_sha256",
        "candidate_csv_sha256",
        "pre_review_csv_sha256",
    ):
        _require(SHA256_RE.fullmatch(str(receipt.get(field, ""))) is not None, f"receipt field {field} is invalid")
    _require(all(row["review_status"] == PENDING_STATUS for row in rows), "pre-review rows are not uniformly pending")
    structural = validate_rows(rows, require_provenance=True, require_review_fields=True)
    promotion_probe = validate_rows(
        rows,
        require_approved=True,
        require_provenance=True,
        require_review_fields=True,
    )
    _require(structural["status"] == "valid", f"pre-review CSV is structurally invalid: {structural['error_counts']}")
    _require(
        promotion_probe["error_counts"] == {"not_approved": 961},
        f"pre-review promotion boundary drifted: {promotion_probe['error_counts']}",
    )
    static_rows = _static_rows(rows)
    review_set_sha256 = sha256_bytes(
        canonical_bytes(
            {
                "pre_review_csv_sha256": sha256_bytes(csv_payload),
                "pre_review_receipt_sha256": sha256_bytes(receipt_payload),
                "rows": static_rows,
            }
        )
    )
    return {
        "fields": fields,
        "rows": rows,
        "receipt": receipt,
        "pre_review_csv_sha256": sha256_bytes(csv_payload),
        "pre_review_receipt_sha256": sha256_bytes(receipt_payload),
        "static_rows": static_rows,
        "review_set_sha256": review_set_sha256,
    }


def _instruction_rows(packet: dict[str, Any]) -> list[tuple[Any, Any]]:
    return [
        ("A1 Suite", "Հայաստանի հաշվային պլանի H3 ստուգում / ARLIS N 39-Ն"),
        ("Կարգավիճակ", "ՍՊԱՍՈՒՄ Է ՀԱՇՎԱՊԱՀԻ H3 ՎԵՐԱՆԱՅՄԱՆԸ / HOLD"),
        ("Տողեր", len(packet["rows"])),
        ("Review set SHA-256", packet["review_set_sha256"]),
        ("Կանոն", "Փոփոխեք միայն մանուշակագույն սյունակները «Վերանայում» թերթում։"),
        ("APPROVE", "Առաջարկված կոդը, անվանումը, ծնողը, մնացորդը եւ հաշվետվության բաժինը ճիշտ են։"),
        ("CORRECT", "Փոխեք առնվազն մեկ վերջնական դաշտ եւ պարտադիր գրեք հիմնավորումը։"),
        ("REJECT", "Գրեք մերժման պատճառը. արտահանումը եւ առաջխաղացումը կմնան արգելափակված։"),
        ("Արագ աշխատանք", "Ֆիլտրեք review_tier-ով. P0-ը ստուգեք առանձին, ապա նույնական խմբերը կարելի է հաստատել խմբով։"),
        ("P0", "Աղբյուրի անոմալիա կամ կառուցվածքային ուղղում. ամենաբարձր ուշադրություն։"),
        ("P1", "Քաղաքականության, դասի կամ արտահաշվեկշռային առաջարկ. բարձր ուշադրություն։"),
        ("P2", "Ծնող առաջին կարգի հաշվից ժառանգված առաջարկ։"),
        ("P3", "Պաշտոնական հրահանգում ուղղակիորեն հաստատված առաջարկ։"),
        ("Սահման", "Այս ֆայլը ինքնին H3 հաստատում չէ եւ չի թույլատրում Odoo-ի բնիկ հաշվապահություն։"),
    ]


def _summary_rows(packet: dict[str, Any]) -> list[tuple[Any, Any]]:
    tier_counts = Counter(row["review_tier"] for row in packet["static_rows"])
    basis_counts = Counter(row["h3_suggestion_basis"] for row in packet["static_rows"])
    rows: list[tuple[Any, Any]] = [
        ("status", "PENDING_H3_ACCOUNTANT_REVIEW"),
        ("release_effect", "HOLD"),
        ("row_count", len(packet["rows"])),
        ("unique_account_code_count", len({row["account_code"] for row in packet["rows"]})),
        ("source_correction_count", packet["receipt"]["source_correction_count"]),
        ("source_review_item_count", packet["receipt"]["source_review_item_count"]),
        ("review_set_sha256", packet["review_set_sha256"]),
        ("pre_review_csv_sha256", packet["pre_review_csv_sha256"]),
        ("pre_review_receipt_sha256", packet["pre_review_receipt_sha256"]),
    ]
    rows.extend((f"tier_{key}", value) for key, value in sorted(tier_counts.items()))
    rows.extend((f"basis_{key}", value) for key, value in sorted(basis_counts.items()))
    return rows


def _change_rows(packet: dict[str, Any]) -> list[dict[str, str]]:
    changes = packet["receipt"].get("changes")
    _require(isinstance(changes, list), "pre-review receipt changes are invalid")
    result: list[dict[str, str]] = []
    for item in changes:
        _require(isinstance(item, dict) and set(item) == set(CHANGE_FIELDS), "pre-review change shape drifted")
        result.append({field: str(item[field]) for field in CHANGE_FIELDS})
    _require(len(result) == 19, "pre-review change count drifted")
    return result


def _anomaly_rows(packet: dict[str, Any]) -> list[dict[str, Any]]:
    result = [
        {
            "row_number": index,
            "candidate_row_id": row["candidate_row_id"],
            "account_code": row["account_code"],
            "account_name_hy": row["account_name_hy"],
            "extraction_issues": row["extraction_issues"],
            "source_locator": row["source_locator"],
            "instruction_ref": row["instruction_ref"],
        }
        for index, row in enumerate(packet["rows"], start=1)
        if row["extraction_issues"]
    ]
    _require(len(result) == 11, "pre-review anomaly count drifted")
    return result


def _style_table(sheet: Any, fields: tuple[str, ...], widths: dict[str, float], modules: dict[str, Any]) -> None:
    Font = modules["Font"]
    PatternFill = modules["PatternFill"]
    Alignment = modules["Alignment"]
    for cell in sheet[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = PatternFill("solid", fgColor="1E3A3A")
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    for index, field in enumerate(fields, start=1):
        sheet.column_dimensions[sheet.cell(1, index).column_letter].width = widths.get(field, 18)
    sheet.freeze_panes = "F2" if len(fields) > 5 else "A2"
    sheet.auto_filter.ref = sheet.dimensions
    sheet.sheet_view.showGridLines = False


def build_workbook(packet: dict[str, Any]) -> bytes:
    modules = _xlsx_imports()
    Workbook = modules["Workbook"]
    Alignment = modules["Alignment"]
    Font = modules["Font"]
    PatternFill = modules["PatternFill"]
    Protection = modules["Protection"]
    DataValidation = modules["DataValidation"]
    FormulaRule = modules["FormulaRule"]

    workbook = Workbook()
    workbook.properties.creator = "A1 Suite ARLIS H3 workbook builder"
    workbook.properties.lastModifiedBy = "A1 Suite ARLIS H3 workbook builder"
    workbook.properties.created = FIXED_TIME
    workbook.properties.modified = FIXED_TIME
    workbook.properties.title = "A1 Suite ARLIS N 39-Ն H3 review"
    workbook.properties.subject = packet["review_set_sha256"]
    if getattr(workbook, "calculation", None) is not None:
        workbook.calculation.calcMode = "manual"
        workbook.calculation.fullCalcOnLoad = False
        workbook.calculation.forceFullCalc = False
        workbook.calculation.calcId = 0

    instructions = workbook.active
    instructions.title = SHEETS[0]
    for row in _instruction_rows(packet):
        instructions.append([_excel_text(value) for value in row])
    instructions.column_dimensions["A"].width = 28
    instructions.column_dimensions["B"].width = 112
    for row in instructions.iter_rows():
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    for cell in instructions[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = PatternFill("solid", fgColor="1E3A3A")
    instructions.sheet_view.showGridLines = False
    instructions.protection.sheet = True
    instructions.protection.set_password(SHEET_PROTECTION_MARKER)

    summary = workbook.create_sheet(SHEETS[1])
    summary.append(["metric", "value"])
    for row in _summary_rows(packet):
        summary.append([_excel_text(value) for value in row])
    _style_table(summary, ("metric", "value"), {"metric": 52, "value": 88}, modules)
    summary.protection.sheet = True
    summary.protection.set_password(SHEET_PROTECTION_MARKER)

    review = workbook.create_sheet(SHEETS[2])
    review.append(list(REVIEW_FIELDS))
    for source, static in zip(packet["rows"], packet["static_rows"], strict=True):
        editable = _editable_defaults(source)
        review.append([_stored_excel_value({**static, **editable}[field]) for field in REVIEW_FIELDS])
    _style_table(
        review,
        REVIEW_FIELDS,
        {
            "row_number": 10,
            "candidate_row_id": 16,
            "review_tier": 10,
            "review_reason": 32,
            "class_code": 10,
            "proposed_account_code": 18,
            "proposed_parent_code": 18,
            "proposed_account_kind": 18,
            "proposed_name_hy": 52,
            "proposed_normal_balance": 20,
            "proposed_statement_section": 28,
            "h3_suggestion_basis": 38,
            "h3_source_correction": 18,
            "extraction_issues": 38,
            "instruction_ref": 52,
            "source_account_code_raw": 18,
            "source_name_raw": 52,
            "source_locator": 28,
            "source_row_sha256": 15,
            "source_document_sha256": 15,
            "static_row_sha256": 15,
            "decision": 14,
            "final_account_code": 18,
            "final_parent_code": 18,
            "final_name_hy": 52,
            "final_normal_balance": 20,
            "final_statement_section": 28,
            "reviewer_note": 52,
        },
        modules,
    )
    review.row_dimensions[1].height = 34
    editable_start = len(STATIC_FIELDS) + 1
    editable_fill = PatternFill("solid", fgColor="E4D8FA")
    p0_fill = PatternFill("solid", fgColor="F4CCCC")
    p1_fill = PatternFill("solid", fgColor="FFF2CC")
    for row in review.iter_rows(min_row=2, max_row=review.max_row):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        tier = row[STATIC_FIELDS.index("review_tier")].value
        row[STATIC_FIELDS.index("review_tier")].fill = p0_fill if tier == "P0" else p1_fill if tier == "P1" else PatternFill()
        for cell in row[editable_start - 1 :]:
            cell.fill = editable_fill
            cell.protection = Protection(locked=False)
    for field in ("candidate_row_id", "source_row_sha256", "source_document_sha256", "static_row_sha256"):
        review.column_dimensions[review.cell(1, REVIEW_FIELDS.index(field) + 1).column_letter].hidden = True

    decision_column = review.cell(1, REVIEW_FIELDS.index("decision") + 1).column_letter
    decision_validation = DataValidation(type="list", formula1='"APPROVE,CORRECT,REJECT"', allow_blank=False)
    decision_validation.error = "Choose APPROVE, CORRECT, or REJECT."
    decision_validation.errorTitle = "Invalid H3 decision"
    decision_validation.prompt = "Review the proposal and its exact source evidence."
    decision_validation.promptTitle = "ARLIS H3"
    review.add_data_validation(decision_validation)
    decision_validation.add(f"{decision_column}2:{decision_column}{review.max_row}")

    balance_column = review.cell(1, REVIEW_FIELDS.index("final_normal_balance") + 1).column_letter
    balance_validation = DataValidation(type="list", formula1=f'"{",".join(VALID_NORMAL_BALANCES)}"', allow_blank=False)
    review.add_data_validation(balance_validation)
    balance_validation.add(f"{balance_column}2:{balance_column}{review.max_row}")

    section_column = review.cell(1, REVIEW_FIELDS.index("final_statement_section") + 1).column_letter
    section_validation = DataValidation(type="list", formula1=f'"{",".join(VALID_STATEMENT_SECTIONS)}"', allow_blank=False)
    review.add_data_validation(section_validation)
    section_validation.add(f"{section_column}2:{section_column}{review.max_row}")

    review.conditional_formatting.add(
        f"{decision_column}2:{decision_column}{review.max_row}",
        FormulaRule(formula=[f'${decision_column}2="APPROVE"'], fill=PatternFill("solid", fgColor="D9EAD3")),
    )
    review.conditional_formatting.add(
        f"{decision_column}2:{decision_column}{review.max_row}",
        FormulaRule(formula=[f'${decision_column}2="CORRECT"'], fill=PatternFill("solid", fgColor="FFF2CC")),
    )
    review.conditional_formatting.add(
        f"{decision_column}2:{decision_column}{review.max_row}",
        FormulaRule(formula=[f'${decision_column}2="REJECT"'], fill=PatternFill("solid", fgColor="F4CCCC")),
    )
    review.protection.sheet = True
    review.protection.autoFilter = False
    review.protection.sort = False
    review.protection.set_password(SHEET_PROTECTION_MARKER)

    changes = workbook.create_sheet(SHEETS[3])
    changes.append(list(CHANGE_FIELDS))
    for item in _change_rows(packet):
        changes.append([_stored_excel_value(item[field]) for field in CHANGE_FIELDS])
    _style_table(
        changes,
        CHANGE_FIELDS,
        {"candidate_row_id": 16, "field": 18, "from": 18, "to": 18, "evidence": 72},
        modules,
    )
    changes.column_dimensions["A"].hidden = True
    changes.protection.sheet = True
    changes.protection.autoFilter = False
    changes.protection.sort = False
    changes.protection.set_password(SHEET_PROTECTION_MARKER)

    anomalies = workbook.create_sheet(SHEETS[4])
    anomalies.append(list(ANOMALY_FIELDS))
    for item in _anomaly_rows(packet):
        anomalies.append([_stored_excel_value(item[field]) for field in ANOMALY_FIELDS])
    _style_table(
        anomalies,
        ANOMALY_FIELDS,
        {
            "row_number": 10,
            "candidate_row_id": 16,
            "account_code": 18,
            "account_name_hy": 52,
            "extraction_issues": 45,
            "source_locator": 28,
            "instruction_ref": 72,
        },
        modules,
    )
    anomalies.column_dimensions["B"].hidden = True
    anomalies.protection.sheet = True
    anomalies.protection.autoFilter = False
    anomalies.protection.sort = False
    anomalies.protection.set_password(SHEET_PROTECTION_MARKER)

    buffer = io.BytesIO()
    workbook.save(buffer)
    return _canonicalize_xlsx(buffer.getvalue())


def _manifest(packet: dict[str, Any], workbook_payload: bytes) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "status": "PENDING_H3_ACCOUNTANT_REVIEW",
        "release_effect": "HOLD",
        "gate": GATE,
        "product": PRODUCT,
        "scope": REVIEW_SCOPE,
        "pre_review_csv_sha256": packet["pre_review_csv_sha256"],
        "pre_review_receipt_sha256": packet["pre_review_receipt_sha256"],
        "review_workbook_tool_sha256": sha256_bytes(Path(__file__).resolve().read_bytes()),
        "source_document_sha256": packet["receipt"]["source_document_sha256"],
        "candidate_manifest_sha256": packet["receipt"]["candidate_manifest_sha256"],
        "candidate_csv_sha256": packet["receipt"]["candidate_csv_sha256"],
        "review_set_sha256": packet["review_set_sha256"],
        "base_workbook_sha256": sha256_bytes(workbook_payload),
        "row_count": len(packet["rows"]),
        "unique_account_code_count": len({row["account_code"] for row in packet["rows"]}),
        "source_correction_count": packet["receipt"]["source_correction_count"],
        "source_review_item_count": packet["receipt"]["source_review_item_count"],
        "review_tier_counts": dict(sorted(Counter(row["review_tier"] for row in packet["static_rows"]).items())),
        "static_fields": list(STATIC_FIELDS),
        "editable_fields": list(EDITABLE_FIELDS),
        "promotion_authorized": False,
        "native_odoo_accounting_authorized": False,
        "unsigned_workbook_is_h3_approval": False,
    }


def build_packet(csv_payload: bytes, receipt_payload: bytes) -> dict[str, Any]:
    packet = _load_packet_from_payloads(csv_payload, receipt_payload)
    workbook_payload = build_workbook(packet)
    packet["workbook_bytes"] = workbook_payload
    packet["manifest"] = _manifest(packet, workbook_payload)
    return packet


def load_packet(pre_review_csv: Path, pre_review_receipt: Path, manifest_path: Path | None = None) -> dict[str, Any]:
    csv_payload = _read_regular(pre_review_csv, maximum=MAX_CSV_BYTES, owner_only=True)
    receipt_payload = _read_regular(pre_review_receipt, maximum=MAX_JSON_BYTES, owner_only=True)
    packet = build_packet(csv_payload, receipt_payload)
    if manifest_path is not None:
        manifest_payload = _read_regular(manifest_path, maximum=MAX_JSON_BYTES, owner_only=True)
        manifest = _strict_json_bytes(manifest_payload, label="H3 workbook manifest")
        _require(manifest == packet["manifest"], "H3 workbook manifest differs from the exact rebuilt packet")
    return packet


def _expected_small_sheets(packet: dict[str, Any]) -> dict[str, list[list[Any]]]:
    return {
        SHEETS[0]: [[_stored_excel_value(value) for value in row] for row in _instruction_rows(packet)],
        SHEETS[1]: [
            ["metric", "value"],
            *[[_stored_excel_value(value) for value in row] for row in _summary_rows(packet)],
        ],
        SHEETS[3]: [
            list(CHANGE_FIELDS),
            *[[_stored_excel_value(item[field]) for field in CHANGE_FIELDS] for item in _change_rows(packet)],
        ],
        SHEETS[4]: [
            list(ANOMALY_FIELDS),
            *[[_stored_excel_value(item[field]) for field in ANOMALY_FIELDS] for item in _anomaly_rows(packet)],
        ],
    }


def _cell_text(value: Any, *, field: str, allow_empty: bool) -> str:
    if value is None:
        value = ""
    _require(isinstance(value, str), f"reviewed field {field} must be text")
    _require(len(value) <= MAX_CELL_TEXT, f"reviewed field {field} exceeds the Excel text limit")
    _require(
        not any(ord(character) < 32 and character not in "\n\t\r" for character in value),
        f"reviewed field {field} contains an illegal control character",
    )
    _require(not value.lstrip().startswith(("=", "+", "@")), f"formula-like input rejected in {field}")
    value = value.strip()
    _require(allow_empty or bool(value), f"reviewed field {field} is required")
    return value


def _kind_and_level(code: str) -> tuple[str, str]:
    if re.fullmatch(r"[1-9]", code):
        return "class", "1"
    if GROUP_RANGE_RE.fullmatch(code):
        return "group_range", "2"
    if re.fullmatch(r"[1-9][0-9]", code):
        return "group", "2"
    if re.fullmatch(r"[1-9][0-9]{2}", code):
        return "first_order", "3"
    if re.fullmatch(r"[1-9][0-9]{3}", code):
        return "second_order", "4"
    raise H3WorkbookError(f"reviewed account code {code!r} has no supported statutory shape")


def _append_note(current: str, addition: str) -> str:
    return addition if not current else f"{current} | {addition}"


def _cell_ref(cell: Any, sheet: str, row: int, column: int) -> str:
    coordinate = getattr(cell, "coordinate", "")
    return f"{sheet}!{coordinate}" if coordinate else f"{sheet}!R{row}C{column}"


def inspect_reviewed_workbook(path: Path, packet: dict[str, Any]) -> dict[str, Any]:
    payload = _read_regular(path, maximum=MAX_WORKBOOK_BYTES, owner_only=True)
    _inspect_xlsx_container(payload)
    modules = _xlsx_imports()
    workbook = modules["load_workbook"](io.BytesIO(payload), read_only=True, data_only=False, keep_links=False)
    _require(workbook.sheetnames == list(SHEETS), "reviewed workbook sheet inventory drifted")
    _require(not getattr(workbook, "_external_links", []), "reviewed workbook contains external links")

    for name, expected_rows in _expected_small_sheets(packet).items():
        sheet = workbook[name]
        _require(
            sheet.max_row == len(expected_rows) and sheet.max_column == len(expected_rows[0]),
            f"reviewed workbook {name} dimensions drifted",
        )
        for row_number, (cells, expected_values) in enumerate(
            zip(sheet.iter_rows(), expected_rows, strict=True),
            start=1,
        ):
            for column_number, (cell, expected) in enumerate(zip(cells, expected_values, strict=True), start=1):
                location = _cell_ref(cell, name, row_number, column_number)
                _require(cell.data_type != "f", f"reviewed workbook contains a formula in {location}")
                _require(cell.value == expected, f"reviewed workbook immutable cell drifted: {location}")

    sheet = workbook[SHEETS[2]]
    _require(
        sheet.max_row == len(packet["rows"]) + 1 and sheet.max_column == len(REVIEW_FIELDS),
        "reviewed workbook review dimensions drifted",
    )
    workbook_rows = sheet.iter_rows()
    header = next(workbook_rows)
    for column_number, (cell, expected) in enumerate(zip(header, REVIEW_FIELDS, strict=True), start=1):
        location = _cell_ref(cell, SHEETS[2], 1, column_number)
        _require(cell.data_type != "f", f"reviewed workbook contains a formula in {location}")
        _require(cell.value == expected, f"reviewed workbook header drifted: {location}")

    outcomes: Counter[str] = Counter()
    final_rows: list[dict[str, str]] = []
    for row_number, (cells, source, static) in enumerate(
        zip(workbook_rows, packet["rows"], packet["static_rows"], strict=True),
        start=2,
    ):
        values: dict[str, Any] = {}
        for column_number, (cell, field) in enumerate(zip(cells, REVIEW_FIELDS, strict=True), start=1):
            location = _cell_ref(cell, SHEETS[2], row_number, column_number)
            _require(cell.data_type != "f", f"reviewed workbook contains a formula in {location}")
            if field in STATIC_FIELDS:
                _require(
                    cell.value == _stored_excel_value(static[field]),
                    f"reviewed workbook immutable cell drifted: {location}",
                )
            values[field] = cell.value

        decision = _cell_text(values["decision"], field="decision", allow_empty=False)
        _require(decision in VALID_DECISIONS, f"invalid H3 decision at row {row_number}")
        final_values = {
            "account_code": _cell_text(values["final_account_code"], field="final_account_code", allow_empty=False),
            "parent_code": _cell_text(values["final_parent_code"], field="final_parent_code", allow_empty=True),
            "account_name_hy": _cell_text(values["final_name_hy"], field="final_name_hy", allow_empty=False),
            "normal_balance": _cell_text(values["final_normal_balance"], field="final_normal_balance", allow_empty=False),
            "statement_section": _cell_text(
                values["final_statement_section"],
                field="final_statement_section",
                allow_empty=False,
            ),
        }
        note = _cell_text(values["reviewer_note"], field="reviewer_note", allow_empty=True)
        _require(len(note) <= MAX_REVIEW_NOTE, f"reviewer note is too long at row {row_number}")
        proposed = {
            "account_code": source["account_code"],
            "parent_code": source["parent_code"],
            "account_name_hy": source["account_name_hy"],
            "normal_balance": source["normal_balance"],
            "statement_section": source["statement_section"],
        }
        changed = {field for field in proposed if final_values[field] != proposed[field]}
        if decision == "APPROVE":
            _require(not changed, f"APPROVE cannot alter proposed fields at row {row_number}")
        elif decision == "CORRECT":
            _require(bool(changed), f"CORRECT must alter at least one proposed field at row {row_number}")
            _require(bool(note), f"CORRECT requires a reviewer note at row {row_number}")
        else:
            _require(not changed, f"REJECT cannot include an unapplied correction at row {row_number}")
            _require(bool(note), f"REJECT requires a reviewer note at row {row_number}")
        _require(
            final_values["normal_balance"] in VALID_NORMAL_BALANCES,
            f"invalid normal balance at row {row_number}",
        )
        _require(
            final_values["statement_section"] in VALID_STATEMENT_SECTIONS,
            f"invalid statement section at row {row_number}",
        )

        final = deepcopy(source)
        final.update(final_values)
        final["account_kind"], final["level"] = _kind_and_level(final["account_code"])
        final["review_status"] = "rejected" if decision == "REJECT" else "approved"
        final["h3_decision"] = decision
        final["h3_reviewer_notes"] = note
        if decision == "CORRECT" or source["extraction_issues"] or source["h3_source_correction"] == "yes":
            detail = f"H3 workbook decision {decision}"
            if changed:
                detail += f"; corrected fields: {','.join(sorted(changed))}"
            if note:
                detail += f"; reviewer note: {note}"
            final["notes"] = _append_note(final["notes"], detail)
        outcomes[decision] += 1
        final_rows.append(final)

    validation = validate_rows(
        final_rows,
        require_approved=True,
        require_provenance=True,
        require_review_fields=True,
    )
    if outcomes["REJECT"]:
        status = "RETURN_FOR_CORRECTION"
    elif validation["status"] != "valid":
        status = "INVALID_REVIEW"
    else:
        status = "READY_FOR_H3_SIGNOFF"
    return {
        "schema_version": 1,
        "status": status,
        "release_effect": "HOLD",
        "gate": GATE,
        "product": PRODUCT,
        "reviewed_workbook_sha256": sha256_bytes(payload),
        "base_workbook_sha256": packet["manifest"]["base_workbook_sha256"],
        "review_set_sha256": packet["review_set_sha256"],
        "row_count": len(final_rows),
        "outcomes": dict(sorted(outcomes.items())),
        "validator": validation,
        "final_rows": final_rows,
        "promotion_authorized": False,
        "native_odoo_accounting_authorized": False,
    }


def _csv_bytes(rows: list[dict[str, str]]) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=EXPECTED_CSV_FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


def export_review(
    *,
    reviewed_workbook: Path,
    packet: dict[str, Any],
    reviewed_csv: Path,
    validator_receipt: Path,
    signoff_template: Path,
) -> dict[str, Any]:
    inspection = inspect_reviewed_workbook(reviewed_workbook, packet)
    _require(
        inspection["status"] == "READY_FOR_H3_SIGNOFF",
        f"reviewed workbook is not exportable: {inspection['status']}",
    )
    csv_payload = _csv_bytes(inspection["final_rows"])
    validator = {
        "schema_version": 1,
        "status": "PASS_H3_REVIEWED_WORKBOOK_EXPORT",
        "release_effect": "READY_FOR_SIGNATURE_NOT_PROMOTED",
        "gate": GATE,
        "product": PRODUCT,
        "reviewed_workbook_sha256": inspection["reviewed_workbook_sha256"],
        "base_workbook_sha256": inspection["base_workbook_sha256"],
        "review_set_sha256": inspection["review_set_sha256"],
        "reviewed_csv_sha256": sha256_bytes(csv_payload),
        "pre_review_csv_sha256": packet["pre_review_csv_sha256"],
        "pre_review_receipt_sha256": packet["pre_review_receipt_sha256"],
        "source_document_sha256": packet["receipt"]["source_document_sha256"],
        "candidate_manifest_sha256": packet["receipt"]["candidate_manifest_sha256"],
        "candidate_csv_sha256": packet["receipt"]["candidate_csv_sha256"],
        "row_count": inspection["row_count"],
        "outcomes": inspection["outcomes"],
        "validator": inspection["validator"],
        "promotion_authorized": False,
        "native_odoo_accounting_authorized": False,
        "accountable_signature_required": True,
    }
    validator_payload = canonical_bytes(validator)
    signoff = {
        "schema_version": SIGNATURE_SCHEMA_VERSION,
        "gate": GATE,
        "decision": "",
        "reviewed_workbook_sha256": sha256_bytes(csv_payload),
        "validator_receipt_sha256": sha256_bytes(validator_payload),
        "candidate_manifest_sha256": packet["receipt"]["candidate_manifest_sha256"],
        "candidate_csv_sha256": packet["receipt"]["candidate_csv_sha256"],
        "source_document_sha256": packet["receipt"]["source_document_sha256"],
        "reviewed_row_count": inspection["row_count"],
        "review_date": "",
        "approval_authority": "",
        "reviewer_identity": "",
        "reviewer_qualification": "",
        "review_scope": REVIEW_SCOPE,
        "provenance": "",
        "ai_generated_accounting_approval": False,
        "declaration": DECLARATION,
    }
    written: list[Path] = []
    try:
        written.append(_write_new(reviewed_csv, csv_payload))
        written.append(_write_new(validator_receipt, validator_payload))
        written.append(_write_new(signoff_template, canonical_bytes(signoff)))
    except Exception:
        for path in written:
            path.unlink(missing_ok=True)
        raise
    return {
        "status": "PASS_H3_REVIEWED_WORKBOOK_EXPORT",
        "reviewed_csv_sha256": sha256_bytes(csv_payload),
        "validator_receipt_sha256": sha256_bytes(validator_payload),
        "reviewed_workbook_sha256": inspection["reviewed_workbook_sha256"],
        "row_count": inspection["row_count"],
        "outcomes": inspection["outcomes"],
        "promotion_authorized": False,
    }


def _command_build(args: argparse.Namespace) -> dict[str, Any]:
    packet = load_packet(args.pre_review_csv, args.pre_review_receipt)
    workbook = _write_new(args.workbook, packet["workbook_bytes"])
    try:
        manifest = _write_new(args.manifest, canonical_bytes(packet["manifest"]))
    except Exception:
        workbook.unlink(missing_ok=True)
        raise
    return {
        "status": "PENDING_H3_ACCOUNTANT_REVIEW",
        "workbook": str(workbook),
        "workbook_sha256": packet["manifest"]["base_workbook_sha256"],
        "manifest": str(manifest),
        "manifest_sha256": sha256_bytes(canonical_bytes(packet["manifest"])),
        "row_count": packet["manifest"]["row_count"],
        "review_tier_counts": packet["manifest"]["review_tier_counts"],
        "promotion_authorized": False,
    }


def _packet_from_args(args: argparse.Namespace) -> dict[str, Any]:
    return load_packet(args.pre_review_csv, args.pre_review_receipt, args.manifest)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    build = commands.add_parser("build")
    build.add_argument("--pre-review-csv", type=Path, required=True)
    build.add_argument("--pre-review-receipt", type=Path, required=True)
    build.add_argument("--workbook", type=Path, required=True)
    build.add_argument("--manifest", type=Path, required=True)

    for name in ("inspect", "export"):
        command = commands.add_parser(name)
        command.add_argument("--pre-review-csv", type=Path, required=True)
        command.add_argument("--pre-review-receipt", type=Path, required=True)
        command.add_argument("--manifest", type=Path, required=True)
        command.add_argument("--reviewed-workbook", type=Path, required=True)
        if name == "export":
            command.add_argument("--reviewed-csv", type=Path, required=True)
            command.add_argument("--validator-receipt", type=Path, required=True)
            command.add_argument("--signoff-template", type=Path, required=True)

    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            result = _command_build(args)
        elif args.command == "inspect":
            packet = _packet_from_args(args)
            inspected = inspect_reviewed_workbook(args.reviewed_workbook, packet)
            result = {key: value for key, value in inspected.items() if key != "final_rows"}
        else:
            result = export_review(
                reviewed_workbook=args.reviewed_workbook,
                packet=_packet_from_args(args),
                reviewed_csv=args.reviewed_csv,
                validator_receipt=args.validator_receipt,
                signoff_template=args.signoff_template,
            )
    except (OSError, H3WorkbookError) as exc:
        print(f"[arlis-coa-h3-workbook] FAIL: {exc}")
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.command == "inspect" and result["status"] != "READY_FOR_H3_SIGNOFF":
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
