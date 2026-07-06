#!/usr/bin/env python3
"""Build a read-only production cutover rehearsal packet for Odoo Armenia.

The packet turns the current development-ready evidence into an exact
post-approval activation sequence. It is a rehearsal artifact only: it cannot
approve chart/tax evidence, import private TB/GL files, clear gates, create
records, post journals, file returns, submit e-invoices, call Tax Service, crawl
RAG sources, or call AI models.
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


SCHEMA_VERSION = "odoo_armenia_production_cutover_rehearsal_packet.v1"
DEFAULT_SYNC_JSON = Path("docs/odoo-armenia-sync-check-latest.json")
SELF_GATE = "production_cutover_rehearsal_packet_gate"
VOLATILE_COMPLETION_GATES = (
    "objective_completion_gap_audit_gate",
    SELF_GATE,
    "goal_recommended_answer_synthesis_gate",
)
OBJECTIVE_REQUIREMENT_COUNT = 11

CHART_BLOCKERS = ("chart_accountant_approval_gate",)
TAX_BLOCKERS = ("tax_report_cpa_approval_gate",)
EXTERNAL_FINANCE_BLOCKERS = (
    "external_finance_freshness_gate",
    "external_finance_reporting_readiness_gate",
    "external_finance_statement_consumer_gate",
    "external_finance_balance_sheet_presentation_gate",
    "external_finance_analysis_metric_gate",
    "external_finance_ratio_gate",
    "external_finance_trend_gate",
)
EXPECTED_PRODUCTION_BLOCKERS = CHART_BLOCKERS + TAX_BLOCKERS + EXTERNAL_FINANCE_BLOCKERS

PUBLIC_REFRESH_COMMANDS = (
    {
        "key": "refresh_sync_check",
        "phase_key": "public_evidence_freeze",
        "kind": "safe_command",
        "command": "./tools/odoo_armenia_sync_check.py --json-out docs/odoo-armenia-sync-check-latest.json --markdown-out docs/odoo-armenia-sync-check-latest.md",
        "execute_now": True,
        "requires_private_or_regulated_evidence": False,
    },
    {
        "key": "refresh_goal_readiness_audit",
        "phase_key": "public_evidence_freeze",
        "kind": "safe_command",
        "command": "./tools/odoo_goal_readiness_audit_packet.py --sync-json docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-goal-readiness-audit-packet-latest.json --markdown-out docs/odoo-armenia-goal-readiness-audit-packet-latest.md",
        "execute_now": True,
        "requires_private_or_regulated_evidence": False,
    },
    {
        "key": "refresh_objective_completion_gap_audit",
        "phase_key": "public_evidence_freeze",
        "kind": "safe_command",
        "command": "./tools/odoo_objective_completion_gap_audit.py --sync-json docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-objective-completion-gap-audit-latest.json --markdown-out docs/odoo-armenia-objective-completion-gap-audit-latest.md",
        "execute_now": True,
        "requires_private_or_regulated_evidence": False,
    },
    {
        "key": "refresh_remaining_blocker_resolution_packet",
        "phase_key": "public_evidence_freeze",
        "kind": "safe_command",
        "command": "./tools/odoo_remaining_blocker_resolution_packet.py --sync-json docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-remaining-blocker-resolution-packet-latest.json --markdown-out docs/odoo-armenia-remaining-blocker-resolution-packet-latest.md",
        "execute_now": True,
        "requires_private_or_regulated_evidence": False,
    },
    {
        "key": "refresh_remaining_blocker_intake_template",
        "phase_key": "public_evidence_freeze",
        "kind": "safe_command",
        "command": "./tools/odoo_remaining_blocker_evidence_intake_template.py --packet-json docs/odoo-armenia-remaining-blocker-resolution-packet-latest.json --json-out docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.json --markdown-out docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.md",
        "execute_now": True,
        "requires_private_or_regulated_evidence": False,
    },
    {
        "key": "refresh_remaining_blocker_intake_validation",
        "phase_key": "public_evidence_freeze",
        "kind": "safe_command",
        "command": "./tools/odoo_remaining_blocker_evidence_intake_validate.py --intake-json docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.json --json-out docs/odoo-armenia-remaining-blocker-evidence-intake-validation-latest.json --markdown-out docs/odoo-armenia-remaining-blocker-evidence-intake-validation-latest.md",
        "execute_now": True,
        "requires_private_or_regulated_evidence": False,
    },
    {
        "key": "refresh_remaining_blocker_private_review_runbook",
        "phase_key": "public_evidence_freeze",
        "kind": "safe_command",
        "command": "./tools/odoo_remaining_blocker_private_review_runbook.py --packet-json docs/odoo-armenia-remaining-blocker-resolution-packet-latest.json --intake-json docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.json --validation-json docs/odoo-armenia-remaining-blocker-evidence-intake-validation-latest.json --json-out docs/odoo-armenia-remaining-blocker-private-review-runbook-latest.json --markdown-out docs/odoo-armenia-remaining-blocker-private-review-runbook-latest.md",
        "execute_now": True,
        "requires_private_or_regulated_evidence": False,
    },
    {
        "key": "refresh_private_evidence_workspace_manifest",
        "phase_key": "public_evidence_freeze",
        "kind": "safe_command",
        "command": "./tools/odoo_private_evidence_workspace_manifest.py --json-out docs/odoo-armenia-private-evidence-workspace-manifest-latest.json --markdown-out docs/odoo-armenia-private-evidence-workspace-manifest-latest.md",
        "execute_now": True,
        "requires_private_or_regulated_evidence": False,
    },
    {
        "key": "refresh_private_evidence_workspace_bootstrap",
        "phase_key": "public_evidence_freeze",
        "kind": "safe_command",
        "command": "./tools/odoo_private_evidence_workspace_bootstrap.py --json-out docs/odoo-armenia-private-evidence-workspace-bootstrap-latest.json --markdown-out docs/odoo-armenia-private-evidence-workspace-bootstrap-latest.md",
        "execute_now": True,
        "requires_private_or_regulated_evidence": False,
    },
    {
        "key": "refresh_private_evidence_placement_packet",
        "phase_key": "public_evidence_freeze",
        "kind": "safe_command",
        "command": "./tools/odoo_private_evidence_placement_packet.py --json-out docs/odoo-armenia-private-evidence-placement-packet-latest.json --markdown-out docs/odoo-armenia-private-evidence-placement-packet-latest.md",
        "execute_now": True,
        "requires_private_or_regulated_evidence": False,
    },
    {
        "key": "refresh_private_review_receipt_contract",
        "phase_key": "public_evidence_freeze",
        "kind": "safe_command",
        "command": "./tools/odoo_private_review_receipt_contract.py --json-out docs/odoo-armenia-private-review-receipt-contract-latest.json --markdown-out docs/odoo-armenia-private-review-receipt-contract-latest.md",
        "execute_now": True,
        "requires_private_or_regulated_evidence": False,
    },
    {
        "key": "refresh_private_review_receipt_template",
        "phase_key": "public_evidence_freeze",
        "kind": "safe_command",
        "command": "./tools/odoo_private_review_receipt_template.py --json-out docs/odoo-armenia-private-review-receipt-template-latest.json --markdown-out docs/odoo-armenia-private-review-receipt-template-latest.md",
        "execute_now": True,
        "requires_private_or_regulated_evidence": False,
    },
    {
        "key": "refresh_private_review_receipt_validation",
        "phase_key": "public_evidence_freeze",
        "kind": "safe_command",
        "command": "./tools/odoo_private_review_receipt_validate.py --json-out docs/odoo-armenia-private-review-receipt-validation-latest.json --markdown-out docs/odoo-armenia-private-review-receipt-validation-latest.md",
        "execute_now": True,
        "requires_private_or_regulated_evidence": False,
    },
    {
        "key": "refresh_production_cutover_rehearsal",
        "phase_key": "public_evidence_freeze",
        "kind": "safe_command",
        "command": "./tools/odoo_production_cutover_rehearsal_packet.py --sync-json docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-production-cutover-rehearsal-latest.json --markdown-out docs/odoo-armenia-production-cutover-rehearsal-latest.md",
        "execute_now": True,
        "requires_private_or_regulated_evidence": False,
    },
)

POST_APPROVAL_ACTIONS = (
    {
        "key": "chart_source_import_review",
        "phase_key": "accountant_chart_activation_review",
        "kind": "odoo_action",
        "command": "Odoo UI: Armenia Chart Review > Import Chart Source, then Run Chart Load Proof in a non-production review database.",
        "execute_now": False,
        "requires_private_or_regulated_evidence": True,
    },
    {
        "key": "chart_replacement_apply_review",
        "phase_key": "accountant_chart_activation_review",
        "kind": "operator_action",
        "command": "Replace the draft chart source only after signed accountant/CPA approval, source checksum capture, and a passing chart-load proof.",
        "execute_now": False,
        "requires_private_or_regulated_evidence": True,
    },
    {
        "key": "tax_einvoice_mapping_review",
        "phase_key": "cpa_src_tax_einvoice_review",
        "kind": "odoo_action",
        "command": "Odoo UI: Armenia Chart Review > Tax Report Mappings and Armenia E-Invoice review menus; approve mappings only after CPA/SRC evidence is attached outside public docs.",
        "execute_now": False,
        "requires_private_or_regulated_evidence": True,
    },
    {
        "key": "taxservice_hayhashvapah_sandbox_review",
        "phase_key": "cpa_src_tax_einvoice_review",
        "kind": "operator_action",
        "command": "Use docs/odoo-armenia-hayhashvapah-contract-review-request-latest.md as the review intake, then approve the exact HayHashvapah MCP or HTTP/API adapter contract, sandbox scope, credential custody, certificate custody, and live-submission approval before enabling any runtime connector.",
        "execute_now": False,
        "requires_private_or_regulated_evidence": True,
    },
    {
        "key": "armosphera_private_preflight_after_exports",
        "phase_key": "private_armosphera_tb_gl_preflight",
        "kind": "private_command_template",
        "command": "Use docs/odoo-armenia-armosphera-pilot-period-recommendation-latest.md for the recommended closed period, then run explicit paths: ./tools/odoo_armosphera_private_export_preflight.py --trial-balance-file \"$PRIVATE_TB_CSV\" --general-ledger-file \"$PRIVATE_GL_CSV\" --period-start \"$PERIOD_START\" --period-end \"$PERIOD_END\" --json-out private/armosphera-llc-tb-gl/private-preflight-latest.json --markdown-out private/armosphera-llc-tb-gl/private-preflight-latest.md; auto-detect when exactly one canonical TB and GL file are in the private drop zone: ./tools/odoo_armosphera_private_export_preflight.py --auto-detect-private-pair --period-start \"$PERIOD_START\" --period-end \"$PERIOD_END\" --json-out private/armosphera-llc-tb-gl/private-preflight-latest.json --markdown-out private/armosphera-llc-tb-gl/private-preflight-latest.md",
        "execute_now": False,
        "requires_private_or_regulated_evidence": True,
    },
    {
        "key": "odoo_pair_preflight_receipt_review",
        "phase_key": "private_armosphera_tb_gl_preflight",
        "kind": "odoo_action",
        "command": "Odoo UI: External Finance > Private Export Receipts > Preflight TB/GL Pair; store only aggregate count/status receipt fields.",
        "execute_now": False,
        "requires_private_or_regulated_evidence": True,
    },
    {
        "key": "guarded_pair_import_review",
        "phase_key": "private_armosphera_tb_gl_preflight",
        "kind": "odoo_action",
        "command": "Odoo UI: External Finance > Private Export Receipts > Import TB/GL Pair for Review; create draft review batches only, with no confirmed publication and no journal posting.",
        "execute_now": False,
        "requires_private_or_regulated_evidence": True,
    },
    {
        "key": "publish_external_source_summaries",
        "phase_key": "private_armosphera_tb_gl_preflight",
        "kind": "odoo_action",
        "command": "After private review approval, publish source-of-record summaries for statements, analysis, ratios, trends, and dashboard consumers without creating Odoo accounting moves.",
        "execute_now": False,
        "requires_private_or_regulated_evidence": True,
    },
    {
        "key": "rag_ai_policy_activation_review",
        "phase_key": "community_rag_policy_review",
        "kind": "operator_action",
        "command": "Before any Community RAG activation, approve source terms, robots/crawl scope, storage policy, provider/model policy, and no-private-data guardrails.",
        "execute_now": False,
        "requires_private_or_regulated_evidence": True,
    },
    {
        "key": "final_sync_after_private_review",
        "phase_key": "final_completion_audit",
        "kind": "safe_command_after_evidence",
        "command": "./tools/odoo_armenia_sync_check.py --json-out docs/odoo-armenia-sync-check-latest.json --markdown-out docs/odoo-armenia-sync-check-latest.md",
        "execute_now": False,
        "requires_private_or_regulated_evidence": True,
    },
    {
        "key": "final_objective_completion_audit",
        "phase_key": "final_completion_audit",
        "kind": "safe_command_after_evidence",
        "command": "./tools/odoo_objective_completion_gap_audit.py --sync-json docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-objective-completion-gap-audit-latest.json --markdown-out docs/odoo-armenia-objective-completion-gap-audit-latest.md",
        "execute_now": False,
        "requires_private_or_regulated_evidence": True,
    },
)

NEGATIVE_CONTROLS = (
    "Do not apply or replace the production chart source until licensed accountant/CPA approval and a passing non-production chart-load proof exist.",
    "Do not create production accounts, taxes, account moves, or journal entries from the draft chart or cutover rehearsal.",
    "Do not approve tax mappings, file returns, sign invoices, submit invoices, or call Tax Service/HayHashvapah runtime connectors until CPA/SRC evidence and live-scope approval exist.",
    "Do not store credentials, certificates, private keys, private file paths, private file names, source-row values, totals, partner names, or private hashes in public docs or git.",
    "Do not treat management-balance workbooks, bank statements, or stale local files as canonical Armosphera trial-balance/general-ledger exports.",
    "Do not publish statements, analysis, ratios, trends, or dashboard source-of-record results until current reviewed TB/GL summaries exist for the same closed period.",
    "Do not let the external-finance import lane post Odoo journals; it remains a source-of-record reporting lane only.",
    "Do not crawl, index, embed, store source content, or call AI models for accountant.am, arlis.am, datalex.am, or petekamutner.am until source/provider policy approval is complete.",
    "Do not copy private SamStep74/Armosphera code into Odoo without license, owner, security, and integration-contract review.",
    "Do not mark the original project goal complete until the final sync check has zero failed gates and zero blocked gates.",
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


def gate_snapshot(report: dict, gate_names: tuple[str, ...]) -> list[dict]:
    by_name = checks_by_name(report)
    rows = []
    for name in gate_names:
        check = by_name.get(name) or {}
        rows.append({
            "name": name,
            "status": check.get("status", "missing"),
            "detail": check.get("detail", "gate missing from sync report"),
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


def evidence_bundles(report: dict) -> list[dict]:
    consumer_snapshot = external_consumer_proof_snapshot(report, include_rows=False)
    return [
        {
            "key": "accountant_chart_approval_bundle",
            "label": "Accountant chart approval bundle",
            "blocked_gates": gate_snapshot(report, CHART_BLOCKERS),
            "required_evidence": [
                "signed accountant/CPA approval for production chart replacement",
                "approved chart source CSV/template reference and checksum",
                "reviewer identity/licence or firm reference",
                "approval date and scope",
                "non-production chart-load proof after applying the approved source",
            ],
            "odoo_surfaces": [
                "Armenia Chart Review > Import Chart Source",
                "Armenia Chart Review > Run Chart Load Proof",
                "Armenia Chart Review > Chart Replacement Checklist",
                "Armenia Chart Review > Chart Approval Packets",
            ],
            "can_be_supplied_by_delegated_recommendation": False,
        },
        {
            "key": "cpa_src_tax_einvoice_approval_bundle",
            "label": "CPA/SRC tax and e-invoice approval bundle",
            "blocked_gates": gate_snapshot(report, TAX_BLOCKERS),
            "required_evidence": [
                "CPA-approved tax mapping and return-line review",
                "SRC or authorized provider sandbox scope",
                "credential, certificate, and signing custody policy",
                "HayHashvapah MCP or HTTP/API adapter contract review matched to the contract-review request packet",
                "explicit live filing/submission approval for the pilot company and period",
            ],
            "odoo_surfaces": [
                "Armenia Chart Review > Tax Report Mappings",
                "Armenia Tax > DRAFT tax return wizards and reports",
                "Armenia E-Invoice > HayHashvapah MCP Tool Contracts",
                "Armenia E-Invoice > API Adapter Candidates",
                "Armenia E-Invoice > Answer Previews",
            ],
            "can_be_supplied_by_delegated_recommendation": False,
        },
        {
            "key": "armosphera_current_tb_gl_bundle",
            "label": "Armosphera current TB/GL bundle",
            "blocked_gates": gate_snapshot(report, EXTERNAL_FINANCE_BLOCKERS),
            "consumer_proof_summary": {
                "query_ok": bool(consumer_snapshot.get("query_ok")),
                "row_count": consumer_snapshot.get("row_count", 0),
                "linked_blocker_count": consumer_snapshot.get("linked_blocker_count", 0),
                "expected_row_count": consumer_snapshot.get("expected_row_count", 0),
                "current_row_count": consumer_snapshot.get("current_row_count", 0),
                "missing_row_count": consumer_snapshot.get("missing_row_count", 0),
                "available_count": consumer_snapshot.get("available_count", 0),
                "development_engine_available_count": consumer_snapshot.get(
                    "development_engine_available_count", 0
                ),
                "clearable_count": consumer_snapshot.get("clearable_count", 0),
                "production_ready_count": consumer_snapshot.get("production_ready_count", 0),
                "unsafe_count": consumer_snapshot.get("unsafe_count", 0),
            },
            "required_evidence": [
                "current closed-period canonical trial-balance CSV",
                "current closed-period canonical general-ledger CSV",
                "private preflight aggregate JSON with headers and bounded sample status only",
                "Odoo pair-preflight aggregate receipt",
                "guarded import-review batch approval and published source-of-record summaries",
            ],
            "odoo_surfaces": [
                "External Finance > Canonical Export Requests",
                "External Finance > Private Export Receipts",
                "External Finance > Private Export File Requests",
                "External Finance > Daily TB/GL Pair Readiness",
                "External Finance > paired TB/GL import-for-review wizard",
            ],
            "can_be_supplied_by_delegated_recommendation": False,
        },
    ]


def phase_rows(report: dict) -> list[dict]:
    return [
        {
            "phase_key": "public_evidence_freeze",
            "label": "Freeze and refresh public evidence",
            "status": "safe_to_rehearse_now",
            "blocked_by": [],
            "goal": "Regenerate public, no-private-data evidence so the post-approval work starts from a current baseline.",
            "exit_criteria": [
                "sync check has zero failed gates",
                "goal readiness audit, objective gap audit, blocker packets, and this rehearsal packet match disk",
            ],
            "can_execute_now": True,
        },
        {
            "phase_key": "accountant_chart_activation_review",
            "label": "Accountant-approved chart activation review",
            "status": "blocked_until_accountant_approval",
            "blocked_by": list(CHART_BLOCKERS),
            "goal": "Apply only the approved Armenian numbered chart source in non-production review first, then refresh chart proof.",
            "exit_criteria": [
                "accountant approval bundle is complete",
                "approved chart source checksum is recorded outside public docs",
                "chart-load proof passes after approved source review",
                "chart_accountant_approval_gate clears through the normal sync checker",
            ],
            "can_execute_now": False,
        },
        {
            "phase_key": "cpa_src_tax_einvoice_review",
            "label": "CPA/SRC tax and e-invoice review",
            "status": "blocked_until_cpa_src_approval",
            "blocked_by": list(TAX_BLOCKERS),
            "goal": "Approve tax mappings and connector scope only after CPA/SRC review, sandbox scope, and credential/certificate custody are documented.",
            "exit_criteria": [
                "tax mapping and e-invoice review evidence is complete",
                "HayHashvapah MCP or HTTP/API adapter contract is approved",
                "Tax Service sandbox/live-scope policy is approved",
                "tax_report_cpa_approval_gate clears through the normal sync checker",
            ],
            "can_execute_now": False,
        },
        {
            "phase_key": "private_armosphera_tb_gl_preflight",
            "label": "Private Armosphera TB/GL preflight and import review",
            "status": "blocked_until_current_private_tb_gl_pair",
            "blocked_by": list(EXTERNAL_FINANCE_BLOCKERS),
            "goal": "Use current canonical Armosphera trial-balance and general-ledger exports to publish no-posting source-of-record summaries.",
            "exit_criteria": [
                "private TB and GL exports are present outside git",
                "private preflight and Odoo pair-preflight receipts are ready",
                "draft import-review batches are reviewed and published as source-of-record summaries",
                "all seven external_finance_* gates clear through the normal sync checker",
            ],
            "can_execute_now": False,
        },
        {
            "phase_key": "community_rag_policy_review",
            "label": "Community RAG policy activation review",
            "status": "optional_policy_gated_activation",
            "blocked_by": [],
            "goal": "Keep ATE-2/Hugging Face Community RAG as the primary copilot path, but activate it only after source/provider policy approval.",
            "exit_criteria": [
                "source crawl/index/storage policy is approved",
                "model/provider policy is approved",
                "private-data guardrails are proven before any live copilot call",
            ],
            "can_execute_now": False,
        },
        {
            "phase_key": "final_completion_audit",
            "label": "Final sync and completion audit",
            "status": "blocked_until_all_prior_gates_clear",
            "blocked_by": list(EXPECTED_PRODUCTION_BLOCKERS),
            "goal": "Regenerate the full sync and objective audit after all approval/private-data evidence has been processed.",
            "exit_criteria": [
                "sync check has zero failed gates",
                "sync check has zero blocked gates",
                "objective completion gap audit says the original goal can be marked complete",
            ],
            "can_execute_now": False,
        },
    ]


def build_packet(report: dict) -> dict:
    source = source_summary(report)
    consumer_snapshot = external_consumer_proof_snapshot(report)
    expected_blocker_rows = gate_snapshot(report, EXPECTED_PRODUCTION_BLOCKERS)
    active_blockers = [
        row["name"]
        for row in expected_blocker_rows
        if row["status"] == "blocked"
    ]
    failures = [
        {
            "name": check.get("name", ""),
            "status": check.get("status", ""),
            "detail": check.get("detail", ""),
        }
        for check in check_rows(report)
        if check.get("status") == "fail"
    ]
    bundles = evidence_bundles(report)
    phases = phase_rows(report)
    command_sequence = list(PUBLIC_REFRESH_COMMANDS) + list(POST_APPROVAL_ACTIONS)
    production_ready = not active_blockers and not failures and source["source_blocked_count"] == 0
    rehearsal_status = "ready_for_post_approval_rehearsal"
    production_status = "blocked_pending_accountant_cpa_and_current_armosphera_tb_gl"
    if failures:
        rehearsal_status = "blocked_pending_sync_failures"
        production_status = "blocked_pending_sync_failures"
    elif production_ready:
        rehearsal_status = "ready_for_final_completion_audit"
        production_status = "ready_for_completion_audit"
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_sync_generated_at": report.get("generated_at", ""),
        "source_sync_overall": source_overall(source),
        "rehearsal_status": rehearsal_status,
        "production_status": production_status,
        "summary": {
            "requirement_count": OBJECTIVE_REQUIREMENT_COUNT,
            "active_blocker_count": len(active_blockers),
            "active_blockers": active_blockers,
            "expected_production_blocker_count": len(EXPECTED_PRODUCTION_BLOCKERS),
            "evidence_bundle_count": len(bundles),
            "phase_count": len(phases),
            "command_template_count": len(command_sequence),
            "safe_command_execute_now_count": sum(1 for item in command_sequence if item["execute_now"]),
            "post_approval_action_count": sum(1 for item in command_sequence if not item["execute_now"]),
            "negative_control_count": len(NEGATIVE_CONTROLS),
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
            "sync_failure_count": len(failures),
            **consumer_proof_summary_fields(consumer_snapshot),
            "can_execute_cutover_now": production_ready,
            "can_clear_gates_from_rehearsal": False,
            "production_ready": production_ready,
        },
        "preconditions": bundles,
        "external_consumer_proof_snapshot": consumer_snapshot,
        "phases": phases,
        "command_sequence": command_sequence,
        "negative_controls": list(NEGATIVE_CONTROLS),
        "failures": failures,
        "cutover_decision": {
            "can_execute_cutover_now": production_ready,
            "can_clear_gates_from_rehearsal": False,
            "reason": (
                "All blocker gates are clear; run the final completion audit."
                if production_ready
                else (
                    "Cutover cannot run from this packet because accountant/CPA approvals and "
                    "current Armosphera TB/GL evidence are still required; the external consumer "
                    f"proof snapshot has {consumer_snapshot.get('available_count', 0)} available / "
                    f"{consumer_snapshot.get('row_count', 0)} total rows and "
                    f"{consumer_snapshot.get('missing_row_count', 0)} missing."
                )
            ),
        },
        "safety": {
            "read_only": True,
            "filesystem_only": True,
            "metadata_only": True,
            "command_templates_only": True,
            "connects_to_odoo": False,
            "stores_filled_evidence": False,
            "stores_private_file_paths": False,
            "stores_private_file_names": False,
            "stores_source_rows": False,
            "stores_credentials": False,
            "stores_certificates": False,
            "stores_private_keys": False,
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
            "crawls_or_indexes_sources": False,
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
        "# Odoo Armenia Production Cutover Rehearsal Packet",
        "",
        f"Generated: `{packet['generated_at']}`",
        f"Schema: `{packet['schema']}`",
        f"Rehearsal status: `{packet['rehearsal_status']}`",
        f"Production status: `{packet['production_status']}`",
        f"Source sync overall: `{packet['source_sync_overall']}`",
        f"Requirements: `{summary['requirement_count']}`",
        f"Active blockers: `{summary['active_blocker_count']}` / `{summary['expected_production_blocker_count']}`",
        f"Evidence bundles: `{summary['evidence_bundle_count']}`",
        f"Phases: `{summary['phase_count']}`",
        f"Commands/actions: `{summary['command_template_count']}` (`{summary['safe_command_execute_now_count']}` safe public refresh, `{summary['post_approval_action_count']}` post-approval)",
        f"Negative controls: `{summary['negative_control_count']}`",
        f"Source gates ({summary['source_count_scope']}): `{summary['source_pass_count']}` pass, `{summary['source_blocked_count']}` blocked, `{summary['source_fail_count']}` failed, `{summary['source_check_count']}` total",
        f"Full input sync gates: `{summary['source_full_pass_count']}` pass, `{summary['source_full_blocked_count']}` blocked, `{summary['source_full_fail_count']}` failed, `{summary['source_full_check_count']}` total",
        f"Excluded volatile gates: `{summary['source_excluded_present_count']}` present / `{summary['source_excluded_gate_count']}` expected (`{', '.join(summary['source_excluded_gate_names'])}`)",
        f"External consumer proof rows: `{summary['external_consumer_proof_available_count']}` available / `{summary['external_consumer_proof_row_count']}` total; development engine `{summary.get('external_consumer_proof_development_engine_available_count', 0)}`; missing rows `{summary['external_consumer_proof_missing_row_count']}`; clearable `{summary['external_consumer_proof_clearable_count']}`",
        f"Can execute cutover now: `{str(packet['cutover_decision']['can_execute_cutover_now']).lower()}`",
        f"Can clear gates from rehearsal: `{str(packet['cutover_decision']['can_clear_gates_from_rehearsal']).lower()}`",
        f"Decision: {packet['cutover_decision']['reason']}",
        "",
        "## Preconditions",
        "",
        "| Bundle | Gates | Evidence Items | Can Delegated Recommendation Supply It |",
        "| --- | ---: | ---: | --- |",
    ]
    for bundle in packet["preconditions"]:
        gates = len(bundle["blocked_gates"])
        evidence = len(bundle["required_evidence"])
        proof = bundle.get("consumer_proof_summary") or {}
        proof_note = ""
        if proof:
            proof_note = (
                f" Proof rows: {proof.get('available_count', 0)}/"
                f"{proof.get('row_count', 0)} available; "
                "development engine "
                f"{proof.get('development_engine_available_count', proof.get('external_consumer_proof_development_engine_available_count', 0))}; "
                f"missing {proof.get('missing_row_count', 0)}."
            )
        lines.append(
            f"| {md_escape(bundle['label'])} | `{gates}` | `{evidence}` | "
            f"`{str(bundle['can_be_supplied_by_delegated_recommendation']).lower()}`{md_escape(proof_note)} |"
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
        "## Rehearsal Phases",
        "",
        "| Phase | Status | Blockers | Can Execute Now | Exit Criteria |",
        "| --- | --- | ---: | --- | ---: |",
    ])
    for phase in packet["phases"]:
        lines.append(
            f"| {md_escape(phase['label'])} | `{phase['status']}` | "
            f"`{len(phase['blocked_by'])}` | `{str(phase['can_execute_now']).lower()}` | "
            f"`{len(phase['exit_criteria'])}` |"
        )
    lines.extend([
        "",
        "## Command And Action Sequence",
        "",
        "| Key | Phase | Kind | Execute Now | Requires Private Or Regulated Evidence | Command / Action |",
        "| --- | --- | --- | --- | --- | --- |",
    ])
    for item in packet["command_sequence"]:
        lines.append(
            f"| `{md_escape(item['key'])}` | `{md_escape(item['phase_key'])}` | `{md_escape(item['kind'])}` | "
            f"`{str(item['execute_now']).lower()}` | "
            f"`{str(item['requires_private_or_regulated_evidence']).lower()}` | "
            f"{md_escape(item['command'])} |"
        )
    lines.extend([
        "",
        "## Negative Controls",
        "",
    ])
    for control in packet["negative_controls"]:
        lines.append(f"- {control}")
    lines.extend([
        "",
        "## Safety",
        "",
        "- Read-only filesystem rehearsal over generated sync evidence.",
        "- Stores command/action templates and metadata only.",
        "- Does not connect to Odoo, import files, store private evidence, create records, create accounts, post journals, approve chart/tax mappings, file returns, sign/submit e-invoices, publish reports, call Tax Service, call external services, crawl/index sources, or call AI models.",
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
