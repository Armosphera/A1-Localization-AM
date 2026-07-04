#!/usr/bin/env python3
"""Generate the blank Armenian chart approval answer packet for Odoo Armenia.

The packet is a focused handoff for the current Armenian numbered chart owner
decision. It contains blank answer slots, question metadata, live read-only
chart replacement evidence, and no approval side effects. Filled answer bodies
should remain outside git unless the owner explicitly approves a private
storage policy.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from odoo_owner_decision_packet import build_packet as build_owner_decision_packet
from odoo_owner_decision_packet import load_sync_check


DECISION_ID = "armenian_chart_approval"

QUESTION_METADATA = {
    "accountant_name": {
        "question": "Who is the accountant/CPA reviewer for the Armenian numbered chart?",
        "guidance": "Capture role/name metadata only; avoid personal contact details in this packet.",
        "example_answer": "CPA reviewer / chief accountant",
        "answer_kind": "text",
    },
    "approval_status": {
        "question": "What is the approval status for the current Armenian numbered chart?",
        "guidance": "Use blocked, approved_for_review, approved_for_pilot, or rejected_with_changes.",
        "example_answer": "blocked",
        "answer_kind": "selection",
    },
    "approval_date": {
        "question": "What is the date of the accountant/CPA review?",
        "guidance": "Use ISO date format if approved or reviewed; leave blank in the generated template.",
        "example_answer": "2026-07-04",
        "answer_kind": "date",
    },
    "approved_chart_version": {
        "question": "Which chart version or source snapshot was reviewed?",
        "guidance": "Reference the exact chart CSV/source version, not a vague description.",
        "example_answer": "am-chart-draft-2026-07-private-review",
        "answer_kind": "text",
    },
    "source_references": {
        "question": "Which source references support the Armenian numbered chart?",
        "guidance": "Use URLs or private evidence references; do not paste copyrighted source text.",
        "example_answer": "private-review-packet://armenian-chart-source",
        "answer_kind": "reference_list",
    },
    "exceptions_or_required_changes": {
        "question": "What exceptions or required chart changes did the reviewer identify?",
        "guidance": "Use none, or provide private issue references and required correction metadata.",
        "example_answer": "none",
        "answer_kind": "text",
    },
    "approval_phrase": {
        "question": "Has the owner/accountant explicitly approved chart source review?",
        "guidance": "This phrase does not apply the chart by itself; Odoo still keeps the chart source gate blocked until explicit implementation work is done.",
        "example_answer": "I approve this Armenian chart source for review",
        "answer_kind": "text",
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
    return {
        "decision_board_summary": board.get("chart_replacement_evidence_summary", ""),
        "chart_template_files": runtime.get("chart_template_files", {}),
        "chart_integrity": runtime.get("chart_integrity", {}),
        "chart_load_proof": runtime.get("chart_load_proof", {}),
        "chart_approval_packets": runtime.get("chart_approval_packets", {}),
        "chart_replacement_checklist": runtime.get("chart_replacement_checklist", {}),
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
            "guidance": metadata.get("guidance") or "Accountant/CPA answer required.",
            "example_answer": metadata.get("example_answer") or "",
            "answer_kind": metadata.get("answer_kind") or "text",
            "required_for_chart_review": True,
            "required_for_source_reference": key in {
                "approval_status",
                "approval_date",
                "approved_chart_version",
                "source_references",
                "approval_phrase",
            },
        })
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_sync_check_generated_at": sync_check.get("generated_at", ""),
        "source_owner_decision_packet_generated_at": owner_packet.get("generated_at", ""),
        "overall_status": sync_check.get("evaluation", {}).get("overall", "unknown"),
        "decision_id": decision.get("id", DECISION_ID),
        "title": decision.get("title", "Approve or defer the Armenian numbered chart"),
        "question": decision.get("question", ""),
        "recommended_default": decision.get(
            "recommended_default",
            "keep_draft_until_accountant_approved_source_exists",
        ),
        "blocking_gates": list(decision.get("blocked_gates") or []),
        "gate_names": list(decision.get("gate_names") or []),
        "required_evidence": decision.get("required_evidence", ""),
        "safe_next_action": decision.get(
            "safe_next_action",
            "Keep the current chart as development draft unless an approved source is provided.",
        ),
        "source_kind": "operator_supplied",
        "answer_key_count": len(answer_keys),
        "filled_answer_count": 0,
        "answer_body_filled": False,
        "questions": questions,
        "live_evidence": _runtime_evidence(sync_check),
        "answer_template": {
            "decision_id": decision.get("id", DECISION_ID),
            "title": decision.get("title", "Approve or defer the Armenian numbered chart"),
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
            "approves_chart": False,
            "applies_chart_source": False,
            "loads_chart": False,
            "creates_accounts": False,
            "creates_taxes": False,
            "posts_journals": False,
            "calls_external_services": False,
            "runs_model_calls": False,
        },
    }


def render_markdown(packet: dict) -> str:
    lines = [
        "# Odoo Armenia Chart Approval Answer Packet",
        "",
        f"Generated: `{packet['generated_at']}`",
        f"Source sync check generated: `{packet['source_sync_check_generated_at'] or 'unknown'}`",
        f"Overall status: `{packet['overall_status']}`",
        f"Decision: `{packet['decision_id']}`",
        f"Recommended default: `{packet['recommended_default']}`",
        f"Answer keys: `{packet['answer_key_count']}`; filled answers: `{packet['filled_answer_count']}`.",
        "",
        "Answer these questions in the JSON artifact. This packet prepares accountant/CPA "
        "chart source review only; it does not approve the chart, apply source rows, create "
        "accounts, create taxes, post journals, or clear owner gates.",
        "",
        "## Live Evidence",
        "",
        packet.get("live_evidence", {}).get("decision_board_summary") or "No decision-board evidence summary found.",
        "",
        "## Questions",
        "",
        "| Key | Source Reference | Question | Guidance | Example |",
        "| --- | --- | --- | --- | --- |",
    ]
    for question in packet["questions"]:
        source_reference = "yes" if question["required_for_source_reference"] else "no"
        lines.append(
            "| "
            f"`{question['key']}` | "
            f"`{source_reference}` | "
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
        "- Does not approve or apply chart source rows.",
        "- Does not load charts, create accounts, create taxes, or post journals.",
        "- Does not call external services or AI models.",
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
        default="docs/odoo-armenia-chart-approval-answer-packet-latest.json",
        help="Output JSON packet path.",
    )
    parser.add_argument(
        "--markdown-out",
        default="docs/odoo-armenia-chart-approval-answer-packet-latest.md",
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
    json_out.write_text(json.dumps(packet, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown = render_markdown(packet)
    markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
