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

from odoo_external_consumer_proof import (
    consumer_proof_summary_fields,
    external_consumer_proof_snapshot,
)


SCHEMA_VERSION = "odoo_armenia_goal_readiness_audit_packet.v1"
DEFAULT_SYNC_JSON = Path("docs/odoo-armenia-sync-check-latest.json")
SELF_GATE = "goal_readiness_audit_packet_gate"
DOWNSTREAM_GATES = (
    "objective_completion_gap_audit_gate",
    "production_cutover_rehearsal_packet_gate",
    "goal_recommended_answer_synthesis_gate",
)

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
            "chart_a1_public_parity_gate",
            "chart_approval_recommended_answer_validation_gate",
        ),
        "objective_coverage": (
            "Provides the numbered Armenian chart, required account/tax coverage, chart-load proof, "
            "a no-write accountant review packet, and public A1 lineage parity evidence."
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
            "armosphera_pilot_period_recommendation_gate",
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
            "hayhashvapah_contract_review_request_gate",
            "hayhashvapah_mcp_recommended_answer_validation_gate",
            "einvoice_hayhashvapah_mcp_contract_gate",
            "tax_einvoice_review_package_gate",
            "tax_einvoice_a1_public_parity_gate",
        ),
        "objective_coverage": (
            "Provides disabled/no-call connector contracts, endpoint discovery, answer-preview "
            "evidence, API-adapter review surfaces, public A1 VAT/e-invoice parity, and TaxService safety gates."
        ),
        "production_dependency": "Exact MCP/runtime API contract, credentials, sandbox/SRC review, and live approval remain required.",
    },
    {
        "key": "github_product_research",
        "label": "SamStep74/Armosphera GitHub product research",
        "required_gates": (
            "github_product_research_catalog_gate",
            "hayhashvapah_github_live_discovery_gate",
            "hayhashvapah_mcp_connector_catalog_gate",
            "reference_localization_catalog_gate",
        ),
        "objective_coverage": (
            "Records GitHub product research plus a current authenticated private-repo discovery "
            "snapshot, then turns it into localization fine-tuning and parity-test recommendations "
            "without importing private code."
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
            "remaining_blocker_private_review_runbook_gate",
            "private_evidence_workspace_manifest_gate",
            "private_evidence_workspace_bootstrap_gate",
            "private_evidence_placement_packet_gate",
            "private_review_receipt_contract_gate",
            "private_review_receipt_template_gate",
            "private_review_receipt_validation_gate",
            "operator_private_review_receipt_status_gate",
        ),
        "objective_coverage": (
            "Answers project questions on Sam's behalf with recommended no-body packets and keeps "
            "operator evidence synchronized across decision-board, handoff, private-review runbook, and "
            "private evidence workspace, placement, public receipt-contract, receipt-validation, and "
            "Odoo-visible receipt-status surfaces."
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
        and check.get("name") not in DOWNSTREAM_GATES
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


def md_escape(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def question_answers(report: dict) -> list[dict]:
    github_summary = ((report.get("github_product_research_catalog") or {}).get("disk_summary") or {})
    github_live_summary = ((report.get("hayhashvapah_github_live_discovery") or {}).get("disk_summary") or {})
    contract_review_summary = ((report.get("hayhashvapah_contract_review_request") or {}).get("disk_summary") or {})
    chart_parity_summary = ((report.get("chart_a1_public_parity") or {}).get("disk_summary") or {})
    tax_parity_summary = ((report.get("tax_einvoice_a1_public_parity") or {}).get("disk_summary") or {})
    external_summary = ((report.get("external_finance_reporting_blueprint") or {}).get("disk_summary") or {})
    pilot_period = ((report.get("armosphera_pilot_period_recommendation") or {}).get("recommended_period") or {})
    runbook_summary = ((report.get("remaining_blocker_private_review_runbook") or {}).get("disk_summary") or {})
    workspace_summary = ((report.get("private_evidence_workspace_manifest") or {}).get("disk_summary") or {})
    bootstrap_summary = ((report.get("private_evidence_workspace_bootstrap") or {}).get("disk_summary") or {})
    placement_summary = ((report.get("private_evidence_placement_packet") or {}).get("disk_summary") or {})
    receipt_contract_summary = ((report.get("private_review_receipt_contract") or {}).get("disk_summary") or {})
    receipt_template_summary = ((report.get("private_review_receipt_template") or {}).get("disk_summary") or {})
    receipt_validation_summary = ((report.get("private_review_receipt_validation") or {}).get("disk_summary") or {})
    release = ((report.get("odoo_release_channel") or {}).get("disk") or {}).get("summary") or {}
    consumer_snapshot = external_consumer_proof_snapshot(report, include_rows=False)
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
            "evidence": (
                f"{external_summary.get('first_source_owner', 'unknown')} / "
                f"{external_summary.get('first_source_family', 'unknown')} / "
                f"{external_summary.get('first_source_import_mode', 'unknown')}; "
                f"pilot_period={pilot_period.get('period_start', 'unknown')}.."
                f"{pilot_period.get('period_end', 'unknown')}"
            ),
        },
        {
            "question": "Can the external source replace Odoo Accounting postings for reporting?",
            "recommended_answer": "Yes for the review-only source-of-record reporting lane, but not for live reporting until current TB/GL data is imported and reviewed.",
            "evidence": (
                f"consumers={external_summary.get('consumer_ready_for_review_count', 0)}/"
                f"{external_summary.get('consumer_count', 0)}, "
                f"private_files={external_summary.get('private_supplied_file_count', 0)}/"
                f"{external_summary.get('private_required_file_count', 0)}, "
                f"consumer_proofs={consumer_snapshot.get('available_count', 0)}/"
                f"{consumer_snapshot.get('row_count', 0)}, "
                f"proof_rows_missing={consumer_snapshot.get('missing_row_count', 0)}, "
                f"proof_clearable={consumer_snapshot.get('clearable_count', 0)}"
            ),
        },
        {
            "question": "Is HayHashvapah MCP ready for runtime TaxService integration?",
            "recommended_answer": "No. Treat the available GitHub evidence as contract-review input; require exact MCP/API runtime contract, credentials policy, sandbox/SRC review, and live approval before use.",
            "evidence": (
                f"catalog_standalone_mcp={github_summary.get('standalone_hayhashvapah_mcp_repo_discovered')}, "
                f"exact_required={github_summary.get('hayhashvapah_exact_mcp_repo_url_required')}, "
                f"live_direct_mcp={github_live_summary.get('direct_mcp_repo_resolved_count', 0)}/"
                f"{github_live_summary.get('direct_mcp_repo_probe_count', 0)}, "
                f"live_mcp_paths={github_live_summary.get('path_probe_mcp_hit_count', 0)}, "
                f"live_private_app_paths={github_live_summary.get('private_hayhashvapah_app_total_path_count', 0)}, "
                f"contract_requests={contract_review_summary.get('review_request_count', 0)}, "
                f"api_endpoint_contracts={contract_review_summary.get('api_endpoint_contract_count', 0)}, "
                f"runtime_secret_body_odoo={contract_review_summary.get('external_runtime_call_allowed_count', 0)}/"
                f"{contract_review_summary.get('credential_storage_allowed_count', 0)}/"
                f"{contract_review_summary.get('body_storage_allowed_count', 0)}/"
                f"{contract_review_summary.get('odoo_mutation_allowed_count', 0)}"
            ),
        },
        {
            "question": "Can the Armenian numbered chart be production approved now?",
            "recommended_answer": "No. Keep it as development-proven and accountant-review-ready until licensed accountant/CPA approval is recorded.",
            "evidence": (
                "Chart replacement review, public A1 parity, and recommended answer validation pass; "
                f"A1 parent overlap={chart_parity_summary.get('parent_code_overlap_count', 0)}/"
                f"{chart_parity_summary.get('local_parent_code_count', 0)}, "
                f"rows_with_public_parent={chart_parity_summary.get('local_rows_with_public_parent_count', 0)}/"
                f"{chart_parity_summary.get('local_account_count', 0)}; "
                "chart_accountant_approval_gate remains blocked."
            ),
        },
        {
            "question": "Can tax/e-invoice production filing or submission be enabled now?",
            "recommended_answer": "No. Keep tax returns audit-only and e-invoices local/dry-run review-only until CPA/SRC approvals are complete.",
            "evidence": (
                "Tax/e-invoice review package and public A1 parity pass as review evidence; "
                f"A1 VAT lines={tax_parity_summary.get('covered_public_vat_line_count', 0)}/"
                f"{tax_parity_summary.get('public_vat_required_line_count', 0)}, "
                f"e-invoice fields={tax_parity_summary.get('local_einvoice_covered_field_count', 0)}/"
                f"{tax_parity_summary.get('public_einvoice_validation_field_count', 0)}, "
                f"rate overlap={tax_parity_summary.get('issued_invoice_rate_overlap_count', 0)}/"
                f"{tax_parity_summary.get('issued_invoice_rate_required_count', 0)}; "
                "tax_report_cpa_approval_gate remains blocked."
            ),
        },
        {
            "question": "What is the next executable private-review path for the remaining blockers?",
            "recommended_answer": "Use the remaining-blocker private review runbook, private workspace bootstrap, placement packet, receipt contract, blank receipt template, and receipt validator to route chart approval, CPA/SRC tax/e-invoice review, and Armosphera TB/GL evidence through no-write tools, private drop zones, Odoo review surfaces, and aggregate-only public receipts.",
            "evidence": (
                f"runbook_bundles={runbook_summary.get('bundle_count', 0)}, "
                f"command_templates={runbook_summary.get('command_template_count', 0)}, "
                f"odoo_surfaces={runbook_summary.get('odoo_surface_count', 0)}, "
                f"workspace_bundles={workspace_summary.get('bundle_count', 0)}, "
                f"workspace_locations={workspace_summary.get('private_location_count', 0)}, "
                f"bootstrap_dirs={bootstrap_summary.get('existing_directory_count', 0)}/"
                f"{bootstrap_summary.get('target_directory_count', 0)}, "
                f"placement_slots_missing={placement_summary.get('missing_evidence_slot_count', 0)}/"
                f"{placement_summary.get('evidence_slot_count', 0)}, "
                f"placement_approval_phrases={placement_summary.get('approval_phrase_match_count', 0)}/"
                f"{placement_summary.get('approval_phrase_required_count', 0)}, "
                f"receipt_contracts={receipt_contract_summary.get('contract_count', 0)}, "
                f"receipt_allowed_fields={receipt_contract_summary.get('allowed_public_receipt_field_count', 0)}, "
                f"receipt_forbidden_fields={receipt_contract_summary.get('forbidden_public_receipt_field_count', 0)}, "
                f"receipt_template_fields={receipt_template_summary.get('allowed_public_receipt_field_count', 0)}, "
                f"receipt_validation_missing={receipt_validation_summary.get('missing_public_receipt_field_value_count', 0)}, "
                f"receipt_validation_unsafe={receipt_validation_summary.get('unsafe_key_count', 0)}, "
                f"workspace_gitignored={workspace_summary.get('private_root_gitignored')}, "
                f"clearable={runbook_summary.get('can_clear_gate_from_runbook_count', 0)}/"
                f"{workspace_summary.get('can_clear_gate_from_manifest_count', 0)}/"
                f"{placement_summary.get('can_clear_gate_from_placement_count', 0)}/"
                f"{receipt_contract_summary.get('can_clear_gate_from_contract_count', 0)}/"
                f"{receipt_template_summary.get('can_clear_gate_from_template_count', 0)}/"
                f"{receipt_validation_summary.get('can_clear_gate_from_validation_count', 0)}"
            ),
        },
    ]


def build_packet(report: dict) -> dict:
    requirements = requirement_rows(report)
    blockers = blocked_rows(report)
    consumer_snapshot = external_consumer_proof_snapshot(report)
    failures = [
        {
            "name": check.get("name", ""),
            "detail": check.get("detail", ""),
        }
        for check in check_rows(report)
        if check.get("status") == "fail"
    ]
    source_sync_overall = "ready"
    if failures:
        source_sync_overall = "failed"
    elif blockers:
        source_sync_overall = "development_ready_blocked_by_owner_gates"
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
        "source_sync_overall": source_sync_overall,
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
            "private_review_runbook_ready": (
                checks_by_name(report).get("remaining_blocker_private_review_runbook_gate", {}).get("status") == "pass"
            ),
            "private_evidence_workspace_manifest_ready": (
                checks_by_name(report).get("private_evidence_workspace_manifest_gate", {}).get("status") == "pass"
            ),
            "private_evidence_workspace_bootstrap_ready": (
                checks_by_name(report).get("private_evidence_workspace_bootstrap_gate", {}).get("status") == "pass"
            ),
            "private_evidence_placement_packet_ready": (
                checks_by_name(report).get("private_evidence_placement_packet_gate", {}).get("status") == "pass"
            ),
            "private_review_receipt_contract_ready": (
                checks_by_name(report).get("private_review_receipt_contract_gate", {}).get("status") == "pass"
            ),
            "private_review_receipt_template_ready": (
                checks_by_name(report).get("private_review_receipt_template_gate", {}).get("status") == "pass"
            ),
            "private_review_receipt_validation_ready": (
                checks_by_name(report).get("private_review_receipt_validation_gate", {}).get("status") == "pass"
            ),
            "operator_private_review_receipt_status_ready": (
                checks_by_name(report).get("operator_private_review_receipt_status_gate", {}).get("status") == "pass"
            ),
            "armosphera_pilot_period_recommendation_ready": (
                checks_by_name(report).get("armosphera_pilot_period_recommendation_gate", {}).get("status") == "pass"
            ),
            "hayhashvapah_github_live_discovery_ready": (
                checks_by_name(report).get("hayhashvapah_github_live_discovery_gate", {}).get("status") == "pass"
            ),
            "hayhashvapah_contract_review_request_ready": (
                checks_by_name(report).get("hayhashvapah_contract_review_request_gate", {}).get("status") == "pass"
            ),
            "chart_a1_public_parity_ready": (
                checks_by_name(report).get("chart_a1_public_parity_gate", {}).get("status") == "pass"
            ),
            "tax_einvoice_a1_public_parity_ready": (
                checks_by_name(report).get("tax_einvoice_a1_public_parity_gate", {}).get("status") == "pass"
            ),
            **consumer_proof_summary_fields(consumer_snapshot),
            "upstream_19_synced": bool((report.get("git") or {}).get("synchronized_with_remote_19")),
            "production_ready": development_ready and not blockers,
        },
        "requirements": requirements,
        "remaining_blockers": blockers,
        "failures": failures,
        "external_consumer_proof_snapshot": consumer_snapshot,
        "recommended_answers": question_answers(report),
        "next_actions": [
            "Obtain licensed accountant/CPA chart approval or keep chart development-only.",
            "Obtain CPA/SRC approval for tax mappings, e-invoice schema/provider scope, and filing/submission policy.",
            "Export canonical Armosphera LLC trial-balance and general-ledger files, then run private preflight and guarded import review.",
            "Use the remaining-blocker private review runbook, private evidence workspace bootstrap, placement packet, receipt contract, blank receipt template, and receipt validator to route all private evidence through the right no-write commands, private drop zones, Odoo review surfaces, and aggregate-only public receipt fields.",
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
        f"Private review runbook ready: `{str(summary['private_review_runbook_ready']).lower()}`",
        f"Private evidence workspace manifest ready: `{str(summary['private_evidence_workspace_manifest_ready']).lower()}`",
        f"Private evidence workspace bootstrap ready: `{str(summary['private_evidence_workspace_bootstrap_ready']).lower()}`",
        f"Private evidence placement packet ready: `{str(summary['private_evidence_placement_packet_ready']).lower()}`",
        f"Private review receipt contract ready: `{str(summary['private_review_receipt_contract_ready']).lower()}`",
        f"Private review receipt template ready: `{str(summary['private_review_receipt_template_ready']).lower()}`",
        f"Private review receipt validation ready: `{str(summary['private_review_receipt_validation_ready']).lower()}`",
        f"Odoo private review receipt status ready: `{str(summary['operator_private_review_receipt_status_ready']).lower()}`",
        f"Armosphera pilot period recommendation ready: `{str(summary['armosphera_pilot_period_recommendation_ready']).lower()}`",
        f"HayHashvapah GitHub live discovery ready: `{str(summary['hayhashvapah_github_live_discovery_ready']).lower()}`",
        f"HayHashvapah contract review request ready: `{str(summary['hayhashvapah_contract_review_request_ready']).lower()}`",
        f"Chart A1 public parity ready: `{str(summary['chart_a1_public_parity_ready']).lower()}`",
        f"Tax/e-invoice A1 public parity ready: `{str(summary['tax_einvoice_a1_public_parity_ready']).lower()}`",
        f"External consumer proof rows: `{summary['external_consumer_proof_available_count']}` available / `{summary['external_consumer_proof_row_count']}` total; development engine `{summary.get('external_consumer_proof_development_engine_available_count', 0)}`; missing rows `{summary['external_consumer_proof_missing_row_count']}`; clearable `{summary['external_consumer_proof_clearable_count']}`",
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
    consumer_snapshot = packet.get("external_consumer_proof_snapshot") or {}
    lines.extend([
        "",
        "## External Consumer Proof Snapshot",
        "",
        f"- Query OK: `{str(consumer_snapshot.get('query_ok')).lower()}`.",
        f"- Proof rows: `{consumer_snapshot.get('row_count', 0)}`; linked gates: `{consumer_snapshot.get('linked_blocker_count', 0)}`; expected/current/missing rows: `{consumer_snapshot.get('expected_row_count', 0)}` / `{consumer_snapshot.get('current_row_count', 0)}` / `{consumer_snapshot.get('missing_row_count', 0)}`.",
        f"- Available/development-engine/clearable/production-ready/unsafe: `{consumer_snapshot.get('available_count', 0)}` / `{consumer_snapshot.get('development_engine_available_count', 0)}` / `{consumer_snapshot.get('clearable_count', 0)}` / `{consumer_snapshot.get('production_ready_count', 0)}` / `{consumer_snapshot.get('unsafe_count', 0)}`.",
        "",
        "| Proof | Gate | Consumer | Status | Dev Engine | Expected | Current | Missing | Clearable |",
        "| --- | --- | --- | --- | --- | ---: | ---: | ---: | --- |",
    ])
    for row in consumer_snapshot.get("rows") or []:
        lines.append(
            f"| `{md_escape(row.get('proof_key', ''))}` | `{md_escape(row.get('gate_name', ''))}` | "
            f"`{md_escape(row.get('consumer_key', ''))}` | `{md_escape(row.get('proof_status', ''))}` | "
            f"`{str(row.get('development_engine_proof_available')).lower()}` | "
            f"`{row.get('expected_row_count', 0)}` | `{row.get('current_row_count', 0)}` | "
            f"`{row.get('missing_row_count', 0)}` | `{str(row.get('can_clear_gate_from_proof')).lower()}` |"
        )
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
