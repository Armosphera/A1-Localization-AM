#!/usr/bin/env python3
"""Project a focused first-source packet onto the source-intake JSON shape.

This tool proves whether the focused operator packet can feed the
`l10n_am.external.source.answer.import.wizard` payload contract. It is
metadata-only: it does not write answer values, create source intakes, create
profiles, prepare mappings, import rows, or post journals.
"""

from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

from odoo_first_source_answer_packet import (
    SOURCE_QUESTION_XML,
    build_packet,
    load_source_questions,
)
from odoo_first_source_answer_validate import validate_payload as validate_first_source_payload
from odoo_operator_evidence_bundle_template import ITEM_XML, load_items, load_sync_check
from odoo_operator_evidence_bundle_validate import load_required_source_question_keys


SOURCE_ANSWER_TEMPLATE_XML = (
    "custom-addons/l10n_am_external_finance/data/source_answer_templates.xml"
)
SOURCE_ANSWER_SCHEMA_VERSION = "odoo_armenia_external_source_intake_answers.v1"
SUPPORTED_SOURCE_FAMILIES = ("armenian_software", "one_c", "uae", "generic")
SUPPORTED_IMPORT_MODES = ("trial_balance", "general_ledger", "both")


def _xml_field(record: ET.Element, name: str) -> str:
    field = record.find(f"./field[@name='{name}']")
    if field is None or field.text is None:
        return ""
    return field.text.strip()


def _answer_template_from_payload(payload: dict) -> dict:
    if isinstance(payload.get("answer_template"), dict):
        return payload["answer_template"]
    return payload


def _value_present(value) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, set, dict)):
        return bool(value)
    return True


def load_source_answer_templates(path: Path) -> list[dict]:
    if not path.exists():
        return []
    tree = ET.parse(path)
    templates = []
    for record in tree.findall(".//record[@model='l10n_am.external.source.answer.template']"):
        templates.append({
            "id": record.attrib.get("id", ""),
            "name": _xml_field(record, "name"),
            "source_family": _xml_field(record, "source_family"),
            "import_mode": _xml_field(record, "import_mode"),
            "schema_version": _xml_field(record, "schema_version") or SOURCE_ANSWER_SCHEMA_VERSION,
        })
    return sorted(
        templates,
        key=lambda row: (row.get("source_family", ""), row.get("import_mode", ""), row.get("id", "")),
    )


def _parse_payload_answers(payload_text: str) -> tuple[dict, bool]:
    try:
        payload = json.loads(payload_text)
    except (TypeError, ValueError):
        return {}, False
    if not isinstance(payload, dict):
        return {}, False
    answer_template = _answer_template_from_payload(payload)
    if not isinstance(answer_template, dict):
        return {}, False
    answers = answer_template.get("answers")
    if not isinstance(answers, dict):
        return {}, False
    return answers, True


def _questions_for_template(
    source_questions: dict[str, dict],
    source_family: str,
    import_mode: str,
) -> list[dict]:
    if import_mode == "both":
        import_modes = {"both", "trial_balance", "general_ledger", ""}
    else:
        import_modes = {"both", import_mode, ""}
    rows = []
    for question in source_questions.values():
        question_family = question.get("source_family") or "all"
        question_mode = question.get("import_mode") or ""
        if question_family not in ("all", source_family):
            continue
        if question_mode not in import_modes:
            continue
        rows.append(question)
    return sorted(rows, key=lambda row: (int(row.get("sequence") or 0), row.get("key") or ""))


