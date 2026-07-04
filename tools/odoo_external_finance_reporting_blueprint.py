#!/usr/bin/env python3
"""Build the external-finance reporting blueprint for Odoo Armenia.

This blueprint documents how imported external TB/GL data can feed financial
statements, ratios, trends, and dashboard rows while another accounting system
remains the source of record. It is review-only: it does not connect to Odoo,
read source rows, import files, create records, clear freshness, publish
reports, or post journals.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from odoo_external_source_adapter_catalog import SOURCE_FAMILIES
from odoo_external_source_of_record_catalog import (
    SCHEMA_VERSION as EXTERNAL_SOURCE_OF_RECORD_CATALOG_SCHEMA_VERSION,
    build_catalog as build_external_source_of_record_catalog,
)


SCHEMA_VERSION = "odoo_armenia_external_finance_reporting_blueprint.v1"

FIRST_SOURCE_RECOMMENDED_ANSWER_PACKET_JSON = (
    "docs/odoo-armenia-first-source-recommended-answer-packet-latest.json"
)
FIRST_SOURCE_RECOMMENDED_ANSWER_VALIDATION_JSON = (
    "docs/odoo-armenia-first-source-recommended-answer-validation-latest.json"
)
FIRST_SOURCE_RECOMMENDED_INTAKE_PROJECTION_JSON = (
    "docs/odoo-armenia-first-source-recommended-intake-projection-latest.json"
)
ARMOSPHERA_CANONICAL_EXPORT_REQUEST_JSON = (
    "docs/odoo-armenia-armosphera-canonical-export-request-latest.json"
)
ARMOSPHERA_PRIVATE_EXPORT_PREFLIGHT_JSON = (
    "docs/odoo-armenia-armosphera-private-export-preflight-latest.json"
)
ARMOSPHERA_IMPORT_DECISION_PACKET_JSON = (
    "docs/odoo-armenia-armosphera-tb-gl-import-decision-packet-latest.json"
)


REPORTING_CONSUMERS = (
    {
        "consumer_key": "trial_balance_report",
        "stage": "foundation",
        "model_name": "l10n_am.external.trial.balance.report.line",
        "menu_name": "Trial Balance Report",
        "purpose": "Normalized trial-balance report rows from confirmed read-only external batches.",
        "source_models": ("l10n_am.external.import.batch", "l10n_am.external.import.line"),
        "requires_reporting_ready": False,
        "requires_statement_summary": False,
    },
    {
        "consumer_key": "general_ledger_report",
        "stage": "foundation",
        "model_name": "l10n_am.external.general.ledger.report.line",
        "menu_name": "General Ledger Report",
        "purpose": "Normalized general-ledger report rows from confirmed read-only external batches.",
        "source_models": ("l10n_am.external.import.batch", "l10n_am.external.import.line"),
        "requires_reporting_ready": False,
        "requires_statement_summary": False,
    },
    {
        "consumer_key": "financial_statement_summary",
        "stage": "foundation",
        "model_name": "l10n_am.external.financial.statement.summary.line",
        "menu_name": "",
        "purpose": "Statement-section summary rows used by downstream statement and analysis consumers.",
        "source_models": (
            "l10n_am.external.trial.balance.report.line",
            "l10n_am.external.general.ledger.report.line",
            "l10n_am.external.account.map",
        ),
        "requires_reporting_ready": False,
        "requires_statement_summary": False,
    },
    {
        "consumer_key": "reporting_readiness",
        "stage": "gate",
        "model_name": "l10n_am.external.reporting.readiness.line",
        "menu_name": "Reporting Readiness",
        "purpose": "Freshness and statement-summary gate before downstream consumers expose rows.",
        "source_models": (
            "l10n_am.external.source.profile",
            "l10n_am.external.import.run",
            "l10n_am.external.financial.statement.summary.line",
        ),
        "requires_reporting_ready": False,
        "requires_statement_summary": True,
    },
    {
        "consumer_key": "balance_sheet",
        "stage": "statement",
        "model_name": "l10n_am.external.balance.sheet.line",
        "menu_name": "Balance Sheet",
        "purpose": "Read-only balance sheet rows for assets, liabilities, and equity.",
        "source_models": ("l10n_am.external.financial.statement.summary.line",),
        "requires_reporting_ready": True,
        "requires_statement_summary": True,
    },
    {
        "consumer_key": "profit_loss",
        "stage": "statement",
        "model_name": "l10n_am.external.profit.loss.line",
        "menu_name": "Profit and Loss",
        "purpose": "Read-only income, cost, expense, and tax/VAT rows.",
        "source_models": ("l10n_am.external.financial.statement.summary.line",),
        "requires_reporting_ready": True,
        "requires_statement_summary": True,
    },
    {
        "consumer_key": "balance_sheet_presentation",
        "stage": "statement",
        "model_name": "l10n_am.external.balance.sheet.presentation.line",
        "menu_name": "Balance Sheet Presentation",
        "purpose": "Balance-sheet presentation rows with subtotals, current result, and balance check.",
        "source_models": ("l10n_am.external.balance.sheet.line",),
        "requires_reporting_ready": True,
        "requires_statement_summary": True,
    },
    {
        "consumer_key": "financial_analysis",
        "stage": "analysis",
        "model_name": "l10n_am.external.financial.analysis.metric",
        "menu_name": "Financial Analysis",
        "purpose": "Scale, liquidity, leverage, profitability, and reconciliation metrics.",
        "source_models": ("l10n_am.external.financial.statement.summary.line",),
        "requires_reporting_ready": True,
        "requires_statement_summary": True,
    },
    {
        "consumer_key": "financial_ratios",
        "stage": "analysis",
        "model_name": "l10n_am.external.financial.ratio",
        "menu_name": "Financial Ratios",
        "purpose": "Flat ratio snapshot for dashboard and finance review workflows.",
        "source_models": ("l10n_am.external.financial.analysis.metric",),
        "requires_reporting_ready": True,
        "requires_statement_summary": True,
    },
    {
        "consumer_key": "financial_trends",
        "stage": "analysis",
        "model_name": "l10n_am.external.financial.trend.line",
        "menu_name": "Financial Trends",
        "purpose": "Prior/current/delta trend rows across confirmed historical datasets.",
        "source_models": ("l10n_am.external.financial.analysis.metric",),
        "requires_reporting_ready": True,
        "requires_statement_summary": True,
    },
    {
        "consumer_key": "finance_dashboard",
        "stage": "dashboard",
        "model_name": "l10n_am.external.finance.dashboard",
        "menu_name": "Finance Dashboard",
        "purpose": "One-row-per-profile dashboard snapshot for freshness, totals, and headline ratios.",
        "source_models": (
            "l10n_am.external.reporting.readiness.line",
            "l10n_am.external.financial.analysis.metric",
        ),
        "requires_reporting_ready": True,
        "requires_statement_summary": True,
    },
)

PRODUCTION_BLOCKERS = (
    "canonical_armosphera_tb_gl_exports_missing",
    "private_tb_gl_preflight_waiting_for_files",
    "guarded_tb_gl_pair_import_not_run",
    "owner_reviewed_source_intake_not_created_from_private_exports",
    "current_external_source_freshness_missing",
    "statement_summary_mapping_review_missing_for_real_dataset",
    "reporting_readiness_missing_source_data",
    "statement_analysis_ratio_trend_consumers_have_no_current_rows",
)


def read_json(path: Path) -> dict:
    if not path.exists():
        return {"exists": False, "error": "file missing", "data": {}}
    try:
        return {"exists": True, "error": "", "data": json.loads(path.read_text(encoding="utf-8"))}
    except Exception as exc:  # pragma: no cover - local evidence file guard.
        return {"exists": True, "error": str(exc), "data": {}}


def _bool(data: dict, key: str) -> bool:
    return bool(data.get(key))


def build_consumer_rows(catalog: dict) -> list[dict]:
    code_evidence = catalog.get("code_evidence") or {}
    read_only_models = set(code_evidence.get("read_only_sql_view_models_present") or [])
    menus = set(code_evidence.get("menu_names_present") or [])
    rows = []
    for consumer in REPORTING_CONSUMERS:
        model_ready = consumer["model_name"] in read_only_models
        menu_ready = not consumer["menu_name"] or consumer["menu_name"] in menus
        requires_reporting_ready = bool(consumer["requires_reporting_ready"])
        rows.append({
            **consumer,
            "source_models": list(consumer["source_models"]),
            "read_only_sql_view": model_ready,
            "menu_present": menu_ready,
            "requires_current_external_dataset": True,
            "requires_reporting_ready": requires_reporting_ready,
            "blocked_without_current_external_dataset": True,
            "blocked_without_statement_summary": bool(consumer["requires_statement_summary"]),
            "creates_odoo_accounts": False,
            "creates_odoo_moves": False,
            "creates_odoo_move_lines": False,
            "posts_journals": False,
            "calls_external_services": False,
            "ready_for_review": model_ready and menu_ready,
        })
    return rows


def first_source_context(root: Path) -> dict:
    packet_loaded = read_json(root / FIRST_SOURCE_RECOMMENDED_ANSWER_PACKET_JSON)
    validation_loaded = read_json(root / FIRST_SOURCE_RECOMMENDED_ANSWER_VALIDATION_JSON)
    projection_loaded = read_json(root / FIRST_SOURCE_RECOMMENDED_INTAKE_PROJECTION_JSON)
    packet = packet_loaded.get("data") or {}
    validation = validation_loaded.get("data") or {}
    projection = projection_loaded.get("data") or {}
    return {
        "packet_exists": bool(packet_loaded.get("exists")) and not packet_loaded.get("error"),
        "validation_exists": bool(validation_loaded.get("exists")) and not validation_loaded.get("error"),
        "projection_exists": bool(projection_loaded.get("exists")) and not projection_loaded.get("error"),
        "recommendation_status": packet.get("recommendation_status", ""),
        "selected_source_family": packet.get("selected_source_family", ""),
        "selected_import_mode": packet.get("selected_import_mode", ""),
        "selected_software_name": packet.get("selected_software_name", ""),
        "selected_dataset_owner": packet.get("selected_dataset_owner", ""),
        "selected_dataset_description": packet.get("selected_dataset_description", ""),
        "answer_key_count": int(packet.get("answer_key_count") or 0),
        "validation_status": validation.get("validation_status", ""),
        "answered_key_count": int(validation.get("answered_key_count") or 0),
        "expected_answer_key_count": int(validation.get("expected_answer_key_count") or 0),
        "source_intake_answered_key_count": int(validation.get("source_intake_answered_key_count") or 0),
        "source_intake_required_key_count": int(validation.get("source_intake_required_key_count") or 0),
        "candidate_shape_ready": bool(projection.get("candidate_shape_ready")),
        "ready_for_source_intake_creation": bool(projection.get("ready_for_source_intake_creation")),
        "answer_values_included": False,
    }


def armosphera_export_context(root: Path) -> dict:
    request_loaded = read_json(root / ARMOSPHERA_CANONICAL_EXPORT_REQUEST_JSON)
    preflight_loaded = read_json(root / ARMOSPHERA_PRIVATE_EXPORT_PREFLIGHT_JSON)
    decision_loaded = read_json(root / ARMOSPHERA_IMPORT_DECISION_PACKET_JSON)
    request = request_loaded.get("data") or {}
    preflight = preflight_loaded.get("data") or {}
    decision = decision_loaded.get("data") or {}
    preflight_summary = preflight.get("summary") or {}
    decision_summary = decision.get("summary") or {}
    return {
        "canonical_request_exists": bool(request_loaded.get("exists")) and not request_loaded.get("error"),
        "private_preflight_exists": bool(preflight_loaded.get("exists")) and not preflight_loaded.get("error"),
        "import_decision_exists": bool(decision_loaded.get("exists")) and not decision_loaded.get("error"),
        "dataset_owner": request.get("dataset_owner") or preflight.get("dataset_owner") or "",
        "dataset_description": request.get("dataset_description") or "",
        "source_family": request.get("source_family") or preflight.get("source_family") or "",
        "import_mode": request.get("import_mode") or "",
        "canonical_request_status": request.get("request_status", ""),
        "canonical_production_status": request.get("production_status", ""),
        "private_preflight_status": preflight.get("preflight_status", ""),
        "required_file_count": int(preflight_summary.get("required_file_count") or 0),
        "supplied_file_count": int(preflight_summary.get("supplied_file_count") or 0),
        "missing_file_count": int(preflight_summary.get("missing_file_count") or 0),
        "header_ready_count": int(preflight_summary.get("header_ready_count") or 0),
        "sample_ready_count": int(preflight_summary.get("sample_ready_count") or 0),
        "can_proceed_to_guarded_import_review": bool(
            preflight_summary.get("can_proceed_to_guarded_import_review")
        ),
        "can_import_now": bool(preflight_summary.get("can_import_now")),
        "can_clear_freshness_gate": bool(preflight_summary.get("can_clear_freshness_gate")),
        "can_publish_reports": bool(preflight_summary.get("can_publish_reports")),
        "can_post_journals": bool(preflight_summary.get("can_post_journals")),
        "import_decision_status": decision.get("decision_status", ""),
        "canonical_tb_gl_ready": bool(decision_summary.get("canonical_tb_gl_ready")),
        "canonical_header_pair_ready": bool(decision_summary.get("canonical_header_pair_ready")),
        "recommended_next_action": decision_summary.get("recommended_next_action", ""),
    }


def build_pipeline() -> list[dict]:
    return [
        {
            "sequence": 10,
            "stage_key": "source_system_export",
            "stage_label": "Export canonical TB/GL from external source system",
            "required_before_live_reporting": True,
            "current_status": "blocked_pending_private_armosphera_exports",
        },
        {
            "sequence": 20,
            "stage_key": "preflight",
            "stage_label": "Run header and bounded sample preflight",
            "required_before_live_reporting": True,
            "current_status": "blocked_until_private_exports_exist",
        },
        {
            "sequence": 30,
            "stage_key": "guarded_import_review",
            "stage_label": "Create draft external import batches for review",
            "required_before_live_reporting": True,
            "current_status": "blocked_until_preflight_ready",
        },
        {
            "sequence": 40,
            "stage_key": "mapping_statement_summary",
            "stage_label": "Review account mappings and statement-section classification",
            "required_before_live_reporting": True,
            "current_status": "blocked_until_draft_batches_exist",
        },
        {
            "sequence": 50,
            "stage_key": "readonly_confirmation",
            "stage_label": "Confirm read-only external batches and import runs",
            "required_before_live_reporting": True,
            "current_status": "blocked_until_reviewer_signoff",
        },
        {
            "sequence": 60,
            "stage_key": "reporting_consumers",
            "stage_label": "Expose statements, analysis, ratios, trends, and dashboard rows",
            "required_before_live_reporting": True,
            "current_status": "blocked_until_reporting_readiness_ready",
        },
    ]


def build_blueprint(root: Path) -> dict:
    catalog = build_external_source_of_record_catalog(root)
    catalog_summary = catalog.get("summary") or {}
    consumers = build_consumer_rows(catalog)
    first_source = first_source_context(root)
    armosphera = armosphera_export_context(root)
    consumer_ready_count = sum(1 for row in consumers if row["ready_for_review"])
    all_consumers_ready = consumer_ready_count == len(consumers)
    source_catalog_ready = (
        catalog.get("schema") == EXTERNAL_SOURCE_OF_RECORD_CATALOG_SCHEMA_VERSION
        and catalog.get("catalog_status") == "pass"
        and catalog_summary.get("source_family_count") == len(SOURCE_FAMILIES)
        and catalog_summary.get("profile_ready_family_count") == len(SOURCE_FAMILIES)
        and catalog_summary.get("adapter_ready_family_count") == len(SOURCE_FAMILIES)
        and catalog_summary.get("trial_balance_ready_family_count") == len(SOURCE_FAMILIES)
        and catalog_summary.get("general_ledger_ready_family_count") == len(SOURCE_FAMILIES)
        and catalog_summary.get("unsafe_profile_count") == 0
    )
    first_source_ready_for_review = (
        first_source["packet_exists"]
        and first_source["validation_exists"]
        and first_source["projection_exists"]
        and first_source["selected_dataset_owner"] == "Armosphera LLC"
        and first_source["selected_source_family"] == "armenian_software"
        and first_source["selected_import_mode"] == "both"
        and first_source["validation_status"] == "ready_for_review"
        and first_source["answered_key_count"] == first_source["expected_answer_key_count"]
        and first_source["source_intake_answered_key_count"] == first_source["source_intake_required_key_count"]
        and first_source["candidate_shape_ready"]
    )
    armosphera_blocked_safely = (
        armosphera["canonical_request_status"] == "ready_for_source_system_export"
        and armosphera["private_preflight_status"] == "waiting_for_private_exports"
        and armosphera["import_decision_status"] == "blocked_pending_canonical_tb_gl_exports"
        and armosphera["missing_file_count"] == armosphera["required_file_count"]
        and not armosphera["can_import_now"]
        and not armosphera["can_clear_freshness_gate"]
        and not armosphera["can_publish_reports"]
        and not armosphera["can_post_journals"]
    )
    review_ready = (
        source_catalog_ready
        and all_consumers_ready
        and first_source_ready_for_review
        and armosphera_blocked_safely
    )
    safety = {
        "metadata_only": True,
        "filesystem_only": True,
        "connects_to_odoo": False,
        "reads_source_rows": False,
        "stores_source_rows": False,
        "imports_files": False,
        "creates_source_profiles": False,
        "creates_import_runs": False,
        "creates_import_batches": False,
        "creates_import_lines": False,
        "creates_odoo_records": False,
        "creates_accounts": False,
        "creates_account_moves": False,
        "creates_account_move_lines": False,
        "clears_freshness_gate": False,
        "publishes_reports": False,
        "posts_journals": False,
        "files_submissions": False,
        "calls_external_services": False,
        "calls_ai_models": False,
        "answer_values_included": False,
    }
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "review_status": "ready_for_review" if review_ready else "blocked",
        "production_status": "blocked_pending_current_armosphera_tb_gl_import",
        "source_data_policy": {
            "can_substitute_odoo_accounting_module_for_reporting": True,
            "external_accounting_source_of_record": True,
            "odoo_accounting_posting_required": False,
            "daily_tb_gl_import_supported": True,
            "supported_source_families": list(SOURCE_FAMILIES),
            "primary_first_source": "Armosphera LLC trial balance and general ledger",
        },
        "source_files": {
            "external_source_of_record_catalog": "docs/odoo-armenia-external-source-of-record-catalog-latest.json",
            "first_source_recommended_answer_packet": FIRST_SOURCE_RECOMMENDED_ANSWER_PACKET_JSON,
            "first_source_recommended_answer_validation": FIRST_SOURCE_RECOMMENDED_ANSWER_VALIDATION_JSON,
            "first_source_recommended_intake_projection": FIRST_SOURCE_RECOMMENDED_INTAKE_PROJECTION_JSON,
            "armosphera_canonical_export_request": ARMOSPHERA_CANONICAL_EXPORT_REQUEST_JSON,
            "armosphera_private_export_preflight": ARMOSPHERA_PRIVATE_EXPORT_PREFLIGHT_JSON,
            "armosphera_import_decision_packet": ARMOSPHERA_IMPORT_DECISION_PACKET_JSON,
        },
        "summary": {
            "consumer_count": len(consumers),
            "consumer_ready_for_review_count": consumer_ready_count,
            "source_catalog_schema": catalog.get("schema", ""),
            "source_catalog_status": catalog.get("catalog_status", ""),
            "source_family_count": int(catalog_summary.get("source_family_count") or 0),
            "profile_ready_family_count": int(catalog_summary.get("profile_ready_family_count") or 0),
            "adapter_ready_family_count": int(catalog_summary.get("adapter_ready_family_count") or 0),
            "trial_balance_ready_family_count": int(catalog_summary.get("trial_balance_ready_family_count") or 0),
            "general_ledger_ready_family_count": int(catalog_summary.get("general_ledger_ready_family_count") or 0),
            "read_only_sql_view_model_present_count": int(
                catalog_summary.get("read_only_sql_view_model_present_count") or 0
            ),
            "read_only_sql_view_model_count": int(catalog_summary.get("read_only_sql_view_model_count") or 0),
            "test_file_ready_count": int(catalog_summary.get("test_file_ready_count") or 0),
            "test_file_count": int(catalog_summary.get("test_file_count") or 0),
            "first_source_ready_for_review": bool(first_source_ready_for_review),
            "first_source_owner": first_source["selected_dataset_owner"],
            "first_source_family": first_source["selected_source_family"],
            "first_source_import_mode": first_source["selected_import_mode"],
            "private_required_file_count": armosphera["required_file_count"],
            "private_supplied_file_count": armosphera["supplied_file_count"],
            "private_missing_file_count": armosphera["missing_file_count"],
            "can_import_now": armosphera["can_import_now"],
            "can_clear_freshness_gate": armosphera["can_clear_freshness_gate"],
            "can_publish_reports": armosphera["can_publish_reports"],
            "can_post_journals": armosphera["can_post_journals"],
            "production_blocker_count": len(PRODUCTION_BLOCKERS),
        },
        "first_source_context": first_source,
        "armosphera_export_context": armosphera,
        "reporting_pipeline": build_pipeline(),
        "reporting_consumers": consumers,
        "production_blockers": list(PRODUCTION_BLOCKERS),
        "next_actions": [
            "Export canonical Armosphera LLC trial-balance and general-ledger files with the approved headers.",
            "Run private preflight and bounded sample/header review without storing full source rows in public artifacts.",
            "Use guarded import-for-review only after owner-approved source intake and private file preflight pass.",
            "Review account mappings and statement-section classification before confirming read-only batches.",
            "Keep Odoo Accounting posting disabled for the external source-of-record reporting lane.",
        ],
        "safety": safety,
    }


def render_markdown(blueprint: dict) -> str:
    summary = blueprint["summary"]
    lines = [
        "# Odoo Armenia External Finance Reporting Blueprint",
        "",
        f"Generated: `{blueprint['generated_at']}`",
        f"Schema: `{blueprint['schema']}`",
        f"Review status: `{blueprint['review_status']}`",
        f"Production status: `{blueprint['production_status']}`",
        f"First source: `{summary['first_source_owner']}` / `{summary['first_source_family']}` / `{summary['first_source_import_mode']}`",
        f"Consumers ready for review: `{summary['consumer_ready_for_review_count']}` / `{summary['consumer_count']}`",
        f"Source-of-record catalog: `{summary['source_catalog_status']}`",
        f"Private TB/GL files supplied: `{summary['private_supplied_file_count']}` / `{summary['private_required_file_count']}`",
        f"Can import now: `{str(summary['can_import_now']).lower()}`",
        f"Can publish reports now: `{str(summary['can_publish_reports']).lower()}`",
        f"Can post journals: `{str(summary['can_post_journals']).lower()}`",
        "",
        "## Reporting Pipeline",
        "",
        "| Seq | Stage | Current status |",
        "| --- | --- | --- |",
    ]
    for stage in blueprint["reporting_pipeline"]:
        lines.append(
            f"| `{stage['sequence']}` | {stage['stage_label']} | `{stage['current_status']}` |"
        )

    lines.extend([
        "",
        "## Consumers",
        "",
        "| Consumer | Stage | Model | Menu | Review ready |",
        "| --- | --- | --- | --- | --- |",
    ])
    for row in blueprint["reporting_consumers"]:
        menu = row["menu_name"] or "-"
        lines.append(
            f"| `{row['consumer_key']}` | `{row['stage']}` | `{row['model_name']}` | "
            f"{menu} | `{str(row['ready_for_review']).lower()}` |"
        )

    lines.extend([
        "",
        "## Production Blockers",
        "",
    ])
    for blocker in blueprint["production_blockers"]:
        lines.append(f"- `{blocker}`")

    lines.extend([
        "",
        "## Safety",
        "",
        "- Review-only filesystem proof; no Odoo connection and no source-row reads.",
        "- Does not import files, create source records, clear freshness, publish reports, or post journals.",
        "- Keeps the external source-of-record lane separate from Odoo Accounting postings.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    root = args.root.resolve()
    blueprint = build_blueprint(root)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(blueprint, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown = render_markdown(blueprint)
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
