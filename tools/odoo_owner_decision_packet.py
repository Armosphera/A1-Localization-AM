#!/usr/bin/env python3
"""Generate the current Odoo Armenia owner-decision packet.

The packet is a read-only handoff artifact. It gathers the owner/accountant/
legal choices that still block the Armenia localization from moving from
development proof to real pilot/production evidence.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


DECISIONS = [
    {
        "id": "first_external_source",
        "title": "Choose the first external accounting source",
        "question": (
            "Which source should be the first daily source-of-record pilot: "
            "Armenian accounting software, 1C, UAE accounting software, or generic CSV/Excel?"
        ),
        "recommended_default": "armenian_accounting_software_trial_balance_first",
        "answer_keys": [
            "source_family",
            "software_name",
            "software_version",
            "operator_role",
            "import_scope",
            "export_cadence",
            "freshness_tolerance_days",
            "delivery_method",
            "file_format",
            "csv_delimiter",
            "export_language",
            "sample_export_file",
            "header_row_status",
            "account_code_sample",
            "currency_source",
            "chart_alignment_status",
            "trial_balance_headers",
            "general_ledger_headers",
            "sample_file_status",
            "approval_phrase",
        ],
        "gate_names": [
            "external_finance_source_intake_gate",
            "external_finance_first_source_request_gate",
            "external_finance_daily_import_checklist_gate",
            "external_finance_freshness_gate",
            "external_finance_reporting_readiness_gate",
        ],
        "required_evidence": (
            "A filled source answer template and owner-approved source intake. "
            "The current first-source request and daily checklist rows show the source-family lanes, "
            "required answer keys, starter headers, and no-import safety posture. A real daily TB "
            "and/or GL export is needed before freshness and reporting gates can clear."
        ),
        "safe_next_action": (
            "Fill the matching Source Answer Template, then use Import Answer Template and "
            "Approve Source Intake in Odoo."
        ),
    },
    {
        "id": "armenian_chart_approval",
        "title": "Approve or defer the Armenian numbered chart",
        "question": (
            "Do we have an accountant/CPA-approved Armenian numbered chart source now, "
            "or should the installed chart remain draft-only?"
        ),
        "recommended_default": "keep_draft_until_accountant_approved_source_exists",
        "answer_keys": [
            "accountant_name",
            "approval_status",
            "approval_date",
            "approved_chart_version",
            "source_references",
            "exceptions_or_required_changes",
            "approval_phrase",
        ],
        "gate_names": [
            "chart_accountant_approval_gate",
            "chart_accountant_approval_packet_gate",
            "chart_load_proof_gate",
            "chart_replacement_checklist_gate",
        ],
        "required_evidence": (
            "Accountant-approved chart CSV/source references and a repeat chart-load proof "
            "against the approved source. Current development evidence is surfaced by the "
            "chart replacement checklist, which does not certify the chart for production."
        ),
        "safe_next_action": (
            "Keep the current chart as development draft unless an approved source is provided."
        ),
    },
    {
        "id": "ai_copilot_path",
        "title": "Choose Enterprise AI bridge or Community RAG primary path",
        "question": (
            "Do we have lawful Odoo Enterprise/Odoo Online AI access for this project, "
            "or should the open-source Armenian RAG path stay primary?"
        ),
        "recommended_default": "community_rag_primary",
        "answer_keys": [
            "enterprise_ai_access",
            "odoo_online_database",
            "proxy_contract_status",
            "credentials_storage_policy",
            "primary_copilot_path",
            "fallback_embedding_model",
            "fallback_generation_model",
            "approval_status",
        ],
        "gate_names": [
            "ai_provider_policy_gate",
            "ai_copilot_request_gate",
            "ai_rag_activation_gate",
        ],
        "required_evidence": (
            "Provider policy approval, credential policy, and either Enterprise bridge access "
            "or approved local/open-source embedding and generation backends."
        ),
        "safe_next_action": (
            "Leave model calls blocked until owner/provider policy approval is recorded."
        ),
    },
    {
        "id": "rag_source_policy",
        "title": "Approve legal/tax source policy for RAG",
        "question": (
            "May the project crawl, store, and index accountant.am, arlis.am, "
            "datalex.am, and petekamutner.am content for Armenian accounting/tax RAG?"
        ),
        "recommended_default": "no_crawl_no_index_until_owner_legal_approval",
        "answer_keys": [
            "reviewer_name",
            "arlis_am_approval",
            "petekamutner_am_approval",
            "datalex_am_approval",
            "accountant_am_approval",
            "robots_policy_status",
            "storage_policy_status",
            "crawl_policy_status",
            "index_policy_status",
            "exceptions_or_required_changes",
        ],
        "gate_names": [
            "ai_rag_source_approval_packet_gate",
            "ai_rag_activation_gate",
            "ai_rag_sample_pipeline_proof_gate",
        ],
        "required_evidence": (
            "Metadata-only owner approval is recorded for the four recommended sources, but legal "
            "approval for source use, robots posture, storage policy, crawl policy, and index policy "
            "is still required before real ingestion. Current source approval packets and the RAG "
            "ingestion checklist show the four requested domains, blocked legal/source-policy state, "
            "and no crawl/index/model-call safety posture."
        ),
        "safe_next_action": (
            "Use only synthetic/sample proof packets until source policy is approved."
        ),
    },
    {
        "id": "tax_einvoice_review",
        "title": "Approve tax mappings and e-invoice submission scope",
        "question": (
            "Who will approve VAT/profit/withholding mappings and SRC e-invoice schema/provider "
            "requirements before any production filing or submission path?"
        ),
        "recommended_default": "keep_tax_and_einvoice_audit_only_until_cpa_src_review",
        "answer_keys": [
            "reviewer_name",
            "vat_rate_confirmed",
            "profit_tax_rate_confirmed",
            "employee_withholding_rate_confirmed",
            "src_reference_urls",
            "approved_mapping_rows",
            "src_schema_version",
            "provider_contract_status",
            "approval_status",
        ],
        "gate_names": [
            "tax_report_cpa_approval_gate",
            "tax_return_audit_only_gate",
            "einvoice_local_generator_gate",
        ],
        "required_evidence": (
            "CPA/legal approval for the current VAT/profit/withholding mapping rows plus SRC "
            "schema/provider validation before official use. Current evidence is surfaced in "
            "the Owner Decision Board with tax-return and e-invoice counters, audit-only return "
            "posture, local review-only e-invoice generation, and no filing/submission attempts."
        ),
        "safe_next_action": (
            "Keep tax returns audit-only and e-invoice generation local review-only."
        ),
    },
    {
        "id": "hayhashvapah_mcp_connector_contract",
        "title": "Approve HayHashvapah MCP connector contract",
        "question": (
            "What exact HayHashvapah MCP repo, transport, tool contract, Tax Service "
            "sandbox access, credential/certificate policy, SRC schema mapping, signing "
            "workflow, pilot scope, and live-submission approval should the disabled "
            "Odoo connector use?"
        ),
        "recommended_default": "keep_connector_disabled_until_exact_mcp_taxservice_contract_is_supplied",
        "answer_keys": [
            "exact_mcp_repo_url",
            "mcp_transport",
            "mcp_server_ref",
            "mcp_tool_contract_review",
            "dry_run_payload_validation_scope",
            "taxservice_sandbox_credentials",
            "credentials_custody_policy",
            "certificate_custody_policy",
            "src_einvoice_schema_mapping",
            "signature_workflow_policy",
            "pilot_company_scope",
            "live_submission_approval_status",
            "approval_status",
        ],
        "gate_names": [
            "einvoice_hayhashvapah_mcp_contract_gate",
            "hayhashvapah_mcp_connector_catalog_gate",
            "hayhashvapah_mcp_answer_packet_gate",
            "hayhashvapah_mcp_answer_validation_gate",
            "tax_einvoice_review_package_gate",
        ],
        "required_evidence": (
            "Exact MCP repository/transport/server reference, reviewed tool contract, "
            "Tax Service sandbox/private evidence reference, credential and certificate "
            "custody decisions, SRC schema mapping, signature workflow, pilot company "
            "scope, and live-submission approval status. Current Odoo evidence is a "
            "disabled/no-call connector contract plus blank owner/SRC/security answers."
        ),
        "safe_next_action": (
            "Keep the connector disabled and prepare local review payloads only until "
            "the focused HayHashvapah MCP answer packet is filled and privately approved."
        ),
    },
    {
        "id": "answer_body_storage",
        "title": "Decide answer-body storage policy",
        "question": (
            "Should filled owner/operator answer bodies remain outside Odoo permanently, "
            "or should we later add a private encrypted attachment/storage path?"
        ),
        "recommended_default": "metadata_only_until_private_encrypted_storage_is_approved",
        "answer_keys": [
            "storage_policy",
            "allowed_storage_location",
            "encryption_required",
            "retention_policy",
            "operator_access_policy",
            "approval_status",
        ],
        "gate_names": [
            "operator_answer_bundle_operator_evidence_gate",
            "operator_answer_bundle_intake_preview_gate",
            "operator_answer_intake_preview_gate",
        ],
        "required_evidence": (
            "Owner decision on whether Odoo may store filled answer bodies. Current previews "
            "store only hashes, counters, statuses, and key names."
        ),
        "safe_next_action": (
            "Keep no-body previews as the only supported path until storage policy is approved."
        ),
    },
]


def load_sync_check(path: Path) -> dict:
    if not path.exists():
        return {"generated_at": "", "evaluation": {"overall": "missing_sync_check"}, "checks": []}
    return json.loads(path.read_text(encoding="utf-8"))


def gate_map(sync_check: dict) -> dict:
    return {check.get("name"): check for check in sync_check.get("evaluation", {}).get("checks", [])}


def build_packet(sync_check: dict) -> dict:
    gates = gate_map(sync_check)
    decisions = []
    for decision in DECISIONS:
        gate_states = []
        for gate_name in decision["gate_names"]:
            gate = gates.get(gate_name) or {"name": gate_name, "status": "missing", "detail": ""}
            gate_states.append({
                "name": gate_name,
                "status": gate.get("status", "missing"),
                "detail": gate.get("detail", ""),
            })
        blocked_gates = [gate["name"] for gate in gate_states if gate["status"] == "blocked"]
        missing_gates = [gate["name"] for gate in gate_states if gate["status"] == "missing"]
        decisions.append({
            **decision,
            "status": "missing_gate" if missing_gates else "blocked" if blocked_gates else "ready_for_owner_answer",
            "blocked_gates": blocked_gates,
            "missing_gates": missing_gates,
            "gate_states": gate_states,
        })
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sync_check_generated_at": sync_check.get("generated_at", ""),
        "overall_status": sync_check.get("evaluation", {}).get("overall", "unknown"),
        "decision_count": len(decisions),
        "blocked_decision_count": sum(1 for item in decisions if item["status"] == "blocked"),
        "missing_gate_decision_count": sum(1 for item in decisions if item["status"] == "missing_gate"),
        "decisions": decisions,
        "safety": {
            "read_only": True,
            "creates_odoo_records": False,
            "stores_answer_bodies": False,
            "calls_external_services": False,
            "posts_journals": False,
            "runs_model_calls": False,
        },
    }


def render_markdown(packet: dict) -> str:
    lines = [
        "# Odoo Armenia Owner Decision Packet",
        "",
        f"Generated: `{packet['generated_at']}`",
        f"Sync check generated: `{packet['sync_check_generated_at'] or 'unknown'}`",
        f"Overall status: `{packet['overall_status']}`",
        f"Decisions: `{packet['decision_count']}` total, `{packet['blocked_decision_count']}` blocked by current gates.",
        "",
        "## Decisions",
        "",
        "| Decision | Status | Recommended default | Blocked gates |",
        "| --- | --- | --- | --- |",
    ]
    for decision in packet["decisions"]:
        blocked = ", ".join(f"`{name}`" for name in decision["blocked_gates"]) or "-"
        lines.append(
            f"| {decision['title']} | `{decision['status']}` | "
            f"`{decision['recommended_default']}` | {blocked} |"
        )
    lines.extend(["", "## Questions"])
    for decision in packet["decisions"]:
        lines.extend(
            [
                "",
                f"### {decision['title']}",
                "",
                f"Question: {decision['question']}",
                "",
                f"Recommended default: `{decision['recommended_default']}`",
                "",
                f"Required evidence: {decision['required_evidence']}",
                "",
                f"Safe next action: {decision['safe_next_action']}",
                "",
                "Answer keys:",
            ]
        )
        lines.extend(f"- `{key}`" for key in decision["answer_keys"])
        lines.extend(["", "Gate status:"])
        for gate in decision["gate_states"]:
            detail = f" — {gate['detail']}" if gate["detail"] else ""
            lines.append(f"- `{gate['name']}`: `{gate['status']}`{detail}")
    lines.extend(
        [
            "",
            "## Safety",
            "",
            "- Read-only artifact generation.",
            "- Does not create Odoo records.",
            "- Does not store filled answer bodies.",
            "- Does not call external services or AI models.",
            "- Does not post journals or file returns.",
        ]
    )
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
        default="docs/odoo-armenia-owner-decision-packet-latest.json",
        help="Output JSON packet path.",
    )
    parser.add_argument(
        "--markdown-out",
        default="docs/odoo-armenia-owner-decision-packet-latest.md",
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