def build_projection(
    payload_text: str,
    first_source_packet: dict,
    source_questions: dict[str, dict],
    source_answer_templates: list[dict],
) -> dict:
    validation = validate_first_source_payload(payload_text, first_source_packet)
    answers, payload_json_ok = _parse_payload_answers(payload_text)
    first_source_keys = [question.get("key") for question in first_source_packet.get("questions", [])]
    source_required_keys = list(first_source_packet.get("source_intake_direct_overlap_keys") or [])
    source_field_rows = [
        source_questions[key]
        for key in source_required_keys
        if key in source_questions
    ]
    target_fields = [row.get("target_field") for row in source_field_rows if row.get("target_field")]
    missing_source_questions = sorted(set(source_required_keys) - set(source_questions))
    selected_source_family_present = _value_present(answers.get("source_family"))
    selected_import_scope_present = _value_present(answers.get("import_scope"))
    selected_source_family_supported = answers.get("source_family") in SUPPORTED_SOURCE_FAMILIES
    selected_import_scope_supported = answers.get("import_scope") in SUPPORTED_IMPORT_MODES
    candidate_templates = [
        {
            "id": template.get("id", ""),
            "source_family": template.get("source_family", ""),
            "import_mode": template.get("import_mode", ""),
            "schema_version": template.get("schema_version", SOURCE_ANSWER_SCHEMA_VERSION),
            "question_count": len(_questions_for_template(
                source_questions,
                template.get("source_family", ""),
                template.get("import_mode", ""),
            )),
            "required_question_count": len([
                row for row in _questions_for_template(
                    source_questions,
                    template.get("source_family", ""),
                    template.get("import_mode", ""),
                )
                if row.get("required_for_profile")
            ]),
        }
        for template in source_answer_templates
    ]
    candidate_shape_ready = bool(candidate_templates) and all(
        candidate.get("schema_version") == SOURCE_ANSWER_SCHEMA_VERSION
        and candidate.get("source_family") in SUPPORTED_SOURCE_FAMILIES
        and candidate.get("import_mode") in SUPPORTED_IMPORT_MODES
        for candidate in candidate_templates
    )
    required_projection_ready = (
        payload_json_ok
        and not missing_source_questions
        and set(source_required_keys).issubset(set(first_source_keys))
        and len(source_required_keys) == 13
        and len(set(target_fields)) == len(target_fields)
    )
    selected_payload_ready = (
        required_projection_ready
        and selected_source_family_present
        and selected_import_scope_present
        and selected_source_family_supported
        and selected_import_scope_supported
        and validation.get("ready_for_source_answer_import")
    )
    return {
        "projected_at": datetime.now(timezone.utc).isoformat(),
        "payload_hash": validation.get("payload_hash", ""),
        "payload_path": "",
        "source_answer_schema_version": SOURCE_ANSWER_SCHEMA_VERSION,
        "payload_json_ok": payload_json_ok,
        "focused_answer_key_count": len(first_source_keys),
        "source_intake_required_key_count": len(source_required_keys),
        "source_intake_answered_key_count": validation.get("source_intake_answered_key_count", 0),
        "source_intake_missing_key_count": validation.get("source_intake_missing_key_count", 0),
        "source_question_match_count": len(source_field_rows),
        "missing_source_question_count": len(missing_source_questions),
        "missing_source_questions": missing_source_questions,
        "target_field_count": len(target_fields),
        "target_fields": sorted(target_fields),
        "candidate_template_count": len(candidate_templates),
        "candidate_templates": candidate_templates,
        "candidate_shape_ready": candidate_shape_ready,
        "selected_source_family_present": selected_source_family_present,
        "selected_source_family_supported": selected_source_family_supported,
        "selected_import_scope_present": selected_import_scope_present,
        "selected_import_scope_supported": selected_import_scope_supported,
        "validation_status": validation.get("validation_status", "invalid_json"),
        "evidence_present": validation.get("evidence_present", False),
        "approval_phrase_present": validation.get("approval_phrase_present", False),
        "ready_for_source_answer_import": validation.get("ready_for_source_answer_import", False),
        "ready_for_owner_approval_review": validation.get("ready_for_owner_approval_review", False),
        "required_projection_ready": required_projection_ready,
        "selected_payload_ready": selected_payload_ready,
        "ready_for_source_intake_creation": False,
        "redacted_payload_descriptor": {
            "schema": SOURCE_ANSWER_SCHEMA_VERSION,
            "answers_list_shape": "question_key/source_family/import_mode/target_field/answer_kind/required_for_profile/blocks_profile_creation/answer",
            "answer_values_included": False,
            "source_family_value_included": False,
            "import_mode_value_included": False,
            "target_field_count": len(target_fields),
        },
        "safety": {
            "metadata_only": True,
            "answer_values_included": False,
            "source_family_value_included": False,
            "import_mode_value_included": False,
            "stores_filled_answer_bodies": False,
            "creates_odoo_records": False,
            "creates_source_intake": False,
            "creates_source_profile": False,
            "creates_mappings": False,
            "confirms_batches": False,
            "publishes_reports": False,
            "clears_owner_gates": False,
            "calls_external_services": False,
            "posts_journals": False,
            "runs_model_calls": False,
            "imports_source_rows": False,
        },
    }


