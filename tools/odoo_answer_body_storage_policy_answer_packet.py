#!/usr/bin/env python3
"""Generate the blank answer-body storage policy packet for Odoo Armenia.

The packet is a focused handoff for deciding whether filled owner/operator
answers must stay outside Odoo, or whether a later private encrypted storage
path may be built. It contains blank answer slots, live no-body intake
evidence, and no storage, access-policy, approval, or production side effects.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from odoo_owner_decision_packet import build_packet as build_owner_decision_packet
from odoo_owner_decision_packet import load_sync_check


DECISION_ID = "answer_body_storage"

QUESTION_METADATA = {
    "storage_policy": {
        "question": "Should filled owner/operator answer bodies remain outside Odoo, or may Odoo store them?",
        "guidance": "Use metadata_only, outside_odoo_private_reference, encrypted_odoo_storage, or rejected_with_changes.",
        "example_answer": "metadata_only",
        "answer_kind": "selection",
    },
    "allowed_storage_location": {
        "question": "If storage is allowed later, where may filled answer bodies live?",
        "guidance": "Prefer outside_odoo_private_reference until encrypted storage is explicitly approved.",
        "example_answer": "outside_odoo_private_reference",
        "answer_kind": "selection",
    },
    "encryption_required": {
        "question": "Is encryption required before any private answer-body storage is implemented?",
        "guidance": "Use yes, no, or not_applicable_metadata_only.",
        "example_answer": "yes",
        "answer_kind": "boolean_or_text",
    },
    "retention_policy": {
        "question": "What retention policy applies to filled owner/operator answer bodies?",
        "guidance": "Use a retention period or say metadata_only_no_body_retention.",
        "example_answer": "metadata_only_no_body_retention",
        "answer_kind": "text",
    },
    "operator_access_policy": {
        "question": "Who may view or submit filled operator answer bodies if private storage is approved?",
        "guidance": "Reference roles only; avoid personal contact details in this packet.",
        "example_answer": "owner_approved_operator_roles_only",
        "answer_kind": "text",
    },
    "approval_status": {
        "question": "What is the approval status for the answer-body storage policy?",
        "guidance": "Use blocked, approved_metadata_only, approved_for_private_storage_review, or rejected_with_changes.",
        "example_answer": "blocked",
        "answer_kind": "selection",
    },
}


def _decision(owner_packet: dict) -> dict:
    for decision in owner_packet.get("decisions", []):
        if decision.get("id") == DECISION_ID:
            return decision
    return {}


def _runtime_evidence(sync_check: dict) -> dict:
    runtime = sync_check.get("runtime", {})
    board = runtime.get("operator_decision_board", {})
    bundle_intake = runtime.get("operator_answer_bundle_intake", {})
    bundle = runtime.get("operator_answer_bundle", {})
    dashboard = runtime.get("operator_dashboard", {})
    handoff = runtime.get("operator_evidence_handoff", {})
    return {
        "decision_board_summary": board.get("decision_status_summary", ""),
        "operator_answer_intake": runtime.get("operator_answer_intake", {}),
        "operator_answer_bundle": bundle,
        "operator_answer_bundle_intake": bundle_intake,
        "operator_dashboard": dashboard,
        "operator_evidence_handoff": handoff,
        "storage_evidence_summary": (
            "bundle_filled_answer_bodies="
            f"{bundle.get('latest_filled_answer_body_stored') or 'unknown'}; "
            "dashboard_answer_body_stored="
            f"{dashboard.get('answer_body_stored') or 'unknown'}; "
            "operator_ready_bundle_previews="
            f"{bundle_intake.get('operator_ready_for_review', 0)}; "
            "synthetic_ready_bundle_previews="
            f"{bundle_intake.get('synthetic_ready_for_review', 0)}; "
            "handoff_private_reference_rows="
            f"{handoff.get('private_reference_rows', 0)}; "
            "handoff_statuses="
            f"{handoff.get('handoff_status_summary') or 'none'}"
        ),
    }


def build_packet(sync_check: dict | None = None) -> dict:
    sync_check = sync_check or {}
    owner_packet = build_owner_decision_packet(sync_check)
    decision = _decision(owner_packet)
    answer_keys = list(decision.get("answer_keys") or QUESTION_METADATA)
    questions = []
    for sequence, key in enumerate(answer_keys, start=10):
        metadata = QUESTION_METADATA.get(key, {})
        questions.append({
            "sequence": sequence,
            "key": key,
            "question": metadata.get("question") or f"Provide `{key}`.",
            "guidance": metadata.get("guidance") or "Owner storage-policy answer required.",
            "example_answer": metadata.get("example_answer") or "",
            "answer_kind": metadata.get("answer_kind") or "text",
            "required_for_storage_policy_review": True,
            "required_for_private_storage_review": key in {
                "storage_policy",
                "allowed_storage_location",
                "encryption_required",
                "retention_policy",
                "operator_access_policy",
                "approval_status",
            },
        })
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_sync_check_generated_at": sync_check.get("generated_at", ""),
        "source_owner_decision_packet_generated_at": owner_packet.get("generated_at", ""),
        "overall_status": sync_check.get("evaluation", {}).get("overall", "unknown"),
        "decision_id": decision.get("id", DECISION_ID),
        "title": decision.get("title", "Decide answer-body storage policy"),
        "question": decision.get("question", ""),
        "recommended_default": decision.get(
            "recommended_default",
            "metadata_only_until_private_encrypted_storage_is_approved",
        ),
        "blocking_gates": list(decision.get("blocked_gates") or []),
        "gate_names": list(decision.get("gate_names") or []),
        "required_evidence": decision.get("required_evidence", ""),
        "safe_next_action": decision.get(
            "safe_next_action",
            "Keep no-body previews as the only supported path until storage policy is approved.",
        ),
        "source_kind": "operator_supplied",
        "answer_key_count": len(answer_keys),
        "filled_answer_count": 0,
        "answer_body_filled": False,
        "questions": questions,
        "live_evidence": _runtime_evidence(sync_check),
        "answer_template": {
            "decision_id": decision.get("id", DECISION_ID),
            "title": decision.get("title", "Decide answer-body storage policy"),
            "source_kind": "operator_supplied",
            "blocking_gates": list(decision.get("blocked_gates") or []),
            "answers": {key: "" for key in answer_keys},
            "evidence": "",
            "owner_notes": "",
        },
        "safety": {
            "read_only": True,
            "blank_template": True,
            "stores_filled_answer_bodies": False,
            "creates_odoo_records": False,
            "clears_owner_gates": False,
            "enables_answer_body_storage": False,
            "writes_attachments": False,
            "writes_private_storage": False,
            "changes_access_policy": False,
            "stores_credentials": False,
            "calls_external_services": False,
            "runs_model_calls": False,
            "posts_journals": False,
            "files_submissions": False,
        },
    }


def render_markdown(packet: dict) -> str:
    lines = [
        "# Odoo Armenia Answer-Body Storage Policy Answer Packet",
        "",
        f"Generated: `{packet['generated_at']}`",
        f"Source sync check generated: `{packet['source_sync_check_generated_at'] or 'unknown'}`",
        f"Overall status: `{packet['overall_status']}`",
        f"Decision: `{packet['decision_id']}`",
        f"Recommended default: `{packet['recommended_default']}`",
        f"Answer keys: `{packet['answer_key_count']}`; filled answers: `{packet['filled_answer_count']}`.",
        "",
        "Answer these questions in the JSON artifact. This packet decides storage policy only; "
        "it does not store filled answer bodies, create Odoo records, write attachments, change "
        "access policy, or clear owner gates.",
        "",
        "## Live Evidence",
        "",
        packet.get("live_evidence", {}).get("storage_evidence_summary") or "No storage evidence summary found.",
        "",
        "## Questions",
        "",
        "| Key | Private Storage Review | Question | Guidance | Example |",
        "| --- | --- | --- | --- | --- |",
    ]
    for question in packet["questions"]:
        private_storage = "yes" if question["required_for_private_storage_review"] else "no"
        lines.append(
            "| "
            f"`{question['key']}` | "
            f"`{private_storage}` | "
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
        "- Does not create Odoo records.",
        "- Does not clear owner gates.",
        "- Does not enable answer-body storage.",
        "- Does not write attachments or private storage.",
        "- Does not change access policy.",
        "- Does not store credentials, call external services, or call AI models.",
        "- Does not post journals or file submissions.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="Workspace root.")
    parser.add_argument(
        "--sync-check",
        default="docs/odoo-armenia-sync-check-latest.json",
        help="Path to the current sync-check JSON.",
    )
    parser.add_argument(
        "--json-out",
        default="docs/odoo-armenia-answer-body-storage-policy-answer-packet-latest.json",
        help="Output JSON packet path.",
    )
    parser.add_argument(
        "--markdown-out",
        default="docs/odoo-armenia-answer-body-storage-policy-answer-packet-latest.md",
        help="Output Markdown packet path.",
    )
    args = parser.parse_args()

    root = Path(args.root).resolve()
    sync_check = load_sync_check(root / args.sync_check)
    packet = build_packet(sync_check)

    json_out = root / args.json_out
    markdown_out = root / args.markdown_out
    json_out.parent.mkdir(parents=True, exist_ok=True)
    markdown_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(
        json.dumps(packet, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    markdown = render_markdown(packet)
    markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
