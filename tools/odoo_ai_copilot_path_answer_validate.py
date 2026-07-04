#!/usr/bin/env python3
"""Validate a filled AI copilot path answer packet without storing answers.

The focused packet asks the owner/provider-policy questions needed before the
project can choose a lawful Odoo Enterprise/Odoo Online AI bridge or explicitly
make the open-source Armenian RAG fallback primary. This validator accepts
either the full generated packet JSON or only its nested ``answer_template``
object. Output is metadata only: hashes, counts, missing keys, readiness flags,
and no-write/no-credential/no-model-call safety flags.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from odoo_ai_copilot_path_answer_packet import build_packet
from odoo_owner_decision_packet import load_sync_check


ENTERPRISE_BRIDGE_KEYS = {
    "enterprise_ai_access",
    "odoo_online_database",
    "proxy_contract_status",
    "credentials_storage_policy",
    "primary_copilot_path",
    "approval_status",
}

COMMUNITY_RAG_KEYS = {
    "primary_copilot_path",
    "fallback_embedding_model",
    "fallback_generation_model",
    "credentials_storage_policy",
    "approval_status",
}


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
    errors = []
    checks = {
        "decision_id": expected_packet["decision_id"],
        "title": expected_packet["title"],
        "source_kind": expected_packet["source_kind"],
    }
    for key, expected in checks.items():
        actual = _text(answer_template.get(key))
        if actual != expected:
            errors.append(f"{key}: expected {expected!r}, got {actual!r}")
    expected_gates = sorted(expected_packet.get("blocking_gates") or [])
    actual_gates = sorted(answer_template.get("blocking_gates") or [])
    if actual_gates != expected_gates:
        errors.append(f"blocking_gates: expected {expected_gates!r}, got {actual_gates!r}")
    return errors


def _present_count(answers: dict, keys: set[str]) -> int:
    return sum(1 for key in keys if _value_present(answers.get(key)))


def _normalized(value) -> str:
    return _text(value).lower()


AI_ACTIVATION_APPROVAL_VALUES = {
    "approved_for_pilot",
    "approved_for_activation_review",
}


def validate_payload(payload_text: str, expected_packet: dict) -> dict:
    payload_hash = hashlib.sha256(payload_text.encode("utf-8")).hexdigest()
    expected_keys = [question["key"] for question in expected_packet.get("questions", [])]
    expected_key_set = set(expected_keys)
    enterprise_keys = [key for key in expected_keys if key in ENTERPRISE_BRIDGE_KEYS]
    community_keys = [key for key in expected_keys if key in COMMUNITY_RAG_KEYS]
    base = {
        "validated_at": datetime.now(timezone.utc).isoformat(),
        "payload_hash": payload_hash,
        "payload_path": "",
        "decision_id": expected_packet["decision_id"],
        "title": expected_packet["title"],
        "source_kind": expected_packet["source_kind"],
        "blocking_gates": expected_packet.get("blocking_gates") or [],
        "expected_answer_key_count": len(expected_keys),
        "answered_key_count": 0,
        "missing_key_count": len(expected_keys),
        "missing_keys": expected_keys,
        "unknown_key_count": 0,
        "unknown_keys": [],
        "enterprise_bridge_required_key_count": len(enterprise_keys),
        "enterprise_bridge_answered_key_count": 0,
        "enterprise_bridge_missing_key_count": len(enterprise_keys),
        "enterprise_bridge_missing_keys": enterprise_keys,
        "community_rag_required_key_count": len(community_keys),
        "community_rag_answered_key_count": 0,
        "community_rag_missing_key_count": len(community_keys),
        "community_rag_missing_keys": community_keys,
        "enterprise_decision_present": False,
        "primary_path_present": False,
        "credential_policy_present": False,
        "fallback_model_count": 0,
        "evidence_present": False,
        "owner_notes_present": False,
        "approval_status_present": False,
        "approval_status_allows_activation": False,
        "header_error_count": 0,
        "header_errors": [],
        "ready_for_owner_provider_review": False,
        "ready_for_enterprise_bridge_review": False,
        "ready_for_community_rag_fallback_review": False,
        "ready_for_ai_provider_activation_review": False,
        "ready_for_production_use": False,
        "validation_status": "invalid_json",
        "answer_body_stored": False,
        "payload_stored": False,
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
    unknown_keys = sorted(set(answers) - expected_key_set)
    enterprise_missing = [key for key in enterprise_keys if key not in answered_keys]
    community_missing = [key for key in community_keys if key not in answered_keys]
    evidence_present = _value_present(answer_template.get("evidence"))
    owner_notes_present = _value_present(answer_template.get("owner_notes"))
    enterprise_decision_present = _value_present(answers.get("enterprise_ai_access"))
    primary_path_present = _value_present(answers.get("primary_copilot_path"))
    credential_policy_present = _value_present(answers.get("credentials_storage_policy"))
    approval_status_present = _value_present(answers.get("approval_status"))
    approval_status_allows_activation = _normalized(answers.get("approval_status")) in AI_ACTIVATION_APPROVAL_VALUES
    fallback_model_count = _present_count(answers, {"fallback_embedding_model", "fallback_generation_model"})
    header_errors = _header_errors(answer_template, expected_packet)

    if header_errors:
        validation_status = "header_mismatch"
    elif missing_keys:
        validation_status = "missing_answers"
    elif not evidence_present:
        validation_status = "missing_evidence"
    else:
        validation_status = "ready_for_review"

    ready_for_owner_provider_review = validation_status == "ready_for_review"
    ready_for_enterprise_bridge_review = (
        ready_for_owner_provider_review
        and not enterprise_missing
        and enterprise_decision_present
        and primary_path_present
        and credential_policy_present
        and approval_status_present
    )
    ready_for_community_rag_fallback_review = (
        ready_for_owner_provider_review
        and not community_missing
        and primary_path_present
        and credential_policy_present
        and fallback_model_count == 2
        and approval_status_present
    )
    ready_for_ai_provider_activation_review = (
        ready_for_enterprise_bridge_review or ready_for_community_rag_fallback_review
    ) and approval_status_allows_activation

    return {
        **base,
        "validation_status": validation_status,
        "answered_key_count": len(answered_keys),
        "missing_key_count": len(missing_keys),
        "missing_keys": missing_keys,
        "unknown_key_count": len(unknown_keys),
        "unknown_keys": unknown_keys,
        "enterprise_bridge_answered_key_count": len(enterprise_keys) - len(enterprise_missing),
        "enterprise_bridge_missing_key_count": len(enterprise_missing),
        "enterprise_bridge_missing_keys": enterprise_missing,
        "community_rag_answered_key_count": len(community_keys) - len(community_missing),
        "community_rag_missing_key_count": len(community_missing),
        "community_rag_missing_keys": community_missing,
        "enterprise_decision_present": enterprise_decision_present,
        "primary_path_present": primary_path_present,
        "credential_policy_present": credential_policy_present,
        "fallback_model_count": fallback_model_count,
        "evidence_present": evidence_present,
        "owner_notes_present": owner_notes_present,
        "approval_status_present": approval_status_present,
        "approval_status_allows_activation": approval_status_allows_activation,
        "header_error_count": len(header_errors),
        "header_errors": header_errors,
        "ready_for_owner_provider_review": ready_for_owner_provider_review,
        "ready_for_enterprise_bridge_review": ready_for_enterprise_bridge_review,
        "ready_for_community_rag_fallback_review": ready_for_community_rag_fallback_review,
        "ready_for_ai_provider_activation_review": ready_for_ai_provider_activation_review,
        "ready_for_production_use": False,
    }


def render_markdown(result: dict) -> str:
    lines = [
        "# Odoo Armenia AI Copilot Path Answer Validation",
        "",
        f"Validated: `{result['validated_at']}`",
        f"Validation status: `{result['validation_status']}`",
        f"Decision: `{result['decision_id']}`",
        f"Source kind: `{result['source_kind']}`",
        f"Payload hash: `{result['payload_hash']}`",
        (
            f"Answered keys: `{result['answered_key_count']}` / "
            f"`{result['expected_answer_key_count']}`; enterprise bridge keys: "
            f"`{result['enterprise_bridge_answered_key_count']}` / "
            f"`{result['enterprise_bridge_required_key_count']}`; community RAG keys: "
            f"`{result['community_rag_answered_key_count']}` / "
            f"`{result['community_rag_required_key_count']}`."
        ),
        f"Fallback models present: `{result['fallback_model_count']}` / `2`",
        f"Evidence present: `{str(result['evidence_present']).lower()}`",
        f"Approval status allows activation: `{str(result.get('approval_status_allows_activation')).lower()}`",
        f"Ready for owner/provider review: `{str(result['ready_for_owner_provider_review']).lower()}`",
        f"Ready for Enterprise bridge review: `{str(result['ready_for_enterprise_bridge_review']).lower()}`",
        f"Ready for Community RAG fallback review: `{str(result['ready_for_community_rag_fallback_review']).lower()}`",
        f"Ready for AI provider activation review: `{str(result['ready_for_ai_provider_activation_review']).lower()}`",
        f"Ready for production use: `{str(result['ready_for_production_use']).lower()}`",
        "",
    ]
    if result["header_errors"]:
        lines.extend(["## Header Errors", ""])
        lines.extend(f"- `{error}`" for error in result["header_errors"])
        lines.append("")
    if result["enterprise_bridge_missing_keys"]:
        lines.extend(["## Missing Enterprise Bridge Keys", ""])
        lines.extend(f"- `{key}`" for key in result["enterprise_bridge_missing_keys"])
        lines.append("")
    if result["community_rag_missing_keys"]:
        lines.extend(["## Missing Community RAG Keys", ""])
        lines.extend(f"- `{key}`" for key in result["community_rag_missing_keys"])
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
        "--payload",
        default="docs/odoo-armenia-ai-copilot-path-answer-packet-latest.json",
        help="AI copilot path answer packet JSON to validate.",
    )
    parser.add_argument(
        "--sync-check",
        default="docs/odoo-armenia-sync-check-latest.json",
        help="Path to the current sync-check JSON.",
    )
    parser.add_argument(
        "--json-out",
        default="docs/odoo-armenia-ai-copilot-path-answer-validation-latest.json",
        help="Output JSON validation metadata path.",
    )
    parser.add_argument(
        "--markdown-out",
        default="docs/odoo-armenia-ai-copilot-path-answer-validation-latest.md",
        help="Output Markdown validation summary path.",
    )
    args = parser.parse_args()

    root = Path(args.root).resolve()
    sync_check = load_sync_check(root / args.sync_check)
    expected_packet = build_packet(sync_check)
    payload_path = root / args.payload
    if payload_path.exists():
        payload_text = payload_path.read_text(encoding="utf-8")
    else:
        payload_text = json.dumps(expected_packet, indent=2, sort_keys=True)
    result = validate_payload(payload_text, expected_packet)
    result["payload_path"] = str(payload_path)

    json_out = root / args.json_out
    markdown_out = root / args.markdown_out
    json_out.parent.mkdir(parents=True, exist_ok=True)
    markdown_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown = render_markdown(result)
    markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
