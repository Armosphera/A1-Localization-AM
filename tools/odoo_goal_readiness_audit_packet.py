#!/usr/bin/env python3
"""Build a current goal-readiness audit packet for Odoo Armenia.

The packet maps the original project objective to the current sync-check
evidence: Odoo upstream synchronization, updateable custom localization
modules, Armenian numbered chart replacement, Community RAG copilot, external
TB/GL source-of-record imports, HayHashvapah/TaxService e-invoice integration,
and GitHub product research. It is read-only and does not clear approval gates.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = "odoo_armenia_goal_readiness_audit_packet.v1"
DEFAULT_SYNC_JSON = Path("docs/odoo-armenia-sync-check-latest.json")
SELF_GATE = "goal_readiness_audit_packet_gate"

REQUIREMENTS = (
    {
        "key": "latest_odoo_community_source",
        "label": "Latest Odoo Community source and addable module inventory",
        "required_gates": (
            "upstream_odoo_19_sync",
            "upstream_addons_inventory",
            "odoo_module_catalog_gate",
            "odoo_upstream_release_channel_gate",
            "odoo_product_surface_catalog_gate",
        ),
        "objective_coverage": (
            "Works from the tracked Odoo Community 19.0 source branch, scans addable modules, "
            "and keeps the product-surface catalog synchronized."
        ),
        "production_dependency": "None for development; re-run after every upstream fetch.",
    },
    {
        "key": "separate_updateable_localization_modules",
        "label": "Separate updateable Armenia localization modules",
        "required_gates": (
            "reference_localization_catalog_gate",
            "release_manifest_snapshot_gate",
            "operator_decision_board_gate",
        ),
        "objective_coverage": (
            "Keeps Armenia custom modules next to upstream Odoo with release snapshots, dependency "
            "checks, and owner evidence surfaces instead of editing upstream core."
        ),
        "production_dependency": "Owner approvals remain separate from module updateability.",
    },
    {
        "key": "armenian_numbered_chart",
        "label": "Armenian numbered Chart of Accounts replacement",
        "required_gates": (
            "chart_development_template_files",
            "chart_development_integrity",
            "chart_load_proof_gate",
            "chart_replacement_review_package_gate",
            "chart_approval_recommended_answer_validation_gate",
        ),
        "objective_coverage": (
            "Provides the numbered Armenian chart, required account/tax coverage, chart-load proof, "
            "and a no-write accountant review packet."
        ),
        "production_dependency": "Licensed accountant/CPA approval is still required.",
    },
    {
        "key": "community_rag_ai_copilot",
        "label": "Community Armenian RAG copilot path",
        "required_gates": (
            "ai_hf_model_catalog_gate",
            "ai_bridge_fallback_catalog_gate",
            "ai_copilot_path_review_package_gate",
            "ai_copilot_path_recommended_answer_validation_gate",
            "ai_rag_activation_gate",
            "ai_copilot_guardrail_proof_gate",
        ),
        "objective_coverage": (
            "Uses Community RAG as the primary path when Enterprise AI is unavailable, with ATE-2 "
            "embedding and Armenian generation fallback evidence."
        ),
        "production_dependency": "Provider/source policy approval remains required before real use.",
    },
    {
        "key": "armenian_rag_sources",
        "label": "Armenian legal/accounting/tax RAG source plan",
        "required_gates": (
            "rag_source_policy_recommended_answer_validation_gate",
            "rag_source_approval_review_package_gate",
            "rag_source_discovery_catalog_gate",
            "ai_rag_ingestion_checklist_gate",
        ),
        "objective_coverage": (
            "Covers accountant.am, arlis.am, datalex.am, and petekamutner.am with metadata-only "
            "discovery, recommended source-policy answers, and no-crawl/no-index safety."
        ),
        "production_dependency": "Legal/source-policy, robots, storage, crawl, and index approvals remain required.",
    },
    {
        "key": "external_tb_gl_source_of_record",
        "label": "External TB/GL source-of-record substitute for Odoo Accounting",
        "required_gates": (
            "external_finance_source_of_record_lane",
            "external_finance_source_adapter_contract_gate",
            "external_finance_source_of_record_catalog_gate",
            "external_finance_reporting_blueprint_gate",
            "external_first_source_import_review_package_gate",
            "first_source_recommended_answer_validation_gate",
            "first_source_recommended_bundle_bridge_gate",
        ),
        "objective_coverage": (
            "Supports Armenian software, 1C, UAE, and generic TB/GL imports as a no-posting source "
            "for statements, analysis, ratios, trends, and dashboard consumers."
        ),
        "production_dependency": "Current Armosphera private TB/GL exports and guarded import review are still missing.",
    },
    {
        "key": "hayhashvapah_taxservice_connector",
        "label": "HayHashvapah MCP/TaxService e-invoice connector plan",
        "required_gates": (
            "taxservice_endpoint_discovery_catalog_gate",
            "hayhashvapah_mcp_connector_catalog_gate",
            "hayhashvapah_mcp_recommended_answer_validation_gate",
            "einvoice_hayhashvapah_mcp_contract_gate",
            "tax_einvoice_review_package_gate",
        ),
        "objective_coverage": (
            "Provides disabled/no-call connector contracts, endpoint discovery, answer-preview "
            "evidence, API-adapter review surfaces, and TaxService safety gates."
        ),
        "production_dependency": "Exact MCP/runtime API contract, credentials, sandbox/SRC review, and live approval remain required.",
    },
    {
        "key": "github_product_research",
        "label": "SamStep74/Armosphera GitHub product research",
        "required_gates": (
            "github_product_research_catalog_gate",
            "hayhashvapah_mcp_connector_catalog_gate",
            "reference_localization_catalog_gate",
        ),
        "objective_coverage": (
            "Records live GitHub product research and turns it into localization fine-tuning and "
            "parity-test recommendations without importing private code."
        ),
        "production_dependency": "License/owner review remains required before copying code or enabling runtime connectors.",
    },
    {
        "key": "operator_recommended_answers",
        "label": "Recommended answers and operator evidence workflow",
        "required_gates": (
            "operator_evidence_bundle_recommended_gate",
            "operator_evidence_bundle_recommended_validation_gate",
            "operator_answer_bundle_operator_evidence_gate",
            "operator_evidence_handoff_gate",
            "focused_owner_answer_packet_coverage_gate",
        ),
        "objective_coverage": (
            "Answers project questions on Sam's behalf with recommended no-body packets and keeps "
            "operator evidence synchronized across decision-board and handoff surfaces."
        ),
        "production_dependency": "Recommended answers are review evidence only; they do not replace regulated approvals.",
    },
)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def check_rows(report: dict) -> list[dict]:
    return [
        check
        for check in (report.get("evaluation") or {}).get("checks") or []
        if check.get("name") != SELF_GATE
    ]


def checks_by_name(report: dict) -> dict[str, dict]:
    return {check.get("name", ""): check for check in check_rows(report)}


def gate_rows(report: dict, gate_names: tuple[str, ...]) -> list[dict]:
    by_name = checks_by_name(report)
    rows = []
    for gate_name in gate_names:
        check = by_name.get(gate_name) or {}
        rows.append({
            "name": gate_name,
            "status": check.get("status", "missing"),
            "detail": check.get("detail", "gate missing from sync report"),
        })
    return rows


def requirement_rows(report: dict) -> list[dict]:
    rows = []
    for requirement in REQUIREMENTS:
        gates = gate_rows(report, requirement["required_gates"])
        failed = [gate for gate in gates if gate["status"] == "fail"]
        blocked = [gate for gate in gates if gate["status"] == "blocked"]
        missing = [gate for gate in gates if gate["status"] == "missing"]
        if failed or missing:
            status = "incomplete"
        elif blocked:
            status = "review_ready_with_blockers"
        else:
            status = "development_ready"
        rows.append({
            "key": requirement["key"],
            "label": requirement["label"],
            "status": status,
            "objective_coverage": requirement["objective_coverage"],
            "production_dependency": requirement["production_dependency"],
            "gates": gates,
            "pass_count": sum(1 for gate in gates if gate["status"] == "pass"),
            "blocked_count": len(blocked),
            "fail_count": len(failed),
            "missing_count": len(missing),
        })
    return rows


def blocked_rows(report: dict) -> list[dict]:
    return [
        {
            "name": check.get("name", ""),
            "detail": check.get("detail", ""),
            "category": blocker_category(check.get("name", "")),
        }
        for check in check_rows(report)
        if check.get("status") == "blocked"
    ]


def blocker_category(name: str) -> str:
    if name.startswith("chart_"):
        return "accountant_chart_approval"
    if name.startswith("tax_"):
        return "cpa_tax_einvoice_approval"
    if name.startswith("external_finance_"):
        return "private_external_tb_gl_data"
    return "other"


def question_answers(report: dict) -> list[dict]:
    github_summary = ((report.get("github_product_research_catalog") or {}).get("disk_summary") or {})
    external_summary = ((report.get("external_finance_reporting_blueprint") or {}).get("disk_summary") or {})
    release = ((report.get("odoo_release_channel") or {}).get("disk") or {}).get("summary") or {}
    return [
        {
            "question": "Which Odoo source should this project track?",
            "recommended_answer": "Track Odoo Community 19.0 as the open-source source-of-truth and keep Armenia modules separate in custom-addons.",
            "evidence": f"local={report.get('git', {}).get('local_head', '')}, remote={report.get('git', {}).get('remote_19_head', '')}, latest_release_note={release.get('latest_release_note_version', 'unknown')}",
        },
        {
            "question": "Should paid Odoo AI or Community RAG be primary?",
            "recommended_answer": "Use Community RAG as the primary path and keep Enterprise AI as a reviewed bridge/fallback only.",
            "evidence": "AI copilot recommended validation is ready for review while provider activation remains blocked.",
        },
        {
            "question": "Which RAG sources should be used first?",
            "recommended_answer": "Use accountant.am, arlis.am, datalex.am, and petekamutner.am as recommended public sources after legal/source-policy approval.",
            "evidence": "RAG discovery and source approval review packages cover all four domains with no crawl/index/content storage.",
        },
        {
            "question": "What is the first external finance source?",
            "recommended_answer": "Use Armosphera LLC trial balance and general ledger under the Armenian software source family.",
            "evidence": f"{external_summary.get('first_source_owner', 'unknown')} / {external_summary.get('first_source_family', 'unknown')} / {external_summary.get('first_source_import_mode', 'unknown')}",
        },
        {
            "question": "Can the external source replace Odoo Accounting postings for reporting?",
            "recommended_answer": "Yes for the review-only source-of-record reporting lane, but not for live reporting until current TB/GL data is imported and reviewed.",
            "evidence": f"consumers={external_summary.get('consumer_ready_for_review_count', 0)}/{external_summary.get('consumer_count', 0)}, private_files={external_summary.get('private_supplied_file_count', 0)}/{external_summary.get('private_required_file_count', 0)}",
        },
        {
            "question": "Is HayHashvapah MCP ready for runtime TaxService integration?",
            "recommended_answer": "No. Treat the available GitHub evidence as contract-review input; require exact MCP/API runtime contract, credentials policy, sandbox/SRC review, and live approval before use.",
            "evidence": f"standalone_mcp={github_summary.get('standalone_hayhashvapah_mcp_repo_discovered')}, exact_required={github_summary.get('hayhashvapah_exact_mcp_repo_url_required')}",
        },
        {
            "question": "Can the Armenian numbered chart be production approved now?",
            "recommended_answer": "No. Keep it as development-proven and accountant-review-ready until licensed accountant/CPA approval is recorded.",
            "evidence": "Chart replacement review and recommended answer validation pass; chart_accountant_approval_gate remains blocked.",
        },
        {
            "question": "Can tax/e-invoice production filing or submission be enabled now?",
            "recommended_answer": "No. Keep tax returns audit-only and e-invoices local/dry-run review-only until CPA/SRC approvals are complete.",
            "evidence": "Tax/e-invoice review package passes as review evidence; tax_report_cpa_approval_gate remains blocked.",
        },
    ]


def build_packet(report: dict) -> dict:
    requirements = requirement_rows(report)
    blockers = blocked_rows(report)
    failures = [
        {
            "name": check.get("name", ""),
            "detail": check.get("detail", ""),
        }
        for check in check_rows(report)
        if check.get("status") == "fail"
    ]
    development_ready = not failures and all(
        row["status"] in {"development_ready", "review_ready_with_blockers"}
        for row in requirements
    )
    audit_status = "incomplete"
    production_status = "blocked_pending_accountant_cpa_and_current_armosphera_tb_gl"
    if development_ready and blockers:
        audit_status = "development_ready_with_owner_private_data_blockers"
    elif development_ready and not blockers:
        audit_status = "ready_for_completion_audit"
        production_status = "ready_for_completion_audit"
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_sync_generated_at": report.get("generated_at", ""),
        "source_sync_overall": (report.get("evaluation") or {}).get("overall", ""),
        "audit_status": audit_status,
        "production_status": production_status,
        "summary": {
            "requirement_count": len(requirements),
            "development_ready_requirement_count": sum(1 for row in requirements if row["status"] == "development_ready"),
            "review_ready_with_blocker_requirement_count": sum(1 for row in requirements if row["status"] == "review_ready_with_blockers"),
            "incomplete_requirement_count": sum(1 for row in requirements if row["status"] == "incomplete"),
            "sync_blocker_count": len(blockers),
            "sync_failure_count": len(failures),
            "chart_blocker_count": sum(1 for row in blockers if row["category"] == "accountant_chart_approval"),
            "tax_blocker_count": sum(1 for row in blockers if row["category"] == "cpa_tax_einvoice_approval"),
            "external_data_blocker_count": sum(1 for row in blockers if row["category"] == "private_external_tb_gl_data"),
            "operator_recommended_answers_ready": (
                checks_by_name(report).get("operator_evidence_bundle_recommended_validation_gate", {}).get("status") == "pass"
            ),
            "upstream_19_synced": bool((report.get("git") or {}).get("synchronized_with_remote_19")),
            "production_ready": development_ready and not blockers,
        },
        "requirements": requirements,
        "remaining_blockers": blockers,
        "failures": failures,
        "recommended_answers": question_answers(report),
        "next_actions": [
            "Obtain licensed accountant/CPA chart approval or keep chart development-only.",
            "Obtain CPA/SRC approval for tax mappings, e-invoice schema/provider scope, and filing/submission policy.",
            "Export canonical Armosphera LLC trial-balance and general-ledger files, then run private preflight and guarded import review.",
            "Re-run upstream fetch, module catalog, generated packets, and full sync after any Odoo or custom-module change.",
        ],
        "safety": {
            "read_only": True,
            "filesystem_only": True,
            "connects_to_odoo": False,
            "reads_source_rows": False,
            "stores_source_rows": False,
            "imports_files": False,
            "creates_odoo_records": False,
            "creates_accounts": False,
            "creates_account_moves": False,
            "creates_account_move_lines": False,
            "clears_owner_gates": False,
            "approves_chart": False,
            "approves_tax_mapping": False,
            "publishes_reports": False,
            "posts_journals": False,
            "calls_external_services": False,
            "calls_ai_models": False,
        },
    }


def comparable(packet: dict) -> dict:
    result = dict(packet or {})
    result.pop("generated_at", None)
    result.pop("source_sync_generated_at", None)
    return result


def render_markdown(packet: dict) -> str:
    summary = packet["summary"]
    lines = [
        "# Odoo Armenia Goal Readiness Audit Packet",
        "",
        f"Generated: `{packet['generated_at']}`",
        f"Schema: `{packet['schema']}`",
        f"Audit status: `{packet['audit_status']}`",
        f"Production status: `{packet['production_status']}`",
        f"Source sync overall: `{packet['source_sync_overall']}`",
        f"Requirements ready: `{summary['development_ready_requirement_count']}` development-ready, `{summary['review_ready_with_blocker_requirement_count']}` review-ready with blockers, `{summary['incomplete_requirement_count']}` incomplete",
        f"Remaining sync blockers: `{summary['sync_blocker_count']}`",
        f"Sync failures: `{summary['sync_failure_count']}`",
        "",
        "## Requirements",
        "",
        "| Requirement | Status | Gate coverage | Production dependency |",
        "| --- | --- | --- | --- |",
    ]
    for row in packet["requirements"]:
        lines.append(
            f"| {row['label']} | `{row['status']}` | `{row['pass_count']}/{len(row['gates'])}` | {row['production_dependency']} |"
        )
    lines.extend([
        "",
        "## Remaining Blockers",
        "",
    ])
    for blocker in packet["remaining_blockers"]:
        lines.append(f"- `{blocker['name']}` ({blocker['category']}): {blocker['detail']}")
    lines.extend([
        "",
        "## Recommended Answers",
        "",
    ])
    for row in packet["recommended_answers"]:
        lines.append(f"- {row['question']} `{row['recommended_answer']}` Evidence: {row['evidence']}")
    lines.extend([
        "",
        "## Safety",
        "",
        "- Read-only filesystem audit over the generated sync evidence.",
        "- Does not create records, import files, clear gates, approve chart/tax mappings, call external services, call AI models, or post journals.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sync-json", type=Path, default=DEFAULT_SYNC_JSON)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    report = read_json(args.sync_json)
    packet = build_packet(report)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(packet, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown = render_markdown(packet)
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
