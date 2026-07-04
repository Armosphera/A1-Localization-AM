#!/usr/bin/env python3
"""Validate a filled HayHashvapah MCP connector answer packet.

The validator accepts either the full generated packet JSON or only its nested
``answer_template`` object. Output is metadata only: hashes, counts, missing
keys, readiness flags, and no-write/no-call/no-credential safety flags.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from odoo_hayhashvapah_mcp_answer_packet import (
    MCP_CONTRACT_KEYS,
    SECURITY_POLICY_KEYS,
    TAXSERVICE_KEYS,
    build_packet,
)
from odoo_owner_decision_packet import load_sync_check


MCP_ALLOWED_VALUES = {
    "mcp_transport": {"stdio", "http", "docker_service", "local_service", "blocked"},
    "dry_run_payload_validation_scope": {
        "validate_only",
        "prepare_only",
        "validate_and_prepare",
        "blocked",
    },
    "credentials_custody_policy": {
        "not_stored_in_odoo",
        "external_vault_required",
        "local_env_only",
        "blocked",
    },
    "certificate_custody_policy": {
        "not_stored_in_odoo",
        "external_signature_process",
        "hardware_token",
        "external_vault_required",
        "blocked",
    },
    "signature_workflow_policy": {
        "external_signature_only",
        "verify_evidence_only",
        "hardware_token",
        "blocked",
    },
    "live_submission_approval_status": {
        "blocked",
        "under_review",
        "approved_for_pilot",
        "approved_for_production",
        "rejected_with_changes",
    },
    "approval_status": {
        "blocked",
        "approved_for_dry_run_review",
        "approved_for_sandbox_pilot",
        "approved_for_live_pilot",
        "rejected_with_changes",
    },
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


def _payload_or_template_value(payload: dict, answer_template: dict, key: str):
    return payload.get(key) or answer_template.get(key)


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


def _invalid_values(answers: dict) -> list[str]:
    invalid = []
    for key, allowed_values in MCP_ALLOWED_VALUES.items():
        value = _text(answers.get(key))
        if value and value not in allowed_values:
            invalid.append(f"{key}={value}")
    return invalid


def validate_payload(payload_text: str, expected_packet: dict) -> dict:
    payload_hash = hashlib.sha256(payload_text.encode("utf-8")).hexdigest()
    expected_keys = [question["key"] for question in expected_packet.get("questions", [])]
    expected_key_set = set(expected_keys)
    mcp_contract_keys = [key for key in expected_keys if key in MCP_CONTRACT_KEYS]
    taxservice_keys = [key for key in expected_keys if key in TAXSERVICE_KEYS]
    security_policy_keys = [key for key in expected_keys if key in SECURITY_POLICY_KEYS]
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
        "mcp_contract_required_key_count": len(mcp_contract_keys),
        "mcp_contract_answered_key_count": 0,
        "mcp_contract_missing_key_count": len(mcp_contract_keys),
        "mcp_contract_missing_keys": mcp_contract_keys,
        "taxservice_required_key_count": len(taxservice_keys),
        "taxservice_answered_key_count": 0,
        "taxservice_missing_key_count": len(taxservice_keys),
        "taxservice_missing_keys": taxservice_keys,
        "security_policy_required_key_count": len(security_policy_keys),
        "security_policy_answered_key_count": 0,
        "security_policy_missing_key_count": len(security_policy_keys),
        "security_policy_missing_keys": security_policy_keys,
        "exact_repo_url_present": False,
        "mcp_transport_present": False,
        "tool_contract_review_present": False,
        "dry_run_scope_present": False,
        "sandbox_credentials_reference_present": False,
        "credential_policy_present": False,
        "certificate_policy_present": False,
        "src_schema_mapping_present": False,
        "signature_policy_present": False,
        "pilot_scope_present": False,
        "live_submission_approval_present": False,
        "approval_status_present": False,
        "policy_answer_count": 0,
        "evidence_present": False,
        "owner_notes_present": False,
        "header_error_count": 0,
        "header_errors": [],
        "invalid_value_count": 0,
        "invalid_values": [],
        "ready_for_connector_contract_review": False,
        "ready_for_dry_run_connector_review": False,
        "ready_for_taxservice_sandbox_review": False,
        "ready_for_live_submission_review": False,
        "ready_for_production_use": False,
        "validation_status": "invalid_json",
        "answer_body_stored": False,
        "payload_stored": False,
        "stores_filled_answer_bodies": False,
        "creates_odoo_records": False,
        "clears_owner_gates": False,
        "enables_mcp_calls": False,
        "starts_mcp_server": False,
        "connects_to_mcp": False,
        "connects_to_taxservice": False,
        "reads_credentials": False,
        "stores_credentials": False,
        "stores_certificates": False,
        "stores_private_keys": False,
        "signs_einvoices": False,
        "submits_einvoices": False,
        "polls_taxservice_status": False,
        "cancels_einvoices": False,
        "mutates_accounting_records": False,
        "posts_journals": False,
        "files_tax_returns": False,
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
    mcp_missing = [key for key in mcp_contract_keys if key not in answered_keys]
    taxservice_missing = [key for key in taxservice_keys if key not in answered_keys]
    security_missing = [key for key in security_policy_keys if key not in answered_keys]
    evidence_present = _value_present(_payload_or_template_value(payload, answer_template, "evidence"))
    owner_notes_present = _value_present(_payload_or_template_value(payload, answer_template, "owner_notes"))
    header_errors = _header_errors(answer_template, expected_packet)
    invalid_values = _invalid_values(answers)

    exact_repo_url_present = _value_present(answers.get("exact_mcp_repo_url"))
    mcp_transport_present = _value_present(answers.get("mcp_transport"))
    tool_contract_review_present = _value_present(answers.get("mcp_tool_contract_review"))
    dry_run_scope_present = _value_present(answers.get("dry_run_payload_validation_scope"))
    sandbox_credentials_reference_present = _value_present(answers.get("taxservice_sandbox_credentials"))
    credential_policy_present = _value_present(answers.get("credentials_custody_policy"))
    certificate_policy_present = _value_present(answers.get("certificate_custody_policy"))
    src_schema_mapping_present = _value_present(answers.get("src_einvoice_schema_mapping"))
    signature_policy_present = _value_present(answers.get("signature_workflow_policy"))
    pilot_scope_present = _value_present(answers.get("pilot_company_scope"))
    live_submission_approval_present = _value_present(answers.get("live_submission_approval_status"))
    approval_status_present = _value_present(answers.get("approval_status"))
    policy_answer_count = _present_count(
        answers,
        {
            "credentials_custody_policy",
            "certificate_custody_policy",
            "signature_workflow_policy",
            "live_submission_approval_status",
            "approval_status",
        },
    )

    approval_status = _text(answers.get("approval_status"))
    dry_run_scope = _text(answers.get("dry_run_payload_validation_scope"))
    live_submission_status = _text(answers.get("live_submission_approval_status"))

    if header_errors:
        validation_status = "header_mismatch"
    elif invalid_values:
        validation_status = "invalid_values"
    elif missing_keys:
        validation_status = "missing_answers"
    elif not evidence_present:
        validation_status = "missing_evidence"
    else:
        validation_status = "ready_for_review"

    ready_for_connector_contract_review = validation_status == "ready_for_review"
    ready_for_dry_run_connector_review = (
        ready_for_connector_contract_review
        and not mcp_missing
        and exact_repo_url_present
        and mcp_transport_present
        and tool_contract_review_present
        and dry_run_scope_present
        and approval_status_present
        and dry_run_scope in {"validate_only", "prepare_only", "validate_and_prepare"}
        and approval_status in {
            "approved_for_dry_run_review",
            "approved_for_sandbox_pilot",
            "approved_for_live_pilot",
        }
    )
    ready_for_taxservice_sandbox_review = (
        ready_for_connector_contract_review
        and ready_for_dry_run_connector_review
        and not taxservice_missing
        and not security_missing
        and sandbox_credentials_reference_present
        and credential_policy_present
        and certificate_policy_present
        and src_schema_mapping_present
        and signature_policy_present
        and pilot_scope_present
        and approval_status in {"approved_for_sandbox_pilot", "approved_for_live_pilot"}
    )
    ready_for_live_submission_review = (
        ready_for_taxservice_sandbox_review
        and live_submission_approval_present
        and approval_status_present
        and live_submission_status in {"approved_for_pilot", "approved_for_production"}
        and approval_status == "approved_for_live_pilot"
    )

    return {
        **base,
        "validation_status": validation_status,
        "answered_key_count": len(answered_keys),
        "missing_key_count": len(missing_keys),
        "missing_keys": missing_keys,
        "unknown_key_count": len(unknown_keys),
        "unknown_keys": unknown_keys,
        "mcp_contract_answered_key_count": len(mcp_contract_keys) - len(mcp_missing),
        "mcp_contract_missing_key_count": len(mcp_missing),
        "mcp_contract_missing_keys": mcp_missing,
        "taxservice_answered_key_count": len(taxservice_keys) - len(taxservice_missing),
        "taxservice_missing_key_count": len(taxservice_missing),
        "taxservice_missing_keys": taxservice_missing,
        "security_policy_answered_key_count": len(security_policy_keys) - len(security_missing),
        "security_policy_missing_key_count": len(security_missing),
        "security_policy_missing_keys": security_missing,
        "exact_repo_url_present": exact_repo_url_present,
        "mcp_transport_present": mcp_transport_present,
        "tool_contract_review_present": tool_contract_review_present,
        "dry_run_scope_present": dry_run_scope_present,
        "sandbox_credentials_reference_present": sandbox_credentials_reference_present,
        "credential_policy_present": credential_policy_present,
        "certificate_policy_present": certificate_policy_present,
        "src_schema_mapping_present": src_schema_mapping_present,
        "signature_policy_present": signature_policy_present,
        "pilot_scope_present": pilot_scope_present,
        "live_submission_approval_present": live_submission_approval_present,
        "approval_status_present": approval_status_present,
        "policy_answer_count": policy_answer_count,
        "evidence_present": evidence_present,
        "owner_notes_present": owner_notes_present,
        "header_error_count": len(header_errors),
        "header_errors": header_errors,
        "invalid_value_count": len(invalid_values),
        "invalid_values": invalid_values,
        "ready_for_connector_contract_review": ready_for_connector_contract_review,
        "ready_for_dry_run_connector_review": ready_for_dry_run_connector_review,
        "ready_for_taxservice_sandbox_review": ready_for_taxservice_sandbox_review,
        "ready_for_live_submission_review": ready_for_live_submission_review,
        "ready_for_production_use": False,
    }


def render_markdown(result: dict) -> str:
    lines = [
        "# Odoo Armenia HayHashvapah MCP Connector Answer Validation",
        "",
        f"Validated: `{result['validated_at']}`",
        f"Validation status: `{result['validation_status']}`",
        f"Decision: `{result['decision_id']}`",
        f"Source kind: `{result['source_kind']}`",
        f"Payload hash: `{result['payload_hash']}`",
        (
            f"Answered keys: `{result['answered_key_count']}` / "
            f"`{result['expected_answer_key_count']}`; MCP contract keys: "
            f"`{result['mcp_contract_answered_key_count']}` / "
            f"`{result['mcp_contract_required_key_count']}`; Tax Service keys: "
            f"`{result['taxservice_answered_key_count']}` / "
            f"`{result['taxservice_required_key_count']}`; security keys: "
            f"`{result['security_policy_answered_key_count']}` / "
            f"`{result['security_policy_required_key_count']}`."
        ),
        f"Evidence present: `{str(result['evidence_present']).lower()}`",
        f"Ready for connector contract review: `{str(result['ready_for_connector_contract_review']).lower()}`",
        f"Ready for dry-run connector review: `{str(result['ready_for_dry_run_connector_review']).lower()}`",
        f"Ready for Tax Service sandbox review: `{str(result['ready_for_taxservice_sandbox_review']).lower()}`",
        f"Ready for live submission review: `{str(result['ready_for_live_submission_review']).lower()}`",
        f"Ready for production use: `{str(result['ready_for_production_use']).lower()}`",
        "",
    ]
    if result["header_errors"]:
        lines.extend(["## Header Errors", ""])
        lines.extend(f"- `{error}`" for error in result["header_errors"])
        lines.append("")
    if result["mcp_contract_missing_keys"]:
        lines.extend(["## Missing MCP Contract Keys", ""])
        lines.extend(f"- `{key}`" for key in result["mcp_contract_missing_keys"])
        lines.append("")
    if result["taxservice_missing_keys"]:
        lines.extend(["## Missing Tax Service Keys", ""])
        lines.extend(f"- `{key}`" for key in result["taxservice_missing_keys"])
        lines.append("")
    if result["security_policy_missing_keys"]:
        lines.extend(["## Missing Security Policy Keys", ""])
        lines.extend(f"- `{key}`" for key in result["security_policy_missing_keys"])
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
        "- Does not enable, start, or call an MCP connector.",
        "- Does not connect to taxservice.am.",
        "- Does not read or store credentials, certificates, or private keys.",
        "- Does not sign, submit, poll, or cancel e-invoices.",
        "- Does not mutate accounting records, post journals, file tax returns, or call AI models.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="Workspace root.")
    parser.add_argument(
        "--payload",
        default="docs/odoo-armenia-hayhashvapah-mcp-answer-packet-latest.json",
        help="HayHashvapah MCP answer packet JSON to validate.",
    )
    parser.add_argument(
        "--sync-check",
        default="docs/odoo-armenia-sync-check-latest.json",
        help="Path to the current sync-check JSON.",
    )
    parser.add_argument(
        "--json-out",
        default="docs/odoo-armenia-hayhashvapah-mcp-answer-validation-latest.json",
        help="Output JSON validation metadata path.",
    )
    parser.add_argument(
        "--markdown-out",
        default="docs/odoo-armenia-hayhashvapah-mcp-answer-validation-latest.md",
        help="Output Markdown validation summary path.",
    )
    args = parser.parse_args()

    root = Path(args.root).resolve()
    sync_check = load_sync_check(root / args.sync_check)
    expected_packet = build_packet(sync_check, root=root)
    payload_path = root / args.payload
    payload_text = payload_path.read_text(encoding="utf-8") if payload_path.exists() else json.dumps(expected_packet)
    result = validate_payload(payload_text, expected_packet)
    result["payload_path"] = str(payload_path)

    json_out = root / args.json_out
    markdown_out = root / args.markdown_out
    json_out.parent.mkdir(parents=True, exist_ok=True)
    markdown_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    markdown_out.write_text(render_markdown(result), encoding="utf-8")
    print(render_markdown(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
