#!/usr/bin/env python3
"""Generate the blank first-source answer packet for Odoo Armenia.

The packet is a focused handoff for the first real external accounting source.
It contains only blank answer slots and question metadata. Filled answer bodies
should remain outside git unless the owner explicitly approves a private storage
policy.
"""

from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

from odoo_operator_evidence_bundle_template import (
    ITEM_XML,
    load_items,
    load_sync_check,
)
from odoo_operator_evidence_bundle_validate import (
    EXTERNAL_FIRST_SOURCE_ITEM_NAME,
    SOURCE_QUESTION_XML,
    load_required_source_question_keys,
)


DEFAULT_QUESTIONS = {
    "source_family": {
        "question": "Which source family should be used first?",
        "guidance": "Choose one: armenian_software, one_c, uae, or generic.",
        "example_answer": "armenian_software",
        "answer_kind": "selection",
    },
    "software_version": {
        "question": "What version or release of the accounting software is in use?",
        "guidance": "Use the version shown in the software or export metadata if available.",
        "example_answer": "2026.1",
        "answer_kind": "text",
    },
    "operator_role": {
        "question": "Who will operate the daily export from the source system?",
        "guidance": "Capture role or team, not personal contact details.",
        "example_answer": "chief accountant",
        "answer_kind": "text",
    },
    "import_scope": {
        "question": "Should the first source provide trial balance, general ledger, or both?",
        "guidance": "Choose trial_balance, general_ledger, or both.",
        "example_answer": "both",
        "answer_kind": "selection",
    },
    "export_cadence": {
        "question": "How often will the source export be provided?",
        "guidance": "Daily is the starter source-of-record target; weekly/monthly can be documented as deferred.",
        "example_answer": "daily",
        "answer_kind": "selection",
    },
    "sample_file_status": {
        "question": "Is a representative sample export available for private review?",
        "guidance": "Use metadata or a private file reference; do not paste ledger rows into this packet.",
        "example_answer": "available_private_reference",
        "answer_kind": "selection",
    },
    "approval_phrase": {
        "question": "Has the owner approved this first source for intake review?",
        "guidance": "This phrase does not approve profile creation by itself; Odoo still requires the guarded approval wizard.",
        "example_answer": "I approve this external source intake",
        "answer_kind": "text",
    },
}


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


def load_source_questions(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    tree = ET.parse(path)
    questions = {}
    for record in tree.findall(".//record[@model='l10n_am.external.source.question']"):
        key = _xml_field(record, "question_key")
        if not key:
            continue
        questions[key] = {
            "key": key,
            "sequence": int(_xml_field(record, "sequence") or 0),
            "source_family": _xml_field(record, "source_family") or "all",
            "target_field": _xml_field(record, "target_field"),
            "answer_kind": _xml_field(record, "answer_kind"),
            "import_mode": _xml_field(record, "import_mode"),
            "question": _xml_field(record, "question"),
            "guidance": _xml_field(record, "guidance"),
            "example_answer": _xml_field(record, "example_answer"),
            "required_for_profile": _xml_bool(record, "required_for_profile", default=True),
            "blocks_profile_creation": _xml_bool(record, "blocks_profile_creation", default=True),
        }
    return questions


def _question_for_key(key: str, source_questions: dict[str, dict]) -> dict:
    question = dict(DEFAULT_QUESTIONS.get(key, {}))
    question.update(source_questions.get(key, {}))
    return {
        "key": key,
        "question": question.get("question") or f"Provide `{key}`.",
        "guidance": question.get("guidance") or "Owner/operator answer required.",
        "example_answer": question.get("example_answer") or "",
        "answer_kind": question.get("answer_kind") or "text",
        "source_family": question.get("source_family") or "",
        "target_field": question.get("target_field") or "",
        "import_mode": question.get("import_mode") or "",
    }


def build_packet(
    items: list[dict],
    source_questions: dict[str, dict],
    source_intake_required_keys: list[str],
    sync_check: dict | None = None,
) -> dict:
    sync_check = sync_check or {}
    item = next(
        (row for row in items if row.get("name") == EXTERNAL_FIRST_SOURCE_ITEM_NAME),
        {},
    )
    answer_keys = list(item.get("answer_keys") or [])
    required_set = set(source_intake_required_keys)
    direct_overlap = [key for key in answer_keys if key in required_set]
    questions = []
    for sequence, key in enumerate(answer_keys, start=10):
        question = _question_for_key(key, source_questions)
        questions.append({
            "sequence": sequence,
            "key": key,
            "required_for_source_intake": key in required_set,
            **question,
        })
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_sync_check_generated_at": sync_check.get("generated_at", ""),
        "overall_status": sync_check.get("evaluation", {}).get("overall", "unknown"),
        "item_id": item.get("id", ""),
        "item_name": item.get("name", EXTERNAL_FIRST_SOURCE_ITEM_NAME),
        "target_module": item.get("target_module", "l10n_am_external_finance"),
        "blocking_gate": item.get("blocking_gate", "external_finance_source_intake_gate"),
        "source_kind": "operator_supplied",
        "answer_key_count": len(answer_keys),
        "source_intake_required_key_count": len(source_intake_required_keys),
        "source_intake_direct_overlap_count": len(direct_overlap),
        "source_intake_direct_overlap_keys": direct_overlap,
        "source_intake_required_keys_not_in_operator_template": sorted(required_set - set(answer_keys)),
        "operator_keys_not_in_source_intake_template": sorted(set(answer_keys) - required_set),
        "filled_answer_count": 0,
        "answer_body_filled": False,
        "questions": questions,
        "answer_template": {
            "checklist_item": item.get("name", EXTERNAL_FIRST_SOURCE_ITEM_NAME),
            "target_module": item.get("target_module", "l10n_am_external_finance"),
            "blocking_gate": item.get("blocking_gate", "external_finance_source_intake_gate"),
            "source_kind": "operator_supplied",
            "answers": {key: "" for key in answer_keys},
            "evidence": "",
            "owner_notes": "",
        },
        "safety": {
            "read_only": True,
            "blank_template": True,
            "stores_filled_answer_bodies": False,
            "creates_odoo_records": False,
            "creates_source_intake": False,
            "creates_source_profile": False,
            "clears_owner_gates": False,
            "calls_external_services": False,
            "posts_journals": False,
            "runs_model_calls": False,
            "imports_source_rows": False,
        },
    }


