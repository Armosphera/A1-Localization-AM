#!/usr/bin/env python3
"""Validate an Odoo Armenia operator evidence bundle without storing answers.

The validator mirrors the in-Odoo bundle intake preview enough for local
preflight use. It reads a filled or blank bundle JSON, compares it with the
current seeded operator checklist items, and writes only metadata: hashes,
counts, missing keys, missing evidence, and safety flags. It never writes the
answer bodies to its output.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

from odoo_operator_evidence_bundle_template import (
    ITEM_XML,
    build_template,
    load_items,
)


SOURCE_QUESTION_XML = "custom-addons/l10n_am_external_finance/data/source_intake_questions.xml"
EXTERNAL_FIRST_SOURCE_ITEM_NAME = "First external source owner answers and approval"
SOURCE_INTAKE_REQUIRED_KEYS = [
    "software_name",
    "delivery_method",
    "file_format",
    "csv_delimiter",
    "export_language",
    "sample_export_file",
    "header_row_status",
    "account_code_sample",
    "currency_source",
    "chart_alignment_status",
    "trial_balance_headers",
    "general_ledger_headers",
    "freshness_tolerance_days",
]


def _xml_field(record: ET.Element, name: str) -> str:
    field = record.find(f"./field[@name='{name}']")
    if field is None or field.text is None:
        return ""
    return field.text.strip()


def _xml_bool(record: ET.Element, name: str, default: bool = True) -> bool:
    field = record.find(f"./field[@name='{name}']")
    if field is None:
        return default
    if field.attrib.get("eval") in ("False", "false", "0"):
        return False
    if field.attrib.get("eval") in ("True", "true", "1"):
        return True
    if field.text is None:
        return default
    return field.text.strip().lower() not in ("0", "false", "no")


def load_required_source_question_keys(path: Path) -> list[str]:
    if not path.exists():
        return list(SOURCE_INTAKE_REQUIRED_KEYS)
    tree = ET.parse(path)
    rows = []
    for record in tree.findall(".//record[@model='l10n_am.external.source.question']"):
        question_key = _xml_field(record, "question_key")
        if not question_key:
            continue
        if not _xml_bool(record, "required_for_profile", default=True):
            continue
        if not _xml_bool(record, "blocks_profile_creation", default=True):
            continue
        sequence = int(_xml_field(record, "sequence") or 0)
        rows.append((sequence, question_key))
    return [key for _, key in sorted(rows)] or list(SOURCE_INTAKE_REQUIRED_KEYS)


def _payload_answers(payload_item: dict) -> dict:
    template = payload_item.get("answer_template")
    if isinstance(template, dict) and isinstance(template.get("answers"), dict):
        return template["answers"]
    answers = payload_item.get("answers")
    return answers if isinstance(answers, dict) else {}


def _payload_value(payload_item: dict, key: str) -> str:
    template = payload_item.get("answer_template")
    if isinstance(template, dict) and key in template:
        return str(template.get(key) or "")
    return str(payload_item.get(key) or "")


def _payload_item_name(payload_item: dict) -> str:
    template = payload_item.get("answer_template")
    if isinstance(template, dict) and template.get("checklist_item"):
        return str(template.get("checklist_item") or "")
    return str(payload_item.get("name") or "")


def _external_first_source_base(expected_items: list[dict], source_intake_required_keys: list[str]) -> dict:
    operator_item = next(
        (item for item in expected_items if item.get("name") == EXTERNAL_FIRST_SOURCE_ITEM_NAME),
        {},
    )
    operator_keys = list(operator_item.get("answer_keys") or [])
    source_required = list(source_intake_required_keys or SOURCE_INTAKE_REQUIRED_KEYS)
    overlap = sorted(set(operator_keys).intersection(source_required))
    return {
        "item_name": EXTERNAL_FIRST_SOURCE_ITEM_NAME,
        "item_present": False,
        "operator_answer_key_count": len(operator_keys),
        "operator_answered_key_count": 0,
        "operator_missing_key_count": len(operator_keys),
        "operator_missing_keys": operator_keys,
        "source_intake_required_key_count": len(source_required),
        "source_intake_answered_key_count": 0,
        "source_intake_missing_key_count": len(source_required),
        "source_intake_missing_keys": source_required,
        "source_intake_direct_overlap_count": len(overlap),
        "source_intake_direct_overlap_keys": overlap,
        "source_intake_required_keys_not_in_operator_template": sorted(set(source_required) - set(operator_keys)),
        "operator_keys_not_in_source_intake_template": sorted(set(operator_keys) - set(source_required)),
        "evidence_present": False,
        "owner_notes_present": False,
        "approval_phrase_present": False,
        "ready_for_source_answer_import": False,
        "ready_for_owner_approval_review": False,
        "ready_for_profile_creation": False,
        "stores_answer_body": False,
        "creates_source_profile": False,
        "imports_source_rows": False,
        "posts_journals": False,
    }


def _external_first_source_readiness(
    item_payloads: dict,
    expected_items: list[dict],
    source_intake_required_keys: list[str],
    source_kind: str,
) -> dict:
    result = _external_first_source_base(expected_items, source_intake_required_keys)
    payload_item = item_payloads.get(EXTERNAL_FIRST_SOURCE_ITEM_NAME)
    if not payload_item:
        return result

    answers = _payload_answers(payload_item)
    operator_keys = list(result["operator_missing_keys"])
    source_required = list(source_intake_required_keys or SOURCE_INTAKE_REQUIRED_KEYS)
    operator_answered = [
        key for key in operator_keys if str(answers.get(key) or "").strip()
    ]
    operator_missing = [key for key in operator_keys if key not in operator_answered]
    source_answered = [
        key for key in source_required if str(answers.get(key) or "").strip()
    ]
    source_missing = [key for key in source_required if key not in source_answered]
    evidence_present = bool(_payload_value(payload_item, "evidence").strip())
    owner_notes_present = bool(_payload_value(payload_item, "owner_notes").strip())
    approval_phrase_present = bool(str(answers.get("approval_phrase") or "").strip())
    ready_for_source_answer_import = (
        not source_missing
        and evidence_present
        and source_kind == "operator_supplied"
    )
    return {
        **result,
        "item_present": True,
        "operator_answered_key_count": len(operator_answered),
        "operator_missing_key_count": len(operator_missing),
        "operator_missing_keys": operator_missing,
        "source_intake_answered_key_count": len(source_answered),
        "source_intake_missing_key_count": len(source_missing),
        "source_intake_missing_keys": source_missing,
        "evidence_present": evidence_present,
        "owner_notes_present": owner_notes_present,
        "approval_phrase_present": approval_phrase_present,
        "ready_for_source_answer_import": ready_for_source_answer_import,
        "ready_for_owner_approval_review": (
            ready_for_source_answer_import and approval_phrase_present
        ),
        "ready_for_profile_creation": False,
    }


def validate_payload(
    payload_text: str,
    expected_items: list[dict],
    source_kind: str,
    source_intake_required_keys: list[str] | None = None,
) -> dict:
    source_intake_required_keys = source_intake_required_keys or SOURCE_INTAKE_REQUIRED_KEYS
    payload_hash = hashlib.sha256(payload_text.encode("utf-8")).hexdigest()
    expected_key_total = sum(len(item["answer_keys"]) for item in expected_items)
    external_first_source = _external_first_source_base(
        expected_items,
        source_intake_required_keys,
    )
    base = {
        "validated_at": datetime.now(timezone.utc).isoformat(),
        "source_kind": source_kind,
        "payload_hash": payload_hash,
        "expected_item_count": len(expected_items),
        "matched_item_count": 0,
        "missing_item_count": len(expected_items),
        "answer_key_count_total": expected_key_total,
        "answered_key_count_total": 0,
        "missing_key_count_total": expected_key_total,
        "unknown_key_count_total": 0,
        "evidence_present_count": 0,
        "owner_notes_present_count": 0,
        "missing_items": [item["name"] for item in expected_items],
        "missing_keys": [],
        "unknown_keys": [],
        "ready_for_operator_import": False,
        "operator_evidence_ready": False,
        "answer_body_stored": False,
        "payload_stored": False,
        "accounting_mutation_attempted": False,
        "external_service_call_attempted": False,
        "production_action_attempted": False,
        "creates_odoo_records": False,
        "clears_owner_gates": False,
        "calls_external_services": False,
        "posts_journals": False,
        "runs_model_calls": False,
        "imports_source_rows": False,
        "external_first_source": external_first_source,
    }

    try:
        payload = json.loads(payload_text)
    except (TypeError, ValueError):
        return {
            **base,
            "validation_status": "invalid_json",
            "missing_keys": ["valid_json"],
            "missing_key_count_total": expected_key_total + 1,
        }

    payload_items = payload.get("items") if isinstance(payload, dict) else None
    if not isinstance(payload_items, list):
        return {
            **base,
            "validation_status": "invalid_json",
            "missing_keys": ["items"],
            "missing_key_count_total": expected_key_total + 1,
        }

    item_payloads = {}
    for payload_item in payload_items:
        if not isinstance(payload_item, dict):
            continue
        item_name = _payload_item_name(payload_item)
        if item_name:
            item_payloads[item_name] = payload_item

    matched_count = 0
    answered_count = 0
    unknown_count = 0
    evidence_count = 0
    owner_notes_count = 0
    missing_items = []
    missing_key_lines = []
    unknown_key_lines = []

    for expected_item in expected_items:
        item_name = expected_item["name"]
        payload_item = item_payloads.get(item_name)
        expected_keys = expected_item["answer_keys"]
        if not payload_item:
            missing_items.append(item_name)
            missing_key_lines.extend(f"{item_name}: {key}" for key in expected_keys)
            continue

        matched_count += 1
        answers = _payload_answers(payload_item)
        expected_key_set = set(expected_keys)
        answered_keys = [
            key for key in expected_keys if str(answers.get(key) or "").strip()
        ]
        missing_keys = [key for key in expected_keys if key not in answered_keys]
        unknown_keys = sorted(set(answers) - expected_key_set)

        answered_count += len(answered_keys)
        unknown_count += len(unknown_keys)
        missing_key_lines.extend(f"{item_name}: {key}" for key in missing_keys)
        unknown_key_lines.extend(f"{item_name}: {key}" for key in unknown_keys)

        if _payload_value(payload_item, "evidence").strip():
            evidence_count += 1
        if _payload_value(payload_item, "owner_notes").strip():
            owner_notes_count += 1

    missing_key_count = len(missing_key_lines)
    if missing_items:
        validation_status = "missing_items"
    elif missing_key_count:
        validation_status = "missing_answers"
    elif evidence_count < len(expected_items):
        validation_status = "missing_evidence"
    else:
        validation_status = "ready_for_review"

    operator_evidence_ready = (
        validation_status == "ready_for_review"
        and source_kind == "operator_supplied"
    )
    external_first_source = _external_first_source_readiness(
        item_payloads,
        expected_items,
        source_intake_required_keys,
        source_kind,
    )
    return {
        **base,
        "validation_status": validation_status,
        "matched_item_count": matched_count,
        "missing_item_count": len(missing_items),
        "answer_key_count_total": expected_key_total,
        "answered_key_count_total": answered_count,
        "missing_key_count_total": missing_key_count,
        "unknown_key_count_total": unknown_count,
        "evidence_present_count": evidence_count,
        "owner_notes_present_count": owner_notes_count,
        "missing_items": missing_items,
        "missing_keys": missing_key_lines,
        "unknown_keys": unknown_key_lines,
        "ready_for_operator_import": validation_status == "ready_for_review",
        "operator_evidence_ready": operator_evidence_ready,
        "external_first_source": external_first_source,
    }


def render_markdown(result: dict) -> str:
    lines = [
        "# Odoo Armenia Operator Evidence Bundle Validation",
        "",
        f"Validated: `{result['validated_at']}`",
        f"Validation status: `{result['validation_status']}`",
        f"Source kind: `{result['source_kind']}`",
        f"Payload hash: `{result['payload_hash']}`",
        (
            f"Items matched: `{result['matched_item_count']}` / "
            f"`{result['expected_item_count']}`; answered keys: "
            f"`{result['answered_key_count_total']}` / "
            f"`{result['answer_key_count_total']}`; evidence rows: "
            f"`{result['evidence_present_count']}` / "
            f"`{result['expected_item_count']}`."
        ),
        f"Ready for operator import: `{str(result['ready_for_operator_import']).lower()}`",
        f"Operator evidence ready: `{str(result['operator_evidence_ready']).lower()}`",
        "",
        "## External First Source",
        "",
        f"Item present: `{str(result['external_first_source']['item_present']).lower()}`",
        (
            f"Operator keys answered: "
            f"`{result['external_first_source']['operator_answered_key_count']}` / "
            f"`{result['external_first_source']['operator_answer_key_count']}`."
        ),
        (
            f"Source-intake keys answered: "
            f"`{result['external_first_source']['source_intake_answered_key_count']}` / "
            f"`{result['external_first_source']['source_intake_required_key_count']}`."
        ),
        (
            f"Source-intake direct overlap: "
            f"`{result['external_first_source']['source_intake_direct_overlap_count']}` keys."
        ),
        f"Evidence present: `{str(result['external_first_source']['evidence_present']).lower()}`",
        f"Approval phrase present: `{str(result['external_first_source']['approval_phrase_present']).lower()}`",
        (
            "Ready for source answer import: "
            f"`{str(result['external_first_source']['ready_for_source_answer_import']).lower()}`"
        ),
        (
            "Ready for owner approval review: "
            f"`{str(result['external_first_source']['ready_for_owner_approval_review']).lower()}`"
        ),
        "",
    ]
    if result["external_first_source"]["source_intake_missing_keys"]:
        lines.extend(["### Missing Source-Intake Keys", ""])
        lines.extend(
            f"- `{key}`"
            for key in result["external_first_source"]["source_intake_missing_keys"]
        )
        lines.append("")
    if result["external_first_source"]["source_intake_required_keys_not_in_operator_template"]:
        lines.extend(["### Source-Intake Keys Not In Operator Template", ""])
        lines.extend(
            f"- `{key}`"
            for key in result["external_first_source"]["source_intake_required_keys_not_in_operator_template"]
        )
        lines.append("")
    if result["missing_items"]:
        lines.extend(["## Missing Items", ""])
        lines.extend(f"- `{item}`" for item in result["missing_items"])
        lines.append("")
    if result["missing_keys"]:
        lines.extend(["## Missing Keys", ""])
        lines.extend(f"- `{key}`" for key in result["missing_keys"])
        lines.append("")
    if result["unknown_keys"]:
        lines.extend(["## Unknown Keys", ""])
        lines.extend(f"- `{key}`" for key in result["unknown_keys"])
        lines.append("")
    lines.extend([
        "## Safety",
        "",
        "- Does not store answer bodies.",
        "- Does not create Odoo records.",
        "- Does not clear owner gates.",
        "- Does not call external services or AI models.",
        "- Does not post journals, file returns, or import source rows.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="Workspace root.")
    parser.add_argument("--item-xml", default=ITEM_XML, help="Checklist item XML path.")
    parser.add_argument(
        "--source-question-xml",
        default=SOURCE_QUESTION_XML,
        help="External source-intake question XML path.",
    )
    parser.add_argument(
        "--payload",
        default="docs/odoo-armenia-operator-evidence-bundle-template-latest.json",
        help="Operator evidence bundle JSON to validate.",
    )
    parser.add_argument(
        "--source-kind",
        choices=("operator_supplied", "synthetic_proof", "legacy_unknown"),
        default="operator_supplied",
        help="Classify the payload source. Only operator_supplied ready previews count as operator evidence.",
    )
    parser.add_argument(
        "--json-out",
        default="docs/odoo-armenia-operator-evidence-bundle-validation-latest.json",
        help="Output JSON validation metadata path.",
    )
    parser.add_argument(
        "--markdown-out",
        default="docs/odoo-armenia-operator-evidence-bundle-validation-latest.md",
        help="Output Markdown validation summary path.",
    )
    args = parser.parse_args()

    root = Path(args.root).resolve()
    expected_items = load_items(root / args.item_xml)
    source_intake_required_keys = load_required_source_question_keys(
        root / args.source_question_xml
    )
    payload_path = root / args.payload
    if payload_path.exists():
        payload_text = payload_path.read_text(encoding="utf-8")
    else:
        blank_template = build_template(expected_items)
        payload_text = json.dumps(blank_template, indent=2, sort_keys=True)

    result = validate_payload(
        payload_text,
        expected_items,
        args.source_kind,
        source_intake_required_keys,
    )
    result["payload_path"] = str(payload_path)
    result["expected_item_xml"] = str((root / args.item_xml).resolve())
    result["source_question_xml"] = str((root / args.source_question_xml).resolve())

    json_out = root / args.json_out
    markdown_out = root / args.markdown_out
    json_out.parent.mkdir(parents=True, exist_ok=True)
    markdown_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown = render_markdown(result)
    markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0 if result["validation_status"] != "invalid_json" else 1


if __name__ == "__main__":
    raise SystemExit(main())
