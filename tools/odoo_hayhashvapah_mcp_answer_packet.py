#!/usr/bin/env python3
"""Generate the blank HayHashvapah MCP connector answer packet.

The packet captures the owner/SRC/security answers needed before the disabled
Odoo-side HayHashvapah MCP connector can move from local payload preparation to
any reviewed dry-run connector work. It contains blank answer slots, local
evidence counters, and no activation side effects. Filled answer bodies should
remain outside git unless the owner explicitly approves a private storage
policy.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from odoo_owner_decision_packet import load_sync_check


DECISION_ID = "hayhashvapah_mcp_connector_contract"
TITLE = "Approve HayHashvapah MCP connector contract for Armenian e-invoicing"
RECOMMENDED_DEFAULT = "keep_connector_disabled_until_exact_mcp_taxservice_contract_is_supplied"

BLOCKING_GATES = [
    "einvoice_hayhashvapah_mcp_contract_gate",
    "hayhashvapah_mcp_connector_catalog_gate",
    "tax_einvoice_review_package_gate",
    "tax_einvoice_answer_validation_gate",
]

QUESTION_METADATA = {
    "exact_mcp_repo_url": {
        "question": "What is the exact GitHub URL for the HayHashvapah MCP server?",
        "guidance": "Use the owner-approved repository URL and branch/tag reference; do not paste credentials.",
        "example_answer": "https://github.com/SamStep74/<repo-name>@<tag-or-commit>",
        "answer_kind": "repository_reference",
    },
    "mcp_transport": {
        "question": "Which MCP transport should Odoo target for the first reviewed integration?",
        "guidance": "Use stdio, http, docker_service, local_service, or blocked.",
        "example_answer": "stdio",
        "answer_kind": "selection",
    },
    "mcp_server_ref": {
        "question": "What local server reference should identify the MCP connector?",
        "guidance": "Use a non-secret local service label, command alias, container name, or private reference.",
        "example_answer": "hayhashvapah-mcp-local",
        "answer_kind": "reference",
    },
    "mcp_tool_contract_review": {
        "question": "Who reviewed the validate/prepare/submit/status/cancel/signature tool contract?",
        "guidance": "Reference a private review artifact; do not paste full contracts or private data.",
        "example_answer": "private-review-ref://hayhashvapah-tool-contract",
        "answer_kind": "reference",
    },
    "dry_run_payload_validation_scope": {
        "question": "What dry-run scope is approved before live Tax Service submission?",
        "guidance": "Use validate_only, prepare_only, validate_and_prepare, or blocked.",
        "example_answer": "validate_and_prepare",
        "answer_kind": "selection",
    },
    "taxservice_sandbox_credentials": {
        "question": "Is Tax Service sandbox/test access available, and where is the private evidence reference?",
        "guidance": "Use a private reference only. Do not put usernames, passwords, API keys, or certificates here.",
        "example_answer": "private-secret-ref://taxservice-sandbox-access",
        "answer_kind": "private_reference",
    },
    "credentials_custody_policy": {
        "question": "Where may Tax Service/MCP credentials be stored, if any?",
        "guidance": "Use not_stored_in_odoo, external_vault_required, local_env_only, or blocked.",
        "example_answer": "external_vault_required",
        "answer_kind": "selection",
    },
    "certificate_custody_policy": {
        "question": "Where may certificates/private keys be stored, if any?",
        "guidance": "Use not_stored_in_odoo, external_signature_process, hardware_token, external_vault_required, or blocked.",
        "example_answer": "external_signature_process",
        "answer_kind": "selection",
    },
    "src_einvoice_schema_mapping": {
        "question": "Which SRC/taxservice.am e-invoice schema mapping was reviewed?",
        "guidance": "Reference schema version, mapping artifact, or explicit deferred status.",
        "example_answer": "private-review-ref://src-einvoice-schema-map",
        "answer_kind": "reference",
    },
    "signature_workflow_policy": {
        "question": "What signing workflow is approved for pilot review?",
        "guidance": "Use external_signature_only, verify_evidence_only, hardware_token, blocked, or another reviewed policy.",
        "example_answer": "external_signature_only",
        "answer_kind": "selection",
    },
    "pilot_company_scope": {
        "question": "Which company/taxpayer scope is approved for any dry-run connector test?",
        "guidance": "Use a private taxpayer/company reference; avoid storing TINs or personal contact details here.",
        "example_answer": "private-company-ref://pilot-armenia-company",
        "answer_kind": "private_reference",
    },
    "live_submission_approval_status": {
        "question": "What is the status of live taxservice.am submission approval?",
        "guidance": "Use blocked, under_review, approved_for_pilot, approved_for_production, or rejected_with_changes.",
        "example_answer": "blocked",
        "answer_kind": "selection",
    },
    "approval_status": {
        "question": "What is the overall approval status for the HayHashvapah MCP connector contract?",
        "guidance": "Use blocked, approved_for_dry_run_review, approved_for_sandbox_pilot, approved_for_live_pilot, or rejected_with_changes.",
        "example_answer": "blocked",
        "answer_kind": "selection",
    },
}

MCP_CONTRACT_KEYS = {
    "exact_mcp_repo_url",
    "mcp_transport",
    "mcp_server_ref",
    "mcp_tool_contract_review",
    "dry_run_payload_validation_scope",
    "approval_status",
}

TAXSERVICE_KEYS = {
    "taxservice_sandbox_credentials",
    "src_einvoice_schema_mapping",
    "pilot_company_scope",
    "live_submission_approval_status",
    "approval_status",
}

SECURITY_POLICY_KEYS = {
    "credentials_custody_policy",
    "certificate_custody_policy",
    "signature_workflow_policy",
    "approval_status",
}


def read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def _catalog_from_disk(root: Path) -> dict:
    loaded = read_json(root / "docs" / "odoo-armenia-hayhashvapah-mcp-connector-catalog-latest.json")
    return loaded.get("data") or loaded


def _runtime_evidence(sync_check: dict, catalog: dict) -> dict:
    runtime = sync_check.get("runtime") or {}
    einvoice = runtime.get("einvoice_module") or {}
    catalog_summary = (sync_check.get("hayhashvapah_mcp_connector_catalog") or {}).get("disk_summary") or {}
    if not catalog_summary:
        contract = catalog.get("mcp_contract") or {}
        evidence = catalog.get("current_odoo_evidence") or {}
        review = catalog.get("tax_einvoice_review_summary") or {}
        catalog_summary = {
            "public_reference_count": len(catalog.get("public_references") or []),
            "fiscal_engine_repo_discovered": bool((catalog.get("github_discovery") or {}).get("fiscal_engine_repo_discovered")),
            "mcp_server_repo_discovered": bool((catalog.get("github_discovery") or {}).get("mcp_server_repo_discovered")),
            "known_fiscal_engine_source_repo_url": (catalog.get("github_discovery") or {}).get("fiscal_engine_repo_url", ""),
            "tool_count": int(contract.get("tool_count") or 0),
            "disabled_tool_count": int(contract.get("disabled_by_default_tool_count") or 0),
            "seeded_tool_contract_count": int(evidence.get("seeded_tool_contract_count") or 0),
            "tool_contract_model_present": bool(evidence.get("has_tool_contract_model")),
            "tool_contract_schema_guard_present": bool(evidence.get("has_tool_contract_schema_validation")),
            "payload_tool_contract_reference_present": bool(evidence.get("has_payload_tool_contract_reference")),
            "answer_preview_model_present": bool(evidence.get("has_answer_preview_model")),
            "answer_preview_wizard_present": bool(evidence.get("has_answer_preview_wizard")),
            "answer_preview_no_body_guard_present": bool(evidence.get("has_answer_preview_no_body_guard")),
            "answer_preview_tests_present": bool(evidence.get("has_answer_preview_tests")),
            "answer_preview_safety_field_count": int(evidence.get("answer_preview_safety_field_count") or 0),
            "connector_model_present": bool(
                evidence.get("has_connector_profile_model") and evidence.get("has_connector_request_model")
            ),
            "payload_contract_present": bool(evidence.get("has_payload_builder")),
            "focused_tests_present": bool(evidence.get("has_focused_connector_tests")),
            "network_pattern_hit_count": int(evidence.get("network_pattern_hit_count") or 0),
            "production_blocker_count": len(catalog.get("production_blockers") or []),
            "answered_key_count": int(review.get("answered_key_count") or 0),
            "expected_answer_key_count": int(review.get("expected_answer_key_count") or 0),
        }
    evidence = {
        "overall_status": sync_check.get("evaluation", {}).get("overall", "unknown"),
        "einvoice_mcp_runtime": {
            "profile_models": int(einvoice.get("mcp_profile_models") or 0),
            "tool_contract_models": int(einvoice.get("mcp_tool_contract_models") or 0),
            "request_models": int(einvoice.get("mcp_request_models") or 0),
            "answer_preview_models": int(einvoice.get("mcp_answer_preview_models") or 0),
            "answer_preview_wizard_models": int(einvoice.get("mcp_answer_preview_wizard_models") or 0),
            "request_safety_fields": int(einvoice.get("mcp_request_safety_fields") or 0),
            "answer_preview_safety_fields": int(einvoice.get("mcp_answer_preview_safety_fields") or 0),
            "profiles": int(einvoice.get("mcp_profile_rows") or 0),
            "active_profiles": int(einvoice.get("active_mcp_profile_rows") or 0),
            "disabled_or_dry_run_profiles": int(einvoice.get("disabled_or_dry_run_mcp_profile_rows") or 0),
            "unsafe_profiles": int(einvoice.get("unsafe_mcp_profile_rows") or 0),
            "fiscal_source_repo_profiles": int(einvoice.get("fiscal_source_repo_mcp_profile_rows") or 0),
            "exact_repo_profiles": int(einvoice.get("exact_repo_mcp_profile_rows") or 0),
            "tool_contracts": int(einvoice.get("mcp_tool_contract_rows") or 0),
            "disabled_tool_contracts": int(einvoice.get("disabled_mcp_tool_contract_rows") or 0),
            "schema_backed_tool_contracts": int(einvoice.get("schema_backed_mcp_tool_contract_rows") or 0),
            "unsafe_tool_contracts": int(einvoice.get("unsafe_mcp_tool_contract_rows") or 0),
            "answer_previews": int(einvoice.get("mcp_answer_preview_rows") or 0),
            "contract_ready_previews": int(einvoice.get("contract_ready_mcp_answer_preview_rows") or 0),
            "dry_run_ready_previews": int(einvoice.get("dry_run_ready_mcp_answer_preview_rows") or 0),
            "sandbox_ready_previews": int(einvoice.get("sandbox_ready_mcp_answer_preview_rows") or 0),
            "live_ready_previews": int(einvoice.get("live_ready_mcp_answer_preview_rows") or 0),
            "rejected_previews": int(einvoice.get("rejected_mcp_answer_preview_rows") or 0),
            "stored_body_previews": int(einvoice.get("stored_body_mcp_answer_preview_rows") or 0),
            "unsafe_previews": int(einvoice.get("unsafe_mcp_answer_preview_rows") or 0),
            "requests": int(einvoice.get("mcp_request_rows") or 0),
            "unblocked_requests": int(einvoice.get("unblocked_mcp_request_rows") or 0),
            "attempted_or_secret_requests": int(einvoice.get("attempted_or_secret_mcp_request_rows") or 0),
            "actions": int(einvoice.get("mcp_actions") or 0),
            "views": int(einvoice.get("mcp_views") or 0),
            "safe_access_rules": int(einvoice.get("safe_mcp_access_rules") or 0),
            "preview_safe_access_rules": int(einvoice.get("safe_mcp_answer_preview_access_rules") or 0),
        },
        "connector_catalog_summary": catalog_summary,
        "production_blockers": list(catalog.get("production_blockers") or []),
        "public_reference_count": len(catalog.get("public_references") or []),
    }
    runtime_evidence = evidence["einvoice_mcp_runtime"]
    evidence["summary"] = (
        f"HayHashvapah MCP Odoo contract: profile/tool/request models="
        f"{runtime_evidence['profile_models']}/{runtime_evidence['tool_contract_models']}/{runtime_evidence['request_models']}; "
        f"answer preview model/wizard={runtime_evidence['answer_preview_models']}/"
        f"{runtime_evidence['answer_preview_wizard_models']}; "
        f"safety fields={runtime_evidence['request_safety_fields']}; "
        f"answer preview safety fields={runtime_evidence['answer_preview_safety_fields']}; "
        f"profiles={runtime_evidence['profiles']}; "
        f"disabled/dry-run profiles={runtime_evidence['disabled_or_dry_run_profiles']}; "
        f"unsafe profiles={runtime_evidence['unsafe_profiles']}; "
        f"fiscal source repo profiles={runtime_evidence['fiscal_source_repo_profiles']}; "
        f"exact repo profiles={runtime_evidence['exact_repo_profiles']}; "
        f"tool contracts={runtime_evidence['tool_contracts']}; "
        f"disabled/schema-backed/unsafe tool contracts={runtime_evidence['disabled_tool_contracts']}/"
        f"{runtime_evidence['schema_backed_tool_contracts']}/{runtime_evidence['unsafe_tool_contracts']}; "
        f"answer previews={runtime_evidence['answer_previews']}; "
        f"contract/dry-run/sandbox/live ready previews={runtime_evidence['contract_ready_previews']}/"
        f"{runtime_evidence['dry_run_ready_previews']}/{runtime_evidence['sandbox_ready_previews']}/"
        f"{runtime_evidence['live_ready_previews']}; "
        f"rejected/stored-body/unsafe previews={runtime_evidence['rejected_previews']}/"
        f"{runtime_evidence['stored_body_previews']}/{runtime_evidence['unsafe_previews']}; "
        f"requests={runtime_evidence['requests']}; "
        f"unblocked requests={runtime_evidence['unblocked_requests']}; attempted/secret requests="
        f"{runtime_evidence['attempted_or_secret_requests']}; connector catalog="
        f"{catalog.get('catalog_status') or 'none'}; integration={catalog.get('integration_status') or 'none'}; "
        f"fiscal source repo discovered={catalog_summary.get('fiscal_engine_repo_discovered')}; "
        f"MCP server repo discovered={catalog_summary.get('mcp_server_repo_discovered')}; "
        f"tools={catalog_summary.get('disabled_tool_count', 0)}/{catalog_summary.get('tool_count', 0)} disabled; "
        f"seeded tool contracts={catalog_summary.get('seeded_tool_contract_count', 0)}; "
        f"tool schema guard={catalog_summary.get('tool_contract_schema_guard_present')}; "
        f"payload contract={catalog_summary.get('payload_contract_present')}; "
        f"focused tests={catalog_summary.get('focused_tests_present')}; "
        f"network hits={catalog_summary.get('network_pattern_hit_count', 0)}; "
        f"production blockers={catalog_summary.get('production_blocker_count', 0)}."
    )
    return evidence


def build_packet(sync_check: dict | None = None, root: Path | None = None) -> dict:
    sync_check = sync_check or {}
    root = root or Path.cwd()
    catalog = _catalog_from_disk(root)
    answer_keys = list(QUESTION_METADATA)
    questions = []
    for sequence, key in enumerate(answer_keys, start=10):
        metadata = QUESTION_METADATA[key]
        questions.append({
            "sequence": sequence,
            "key": key,
            "question": metadata["question"],
            "guidance": metadata["guidance"],
            "example_answer": metadata["example_answer"],
            "answer_kind": metadata["answer_kind"],
            "required_for_mcp_contract": key in MCP_CONTRACT_KEYS,
            "required_for_taxservice_review": key in TAXSERVICE_KEYS,
            "required_for_security_policy": key in SECURITY_POLICY_KEYS,
        })
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_sync_check_generated_at": sync_check.get("generated_at", ""),
        "source_catalog_generated_at": catalog.get("generated_at", ""),
        "overall_status": sync_check.get("evaluation", {}).get("overall", "unknown"),
        "decision_id": DECISION_ID,
        "title": TITLE,
        "question": (
            "Provide the exact MCP, Tax Service, credential, certificate, schema, "
            "signature, pilot scope, and approval answers before any connector call is enabled."
        ),
        "recommended_default": RECOMMENDED_DEFAULT,
        "blocking_gates": list(BLOCKING_GATES),
        "gate_names": list(BLOCKING_GATES),
        "required_evidence": (
            "Exact HayHashvapah MCP repo/transport, reviewed tool contract, Tax Service "
            "sandbox/private evidence, credential/certificate custody policy, SRC schema "
            "mapping, signing workflow, pilot scope, and live-submission approval status."
        ),
        "safe_next_action": "Keep the connector disabled and prepare local payloads only.",
        "source_kind": "operator_supplied",
        "answer_key_count": len(answer_keys),
        "filled_answer_count": 0,
        "answer_body_filled": False,
        "questions": questions,
        "live_evidence": _runtime_evidence(sync_check, catalog),
        "answer_template": {
            "decision_id": DECISION_ID,
            "title": TITLE,
            "source_kind": "operator_supplied",
            "blocking_gates": list(BLOCKING_GATES),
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
        },
    }


def render_markdown(packet: dict) -> str:
    lines = [
        "# Odoo Armenia HayHashvapah MCP Connector Answer Packet",
        "",
        f"Generated: `{packet['generated_at']}`",
        f"Source sync check generated: `{packet['source_sync_check_generated_at'] or 'unknown'}`",
        f"Source connector catalog generated: `{packet['source_catalog_generated_at'] or 'unknown'}`",
        f"Overall status: `{packet['overall_status']}`",
        f"Decision: `{packet['decision_id']}`",
        f"Recommended default: `{packet['recommended_default']}`",
        f"Answer keys: `{packet['answer_key_count']}`; filled answers: `{packet['filled_answer_count']}`.",
        "",
        "Answer these questions in the JSON artifact. This packet prepares connector "
        "review only; it does not enable MCP calls, start a server, read or store "
        "credentials, store certificates/private keys, sign, submit, poll, cancel, "
        "post journals, file returns, or clear owner gates.",
        "",
        "## Live Evidence",
        "",
        packet.get("live_evidence", {}).get("summary") or "No HayHashvapah MCP evidence summary found.",
        "",
        "## Questions",
        "",
        "| Key | MCP Contract | Tax Service | Security | Question | Guidance | Example |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for question in packet["questions"]:
        lines.append(
            "| "
            f"`{question['key']}` | "
            f"`{'yes' if question['required_for_mcp_contract'] else 'no'}` | "
            f"`{'yes' if question['required_for_taxservice_review'] else 'no'}` | "
            f"`{'yes' if question['required_for_security_policy'] else 'no'}` | "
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
        "- Does not enable, start, or call an MCP connector.",
        "- Does not connect to taxservice.am.",
        "- Does not read or store credentials, certificates, or private keys.",
        "- Does not sign, submit, poll, or cancel e-invoices.",
        "- Does not post journals, file tax returns, or call AI models.",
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
        default="docs/odoo-armenia-hayhashvapah-mcp-answer-packet-latest.json",
        help="Output JSON packet path.",
    )
    parser.add_argument(
        "--markdown-out",
        default="docs/odoo-armenia-hayhashvapah-mcp-answer-packet-latest.md",
        help="Output Markdown packet path.",
    )
    args = parser.parse_args()

    root = Path(args.root).resolve()
    sync_check = load_sync_check(root / args.sync_check)
    packet = build_packet(sync_check, root=root)

    json_out = root / args.json_out
    markdown_out = root / args.markdown_out
    json_out.parent.mkdir(parents=True, exist_ok=True)
    markdown_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(packet, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    markdown_out.write_text(render_markdown(packet), encoding="utf-8")
    print(render_markdown(packet))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
