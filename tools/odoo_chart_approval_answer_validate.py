#!/usr/bin/env python3
"""Validate a filled chart approval answer packet without storing answers.

The focused packet asks the accountant/CPA review questions needed before the
Armenian numbered chart can move beyond draft evidence. This validator accepts
either the full generated packet JSON or only its nested ``answer_template``
object. Output is metadata only: hashes, counts, missing keys, unknown keys,
readiness flags, and no-write safety flags.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from odoo_chart_approval_answer_packet import build_packet
from odoo_owner_decision_packet import load_sync_check


CHART_REVIEW_KEYS = {
    "accountant_name",
    "approval_status",
    "approval_date",
    "approved_chart_version",
    "source_references",
    "exceptions_or_required_changes",
    "approval_phrase",
}

SOURCE_REFERENCE_KEYS = {
    "approval_status",
    "approval_date",
    "approved_chart_version",
    "source_references",
    "approval_phrase",
}

CHART_SOURCE_REVIEW_APPROVAL_VALUES = {
    "approved_for_review",
    "approved_for_pilot",
}

CHART_SOURCE_APPLY_APPROVAL_VALUES = {
    "approved_for_pilot",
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


def validate_payload(payload_text: str, expected_packet: dict) -> dict:
    payload_hash = hashlib.sha256(payload_text.encode("utf-8")).hexdigest()
    expected_keys = [question["key"] for question in expected_packet.get("questions", [])]
    expected_key_set = set(expected_keys)
    chart_review_keys = [key for key in expected_keys if key in CHART_REVIEW_KEYS]
    source_reference_keys = [key for key in expected_keys if key in SOURCE_REFERENCE_KEYS]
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
        "chart_review_required_key_count": len(chart_review_keys),
        "chart_review_answered_key_count": 0,
        "chart_review_missing_key_count": len(chart_review_keys),
        "chart_review_missing_keys": chart_review_keys,
        "source_reference_required_key_count": len(source_reference_keys),
        "source_reference_answered_key_count": 0,
        "source_reference_missing_key_count": len(source_reference_keys),
        "source_reference_missing_keys": source_reference_keys,
        "evidence_present": False,
        "owner_notes_present": False,
        "approval_status_present": False,
        "approval_status_allows_source_review": False,
        "approval_status_allows_source_apply": False,
        "approval_phrase_present": False,
        "source_references_present": False,
        "approved_chart_version_present": False,
        "header_error_count": 0,
        "header_errors": [],
        "ready_for_accountant_review": False,
        "ready_for_chart_source_review": False,
        "ready_for_chart_source_apply_review": False,
        "ready_for_production_use": False,
        "validation_status": "invalid_json",
        "answer_body_stored": False,
        "payload_stored": False,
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
    chart_missing = [key for key in chart_review_keys if key not in answered_keys]
    source_missing = [key for key in source_reference_keys if key not in answered_keys]
    evidence_present = _value_present(answer_template.get("evidence"))
    owner_notes_present = _value_present(answer_template.get("owner_notes"))
    approval_status_present = _value_present(answers.get("approval_status"))
    approval_status = _text(answers.get("approval_status"))
    approval_status_allows_source_review = approval_status in CHART_SOURCE_REVIEW_APPROVAL_VALUES
    approval_status_allows_source_apply = approval_status in CHART_SOURCE_APPLY_APPROVAL_VALUES
    approval_phrase_present = _value_present(answers.get("approval_phrase"))
    source_references_present = _value_present(answers.get("source_references"))
    approved_chart_version_present = _value_present(answers.get("approved_chart_version"))
    header_errors = _header_errors(answer_template, expected_packet)

    if header_errors:
        validation_status = "header_mismatch"
    elif missing_keys:
        validation_status = "missing_answers"
    elif not evidence_present:
        validation_status = "missing_evidence"
    else:
        validation_status = "ready_for_review"

    ready_for_accountant_review = validation_status == "ready_for_review"
    ready_for_chart_source_review = (
        ready_for_accountant_review
        and not chart_missing
        and source_references_present
        and approved_chart_version_present
        and approval_status_present
        and approval_status_allows_source_review
    )
    ready_for_chart_source_apply_review = (
        ready_for_chart_source_review
        and not source_missing
        and approval_phrase_present
        and approval_status_allows_source_apply
    )

    return {
        **base,
        "validation_status": validation_status,
        "answered_key_count": len(answered_keys),
        "missing_key_count": len(missing_keys),
        "missing_keys": missing_keys,
        "unknown_key_count": len(unknown_keys),
        "unknown_keys": unknown_keys,
        "chart_review_answered_key_count": len(chart_review_keys) - len(chart_missing),
        "chart_review_missing_key_count": len(chart_missing),
        "chart_review_missing_keys": chart_missing,
        "source_reference_answered_key_count": len(source_reference_keys) - len(source_missing),
        "source_reference_missing_key_count": len(source_missing),
        "source_reference_missing_keys": source_missing,
        "evidence_present": evidence_present,
        "owner_notes_present": owner_notes_present,
        "approval_status_present": approval_status_present,
        "approval_status_allows_source_review": approval_status_allows_source_review,
        "approval_status_allows_source_apply": approval_status_allows_source_apply,
        "approval_phrase_present": approval_phrase_present,
        "source_references_present": source_references_present,
        "approved_chart_version_present": approved_chart_version_present,
        "header_error_count": len(header_errors),
        "header_errors": header_errors,
        "ready_for_accountant_review": ready_for_accountant_review,
        "ready_for_chart_source_review": ready_for_chart_source_review,
        "ready_for_chart_source_apply_review": ready_for_chart_source_apply_review,
        "ready_for_production_use": False,
    }


def render_markdown(result: dict) -> str:
    lines = [
        "# Odoo Armenia Chart Approval Answer Validation",
        "",
        f"Validated: `{result['validated_at']}`",
        f"Validation status: `{result['validation_status']}`",
        f"Decision: `{result['decision_id']}`",
        f"Source kind: `{result['source_kind']}`",
        f"Payload hash: `{result['payload_hash']}`",
        (
            f"Answered keys: `{result['answered_key_count']}` / "
            f"`{result['expected_answer_key_count']}`; chart review keys: "
            f"`{result['chart_review_answered_key_count']}` / "
            f"`{result['chart_review_required_key_count']}`; source-reference keys: "
            f"`{result['source_reference_answered_key_count']}` / "
            f"`{result['source_reference_required_key_count']}`."
        ),
        f"Evidence present: `{str(result['evidence_present']).lower()}`",
        (
            "Approval status allows source review: "
            f"`{str(result['approval_status_allows_source_review']).lower()}`"
        ),
        (
            "Approval status allows source apply: "
            f"`{str(result['approval_status_allows_source_apply']).lower()}`"
        ),
        f"Approval phrase present: `{str(result['approval_phrase_present']).lower()}`",
        f"Ready for accountant review: `{str(result['ready_for_accountant_review']).lower()}`",
        f"Ready for chart source review: `{str(result['ready_for_chart_source_review']).lower()}`",
        (
            "Ready for chart source apply review: "
            f"`{str(result['ready_for_chart_source_apply_review']).lower()}`"
        ),
        f"Ready for production use: `{str(result['ready_for_production_use']).lower()}`",
        "",
    ]
    if result["header_errors"]:
        lines.extend(["## Header Errors", ""])
        lines.extend(f"- `{error}`" for error in result["header_errors"])
        lines.append("")
    if result["chart_review_missing_keys"]:
        lines.extend(["## Missing Chart Review Keys", ""])
        lines.extend(f"- `{key}`" for key in result["chart_review_missing_keys"])
        lines.append("")
    if result["source_reference_missing_keys"]:
        lines.extend(["## Missing Source Reference Keys", ""])
        lines.extend(f"- `{key}`" for key in result["source_reference_missing_keys"])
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
        "- Does not approve or apply chart source rows.",
        "- Does not load charts, create accounts, create taxes, or post journals.",
        "- Does not call external services or AI models.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="Workspace root.")
    parser.add_argument(
        "--payload",
        default="docs/odoo-armenia-chart-approval-answer-packet-latest.json",
        help="Chart approval answer packet JSON to validate.",
    )
    parser.add_argument(
        "--sync-check",
        default="docs/odoo-armenia-sync-check-latest.json",
        help="Path to the current sync-check JSON.",
    )
    parser.add_argument(
        "--json-out",
        default="docs/odoo-armenia-chart-approval-answer-validation-latest.json",
        help="Output JSON validation metadata path.",
    )
    parser.add_argument(
        "--markdown-out",
        default="docs/odoo-armenia-chart-approval-answer-validation-latest.md",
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
