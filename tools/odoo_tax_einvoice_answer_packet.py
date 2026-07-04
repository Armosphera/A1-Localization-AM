#!/usr/bin/env python3
"""Generate the blank tax/e-invoice CPA/SRC answer packet for Odoo Armenia.

The packet is a focused handoff for the current tax/e-invoice owner decision.
It contains blank answer slots, question metadata, live read-only evidence
counters, and no approval side effects. Filled answer bodies should remain
outside git unless the owner explicitly approves a private storage policy.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from odoo_owner_decision_packet import build_packet as build_owner_decision_packet
from odoo_owner_decision_packet import load_sync_check


DECISION_ID = "tax_einvoice_review"

QUESTION_METADATA = {
    "reviewer_name": {
        "question": "Who is the CPA/legal/SRC reviewer for the tax and e-invoice gate?",
        "guidance": "Capture role/name metadata only; avoid personal contact details in this packet.",
        "example_answer": "CPA reviewer / Armenian tax counsel",
        "answer_kind": "text",
    },
    "vat_rate_confirmed": {
        "question": "Has the VAT mapping and rate basis been confirmed?",
        "guidance": "Reference the reviewed mapping rows and current Armenian tax-law source.",
        "example_answer": "yes - evidence reference only",
        "answer_kind": "boolean_or_text",
    },
    "profit_tax_rate_confirmed": {
        "question": "Has the profit-tax mapping and rate basis been confirmed?",
        "guidance": "Reference the reviewed mapping rows and current Armenian tax-law source.",
        "example_answer": "yes - evidence reference only",
        "answer_kind": "boolean_or_text",
    },
    "employee_withholding_rate_confirmed": {
        "question": "Has the employee withholding mapping and rate basis been confirmed?",
        "guidance": "Reference the reviewed mapping rows and current Armenian tax-law source.",
        "example_answer": "yes - evidence reference only",
        "answer_kind": "boolean_or_text",
    },
    "src_reference_urls": {
        "question": "Which SRC/legal references support the approved tax return and e-invoice scope?",
        "guidance": "Use URLs or private evidence references; do not paste copyrighted source text.",
        "example_answer": "arlis.am/...; petekamutner.am/...",
        "answer_kind": "reference_list",
    },
    "approved_mapping_rows": {
        "question": "Which tax mapping rows are approved for pilot review?",
        "guidance": "List mapping identifiers or a private review artifact reference.",
        "example_answer": "all 11 current rows reviewed in private packet",
        "answer_kind": "reference_list",
    },
    "src_schema_version": {
        "question": "Which SRC e-invoice schema/provider version was reviewed?",
        "guidance": "Record the schema/provider version or mark it explicitly deferred.",
        "example_answer": "deferred until provider contract",
        "answer_kind": "text",
    },
    "provider_contract_status": {
        "question": "What is the e-invoice provider/SRC integration contract status?",
        "guidance": "Use not_started, under_review, approved_for_pilot, or deferred.",
        "example_answer": "under_review",
        "answer_kind": "selection",
    },
    "approval_status": {
        "question": "What is the approval status for this tax/e-invoice gate?",
        "guidance": "Use blocked, approved_for_review, approved_for_pilot, or rejected_with_changes.",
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
    return {
        "decision_board_summary": board.get("tax_einvoice_evidence_summary", ""),
        "tax_report_mappings": runtime.get("tax_report_mappings", {}),
        "tax_returns": runtime.get("tax_returns", {}),
        "einvoice": runtime.get("einvoice", {}),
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
            "guidance": metadata.get("guidance") or "CPA/legal/SRC answer required.",
            "example_answer": metadata.get("example_answer") or "",
            "answer_kind": metadata.get("answer_kind") or "text",
            "required_for_tax_review": True,
            "required_for_src_review": key in {
                "reviewer_name",
                "src_reference_urls",
                "src_schema_version",
                "provider_contract_status",
                "approval_status",
            },
        })
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_sync_check_generated_at": sync_check.get("generated_at", ""),
        "source_owner_decision_packet_generated_at": owner_packet.get("generated_at", ""),
        "overall_status": sync_check.get("evaluation", {}).get("overall", "unknown"),
        "decision_id": decision.get("id", DECISION_ID),
        "title": decision.get("title", "Approve tax mappings and e-invoice submission scope"),
        "question": decision.get("question", ""),
        "recommended_default": decision.get(
            "recommended_default",
            "keep_tax_and_einvoice_audit_only_until_cpa_src_review",
        ),
        "blocking_gates": list(decision.get("blocked_gates") or []),
        "gate_names": list(decision.get("gate_names") or []),
        "required_evidence": decision.get("required_evidence", ""),
        "safe_next_action": decision.get(
            "safe_next_action",
            "Keep tax returns audit-only and e-invoice generation local review-only.",
        ),
        "source_kind": "operator_supplied",
        "answer_key_count": len(answer_keys),
        "filled_answer_count": 0,
        "answer_body_filled": False,
        "questions": questions,
        "live_evidence": _runtime_evidence(sync_check),
        "answer_template": {
            "decision_id": decision.get("id", DECISION_ID),
            "title": decision.get("title", "Approve tax mappings and e-invoice submission scope"),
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
            "approves_tax_mappings": False,
            "implements_account_reports": False,
            "unblocks_tax_returns": False,
            "files_tax_returns": False,
            "generates_official_einvoice": False,
            "signs_einvoices": False,
            "submits_einvoices": False,
            "calls_external_services": False,
            "posts_journals": False,
            "runs_model_calls": False,
        },
    }


def render_markdown(packet: dict) -> str:
    lines = [
        "# Odoo Armenia Tax/E-Invoice Answer Packet",
        "",
        f"Generated: `{packet['generated_at']}`",
        f"Source sync check generated: `{packet['source_sync_check_generated_at'] or 'unknown'}`",
        f"Overall status: `{packet['overall_status']}`",
        f"Decision: `{packet['decision_id']}`",
        f"Recommended default: `{packet['recommended_default']}`",
        f"Answer keys: `{packet['answer_key_count']}`; filled answers: `{packet['filled_answer_count']}`.",
        "",
        "Answer these questions in the JSON artifact. This packet prepares CPA/SRC review only; "
        "it does not approve mappings, enable filings, sign e-invoices, submit e-invoices, or "
        "clear owner gates.",
        "",
        "## Live Evidence",
        "",
        packet.get("live_evidence", {}).get("decision_board_summary") or "No decision-board evidence summary found.",
        "",
        "## Questions",
        "",
        "| Key | SRC Review | Question | Guidance | Example |",
        "| --- | --- | --- | --- | --- |",
    ]
    for question in packet["questions"]:
        src_review = "yes" if question["required_for_src_review"] else "no"
        lines.append(
            "| "
            f"`{question['key']}` | "
            f"`{src_review}` | "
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
        "- Does not approve tax mappings or implement official account reports.",
        "- Does not unblock, file, sign, upload, or submit tax/e-invoice records.",
        "- Does not call external services or AI models.",
        "- Does not post journals.",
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
        default="docs/odoo-armenia-tax-einvoice-answer-packet-latest.json",
        help="Output JSON packet path.",
    )
    parser.add_argument(
        "--markdown-out",
        default="docs/odoo-armenia-tax-einvoice-answer-packet-latest.md",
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
