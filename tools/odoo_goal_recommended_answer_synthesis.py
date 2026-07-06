#!/usr/bin/env python3
"""Synthesize Sam-delegated recommended answers for the Odoo Armenia goal.

This artifact collects the current recommended-answer stance across the
localization, AI/RAG, HayHashvapah, and external-finance lanes. It is deliberately
review-only: it answers planning questions on Sam's behalf where the current
research supports a recommendation, while keeping regulated approvals and
private TB/GL evidence blocked.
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


SCHEMA_VERSION = "odoo_armenia_goal_recommended_answer_synthesis.v1"
SELF_GATE = "goal_recommended_answer_synthesis_gate"
SOURCE_COUNT_EXCLUDED_GATES = (SELF_GATE,)


QUESTION_DEFINITIONS = [
    {
        "key": "odoo_base_and_latest_channel",
        "question": "Which Odoo open-source base should this development project track?",
        "recommended_answer": (
            "Track Odoo Community 19.0 in source-install form, keep the local checkout "
            "synchronized with the tracked upstream branch, and monitor the official release "
            "channel as a separate evidence gate."
        ),
        "answer_status": "development_answer_accepted",
        "evidence_gates": [
            "upstream_odoo_19_sync",
            "upstream_addons_inventory",
            "odoo_module_catalog_gate",
            "odoo_upstream_release_channel_gate",
        ],
        "residual_gate": "none",
    },
    {
        "key": "separate_updateable_localization",
        "question": "How should Armenia localization stay integrable and separately updateable?",
        "recommended_answer": (
            "Keep Odoo source unchanged and place Armenia work in separate installable "
            "custom add-ons. Synchronize by manifest/version/schema/release-snapshot gates, "
            "not by patching Odoo core."
        ),
        "answer_status": "development_answer_accepted",
        "evidence_gates": [
            "custom_module_manifests",
            "custom_module_version_alignment",
            "release_manifest_snapshot_gate",
            "reference_localization_catalog_gate",
        ],
        "residual_gate": "none",
    },
    {
        "key": "addable_module_scope",
        "question": "Which Odoo/addable-module surface should guide the Armenia module split?",
        "recommended_answer": (
            "Use the full installed Odoo 19 module inventory, product-surface catalog, and "
            "addable-module decision matrix as the baseline, then keep Armenia coverage split "
            "across chart, tax, e-invoice, AI, external finance, bank import, operator "
            "checklist, release, and demo add-ons."
        ),
        "answer_status": "development_answer_accepted",
        "evidence_gates": [
            "odoo_module_catalog_gate",
            "odoo_product_surface_catalog_gate",
            "odoo_addable_module_decision_matrix_gate",
            "github_product_research_catalog_gate",
        ],
        "residual_gate": "none",
    },
    {
        "key": "armenian_numbered_chart",
        "question": "Should the Armenian numbered Chart of Accounts replace the standard chart?",
        "recommended_answer": (
            "Use the Armenian numbered chart as the development localization default and "
            "chart-replacement baseline. Do not certify production replacement until a named "
            "Armenian accountant/CPA approves the chart source and exceptions."
        ),
        "answer_status": "review_ready_regulated_approval_blocked",
        "evidence_gates": [
            "chart_development_template_files",
            "chart_development_integrity",
            "chart_load_proof_gate",
            "chart_replacement_review_package_gate",
            "chart_a1_public_parity_gate",
            "chart_approval_recommended_answer_validation_gate",
        ],
        "residual_gate": "chart_accountant_approval_gate",
    },
    {
        "key": "ai_copilot_path",
        "question": "Should the project use paid Odoo AI or a Community RAG copilot path?",
        "recommended_answer": (
            "Use Community RAG as the primary development path because paid Odoo AI access is "
            "not available for this installation. Keep ATE-2 as the Armenian embedding model "
            "candidate and Tweeties Armenian generation as the seeded local generation candidate."
        ),
        "answer_status": "development_answer_accepted_activation_blocked",
        "evidence_gates": [
            "ai_hf_model_catalog_gate",
            "ai_bridge_fallback_catalog_gate",
            "ai_copilot_path_review_package_gate",
            "ai_copilot_path_recommended_answer_validation_gate",
            "ai_provider_policy_gate",
        ],
        "residual_gate": "ai_provider_activation_policy_before_real_model_calls",
    },
    {
        "key": "rag_source_policy",
        "question": "Which Armenian legal/accounting sources should be allowed for RAG planning?",
        "recommended_answer": (
            "Use arlis.am, petekamutner.am, datalex.am, and accountant.am as metadata-approved "
            "source candidates for planning. Rank official sources first, treat accountant.am as "
            "secondary professional context, and keep crawl/index/content storage blocked until "
            "legal, robots, storage, retention, and citation policies are approved."
        ),
        "answer_status": "metadata_only_answer_accepted_crawl_blocked",
        "evidence_gates": [
            "rag_source_policy_recommended_answer_validation_gate",
            "rag_source_approval_review_package_gate",
            "rag_source_discovery_catalog_gate",
            "ai_rag_ingestion_checklist_gate",
        ],
        "residual_gate": "legal_robots_storage_policy_before_real_ingestion",
    },
    {
        "key": "hayhashvapah_taxservice_connector",
        "question": "How should HayHashvapah MCP and taxservice.am integration proceed?",
        "recommended_answer": (
            "Treat HayHashvapah as a contract-review lane for now. Current GitHub research finds "
            "private Armosphera HayHashvapah app/API evidence and public SamStep74 lineage, but "
            "no exact standalone MCP server path. Keep MCP, API, Tax Service, credentials, "
            "certificates, signing, and live submission blocked until an exact MCP server or "
            "reviewed HTTP/API adapter contract is approved."
        ),
        "answer_status": "contract_review_ready_runtime_blocked",
        "evidence_gates": [
            "einvoice_hayhashvapah_mcp_contract_gate",
            "hayhashvapah_github_live_discovery_gate",
            "hayhashvapah_mcp_connector_catalog_gate",
            "hayhashvapah_contract_review_request_gate",
            "hayhashvapah_mcp_recommended_answer_validation_gate",
        ],
        "residual_gate": "tax_report_cpa_approval_gate",
    },
    {
        "key": "external_finance_substitute_accounting",
        "question": "How should users work without using Odoo accounting as the source of record?",
        "recommended_answer": (
            "Keep the optional external-finance lane as a source-of-record substitute: accept "
            "daily trial-balance/general-ledger exports from Armenian software, 1C, UAE, or "
            "generic CSV/XLSX sources for statements, analysis, ratios, trends, and dashboards, "
            "without posting Odoo journals or treating Odoo accounting as authoritative."
        ),
        "answer_status": "development_answer_accepted_private_data_blocked",
        "evidence_gates": [
            "external_finance_source_of_record_lane",
            "external_finance_source_adapter_catalog_gate",
            "external_finance_source_of_record_catalog_gate",
            "external_finance_reporting_blueprint_gate",
            "external_finance_daily_import_pair_readiness_gate",
            "external_finance_daily_import_adapter_queue_gate",
        ],
        "residual_gate": "external_finance_freshness_gate",
    },
    {
        "key": "armosphera_first_dataset",
        "question": "Which current first real TB/GL dataset should drive the external-finance pilot?",
        "recommended_answer": (
            "Use Armosphera LLC's trial balance and general ledger as the first real external "
            "finance dataset. Use the latest fully closed calendar month from the Armosphera "
            "pilot-period recommendation packet for the first export command, then continue "
            "with private-export receipt/preflight and daily import readiness. Keep reporting "
            "readiness blocked until current canonical TB/GL exports, checksums, balance checks, "
            "and review receipts exist."
        ),
        "answer_status": "selected_dataset_private_evidence_blocked",
        "evidence_gates": [
            "first_source_recommended_answer_validation_gate",
            "external_first_source_recommended_odoo_intake_gate",
            "external_first_source_import_review_package_gate",
            "armosphera_pilot_period_recommendation_gate",
            "external_finance_private_export_receipt_gate",
            "operator_private_review_receipt_status_gate",
            "private_review_receipt_validation_gate",
        ],
        "residual_gate": "external_finance_reporting_readiness_gate",
    },
    {
        "key": "private_evidence_and_answer_storage",
        "question": "Where should private answers, approvals, and TB/GL evidence live?",
        "recommended_answer": (
            "Keep Odoo metadata-only. Store only hashes, counts, statuses, source kind, missing "
            "or unsafe key names, and private reference pointers in Odoo; keep private evidence "
            "values, receipt values, file paths, source rows, amounts, credentials, certificates, "
            "and keys outside Odoo until a separate storage/security policy approves more."
        ),
        "answer_status": "metadata_only_answer_accepted",
        "evidence_gates": [
            "answer_body_storage_policy_recommended_answer_validation_gate",
            "remaining_blocker_evidence_intake_template_gate",
            "remaining_blocker_evidence_intake_validation_gate",
            "remaining_blocker_private_review_runbook_gate",
            "private_review_receipt_contract_gate",
            "private_review_receipt_template_gate",
            "private_review_receipt_validation_gate",
        ],
        "residual_gate": "private_receipts_and_regulated_approvals_before_gate_clearing",
    },
    {
        "key": "samstep74_armosphera_product_research",
        "question": "How should SamStep74 and Armosphera GitHub products influence Odoo localization?",
        "recommended_answer": (
            "Use SamStep74/Armosphera repositories as metadata, lineage, parity-test, and design "
            "references. Do not import external code or private app behavior directly without "
            "license, owner, security, and adapter-contract review."
        ),
        "answer_status": "development_answer_accepted_code_import_blocked",
        "evidence_gates": [
            "github_product_research_catalog_gate",
            "hayhashvapah_github_live_discovery_gate",
            "chart_a1_public_parity_gate",
            "tax_einvoice_a1_public_parity_gate",
        ],
        "residual_gate": "license_owner_security_review_before_code_or_runtime_reuse",
    },
    {
        "key": "production_go_no_go",
        "question": "Can the full Odoo Armenia objective be marked production-complete now?",
        "recommended_answer": (
            "No. The project is development-ready with synchronized proof, but production use "
            "remains blocked by accountant chart approval, CPA/SRC tax and e-invoice approval, "
            "and current Armosphera TB/GL evidence/reporting readiness."
        ),
        "answer_status": "not_complete_production_blocked",
        "evidence_gates": [
            "remaining_blocker_resolution_packet_gate",
            "objective_completion_gap_audit_gate",
            "production_cutover_rehearsal_packet_gate",
        ],
        "residual_gate": "nine_owner_gates",
    },
]


def _all_checks_by_name(report: dict) -> dict[str, dict]:
    checks = (report.get("evaluation") or {}).get("checks") or []
    return {
        check.get("name"): check
        for check in checks
        if check.get("name")
    }


def _checks_by_name(report: dict) -> dict[str, dict]:
    checks = (report.get("evaluation") or {}).get("checks") or []
    return {
        check.get("name"): check
        for check in checks
        if check.get("name") and check.get("name") not in SOURCE_COUNT_EXCLUDED_GATES
    }


def _status_counts(checks: dict[str, dict], all_checks: dict[str, dict]) -> dict:
    excluded_present = {
        name: check
        for name, check in all_checks.items()
        if name in SOURCE_COUNT_EXCLUDED_GATES
    }
    return {
        "source_count_scope": "filtered_without_self_gate",
        "source_excluded_gate_names": list(SOURCE_COUNT_EXCLUDED_GATES),
        "source_excluded_gate_count": len(SOURCE_COUNT_EXCLUDED_GATES),
        "source_excluded_present_count": len(excluded_present),
        "source_full_check_count": len(all_checks),
        "source_full_pass_count": sum(1 for check in all_checks.values() if check.get("status") == "pass"),
        "source_full_blocked_count": sum(1 for check in all_checks.values() if check.get("status") == "blocked"),
        "source_full_fail_count": sum(1 for check in all_checks.values() if check.get("status") == "fail"),
        "source_check_count": len(checks),
        "source_pass_count": sum(1 for check in checks.values() if check.get("status") == "pass"),
        "source_blocked_count": sum(1 for check in checks.values() if check.get("status") == "blocked"),
        "source_fail_count": sum(1 for check in checks.values() if check.get("status") == "fail"),
    }


def _source_overall(counts: dict) -> str:
    if counts["source_fail_count"]:
        return "failed"
    if counts["source_blocked_count"]:
        return "development_ready_blocked_by_owner_gates"
    return "ready"


def _gate_rows(definition: dict, checks: dict[str, dict]) -> list[dict]:
    rows = []
    for name in definition["evidence_gates"]:
        check = checks.get(name) or {}
        rows.append({
            "name": name,
            "status": check.get("status") or "missing",
            "detail": check.get("detail") or "",
        })
    return rows


def _safe_gate_statuses(gates: list[dict]) -> bool:
    return all(gate["status"] in {"pass", "blocked"} for gate in gates)


def _blocked_gate_names(checks: dict[str, dict]) -> list[str]:
    return sorted(name for name, check in checks.items() if check.get("status") == "blocked")


def build_synthesis(report: dict) -> dict:
    all_checks = _all_checks_by_name(report)
    checks = _checks_by_name(report)
    status_counts = _status_counts(checks, all_checks)
    blocked = _blocked_gate_names(checks)
    consumer_snapshot = external_consumer_proof_snapshot(report)
    questions = []
    for sequence, definition in enumerate(QUESTION_DEFINITIONS, start=1):
        gates = _gate_rows(definition, checks)
        questions.append({
            "sequence": sequence,
            **definition,
            "recommended_answer_filled": bool(definition["recommended_answer"].strip()),
            "evidence_gate_count": len(gates),
            "evidence_pass_count": sum(1 for gate in gates if gate["status"] == "pass"),
            "evidence_blocked_count": sum(1 for gate in gates if gate["status"] == "blocked"),
            "evidence_missing_count": sum(1 for gate in gates if gate["status"] == "missing"),
            "evidence_gates": gates,
            "safe_evidence_statuses": _safe_gate_statuses(gates),
        })
    production_blocked = [
        row for row in questions
        if row["answer_status"] in {
            "review_ready_regulated_approval_blocked",
            "development_answer_accepted_private_data_blocked",
            "selected_dataset_private_evidence_blocked",
            "not_complete_production_blocked",
        }
    ]
    runtime_blocked = [
        row for row in questions
        if "blocked" in row["answer_status"] and row not in production_blocked
    ]
    summary = {
        "question_count": len(questions),
        "answered_question_count": sum(1 for row in questions if row["recommended_answer_filled"]),
        "development_answer_count": sum(1 for row in questions if "accepted" in row["answer_status"]),
        "runtime_or_policy_blocked_question_count": len(runtime_blocked),
        "production_blocked_question_count": len(production_blocked),
        "safe_evidence_question_count": sum(1 for row in questions if row["safe_evidence_statuses"]),
        "missing_evidence_gate_count": sum(row["evidence_missing_count"] for row in questions),
        "active_production_blocker_count": len(blocked),
        "active_production_blockers": blocked,
        **consumer_proof_summary_fields(consumer_snapshot),
        **status_counts,
    }
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_sync_generated_at": report.get("generated_at") or "",
        "source_sync_overall": _source_overall(status_counts),
        "synthesis_status": (
            "development_ready_recommended_answers_recorded_production_blocked"
            if blocked else "recommended_answers_recorded_ready_for_final_review"
        ),
        "summary": summary,
        "questions": questions,
        "external_consumer_proof_snapshot": consumer_snapshot,
        "source_artifacts": [
            "docs/odoo-armenia-sync-check-latest.json",
            "docs/odoo-armenia-remaining-blocker-resolution-packet-latest.json",
            "docs/odoo-armenia-operator-evidence-bundle-recommended-latest.json",
            "docs/odoo-armenia-chart-approval-recommended-answer-validation-latest.json",
            "docs/odoo-armenia-tax-einvoice-recommended-answer-validation-latest.json",
            "docs/odoo-armenia-ai-copilot-path-recommended-answer-validation-latest.json",
            "docs/odoo-armenia-rag-source-policy-recommended-answer-validation-latest.json",
            "docs/odoo-armenia-hayhashvapah-mcp-recommended-answer-validation-latest.json",
            "docs/odoo-armenia-hayhashvapah-contract-review-request-latest.json",
            "docs/odoo-armenia-first-source-recommended-answer-validation-latest.json",
            "docs/odoo-armenia-armosphera-pilot-period-recommendation-latest.json",
            "docs/odoo-armenia-answer-body-storage-policy-recommended-answer-validation-latest.json",
        ],
        "safety": {
            "read_only": True,
            "metadata_only": True,
            "contains_recommended_answer_values": True,
            "stores_private_evidence": False,
            "stores_private_receipt_values": False,
            "stores_source_rows": False,
            "stores_amounts": False,
            "stores_credentials": False,
            "stores_certificates": False,
            "stores_private_keys": False,
            "creates_odoo_records": False,
            "clears_owner_gates": False,
            "approves_chart": False,
            "approves_tax_mapping": False,
            "imports_files": False,
            "posts_journals": False,
            "files_tax_returns": False,
            "signs_or_submits_einvoices": False,
            "calls_taxservice": False,
            "calls_external_services": False,
            "crawls_sources": False,
            "indexes_sources": False,
            "calls_ai_models": False,
            "production_ready": False,
        },
    }


def comparable(packet: dict) -> dict:
    result = dict(packet or {})
    result.pop("generated_at", None)
    result.pop("source_sync_generated_at", None)
    summary = dict(result.get("summary") or {})
    # These counts can move by one when this artifact's own checker gate is added.
    for key in (
        "source_check_count",
        "source_pass_count",
        "source_blocked_count",
        "source_fail_count",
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
        "# Odoo Armenia Goal Recommended Answer Synthesis",
        "",
        f"Generated: `{packet['generated_at']}`",
        f"Schema: `{packet['schema']}`",
        f"Synthesis status: `{packet['synthesis_status']}`",
        f"Source sync overall: `{packet['source_sync_overall']}`",
        f"Questions answered: `{summary['answered_question_count']}` / `{summary['question_count']}`",
        f"Questions with safe evidence statuses: `{summary['safe_evidence_question_count']}` / `{summary['question_count']}`",
        f"Active production blockers: `{summary['active_production_blocker_count']}`",
        f"External consumer proof rows: `{summary['external_consumer_proof_available_count']}` available / `{summary['external_consumer_proof_row_count']}` total; development engine `{summary.get('external_consumer_proof_development_engine_available_count', 0)}`; missing rows `{summary['external_consumer_proof_missing_row_count']}`; clearable `{summary['external_consumer_proof_clearable_count']}`",
        f"Source gates ({summary['source_count_scope']}): `{summary['source_pass_count']}` pass, `{summary['source_blocked_count']}` blocked, `{summary['source_fail_count']}` failed, `{summary['source_check_count']}` total",
        f"Full input sync gates: `{summary['source_full_pass_count']}` pass, `{summary['source_full_blocked_count']}` blocked, `{summary['source_full_fail_count']}` failed, `{summary['source_full_check_count']}` total",
        f"Excluded volatile gates: `{summary['source_excluded_present_count']}` present / `{summary['source_excluded_gate_count']}` expected (`{', '.join(summary['source_excluded_gate_names'])}`)",
        "",
        "## Recommended Answers",
        "",
        "| # | Question | Recommended Answer | Status | Residual Gate | Evidence |",
        "| ---: | --- | --- | --- | --- | --- |",
    ]
    for row in packet["questions"]:
        gate_summary = ", ".join(f"{gate['name']}={gate['status']}" for gate in row["evidence_gates"])
        lines.append(
            f"| {row['sequence']} | {md_escape(row['question'])} | "
            f"{md_escape(row['recommended_answer'])} | `{row['answer_status']}` | "
            f"`{row['residual_gate']}` | {md_escape(gate_summary)} |"
        )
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
        "## Active Production Blockers",
        "",
    ])
    for blocker in summary["active_production_blockers"]:
        lines.append(f"- `{blocker}`")
    lines.extend([
        "",
        "## Safety",
        "",
        "- Review-only synthesis of recommended answers.",
        "- Does not store private evidence, source rows, amounts, credentials, certificates, or private keys.",
        "- Does not create Odoo records, clear owner gates, approve chart/tax mappings, import files, post journals, file returns, sign/submit e-invoices, crawl/index sources, call Tax Service, call external systems, or call AI models.",
        "- Does not mark production ready.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sync-json", type=Path, default=Path("docs/odoo-armenia-sync-check-latest.json"))
    parser.add_argument("--json-out", type=Path, default=Path("docs/odoo-armenia-goal-recommended-answer-synthesis-latest.json"))
    parser.add_argument("--markdown-out", type=Path, default=Path("docs/odoo-armenia-goal-recommended-answer-synthesis-latest.md"))
    args = parser.parse_args()

    report = json.loads(args.sync_json.read_text(encoding="utf-8"))
    packet = build_synthesis(report)
    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(json.dumps(packet, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    markdown = render_markdown(packet)
    args.markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
