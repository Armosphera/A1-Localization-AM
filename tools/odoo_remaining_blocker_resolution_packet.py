#!/usr/bin/env python3
"""Build an operator packet for the remaining Odoo Armenia blockers.

The packet converts the current sync-check blocked gates into exact evidence
requests. It is read-only and does not clear accountant, CPA/SRC, owner, or
private-data gates.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = "odoo_armenia_remaining_blocker_resolution_packet.v1"
DEFAULT_SYNC_JSON = Path("docs/odoo-armenia-sync-check-latest.json")
SELF_GATE = "remaining_blocker_resolution_packet_gate"
GENERATED_ARTIFACT_GATES = {
    SELF_GATE,
    "remaining_blocker_evidence_intake_template_gate",
    "remaining_blocker_evidence_intake_validation_gate",
    "remaining_blocker_private_review_runbook_gate",
    "private_evidence_workspace_manifest_gate",
    "private_evidence_workspace_bootstrap_gate",
    "private_evidence_placement_packet_gate",
    "private_review_receipt_contract_gate",
    "private_review_receipt_template_gate",
    "private_review_receipt_validation_gate",
    "goal_readiness_audit_packet_gate",
    "objective_completion_gap_audit_gate",
    "production_cutover_rehearsal_packet_gate",
    "goal_recommended_answer_synthesis_gate",
}

PUBLIC_REFRESH_ARTIFACTS = (
    "docs/odoo-armenia-sync-check-latest.json",
    "docs/odoo-armenia-sync-check-latest.md",
    "docs/odoo-armenia-goal-readiness-audit-packet-latest.json",
    "docs/odoo-armenia-goal-readiness-audit-packet-latest.md",
    "docs/odoo-armenia-remaining-blocker-resolution-packet-latest.json",
    "docs/odoo-armenia-remaining-blocker-resolution-packet-latest.md",
)

CATEGORY_META = {
    "accountant_chart_approval": {
        "label": "Accountant chart approval",
        "owner_question": "Can a licensed Armenian accountant/CPA approve the numbered Armenian Chart of Accounts for production replacement?",
        "recommended_answer": (
            "No for production today. Keep the current chart development-proven and request a signed "
            "accountant/CPA approval package before applying it as the production source chart."
        ),
        "required_private_evidence": (
            "approved chart source file or signed accountant review reference",
            "reviewer identity/licence or firm reference",
            "approval date and scope covering production chart replacement",
            "source CSV/template checksum and validation output",
            "chart-load proof after the approved source is applied in a non-production review database",
        ),
        "odoo_actions_or_views": (
            "Armenia Chart Review > Import Chart Source",
            "Armenia Chart Review > Run Chart Load Proof",
            "Armenia Chart Review > Chart Replacement Checklist",
            "Armenia Chart Review > Chart Approval Packets",
        ),
        "forbidden_until_cleared": (
            "replace the production chart source",
            "create production accounts from the unapproved chart",
            "mark chart approval packets production-ready",
            "post journals against the draft chart as production evidence",
            "clear accountant approval gates from delegated recommendations alone",
        ),
        "regulated_approval_required": True,
        "private_data_required": False,
        "can_be_answered_by_sam_delegated_recommendation": False,
    },
    "cpa_tax_einvoice_approval": {
        "label": "CPA/SRC tax and e-invoice approval",
        "owner_question": "Can a CPA/SRC reviewer approve the Armenian tax mappings, e-invoice scope, filing/submission policy, and TaxService/HayHashvapah path for production?",
        "recommended_answer": (
            "No for production today. Keep tax/e-invoice audit-only and local/dry-run until CPA/SRC "
            "approval, sandbox scope, credentials/certificate custody, and live-submission approval are supplied."
        ),
        "required_private_evidence": (
            "CPA-approved tax mapping and return-line review",
            "SRC or authorized provider sandbox approval evidence",
            "credential, certificate, and signing custody policy",
            "TaxService/HayHashvapah adapter or MCP contract review",
            "explicit live filing/submission approval for the pilot company and period",
        ),
        "odoo_actions_or_views": (
            "Armenia Chart Review > Tax Report Mappings",
            "Armenia Tax > DRAFT tax return wizards and reports",
            "Armenia E-Invoice > HayHashvapah MCP Tool Contracts",
            "Armenia E-Invoice > API Adapter Candidates",
            "Armenia E-Invoice > Answer Previews",
        ),
        "forbidden_until_cleared": (
            "file tax returns",
            "sign or submit e-invoices",
            "enable TaxService or HayHashvapah runtime calls",
            "store credentials, private keys, or certificates in Odoo",
            "post journals or mutate accounting records through tax/e-invoice workflows",
        ),
        "regulated_approval_required": True,
        "private_data_required": False,
        "can_be_answered_by_sam_delegated_recommendation": False,
    },
    "private_external_tb_gl_data": {
        "label": "Private external TB/GL data",
        "owner_question": "Can the operator supply a current Armosphera LLC canonical trial balance and general ledger pair, then run private preflight and guarded import review?",
        "recommended_answer": (
            "No live reporting yet. Use Armosphera LLC as the first source, but keep statements, "
            "analysis, ratios, trends, and dashboards blocked until the current private TB/GL pair is "
            "preflighted, reviewed, and published through the no-posting lane."
        ),
        "required_private_evidence": (
            "current closed-period canonical trial balance CSV",
            "current closed-period canonical general ledger CSV",
            "private preflight aggregate JSON with header and bounded sample status only",
            "Odoo pair-preflight receipt showing both files are ready",
            "guarded import-review batches and reviewer approval to publish source-of-record summaries",
        ),
        "odoo_actions_or_views": (
            "External Finance > Canonical Export Requests",
            "External Finance > Private Export Receipts",
            "External Finance > Private Export File Requests",
            "External Finance > Daily TB/GL Pair Readiness",
            "External Finance > paired TB/GL import-for-review wizard",
        ),
        "forbidden_until_cleared": (
            "store private source rows in git or public artifacts",
            "publish financial statements from stale or missing source data",
            "clear freshness/reporting gates without a current reviewed TB/GL pair",
            "create Odoo accounting journal entries from the external import lane",
            "treat management-balance or bank-statement files as canonical TB/GL",
        ),
        "regulated_approval_required": False,
        "private_data_required": True,
        "can_be_answered_by_sam_delegated_recommendation": False,
    },
    "other": {
        "label": "Other blocker",
        "owner_question": "Which owner evidence is required to clear this blocker?",
        "recommended_answer": "Keep the gate blocked until the specific owner evidence and sync checker proof are available.",
        "required_private_evidence": ("gate-specific owner evidence",),
        "odoo_actions_or_views": ("Odoo Armenia owner decision board",),
        "forbidden_until_cleared": ("clear the gate without reviewed evidence",),
        "regulated_approval_required": False,
        "private_data_required": False,
        "can_be_answered_by_sam_delegated_recommendation": False,
    },
}

GATE_SPECIFIC = {
    "external_finance_freshness_gate": {
        "required_private_evidence": (
            "current source-of-record profile period for Armosphera LLC",
            "published TB and GL import summaries for the same closed period",
            "freshness proof that all primary source-of-record profiles are current",
        ),
        "verification_gate_to_clear": "external_finance_freshness_gate",
    },
    "external_finance_reporting_readiness_gate": {
        "required_private_evidence": (
            "current reviewed reporting summary rows for each primary source-of-record profile",
            "no missing-source and no stale-source rows after TB/GL publication",
            "reviewed source-of-record summary metadata for statements and analysis",
        ),
        "verification_gate_to_clear": "external_finance_reporting_readiness_gate",
    },
    "external_finance_statement_consumer_gate": {
        "required_private_evidence": (
            "balance sheet consumer rows generated from reviewed external source summaries",
            "profit-and-loss consumer rows generated from the same period",
            "review confirmation that consumers use external summaries and not Odoo journal postings",
        ),
        "verification_gate_to_clear": "external_finance_statement_consumer_gate",
    },
    "external_finance_balance_sheet_presentation_gate": {
        "required_private_evidence": (
            "balance-sheet presentation rows for the reviewed period",
            "asset/liability/equity grouping review against the Armenian numbered chart",
            "presentation proof sourced from the external TB/GL lane",
        ),
        "verification_gate_to_clear": "external_finance_balance_sheet_presentation_gate",
    },
    "external_finance_analysis_metric_gate": {
        "required_private_evidence": (
            "financial-analysis metric rows generated from the reviewed external source summary",
            "metric review against the closed reporting period and chart mapping",
            "proof that no Odoo journal posting was created for analysis",
        ),
        "verification_gate_to_clear": "external_finance_analysis_metric_gate",
    },
    "external_finance_ratio_gate": {
        "required_private_evidence": (
            "financial ratio rows generated from reviewed external summaries",
            "ratio denominator/numerator review for the same period",
            "proof that ratios use published external source-of-record summaries",
        ),
        "verification_gate_to_clear": "external_finance_ratio_gate",
    },
    "external_finance_trend_gate": {
        "required_private_evidence": (
            "financial trend rows across reviewed external source periods",
            "period sequence review with no stale or missing-source gaps",
            "trend proof that uses published external source-of-record summaries only",
        ),
        "verification_gate_to_clear": "external_finance_trend_gate",
    },
}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def to_int(value: object, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def to_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().casefold() in {"1", "true", "t", "yes", "y"}


def check_rows(report: dict) -> list[dict]:
    return [
        check
        for check in (report.get("evaluation") or {}).get("checks") or []
        if check.get("name") not in GENERATED_ARTIFACT_GATES
    ]


def blocker_category(name: str) -> str:
    if name.startswith("chart_"):
        return "accountant_chart_approval"
    if name.startswith("tax_"):
        return "cpa_tax_einvoice_approval"
    if name.startswith("external_finance_"):
        return "private_external_tb_gl_data"
    return "other"


def blocker_rows(report: dict) -> list[dict]:
    rows = []
    for check in check_rows(report):
        if check.get("status") != "blocked":
            continue
        name = check.get("name", "")
        category = blocker_category(name)
        meta = CATEGORY_META[category]
        specific = GATE_SPECIFIC.get(name, {})
        required_private_evidence = tuple(meta["required_private_evidence"]) + tuple(
            specific.get("required_private_evidence") or ()
        )
        rows.append({
            "gate_name": name,
            "category": category,
            "category_label": meta["label"],
            "current_status": check.get("status", ""),
            "current_detail": check.get("detail", ""),
            "owner_question": meta["owner_question"],
            "recommended_answer": meta["recommended_answer"],
            "required_private_evidence": list(dict.fromkeys(required_private_evidence)),
            "public_artifacts_to_refresh": list(PUBLIC_REFRESH_ARTIFACTS),
            "odoo_actions_or_views": list(meta["odoo_actions_or_views"]),
            "verification_gate_to_clear": specific.get("verification_gate_to_clear", name),
            "forbidden_until_cleared": list(meta["forbidden_until_cleared"]),
            "ready_for_operator_handoff": True,
            "regulated_approval_required": bool(meta["regulated_approval_required"]),
            "private_data_required": bool(meta["private_data_required"]),
            "can_be_answered_by_sam_delegated_recommendation": bool(
                meta["can_be_answered_by_sam_delegated_recommendation"]
            ),
        })
    return rows


def failure_rows(report: dict) -> list[dict]:
    return [
        {
            "gate_name": check.get("name", ""),
            "current_status": check.get("status", ""),
            "current_detail": check.get("detail", ""),
        }
        for check in check_rows(report)
        if check.get("status") == "fail"
    ]


def category_rows(blockers: list[dict]) -> list[dict]:
    rows = []
    for key, meta in CATEGORY_META.items():
        matching = [row for row in blockers if row["category"] == key]
        if not matching:
            continue
        rows.append({
            "category": key,
            "category_label": meta["label"],
            "blocker_count": len(matching),
            "regulated_approval_required": bool(meta["regulated_approval_required"]),
            "private_data_required": bool(meta["private_data_required"]),
            "owner_question": meta["owner_question"],
            "recommended_answer": meta["recommended_answer"],
        })
    return rows


def next_evidence_bundle_checklist() -> list[dict]:
    return [
        {
            "name": "Accountant chart approval bundle",
            "applies_to": ["chart_accountant_approval_gate"],
            "contents": list(CATEGORY_META["accountant_chart_approval"]["required_private_evidence"]),
            "safe_public_output": "updated chart review package and sync-check counters only",
        },
        {
            "name": "CPA/SRC tax and e-invoice approval bundle",
            "applies_to": ["tax_report_cpa_approval_gate"],
            "contents": list(CATEGORY_META["cpa_tax_einvoice_approval"]["required_private_evidence"]),
            "safe_public_output": "updated tax/e-invoice review package and connector-contract counters only",
        },
        {
            "name": "Armosphera current TB/GL bundle",
            "applies_to": [
                "external_finance_freshness_gate",
                "external_finance_reporting_readiness_gate",
                "external_finance_statement_consumer_gate",
                "external_finance_balance_sheet_presentation_gate",
                "external_finance_analysis_metric_gate",
                "external_finance_ratio_gate",
                "external_finance_trend_gate",
            ],
            "contents": list(CATEGORY_META["private_external_tb_gl_data"]["required_private_evidence"]),
            "safe_public_output": "private preflight aggregate counts, guarded import-review counters, and no-posting reporting readiness counters",
        },
    ]


def external_consumer_proof_snapshot(report: dict) -> dict:
    runtime = report.get("runtime") or {}
    external = runtime.get("external_finance") or {}
    operator = runtime.get("operator_remaining_blocker_resolution") or {}
    source_rows = runtime.get("external_reporting_consumer_proof_rows") or []
    proof_rows = []
    gate_rollups = {}
    for raw in source_rows[:20]:
        row = {
            "proof_key": str(raw.get("proof_key") or ""),
            "proof_label": str(raw.get("proof_label") or ""),
            "gate_name": str(raw.get("gate_name") or ""),
            "consumer_key": str(raw.get("consumer_key") or ""),
            "proof_status": str(raw.get("proof_status") or ""),
            "expected_row_count": to_int(raw.get("expected_row_count")),
            "current_row_count": to_int(raw.get("current_row_count")),
            "missing_row_count": to_int(raw.get("missing_row_count")),
            "proof_available": to_bool(raw.get("proof_available")),
            "private_evidence_bundle_id": str(raw.get("private_evidence_bundle_id") or ""),
            "private_evidence_location_template": str(raw.get("private_evidence_location_template") or ""),
            "can_clear_gate_from_proof": to_bool(raw.get("can_clear_gate_from_proof")),
            "production_ready": to_bool(raw.get("production_ready")),
            "development_engine_proof_available": to_bool(raw.get("development_engine_proof_available")),
            "sample_pipeline_state": str(raw.get("sample_pipeline_state") or ""),
            "development_engine_proof_message": str(raw.get("development_engine_proof_message") or ""),
            "proof_safe": to_bool(raw.get("proof_safe")),
        }
        proof_rows.append(row)
        gate = row["gate_name"]
        if gate:
            rollup = gate_rollups.setdefault(gate, {
                "gate_name": gate,
                "proof_count": 0,
                "expected_row_count": 0,
                "current_row_count": 0,
                "missing_row_count": 0,
                "proof_available_count": 0,
                "development_engine_proof_available_count": 0,
                "unsafe_proof_count": 0,
                "can_clear_gate_from_proof_count": 0,
                "production_ready_count": 0,
            })
            rollup["proof_count"] += 1
            rollup["expected_row_count"] += row["expected_row_count"]
            rollup["current_row_count"] += row["current_row_count"]
            rollup["missing_row_count"] += row["missing_row_count"]
            rollup["proof_available_count"] += 1 if row["proof_available"] else 0
            rollup["development_engine_proof_available_count"] += (
                1 if row["development_engine_proof_available"] else 0
            )
            rollup["unsafe_proof_count"] += 0 if row["proof_safe"] else 1
            rollup["can_clear_gate_from_proof_count"] += 1 if row["can_clear_gate_from_proof"] else 0
            rollup["production_ready_count"] += 1 if row["production_ready"] else 0

    return {
        "source": "runtime.external_reporting_consumer_proof_rows",
        "query_ok": bool(runtime.get("external_reporting_consumer_proof_rows_query_ok")),
        "bounded_row_limit": 20,
        "row_count": len(proof_rows),
        "expected_row_count": to_int(external.get("reporting_consumer_proof_expected_rows_total")),
        "current_row_count": to_int(external.get("reporting_consumer_proof_current_rows_total")),
        "missing_row_count": to_int(external.get("reporting_consumer_proof_missing_rows_total")),
        "available_count": to_int(external.get("reporting_consumer_proof_available_rows")),
        "development_engine_available_count": to_int(
            external.get("reporting_consumer_proof_development_engine_available_rows")
        ),
        "waiting_current_tb_gl_count": to_int(external.get("reporting_consumer_proof_waiting_current_tb_gl_rows")),
        "waiting_reporting_readiness_count": to_int(
            external.get("reporting_consumer_proof_waiting_reporting_readiness_rows")
        ),
        "waiting_consumer_row_count": to_int(external.get("reporting_consumer_proof_waiting_consumer_rows")),
        "linked_blocker_count": to_int(operator.get("external_consumer_proof_linked_blocker_rows")),
        "linked_proof_count": to_int(operator.get("external_consumer_proof_linked_proof_rows")),
        "clearable_count": to_int(external.get("reporting_consumer_proof_can_clear_rows")),
        "production_ready_count": to_int(external.get("reporting_consumer_proof_production_ready_rows")),
        "unsafe_count": to_int(external.get("reporting_consumer_proof_unsafe_rows")),
        "all_rows_safe": all(row["proof_safe"] for row in proof_rows),
        "gate_rollups": [gate_rollups[gate] for gate in sorted(gate_rollups)],
        "rows": proof_rows,
        "safety": {
            "metadata_only": True,
            "stores_private_file_paths": False,
            "stores_private_file_names": False,
            "stores_private_hashes": False,
            "stores_source_rows": False,
            "stores_amounts_or_totals": False,
            "imports_files": False,
            "clears_owner_gates": False,
            "publishes_reports": False,
            "posts_journals": False,
            "production_ready": False,
        },
    }


def build_packet(report: dict) -> dict:
    blockers = blocker_rows(report)
    failures = failure_rows(report)
    regulated_count = sum(1 for row in blockers if row["regulated_approval_required"])
    private_data_count = sum(1 for row in blockers if row["private_data_required"])
    consumer_snapshot = external_consumer_proof_snapshot(report)
    can_clear_count = sum(
        1
        for row in blockers
        if not row["regulated_approval_required"] and not row["private_data_required"]
    )
    resolution_status = "ready_for_operator_handoff"
    production_status = "blocked_pending_regulated_approval_and_private_tb_gl"
    if failures:
        resolution_status = "sync_failures_need_refresh"
        production_status = "blocked_pending_sync_failures"
    elif not blockers:
        resolution_status = "no_remaining_blockers"
        production_status = "ready_for_completion_audit"
    source_sync_overall = "ready"
    if failures:
        source_sync_overall = "failed"
    elif blockers:
        source_sync_overall = "development_ready_blocked_by_owner_gates"
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_sync_generated_at": report.get("generated_at", ""),
        "source_sync_overall": source_sync_overall,
        "resolution_status": resolution_status,
        "production_status": production_status,
        "summary": {
            "blocker_count": len(blockers),
            "category_count": len(category_rows(blockers)),
            "chart_blocker_count": sum(1 for row in blockers if row["category"] == "accountant_chart_approval"),
            "tax_blocker_count": sum(1 for row in blockers if row["category"] == "cpa_tax_einvoice_approval"),
            "external_data_blocker_count": sum(1 for row in blockers if row["category"] == "private_external_tb_gl_data"),
            "ready_for_operator_handoff_count": sum(1 for row in blockers if row["ready_for_operator_handoff"]),
            "regulated_approval_required_count": regulated_count,
            "private_data_required_count": private_data_count,
            "external_consumer_proof_row_count": consumer_snapshot["row_count"],
            "external_consumer_proof_linked_blocker_count": consumer_snapshot["linked_blocker_count"],
            "external_consumer_proof_expected_row_count": consumer_snapshot["expected_row_count"],
            "external_consumer_proof_current_row_count": consumer_snapshot["current_row_count"],
            "external_consumer_proof_missing_row_count": consumer_snapshot["missing_row_count"],
            "external_consumer_proof_available_count": consumer_snapshot["available_count"],
            "external_consumer_proof_development_engine_available_count": consumer_snapshot[
                "development_engine_available_count"
            ],
            "external_consumer_proof_unsafe_count": consumer_snapshot["unsafe_count"],
            "can_clear_without_private_or_regulated_approval_count": can_clear_count,
            "sync_failure_count": len(failures),
            "production_ready": not blockers and not failures,
        },
        "categories": category_rows(blockers),
        "blockers": blockers,
        "external_consumer_proof_snapshot": consumer_snapshot,
        "failures": failures,
        "next_evidence_bundle_checklist": next_evidence_bundle_checklist(),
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


def md_escape(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def render_markdown(packet: dict) -> str:
    summary = packet["summary"]
    consumer_snapshot = packet.get("external_consumer_proof_snapshot") or {}
    lines = [
        "# Odoo Armenia Remaining Blocker Resolution Packet",
        "",
        f"Generated: `{packet['generated_at']}`",
        f"Schema: `{packet['schema']}`",
        f"Resolution status: `{packet['resolution_status']}`",
        f"Production status: `{packet['production_status']}`",
        f"Source sync overall: `{packet['source_sync_overall']}`",
        f"Blockers: `{summary['blocker_count']}` across `{summary['category_count']}` categories",
        f"Regulated approvals required: `{summary['regulated_approval_required_count']}`",
        f"Private data blockers: `{summary['private_data_required_count']}`",
        f"External consumer proofs: `{summary.get('external_consumer_proof_row_count', 0)}` rows, "
        f"`{summary.get('external_consumer_proof_missing_row_count', 0)}` missing row(s), "
        f"`{summary.get('external_consumer_proof_available_count', 0)}` available, "
        f"`{summary.get('external_consumer_proof_development_engine_available_count', 0)}` development-engine, "
        f"`{summary.get('external_consumer_proof_unsafe_count', 0)}` unsafe",
        f"Clearable without private or regulated approval: `{summary['can_clear_without_private_or_regulated_approval_count']}`",
        f"Sync failures: `{summary['sync_failure_count']}`",
        "",
        "## Categories",
        "",
        "| Category | Blockers | Owner question | Recommended answer |",
        "| --- | ---: | --- | --- |",
    ]
    for row in packet["categories"]:
        lines.append(
            f"| {md_escape(row['category_label'])} | `{row['blocker_count']}` | "
            f"{md_escape(row['owner_question'])} | {md_escape(row['recommended_answer'])} |"
        )
    lines.extend([
        "",
        "## Blockers",
        "",
        "| Gate | Category | Current detail | Evidence needed | Verification gate |",
        "| --- | --- | --- | --- | --- |",
    ])
    for row in packet["blockers"]:
        evidence = "; ".join(row["required_private_evidence"])
        lines.append(
            f"| `{md_escape(row['gate_name'])}` | {md_escape(row['category_label'])} | "
            f"{md_escape(row['current_detail'])} | {md_escape(evidence)} | "
            f"`{md_escape(row['verification_gate_to_clear'])}` |"
        )
    lines.extend([
        "",
        "## External Consumer Proof Snapshot",
        "",
        f"Source: `{consumer_snapshot.get('source', 'none')}`",
        f"Query OK: `{str(consumer_snapshot.get('query_ok', False)).lower()}`",
        f"Rows: `{consumer_snapshot.get('row_count', 0)}` / limit `{consumer_snapshot.get('bounded_row_limit', 0)}`",
        f"Linked blockers/proofs: `{consumer_snapshot.get('linked_blocker_count', 0)}` / `{consumer_snapshot.get('linked_proof_count', 0)}`",
        f"Expected/current/missing: `{consumer_snapshot.get('expected_row_count', 0)}` / `{consumer_snapshot.get('current_row_count', 0)}` / `{consumer_snapshot.get('missing_row_count', 0)}`",
        f"Waiting current TB/GL/reporting/consumer: `{consumer_snapshot.get('waiting_current_tb_gl_count', 0)}` / `{consumer_snapshot.get('waiting_reporting_readiness_count', 0)}` / `{consumer_snapshot.get('waiting_consumer_row_count', 0)}`",
        f"Available/development-engine/clearable/production/unsafe: `{consumer_snapshot.get('available_count', 0)}` / `{consumer_snapshot.get('development_engine_available_count', 0)}` / `{consumer_snapshot.get('clearable_count', 0)}` / `{consumer_snapshot.get('production_ready_count', 0)}` / `{consumer_snapshot.get('unsafe_count', 0)}`",
        "",
        "| Proof | Gate | Status | Dev Engine | Current | Expected | Missing | Safe |",
        "| --- | --- | --- | --- | ---: | ---: | ---: | --- |",
    ])
    for row in consumer_snapshot.get("rows") or []:
        lines.append(
            f"| {md_escape(row.get('proof_label', ''))} | `{md_escape(row.get('gate_name', ''))}` | "
            f"`{md_escape(row.get('proof_status', ''))}` | "
            f"`{str(row.get('development_engine_proof_available')).lower()}` | "
            f"`{row.get('current_row_count', 0)}` | "
            f"`{row.get('expected_row_count', 0)}` | `{row.get('missing_row_count', 0)}` | "
            f"`{str(row.get('proof_safe', False)).lower()}` |"
        )
    lines.extend([
        "",
        "## Evidence Bundle Checklist",
        "",
    ])
    for item in packet["next_evidence_bundle_checklist"]:
        applies = ", ".join(f"`{gate}`" for gate in item["applies_to"])
        contents = "; ".join(item["contents"])
        lines.append(f"- {item['name']}: applies to {applies}. Contents: {contents}. Safe public output: {item['safe_public_output']}.")
    lines.extend([
        "",
        "## Safety",
        "",
        "- Read-only filesystem packet over generated sync evidence.",
        "- Does not read private source rows, import files, create Odoo records, clear gates, approve chart/tax mappings, publish reports, post journals, call external services, or call AI models.",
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
