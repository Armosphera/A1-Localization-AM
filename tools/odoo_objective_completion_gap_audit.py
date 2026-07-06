#!/usr/bin/env python3
"""Build a requirement-by-requirement completion gap audit for Odoo Armenia.

The packet maps the original user objective to current sync evidence and states
what is complete for development, what remains production-blocked, and which
authoritative gates prove each claim. It is read-only and cannot clear any
approval, Tax Service, AI, import, reporting, or private-data gate.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from odoo_external_consumer_proof import (
    consumer_proof_summary_fields,
    external_consumer_proof_snapshot,
)


SCHEMA_VERSION = "odoo_armenia_objective_completion_gap_audit.v1"
DEFAULT_SYNC_JSON = Path("docs/odoo-armenia-sync-check-latest.json")
SELF_GATE = "objective_completion_gap_audit_gate"
VOLATILE_COMPLETION_GATES = (
    SELF_GATE,
    "production_cutover_rehearsal_packet_gate",
    "goal_recommended_answer_synthesis_gate",
)

OBJECTIVE_REQUIREMENTS = (
    {
        "key": "latest_odoo_community_and_addable_modules",
        "label": "Latest Odoo Community source and addable modules",
        "objective_text": "Work with latest Odoo open-source version and its addable modules.",
        "proof_gates": (
            "upstream_odoo_19_sync",
            "upstream_addons_inventory",
            "odoo_module_catalog_gate",
            "odoo_product_surface_catalog_gate",
            "odoo_addable_module_decision_matrix_gate",
            "odoo_upstream_release_channel_gate",
        ),
        "production_blocker_gates": (),
        "completion_standard": "Upstream 19.0 checkout synchronized, add-ons inventoried, product surfaces and addable-module decisions cataloged, and release channel tracked.",
    },
    {
        "key": "separate_updateable_localization_modules",
        "label": "Separate updateable Armenia localization modules",
        "objective_text": "Keep Odoo source and Armenia localization separately updateable and synchronized.",
        "proof_gates": (
            "custom_module_manifests",
            "custom_module_version_alignment",
            "custom_tables_and_views",
            "release_manifest_snapshot_gate",
            "reference_localization_catalog_gate",
        ),
        "production_blocker_gates": (),
        "completion_standard": "Custom add-ons live beside upstream Odoo with manifest/version/table evidence and release snapshots.",
    },
    {
        "key": "development_installation",
        "label": "Local development installation",
        "objective_text": "Download and install for development according to the designed plan.",
        "proof_gates": (
            "live_module_install_state",
            "custom_module_version_alignment",
            "custom_tables_and_views",
            "release_manifest_snapshot_gate",
        ),
        "production_blocker_gates": (),
        "completion_standard": "Development database has Odoo accounting plus Armenia modules installed with live schema/version proof.",
    },
    {
        "key": "armenian_numbered_chart_replacement",
        "label": "Armenian numbered Chart of Accounts replacement",
        "objective_text": "Use the Armenian numbered Chart of Accounts as part of localization and replace the standard chart.",
        "proof_gates": (
            "chart_development_template_files",
            "chart_development_integrity",
            "chart_load_proof_gate",
            "chart_replacement_review_package_gate",
            "chart_a1_public_parity_gate",
            "chart_approval_recommended_answer_validation_gate",
        ),
        "production_blocker_gates": ("chart_accountant_approval_gate",),
        "completion_standard": "Development chart replacement loads and has review/parity evidence; production replacement waits for accountant approval.",
    },
    {
        "key": "tax_einvoice_hayhashvapah_taxservice",
        "label": "Tax/e-invoice and HayHashvapah/TaxService connector",
        "objective_text": "Integrate HayHashvapah MCP with taxservice.am for Armenian e-invoicing.",
        "proof_gates": (
            "tax_return_audit_only_gate",
            "einvoice_local_generator_gate",
            "einvoice_hayhashvapah_mcp_contract_gate",
            "tax_einvoice_review_package_gate",
            "tax_einvoice_a1_public_parity_gate",
            "taxservice_endpoint_discovery_catalog_gate",
            "hayhashvapah_mcp_connector_catalog_gate",
            "hayhashvapah_contract_review_request_gate",
            "hayhashvapah_mcp_recommended_answer_validation_gate",
        ),
        "production_blocker_gates": ("tax_report_cpa_approval_gate",),
        "completion_standard": "Audit/local/no-call connector surfaces are ready; production filing, signing, and submission require CPA/SRC approval.",
    },
    {
        "key": "community_rag_ai_copilot",
        "label": "Community Armenian RAG copilot path",
        "objective_text": "Use Odoo paid-product copilot if available, otherwise ATE-2/Hugging Face RAG for Armenian accounting and tax.",
        "proof_gates": (
            "ai_hf_model_catalog_gate",
            "ai_bridge_fallback_catalog_gate",
            "ai_copilot_path_review_package_gate",
            "ai_copilot_path_recommended_answer_validation_gate",
            "ai_rag_activation_gate",
            "ai_copilot_guardrail_proof_gate",
        ),
        "production_blocker_gates": (),
        "completion_standard": "Community RAG is the selected development path with model/source/guardrail evidence; live provider use remains policy-gated.",
    },
    {
        "key": "armenian_rag_source_plan",
        "label": "Armenian legal/accounting/tax RAG source plan",
        "objective_text": "Use accountant.am, arlis.am, datalex.am, and petekamutner.am as RAG sources.",
        "proof_gates": (
            "rag_source_policy_recommended_answer_validation_gate",
            "rag_source_approval_review_package_gate",
            "rag_source_discovery_catalog_gate",
            "ai_rag_ingestion_checklist_gate",
        ),
        "production_blocker_gates": (),
        "completion_standard": "The four source domains are represented as metadata-only review evidence with no crawl/index/model-call side effects.",
    },
    {
        "key": "external_tb_gl_source_of_record",
        "label": "External TB/GL source-of-record substitute for Odoo Accounting",
        "objective_text": "Allow daily TB/GL imports from Armenian software, 1C, UAE, or other systems instead of using Odoo accounting postings.",
        "proof_gates": (
            "external_finance_source_of_record_lane",
            "external_finance_source_adapter_contract_gate",
            "external_finance_source_of_record_catalog_gate",
            "external_finance_reporting_blueprint_gate",
            "external_first_source_import_review_package_gate",
            "first_source_recommended_answer_validation_gate",
            "first_source_recommended_bundle_bridge_gate",
            "armosphera_pilot_period_recommendation_gate",
        ),
        "production_blocker_gates": (
            "external_finance_freshness_gate",
            "external_finance_reporting_readiness_gate",
            "external_finance_statement_consumer_gate",
            "external_finance_balance_sheet_presentation_gate",
            "external_finance_analysis_metric_gate",
            "external_finance_ratio_gate",
            "external_finance_trend_gate",
        ),
        "completion_standard": "No-posting import/reporting design is development-ready; current Armosphera TB/GL data must arrive before live statements and analytics.",
    },
    {
        "key": "reference_localization_and_product_research",
        "label": "Reference localization and SamStep74/Armosphera product research",
        "objective_text": "Study other localizations and related SamStep74/Armosphera products for localization fine-tuning.",
        "proof_gates": (
            "reference_localization_catalog_gate",
            "github_product_research_catalog_gate",
            "hayhashvapah_github_live_discovery_gate",
            "chart_a1_public_parity_gate",
            "tax_einvoice_a1_public_parity_gate",
        ),
        "production_blocker_gates": (),
        "completion_standard": "Reference-localization, GitHub product, public A1 chart, and public A1 tax/e-invoice parity evidence are captured without importing code.",
    },
    {
        "key": "recommended_questions_and_answers",
        "label": "Questions answered on Sam's behalf with recommended defaults",
        "objective_text": "Ask questions, research them, and use recommended answers as Sam's answers without waiting.",
        "proof_gates": (
            "operator_evidence_bundle_recommended_gate",
            "operator_evidence_bundle_recommended_validation_gate",
            "operator_answer_bundle_operator_evidence_gate",
            "focused_owner_answer_packet_coverage_gate",
            "remaining_blocker_private_review_runbook_gate",
            "private_evidence_workspace_manifest_gate",
            "private_evidence_workspace_bootstrap_gate",
            "private_evidence_placement_packet_gate",
            "private_review_receipt_contract_gate",
            "private_review_receipt_template_gate",
            "private_review_receipt_validation_gate",
            "operator_private_review_receipt_status_gate",
            "goal_readiness_audit_packet_gate",
        ),
        "production_blocker_gates": (),
        "completion_standard": "Recommended no-body answers, handoff artifacts, aggregate-only receipt contracts, and receipt validation are ready while regulated approvals remain non-delegable.",
    },
    {
        "key": "completion_handoff_and_blocker_evidence",
        "label": "Completion handoff and blocker evidence routing",
        "objective_text": "Keep work synchronized and make remaining requirements concrete.",
        "proof_gates": (
            "goal_readiness_audit_packet_gate",
            "remaining_blocker_resolution_packet_gate",
            "remaining_blocker_evidence_intake_template_gate",
            "remaining_blocker_evidence_intake_validation_gate",
            "remaining_blocker_private_review_runbook_gate",
            "private_evidence_workspace_manifest_gate",
            "private_evidence_workspace_bootstrap_gate",
            "private_evidence_placement_packet_gate",
            "private_review_receipt_contract_gate",
            "private_review_receipt_template_gate",
            "private_review_receipt_validation_gate",
            "operator_private_review_receipt_status_gate",
        ),
        "production_blocker_gates": (
            "chart_accountant_approval_gate",
            "tax_report_cpa_approval_gate",
            "external_finance_freshness_gate",
            "external_finance_reporting_readiness_gate",
            "external_finance_statement_consumer_gate",
            "external_finance_balance_sheet_presentation_gate",
            "external_finance_analysis_metric_gate",
            "external_finance_ratio_gate",
            "external_finance_trend_gate",
        ),
        "completion_standard": "The completion path and public receipt boundary are auditable; objective completion remains blocked by the named approval/private-data gates.",
    },
)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def check_rows(report: dict) -> list[dict]:
    return [
        check
        for check in (report.get("evaluation") or {}).get("checks") or []
        if check.get("name") not in VOLATILE_COMPLETION_GATES
    ]


def all_check_rows(report: dict) -> list[dict]:
    return list((report.get("evaluation") or {}).get("checks") or [])


def checks_by_name(report: dict) -> dict[str, dict]:
    return {check.get("name", ""): check for check in check_rows(report)}


def gate_snapshot(by_name: dict[str, dict], names: tuple[str, ...]) -> list[dict]:
    rows = []
    for name in names:
        check = by_name.get(name) or {}
        rows.append({
            "name": name,
            "status": check.get("status", "missing"),
            "detail": check.get("detail", ""),
        })
    return rows


def requirement_rows(report: dict) -> list[dict]:
    by_name = checks_by_name(report)
    rows = []
    for requirement in OBJECTIVE_REQUIREMENTS:
        proof_gates = gate_snapshot(by_name, requirement["proof_gates"])
        blocker_gates = gate_snapshot(by_name, requirement["production_blocker_gates"])
        missing_or_failed = [
            gate for gate in proof_gates
            if gate["status"] != "pass"
        ]
        active_blockers = [
            gate for gate in blocker_gates
            if gate["status"] == "blocked"
        ]
        if missing_or_failed:
            status = "incomplete"
        elif active_blockers:
            status = "development_ready_production_blocked"
        else:
            status = "complete_for_development"
        rows.append({
            "key": requirement["key"],
            "label": requirement["label"],
            "objective_text": requirement["objective_text"],
            "completion_standard": requirement["completion_standard"],
            "status": status,
            "proof_gate_count": len(proof_gates),
            "proof_gate_pass_count": sum(1 for gate in proof_gates if gate["status"] == "pass"),
            "production_blocker_gate_count": len(blocker_gates),
            "active_production_blocker_count": len(active_blockers),
            "proof_gates": proof_gates,
            "production_blocker_gates": blocker_gates,
            "missing_or_failed_proof_gates": missing_or_failed,
            "active_production_blockers": active_blockers,
        })
    return rows


def source_summary(report: dict) -> dict:
    checks = check_rows(report)
    all_checks = all_check_rows(report)
    excluded_present = [
        check for check in all_checks
        if check.get("name") in VOLATILE_COMPLETION_GATES
    ]
    return {
        "source_count_scope": "filtered_nonvolatile_completion_gates",
        "source_excluded_gate_names": list(VOLATILE_COMPLETION_GATES),
        "source_excluded_gate_count": len(VOLATILE_COMPLETION_GATES),
        "source_excluded_present_count": len(excluded_present),
        "source_full_check_count": len(all_checks),
        "source_full_pass_count": sum(1 for check in all_checks if check.get("status") == "pass"),
        "source_full_blocked_count": sum(1 for check in all_checks if check.get("status") == "blocked"),
        "source_full_fail_count": sum(1 for check in all_checks if check.get("status") == "fail"),
        "source_check_count": len(checks),
        "source_pass_count": sum(1 for check in checks if check.get("status") == "pass"),
        "source_blocked_count": sum(1 for check in checks if check.get("status") == "blocked"),
        "source_fail_count": sum(1 for check in checks if check.get("status") == "fail"),
    }


def source_overall(source: dict) -> str:
    if source["source_fail_count"]:
        return "failed"
    if source["source_blocked_count"]:
        return "development_ready_blocked_by_owner_gates"
    return "ready"


def build_audit(report: dict) -> dict:
    requirements = requirement_rows(report)
    source = source_summary(report)
    consumer_snapshot = external_consumer_proof_snapshot(report)
    incomplete = [row for row in requirements if row["status"] == "incomplete"]
    blocked = [row for row in requirements if row["status"] == "development_ready_production_blocked"]
    active_blocker_names = sorted({
        gate["name"]
        for row in requirements
        for gate in row["active_production_blockers"]
    })
    objective_status = "development_ready_blocked_by_approval_and_private_data"
    if source["source_fail_count"]:
        objective_status = "incomplete_sync_failures_present"
    elif incomplete:
        objective_status = "incomplete_requirements_present"
    elif not blocked and not source["source_blocked_count"]:
        objective_status = "complete"
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_sync_generated_at": report.get("generated_at", ""),
        "source_sync_overall": source_overall(source),
        "objective_status": objective_status,
        "production_status": "ready_for_completion" if objective_status == "complete" else "blocked_pending_accountant_cpa_and_current_armosphera_tb_gl",
        "summary": {
            "requirement_count": len(requirements),
            "complete_for_development_count": sum(1 for row in requirements if row["status"] == "complete_for_development"),
            "development_ready_production_blocked_count": len(blocked),
            "incomplete_requirement_count": len(incomplete),
            "active_production_blocker_count": len(active_blocker_names),
            "active_production_blockers": active_blocker_names,
            "source_check_count": source["source_check_count"],
            "source_pass_count": source["source_pass_count"],
            "source_blocked_count": source["source_blocked_count"],
            "source_fail_count": source["source_fail_count"],
            "source_count_scope": source["source_count_scope"],
            "source_excluded_gate_names": source["source_excluded_gate_names"],
            "source_excluded_gate_count": source["source_excluded_gate_count"],
            "source_excluded_present_count": source["source_excluded_present_count"],
            "source_full_check_count": source["source_full_check_count"],
            "source_full_pass_count": source["source_full_pass_count"],
            "source_full_blocked_count": source["source_full_blocked_count"],
            "source_full_fail_count": source["source_full_fail_count"],
            **consumer_proof_summary_fields(consumer_snapshot),
            "production_ready": objective_status == "complete",
        },
        "requirements": requirements,
        "external_consumer_proof_snapshot": consumer_snapshot,
        "completion_decision": {
            "can_mark_goal_complete": objective_status == "complete",
            "reason": (
                "All objective requirements are proven and no blocker gates remain."
                if objective_status == "complete"
                else (
                    "Goal remains active because production completion still needs accountant/CPA "
                    "approval and current Armosphera TB/GL evidence; external consumer proof rows "
                    f"show {consumer_snapshot.get('available_count', 0)} available / "
                    f"{consumer_snapshot.get('row_count', 0)} total and "
                    f"{consumer_snapshot.get('missing_row_count', 0)} missing."
                )
            ),
        },
        "next_actions": [
            "Obtain licensed accountant/CPA approval for the Armenian numbered chart before production replacement.",
            "Obtain CPA/SRC approval for tax mappings, e-invoice schema/provider scope, credentials/certificate custody, and filing/submission policy.",
            "Provide the current Armosphera LLC canonical trial-balance and general-ledger export pair in the private evidence location, then run private preflight and guarded import review.",
            "Regenerate this audit, the goal-readiness audit, remaining-blocker artifacts, and the full sync check after any approval or private-data evidence is added.",
        ],
        "safety": {
            "read_only": True,
            "filesystem_only": True,
            "connects_to_odoo": False,
            "reads_private_source_rows": False,
            "stores_private_source_rows": False,
            "imports_files": False,
            "creates_odoo_records": False,
            "creates_accounts": False,
            "creates_account_moves": False,
            "creates_account_move_lines": False,
            "clears_owner_gates": False,
            "approves_chart": False,
            "approves_tax_mapping": False,
            "files_tax_returns": False,
            "signs_or_submits_einvoices": False,
            "publishes_reports": False,
            "posts_journals": False,
            "calls_taxservice": False,
            "calls_external_services": False,
            "calls_ai_models": False,
        },
    }


def comparable(packet: dict) -> dict:
    result = dict(packet or {})
    result.pop("generated_at", None)
    result.pop("source_sync_generated_at", None)
    summary = dict(result.get("summary") or {})
    for key in (
        "source_excluded_present_count",
        "source_full_check_count",
        "source_full_pass_count",
        "source_full_blocked_count",
        "source_full_fail_count",
    ):
        summary.pop(key, None)
    result["summary"] = summary
    return result


def md_escape(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def render_markdown(packet: dict) -> str:
    summary = packet["summary"]
    lines = [
        "# Odoo Armenia Objective Completion Gap Audit",
        "",
        f"Generated: `{packet['generated_at']}`",
        f"Schema: `{packet['schema']}`",
        f"Objective status: `{packet['objective_status']}`",
        f"Production status: `{packet['production_status']}`",
        f"Source sync overall: `{packet['source_sync_overall']}`",
        f"Requirements: `{summary['complete_for_development_count']}` complete for development, `{summary['development_ready_production_blocked_count']}` development-ready but production-blocked, `{summary['incomplete_requirement_count']}` incomplete",
        f"Source gates ({summary['source_count_scope']}): `{summary['source_pass_count']}` pass, `{summary['source_blocked_count']}` blocked, `{summary['source_fail_count']}` failed, `{summary['source_check_count']}` total",
        f"Full input sync gates: `{summary['source_full_pass_count']}` pass, `{summary['source_full_blocked_count']}` blocked, `{summary['source_full_fail_count']}` failed, `{summary['source_full_check_count']}` total",
        f"Excluded volatile gates: `{summary['source_excluded_present_count']}` present / `{summary['source_excluded_gate_count']}` expected (`{', '.join(summary['source_excluded_gate_names'])}`)",
        f"External consumer proof rows: `{summary['external_consumer_proof_available_count']}` available / `{summary['external_consumer_proof_row_count']}` total; development engine `{summary.get('external_consumer_proof_development_engine_available_count', 0)}`; missing rows `{summary['external_consumer_proof_missing_row_count']}`; clearable `{summary['external_consumer_proof_clearable_count']}`",
        f"Can mark original goal complete: `{str(packet['completion_decision']['can_mark_goal_complete']).lower()}`",
        f"Completion decision: {packet['completion_decision']['reason']}",
        "",
        "## Requirement Matrix",
        "",
        "| Requirement | Status | Proof Gates | Active Production Blockers | Completion Standard |",
        "| --- | --- | ---: | ---: | --- |",
    ]
    for row in packet["requirements"]:
        lines.append(
            f"| {md_escape(row['label'])} | `{row['status']}` | "
            f"`{row['proof_gate_pass_count']}/{row['proof_gate_count']}` | "
            f"`{row['active_production_blocker_count']}` | {md_escape(row['completion_standard'])} |"
        )
    lines.extend([
        "",
        "## Active Production Blockers",
        "",
    ])
    for name in summary["active_production_blockers"]:
        lines.append(f"- `{name}`")
    consumer_snapshot = packet.get("external_consumer_proof_snapshot") or {}
    lines.extend([
        "",
        "## External Consumer Proof Snapshot",
        "",
        f"- Query OK: `{str(consumer_snapshot.get('query_ok')).lower()}`.",
        f"- Proof rows: `{consumer_snapshot.get('row_count', 0)}`; linked gates: `{consumer_snapshot.get('linked_blocker_count', 0)}`; expected/current/missing rows: `{consumer_snapshot.get('expected_row_count', 0)}` / `{consumer_snapshot.get('current_row_count', 0)}` / `{consumer_snapshot.get('missing_row_count', 0)}`.",
        f"- Available/development-engine/clearable/production-ready/unsafe: `{consumer_snapshot.get('available_count', 0)}` / `{consumer_snapshot.get('development_engine_available_count', 0)}` / `{consumer_snapshot.get('clearable_count', 0)}` / `{consumer_snapshot.get('production_ready_count', 0)}` / `{consumer_snapshot.get('unsafe_count', 0)}`.",
        "",
        "| Proof | Gate | Consumer | Status | Dev Engine | Expected | Current | Missing |",
        "| --- | --- | --- | --- | --- | ---: | ---: | ---: |",
    ])
    for row in consumer_snapshot.get("rows") or []:
        lines.append(
            f"| `{md_escape(row.get('proof_key', ''))}` | `{md_escape(row.get('gate_name', ''))}` | "
            f"`{md_escape(row.get('consumer_key', ''))}` | `{md_escape(row.get('proof_status', ''))}` | "
            f"`{str(row.get('development_engine_proof_available')).lower()}` | "
            f"`{row.get('expected_row_count', 0)}` | `{row.get('current_row_count', 0)}` | "
            f"`{row.get('missing_row_count', 0)}` |"
        )
    lines.extend([
        "",
        "## Next Actions",
        "",
    ])
    for action in packet["next_actions"]:
        lines.append(f"- {action}")
    lines.extend([
        "",
        "## Safety",
        "",
        "- Read-only filesystem audit over generated sync evidence.",
        "- Does not connect to Odoo, read private source rows, import files, create records, clear gates, approve chart/tax mappings, file returns, sign/submit e-invoices, publish reports, post journals, call Tax Service, call external services, or call AI models.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sync-json", type=Path, default=DEFAULT_SYNC_JSON)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    report = read_json(args.sync_json)
    audit = build_audit(report)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown = render_markdown(audit)
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
