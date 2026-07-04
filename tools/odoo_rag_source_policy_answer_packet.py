#!/usr/bin/env python3
"""Generate the blank RAG source-policy answer packet for Odoo Armenia.

The packet is a focused handoff for the owner/legal source-policy decision
that blocks real Armenian accounting/tax RAG ingestion. It contains blank
answer slots, question metadata, live read-only RAG evidence counters, and no
approval, crawl, indexing, source-write, or model-call side effects. Filled
answer bodies should remain outside git unless the owner explicitly approves a
private storage policy.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from odoo_owner_decision_packet import build_packet as build_owner_decision_packet
from odoo_owner_decision_packet import load_sync_check


DECISION_ID = "rag_source_policy"

QUESTION_METADATA = {
    "reviewer_name": {
        "question": "Who is the owner/legal reviewer for Armenian RAG source policy?",
        "guidance": "Capture role/name metadata only; avoid personal contact details in this packet.",
        "example_answer": "legal reviewer / project owner",
        "answer_kind": "text",
    },
    "arlis_am_approval": {
        "question": "May arlis.am content be used for Armenian accounting/tax RAG?",
        "guidance": "Reference the approved use, robots, copyright, storage, crawl, and index posture.",
        "example_answer": "blocked pending legal review",
        "answer_kind": "source_policy",
    },
    "petekamutner_am_approval": {
        "question": "May petekamutner.am content be used for Armenian accounting/tax RAG?",
        "guidance": "Reference the approved use, robots, copyright, storage, crawl, and index posture.",
        "example_answer": "blocked pending legal review",
        "answer_kind": "source_policy",
    },
    "datalex_am_approval": {
        "question": "May datalex.am content be used for Armenian accounting/tax RAG?",
        "guidance": "Reference the approved use, robots, copyright, storage, crawl, and index posture.",
        "example_answer": "blocked pending legal review",
        "answer_kind": "source_policy",
    },
    "accountant_am_approval": {
        "question": "May accountant.am content be used for Armenian accounting/tax RAG?",
        "guidance": "Reference the approved use, robots, copyright, storage, crawl, and index posture.",
        "example_answer": "blocked pending legal review",
        "answer_kind": "source_policy",
    },
    "robots_policy_status": {
        "question": "What is the robots/terms review status for the four RAG sources?",
        "guidance": "Use blocked, allowed, not_required, or source_specific with evidence references.",
        "example_answer": "blocked",
        "answer_kind": "selection_or_reference",
    },
    "storage_policy_status": {
        "question": "What content storage policy is approved for RAG source material?",
        "guidance": "Use metadata_only, snippets, embeddings_only, or private_retained_source with retention metadata.",
        "example_answer": "metadata_only",
        "answer_kind": "selection_or_reference",
    },
    "crawl_policy_status": {
        "question": "What crawl policy is approved for the four RAG sources?",
        "guidance": "Use disabled, manual_upload_only, scheduled_crawl, or source_specific with limits.",
        "example_answer": "disabled",
        "answer_kind": "selection_or_reference",
    },
    "index_policy_status": {
        "question": "What index/vector-storage policy is approved for RAG source material?",
        "guidance": "Use blocked, snippets_only, embeddings_only, approved, or source_specific.",
        "example_answer": "blocked",
        "answer_kind": "selection_or_reference",
    },
    "exceptions_or_required_changes": {
        "question": "What exceptions or required source-policy changes did the reviewer identify?",
        "guidance": "Use none, or provide private issue references and required correction metadata.",
        "example_answer": "none",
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
        "decision_board_summary": board.get("rag_policy_evidence_summary", ""),
        "ai_source_approval_packets": runtime.get("ai_source_approval_packets", {}),
        "ai_rag_ingestion_checklist": runtime.get("ai_rag_ingestion_checklist", {}),
        "ai_rag_pipeline_proof": runtime.get("ai_rag_pipeline_proof", {}),
        "ai_provider_policies": runtime.get("ai_provider_policies", {}),
        "ai_sources": runtime.get("ai_sources", {}),
        "ai_backends": runtime.get("ai_backends", {}),
        "ai_copilot_requests": runtime.get("ai_copilot_requests", {}),
    }


def build_packet(sync_check: dict | None = None) -> dict:
    sync_check = sync_check or {}
    owner_packet = build_owner_decision_packet(sync_check)
    decision = _decision(owner_packet)
    answer_keys = list(decision.get("answer_keys") or QUESTION_METADATA)
    source_keys = {
        "arlis_am_approval",
        "petekamutner_am_approval",
        "datalex_am_approval",
        "accountant_am_approval",
    }
    policy_keys = {
        "robots_policy_status",
        "storage_policy_status",
        "crawl_policy_status",
        "index_policy_status",
    }
    questions = []
    for sequence, key in enumerate(answer_keys, start=10):
        metadata = QUESTION_METADATA.get(key, {})
        questions.append({
            "sequence": sequence,
            "key": key,
            "question": metadata.get("question") or f"Provide `{key}`.",
            "guidance": metadata.get("guidance") or "Owner/legal source-policy answer required.",
            "example_answer": metadata.get("example_answer") or "",
            "answer_kind": metadata.get("answer_kind") or "text",
            "required_for_source_policy": key in source_keys or key == "reviewer_name",
            "required_for_rag_policy": key in source_keys or key in policy_keys,
        })
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_sync_check_generated_at": sync_check.get("generated_at", ""),
        "source_owner_decision_packet_generated_at": owner_packet.get("generated_at", ""),
        "overall_status": sync_check.get("evaluation", {}).get("overall", "unknown"),
        "decision_id": decision.get("id", DECISION_ID),
        "title": decision.get("title", "Approve legal/tax source policy for RAG"),
        "question": decision.get("question", ""),
        "recommended_default": decision.get(
            "recommended_default",
            "no_crawl_no_index_until_owner_legal_approval",
        ),
        "blocking_gates": list(decision.get("blocked_gates") or []),
        "gate_names": list(decision.get("gate_names") or []),
        "required_evidence": decision.get("required_evidence", ""),
        "safe_next_action": decision.get(
            "safe_next_action",
            "Use only synthetic/sample proof packets until source policy is approved.",
        ),
        "source_kind": "operator_supplied",
        "answer_key_count": len(answer_keys),
        "filled_answer_count": 0,
        "answer_body_filled": False,
        "questions": questions,
        "live_evidence": _runtime_evidence(sync_check),
        "answer_template": {
            "decision_id": decision.get("id", DECISION_ID),
            "title": decision.get("title", "Approve legal/tax source policy for RAG"),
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
            "approves_sources": False,
            "applies_source_policy": False,
            "updates_ai_sources": False,
            "creates_rag_snippets": False,
            "stores_source_content": False,
            "crawls_sources": False,
            "indexes_sources": False,
            "stores_credentials": False,
            "calls_external_services": False,
            "runs_model_calls": False,
            "posts_journals": False,
            "files_submissions": False,
        },
    }


def render_markdown(packet: dict) -> str:
    lines = [
        "# Odoo Armenia RAG Source Policy Answer Packet",
        "",
        f"Generated: `{packet['generated_at']}`",
        f"Source sync check generated: `{packet['source_sync_check_generated_at'] or 'unknown'}`",
        f"Overall status: `{packet['overall_status']}`",
        f"Decision: `{packet['decision_id']}`",
        f"Recommended default: `{packet['recommended_default']}`",
        f"Answer keys: `{packet['answer_key_count']}`; filled answers: `{packet['filled_answer_count']}`.",
        "",
        "Answer these questions in the JSON artifact. This packet prepares owner/legal "
        "source-policy review for accountant.am, arlis.am, datalex.am, and petekamutner.am "
        "only; it does not approve sources, crawl, index, store source content, create "
        "RAG snippets, call models, or clear owner gates.",
        "",
        "## Live Evidence",
        "",
        packet.get("live_evidence", {}).get("decision_board_summary") or "No decision-board evidence summary found.",
        "",
        "## Questions",
        "",
        "| Key | Source Policy | RAG Policy | Question | Guidance | Example |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for question in packet["questions"]:
        source_policy = "yes" if question["required_for_source_policy"] else "no"
        rag_policy = "yes" if question["required_for_rag_policy"] else "no"
        lines.append(
            "| "
            f"`{question['key']}` | "
            f"`{source_policy}` | "
            f"`{rag_policy}` | "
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
        "- Does not approve sources or apply source-policy changes.",
        "- Does not crawl, index, store source content, create snippets, or store credentials.",
        "- Does not call external services or AI models.",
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
        default="docs/odoo-armenia-rag-source-policy-answer-packet-latest.json",
        help="Output JSON packet path.",
    )
    parser.add_argument(
        "--markdown-out",
        default="docs/odoo-armenia-rag-source-policy-answer-packet-latest.md",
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
