#!/usr/bin/env python3
"""Validate remaining-blocker evidence intake without storing evidence bodies.

The validator accepts a blank or privately filled evidence-intake JSON template
and emits metadata only: payload hash, bundle/slot counts, missing slot keys,
approval-phrase presence, readiness flags, and no-write safety flags. It never
copies evidence references or private values into the output.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from odoo_remaining_blocker_evidence_intake_template import SCHEMA_VERSION as TEMPLATE_SCHEMA_VERSION


SCHEMA_VERSION = "odoo_armenia_remaining_blocker_evidence_intake_validation.v1"
DEFAULT_INTAKE_JSON = Path("docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.json")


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


def _item_complete(item: dict) -> bool:
    required_fields = (
        "evidence_reference",
        "reviewer_or_owner",
        "evidence_date",
        "checksum_or_receipt_id",
    )
    return all(_value_present(item.get(field)) for field in required_fields)


def _base(payload_hash: str) -> dict:
    return {
        "schema": SCHEMA_VERSION,
        "validated_at": datetime.now(timezone.utc).isoformat(),
        "payload_hash": payload_hash,
        "payload_path": "",
        "source_template_schema": "",
        "source_template_generated_at": "",
        "source_sync_generated_at": "",
        "source_sync_overall": "",
        "validation_status": "invalid_json",
        "summary": {
            "bundle_count": 0,
            "matched_bundle_count": 0,
            "missing_bundle_count": 0,
            "gate_count": 0,
            "evidence_slot_count": 0,
            "filled_evidence_slot_count": 0,
            "complete_evidence_slot_count": 0,
            "missing_evidence_slot_count": 0,
            "approval_phrase_required_count": 0,
            "approval_phrase_present_count": 0,
            "approval_phrase_matched_count": 0,
            "evidence_complete_bundle_count": 0,
            "ready_for_private_review_bundle_count": 0,
            "regulated_ready_bundle_count": 0,
            "private_data_ready_bundle_count": 0,
            "can_clear_gate_when_validated_count": 0,
            "production_ready": False,
        },
        "missing_bundle_ids": [],
        "unknown_bundle_ids": [],
        "bundles": [],
        "safety": {
            "read_only": True,
            "metadata_only": True,
            "payload_hash_only": True,
            "stores_filled_evidence": False,
            "stores_private_file_paths": False,
            "stores_private_file_names": False,
            "stores_source_rows": False,
            "stores_credentials": False,
            "stores_certificates": False,
            "stores_private_keys": False,
            "imports_files": False,
            "connects_to_odoo": False,
            "creates_odoo_records": False,
            "clears_owner_gates": False,
            "approves_chart": False,
            "approves_tax_mapping": False,
            "publishes_reports": False,
            "posts_journals": False,
            "calls_external_services": False,
            "calls_ai_models": False,
        },
    }


def validate_payload(payload_text: str) -> dict:
    payload_hash = hashlib.sha256(payload_text.encode("utf-8")).hexdigest()
    base = _base(payload_hash)
    try:
        payload = json.loads(payload_text)
    except (TypeError, ValueError):
        return {
            **base,
            "missing_bundle_ids": ["valid_json"],
        }
    if not isinstance(payload, dict):
        return {
            **base,
            "missing_bundle_ids": ["json_object"],
        }

    bundles = payload.get("bundles")
    if not isinstance(bundles, list):
        return {
            **base,
            "source_template_schema": _text(payload.get("schema")),
            "validation_status": "invalid_shape",
            "missing_bundle_ids": ["bundles"],
        }

    bundle_rows = []
    gate_names = set()
    unknown_bundle_ids = []
    for bundle in bundles:
        if not isinstance(bundle, dict):
            unknown_bundle_ids.append("non_object_bundle")
            continue
        bundle_id = _text(bundle.get("id"))
        if not bundle_id:
            unknown_bundle_ids.append("missing_bundle_id")
            continue
        applies_to = [gate for gate in bundle.get("applies_to") or [] if _text(gate)]
        gate_names.update(applies_to)
        items = bundle.get("required_evidence_items")
        if not isinstance(items, list):
            items = []
        filled_items = [item for item in items if isinstance(item, dict) and _value_present(item.get("evidence_reference"))]
        complete_items = [item for item in items if isinstance(item, dict) and _item_complete(item)]
        missing_item_keys = [
            _text(item.get("key")) or f"slot_{index + 1}"
            for index, item in enumerate(items)
            if not isinstance(item, dict) or not _item_complete(item)
        ]
        approval_required = _text(bundle.get("approval_phrase_required"))
        approval_entered = _text(bundle.get("approval_phrase_entered"))
        approval_present = bool(approval_entered)
        approval_matches = bool(approval_required and approval_entered == approval_required)
        evidence_complete = bool(bundle.get("evidence_complete"))
        ready_for_private_review = (
            bool(items)
            and len(complete_items) == len(items)
            and (not approval_required or approval_matches)
            and evidence_complete
        )
        bundle_rows.append({
            "id": bundle_id,
            "name": _text(bundle.get("name")),
            "categories": list(bundle.get("categories") or []),
            "applies_to": applies_to,
            "verification_gates": list(bundle.get("verification_gates") or []),
            "evidence_slot_count": len(items),
            "filled_evidence_slot_count": len(filled_items),
            "complete_evidence_slot_count": len(complete_items),
            "missing_evidence_slot_count": max(len(items) - len(complete_items), 0),
            "missing_evidence_item_keys": missing_item_keys,
            "approval_phrase_required": bool(approval_required),
            "approval_phrase_present": approval_present,
            "approval_phrase_matches_required": approval_matches,
            "evidence_complete_declared": evidence_complete,
            "ready_for_private_review": ready_for_private_review,
            "regulated_approval_required": bool(bundle.get("regulated_approval_required")),
            "private_data_required": bool(bundle.get("private_data_required")),
            "can_clear_gate_when_validated": False,
        })

    evidence_slot_count = sum(row["evidence_slot_count"] for row in bundle_rows)
    complete_slot_count = sum(row["complete_evidence_slot_count"] for row in bundle_rows)
    filled_slot_count = sum(row["filled_evidence_slot_count"] for row in bundle_rows)
    missing_slot_count = sum(row["missing_evidence_slot_count"] for row in bundle_rows)
    approval_required_count = sum(1 for row in bundle_rows if row["approval_phrase_required"])
    approval_present_count = sum(1 for row in bundle_rows if row["approval_phrase_present"])
    approval_matched_count = sum(1 for row in bundle_rows if row["approval_phrase_matches_required"])
    ready_count = sum(1 for row in bundle_rows if row["ready_for_private_review"])
    evidence_complete_count = sum(1 for row in bundle_rows if row["evidence_complete_declared"])
    regulated_ready_count = sum(
        1 for row in bundle_rows if row["regulated_approval_required"] and row["ready_for_private_review"]
    )
    private_data_ready_count = sum(
        1 for row in bundle_rows if row["private_data_required"] and row["ready_for_private_review"]
    )
    if payload.get("schema") != TEMPLATE_SCHEMA_VERSION:
        validation_status = "schema_mismatch"
    elif unknown_bundle_ids:
        validation_status = "invalid_shape"
    elif missing_slot_count or approval_matched_count < approval_required_count or evidence_complete_count < len(bundle_rows):
        validation_status = "missing_evidence"
    else:
        validation_status = "ready_for_private_review"

    return {
        **base,
        "source_template_schema": _text(payload.get("schema")),
        "source_template_generated_at": _text(payload.get("generated_at")),
        "source_sync_generated_at": _text(payload.get("source_sync_generated_at")),
        "source_sync_overall": _text(payload.get("source_sync_overall")),
        "validation_status": validation_status,
        "summary": {
            "bundle_count": len(bundle_rows),
            "matched_bundle_count": len(bundle_rows),
            "missing_bundle_count": 0,
            "gate_count": len(gate_names),
            "evidence_slot_count": evidence_slot_count,
            "filled_evidence_slot_count": filled_slot_count,
            "complete_evidence_slot_count": complete_slot_count,
            "missing_evidence_slot_count": missing_slot_count,
            "approval_phrase_required_count": approval_required_count,
            "approval_phrase_present_count": approval_present_count,
            "approval_phrase_matched_count": approval_matched_count,
            "evidence_complete_bundle_count": evidence_complete_count,
            "ready_for_private_review_bundle_count": ready_count,
            "regulated_ready_bundle_count": regulated_ready_count,
            "private_data_ready_bundle_count": private_data_ready_count,
            "can_clear_gate_when_validated_count": 0,
            "production_ready": False,
        },
        "missing_bundle_ids": [],
        "unknown_bundle_ids": unknown_bundle_ids,
        "bundles": bundle_rows,
    }


def comparable(validation: dict) -> dict:
    result = dict(validation or {})
    result.pop("validated_at", None)
    result.pop("payload_path", None)
    return result


def render_markdown(result: dict) -> str:
    summary = result["summary"]
    lines = [
        "# Odoo Armenia Remaining Blocker Evidence Intake Validation",
        "",
        f"Validated: `{result['validated_at']}`",
        f"Validation status: `{result['validation_status']}`",
        f"Payload hash: `{result['payload_hash']}`",
        f"Source sync overall: `{result['source_sync_overall'] or 'unknown'}`",
        f"Bundles: `{summary['matched_bundle_count']}` / `{summary['bundle_count']}`",
        f"Gates covered: `{summary['gate_count']}`",
        (
            f"Evidence slots complete: `{summary['complete_evidence_slot_count']}` / "
            f"`{summary['evidence_slot_count']}`; filled references: "
            f"`{summary['filled_evidence_slot_count']}`."
        ),
        (
            f"Approval phrases matched: `{summary['approval_phrase_matched_count']}` / "
            f"`{summary['approval_phrase_required_count']}`."
        ),
        f"Ready for private review bundles: `{summary['ready_for_private_review_bundle_count']}`",
        f"Can clear gates from this validator: `{summary['can_clear_gate_when_validated_count']}`",
        "",
        "## Bundles",
        "",
        "| Bundle | Slots complete | Approval phrase | Ready for private review | Missing slot keys |",
        "| --- | ---: | --- | --- | --- |",
    ]
    for bundle in result["bundles"]:
        missing = ", ".join(f"`{key}`" for key in bundle["missing_evidence_item_keys"]) or "`none`"
        lines.append(
            f"| {bundle['name']} | `{bundle['complete_evidence_slot_count']}` / "
            f"`{bundle['evidence_slot_count']}` | "
            f"`{str(bundle['approval_phrase_matches_required']).lower()}` | "
            f"`{str(bundle['ready_for_private_review']).lower()}` | {missing} |"
        )
    if result["unknown_bundle_ids"]:
        lines.extend(["", "## Unknown Bundle IDs", ""])
        lines.extend(f"- `{bundle_id}`" for bundle_id in result["unknown_bundle_ids"])
    lines.extend([
        "",
        "## Safety",
        "",
        "- Metadata-only validation.",
        "- Does not echo evidence references, reviewer names, dates, private paths, credentials, certificates, private keys, or source rows.",
        "- Does not import files, create Odoo records, clear gates, approve chart/tax mappings, publish reports, post journals, call external services, or call AI models.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--intake-json", type=Path, default=DEFAULT_INTAKE_JSON)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    payload_text = args.intake_json.read_text(encoding="utf-8")
    result = validate_payload(payload_text)
    result["payload_path"] = str(args.intake_json)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown = render_markdown(result)
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