def render_markdown(packet: dict) -> str:
    lines = [
        "# Odoo Armenia First Source Answer Packet",
        "",
        f"Generated: `{packet['generated_at']}`",
        f"Source sync check generated: `{packet['source_sync_check_generated_at'] or 'unknown'}`",
        f"Overall status: `{packet['overall_status']}`",
        f"Source kind for later preview: `{packet['source_kind']}`",
        (
            f"Answer keys: `{packet['answer_key_count']}`; source-intake required keys: "
            f"`{packet['source_intake_required_key_count']}`; direct overlap: "
            f"`{packet['source_intake_direct_overlap_count']}`."
        ),
        "",
        "Answer these questions in the JSON artifact, then copy the completed first-source "
        "answers into the full operator evidence bundle before using `Import Bundle Preview` "
        "as `operator_supplied`.",
        "",
        "## Questions",
        "",
        "| Key | Source Intake | Question | Guidance | Example |",
        "| --- | --- | --- | --- | --- |",
    ]
    for question in packet["questions"]:
        source_intake = "yes" if question["required_for_source_intake"] else "no"
        lines.append(
            "| "
            f"`{question['key']}` | "
            f"`{source_intake}` | "
            f"{question['question']} | "
            f"{question['guidance']} | "
            f"{question['example_answer']} |"
        )
    lines.extend([
        "",
        "## Blank JSON Shape",
        "",
        "Fill only the values under `answer_template.answers`, `evidence`, and `owner_notes`.",
        "",
        "```json",
        json.dumps(packet["answer_template"], indent=2, ensure_ascii=False),
        "```",
        "",
        "## Safety",
        "",
        "- Blank template only.",
        "- Does not store filled answer bodies.",
        "- Does not create Odoo records or source intakes.",
        "- Does not create source profiles.",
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
        help="External Finance source question XML path.",
    )
    parser.add_argument(
        "--sync-check",
        default="docs/odoo-armenia-sync-check-latest.json",
        help="Path to the current sync-check JSON.",
    )
    parser.add_argument(
        "--json-out",
        default="docs/odoo-armenia-first-source-answer-packet-latest.json",
        help="Output JSON packet path.",
    )
    parser.add_argument(
        "--markdown-out",
        default="docs/odoo-armenia-first-source-answer-packet-latest.md",
        help="Output Markdown packet path.",
    )
    args = parser.parse_args()

    root = Path(args.root).resolve()
    items = load_items(root / args.item_xml)
    source_questions = load_source_questions(root / args.source_question_xml)
    source_intake_required_keys = load_required_source_question_keys(
        root / args.source_question_xml
    )
    sync_check = load_sync_check(root / args.sync_check)
    packet = build_packet(items, source_questions, source_intake_required_keys, sync_check)

    json_out = root / args.json_out
    markdown_out = root / args.markdown_out
    json_out.parent.mkdir(parents=True, exist_ok=True)
    markdown_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(packet, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown = render_markdown(packet)
    markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
