#!/usr/bin/env python3
"""Build and validate the exact installed-graph Armenian H2 review packet.

The workbook is a reviewer surface, not approval evidence by itself.  Every
decision is bound to the exact translation graph and expands back to all source
occurrences.  A separate signoff JSON binds the completed workbook before a
receipt can be emitted.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import json
import os
import re
import stat
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.exact_translation_graph import (  # noqa: E402
    APPROVED_REVIEW_STATES,
    PROVENANCE_PREFIX,
    REVIEW_STATE_PREFIX,
    PoEntry,
    load_unique_entries,
    validate,
    validate_translation,
)

COVERAGE_PATH = ROOT / "i18n/coverage.json"
MANIFEST_PATH = ROOT / "data/review/translation_h2_manifest.json"
SIGNOFF_TEMPLATE_PATH = ROOT / "data/review/translation_h2_signoff_template.json"
WORKBOOK_NAME = "a1_suite_translation_h2_review.xlsx"
PRIVATE_ROOT = ROOT / "private/review/translation_h2"
FIXED_TIME = dt.datetime(2000, 1, 1, tzinfo=dt.timezone.utc)
MAX_WORKBOOK_BYTES = 32 * 1024 * 1024
MAX_SIGNOFF_BYTES = 256 * 1024
MAX_CELL_TEXT = 32_767
MAX_REVIEW_NOTE = 5_000
ARMENIAN_RE = re.compile(r"[\u0531-\u0586]")
LATIN_RE = re.compile(r"[A-Za-z]")
COMMERCIAL_RE = re.compile(r"\b(?:Odoo\s+Enterprise|Enterprise\s+Edition|Odoo\.sh)\b", re.I)
CRITICAL_RE = re.compile(
    r"\b(?:account|accounting|audit|bank|cash|credit|debit|employee|finance|invoice|"
    r"journal|ledger|legal|password|payment|payroll|privacy|purchase|security|tax|vat)\b",
    re.I,
)
VISIBLE_REFERENCE_RE = re.compile(
    r"(?:ir\.ui\.(?:menu|view)|ir\.actions|field_description|help:|selection:|arch_db:)"
)
TECHNICAL_RE = re.compile(r"(?:<[^>]+>|%\(?[A-Za-z_]|\{[A-Za-z_]|code:addons/|\b(?:SQL|API|UUID)\b)")
CRITICAL_MODULE_PREFIXES = (
    "account",
    "a1_finance",
    "a1_security",
    "a1_suite_accounting",
    "a1_suite_approvals",
    "a1_suite_budgeting",
    "a1_suite_dynamic_cashflow",
    "auth_",
    "hr",
    "payment",
    "privacy",
    "purchase",
)

DECISION_STATIC_FIELDS = (
    "decision_id",
    "priority",
    "risk_flags",
    "review_states",
    "source",
    "candidate_armenian",
    "context",
    "source_plural",
    "candidate_plural_0",
    "candidate_plural_1",
    "occurrence_count",
    "module_count",
    "modules",
    "origins",
    "source_sha256",
    "candidate_sha256",
    "static_row_sha256",
)
EDITABLE_FIELDS = (
    "decision",
    "corrected_armenian",
    "corrected_plural_0",
    "corrected_plural_1",
    "reviewer_note",
)
REVIEW_FIELDS = DECISION_STATIC_FIELDS + EDITABLE_FIELDS
OCCURRENCE_FIELDS = (
    "occurrence_id",
    "decision_id",
    "module",
    "origin",
    "source_line",
    "review_state",
    "references",
    "provenance",
    "occurrence_sha256",
)
SIGNOFF_DECLARATION = (
    "I reviewed every decision in the exact workbook, preserved immutable source fields, "
    "and understand that automated QA does not replace Armenian linguistic H2 approval."
)


class TranslationH2PacketError(ValueError):
    """Raised when the exact H2 packet or its review evidence is invalid."""


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def canonical_bytes(value: Any) -> bytes:
    return (canonical_json(value) + "\n").encode("utf-8")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def sha256_json(value: Any) -> str:
    return sha256_bytes(canonical_bytes(value))


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise TranslationH2PacketError(message)


def _strict_json(path: Path, *, maximum: int = MAX_SIGNOFF_BYTES) -> dict[str, Any]:
    raw = path.read_bytes()
    _require(0 < len(raw) <= maximum, f"JSON evidence size is invalid: {path}")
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
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs_hook)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise TranslationH2PacketError(f"JSON evidence cannot be parsed: {path}") from exc
    _require(not duplicate and isinstance(value, dict), f"JSON evidence shape is invalid: {path}")
    return value


def _metadata(entry: PoEntry, prefix: str, *, module: str) -> str:
    values = [comment.removeprefix(prefix) for comment in entry.extracted_comments if comment.startswith(prefix)]
    _require(len(values) == 1 and bool(values[0]), f"{module}:{entry.line}: missing or duplicate {prefix.strip()}")
    return values[0]


def _translation_value(entry: PoEntry) -> dict[str, Any]:
    return {
        "singular": entry.msgstr,
        "plural": [[index, value] for index, value in sorted(entry.msgstr_plural.items())],
    }


def _identity_value(entry: PoEntry) -> dict[str, str]:
    return {
        "context": entry.msgctxt,
        "source": entry.msgid,
        "source_plural": entry.msgid_plural,
    }


def _risk_flags(
    *,
    source: PoEntry,
    target: PoEntry,
    modules: list[str],
    references: list[str],
    states: list[str],
    target_conflict: bool,
) -> tuple[str, list[str]]:
    source_text = "\n".join(value for value in (source.msgid, source.msgid_plural) if value)
    target_text = "\n".join(
        value for value in (target.msgstr, *(value for _index, value in sorted(target.msgstr_plural.items()))) if value
    )
    combined = f"{source_text}\n{target_text}"
    flags: set[str] = set()
    if COMMERCIAL_RE.search(combined):
        flags.add("commercial_reference")
    if source_text.strip().casefold() == target_text.strip().casefold():
        flags.add("source_equals_target")
    if LATIN_RE.search(source_text) and not ARMENIAN_RE.search(target_text):
        flags.add("no_armenian_script")
    latin = len(LATIN_RE.findall(target_text))
    armenian = len(ARMENIAN_RE.findall(target_text))
    if latin >= 8 and latin > armenian:
        flags.add("latin_heavy_target")
    if target_conflict:
        flags.add("inconsistent_target_for_identity")
    if any(module.startswith(CRITICAL_MODULE_PREFIXES) for module in modules) or CRITICAL_RE.search(source_text):
        flags.add("critical_domain")
    if any(VISIBLE_REFERENCE_RE.search(reference) for reference in references) and len(source_text) <= 120:
        flags.add("visible_ui")
    if TECHNICAL_RE.search(combined):
        flags.add("markup_or_code")
    if max(len(source_text), len(target_text)) > 500:
        flags.add("long_content")
    if source_text and len(source_text) <= 100 and len(target_text) > max(30, int(len(source_text) * 1.8)):
        flags.add("ui_expansion")
    if "machine_draft" in states:
        flags.add("machine_draft")
    if "automated_qa_only" in states:
        flags.add("automated_qa_only")
    if len(modules) > 1:
        flags.add("shared_decision")

    if flags & {"commercial_reference", "source_equals_target", "no_armenian_script"}:
        priority = "P0"
    elif flags & {"critical_domain", "inconsistent_target_for_identity", "visible_ui"}:
        priority = "P1"
    elif flags & {"machine_draft", "automated_qa_only", "ui_expansion", "long_content"}:
        priority = "P2"
    else:
        priority = "P3"
    return priority, sorted(flags)


def load_full_pending_inventory(root: Path = ROOT) -> dict[str, Any]:
    coverage_path = root / "i18n/coverage.json"
    coverage = _strict_json(coverage_path, maximum=8 * 1024 * 1024)
    graph_status = validate(root)
    _require(not graph_status.get("issues"), "exact translation graph has structural issues")
    _require(graph_status.get("structurally_complete") is True, "exact translation graph is not structurally complete")
    _require(graph_status.get("graph_sha256") == coverage.get("graph_sha256"), "coverage graph identity drifted")
    _require(graph_status.get("review_pending") == coverage.get("review_pending"), "coverage review count drifted")
    modules = coverage.get("modules")
    _require(isinstance(modules, dict) and modules, "coverage module inventory is invalid")

    pending: list[dict[str, Any]] = []
    identity_targets: dict[str, set[str]] = defaultdict(set)
    for module in sorted(modules):
        pot_path = root / "i18n/exact_pot" / f"{module}.pot"
        overlay_path = root / "i18n/overlays" / module / "hy.po"
        source_entries = load_unique_entries(pot_path)
        target_entries = load_unique_entries(overlay_path)
        _require(set(source_entries) == set(target_entries), f"{module}: exact source/overlay identities drifted")
        origin = modules[module].get("origin")
        _require(origin in {"a1", "oca", "odoo"}, f"{module}: invalid module origin")
        for identity, source in source_entries.items():
            target = target_entries[identity]
            review_state = _metadata(target, REVIEW_STATE_PREFIX, module=module)
            provenance = _metadata(target, PROVENANCE_PREFIX, module=module)
            target_hash = sha256_json(_translation_value(target))
            identity_hash = sha256_json(_identity_value(source))
            identity_targets[identity_hash].add(target_hash)
            if review_state in APPROVED_REVIEW_STATES:
                continue
            occurrence_payload = {
                "module": module,
                "identity": _identity_value(source),
                "target": _translation_value(target),
            }
            pending.append(
                {
                    "source": source,
                    "target": target,
                    "module": module,
                    "origin": origin,
                    "review_state": review_state,
                    "provenance": provenance,
                    "identity_hash": identity_hash,
                    "group_hash": sha256_json(
                        {"identity": _identity_value(source), "target": _translation_value(target)}
                    ),
                    "occurrence_id": sha256_json(occurrence_payload),
                }
            )

    _require(len(pending) == coverage.get("review_pending"), "pending inventory does not reconcile to coverage")
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in pending:
        grouped[item["group_hash"]].append(item)

    decisions: list[dict[str, Any]] = []
    occurrences: list[dict[str, Any]] = []
    for group_hash, items in sorted(grouped.items()):
        first = items[0]
        source: PoEntry = first["source"]
        target: PoEntry = first["target"]
        modules_here = sorted({item["module"] for item in items})
        origins = sorted({item["origin"] for item in items})
        states = sorted({item["review_state"] for item in items})
        references = sorted({reference for item in items for reference in item["source"].references})
        priority, risk_flags = _risk_flags(
            source=source,
            target=target,
            modules=modules_here,
            references=references,
            states=states,
            target_conflict=len(identity_targets[first["identity_hash"]]) > 1,
        )
        decision_id = f"H2-{group_hash.upper()}"
        static = {
            "decision_id": decision_id,
            "priority": priority,
            "risk_flags": "; ".join(risk_flags),
            "review_states": "; ".join(states),
            "source": source.msgid,
            "candidate_armenian": target.msgstr,
            "context": source.msgctxt,
            "source_plural": source.msgid_plural,
            "candidate_plural_0": target.msgstr_plural.get(0, ""),
            "candidate_plural_1": target.msgstr_plural.get(1, ""),
            "occurrence_count": len(items),
            "module_count": len(modules_here),
            "modules": "\n".join(modules_here),
            "origins": "; ".join(origins),
            "source_sha256": sha256_json(_identity_value(source)),
            "candidate_sha256": sha256_json(_translation_value(target)),
        }
        static["static_row_sha256"] = sha256_json(static)
        decisions.append({**static, **{field: "" for field in EDITABLE_FIELDS}})
        for item in items:
            occurrence = {
                "occurrence_id": item["occurrence_id"],
                "decision_id": decision_id,
                "module": item["module"],
                "origin": item["origin"],
                "source_line": item["source"].line,
                "review_state": item["review_state"],
                "references": "\n".join(sorted(item["source"].references)),
                "provenance": item["provenance"],
            }
            occurrence["occurrence_sha256"] = sha256_json(occurrence)
            occurrences.append(occurrence)

    priority_order = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}
    decisions.sort(key=lambda item: (priority_order[item["priority"]], item["source"].casefold(), item["decision_id"]))
    occurrences.sort(key=lambda item: (item["decision_id"], item["module"], item["occurrence_id"]))
    decision_ids = {item["decision_id"] for item in decisions}
    _require(len(decision_ids) == len(decisions), "deduplicated decision identities collided")
    _require(all(item["decision_id"] in decision_ids for item in occurrences), "occurrence decision linkage is invalid")
    _require(len(occurrences) == len(pending), "occurrence inventory does not reconcile")

    return {
        "coverage": coverage,
        "decisions": decisions,
        "occurrences": occurrences,
        "priority_counts": dict(sorted(Counter(item["priority"] for item in decisions).items())),
        "risk_counts": dict(
            sorted(
                Counter(
                    flag
                    for item in decisions
                    for flag in item["risk_flags"].split("; ")
                    if flag
                ).items()
            )
        ),
        "review_state_counts": dict(sorted(Counter(item["review_state"] for item in occurrences).items())),
    }


def load_pending_inventory(root: Path = ROOT) -> dict[str, Any]:
    """Return only the exact-graph decisions not covered by signed content evidence."""

    full = load_full_pending_inventory(root)
    from scripts import translation_h2_carryforward

    carryforward = translation_h2_carryforward.validate_public_manifest(full, root=root)
    covered = set(carryforward["covered_decision_ids"])
    decisions = [item for item in full["decisions"] if item["decision_id"] not in covered]
    decision_ids = {item["decision_id"] for item in decisions}
    occurrences = [item for item in full["occurrences"] if item["decision_id"] in decision_ids]
    _require(
        len(decisions) == carryforward["uncovered_decisions"]
        and len(occurrences) == carryforward["uncovered_occurrences"],
        "signed H2 carry-forward does not reconcile to the uncovered packet",
    )
    return {
        "coverage": full["coverage"],
        "carryforward": carryforward,
        "decisions": decisions,
        "occurrences": occurrences,
        "priority_counts": dict(sorted(Counter(item["priority"] for item in decisions).items())),
        "risk_counts": dict(
            sorted(
                Counter(
                    flag
                    for item in decisions
                    for flag in item["risk_flags"].split("; ")
                    if flag
                ).items()
            )
        ),
        "review_state_counts": dict(sorted(Counter(item["review_state"] for item in occurrences).items())),
    }


def _xlsx_imports() -> dict[str, Any]:
    try:
        from openpyxl import Workbook, load_workbook
        from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
        from openpyxl.formatting.rule import FormulaRule
        from openpyxl.styles import Alignment, Font, PatternFill, Protection
        from openpyxl.worksheet.datavalidation import DataValidation
    except ImportError as exc:
        raise TranslationH2PacketError(
            "openpyxl 3.1.5 is required; install the pinned requirements.txt runtime"
        ) from exc
    return {
        "Workbook": Workbook,
        "load_workbook": load_workbook,
        "ILLEGAL_CHARACTERS_RE": ILLEGAL_CHARACTERS_RE,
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
    _require(len(value) <= MAX_CELL_TEXT, "translation packet contains an Excel cell longer than 32,767 characters")
    _require(not any(ord(character) < 32 and character not in "\n\t\r" for character in value), "translation packet contains an illegal control character")
    if value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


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
    return output.getvalue()


def _style_table(sheet: Any, fields: tuple[str, ...], widths: dict[str, float], modules: dict[str, Any]) -> None:
    Font = modules["Font"]
    PatternFill = modules["PatternFill"]
    Alignment = modules["Alignment"]
    header_fill = PatternFill("solid", fgColor="1E3A3A")
    for cell in sheet[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = header_fill
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    for index, field in enumerate(fields, start=1):
        sheet.column_dimensions[sheet.cell(1, index).column_letter].width = widths.get(field, 18)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    sheet.sheet_view.showGridLines = False


def _packet_set_sha256(inventory: dict[str, Any]) -> str:
    return sha256_json(
        {
            "graph_sha256": inventory["coverage"]["graph_sha256"],
            "decisions": [
                {field: row[field] for field in DECISION_STATIC_FIELDS}
                for row in inventory["decisions"]
            ],
            "occurrences": inventory["occurrences"],
        }
    )


def _instruction_rows(inventory: dict[str, Any]) -> list[tuple[Any, Any]]:
    coverage = inventory["coverage"]
    carryforward = inventory.get("carryforward", {})
    decisions = inventory["decisions"]
    occurrences = inventory["occurrences"]
    return [
        ("A1 Suite Armenian linguistic H2", "Exact installed-graph uncovered human review packet"),
        ("Graph SHA-256", coverage["graph_sha256"]),
        ("Packet set SHA-256", _packet_set_sha256(inventory)),
        ("Signed carry-forward decisions", carryforward.get("covered_decisions", 0)),
        ("Signed carry-forward occurrences", carryforward.get("covered_occurrences", 0)),
        ("Occurrence decisions pending", len(occurrences)),
        ("Deduplicated reviewer decisions", len(decisions)),
        ("Saved repeated decisions", len(occurrences) - len(decisions)),
        ("Review rule", "Edit only the five purple columns on the Review sheet."),
        ("APPROVE", "Current Armenian candidate is correct for every listed occurrence."),
        ("CORRECT", "Enter a structurally valid replacement; catalog update and re-review remain required."),
        ("REJECT", "Explain the issue in Reviewer note; H2 remains on HOLD."),
        ("Armenian", "Յուրաքանչյուր տող ստուգեք ըստ աղբյուրի, համատեքստի եւ բոլոր կիրառման վայրերի։"),
        ("Important", "Automated QA and this unsigned workbook never satisfy H2 by themselves."),
    ]


def _summary_rows(inventory: dict[str, Any]) -> list[tuple[Any, Any]]:
    coverage = inventory["coverage"]
    carryforward = inventory.get("carryforward", {})
    decisions = inventory["decisions"]
    occurrences = inventory["occurrences"]
    rows: list[tuple[Any, Any]] = [
        ("status", "PENDING_HUMAN_H2"),
        ("release_effect", "HOLD"),
        ("graph_sha256", coverage["graph_sha256"]),
        ("installed_modules_sha256", coverage["installed_modules_sha256"]),
        ("source_inventory_sha256", coverage["source_inventory_sha256"]),
        ("packet_set_sha256", _packet_set_sha256(inventory)),
        ("exact_graph_review_pending_occurrences", coverage.get("review_pending", len(occurrences))),
        ("carryforward_covered_decisions", carryforward.get("covered_decisions", 0)),
        ("carryforward_covered_occurrences", carryforward.get("covered_occurrences", 0)),
        ("decision_count", len(decisions)),
        ("occurrence_count", len(occurrences)),
        ("deduplication_savings", len(occurrences) - len(decisions)),
    ]
    rows.extend((f"priority_{key}", value) for key, value in inventory["priority_counts"].items())
    rows.extend((f"state_{key}", value) for key, value in inventory["review_state_counts"].items())
    return rows


def build_workbook(inventory: dict[str, Any]) -> bytes:
    modules = _xlsx_imports()
    Workbook = modules["Workbook"]
    Alignment = modules["Alignment"]
    Font = modules["Font"]
    PatternFill = modules["PatternFill"]
    Protection = modules["Protection"]
    DataValidation = modules["DataValidation"]
    FormulaRule = modules["FormulaRule"]

    coverage = inventory["coverage"]
    decisions = inventory["decisions"]
    occurrences = inventory["occurrences"]
    workbook = Workbook()
    workbook.properties.creator = "A1 Suite translation H2 packet builder"
    workbook.properties.lastModifiedBy = "A1 Suite translation H2 packet builder"
    workbook.properties.created = FIXED_TIME.replace(tzinfo=None)
    workbook.properties.modified = FIXED_TIME.replace(tzinfo=None)
    workbook.properties.title = "A1 Suite Armenian H2 review"
    workbook.properties.subject = coverage["graph_sha256"]
    if getattr(workbook, "calculation", None) is not None:
        workbook.calculation.calcMode = "manual"
        workbook.calculation.fullCalcOnLoad = False
        workbook.calculation.forceFullCalc = False
        workbook.calculation.calcId = 0

    instructions = workbook.active
    instructions.title = "Instructions"
    for row in _instruction_rows(inventory):
        instructions.append([_excel_text(value) for value in row])
    instructions.column_dimensions["A"].width = 30
    instructions.column_dimensions["B"].width = 110
    for row in instructions.iter_rows():
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    instructions["A1"].font = Font(bold=True, color="FFFFFF")
    instructions["B1"].font = Font(bold=True, color="FFFFFF")
    instructions["A1"].fill = PatternFill("solid", fgColor="1E3A3A")
    instructions["B1"].fill = PatternFill("solid", fgColor="1E3A3A")
    instructions.sheet_view.showGridLines = False
    instructions.protection.sheet = True
    instructions.protection.set_password("A1Review")

    summary = workbook.create_sheet("Summary")
    summary.append(["metric", "value"])
    for row in _summary_rows(inventory):
        summary.append([_excel_text(value) for value in row])
    _style_table(summary, ("metric", "value"), {"metric": 42, "value": 82}, modules)
    summary.protection.sheet = True
    summary.protection.set_password("A1Review")

    review = workbook.create_sheet("Review")
    review.append(list(REVIEW_FIELDS))
    for record in decisions:
        review.append([_excel_text(record[field]) for field in REVIEW_FIELDS])
    _style_table(
        review,
        REVIEW_FIELDS,
        {
            "decision_id": 30,
            "priority": 9,
            "risk_flags": 38,
            "review_states": 28,
            "source": 55,
            "candidate_armenian": 55,
            "context": 24,
            "source_plural": 40,
            "candidate_plural_0": 40,
            "candidate_plural_1": 40,
            "occurrence_count": 13,
            "module_count": 12,
            "modules": 34,
            "origins": 14,
            "source_sha256": 17,
            "candidate_sha256": 17,
            "static_row_sha256": 17,
            "decision": 14,
            "corrected_armenian": 55,
            "corrected_plural_0": 40,
            "corrected_plural_1": 40,
            "reviewer_note": 45,
        },
        modules,
    )
    review.row_dimensions[1].height = 32
    editable_start = len(DECISION_STATIC_FIELDS) + 1
    editable_fill = PatternFill("solid", fgColor="E4D8FA")
    for row in review.iter_rows(min_row=2, max_row=review.max_row):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        for cell in row[editable_start - 1 :]:
            cell.fill = editable_fill
            cell.protection = Protection(locked=False)
    for column in range(15, 18):
        review.column_dimensions[review.cell(1, column).column_letter].hidden = True
    decision_column = review.cell(1, editable_start).column_letter
    validation = DataValidation(type="list", formula1='"APPROVE,CORRECT,REJECT"', allow_blank=False)
    validation.error = "Choose APPROVE, CORRECT, or REJECT."
    validation.errorTitle = "Invalid H2 decision"
    validation.prompt = "Review this candidate in every listed occurrence."
    validation.promptTitle = "Armenian H2"
    review.add_data_validation(validation)
    validation.add(f"{decision_column}2:{decision_column}{review.max_row}")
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
    review.protection.selectUnlockedCells = False
    review.protection.set_password("A1Review")

    occurrence_sheet = workbook.create_sheet("Occurrences")
    occurrence_sheet.append(list(OCCURRENCE_FIELDS))
    for record in occurrences:
        occurrence_sheet.append([_excel_text(record[field]) for field in OCCURRENCE_FIELDS])
    _style_table(
        occurrence_sheet,
        OCCURRENCE_FIELDS,
        {
            "occurrence_id": 18,
            "decision_id": 30,
            "module": 32,
            "origin": 10,
            "source_line": 12,
            "review_state": 24,
            "references": 80,
            "provenance": 65,
            "occurrence_sha256": 18,
        },
        modules,
    )
    for row in occurrence_sheet.iter_rows(min_row=2, max_row=occurrence_sheet.max_row):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    occurrence_sheet.column_dimensions["A"].hidden = True
    occurrence_sheet.column_dimensions["I"].hidden = True
    occurrence_sheet.protection.sheet = True
    occurrence_sheet.protection.autoFilter = False
    occurrence_sheet.protection.sort = False
    occurrence_sheet.protection.set_password("A1Review")

    buffer = io.BytesIO()
    workbook.save(buffer)
    payload = _canonicalize_xlsx(buffer.getvalue())
    _require(len(payload) <= MAX_WORKBOOK_BYTES, "generated H2 workbook exceeds the bounded size")
    return payload


def build_packet(root: Path = ROOT) -> dict[str, Any]:
    inventory = load_pending_inventory(root)
    workbook_bytes = build_workbook(inventory)
    coverage = inventory["coverage"]
    decisions = inventory["decisions"]
    occurrences = inventory["occurrences"]
    carryforward = inventory["carryforward"]
    packet_set_sha256 = _packet_set_sha256(inventory)
    workbook_sha256 = sha256_bytes(workbook_bytes)
    scope = "Exact installed A1 Suite Armenian graph decisions not covered by signed exact-content H2 evidence"
    signoff_template = {
        "schema_version": 1,
        "gate": "TRANSLATION_H2",
        "scope": scope,
        "graph_sha256": coverage["graph_sha256"],
        "packet_set_sha256": packet_set_sha256,
        "carryforward_manifest_sha256": sha256_file(root / "data/review/translation_h2_carryforward_manifest.json"),
        "carryforward_covered_decisions": carryforward["covered_decisions"],
        "carryforward_covered_occurrences": carryforward["covered_occurrences"],
        "base_workbook_sha256": workbook_sha256,
        "reviewed_workbook_sha256": "",
        "reviewer_identity": "",
        "reviewer_authority": "",
        "reviewer_qualification": "",
        "review_date": "",
        "decision": "",
        "evidence": "",
        "declaration": SIGNOFF_DECLARATION,
    }
    signoff_bytes = canonical_bytes(signoff_template)
    graph_fragment = coverage["graph_sha256"][:12]
    manifest = {
        "schema_version": 1,
        "status": "PENDING_HUMAN_H2",
        "release_effect": "HOLD",
        "human_review_required": True,
        "automated_qa_is_h2_approval": False,
        "scope": scope,
        "graph_sha256": coverage["graph_sha256"],
        "install_matrix_sha256": coverage["install_matrix_sha256"],
        "installed_modules_sha256": coverage["installed_modules_sha256"],
        "source_inventory_sha256": coverage["source_inventory_sha256"],
        "coverage_sha256": sha256_file(root / "i18n/coverage.json"),
        "installed_modules": coverage["totals"]["modules"],
        "exact_graph_review_pending_occurrences": coverage["review_pending"],
        "carryforward_manifest": "data/review/translation_h2_carryforward_manifest.json",
        "carryforward_manifest_sha256": sha256_file(root / "data/review/translation_h2_carryforward_manifest.json"),
        "carryforward_covered_decisions": carryforward["covered_decisions"],
        "carryforward_covered_occurrences": carryforward["covered_occurrences"],
        "occurrence_count": len(occurrences),
        "decision_count": len(decisions),
        "deduplication_savings": len(occurrences) - len(decisions),
        "priority_counts": inventory["priority_counts"],
        "risk_counts": inventory["risk_counts"],
        "review_state_counts": inventory["review_state_counts"],
        "packet_set_sha256": packet_set_sha256,
        "workbook_name": WORKBOOK_NAME,
        "base_workbook_sha256": workbook_sha256,
        "private_output_hint": f"private/review/translation_h2/{graph_fragment}/{WORKBOOK_NAME}",
        "signoff_template": SIGNOFF_TEMPLATE_PATH.relative_to(root).as_posix(),
        "signoff_template_sha256": sha256_bytes(signoff_bytes),
        "validation_contract": {
            "signed_content_carryforward_exact_match_only": True,
            "immutable_source_cells": True,
            "all_occurrences_traceable": True,
            "formula_and_external_link_rejection": True,
            "structural_validation_for_corrections": True,
            "separate_workbook_bound_signoff": True,
            "corrections_require_catalog_update_and_re_review": True,
        },
    }
    return {
        "inventory": inventory,
        "manifest": manifest,
        "manifest_bytes": json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8") + b"\n",
        "signoff_template": signoff_template,
        "signoff_bytes": signoff_bytes,
        "workbook_bytes": workbook_bytes,
    }


def expected_public_files(root: Path = ROOT) -> dict[Path, bytes]:
    packet = build_packet(root)
    return {
        root / "data/review/translation_h2_manifest.json": packet["manifest_bytes"],
        root / "data/review/translation_h2_signoff_template.json": packet["signoff_bytes"],
    }


def write_public_files(root: Path = ROOT) -> dict[str, Any]:
    packet = build_packet(root)
    for path, payload in {
        root / "data/review/translation_h2_manifest.json": packet["manifest_bytes"],
        root / "data/review/translation_h2_signoff_template.json": packet["signoff_bytes"],
    }.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
    return packet["manifest"]


def check_public_files(root: Path = ROOT, *, packet: dict[str, Any] | None = None) -> dict[str, Any]:
    packet = packet or build_packet(root)
    expected = {
        root / "data/review/translation_h2_manifest.json": packet["manifest_bytes"],
        root / "data/review/translation_h2_signoff_template.json": packet["signoff_bytes"],
    }
    for path, payload in expected.items():
        try:
            actual = path.read_bytes()
        except OSError as exc:
            raise TranslationH2PacketError(f"committed H2 artifact is missing: {path.relative_to(root)}") from exc
        _require(actual == payload, f"committed H2 artifact drifted: {path.relative_to(root)}")
    return packet["manifest"]


def _owner_directory(path: Path) -> Path:
    candidate = path.expanduser().absolute()
    if not candidate.exists():
        candidate.mkdir(parents=True, mode=0o700)
        os.chmod(candidate, 0o700)
    try:
        metadata = os.lstat(candidate)
    except OSError as exc:
        raise TranslationH2PacketError("owner-only packet directory cannot be inspected") from exc
    _require(
        stat.S_ISDIR(metadata.st_mode)
        and not stat.S_ISLNK(metadata.st_mode)
        and metadata.st_uid == os.getuid()
        and not stat.S_IMODE(metadata.st_mode) & 0o077,
        "H2 packet directory must be owner-only (0700)",
    )
    return candidate


def _write_owner_file(path: Path, payload: bytes, *, allow_exact: bool = False) -> Path:
    candidate = path.expanduser().absolute()
    _owner_directory(candidate.parent)
    if candidate.exists():
        _require(allow_exact and not candidate.is_symlink() and candidate.read_bytes() == payload, f"refusing to overwrite H2 evidence: {candidate}")
        os.chmod(candidate, 0o600)
        return candidate
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(candidate, 0o600)
    except OSError as exc:
        raise TranslationH2PacketError(f"H2 owner file cannot be written: {candidate}") from exc
    return candidate


def write_private_packet(output_dir: Path | None = None, *, root: Path = ROOT) -> dict[str, Any]:
    packet = build_packet(root)
    manifest = packet["manifest"]
    directory = output_dir or (root / "private/review/translation_h2" / manifest["graph_sha256"][:12])
    directory = _owner_directory(directory)
    workbook_path = _write_owner_file(directory / WORKBOOK_NAME, packet["workbook_bytes"], allow_exact=True)
    template_path = _write_owner_file(directory / "translation_h2_signoff_template.json", packet["signoff_bytes"], allow_exact=True)
    readme = (
        b"A1 Suite Armenian H2 review\n\n"
        b"1. Open the XLSX and edit only the purple Review columns.\n"
        b"2. Complete every decision.\n"
        b"3. Run prepare-signoff against the reviewed workbook.\n"
        b"4. Complete the generated JSON and run validate-reviewed.\n"
        b"5. H2 remains HOLD until a valid receipt is applied to the exact graph.\n"
    )
    _write_owner_file(directory / "README.txt", readme, allow_exact=True)
    return {
        "directory": str(directory),
        "workbook": str(workbook_path),
        "workbook_sha256": sha256_file(workbook_path),
        "signoff_template": str(template_path),
        "decision_count": manifest["decision_count"],
        "occurrence_count": manifest["occurrence_count"],
        "status": manifest["status"],
    }


def _inspect_xlsx_container(path: Path) -> None:
    _require(path.is_file() and not path.is_symlink(), "reviewed workbook must be a regular file")
    size = path.stat().st_size
    _require(0 < size <= MAX_WORKBOOK_BYTES, "reviewed workbook size is invalid")
    try:
        with zipfile.ZipFile(path, "r") as archive:
            names = archive.namelist()
            _require(len(names) == len(set(names)), "reviewed workbook contains duplicate ZIP members")
            forbidden = (
                "xl/externalLinks/",
                "xl/embeddings/",
                "xl/activeX/",
                "xl/connections.xml",
                "xl/vbaProject.bin",
            )
            _require(not any(name.startswith(forbidden) for name in names), "reviewed workbook contains forbidden active or external content")
            for name in names:
                if name.endswith(".rels"):
                    _require(b'TargetMode="External"' not in archive.read(name), "reviewed workbook contains an external relationship")
    except (OSError, zipfile.BadZipFile) as exc:
        raise TranslationH2PacketError("reviewed workbook is not a valid XLSX container") from exc


def _cell_text(value: Any, *, field: str, allow_empty: bool = True) -> str:
    if value is None:
        value = ""
    _require(isinstance(value, str), f"reviewed field {field} must be text")
    _require(len(value) <= MAX_CELL_TEXT, f"reviewed field {field} is too long")
    _require(not any(ord(character) < 32 and character not in "\n\t\r" for character in value), f"reviewed field {field} contains a control character")
    _require(allow_empty or bool(value.strip()), f"reviewed field {field} is required")
    return value


def validate_decision_input(
    expected_row: dict[str, Any],
    *,
    decision: Any,
    corrected_armenian: Any = "",
    corrected_plural_0: Any = "",
    corrected_plural_1: Any = "",
    reviewer_note: Any = "",
    location: str = "decision",
) -> dict[str, Any]:
    decision_text = _cell_text(decision, field="decision", allow_empty=False)
    _require(decision_text in {"APPROVE", "CORRECT", "REJECT"}, f"invalid H2 decision at {location}")
    corrected = _cell_text(corrected_armenian, field="corrected_armenian")
    plural_0 = _cell_text(corrected_plural_0, field="corrected_plural_0")
    plural_1 = _cell_text(corrected_plural_1, field="corrected_plural_1")
    note = _cell_text(reviewer_note, field="reviewer_note")
    _require(len(note) <= MAX_REVIEW_NOTE, f"reviewer note is too long at {location}")
    for field_name, value in (
        ("corrected_armenian", corrected),
        ("corrected_plural_0", plural_0),
        ("corrected_plural_1", plural_1),
        ("reviewer_note", note),
    ):
        _require(
            not value.lstrip().startswith(("=", "+", "@")),
            f"formula-like reviewer input rejected in {field_name} at {location}",
        )

    correction: dict[str, Any] | None = None
    if decision_text == "APPROVE":
        _require(
            not any(value for value in (corrected, plural_0, plural_1)),
            f"APPROVE cannot include a correction at {location}",
        )
    elif decision_text == "REJECT":
        _require(bool(note.strip()), f"REJECT requires a reviewer note at {location}")
        _require(
            not any(value for value in (corrected, plural_0, plural_1)),
            f"REJECT cannot include an unapplied correction at {location}",
        )
    else:
        source = PoEntry(
            msgctxt=expected_row["context"],
            msgid=expected_row["source"],
            msgid_plural=expected_row["source_plural"],
        )
        if source.msgid_plural:
            _require(
                not corrected and bool(plural_0.strip()) and bool(plural_1.strip()),
                f"plural CORRECT requires forms 0 and 1 at {location}",
            )
            candidate = PoEntry(
                msgctxt=source.msgctxt,
                msgid=source.msgid,
                msgid_plural=source.msgid_plural,
                msgstr_plural={0: plural_0, 1: plural_1},
            )
        else:
            _require(
                bool(corrected.strip()) and not plural_0 and not plural_1,
                f"singular CORRECT requires one replacement at {location}",
            )
            candidate = PoEntry(msgctxt=source.msgctxt, msgid=source.msgid, msgstr=corrected)
        issues = validate_translation(source, candidate)
        _require(not issues, f"invalid Armenian correction at {location}: {', '.join(issues)}")
        _require(
            _translation_value(candidate)
            != {
                "singular": expected_row["candidate_armenian"],
                "plural": [
                    *([[0, expected_row["candidate_plural_0"]]] if expected_row["candidate_plural_0"] else []),
                    *([[1, expected_row["candidate_plural_1"]]] if expected_row["candidate_plural_1"] else []),
                ],
            },
            f"CORRECT must differ from the current candidate at {location}",
        )
        correction = {
            "decision_id": expected_row["decision_id"],
            "corrected_translation_sha256": sha256_json(_translation_value(candidate)),
            "occurrence_count": expected_row["occurrence_count"],
        }
    return {
        "decision": decision_text,
        "corrected_armenian": corrected,
        "corrected_plural_0": plural_0,
        "corrected_plural_1": plural_1,
        "reviewer_note": note,
        "correction": correction,
    }


def inspect_reviewed_workbook(path: Path, packet: dict[str, Any]) -> dict[str, Any]:
    _inspect_xlsx_container(path)
    modules = _xlsx_imports()
    load_workbook = modules["load_workbook"]
    reviewed = load_workbook(path, read_only=True, data_only=False, keep_links=False)
    expected_sheets = ["Instructions", "Summary", "Review", "Occurrences"]
    _require(reviewed.sheetnames == expected_sheets, "reviewed workbook sheet inventory drifted")
    _require(not getattr(reviewed, "_external_links", []), "reviewed workbook contains external links")

    inventory = packet["inventory"]
    decisions = inventory["decisions"]
    occurrences = inventory["occurrences"]

    expected_small_sheets = {
        "Instructions": [[_excel_text(value) for value in row] for row in _instruction_rows(inventory)],
        "Summary": [
            ["metric", "value"],
            *[[_excel_text(value) for value in row] for row in _summary_rows(inventory)],
        ],
    }
    for name, expected_rows in expected_small_sheets.items():
        sheet = reviewed[name]
        _require(
            sheet.max_row == len(expected_rows) and sheet.max_column == len(expected_rows[0]),
            f"reviewed workbook {name} dimensions drifted",
        )
        for cells, expected_values in zip(sheet.iter_rows(), expected_rows, strict=True):
            for cell, expected_value in zip(cells, expected_values, strict=True):
                _require(cell.data_type != "f", f"reviewed workbook contains a formula in {name}!{cell.coordinate}")
                _require(
                    cell.value == expected_value,
                    f"reviewed workbook immutable cell drifted: {name}!{cell.coordinate}",
                )

    occurrence_sheet = reviewed["Occurrences"]
    _require(
        occurrence_sheet.max_row == len(occurrences) + 1
        and occurrence_sheet.max_column == len(OCCURRENCE_FIELDS),
        "reviewed workbook Occurrences dimensions drifted",
    )
    occurrence_rows = occurrence_sheet.iter_rows()
    occurrence_header = next(occurrence_rows)
    for cell, expected_value in zip(occurrence_header, OCCURRENCE_FIELDS, strict=True):
        _require(cell.data_type != "f", f"reviewed workbook contains a formula in Occurrences!{cell.coordinate}")
        _require(cell.value == expected_value, f"reviewed workbook immutable cell drifted: Occurrences!{cell.coordinate}")
    for cells, expected_record in zip(occurrence_rows, occurrences, strict=True):
        for cell, field in zip(cells, OCCURRENCE_FIELDS, strict=True):
            _require(cell.data_type != "f", f"reviewed workbook contains a formula in Occurrences!{cell.coordinate}")
            _require(
                cell.value == _stored_excel_value(expected_record[field]),
                f"reviewed workbook immutable cell drifted: Occurrences!{cell.coordinate}",
            )

    sheet = reviewed["Review"]
    _require(
        sheet.max_row == len(decisions) + 1 and sheet.max_column == len(REVIEW_FIELDS),
        "reviewed workbook Review dimensions drifted",
    )
    review_rows = sheet.iter_rows()
    review_header = next(review_rows)
    for cell, expected_value in zip(review_header, REVIEW_FIELDS, strict=True):
        _require(cell.data_type != "f", f"reviewed workbook contains a formula in Review!{cell.coordinate}")
        _require(cell.value == expected_value, f"reviewed workbook immutable cell drifted: Review!{cell.coordinate}")

    outcomes = Counter()
    corrections: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row_number, (cells, expected_row) in enumerate(zip(review_rows, decisions, strict=True), start=2):
        row: dict[str, Any] = {}
        for cell, field in zip(cells, REVIEW_FIELDS, strict=True):
            _require(cell.data_type != "f", f"reviewed workbook contains a formula in Review!{cell.coordinate}")
            if field in DECISION_STATIC_FIELDS:
                _require(
                    cell.value == _stored_excel_value(expected_row[field]),
                    f"reviewed workbook immutable cell drifted: Review!{cell.coordinate}",
                )
            row[field] = cell.value
        decision_id = expected_row["decision_id"]
        _require(decision_id not in seen, f"duplicate H2 decision at row {row_number}")
        seen.add(decision_id)
        validated = validate_decision_input(
            expected_row,
            decision=row["decision"],
            corrected_armenian=row["corrected_armenian"],
            corrected_plural_0=row["corrected_plural_0"],
            corrected_plural_1=row["corrected_plural_1"],
            reviewer_note=row["reviewer_note"],
            location=f"row {row_number}",
        )
        if validated["correction"]:
            corrections.append(validated["correction"])
        outcomes[validated["decision"]] += 1
    _require(seen == {item["decision_id"] for item in decisions}, "reviewed H2 decision coverage is incomplete")
    return {
        "reviewed_workbook_sha256": sha256_file(path),
        "decision_count": len(seen),
        "outcomes": dict(sorted(outcomes.items())),
        "corrections": corrections,
        "correction_set_sha256": sha256_json(corrections),
        "expected_signoff_decision": "RETURN_FOR_CORRECTION" if outcomes["CORRECT"] or outcomes["REJECT"] else "APPROVE_H2",
    }


def prepare_signoff(reviewed_workbook: Path, output: Path, *, root: Path = ROOT) -> Path:
    packet = build_packet(root)
    result = inspect_reviewed_workbook(reviewed_workbook, packet)
    signoff = dict(packet["signoff_template"])
    signoff["reviewed_workbook_sha256"] = result["reviewed_workbook_sha256"]
    signoff["decision"] = result["expected_signoff_decision"]
    return _write_owner_file(output, canonical_bytes(signoff))


def _review_date(value: Any) -> str:
    _require(isinstance(value, str), "H2 review date must be text")
    try:
        parsed = dt.date.fromisoformat(value)
    except ValueError as exc:
        raise TranslationH2PacketError("H2 review date must be YYYY-MM-DD") from exc
    _require(parsed <= dt.date.today(), "H2 review date cannot be in the future")
    return parsed.isoformat()


def validate_reviewed(reviewed_workbook: Path, signoff_path: Path, *, root: Path = ROOT) -> dict[str, Any]:
    packet = build_packet(root)
    check_public_files(root, packet=packet)
    review = inspect_reviewed_workbook(reviewed_workbook, packet)
    signoff = _strict_json(signoff_path)
    expected_fields = set(packet["signoff_template"])
    _require(set(signoff) == expected_fields, "H2 signoff fields drifted")
    immutable_fields = {
        "schema_version",
        "gate",
        "scope",
        "graph_sha256",
        "packet_set_sha256",
        "carryforward_manifest_sha256",
        "carryforward_covered_decisions",
        "carryforward_covered_occurrences",
        "base_workbook_sha256",
        "declaration",
    }
    _require(
        all(signoff[field] == packet["signoff_template"][field] for field in immutable_fields),
        "H2 signoff is not bound to the current packet",
    )
    _require(signoff["reviewed_workbook_sha256"] == review["reviewed_workbook_sha256"], "H2 signoff reviewed workbook hash differs")
    _require(signoff["decision"] == review["expected_signoff_decision"], "H2 signoff decision conflicts with reviewed rows")
    for field in ("reviewer_identity", "reviewer_authority", "reviewer_qualification", "evidence"):
        _require(isinstance(signoff[field], str) and bool(signoff[field].strip()), f"H2 signoff {field} is required")
    review_date = _review_date(signoff["review_date"])
    passed = signoff["decision"] == "APPROVE_H2"
    return {
        "schema_version": 1,
        "gate": "TRANSLATION_H2",
        "status": "PASS_H2_REVIEW" if passed else "HOLD_CATALOG_UPDATE_REQUIRED",
        "release_effect": "HOLD_UNTIL_RECEIPT_APPLIED_TO_EXACT_GRAPH",
        "scope": signoff["scope"],
        "graph_sha256": signoff["graph_sha256"],
        "packet_set_sha256": signoff["packet_set_sha256"],
        "base_workbook_sha256": signoff["base_workbook_sha256"],
        "reviewed_workbook_sha256": review["reviewed_workbook_sha256"],
        "decision_count": review["decision_count"],
        "occurrence_count": packet["manifest"]["occurrence_count"],
        "exact_graph_review_pending_occurrences": packet["manifest"]["exact_graph_review_pending_occurrences"],
        "carryforward_covered_decisions": packet["manifest"]["carryforward_covered_decisions"],
        "carryforward_covered_occurrences": packet["manifest"]["carryforward_covered_occurrences"],
        "outcomes": review["outcomes"],
        "correction_count": len(review["corrections"]),
        "correction_set_sha256": review["correction_set_sha256"],
        "reviewer_identity": signoff["reviewer_identity"].strip(),
        "reviewer_authority": signoff["reviewer_authority"].strip(),
        "reviewer_qualification": signoff["reviewer_qualification"].strip(),
        "review_date": review_date,
        "evidence": signoff["evidence"].strip(),
        "human_review_complete": passed,
        "catalog_review_state_applied": False,
        "production_translation_approved": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("write-public", help="regenerate the committed manifest and signoff template")
    commands.add_parser("check", help="reproduce and verify committed H2 packet metadata")
    build = commands.add_parser("build", help="write the owner-local deterministic review workbook")
    build.add_argument("--output-dir", type=Path)
    prepare = commands.add_parser("prepare-signoff", help="bind a signoff template to a completed workbook")
    prepare.add_argument("--reviewed-workbook", required=True, type=Path)
    prepare.add_argument("--output", required=True, type=Path)
    reviewed = commands.add_parser("validate-reviewed", help="validate signed review evidence and write an owner receipt")
    reviewed.add_argument("--reviewed-workbook", required=True, type=Path)
    reviewed.add_argument("--signoff", required=True, type=Path)
    reviewed.add_argument("--receipt", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        completion_path = ROOT / "data/review/translation_h2_completion.json"
        if completion_path.is_file():
            from scripts import apply_translation_h2_receipt

            completion = _strict_json(completion_path)
            coverage = _strict_json(ROOT / "i18n/coverage.json", maximum=8 * 1024 * 1024)
            if completion.get("graph_sha256") == coverage.get("graph_sha256"):
                if args.command != "check":
                    raise TranslationH2PacketError(
                        "exact H2 is already complete; historical packet mutation commands are disabled"
                    )
                completion = apply_translation_h2_receipt.check(root=ROOT)
                print(
                    "[translation-h2] PASS status=PASS_H2_ALREADY_COMPLETE "
                    f"decisions={completion['total_approved_decisions']} "
                    f"occurrences={completion['total_approved_occurrences']}"
                )
                return 0
            _require(
                isinstance(coverage.get("review_pending"), int) and coverage["review_pending"] > 0,
                "completed H2 graph changed without a reviewable successor delta",
            )
        if args.command == "write-public":
            manifest = write_public_files()
            print(f"[translation-h2] WROTE decisions={manifest['decision_count']} occurrences={manifest['occurrence_count']}")
        elif args.command == "check":
            manifest = check_public_files()
            print(f"[translation-h2] PASS status={manifest['status']} decisions={manifest['decision_count']} occurrences={manifest['occurrence_count']}")
        elif args.command == "build":
            result = write_private_packet(args.output_dir)
            print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
        elif args.command == "prepare-signoff":
            output = prepare_signoff(args.reviewed_workbook, args.output)
            print(f"[translation-h2] WROTE signoff={output}")
        else:
            receipt = validate_reviewed(args.reviewed_workbook, args.signoff)
            output = _write_owner_file(args.receipt, canonical_bytes(receipt))
            print(f"[translation-h2] {receipt['status']} receipt={output}")
    except (OSError, TranslationH2PacketError) as exc:
        print(f"[translation-h2] FAIL: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
