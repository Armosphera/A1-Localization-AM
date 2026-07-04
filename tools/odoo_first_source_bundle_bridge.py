#!/usr/bin/env python3
"""Bridge a focused first-source packet to the full operator bundle contract.

The bridge is intentionally redacted. It proves the focused first-source answer
packet maps to the full `l10n_am_oc` operator evidence bundle item, but it never
writes answer values, creates Odoo records, clears gates, or imports source rows.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from odoo_first_source_answer_packet import (
    SOURCE_QUESTION_XML,
    build_packet as build_first_source_packet,
    load_source_questions,
)
from odoo_first_source_answer_validate import validate_payload as validate_first_source_payload
from odoo_operator_evidence_bundle_template import (
    ITEM_XML,
    build_template as build_operator_bundle_template,
    load_items,
    load_sync_check,
)
from odoo_operator_evidence_bundle_validate import (
    EXTERNAL_FIRST_SOURCE_ITEM_NAME,
    load_required_source_question_keys,
)


def _target_bundle_item(bundle_template: dict, item_name: str) -> dict:
    for item in bundle_template.get("items") or []:
        if item.get("name") == item_name:
            return item
    return {}


def build_bridge(payload_text: str, first_source_packet: dict, operator_bundle_template: dict) -> dict:
    validation = validate_first_source_payload(payload_text, first_source_packet)
    target_item = _target_bundle_item(
        operator_bundle_template,
        first_source_packet.get("item_name", EXTERNAL_FIRST_SOURCE_ITEM_NAME),
    )
    focused_keys = [question.get("key") for question in first_source_packet.get("questions", [])]
    bundle_keys = list(target_item.get("answer_keys") or [])
    matched_keys = [key for key in focused_keys if key in set(bundle_keys)]
    missing_from_bundle = sorted(set(focused_keys) - set(bundle_keys))
    extra_bundle_keys = sorted(set(bundle_keys) - set(focused_keys))
    shape_ready = bool(target_item) and not missing_from_bundle and not extra_bundle_keys
    ready_for_bundle_item_preview = (
        shape_ready
        and validation.get("validation_status") == "ready_for_review"
        and validation.get("evidence_present")
        and validation.get("ready_for_source_answer_import")
    )
    return {
        "bridged_at": datetime.now(timezone.utc).isoformat(),
        "payload_hash": validation.get("payload_hash", ""),
        "payload_path": "",
        "source_kind": first_source_packet.get("source_kind", "operator_supplied"),
        "focused_packet_item_name": first_source_packet.get("item_name", EXTERNAL_FIRST_SOURCE_ITEM_NAME),
        "target_bundle_item_name": target_item.get("name", ""),
        "target_bundle_item_present": bool(target_item),
        "operator_bundle_item_count": int(operator_bundle_template.get("item_count") or 0),
        "operator_bundle_answer_key_count_total": int(
            operator_bundle_template.get("answer_key_count_total") or 0
        ),
        "focused_answer_key_count": len(focused_keys),
        "bundle_item_answer_key_count": len(bundle_keys),
        "matched_answer_key_count": len(matched_keys),
        "missing_from_bundle_key_count": len(missing_from_bundle),
        "missing_from_bundle_keys": missing_from_bundle,
        "extra_bundle_key_count": len(extra_bundle_keys),
        "extra_bundle_keys": extra_bundle_keys,
        "source_intake_required_key_count": validation.get("source_intake_required_key_count", 0),
        "source_intake_answered_key_count": validation.get("source_intake_answered_key_count", 0),
        "source_intake_missing_key_count": validation.get("source_intake_missing_key_count", 0),
        "validation_status": validation.get("validation_status", "invalid_json"),
        "answered_key_count": validation.get("answered_key_count", 0),
        "missing_key_count": validation.get("missing_key_count", 0),
        "unknown_key_count": validation.get("unknown_key_count", 0),
        "evidence_present": validation.get("evidence_present", False),
        "owner_notes_present": validation.get("owner_notes_present", False),
        "approval_phrase_present": validation.get("approval_phrase_present", False),
        "ready_for_source_answer_import": validation.get("ready_for_source_answer_import", False),
        "ready_for_owner_approval_review": validation.get("ready_for_owner_approval_review", False),
        "focused_item_can_populate_bundle_item": shape_ready,
        "ready_for_bundle_item_preview": ready_for_bundle_item_preview,
        "ready_for_full_operator_bundle_preview": False,
        "ready_for_profile_creation": False,
        "redacted_patch_descriptor": {
            "target_bundle_item_name": target_item.get("name", ""),
            "target_blocking_gate": target_item.get("blocking_gate", ""),
            "target_module": target_item.get("target_module", ""),
            "matched_answer_key_count": len(matched_keys),
            "answer_values_included": False,
            "evidence_value_included": False,
            "owner_notes_value_included": False,
        },
        "safety": {
            "metadata_only": True,
            "answer_values_included": False,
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


def render_markdown(result: dict) -> str:
    lines = [
        "# Odoo Armenia First Source Bundle Bridge",
        "",
        f"Bridged: `{result['bridged_at']}`",
        f"Validation status: `{result['validation_status']}`",
        f"Source kind: `{result['source_kind']}`",
        f"Payload hash: `{result['payload_hash']}`",
        (
            f"Focused keys matched in bundle item: `{result['matched_answer_key_count']}` / "
            f"`{result['focused_answer_key_count']}`."
        ),
        (
            f"Source-intake keys answered: `{result['source_intake_answered_key_count']}` / "
            f"`{result['source_intake_required_key_count']}`."
        ),
        f"Target bundle item present: `{str(result['target_bundle_item_present']).lower()}`",
        (
            "Focused item can populate bundle item: "
            f"`{str(result['focused_item_can_populate_bundle_item']).lower()}`"
        ),
        (
            "Ready for bundle item preview: "
            f"`{str(result['ready_for_bundle_item_preview']).lower()}`"
        ),
        (
            "Ready for full operator bundle preview: "
            f"`{str(result['ready_for_full_operator_bundle_preview']).lower()}`"
        ),
        "",
    ]
    if result["missing_from_bundle_keys"]:
        lines.extend(["## Missing From Bundle", ""])
        lines.extend(f"- `{key}`" for key in result["missing_from_bundle_keys"])
        lines.append("")
    if result["extra_bundle_keys"]:
        lines.extend(["## Extra Bundle Keys", ""])
        lines.extend(f"- `{key}`" for key in result["extra_bundle_keys"])
        lines.append("")
    lines.extend([
        "## Redacted Patch Descriptor",
        "",
        f"- Target item: `{result['redacted_patch_descriptor']['target_bundle_item_name']}`",
        f"- Target module: `{result['redacted_patch_descriptor']['target_module']}`",
        f"- Target gate: `{result['redacted_patch_descriptor']['target_blocking_gate']}`",
        f"- Answer values included: `{str(result['redacted_patch_descriptor']['answer_values_included']).lower()}`",
        "",
        "## Safety",
        "",
        "- Metadata only.",
        "- Does not include answer, evidence, or owner-note values.",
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
        "--sync-check",
        default="docs/odoo-armenia-sync-check-latest.json",
        help="Path to the current sync-check JSON.",
    )
    parser.add_argument(
        "--payload",
        default="docs/odoo-armenia-first-source-answer-packet-latest.json",
        help="Focused first-source answer packet JSON to bridge.",
    )
    parser.add_argument(
        "--json-out",
        default="docs/odoo-armenia-first-source-bundle-bridge-latest.json",
        help="Output JSON bridge metadata path.",
    )
    parser.add_argument(
        "--markdown-out",
        default="docs/odoo-armenia-first-source-bundle-bridge-latest.md",
        help="Output Markdown bridge summary path.",
    )
    args = parser.parse_args()

    root = Path(args.root).resolve()
    items = load_items(root / args.item_xml)
    source_questions = load_source_questions(root / args.source_question_xml)
    source_intake_required_keys = load_required_source_question_keys(
        root / args.source_question_xml
    )
    sync_check = load_sync_check(root / args.sync_check)
    first_source_packet = build_first_source_packet(
        items,
        source_questions,
        source_intake_required_keys,
        sync_check,
    )
    operator_bundle_template = build_operator_bundle_template(items, sync_check)
    payload_path = root / args.payload
    if payload_path.exists():
        payload_text = payload_path.read_text(encoding="utf-8")
    else:
        payload_text = json.dumps(first_source_packet, indent=2, sort_keys=True)

    result = build_bridge(payload_text, first_source_packet, operator_bundle_template)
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
