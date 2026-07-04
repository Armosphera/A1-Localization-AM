#!/usr/bin/env python3
"""Generate the blank AI copilot path answer packet for Odoo Armenia.

The packet is a focused handoff for choosing lawful Odoo Enterprise/Odoo
Online AI bridge access versus the open-source Armenian RAG fallback. It
contains blank answer slots, question metadata, live read-only AI provider and
copilot evidence, and no activation/model-call side effects. Filled answer
bodies should remain outside git unless the owner explicitly approves a
private storage policy.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from odoo_owner_decision_packet import build_packet as build_owner_decision_packet
from odoo_owner_decision_packet import load_sync_check


DECISION_ID = "ai_copilot_path"

QUESTION_METADATA = {
    "enterprise_ai_access": {
        "question": "Do we have lawful Odoo Enterprise/Odoo Online AI access for this project?",
        "guidance": "Use yes, no, under_review, or not_applicable, with contract/evidence references only.",
        "example_answer": "under_review",
        "answer_kind": "selection_or_reference",
    },
    "odoo_online_database": {
        "question": "Which Odoo Online/Enterprise database or tenant would provide the AI bridge?",
        "guidance": "Use a private reference or explicitly mark not applicable; do not store credentials here.",
        "example_answer": "private-contract-ref://odoo-online-db",
        "answer_kind": "reference",
    },
    "proxy_contract_status": {
        "question": "What is the Odoo AI proxy/contract status?",
        "guidance": "Use blocked, under_review, approved_for_pilot, or not_applicable.",
        "example_answer": "blocked",
        "answer_kind": "selection",
    },
    "credentials_storage_policy": {
        "question": "Where may AI credentials or proxy tokens be stored, if any?",
        "guidance": "Use none, external_secret_manager, local_env_only, or private_encrypted_vault.",
        "example_answer": "none",
        "answer_kind": "selection",
    },
    "primary_copilot_path": {
        "question": "Which path should be primary: Enterprise bridge, Community RAG fallback, or hybrid review?",
        "guidance": "Use enterprise_bridge, community_rag_fallback, hybrid_review, or blocked.",
        "example_answer": "community_rag_fallback",
        "answer_kind": "selection",
    },
    "fallback_embedding_model": {
        "question": "Which fallback Armenian embedding model should be used if Community RAG is primary?",
        "guidance": "Use the exact Hugging Face model id or private model reference; ATE-2 evidence currently maps to the Armenian embedding fallback candidate.",
        "example_answer": "Metric-AI/armenian-text-embeddings-2-base",
        "answer_kind": "model_reference",
    },
    "fallback_generation_model": {
        "question": "Which fallback Armenian generation model should be used if Community RAG is primary?",
        "guidance": "Use the exact Hugging Face model id or private model reference.",
        "example_answer": "Tweeties/tweety-7b-armenian-v24a",
        "answer_kind": "model_reference",
    },
    "approval_status": {
        "question": "What is the approval status for the AI copilot path decision?",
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
        "decision_board_status_summary": board.get("decision_status_summary", ""),
        "ai_provider_policies": runtime.get("ai_provider_policies", {}),
        "ai_copilot_requests": runtime.get("ai_copilot_requests", {}),
        "ai_copilot_guardrail_proof": runtime.get("ai_copilot_guardrail_proof", {}),
        "ai_rag_pipeline_proof": runtime.get("ai_rag_pipeline_proof", {}),
        "ai_sources": runtime.get("ai_sources", {}),
        "ai_backends": runtime.get("ai_backends", {}),
        "ai_source_approval_packets": runtime.get("ai_source_approval_packets", {}),
    }


def _evidence_summary(evidence: dict) -> str:
    provider = evidence.get("ai_provider_policies") or {}
    request = evidence.get("ai_copilot_requests") or {}
    guardrail = evidence.get("ai_copilot_guardrail_proof") or {}
    rag_proof = evidence.get("ai_rag_pipeline_proof") or {}
    backends = evidence.get("ai_backends") or {}
    sources = evidence.get("ai_sources") or {}
    return (
        f"AI provider policies: {provider.get('total', 0)}; latest={provider.get('latest_state') or 'none'}; "
        f"source/backend policy={provider.get('latest_source_policy_status') or 'none'}/{provider.get('latest_backend_policy_status') or 'none'}; "
        f"ready sources/embedding/generation/enterprise={provider.get('latest_ready_source_count', 0)}/"
        f"{provider.get('latest_ready_embedding_backend_count', 0)}/{provider.get('latest_ready_generation_backend_count', 0)}/"
        f"{provider.get('latest_ready_enterprise_backend_count', 0)}; copilot requests={request.get('total', 0)}; "
        f"latest request={request.get('latest_state') or 'none'}; model/crawl/index attempts="
        f"{request.get('latest_model_calls_attempted')}/{request.get('latest_crawl_attempted')}/{request.get('latest_index_attempted')}; "
        f"guardrail={guardrail.get('latest_state') or 'none'} language={guardrail.get('latest_detected_language') or 'none'}; "
        f"guardrail cleanup={guardrail.get('latest_cleanup_confirmed')}; RAG sample={rag_proof.get('latest_state') or 'none'}; "
        f"fallback embedding={rag_proof.get('latest_embedding_model_id') or 'none'}; "
        f"fallback generation={rag_proof.get('latest_generation_model_id') or 'none'}; "
        f"ready AI sources/backends={sources.get('ready', 0)}/{backends.get('ready', 0)}; "
        "next: choose_enterprise_bridge_or_community_rag_fallback"
    )


def build_packet(sync_check: dict | None = None) -> dict:
    sync_check = sync_check or {}
    owner_packet = build_owner_decision_packet(sync_check)
    decision = _decision(owner_packet)
    answer_keys = list(decision.get("answer_keys") or QUESTION_METADATA)
    enterprise_keys = {
        "enterprise_ai_access",
        "odoo_online_database",
        "proxy_contract_status",
        "credentials_storage_policy",
        "primary_copilot_path",
        "approval_status",
    }
    community_keys = {
        "primary_copilot_path",
        "fallback_embedding_model",
        "fallback_generation_model",
        "credentials_storage_policy",
        "approval_status",
    }
    questions = []
    for sequence, key in enumerate(answer_keys, start=10):
        metadata = QUESTION_METADATA.get(key, {})
        questions.append({
            "sequence": sequence,
            "key": key,
            "question": metadata.get("question") or f"Provide `{key}`.",
            "guidance": metadata.get("guidance") or "Owner/provider-policy answer required.",
            "example_answer": metadata.get("example_answer") or "",
            "answer_kind": metadata.get("answer_kind") or "text",
            "required_for_enterprise_bridge": key in enterprise_keys,
            "required_for_community_rag": key in community_keys,
        })
    live_evidence = _runtime_evidence(sync_check)
    live_evidence["decision_board_summary"] = _evidence_summary(live_evidence)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_sync_check_generated_at": sync_check.get("generated_at", ""),
        "source_owner_decision_packet_generated_at": owner_packet.get("generated_at", ""),
        "overall_status": sync_check.get("evaluation", {}).get("overall", "unknown"),
        "decision_id": decision.get("id", DECISION_ID),
        "title": decision.get("title", "Choose Enterprise AI bridge or Community RAG fallback"),
        "question": decision.get("question", ""),
        "recommended_default": decision.get(
            "recommended_default",
            "community_rag_fallback_until_enterprise_contract_confirmed",
        ),
        "blocking_gates": list(decision.get("blocked_gates") or []),
        "gate_names": list(decision.get("gate_names") or []),
        "required_evidence": decision.get("required_evidence", ""),
        "safe_next_action": decision.get(
            "safe_next_action",
            "Leave model calls blocked until owner/provider policy approval is recorded.",
        ),
        "source_kind": "operator_supplied",
        "answer_key_count": len(answer_keys),
        "filled_answer_count": 0,
        "answer_body_filled": False,
        "questions": questions,
        "live_evidence": live_evidence,
        "answer_template": {
            "decision_id": decision.get("id", DECISION_ID),
            "title": decision.get("title", "Choose Enterprise AI bridge or Community RAG fallback"),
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
            "approves_ai_provider_policy": False,
            "activates_ai_provider": False,
            "stores_credentials": False,
            "calls_odoo_enterprise_ai": False,
            "calls_open_source_models": False,
            "calls_external_services": False,
            "runs_model_calls": False,
            "crawls_sources": False,
            "indexes_sources": False,
            "creates_rag_snippets": False,
            "posts_journals": False,
            "files_submissions": False,
        },
    }


def render_markdown(packet: dict) -> str:
    lines = [
        "# Odoo Armenia AI Copilot Path Answer Packet",
        "",
        f"Generated: `{packet['generated_at']}`",
        f"Source sync check generated: `{packet['source_sync_check_generated_at'] or 'unknown'}`",
        f"Overall status: `{packet['overall_status']}`",
        f"Decision: `{packet['decision_id']}`",
        f"Recommended default: `{packet['recommended_default']}`",
        f"Answer keys: `{packet['answer_key_count']}`; filled answers: `{packet['filled_answer_count']}`.",
        "",
        "Answer these questions in the JSON artifact. This packet prepares the AI copilot "
        "path decision only; it does not approve provider policy, activate Enterprise AI, "
        "store credentials, call Odoo AI, call open-source models, crawl, index, create "
        "RAG snippets, or clear owner gates.",
        "",
        "## Live Evidence",
        "",
        packet.get("live_evidence", {}).get("decision_board_summary") or "No AI provider evidence summary found.",
        "",
        "## Questions",
        "",
        "| Key | Enterprise Bridge | Community RAG | Question | Guidance | Example |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for question in packet["questions"]:
        enterprise = "yes" if question["required_for_enterprise_bridge"] else "no"
        community = "yes" if question["required_for_community_rag"] else "no"
        lines.append(
            "| "
            f"`{question['key']}` | "
            f"`{enterprise}` | "
            f"`{community}` | "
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
        "- Does not approve or activate AI provider policy.",
        "- Does not store credentials.",
        "- Does not call Odoo AI, open-source models, or external services.",
        "- Does not crawl, index, create snippets, post journals, or file submissions.",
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
        default="docs/odoo-armenia-ai-copilot-path-answer-packet-latest.json",
        help="Output JSON packet path.",
    )
    parser.add_argument(
        "--markdown-out",
        default="docs/odoo-armenia-ai-copilot-path-answer-packet-latest.md",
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
