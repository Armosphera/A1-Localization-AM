#!/usr/bin/env python3
"""Validate a filled answer-body storage policy packet without storing answers.

The validator accepts either the full generated packet JSON or only its nested
``answer_template`` object. Output is metadata only: hashes, counts, missing
keys, unknown keys, readiness flags, and no-write safety flags.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from odoo_answer_body_storage_policy_answer_packet import build_packet
from odoo_owner_decision_packet import load_sync_check


STORAGE_POLICY_KEYS = {
    "storage_policy",
    "allowed_storage_location",
    "encryption_required",
    "retention_policy",
    "operator_access_policy",
    "approval_status",
}

PRIVATE_STORAGE_KEYS = {
    "storage_policy",
    "allowed_storage_location",
    "encryption_required",
    "retention_policy",
    "operator_access_policy",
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


def _normalized_answer(answers: dict, key: str) -> str:
    return _text(answers.get(key)).lower()


def validate_payload(payload_text: str, expected_packet: dict) -> dict:
    payload_hash = hashlib.sha256(payload_text.encode("utf-8")).hexdigest()
    expected_keys = [question["key"] for question in expected_packet.get("questions", [])]
    expected_key_set = set(expected_keys)
    storage_policy_keys = [key for key in expected_keys if key in STORAGE_POLICY_KEYS]
    private_storage_keys = [key for key in expected_keys if key in PRIVATE_STORAGE_KEYS]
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
        "storage_policy_required_key_count": len(storage_policy_keys),
        "storage_policy_answered_key_count": 0,
        "storage_policy_missing_key_count": len(storage_policy_keys),
        "storage_policy_missing_keys": storage_policy_keys,
        "private_storage_required_key_count": len(private_storage_keys),
        "private_storage_answered_key_count": 0,
        "private_storage_missing_key_count": len(private_storage_keys),
        "private_storage_missing_keys": private_storage_keys,
        "evidence_present": False,
        "owner_notes_present": False,
        "storage_policy_present": False,
        "allowed_storage_location_present": False,
        "encryption_required_present": False,
        "retention_policy_present": False,
        "operator_access_policy_present": False,
        "approval_status_present": False,
        "storage_policy_value": "",
        "approval_status_value": "",
        "private_storage_policy_approved": False,
        "policy_answer_count": 0,
        "header_error_count": 0,
        "header_errors": [],
        "ready_for_storage_policy_review": False,
        "ready_for_private_storage_review": False,
        "ready_for_operator_evidence_review": False,
        "ready_for_production_use": False,
        "validation_status": "invalid_json",
        "answer_body_stored": False,
        "payload_stored": False,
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
    storage_missing = [key for key in storage_policy_keys if key not in answered_keys]
    private_storage_missing = [key for key in private_storage_keys if key not in answered_keys]
    evidence_present = _value_present(answer_template.get("evidence"))
    owner_notes_present = _value_present(answer_template.get("owner_notes"))
    storage_policy_present = _value_present(answers.get("storage_policy"))
    allowed_storage_location_present = _value_present(answers.get("allowed_storage_location"))
    encryption_required_present = _value_present(answers.get("encryption_required"))
    retention_policy_present = _value_present(answers.get("retention_policy"))
    operator_access_policy_present = _value_present(answers.get("operator_access_policy"))
    approval_status_present = _value_present(answers.get("approval_status"))
    storage_policy_value = _normalized_answer(answers, "storage_policy")
    approval_status_value = _normalized_answer(answers, "approval_status")
    private_storage_policy_approved = (
        storage_policy_value == "encrypted_odoo_storage"
        and approval_status_value == "approved_for_private_storage_review"
    )
    policy_answer_count = _present_count(answers, STORAGE_POLICY_KEYS)
    header_errors = _header_errors(answer_template, expected_packet)

    if header_errors:
        validation_status = "header_mismatch"
    elif missing_keys:
        validation_status = "missing_answers"
    elif not evidence_present:
        validation_status = "missing_evidence"
    else:
        validation_status = "ready_for_review"

    ready_for_storage_policy_review = (
        validation_status == "ready_for_review"
        and not storage_missing
        and storage_policy_present
        and approval_status_present
    )
    ready_for_private_storage_review = (
        ready_for_storage_policy_review
        and private_storage_policy_approved
        and not private_storage_missing
        and allowed_storage_location_present
        and encryption_required_present
        and retention_policy_present
        and operator_access_policy_present
    )
    ready_for_operator_evidence_review = (
        ready_for_storage_policy_review
        and evidence_present
        and approval_status_present
    )

    return {
        **base,
        "validation_status": validation_status,
        "answered_key_count": len(answered_keys),
        "missing_key_count": len(missing_keys),
        "missing_keys": missing_keys,
        "unknown_key_count": len(unknown_keys),
        "unknown_keys": unknown_keys,
        "storage_policy_answered_key_count": len(storage_policy_keys) - len(storage_missing),
        "storage_policy_missing_key_count": len(storage_missing),
        "storage_policy_missing_keys": storage_missing,
        "private_storage_answered_key_count": len(private_storage_keys) - len(private_storage_missing),
        "private_storage_missing_key_count": len(private_storage_missing),
        "private_storage_missing_keys": private_storage_missing,
        "evidence_present": evidence_present,
        "owner_notes_present": owner_notes_present,
        "storage_policy_present": storage_policy_present,
        "allowed_storage_location_present": allowed_storage_location_present,
        "encryption_required_present": encryption_required_present,
        "retention_policy_present": retention_policy_present,
        "operator_access_policy_present": operator_access_policy_present,
        "approval_status_present": approval_status_present,
        "storage_policy_value": storage_policy_value,
        "approval_status_value": approval_status_value,
        "private_storage_policy_approved": private_storage_policy_approved,
        "policy_answer_count": policy_answer_count,
        "header_error_count": len(header_errors),
        "header_errors": header_errors,
        "ready_for_storage_policy_review": ready_for_storage_policy_review,
        "ready_for_private_storage_review": ready_for_private_storage_review,
        "ready_for_operator_evidence_review": ready_for_operator_evidence_review,
        "ready_for_production_use": False,
    }


def render_markdown(result: dict) -> str:
    lines = [
        "# Odoo Armenia Answer-Body Storage Policy Answer Validation",
        "",
        f"Validated: `{result['validated_at']}`",
        f"Validation status: `{result['validation_status']}`",
        f"Decision: `{result['decision_id']}`",
        f"Source kind: `{result['source_kind']}`",
        f"Payload hash: `{result['payload_hash']}`",
        (
            f"Answered keys: `{result['answered_key_count']}` / "
            f"`{result['expected_answer_key_count']}`; storage policy keys: "
            f"`{result['storage_policy_answered_key_count']}` / "
            f"`{result['storage_policy_required_key_count']}`; private storage keys: "
            f"`{result['private_storage_answered_key_count']}` / "
            f"`{result['private_storage_required_key_count']}`."
        ),
        f"Evidence present: `{str(result['evidence_present']).lower()}`",
        f"Storage policy present: `{str(result['storage_policy_present']).lower()}`",
        f"Allowed storage location present: `{str(result['allowed_storage_location_present']).lower()}`",
        f"Approval status present: `{str(result['approval_status_present']).lower()}`",
        f"Private storage policy approved: `{str(result.get('private_storage_policy_approved')).lower()}`",
        f"Ready for storage policy review: `{str(result['ready_for_storage_policy_review']).lower()}`",
        f"Ready for private storage review: `{str(result['ready_for_private_storage_review']).lower()}`",
        f"Ready for operator evidence review: `{str(result['ready_for_operator_evidence_review']).lower()}`",
        f"Ready for production use: `{str(result['ready_for_production_use']).lower()}`",
        "",
    ]
    if result["header_errors"]:
        lines.extend(["## Header Errors", ""])
        lines.extend(f"- `{error}`" for error in result["header_errors"])
        lines.append("")
    if result["storage_policy_missing_keys"]:
        lines.extend(["## Missing Storage Policy Keys", ""])
        lines.extend(f"- `{key}`" for key in result["storage_policy_missing_keys"])
        lines.append("")
    if result["private_storage_missing_keys"]:
        lines.extend(["## Missing Private Storage Keys", ""])
        lines.extend(f"- `{key}`" for key in result["private_storage_missing_keys"])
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
        "--payload",
        default="docs/odoo-armenia-answer-body-storage-policy-answer-packet-latest.json",
        help="Answer-body storage policy answer packet JSON to validate.",
    )
    parser.add_argument(
        "--sync-check",
        default="docs/odoo-armenia-sync-check-latest.json",
        help="Path to the current sync-check JSON.",
    )
    parser.add_argument(
        "--json-out",
        default="docs/odoo-armenia-answer-body-storage-policy-answer-validation-latest.json",
        help="Output JSON validation metadata path.",
    )
    parser.add_argument(
        "--markdown-out",
        default="docs/odoo-armenia-answer-body-storage-policy-answer-validation-latest.md",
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
