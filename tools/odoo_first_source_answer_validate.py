#!/usr/bin/env python3
"""Validate a filled first-source answer packet without storing answers.

The focused packet asks the first external accounting source questions needed
before the guarded External Finance source-intake flow can start. This validator
accepts either the full generated packet JSON or only its nested
``answer_template`` object. Output is metadata only: hashes, counts, missing
keys, unknown keys, and no-write safety flags.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from odoo_first_source_answer_packet import (
    SOURCE_QUESTION_XML,
    build_packet,
    load_source_questions,
)
from odoo_operator_evidence_bundle_template import (
    ITEM_XML,
    load_items,
    load_sync_check,
)
from odoo_operator_evidence_bundle_validate import (
    load_required_source_question_keys,
)


def _value_present(value) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, set, dict)):
        return bool(value)
    return True


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    return str(value).strip()


def _answer_template_from_payload(payload: dict) -> dict:
    if isinstance(payload.get("answer_template"), dict):
        return payload["answer_template"]
    return payload


def _header_errors(answer_template: dict, expected_packet: dict) -> list[str]:
    checks = {
        "checklist_item": expected_packet["item_name"],
        "target_module": expected_packet["target_module"],
        "blocking_gate": expected_packet["blocking_gate"],
        "source_kind": expected_packet["source_kind"],
    }
    errors = []
    for key, expected in checks.items():
        actual = _text(answer_template.get(key))
        if actual != expected:
            errors.append(f"{key}: expected {expected!r}, got {actual!r}")
    return errors


def validate_payload(payload_text: str, expected_packet: dict) -> dict:
    payload_hash = hashlib.sha256(payload_text.encode("utf-8")).hexdigest()
    expected_keys = [question["key"] for question in expected_packet["questions"]]
    source_required_keys = list(expected_packet["source_intake_direct_overlap_keys"])
    base = {
        "validated_at": datetime.now(timezone.utc).isoformat(),
        "payload_hash": payload_hash,
        "payload_path": "",
        "item_name": expected_packet["item_name"],
        "target_module": expected_packet["target_module"],
        "blocking_gate": expected_packet["blocking_gate"],
        "source_kind": expected_packet["source_kind"],
        "expected_answer_key_count": len(expected_keys),
        "answered_key_count": 0,
        "missing_key_count": len(expected_keys),
        "missing_keys": expected_keys,
        "unknown_key_count": 0,
        "unknown_keys": [],
        "source_intake_required_key_count": len(source_required_keys),
        "source_intake_answered_key_count": 0,
        "source_intake_missing_key_count": len(source_required_keys),
        "source_intake_missing_keys": source_required_keys,
        "source_intake_direct_overlap_count": len(source_required_keys),
        "source_intake_direct_overlap_keys": source_required_keys,
        "evidence_present": False,
        "owner_notes_present": False,
        "approval_phrase_present": False,
        "header_error_count": 0,
        "header_errors": [],
        "ready_for_source_answer_import": False,
        "ready_for_owner_approval_review": False,
        "ready_for_profile_creation": False,
        "validation_status": "invalid_json",
        "answer_body_stored": False,
        "payload_stored": False,
        "stores_filled_answer_bodies": False,
        "creates_odoo_records": False,
        "creates_source_intake": False,
        "creates_source_profile": False,
        "clears_owner_gates": False,
        "calls_external_services": False,
        "posts_journals": False,
        "runs_model_calls": False,
        "imports_source_rows": False,
    }

    try:
        payload = json.loads(payload_text)
    except (TypeError, ValueError):
        return {
            **base,
            "missing_keys": ["valid_json"],
            "missing_key_count": len(expected_keys) + 1,
        }
    if not isinstance(payload, dict):
        return {
            **base,
            "missing_keys": ["json_object"],
            "missing_key_count": len(expected_keys) + 1,
        }

    answer_template = _answer_template_from_payload(payload)
    if not isinstance(answer_template, dict):
        return {
            **base,
            "missing_keys": ["answer_template"],
            "missing_key_count": len(expected_keys) + 1,
        }

    answers = answer_template.get("answers")
    if not isinstance(answers, dict):
        return {
            **base,
            "missing_keys": ["answers"],
            "missing_key_count": len(expected_keys) + 1,
        }

    answered_keys = [key for key in expected_keys if _value_present(answers.get(key))]
    missing_keys = [key for key in expected_keys if key not in answered_keys]
    unknown_keys = sorted(set(answers) - set(expected_keys))
    source_answered = [
        key for key in source_required_keys if _value_present(answers.get(key))
    ]
    source_missing = [
        key for key in source_required_keys if key not in source_answered
    ]
    evidence_present = _value_present(answer_template.get("evidence"))
    owner_notes_present = _value_present(answer_template.get("owner_notes"))
    approval_phrase_present = _value_present(answers.get("approval_phrase"))
    header_errors = _header_errors(answer_template, expected_packet)

    if header_errors:
        validation_status = "header_mismatch"
    elif missing_keys:
        validation_status = "missing_answers"
    elif not evidence_present:
        validation_status = "missing_evidence"
    else:
        validation_status = "ready_for_review"

    ready_for_source_answer_import = (
        validation_status == "ready_for_review"
        and not source_missing
        and expected_packet["source_kind"] == "operator_supplied"
    )
    return {
        **base,
        "validation_status": validation_status,
        "answered_key_count": len(answered_keys),
        "missing_key_count": len(missing_keys),
        "missing_keys": missing_keys,
        "unknown_key_count": len(unknown_keys),
        "unknown_keys": unknown_keys,
        "source_intake_answered_key_count": len(source_answered),
        "source_intake_missing_key_count": len(source_missing),
        "source_intake_missing_keys": source_missing,
        "evidence_present": evidence_present,
        "owner_notes_present": owner_notes_present,
        "approval_phrase_present": approval_phrase_present,
        "header_error_count": len(header_errors),
        "header_errors": header_errors,
        "ready_for_source_answer_import": ready_for_source_answer_import,
        "ready_for_owner_approval_review": (
            ready_for_source_answer_import and approval_phrase_present
        ),
        "ready_for_profile_creation": False,
    }


def render_markdown(result: dict) -> str:
    lines = [
        "# Odoo Armenia First Source Answer Validation",
        "",
        f"Validated: `{result['validated_at']}`",
        f"Validation status: `{result['validation_status']}`",
        f"Source kind: `{result['source_kind']}`",
        f"Payload hash: `{result['payload_hash']}`",
        (
            f"Answered keys: `{result['answered_key_count']}` / "
            f"`{result['expected_answer_key_count']}`; source-intake keys: "
            f"`{result['source_intake_answered_key_count']}` / "
            f"`{result['source_intake_required_key_count']}`."
        ),
        f"Evidence present: `{str(result['evidence_present']).lower()}`",
        f"Approval phrase present: `{str(result['approval_phrase_present']).lower()}`",
        (
            "Ready for source answer import: "
            f"`{str(result['ready_for_source_answer_import']).lower()}`"
        ),
        (
            "Ready for owner approval review: "
            f"`{str(result['ready_for_owner_approval_review']).lower()}`"
        ),
        "",
    ]
    if result["header_errors"]:
        lines.extend(["## Header Errors", ""])
        lines.extend(f"- `{error}`" for error in result["header_errors"])
        lines.append("")
    if result["source_intake_missing_keys"]:
        lines.extend(["## Missing Source-Intake Keys", ""])
        lines.extend(f"- `{key}`" for key in result["source_intake_missing_keys"])
        lines.append("")
    if result["missing_keys"]:
        lines.extend(["## Missing Packet Keys", ""])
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
        help="External source-intake question XML path.",
    )
    parser.add_argument(
        "--payload",
        default="docs/odoo-armenia-first-source-answer-packet-latest.json",
        help="First-source answer packet JSON to validate.",
    )
    parser.add_argument(
        "--sync-check",
        default="docs/odoo-armenia-sync-check-latest.json",
        help="Path to the current sync-check JSON.",
    )
    parser.add_argument(
        "--json-out",
        default="docs/odoo-armenia-first-source-answer-validation-latest.json",
        help="Output JSON validation metadata path.",
    )
    parser.add_argument(
        "--markdown-out",
        default="docs/odoo-armenia-first-source-answer-validation-latest.md",
        help="Output Markdown validation summary path.",
    )
    args = parser.parse_args()

    root = Path(args.root).resolve()
    items = load_items(root / args.item_xml)
    source_questions = load_source_questions(root / args.source_question_xml)
    source_intake_required_keys = load_required_source_question_keys(
        root / args.source_question_xml
    )
    sync_check = load_sync_check(root / args.sync_check)
    expected_packet = build_packet(
        items,
        source_questions,
        source_intake_required_keys,
        sync_check,
    )
    payload_path = root / args.payload
    if payload_path.exists():
        payload_text = payload_path.read_text(encoding="utf-8")
    else:
        payload_text = json.dumps(expected_packet, indent=2, sort_keys=True)

    result = validate_payload(payload_text, expected_packet)
    result["payload_path"] = str(payload_path)
    result["expected_item_xml"] = str((root / args.item_xml).resolve())
    result["source_question_xml"] = str((root / args.source_question_xml).resolve())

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
