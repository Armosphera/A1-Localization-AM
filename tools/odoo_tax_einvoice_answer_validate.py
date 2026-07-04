#!/usr/bin/env python3
"""Validate a filled tax/e-invoice answer packet without storing answers.

The focused packet asks the CPA/legal/SRC review questions needed before tax
mapping approval or e-invoice submission scope can be considered. This
validator accepts either the full generated packet JSON or only its nested
``answer_template`` object. Output is metadata only: hashes, counts, missing
keys, unknown keys, readiness flags, and no-write safety flags.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from odoo_owner_decision_packet import load_sync_check
from odoo_tax_einvoice_answer_packet import build_packet


TAX_MAPPING_KEYS = {
    "reviewer_name",
    "vat_rate_confirmed",
    "profit_tax_rate_confirmed",
    "employee_withholding_rate_confirmed",
    "src_reference_urls",
    "approved_mapping_rows",
    "approval_status",
}

SRC_REVIEW_KEYS = {
    "reviewer_name",
    "src_reference_urls",
    "src_schema_version",
    "provider_contract_status",
    "approval_status",
}

TAX_MAPPING_APPROVAL_VALUES = {
    "approved_for_pilot",
}

SRC_EINVOICE_REVIEW_APPROVAL_VALUES = {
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


def _present_count(answers: dict, keys: set[str]) -> int:
    return sum(1 for key in keys if _value_present(answers.get(key)))


def validate_payload(payload_text: str, expected_packet: dict) -> dict:
    payload_hash = hashlib.sha256(payload_text.encode("utf-8")).hexdigest()
    expected_keys = [question["key"] for question in expected_packet.get("questions", [])]
    expected_key_set = set(expected_keys)
    tax_mapping_keys = [key for key in expected_keys if key in TAX_MAPPING_KEYS]
    src_review_keys = [key for key in expected_keys if key in SRC_REVIEW_KEYS]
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
        "tax_mapping_required_key_count": len(tax_mapping_keys),
        "tax_mapping_answered_key_count": 0,
        "tax_mapping_missing_key_count": len(tax_mapping_keys),
        "tax_mapping_missing_keys": tax_mapping_keys,
        "src_review_required_key_count": len(src_review_keys),
        "src_review_answered_key_count": 0,
        "src_review_missing_key_count": len(src_review_keys),
        "src_review_missing_keys": src_review_keys,
        "evidence_present": False,
        "owner_notes_present": False,
        "approval_status_present": False,
        "approval_status_allows_tax_mapping_approval": False,
        "approval_status_allows_src_einvoice_review": False,
        "src_references_present": False,
        "approved_mapping_rows_present": False,
        "rate_confirmation_count": 0,
        "header_error_count": 0,
        "header_errors": [],
        "ready_for_cpa_src_review": False,
        "ready_for_tax_mapping_approval_review": False,
        "ready_for_src_einvoice_review": False,
        "ready_for_production_use": False,
        "validation_status": "invalid_json",
        "answer_body_stored": False,
        "payload_stored": False,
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
    tax_missing = [key for key in tax_mapping_keys if key not in answered_keys]
    src_missing = [key for key in src_review_keys if key not in answered_keys]
    evidence_present = _value_present(answer_template.get("evidence"))
    owner_notes_present = _value_present(answer_template.get("owner_notes"))
    approval_status_present = _value_present(answers.get("approval_status"))
    approval_status = _text(answers.get("approval_status"))
    approval_status_allows_tax_mapping_approval = approval_status in TAX_MAPPING_APPROVAL_VALUES
    approval_status_allows_src_einvoice_review = approval_status in SRC_EINVOICE_REVIEW_APPROVAL_VALUES
    src_references_present = _value_present(answers.get("src_reference_urls"))
    approved_mapping_rows_present = _value_present(answers.get("approved_mapping_rows"))
    rate_keys = {
        "vat_rate_confirmed",
        "profit_tax_rate_confirmed",
        "employee_withholding_rate_confirmed",
    }
    rate_confirmation_count = _present_count(answers, rate_keys)
    header_errors = _header_errors(answer_template, expected_packet)

    if header_errors:
        validation_status = "header_mismatch"
    elif missing_keys:
        validation_status = "missing_answers"
    elif not evidence_present:
        validation_status = "missing_evidence"
    else:
        validation_status = "ready_for_review"

    ready_for_cpa_src_review = validation_status == "ready_for_review"
    ready_for_tax_mapping_approval_review = (
        ready_for_cpa_src_review
        and not tax_missing
        and approved_mapping_rows_present
        and rate_confirmation_count == len(rate_keys)
        and approval_status_present
        and approval_status_allows_tax_mapping_approval
    )
    ready_for_src_einvoice_review = (
        ready_for_cpa_src_review
        and not src_missing
        and src_references_present
        and approval_status_present
        and approval_status_allows_src_einvoice_review
    )

    return {
        **base,
        "validation_status": validation_status,
        "answered_key_count": len(answered_keys),
        "missing_key_count": len(missing_keys),
        "missing_keys": missing_keys,
        "unknown_key_count": len(unknown_keys),
        "unknown_keys": unknown_keys,
        "tax_mapping_answered_key_count": len(tax_mapping_keys) - len(tax_missing),
        "tax_mapping_missing_key_count": len(tax_missing),
        "tax_mapping_missing_keys": tax_missing,
        "src_review_answered_key_count": len(src_review_keys) - len(src_missing),
        "src_review_missing_key_count": len(src_missing),
        "src_review_missing_keys": src_missing,
        "evidence_present": evidence_present,
        "owner_notes_present": owner_notes_present,
        "approval_status_present": approval_status_present,
        "approval_status_allows_tax_mapping_approval": approval_status_allows_tax_mapping_approval,
        "approval_status_allows_src_einvoice_review": approval_status_allows_src_einvoice_review,
        "src_references_present": src_references_present,
        "approved_mapping_rows_present": approved_mapping_rows_present,
        "rate_confirmation_count": rate_confirmation_count,
        "header_error_count": len(header_errors),
        "header_errors": header_errors,
        "ready_for_cpa_src_review": ready_for_cpa_src_review,
        "ready_for_tax_mapping_approval_review": ready_for_tax_mapping_approval_review,
        "ready_for_src_einvoice_review": ready_for_src_einvoice_review,
        "ready_for_production_use": False,
    }


def render_markdown(result: dict) -> str:
    lines = [
        "# Odoo Armenia Tax/E-Invoice Answer Validation",
        "",
        f"Validated: `{result['validated_at']}`",
        f"Validation status: `{result['validation_status']}`",
        f"Decision: `{result['decision_id']}`",
        f"Source kind: `{result['source_kind']}`",
        f"Payload hash: `{result['payload_hash']}`",
        (
            f"Answered keys: `{result['answered_key_count']}` / "
            f"`{result['expected_answer_key_count']}`; tax mapping keys: "
            f"`{result['tax_mapping_answered_key_count']}` / "
            f"`{result['tax_mapping_required_key_count']}`; SRC keys: "
            f"`{result['src_review_answered_key_count']}` / "
            f"`{result['src_review_required_key_count']}`."
        ),
        f"Evidence present: `{str(result['evidence_present']).lower()}`",
        f"Approval status present: `{str(result['approval_status_present']).lower()}`",
        (
            "Approval status allows tax mapping approval: "
            f"`{str(result['approval_status_allows_tax_mapping_approval']).lower()}`"
        ),
        (
            "Approval status allows SRC e-invoice review: "
            f"`{str(result['approval_status_allows_src_einvoice_review']).lower()}`"
        ),
        f"Ready for CPA/SRC review: `{str(result['ready_for_cpa_src_review']).lower()}`",
        (
            "Ready for tax mapping approval review: "
            f"`{str(result['ready_for_tax_mapping_approval_review']).lower()}`"
        ),
        (
            "Ready for SRC e-invoice review: "
            f"`{str(result['ready_for_src_einvoice_review']).lower()}`"
        ),
        f"Ready for production use: `{str(result['ready_for_production_use']).lower()}`",
        "",
    ]
    if result["header_errors"]:
        lines.extend(["## Header Errors", ""])
        lines.extend(f"- `{error}`" for error in result["header_errors"])
        lines.append("")
    if result["tax_mapping_missing_keys"]:
        lines.extend(["## Missing Tax Mapping Keys", ""])
        lines.extend(f"- `{key}`" for key in result["tax_mapping_missing_keys"])
        lines.append("")
    if result["src_review_missing_keys"]:
        lines.extend(["## Missing SRC Review Keys", ""])
        lines.extend(f"- `{key}`" for key in result["src_review_missing_keys"])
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
        "- Does not approve tax mappings or implement account reports.",
        "- Does not unblock, file, sign, upload, or submit tax/e-invoice records.",
        "- Does not call external services or AI models.",
        "- Does not post journals.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="Workspace root.")
    parser.add_argument(
        "--payload",
        default="docs/odoo-armenia-tax-einvoice-answer-packet-latest.json",
        help="Tax/e-invoice answer packet JSON to validate.",
    )
    parser.add_argument(
        "--sync-check",
        default="docs/odoo-armenia-sync-check-latest.json",
        help="Path to the current sync-check JSON.",
    )
    parser.add_argument(
        "--json-out",
        default="docs/odoo-armenia-tax-einvoice-answer-validation-latest.json",
        help="Output JSON validation metadata path.",
    )
    parser.add_argument(
        "--markdown-out",
        default="docs/odoo-armenia-tax-einvoice-answer-validation-latest.md",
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