def render_markdown(result: dict) -> str:
    lines = [
        "# Odoo Armenia First Source Intake Projection",
        "",
        f"Projected: `{result['projected_at']}`",
        f"Validation status: `{result['validation_status']}`",
        f"Payload hash: `{result['payload_hash']}`",
        f"Source-answer schema: `{result['source_answer_schema_version']}`",
        (
            f"Source-intake keys answered: `{result['source_intake_answered_key_count']}` / "
            f"`{result['source_intake_required_key_count']}`."
        ),
        f"Required projection ready: `{str(result['required_projection_ready']).lower()}`",
        f"Selected payload ready: `{str(result['selected_payload_ready']).lower()}`",
        f"Candidate templates: `{result['candidate_template_count']}`",
        "",
        "## Redacted Payload Descriptor",
        "",
        f"- Schema: `{result['redacted_payload_descriptor']['schema']}`",
        f"- Answer list shape: `{result['redacted_payload_descriptor']['answers_list_shape']}`",
        f"- Target fields: `{result['target_field_count']}`",
        f"- Answer values included: `{str(result['redacted_payload_descriptor']['answer_values_included']).lower()}`",
        f"- Source family value included: `{str(result['redacted_payload_descriptor']['source_family_value_included']).lower()}`",
        f"- Import mode value included: `{str(result['redacted_payload_descriptor']['import_mode_value_included']).lower()}`",
        "",
        "## Candidate Templates",
        "",
    ]
    for template in result["candidate_templates"]:
        lines.append(
            f"- `{template['id']}`: family `{template['source_family']}`, "
            f"mode `{template['import_mode']}`, questions `{template['question_count']}`, "
            f"required `{template['required_question_count']}`"
        )
    lines.extend([
        "",
        "## Safety",
        "",
        "- Metadata only.",
        "- Does not include answer values, source-family value, or import-mode value.",
        "- Does not create Odoo records or source intakes.",
        "- Does not create source profiles, mappings, batches, or reports.",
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
        "--source-answer-template-xml",
        default=SOURCE_ANSWER_TEMPLATE_XML,
        help="External source answer template XML path.",
    )
    parser.add_argument(
        "--sync-check",
        default="docs/odoo-armenia-sync-check-latest.json",
        help="Path to the current sync-check JSON.",
    )
    parser.add_argument(
        "--payload",
        default="docs/odoo-armenia-first-source-answer-packet-latest.json",
        help="Focused first-source answer packet JSON to project.",
    )
    parser.add_argument(
        "--json-out",
        default="docs/odoo-armenia-first-source-intake-projection-latest.json",
        help="Output JSON projection metadata path.",
    )
    parser.add_argument(
        "--markdown-out",
        default="docs/odoo-armenia-first-source-intake-projection-latest.md",
        help="Output Markdown projection summary path.",
    )
    args = parser.parse_args()

    root = Path(args.root).resolve()
    items = load_items(root / args.item_xml)
    source_questions = load_source_questions(root / args.source_question_xml)
    source_intake_required_keys = load_required_source_question_keys(
        root / args.source_question_xml
    )
    sync_check = load_sync_check(root / args.sync_check)
    first_source_packet = build_packet(
        items,
        source_questions,
        source_intake_required_keys,
        sync_check,
    )
    source_answer_templates = load_source_answer_templates(
        root / args.source_answer_template_xml
    )
    payload_path = root / args.payload
    if payload_path.exists():
        payload_text = payload_path.read_text(encoding="utf-8")
    else:
        payload_text = json.dumps(first_source_packet, indent=2, sort_keys=True)

    result = build_projection(
        payload_text,
        first_source_packet,
        source_questions,
        source_answer_templates,
    )
    result["payload_path"] = str(payload_path)
    result["expected_item_xml"] = str((root / args.item_xml).resolve())
    result["source_question_xml"] = str((root / args.source_question_xml).resolve())
    result["source_answer_template_xml"] = str((root / args.source_answer_template_xml).resolve())

    json_out = root / args.json_out
    markdown_out = root / args.markdown_out
    json_out.parent.mkdir(parents=True, exist_ok=True)
    markdown_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    markdown = render_markdown(result)
    markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0 if result["validation_status"] != "invalid_json" else 1


if __name__ == "__main__":
    raise SystemExit(main())
