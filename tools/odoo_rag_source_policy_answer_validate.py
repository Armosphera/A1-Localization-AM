#!/usr/bin/env python3
"""Validate a filled RAG source-policy answer packet without storing answers.

The focused packet asks the owner/legal review questions needed before real
Armenian accounting/tax RAG ingestion can be considered. This validator accepts
either the full generated packet JSON or only its nested ``answer_template``
object. Output is metadata only: hashes, counts, missing keys, unknown keys,
readiness flags, and no-write/no-crawl/no-model safety flags.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from odoo_owner_decision_packet import load_sync_check
from odoo_rag_source_policy_answer_packet import build_packet


SOURCE_APPROVAL_KEYS = {
    "reviewer_name",
    "arlis_am_approval",
    "petekamutner_am_approval",
    "datalex_am_approval",
    "accountant_am_approval",
}

RAG_POLICY_KEYS = {
    "arlis_am_approval",
    "petekamutner_am_approval",
    "datalex_am_approval",
    "accountant_am_approval",
    "robots_policy_status",
    "storage_policy_status",
    "crawl_policy_status",
    "index_policy_status",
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


def _policy_allows(value, allowed: set[str]) -> bool:
    normalized = _normalized(value)
    if not normalized:
        return False
    if normalized.startswith(("blocked", "pending", "disabled")):
        return False
    return normalized in allowed


def _source_approval_allows_use(value) -> bool:
    normalized = _normalized(value)
    if not normalized:
        return False
    return not normalized.startswith(("blocked", "pending", "metadata_only"))


ROBOTS_ALLOWED_VALUES = {"allowed", "not_required", "source_specific"}
STORAGE_ALLOWED_VALUES = {"snippets", "embeddings_only", "private_retained_source", "approved", "source_specific"}
CRAWL_ALLOWED_VALUES = {"manual_upload_only", "scheduled_crawl", "source_specific"}
INDEX_ALLOWED_VALUES = {"snippets_only", "embeddings_only", "approved", "source_specific"}


def validate_payload(payload_text: str, expected_packet: dict) -> dict:
    payload_hash = hashlib.sha256(payload_text.encode("utf-8")).hexdigest()
    expected_keys = [question["key"] for question in expected_packet.get("questions", [])]
    expected_key_set = set(expected_keys)
    source_approval_keys = [key for key in expected_keys if key in SOURCE_APPROVAL_KEYS]
    rag_policy_keys = [key for key in expected_keys if key in RAG_POLICY_KEYS]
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
        "source_approval_required_key_count": len(source_approval_keys),
        "source_approval_answered_key_count": 0,
        "source_approval_missing_key_count": len(source_approval_keys),
        "source_approval_missing_keys": source_approval_keys,
        "rag_policy_required_key_count": len(rag_policy_keys),
        "rag_policy_answered_key_count": 0,
        "rag_policy_missing_key_count": len(rag_policy_keys),
        "rag_policy_missing_keys": rag_policy_keys,
        "named_source_approval_count": 0,
        "policy_status_count": 0,
        "evidence_present": False,
        "owner_notes_present": False,
        "reviewer_present": False,
        "robots_policy_present": False,
        "storage_policy_present": False,
        "crawl_policy_present": False,
        "index_policy_present": False,
        "named_source_use_allowed_count": 0,
        "robots_policy_allows_use": False,
        "storage_policy_allows_use": False,
        "crawl_policy_allows_use": False,
        "index_policy_allows_use": False,
        "header_error_count": 0,
        "header_errors": [],
        "ready_for_owner_legal_review": False,
        "ready_for_source_policy_review": False,
        "ready_for_rag_activation_review": False,
        "ready_for_production_use": False,
        "validation_status": "invalid_json",
        "answer_body_stored": False,
        "payload_stored": False,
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
    source_missing = [key for key in source_approval_keys if key not in answered_keys]
    rag_missing = [key for key in rag_policy_keys if key not in answered_keys]
    evidence_present = _value_present(answer_template.get("evidence"))
    owner_notes_present = _value_present(answer_template.get("owner_notes"))
    reviewer_present = _value_present(answers.get("reviewer_name"))
    robots_policy_present = _value_present(answers.get("robots_policy_status"))
    storage_policy_present = _value_present(answers.get("storage_policy_status"))
    crawl_policy_present = _value_present(answers.get("crawl_policy_status"))
    index_policy_present = _value_present(answers.get("index_policy_status"))
    named_source_keys = {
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
    named_source_approval_count = _present_count(answers, named_source_keys)
    policy_status_count = _present_count(answers, policy_keys)
    named_source_use_allowed_count = sum(
        1 for key in named_source_keys if _source_approval_allows_use(answers.get(key))
    )
    robots_policy_allows_use = _policy_allows(answers.get("robots_policy_status"), ROBOTS_ALLOWED_VALUES)
    storage_policy_allows_use = _policy_allows(answers.get("storage_policy_status"), STORAGE_ALLOWED_VALUES)
    crawl_policy_allows_use = _policy_allows(answers.get("crawl_policy_status"), CRAWL_ALLOWED_VALUES)
    index_policy_allows_use = _policy_allows(answers.get("index_policy_status"), INDEX_ALLOWED_VALUES)
    header_errors = _header_errors(answer_template, expected_packet)

    if header_errors:
        validation_status = "header_mismatch"
    elif missing_keys:
        validation_status = "missing_answers"
    elif not evidence_present:
        validation_status = "missing_evidence"
    else:
        validation_status = "ready_for_review"

    ready_for_owner_legal_review = validation_status == "ready_for_review"
    ready_for_source_policy_review = (
        ready_for_owner_legal_review
        and not source_missing
        and reviewer_present
        and named_source_approval_count == len(named_source_keys)
    )
    ready_for_rag_activation_review = (
        ready_for_source_policy_review
        and not rag_missing
        and robots_policy_present
        and storage_policy_present
        and crawl_policy_present
        and index_policy_present
        and policy_status_count == len(policy_keys)
        and named_source_use_allowed_count == len(named_source_keys)
        and robots_policy_allows_use
        and storage_policy_allows_use
        and crawl_policy_allows_use
        and index_policy_allows_use
    )

    return {
        **base,
        "validation_status": validation_status,
        "answered_key_count": len(answered_keys),
        "missing_key_count": len(missing_keys),
        "missing_keys": missing_keys,
        "unknown_key_count": len(unknown_keys),
        "unknown_keys": unknown_keys,
        "source_approval_answered_key_count": len(source_approval_keys) - len(source_missing),
        "source_approval_missing_key_count": len(source_missing),
        "source_approval_missing_keys": source_missing,
        "rag_policy_answered_key_count": len(rag_policy_keys) - len(rag_missing),
        "rag_policy_missing_key_count": len(rag_missing),
        "rag_policy_missing_keys": rag_missing,
        "named_source_approval_count": named_source_approval_count,
        "policy_status_count": policy_status_count,
        "evidence_present": evidence_present,
        "owner_notes_present": owner_notes_present,
        "reviewer_present": reviewer_present,
        "robots_policy_present": robots_policy_present,
        "storage_policy_present": storage_policy_present,
        "crawl_policy_present": crawl_policy_present,
        "index_policy_present": index_policy_present,
        "named_source_use_allowed_count": named_source_use_allowed_count,
        "robots_policy_allows_use": robots_policy_allows_use,
        "storage_policy_allows_use": storage_policy_allows_use,
        "crawl_policy_allows_use": crawl_policy_allows_use,
        "index_policy_allows_use": index_policy_allows_use,
        "header_error_count": len(header_errors),
        "header_errors": header_errors,
        "ready_for_owner_legal_review": ready_for_owner_legal_review,
        "ready_for_source_policy_review": ready_for_source_policy_review,
        "ready_for_rag_activation_review": ready_for_rag_activation_review,
        "ready_for_production_use": False,
    }


def render_markdown(result: dict) -> str:
    lines = [
        "# Odoo Armenia RAG Source Policy Answer Validation",
        "",
        f"Validated: `{result['validated_at']}`",
        f"Validation status: `{result['validation_status']}`",
        f"Decision: `{result['decision_id']}`",
        f"Source kind: `{result['source_kind']}`",
        f"Payload hash: `{result['payload_hash']}`",
        (
            f"Answered keys: `{result['answered_key_count']}` / "
            f"`{result['expected_answer_key_count']}`; source-approval keys: "
            f"`{result['source_approval_answered_key_count']}` / "
            f"`{result['source_approval_required_key_count']}`; RAG policy keys: "
            f"`{result['rag_policy_answered_key_count']}` / "
            f"`{result['rag_policy_required_key_count']}`."
        ),
        f"Named source approvals present: `{result['named_source_approval_count']}` / `4`",
        f"Policy statuses present: `{result['policy_status_count']}` / `4`",
        f"Named sources allowed for use: `{result.get('named_source_use_allowed_count', 0)}` / `4`",
        f"Robots/storage/crawl/index allow use: `{str(result.get('robots_policy_allows_use')).lower()}` / `{str(result.get('storage_policy_allows_use')).lower()}` / `{str(result.get('crawl_policy_allows_use')).lower()}` / `{str(result.get('index_policy_allows_use')).lower()}`",
        f"Evidence present: `{str(result['evidence_present']).lower()}`",
        f"Ready for owner/legal review: `{str(result['ready_for_owner_legal_review']).lower()}`",
        f"Ready for source policy review: `{str(result['ready_for_source_policy_review']).lower()}`",
        f"Ready for RAG activation review: `{str(result['ready_for_rag_activation_review']).lower()}`",
        f"Ready for production use: `{str(result['ready_for_production_use']).lower()}`",
        "",
    ]
    if result["header_errors"]:
        lines.extend(["## Header Errors", ""])
        lines.extend(f"- `{error}`" for error in result["header_errors"])
        lines.append("")
    if result["source_approval_missing_keys"]:
        lines.extend(["## Missing Source Approval Keys", ""])
        lines.extend(f"- `{key}`" for key in result["source_approval_missing_keys"])
        lines.append("")
    if result["rag_policy_missing_keys"]:
        lines.extend(["## Missing RAG Policy Keys", ""])
        lines.extend(f"- `{key}`" for key in result["rag_policy_missing_keys"])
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
        "--payload",
        default="docs/odoo-armenia-rag-source-policy-answer-packet-latest.json",
        help="RAG source-policy answer packet JSON to validate.",
    )
    parser.add_argument(
        "--sync-check",
        default="docs/odoo-armenia-sync-check-latest.json",
        help="Path to the current sync-check JSON.",
    )
    parser.add_argument(
        "--json-out",
        default="docs/odoo-armenia-rag-source-policy-answer-validation-latest.json",
        help="Output JSON validation metadata path.",
    )
    parser.add_argument(
        "--markdown-out",
        default="docs/odoo-armenia-rag-source-policy-answer-validation-latest.md",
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
