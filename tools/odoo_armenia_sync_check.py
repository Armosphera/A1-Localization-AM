#!/usr/bin/env python3
"""Odoo Armenia development sync/readiness checker.

The checker is intentionally read-only. It records the current upstream Odoo
checkout, custom add-on manifests, live Odoo module state, custom table/view
presence, and gated Armenia localization/AI/external-finance readiness.
"""

from __future__ import annotations

import argparse
import ast
import csv
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from odoo_owner_decision_packet import build_packet as build_owner_decision_packet
from odoo_owner_answer_template import build_template as build_owner_answer_template
from odoo_operator_evidence_bundle_template import (
    ITEM_XML as OPERATOR_EVIDENCE_ITEM_XML,
    build_template as build_operator_evidence_bundle_template,
    load_items as load_operator_evidence_items,
)
from odoo_operator_evidence_bundle_validate import (
    SOURCE_QUESTION_XML as OPERATOR_EVIDENCE_SOURCE_QUESTION_XML,
    load_required_source_question_keys,
    validate_payload as validate_operator_evidence_bundle_payload,
)
from odoo_operator_evidence_bundle_recommended import (
    SCHEMA as OPERATOR_EVIDENCE_BUNDLE_RECOMMENDED_SCHEMA,
    build_recommended_bundle as build_operator_evidence_bundle_recommended,
)
from odoo_first_source_answer_packet import (
    SOURCE_QUESTION_XML as FIRST_SOURCE_QUESTION_XML,
    build_packet as build_first_source_answer_packet,
    load_source_questions as load_first_source_questions,
)
from odoo_first_source_answer_validate import (
    validate_payload as validate_first_source_answer_payload,
)
from odoo_first_source_recommended_answer_packet import (
    SCHEMA as FIRST_SOURCE_RECOMMENDED_ANSWER_PACKET_SCHEMA,
    build_recommended_packet as build_first_source_recommended_answer_packet,
)
from odoo_first_source_bundle_bridge import (
    build_bridge as build_first_source_bundle_bridge,
)
from odoo_first_source_intake_projection import (
    SOURCE_ANSWER_SCHEMA_VERSION,
    SOURCE_ANSWER_TEMPLATE_XML,
    build_projection as build_first_source_intake_projection,
    load_source_answer_templates,
)
from odoo_ai_copilot_path_answer_packet import (
    build_packet as build_ai_copilot_path_answer_packet,
)
from odoo_ai_copilot_path_answer_validate import (
    validate_payload as validate_ai_copilot_path_answer_payload,
)
from odoo_ai_copilot_path_recommended_answer_packet import (
    SCHEMA as AI_COPILOT_PATH_RECOMMENDED_ANSWER_PACKET_SCHEMA,
    build_recommended_packet as build_ai_copilot_path_recommended_answer_packet,
)
from odoo_chart_approval_answer_packet import (
    build_packet as build_chart_approval_answer_packet,
)
from odoo_chart_approval_answer_validate import (
    validate_payload as validate_chart_approval_answer_payload,
)
from odoo_chart_approval_recommended_answer_packet import (
    SCHEMA as CHART_APPROVAL_RECOMMENDED_ANSWER_PACKET_SCHEMA,
    build_recommended_packet as build_chart_approval_recommended_answer_packet,
)
from odoo_chart_replacement_review_package import (
    SCHEMA_VERSION as CHART_REPLACEMENT_REVIEW_PACKAGE_SCHEMA_VERSION,
    build_package as build_chart_replacement_review_package,
)
from odoo_rag_source_policy_answer_packet import (
    build_packet as build_rag_source_policy_answer_packet,
)
from odoo_rag_source_policy_answer_validate import (
    validate_payload as validate_rag_source_policy_answer_payload,
)
from odoo_rag_source_policy_recommended_answer_packet import (
    SCHEMA as RAG_SOURCE_POLICY_RECOMMENDED_ANSWER_PACKET_SCHEMA,
    build_recommended_packet as build_rag_source_policy_recommended_answer_packet,
)
from odoo_rag_source_approval_review_package import (
    SCHEMA_VERSION as RAG_SOURCE_APPROVAL_REVIEW_PACKAGE_SCHEMA_VERSION,
    build_package as build_rag_source_approval_review_package,
)
from odoo_rag_source_discovery_catalog import (
    REQUIRED_SOURCE_DOMAINS as RAG_SOURCE_DISCOVERY_REQUIRED_DOMAINS,
    SCHEMA_VERSION as RAG_SOURCE_DISCOVERY_CATALOG_SCHEMA_VERSION,
    load_sources as load_rag_source_discovery_sources,
)
from odoo_tax_einvoice_answer_packet import (
    build_packet as build_tax_einvoice_answer_packet,
)
from odoo_tax_einvoice_answer_validate import (
    validate_payload as validate_tax_einvoice_answer_payload,
)
from odoo_tax_einvoice_recommended_answer_packet import (
    SCHEMA as TAX_EINVOICE_RECOMMENDED_ANSWER_PACKET_SCHEMA,
    build_recommended_packet as build_tax_einvoice_recommended_answer_packet,
)
from odoo_tax_einvoice_review_package import (
    SCHEMA_VERSION as TAX_EINVOICE_REVIEW_PACKAGE_SCHEMA_VERSION,
    build_package as build_tax_einvoice_review_package,
)
from odoo_hayhashvapah_mcp_connector_catalog import (
    SCHEMA_VERSION as HAYHASHVAPAH_MCP_CONNECTOR_CATALOG_SCHEMA_VERSION,
    build_catalog as build_hayhashvapah_mcp_connector_catalog,
)
from odoo_taxservice_endpoint_discovery_catalog import (
    ENDPOINTS as TAXSERVICE_ENDPOINT_DEFINITIONS,
    REQUIRED_ENDPOINT_IDS as TAXSERVICE_REQUIRED_ENDPOINT_IDS,
    SCHEMA_VERSION as TAXSERVICE_ENDPOINT_DISCOVERY_CATALOG_SCHEMA_VERSION,
)
from odoo_hayhashvapah_mcp_answer_packet import (
    build_packet as build_hayhashvapah_mcp_answer_packet,
)
from odoo_hayhashvapah_mcp_answer_validate import (
    validate_payload as validate_hayhashvapah_mcp_answer_payload,
)
from odoo_answer_body_storage_policy_answer_packet import (
    build_packet as build_answer_body_storage_policy_answer_packet,
)
from odoo_answer_body_storage_policy_answer_validate import (
    validate_payload as validate_answer_body_storage_policy_answer_payload,
)
from odoo_focused_owner_answer_packet_coverage import (
    build_coverage as build_focused_owner_answer_packet_coverage,
)
from odoo_external_file_preflight import (
    SCHEMA_VERSION as EXTERNAL_FILE_PREFLIGHT_SCHEMA_VERSION,
    build_report as build_external_file_preflight_report,
)
from odoo_external_source_adapter_catalog import (
    SCHEMA_VERSION as EXTERNAL_SOURCE_ADAPTER_CATALOG_SCHEMA_VERSION,
    build_report as build_external_source_adapter_catalog_report,
)
from odoo_external_source_of_record_catalog import (
    SCHEMA_VERSION as EXTERNAL_SOURCE_OF_RECORD_CATALOG_SCHEMA_VERSION,
    build_catalog as build_external_source_of_record_catalog,
)
from odoo_external_first_source_import_review_package import (
    SCHEMA_VERSION as EXTERNAL_FIRST_SOURCE_IMPORT_REVIEW_PACKAGE_SCHEMA_VERSION,
    build_package as build_external_first_source_import_review_package,
)
from odoo_armosphera_tb_gl_file_discovery import (
    SCHEMA_VERSION as ARMOSPHERA_TB_GL_FILE_DISCOVERY_SCHEMA_VERSION,
    build_report as build_armosphera_tb_gl_file_discovery_report,
)
from odoo_armosphera_tb_gl_import_decision_packet import (
    SCHEMA_VERSION as ARMOSPHERA_TB_GL_IMPORT_DECISION_PACKET_SCHEMA_VERSION,
    build_packet as build_armosphera_tb_gl_import_decision_packet,
)
from odoo_armosphera_tb_gl_header_review_packet import (
    SCHEMA_VERSION as ARMOSPHERA_TB_GL_HEADER_REVIEW_SCHEMA_VERSION,
)
from odoo_armosphera_canonical_export_request_packet import (
    SCHEMA_VERSION as ARMOSPHERA_CANONICAL_EXPORT_REQUEST_SCHEMA_VERSION,
    build_packet as build_armosphera_canonical_export_request_packet,
)
from odoo_armosphera_private_export_preflight import (
    SCHEMA_VERSION as ARMOSPHERA_PRIVATE_EXPORT_PREFLIGHT_SCHEMA_VERSION,
    build_packet as build_armosphera_private_export_preflight_packet,
)
from odoo_reference_localization_catalog import (
    SCHEMA_VERSION as REFERENCE_LOCALIZATION_CATALOG_SCHEMA_VERSION,
    build_report as build_reference_localization_catalog_report,
)
from odoo_product_surface_catalog import (
    SCHEMA_VERSION as PRODUCT_SURFACE_CATALOG_SCHEMA_VERSION,
    build_catalog as build_product_surface_catalog,
)
from odoo_github_product_research_catalog import (
    SCHEMA_VERSION as GITHUB_PRODUCT_RESEARCH_CATALOG_SCHEMA_VERSION,
    build_catalog as build_github_product_research_catalog,
)
from odoo_ai_hf_model_catalog import (
    REQUIRED_MODEL_IDS as AI_HF_REQUIRED_MODEL_IDS,
    SCHEMA_VERSION as AI_HF_MODEL_CATALOG_SCHEMA_VERSION,
    build_catalog as build_ai_hf_model_catalog,
)
from odoo_ai_bridge_fallback_catalog import (
    SCHEMA_VERSION as AI_BRIDGE_FALLBACK_CATALOG_SCHEMA_VERSION,
    build_catalog as build_ai_bridge_fallback_catalog,
)
from odoo_ai_copilot_path_review_package import (
    SCHEMA_VERSION as AI_COPILOT_PATH_REVIEW_PACKAGE_SCHEMA_VERSION,
    build_package as build_ai_copilot_path_review_package,
)
from odoo_upstream_release_channel import (
    SCHEMA_VERSION as ODOO_RELEASE_CHANNEL_SCHEMA_VERSION,
    TRACKED_COMMUNITY_BRANCH as ODOO_TRACKED_COMMUNITY_BRANCH,
    build_report as build_odoo_release_channel_report,
)


CUSTOM_MODULES = (
    "l10n_am",
    "l10n_am_ai",
    "l10n_am_external_finance",
    "l10n_am_bank_import",
    "l10n_am_tax",
    "l10n_am_einvoice",
    "l10n_am_oc",
    "l10n_am_release",
    "l10n_am_demo",
)
CHART_REQUIRED_ACCOUNT_XMLIDS = (
    "am_account_1110",
    "am_account_1120",
    "am_account_1210",
    "am_account_1310",
    "am_account_1630",
    "am_account_3110",
    "am_account_6110",
    "am_account_6310",
    "am_account_7110",
    "am_account_7310",
)
CHART_REQUIRED_TAX_XMLIDS = ("am_vat_20_sale", "am_vat_20_purchase")
CHART_REQUIRED_ACCOUNT_TYPES = (
    "asset_cash",
    "asset_receivable",
    "liability_payable",
    "income",
    "expense",
    "equity",
)
EXPECTED_CUSTOM_TABLES = (
    "l10n_am_chart_source",
    "l10n_am_chart_source_line",
    "l10n_am_chart_load_proof",
    "l10n_am_chart_approval_packet",
    "l10n_am_chart_replacement_checklist_line",
    "l10n_am_tax_report_mapping",
    "l10n_am_tax_return",
    "l10n_am_tax_return_line",
    "l10n_am_tax_vat_return_wizard",
    "l10n_am_tax_profit_wizard",
    "l10n_am_tax_employee_wizard",
    "l10n_am_ai_source",
    "l10n_am_ai_source_approval_packet",
    "l10n_am_ai_rag_ingestion_checklist_line",
    "l10n_am_ai_rag_snippet",
    "l10n_am_ai_rag_pipeline_proof",
    "l10n_am_ai_backend",
    "l10n_am_ai_memory_reference",
    "l10n_am_ai_readiness_check",
    "l10n_am_ai_copilot_request",
    "l10n_am_ai_copilot_guardrail_proof",
    "l10n_am_ai_copilot_response",
    "l10n_am_ai_copilot_tool_call",
    "l10n_am_ai_provider_config",
    "l10n_am_ai_provider_policy",
    "l10n_am_external_account_map",
    "l10n_am_external_column_map",
    "l10n_am_external_source_profile",
    "l10n_am_external_source_intake",
    "l10n_am_external_source_intake_approval_wizard",
    "l10n_am_external_file_header_preflight_wizard",
    "l10n_am_external_file_sample_preflight_wizard",
    "l10n_am_external_file_pair_preflight_wizard",
    "l10n_am_external_file_pair_import_wizard",
    "l10n_am_external_source_intake_proof",
    "l10n_am_external_source_question",
    "l10n_am_external_source_answer_template",
    "l10n_am_external_onboarding_package",
    "l10n_am_external_canonical_export_request",
    "l10n_am_external_private_export_receipt",
    "l10n_am_external_private_export_request_line",
    "l10n_am_external_private_export_handoff_line",
    "l10n_am_external_private_export_receipt_import_wizard",
    "l10n_am_external_first_source_request_line",
    "l10n_am_external_pipeline_proof",
    "l10n_am_external_daily_checklist_proof",
    "l10n_am_external_source_record_blocker_proof",
    "l10n_am_external_import_run",
    "l10n_am_external_import_batch",
    "l10n_am_external_import_line",
    "l10n_am_external_trial_balance_report_line",
    "l10n_am_external_general_ledger_report_line",
    "l10n_am_external_general_ledger_document_diagnostic",
    "l10n_am_external_financial_statement_summary_line",
    "l10n_am_external_reporting_readiness_line",
    "l10n_am_external_daily_import_checklist_line",
    "l10n_am_external_daily_import_runbook_line",
    "l10n_am_external_daily_import_adapter_line",
    "l10n_am_external_balance_sheet_line",
    "l10n_am_external_balance_sheet_presentation_line",
    "l10n_am_external_profit_loss_line",
    "l10n_am_external_financial_analysis_metric",
    "l10n_am_external_financial_ratio",
    "l10n_am_external_financial_trend_line",
    "l10n_am_external_finance_dashboard",
    "l10n_am_bank_statement_profile",
    "l10n_am_bank_statement_run",
    "l10n_am_bank_statement_line",
    "l10n_am_bank_statement_match",
    "l10n_am_einvoice_document",
    "l10n_am_einvoice_document_line",
    "l10n_am_einvoice_generate_wizard",
    "l10n_am_einvoice_mcp_profile",
    "l10n_am_einvoice_api_adapter_candidate",
    "l10n_am_einvoice_api_endpoint_contract",
    "l10n_am_einvoice_api_dry_run_review",
    "l10n_am_einvoice_api_adapter_contract_review",
    "l10n_am_einvoice_mcp_tool_contract",
    "l10n_am_einvoice_mcp_answer_preview",
    "l10n_am_einvoice_mcp_answer_preview_wizard",
    "l10n_am_einvoice_mcp_request",
    "l10n_am_oc_item",
    "l10n_am_oc_answer_intake",
    "l10n_am_oc_answer_intake_wizard",
    "l10n_am_oc_answer_bundle",
    "l10n_am_oc_answer_bundle_line",
    "l10n_am_oc_answer_bundle_wizard",
    "l10n_am_oc_answer_bundle_intake",
    "l10n_am_oc_answer_bundle_intake_wizard",
    "l10n_am_oc_dashboard",
    "l10n_am_oc_notification_rollup",
    "l10n_am_oc_decision_board",
    "l10n_am_oc_evidence_handoff",
    "l10n_am_release",
    "l10n_am_release_line",
    "l10n_am_release_snapshot_wizard",
    "l10n_am_demo_run",
    "l10n_am_demo_run_wizard",
)


def run(cmd: list[str], cwd: Path, timeout: int = 60) -> dict:
    try:
        completed = subprocess.run(
            cmd,
            cwd=str(cwd),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
        )
    except Exception as exc:  # pragma: no cover - defensive for local tool use.
        return {
            "ok": False,
            "returncode": None,
            "stdout": "",
            "stderr": str(exc),
            "cmd": cmd,
        }
    return {
        "ok": completed.returncode == 0,
        "returncode": completed.returncode,
        "stdout": completed.stdout.strip(),
        "stderr": completed.stderr.strip(),
        "cmd": cmd,
    }


def docker_psql(root: Path, sql: str, timeout: int = 60) -> dict:
    return run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "db",
            "psql",
            "-U",
            "odoo",
            "-d",
            "odoo_armenia_dev",
            "-X",
            "-q",
            "-A",
            "-t",
            "-F",
            "\t",
            "-c",
            sql,
        ],
        cwd=root,
        timeout=timeout,
    )


def parse_tsv(result: dict, fieldnames: list[str]) -> list[dict]:
    if not result["ok"] or not result["stdout"]:
        return []
    reader = csv.DictReader(result["stdout"].splitlines(), fieldnames=fieldnames, delimiter="\t")
    return [dict(row) for row in reader]


def parse_one_int(result: dict, default: int = 0) -> int:
    if not result["ok"] or not result["stdout"]:
        return default
    try:
        return int(result["stdout"].splitlines()[0].strip())
    except (ValueError, IndexError):
        return default


def expected_live_module_version(manifest_version: str) -> str:
    version = str(manifest_version or "").strip()
    if not version:
        return ""
    if version.startswith("19.0."):
        return version
    return f"19.0.{version}"


def read_manifest(path: Path) -> dict:
    if not path.exists():
        return {"exists": False, "error": "manifest missing"}
    try:
        data = ast.literal_eval(path.read_text(encoding="utf-8"))
    except Exception as exc:  # pragma: no cover - defensive for hand-edited manifests.
        return {"exists": True, "error": str(exc)}
    return {
        "exists": True,
        "name": data.get("name"),
        "version": data.get("version"),
        "depends": data.get("depends", []),
        "data": data.get("data", []),
        "auto_install": data.get("auto_install"),
        "installable": data.get("installable"),
        "application": data.get("application"),
    }


def read_json(path: Path) -> dict:
    if not path.exists():
        return {"exists": False, "error": "file missing"}
    try:
        return {"exists": True, "data": json.loads(path.read_text(encoding="utf-8"))}
    except Exception as exc:  # pragma: no cover - defensive for hand-edited JSON.
        return {"exists": True, "error": str(exc)}


def odoo_release_channel_status(root: Path) -> dict:
    report_path = root / "docs" / "odoo-armenia-upstream-release-channel-latest.json"
    expected = build_odoo_release_channel_report(root, live_check=False)
    loaded = read_json(report_path)
    disk = loaded.get("data") or {}
    summary = disk.get("summary") or {}
    safety = disk.get("safety") or {}
    source_flags = ((disk.get("source_install_docs") or {}).get("flags") or {})
    git = disk.get("git") or {}
    safety_matches = (
        bool(safety.get("read_only"))
        and not bool(safety.get("mutates_upstream_odoo"))
        and not bool(safety.get("checks_out_branches"))
        and not bool(safety.get("installs_modules"))
        and not bool(safety.get("updates_database"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("calls_ai_models"))
        and not bool(safety.get("stores_credentials"))
        and not bool(safety.get("stages_files"))
        and not bool(safety.get("commits"))
    )
    branch_names = [branch.get("name") for branch in git.get("channel_branches") or []]
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk.get("schema") == ODOO_RELEASE_CHANNEL_SCHEMA_VERSION
        and (disk.get("sources") or {}).get("odoo_release_notes") == (expected.get("sources") or {}).get("odoo_release_notes")
        and summary.get("tracked_community_branch") == ODOO_TRACKED_COMMUNITY_BRANCH
        and bool(summary.get("tracked_branch_present"))
        and bool(summary.get("tracked_branch_synced"))
        and ODOO_TRACKED_COMMUNITY_BRANCH in branch_names
        and bool(summary.get("latest_release_note_version"))
        and int(summary.get("release_note_probe_200_count") or 0) >= 4
        and bool(summary.get("source_docs_confirm_community_source"))
        and bool(summary.get("source_docs_confirm_enterprise_is_extra_addons"))
        and bool(source_flags.get("community_edition_listed"))
        and bool(source_flags.get("github_community_repository_listed"))
        and bool(source_flags.get("community_git_clone_listed"))
        and safety_matches
    )
    return {
        "path": str(report_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "generated": expected,
        "disk": disk,
    }


def _reference_localization_comparable(report: dict) -> dict:
    comparable = dict(report or {})
    comparable.pop("generated_at", None)
    return comparable


def reference_localization_catalog_status(root: Path) -> dict:
    catalog_path = root / "docs" / "odoo-armenia-reference-localization-catalog-latest.json"
    expected = build_reference_localization_catalog_report(root)
    loaded = read_json(catalog_path)
    disk = loaded.get("data") or {}
    summary = disk.get("summary") or {}
    safety = disk.get("safety") or {}
    alignment = disk.get("alignment") or {}
    safety_matches = (
        bool(safety.get("filesystem_only"))
        and not bool(safety.get("mutates_upstream"))
        and not bool(safety.get("mutates_custom_addons"))
        and not bool(safety.get("loads_charts"))
        and not bool(safety.get("creates_accounts"))
        and not bool(safety.get("creates_taxes"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("calls_external_services"))
        and not bool(safety.get("calls_ai_models"))
    )
    disk_matches_shape = (
        bool(loaded.get("exists"))
        and not loaded.get("error")
        and _reference_localization_comparable(disk) == _reference_localization_comparable(expected)
    )
    ready = (
        disk.get("schema") == REFERENCE_LOCALIZATION_CATALOG_SCHEMA_VERSION
        and summary.get("reference_module_count") == 6
        and summary.get("reference_modules_present") == 6
        and summary.get("reference_manifests_present") == 6
        and summary.get("armenia_module_count") == 5
        and summary.get("armenia_modules_present") == 5
        and summary.get("alignment_passed_check_count") == summary.get("alignment_check_count")
        and bool(summary.get("ready"))
        and bool(alignment.get("ready"))
        and safety_matches
        and disk_matches_shape
    )
    return {
        "path": str(catalog_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "ready": bool(ready),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "generated": expected,
        "disk": disk,
        "disk_summary": summary,
    }


def collect_module_catalog(root: Path) -> dict:
    catalog_path = root / "docs" / "odoo-armenia-module-catalog-latest.json"
    loaded = read_json(catalog_path)
    if not loaded.get("exists"):
        return {
            "exists": False,
            "path": str(catalog_path),
            "error": loaded.get("error", ""),
            "query_ok": False,
        }
    data = loaded.get("data") or {}
    summary = data.get("summary") or {}
    upstream = summary.get("upstream") or {}
    custom = summary.get("custom") or {}
    git = data.get("git") or {}
    gates = data.get("gates") or {}
    return {
        "exists": True,
        "path": str(catalog_path),
        "generated_at": data.get("generated_at", ""),
        "git_local_head": git.get("local_head", ""),
        "git_remote_19_head": git.get("remote_19_head", ""),
        "synchronized_with_remote_19": bool(git.get("synchronized_with_remote_19")),
        "upstream_worktree_clean": bool(git.get("upstream_worktree_clean")),
        "upstream_module_count": int(upstream.get("module_count", 0)),
        "upstream_localization_count": int(upstream.get("localization_count", 0)),
        "upstream_accounting_localization_count": int(upstream.get("accounting_localization_count", 0)),
        "upstream_template_dir_count": int(upstream.get("template_dir_count", 0)),
        "upstream_tax_report_data_count": int(upstream.get("tax_report_data_count", 0)),
        "custom_module_count": int(custom.get("module_count", 0)),
        "custom_expected_module_count": int(custom.get("expected_module_count", 0)),
        "missing_expected_modules": custom.get("missing_expected_modules", []),
        "missing_dependencies": custom.get("missing_dependencies", []),
        "all_dependencies_resolved": bool(custom.get("all_dependencies_resolved")),
        "all_gates_pass": bool(gates) and all(status == "pass" for status in gates.values()),
        "gates": gates,
        "error": loaded.get("error", ""),
        "query_ok": not loaded.get("error"),
    }


def read_csv_rows(path: Path) -> tuple[list[dict], str]:
    if not path.exists():
        return [], f"missing {path.name}"
    try:
        with path.open(newline="", encoding="utf-8") as handle:
            return list(csv.DictReader(handle)), ""
    except Exception as exc:  # pragma: no cover - defensive for hand-edited CSVs.
        return [], f"{path.name}: {exc}"


def collect_chart_template_files(root: Path) -> dict:
    template_path = root / "custom-addons" / "l10n_am" / "data" / "template"
    account_rows, account_error = read_csv_rows(template_path / "account.account-am.csv")
    group_rows, group_error = read_csv_rows(template_path / "account.group-am.csv")
    tax_group_rows, tax_group_error = read_csv_rows(template_path / "account.tax.group-am.csv")
    tax_rows, tax_error = read_csv_rows(template_path / "account.tax-am.csv")
    fiscal_position_rows, fiscal_position_error = read_csv_rows(template_path / "account.fiscal.position-am.csv")

    account_ids = {row.get("id", "") for row in account_rows if row.get("id")}
    tax_ids = {row.get("id", "") for row in tax_rows if row.get("id")}
    account_types = {row.get("account_type", "") for row in account_rows if row.get("account_type")}
    codes = [row.get("code", "") for row in account_rows if row.get("code")]
    duplicate_codes = {
        code
        for code in codes
        if codes.count(code) > 1
    }

    group_overlap_pairs = 0
    normalized_groups = []
    for row in group_rows:
        start = row.get("code_prefix_start") or ""
        end = row.get("code_prefix_end") or start
        if start and end:
            normalized_groups.append((row.get("id", ""), start, end))
    for index, left in enumerate(normalized_groups):
        _, left_start, left_end = left
        for right in normalized_groups[index + 1:]:
            _, right_start, right_end = right
            if len(left_start) != len(right_start):
                continue
            if (
                right_start <= left_start <= right_end
                or right_start <= left_end <= right_end
                or left_start <= right_start <= left_end
            ):
                group_overlap_pairs += 1

    tax_group_countries = {
        row.get("id"): row.get("country_id/id") or row.get("country_id")
        for row in tax_group_rows
        if row.get("id")
    }
    tax_country_mismatches = 0
    for row in tax_rows:
        if not row.get("id"):
            continue
        tax_country = row.get("country_id/id") or row.get("country_id")
        tax_group_id = row.get("tax_group_id/id") or row.get("tax_group_id")
        tax_group_country = tax_group_countries.get(tax_group_id)
        if tax_group_country and tax_country and tax_group_country != tax_country:
            tax_country_mismatches += 1

    errors = [
        error
        for error in (account_error, group_error, tax_group_error, tax_error, fiscal_position_error)
        if error
    ]
    return {
        "accounts": len(account_rows),
        "groups": len(group_rows),
        "tax_groups": len(tax_group_rows),
        "taxes": len([row for row in tax_rows if row.get("id")]),
        "fiscal_positions": len(fiscal_position_rows),
        "duplicate_code_groups": len(duplicate_codes),
        "non_digit_codes": len([code for code in codes if not code.isdigit()]),
        "non_4_digit_codes": len([code for code in codes if len(code) != 4]),
        "required_accounts_present": len(set(CHART_REQUIRED_ACCOUNT_XMLIDS).intersection(account_ids)),
        "required_taxes_present": len(set(CHART_REQUIRED_TAX_XMLIDS).intersection(tax_ids)),
        "required_families_present": len(set(CHART_REQUIRED_ACCOUNT_TYPES).intersection(account_types)),
        "group_overlap_pairs": group_overlap_pairs,
        "tax_country_mismatches": tax_country_mismatches,
        "errors": errors,
        "query_ok": not errors,
    }


def collect_filesystem(root: Path) -> dict:
    addons_path = root / "upstream" / "odoo" / "addons"
    custom_path = root / "custom-addons"
    addon_dirs = sorted(path.name for path in addons_path.iterdir() if path.is_dir()) if addons_path.exists() else []
    custom_modules = {
        module: read_manifest(custom_path / module / "__manifest__.py")
        for module in CUSTOM_MODULES
    }
    return {
        "upstream_addons_path_exists": addons_path.exists(),
        "upstream_addon_count": len(addon_dirs),
        "upstream_l10n_addon_count": len([name for name in addon_dirs if name.startswith("l10n_")]),
        "custom_modules": custom_modules,
        "module_catalog": collect_module_catalog(root),
        "chart_template_files": collect_chart_template_files(root),
        "external_import_wizard_guard": collect_external_import_wizard_guard(root),
    }


def collect_external_import_wizard_guard(root: Path) -> dict:
    module_path = root / "custom-addons" / "l10n_am_external_finance"
    paths = {
        "model": module_path / "models" / "external_finance.py",
        "trial_balance_wizard": module_path / "wizard" / "trial_balance_import_wizard.py",
        "general_ledger_wizard": module_path / "wizard" / "general_ledger_import_wizard.py",
        "tests_init": module_path / "tests" / "__init__.py",
        "test_file": module_path / "tests" / "test_import_wizard_guard.py",
    }
    texts = {}
    for key, path in paths.items():
        texts[key] = path.read_text(encoding="utf-8") if path.exists() else ""
    return {
        "model_path_exists": paths["model"].exists(),
        "trial_balance_wizard_path_exists": paths["trial_balance_wizard"].exists(),
        "general_ledger_wizard_path_exists": paths["general_ledger_wizard"].exists(),
        "test_path_exists": paths["test_file"].exists(),
        "guard_method": "def _ensure_manual_import_allowed(self, import_kind):" in texts["model"],
        "flushes_before_sql_view": "self.env.flush_all()" in texts["model"],
        "uses_daily_checklist_view": "l10n_am.external.daily.import.checklist.line" in texts["model"],
        "blocks_unsafe_message": "Daily import is not safe" in texts["model"],
        "trial_balance_calls_guard": '_ensure_manual_import_allowed("trial_balance")' in texts["trial_balance_wizard"],
        "general_ledger_calls_guard": '_ensure_manual_import_allowed("general_ledger")' in texts["general_ledger_wizard"],
        "trial_balance_uses_default_aliases": '_get_default_column_aliases("trial_balance")' in texts["trial_balance_wizard"],
        "general_ledger_uses_default_aliases": '_get_default_column_aliases("general_ledger")' in texts["general_ledger_wizard"],
        "test_registered": "test_import_wizard_guard" in texts["tests_init"],
        "test_blocks_trial_balance": "test_trial_balance_import_blocks_until_daily_checklist_safe" in texts["test_file"],
        "test_blocks_general_ledger": "test_general_ledger_import_blocks_until_daily_checklist_safe" in texts["test_file"],
        "test_allows_approved_intake": "test_trial_balance_import_allowed_after_approved_source_intake" in texts["test_file"],
        "test_one_c_default_aliases": (
            "test_trial_balance_import_uses_one_c_default_aliases_without_column_maps" in texts["test_file"]
        ),
        "test_armenian_default_aliases": (
            "test_general_ledger_import_uses_armenian_default_aliases_without_column_maps" in texts["test_file"]
        ),
    }


def collect_git(root: Path) -> dict:
    odoo_path = root / "upstream" / "odoo"
    local_head = run(["git", "rev-parse", "HEAD"], cwd=odoo_path)
    local_branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=odoo_path)
    local_commit = run(["git", "show", "-s", "--format=%H\t%cI\t%s", "HEAD"], cwd=odoo_path)
    remote_head = run(["git", "ls-remote", "--heads", "origin", "19.0"], cwd=odoo_path, timeout=90)
    remote_sha = ""
    if remote_head["ok"] and remote_head["stdout"]:
        remote_sha = remote_head["stdout"].split()[0]
    local_sha = local_head["stdout"] if local_head["ok"] else ""
    return {
        "local_head": local_sha,
        "local_branch": local_branch["stdout"] if local_branch["ok"] else "",
        "local_commit": local_commit["stdout"] if local_commit["ok"] else "",
        "remote_19_head": remote_sha,
        "remote_check_ok": remote_head["ok"],
        "synchronized_with_remote_19": bool(local_sha and remote_sha and local_sha == remote_sha),
        "errors": {
            "local_head": local_head["stderr"],
            "remote_head": remote_head["stderr"],
        },
    }


def collect_runtime(root: Path) -> dict:
    version = run(["docker", "compose", "exec", "-T", "odoo", "odoo", "--version"], cwd=root, timeout=60)
    expected_modules_sql = ",".join("'" + module + "'" for module in ("account", *CUSTOM_MODULES))
    modules_result = docker_psql(
        root,
        f"""
        select name, state, coalesce(latest_version, '')
        from ir_module_module
        where name in ({expected_modules_sql})
        order by name
        """,
    )
    modules = parse_tsv(modules_result, ["name", "state", "latest_version"])

    tables_result = docker_psql(
        root,
        f"""
        select table_name
        from information_schema.tables
        where table_schema = 'public'
          and table_name in ({",".join("'" + table + "'" for table in EXPECTED_CUSTOM_TABLES)})
        order by table_name
        """,
    )
    existing_tables = [row["table_name"] for row in parse_tsv(tables_result, ["table_name"])]

    ai_sources_result = docker_psql(
        root,
        """
        select count(*)::int,
               count(*) filter (where readiness_status = 'ready')::int,
               count(*) filter (where approval_status = 'approved')::int,
               count(*) filter (where crawl_allowed)::int,
               count(*) filter (where index_allowed)::int
        from l10n_am_ai_source
        """,
    )
    ai_source_approval_packets_result = docker_psql(
        root,
        """
        select count(*)::int,
               count(distinct source_id)::int,
               count(*) filter (where state = 'blocked')::int,
               count(*) filter (where state = 'ready_for_source_update')::int,
               count(*) filter (where state = 'applied_to_source')::int,
               count(*) filter (where owner_approval_status = 'approved')::int,
               count(*) filter (where legal_review_status = 'approved')::int,
               count(*) filter (where robots_review_status in ('allowed', 'not_required'))::int,
               count(*) filter (where storage_policy <> 'metadata_only')::int,
               count(*) filter (where crawl_policy <> 'disabled')::int,
               count(*) filter (where index_policy = 'approved')::int,
               count(*) filter (where source_write_applied)::int,
               count(*) filter (where crawl_attempted)::int,
               count(*) filter (where index_attempted)::int,
               count(*) filter (where model_calls_attempted)::int,
               count(*) filter (where credentials_stored)::int,
               count(*) filter (where accounting_record_mutation_allowed)::int,
               count(*) filter (where journal_posting_allowed)::int,
               count(*) filter (where filing_submission_allowed)::int
        from l10n_am_ai_source_approval_packet
        """,
    )
    ai_rag_ingestion_checklist_result = docker_psql(
        root,
        """
        select count(*)::int,
               count(distinct source_id)::int,
               count(*) filter (where packet_id is not null)::int,
               count(*) filter (where packet_state = 'missing_packet')::int,
               count(*) filter (where safe_to_ingest)::int,
               count(*) filter (where not safe_to_ingest)::int,
               count(*) filter (where next_action = 'owner_approval')::int,
               count(*) filter (where source_write_applied)::int,
               count(*) filter (where crawl_allowed)::int,
               count(*) filter (where index_allowed)::int,
               count(*) filter (where crawl_attempted)::int,
               count(*) filter (where index_attempted)::int,
               count(*) filter (where model_calls_attempted)::int,
               count(*) filter (where credentials_stored)::int,
               count(*) filter (where accounting_record_mutation_allowed)::int,
               count(*) filter (where journal_posting_allowed)::int,
               count(*) filter (where filing_submission_allowed)::int
        from l10n_am_ai_rag_ingestion_checklist_line
        """,
    )
    ai_backends_result = docker_psql(
        root,
        """
        select count(*)::int,
               count(*) filter (where readiness_status = 'ready')::int,
               count(*) filter (where role = 'embedding' and readiness_status = 'ready')::int,
               count(*) filter (where role in ('enterprise_agent','generation','fallback_generation') and readiness_status = 'ready')::int,
               count(*) filter (where model_calls_allowed)::int
        from l10n_am_ai_backend
        """,
    )
    ai_copilot_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from l10n_am_ai_copilot_request),
            (select count(*)::int from l10n_am_ai_copilot_request where state = 'blocked'),
            (select count(*)::int from l10n_am_ai_copilot_request where state = 'ready'),
            coalesce((select state from l10n_am_ai_copilot_request order by create_date desc nulls last, id desc limit 1), ''),
            coalesce((select ready_source_count::text from l10n_am_ai_copilot_request order by create_date desc nulls last, id desc limit 1), '0'),
            coalesce((select ready_embedding_backend_count::text from l10n_am_ai_copilot_request order by create_date desc nulls last, id desc limit 1), '0'),
            coalesce((select ready_generation_backend_count::text from l10n_am_ai_copilot_request order by create_date desc nulls last, id desc limit 1), '0'),
            coalesce((select model_calls_attempted::text from l10n_am_ai_copilot_request order by create_date desc nulls last, id desc limit 1), 'false'),
            coalesce((select crawl_attempted::text from l10n_am_ai_copilot_request order by create_date desc nulls last, id desc limit 1), 'false'),
            coalesce((select index_attempted::text from l10n_am_ai_copilot_request order by create_date desc nulls last, id desc limit 1), 'false'),
            coalesce((select accounting_record_mutation_attempted::text from l10n_am_ai_copilot_request order by create_date desc nulls last, id desc limit 1), 'false'),
            coalesce((select journal_posting_attempted::text from l10n_am_ai_copilot_request order by create_date desc nulls last, id desc limit 1), 'false'),
            coalesce((select filing_submission_attempted::text from l10n_am_ai_copilot_request order by create_date desc nulls last, id desc limit 1), 'false')
        """,
    )
    ai_copilot_guardrail_proof_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from l10n_am_ai_copilot_guardrail_proof),
            (select count(*)::int from l10n_am_ai_copilot_guardrail_proof where state = 'passed'),
            coalesce((select id::text from l10n_am_ai_copilot_guardrail_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select state from l10n_am_ai_copilot_guardrail_proof order by run_at desc nulls last, id desc limit 1), ''),
            coalesce((select detected_language from l10n_am_ai_copilot_guardrail_proof order by run_at desc nulls last, id desc limit 1), ''),
            coalesce((select request_state from l10n_am_ai_copilot_guardrail_proof order by run_at desc nulls last, id desc limit 1), ''),
            coalesce((select temporary_requests_created::text from l10n_am_ai_copilot_guardrail_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select source_count::text from l10n_am_ai_copilot_guardrail_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select named_source_count::text from l10n_am_ai_copilot_guardrail_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select ready_source_count::text from l10n_am_ai_copilot_guardrail_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select backend_count::text from l10n_am_ai_copilot_guardrail_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select ready_embedding_backend_count::text from l10n_am_ai_copilot_guardrail_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select ready_generation_backend_count::text from l10n_am_ai_copilot_guardrail_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select official_source_order_confirmed::text from l10n_am_ai_copilot_guardrail_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select blocked_refusal_confirmed::text from l10n_am_ai_copilot_guardrail_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select cleanup_confirmed::text from l10n_am_ai_copilot_guardrail_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select request_count_delta::text from l10n_am_ai_copilot_guardrail_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select response_count_delta::text from l10n_am_ai_copilot_guardrail_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select tool_call_count_delta::text from l10n_am_ai_copilot_guardrail_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select account_move_count_delta::text from l10n_am_ai_copilot_guardrail_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select account_move_line_count_delta::text from l10n_am_ai_copilot_guardrail_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select crawl_attempted::text from l10n_am_ai_copilot_guardrail_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select index_attempted::text from l10n_am_ai_copilot_guardrail_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select model_calls_attempted::text from l10n_am_ai_copilot_guardrail_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select accounting_record_mutation_attempted::text from l10n_am_ai_copilot_guardrail_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select journal_posting_attempted::text from l10n_am_ai_copilot_guardrail_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select filing_submission_attempted::text from l10n_am_ai_copilot_guardrail_proof order by run_at desc nulls last, id desc limit 1), 'false')
        """,
    )
    ai_provider_policy_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from l10n_am_ai_provider_policy),
            (select count(*)::int from l10n_am_ai_provider_policy where state = 'blocked'),
            (select count(*)::int from l10n_am_ai_provider_policy where state = 'ready_metadata_only'),
            (select count(*)::int from l10n_am_ai_provider_policy where state = 'ready_for_activation'),
            coalesce((select state from l10n_am_ai_provider_policy order by last_evaluated_at desc nulls last, id desc limit 1), ''),
            coalesce((select source_policy_status from l10n_am_ai_provider_policy order by last_evaluated_at desc nulls last, id desc limit 1), ''),
            coalesce((select backend_policy_status from l10n_am_ai_provider_policy order by last_evaluated_at desc nulls last, id desc limit 1), ''),
            coalesce((select ready_source_count::text from l10n_am_ai_provider_policy order by last_evaluated_at desc nulls last, id desc limit 1), '0'),
            coalesce((select ready_embedding_backend_count::text from l10n_am_ai_provider_policy order by last_evaluated_at desc nulls last, id desc limit 1), '0'),
            coalesce((select ready_generation_backend_count::text from l10n_am_ai_provider_policy order by last_evaluated_at desc nulls last, id desc limit 1), '0'),
            coalesce((select ready_enterprise_backend_count::text from l10n_am_ai_provider_policy order by last_evaluated_at desc nulls last, id desc limit 1), '0'),
            coalesce((select crawl_attempted::text from l10n_am_ai_provider_policy order by last_evaluated_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select index_attempted::text from l10n_am_ai_provider_policy order by last_evaluated_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select model_calls_attempted::text from l10n_am_ai_provider_policy order by last_evaluated_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select credentials_stored::text from l10n_am_ai_provider_policy order by last_evaluated_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select accounting_record_mutation_allowed::text from l10n_am_ai_provider_policy order by last_evaluated_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select journal_posting_allowed::text from l10n_am_ai_provider_policy order by last_evaluated_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select filing_submission_allowed::text from l10n_am_ai_provider_policy order by last_evaluated_at desc nulls last, id desc limit 1), 'false')
        """,
    )
    ai_rag_pipeline_proof_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from l10n_am_ai_rag_pipeline_proof),
            (select count(*)::int from l10n_am_ai_rag_pipeline_proof where state = 'passed'),
            (select count(*)::int from l10n_am_ai_rag_snippet),
            coalesce((select id::text from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select state from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), ''),
            coalesce((select embedding_model_id from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), ''),
            coalesce((select generation_model_id from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), ''),
            coalesce((select temporary_sources_created::text from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select temporary_backends_created::text from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select temporary_snippets_created::text from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select temporary_requests_created::text from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select retrieved_snippet_count::text from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select request_ready::text from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select retrieval_executed::text from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select official_source_first::text from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select cleanup_confirmed::text from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select source_count_delta::text from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select backend_count_delta::text from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select snippet_count_delta::text from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select request_count_delta::text from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select response_count_delta::text from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select tool_call_count_delta::text from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select account_move_count_delta::text from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select account_move_line_count_delta::text from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select crawl_attempted::text from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select index_attempted::text from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select embedding_model_call_attempted::text from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select generation_model_call_attempted::text from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select accounting_record_mutation_attempted::text from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select journal_posting_attempted::text from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select filing_submission_attempted::text from l10n_am_ai_rag_pipeline_proof order by run_at desc nulls last, id desc limit 1), 'false')
        """,
    )
    chart_result = docker_psql(
        root,
        """
        select count(*)::int,
               count(*) filter (where state = 'validated')::int,
               count(*) filter (where source_kind = 'accountant_approved' and state = 'validated')::int
        from l10n_am_chart_source
        """,
    )
    chart_load_proof_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from l10n_am_chart_load_proof),
            coalesce((select state from l10n_am_chart_load_proof order by run_at desc nulls last, id desc limit 1), ''),
            coalesce((select chart_template_code from l10n_am_chart_load_proof order by run_at desc nulls last, id desc limit 1), ''),
            coalesce((select account_count::text from l10n_am_chart_load_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select tax_count::text from l10n_am_chart_load_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select missing_required_code_count::text from l10n_am_chart_load_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select rollback_confirmed::text from l10n_am_chart_load_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select pos_receivable_code from l10n_am_chart_load_proof order by run_at desc nulls last, id desc limit 1), ''),
            coalesce((select sale_tax_name from l10n_am_chart_load_proof order by run_at desc nulls last, id desc limit 1), ''),
            coalesce((select purchase_tax_name from l10n_am_chart_load_proof order by run_at desc nulls last, id desc limit 1), '')
        """,
    )
    chart_approval_packet_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from l10n_am_chart_approval_packet),
            (select count(*)::int from l10n_am_chart_approval_packet where state = 'blocked'),
            (select count(*)::int from l10n_am_chart_approval_packet where state = 'ready_for_source_apply'),
            (select count(*)::int from l10n_am_chart_approval_packet where state = 'applied_to_source'),
            (select count(*)::int from l10n_am_chart_approval_packet where accountant_approval_status = 'approved'),
            (select count(*)::int from l10n_am_chart_approval_packet where cpa_review_status = 'approved'),
            (select count(*)::int from l10n_am_chart_approval_packet where tax_mapping_review_status = 'approved'),
            (select count(*)::int from l10n_am_chart_approval_packet where source_write_applied),
            coalesce((select state from l10n_am_chart_approval_packet order by last_evaluated_at desc nulls last, id desc limit 1), ''),
            coalesce((select account_template_rows::text from l10n_am_chart_approval_packet order by last_evaluated_at desc nulls last, id desc limit 1), '0'),
            coalesce((select tax_template_rows::text from l10n_am_chart_approval_packet order by last_evaluated_at desc nulls last, id desc limit 1), '0'),
            coalesce((select missing_required_code_count::text from l10n_am_chart_approval_packet order by last_evaluated_at desc nulls last, id desc limit 1), '0'),
            coalesce((select non_digit_code_count::text from l10n_am_chart_approval_packet order by last_evaluated_at desc nulls last, id desc limit 1), '0'),
            coalesce((select non_4_digit_code_count::text from l10n_am_chart_approval_packet order by last_evaluated_at desc nulls last, id desc limit 1), '0'),
            coalesce((select duplicate_code_count::text from l10n_am_chart_approval_packet order by last_evaluated_at desc nulls last, id desc limit 1), '0'),
            coalesce((select account_account_count_delta::text from l10n_am_chart_approval_packet order by last_evaluated_at desc nulls last, id desc limit 1), '0'),
            coalesce((select account_tax_count_delta::text from l10n_am_chart_approval_packet order by last_evaluated_at desc nulls last, id desc limit 1), '0'),
            coalesce((select journal_posting_attempted::text from l10n_am_chart_approval_packet order by last_evaluated_at desc nulls last, id desc limit 1), 'false')
        """,
    )
    chart_replacement_checklist_result = docker_psql(
        root,
        """
        with aggregate as (
            select
                count(*)::int as total,
                count(*) filter (where development_replacement_proven)::int as development_replacement_proven,
                count(*) filter (where production_replacement_ready)::int as production_replacement_ready,
                count(*) filter (where next_action = 'accountant_approval')::int as accountant_approval_next
            from l10n_am_chart_replacement_checklist_line
        ),
        latest as (
            select *
            from l10n_am_chart_replacement_checklist_line
            order by id
            limit 1
        )
        select
            aggregate.total,
            aggregate.development_replacement_proven,
            aggregate.production_replacement_ready,
            aggregate.accountant_approval_next,
            coalesce(latest.proof_state, ''),
            coalesce(latest.packet_state, ''),
            coalesce(latest.account_count::text, '0'),
            coalesce(latest.tax_count::text, '0'),
            coalesce(latest.account_template_rows::text, '0'),
            coalesce(latest.tax_template_rows::text, '0'),
            coalesce(latest.missing_required_code_count::text, '0'),
            coalesce(latest.pos_receivable_code, ''),
            coalesce(latest.rollback_confirmed::text, 'false'),
            coalesce(latest.account_account_count_delta::text, '0'),
            coalesce(latest.account_tax_count_delta::text, '0'),
            coalesce(latest.journal_posting_attempted::text, 'false'),
            coalesce(latest.next_action, '')
        from aggregate
        left join latest on true
        """,
    )
    tax_report_mappings_result = docker_psql(
        root,
        """
        select
            count(*)::int,
            count(*) filter (where active)::int,
            count(*) filter (where report_kind = 'vat')::int,
            count(*) filter (where report_kind = 'profit_tax')::int,
            count(*) filter (where report_kind = 'employee_income_tax')::int,
            count(*) filter (where review_status = 'needs_cpa_review')::int,
            count(*) filter (where review_status = 'approved')::int,
            count(*) filter (where implementation_state = 'metadata_only')::int,
            count(*) filter (where implementation_state = 'account_report_implemented')::int,
            count(*) filter (where required_for_certification)::int,
            count(*) filter (where blocks_production)::int,
            count(*) filter (where coalesce(mapped_tax_template_ids, '') != '')::int,
            count(*) filter (where coalesce(mapped_account_codes, '') != '')::int
        from l10n_am_tax_report_mapping
        """,
    )
    tax_return_module_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from ir_model where model = 'l10n_am.tax.return'),
            (select count(*)::int from ir_model where model = 'l10n_am.tax.return.line'),
            (
                select count(*)::int
                from ir_model_fields
                where model = 'l10n_am.tax.return'
                  and name in ('certification_status', 'src_submission_blocked', 'filing_submission_attempted')
            ),
            (
                select count(*)::int
                from ir_model_fields_selection selection
                join ir_model_fields field on field.id = selection.field_id
                where field.model = 'l10n_am.tax.return'
                  and field.name = 'state'
                  and selection.value = 'filed'
            ),
            (select count(*)::int from l10n_am_tax_return),
            (select count(*)::int from l10n_am_tax_return where state = 'reviewed'),
            (select count(*)::int from l10n_am_tax_return where not src_submission_blocked),
            (select count(*)::int from l10n_am_tax_return where filing_submission_attempted),
            (
                select count(*)::int
                from ir_act_report_xml
                where model = 'l10n_am.tax.return'
                  and report_name in (
                    'l10n_am_tax.report_tax_return_vat',
                    'l10n_am_tax.report_tax_return_profit',
                    'l10n_am_tax.report_tax_return_employee'
                  )
            ),
            (
                select count(*)::int
                from ir_ui_view
                where key in (
                    'l10n_am_tax.report_tax_return_vat',
                    'l10n_am_tax.report_tax_return_profit',
                    'l10n_am_tax.report_tax_return_employee'
                )
                  and type = 'qweb'
            ),
            (
                select count(*)::int
                from ir_act_window
                where res_model in (
                    'l10n_am_tax.vat.return.wizard',
                    'l10n_am_tax.profit.wizard',
                    'l10n_am_tax.employee.wizard'
                )
            ),
            (
                select count(*)::int
                from ir_ui_view
                where model in (
                    'l10n_am_tax.vat.return.wizard',
                    'l10n_am_tax.profit.wizard',
                    'l10n_am_tax.employee.wizard'
                )
            )
        """,
    )
    einvoice_module_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from ir_model where model = 'l10n_am.einvoice.document'),
            (select count(*)::int from ir_model where model = 'l10n_am.einvoice.document.line'),
            (select count(*)::int from ir_model where model = 'l10n_am.einvoice.ubl'),
            (select count(*)::int from ir_model where model = 'l10n_am.einvoice.mcp.profile'),
            (select count(*)::int from ir_model where model = 'l10n_am.einvoice.mcp.tool.contract'),
            (select count(*)::int from ir_model where model = 'l10n_am.einvoice.mcp.request'),
            (select count(*)::int from ir_model where model = 'l10n_am.einvoice.mcp.answer.preview'),
            (select count(*)::int from ir_model where model = 'l10n_am.einvoice.mcp.answer.preview.wizard'),
            (select count(*)::int from ir_model where model = 'l10n_am.einvoice.api.adapter.candidate'),
            (select count(*)::int from ir_model where model = 'l10n_am.einvoice.api.endpoint.contract'),
            (select count(*)::int from ir_model where model = 'l10n_am.einvoice.api.dry.run.review'),
            (select count(*)::int from ir_model where model = 'l10n_am.einvoice.api.adapter.contract.review'),
            (
                select count(*)::int
                from ir_model_fields
                where model = 'l10n_am.einvoice.document'
                  and name in (
                    'schema_validation_status',
                    'official_submission_status',
                    'src_submission_blocked',
                    'src_submission_attempted',
                    'pki_signing_attempted',
                    'provider_upload_attempted'
                  )
            ),
            (
                select count(*)::int
                from ir_model_fields
                where model = 'l10n_am.einvoice.mcp.request'
                  and name in (
                    'mcp_call_blocked',
                    'mcp_call_attempted',
                    'taxservice_submission_blocked',
                    'taxservice_submission_attempted',
                    'credentials_stored',
                    'private_key_stored'
                  )
            ),
            (
                select count(*)::int
                from ir_model_fields
                where model = 'l10n_am.einvoice.mcp.answer.preview'
                  and name in (
                    'payload_stored',
                    'answer_body_stored',
                    'enables_mcp_calls',
                    'starts_mcp_server',
                    'connects_to_mcp',
                    'connects_to_taxservice',
                    'reads_credentials',
                    'stores_credentials',
                    'stores_certificates',
                    'stores_private_keys',
                    'signs_einvoices',
                    'submits_einvoices',
                    'polls_taxservice_status',
                    'cancels_einvoices',
                    'mutates_accounting_records',
                    'posts_journals',
                    'files_tax_returns',
                    'runs_model_calls'
                  )
            ),
            (
                select count(*)::int
                from ir_model_fields
                where model = 'l10n_am.einvoice.mcp.profile'
                  and name in (
                    'github_discovery_observed_at',
                    'github_discovery_method',
                    'github_discovery_owner_scope',
                    'github_discovery_auth_account',
                    'github_discovery_visible_repo_counts',
                    'direct_mcp_repo_probe_results',
                    'github_code_search_summary',
                    'private_app_tree_path_count',
                    'private_app_mcp_code_hit_count'
                  )
            ),
            (
                select count(*)::int
                from ir_model_fields
                where model = 'l10n_am.einvoice.api.adapter.candidate'
                  and name in (
                    'github_discovery_observed_at',
                    'github_discovery_method',
                    'github_discovery_owner_scope',
                    'github_discovery_auth_account',
                    'github_discovery_visible_repo_counts',
                    'direct_mcp_repo_probe_results',
                    'github_code_search_summary',
                    'tree_path_count',
                    'mcp_code_hit_count'
                  )
            ),
            (
                select count(*)::int
                from ir_model_fields
                where model = 'l10n_am.einvoice.api.endpoint.contract'
                  and name in (
                    'safe_for_metadata_review',
                    'safe_for_dry_run_prepare',
                    'calls_enabled',
                    'connects_to_private_api',
                    'connects_to_taxservice',
                    'reads_credentials',
                    'stores_credentials',
                    'stores_private_keys',
                    'signs_einvoices',
                    'submits_einvoices',
                    'posts_journals',
                    'creates_odoo_records',
                    'mutates_accounting_records'
                  )
            ),
            (
                select count(*)::int
                from ir_model_fields
                where model = 'l10n_am.einvoice.api.dry.run.review'
                  and name in (
                    'payload_stored',
                    'response_body_stored',
                    'stores_response_body',
                    'calls_private_api',
                    'calls_mcp',
                    'connects_to_taxservice',
                    'reads_credentials',
                    'stores_credentials',
                    'stores_private_keys',
                    'signs_einvoices',
                    'submits_einvoices',
                    'posts_journals',
                    'creates_odoo_records',
                    'mutates_accounting_records',
                    'ready_for_adapter_contract_review',
                    'review_status',
                    'next_action_code',
                    'non_dry_run_endpoint_count'
                  )
            ),
            (
                select count(*)::int
                from ir_model_fields
                where model = 'l10n_am.einvoice.api.adapter.contract.review'
                  and name in (
                    'payload_stored',
                    'response_body_stored',
                    'contract_body_stored',
                    'stores_response_body',
                    'calls_private_api',
                    'calls_mcp',
                    'starts_mcp_server',
                    'connects_to_taxservice',
                    'reads_credentials',
                    'stores_credentials',
                    'stores_private_keys',
                    'signs_einvoices',
                    'submits_einvoices',
                    'posts_journals',
                    'creates_odoo_records',
                    'mutates_accounting_records',
                    'clears_owner_gates',
                    'files_tax_returns',
                    'ready_for_owner_api_contract_review',
                    'review_status',
                    'approval_status',
                    'next_action_code',
                    'contract_checksum'
                  )
            ),
            (select count(*)::int from l10n_am_einvoice_document),
            (select count(*)::int from l10n_am_einvoice_document where state in ('ready_for_upload', 'archived')),
            (select count(*)::int from l10n_am_einvoice_document where not src_submission_blocked),
            (select count(*)::int from l10n_am_einvoice_document where src_submission_attempted),
            (select count(*)::int from l10n_am_einvoice_document where pki_signing_attempted),
            (select count(*)::int from l10n_am_einvoice_document where provider_upload_attempted),
            (select count(*)::int from l10n_am_einvoice_mcp_profile),
            (select count(*)::int from l10n_am_einvoice_mcp_profile where active),
            (select count(*)::int from l10n_am_einvoice_mcp_profile where mode in ('disabled', 'dry_run')),
            (
                select count(*)::int
                from l10n_am_einvoice_mcp_profile
                where credentials_policy != 'not_stored'
                   or certificate_policy != 'not_stored'
            ),
            (
                select count(*)::int
                from l10n_am_einvoice_mcp_profile
                where coalesce(fiscal_engine_source_repo_url, '') = 'https://github.com/SamStep74/A1-Localization-AM'
                  and coalesce(fiscal_engine_source_ref, '') = 'SamStep74/A1-Localization-AM@main'
                  and fiscal_engine_source_role = 'reference_only'
            ),
            (
                select count(*)::int
                from l10n_am_einvoice_mcp_profile
                where coalesce(exact_mcp_repo_url, '') <> ''
            ),
            (
                select count(*)::int
                from l10n_am_einvoice_mcp_profile
                where github_discovery_observed_at = '2026-07-04'
                  and github_discovery_auth_account = 'Armosphera'
                  and coalesce(github_discovery_visible_repo_counts, '') like '%Armosphera visible repos: 20%'
                  and coalesce(direct_mcp_repo_probe_results, '') like '%SamStep74/hayhashvapah-mcp: repository_not_resolved%'
                  and coalesce(direct_mcp_repo_probe_results, '') like '%Armosphera/hayhashvapah-mcp: repository_not_resolved%'
                  and coalesce(github_code_search_summary, '') like '%0 explicit MCP hits%'
                  and private_app_tree_path_count = 302
                  and private_app_mcp_code_hit_count = 0
            ),
            (select count(*)::int from l10n_am_einvoice_api_adapter_candidate),
            (
                select count(*)::int
                from l10n_am_einvoice_api_adapter_candidate
                where github_discovery_observed_at = '2026-07-04'
                  and github_discovery_auth_account = 'Armosphera'
                  and coalesce(github_discovery_visible_repo_counts, '') like '%Armosphera visible repos: 20%'
                  and coalesce(direct_mcp_repo_probe_results, '') like '%SamStep74/hayhashvapah-mcp: repository_not_resolved%'
                  and coalesce(direct_mcp_repo_probe_results, '') like '%Armosphera/hayhashvapah-mcp: repository_not_resolved%'
                  and coalesce(github_code_search_summary, '') like '%0 explicit MCP hits%'
                  and tree_path_count = 302
                  and mcp_code_hit_count = 0
                  and proposed_transport = 'http_api'
                  and not contains_mcp_server_entrypoint
            ),
            (
                select count(*)::int
                from l10n_am_einvoice_api_adapter_candidate
                where calls_enabled
                   or connects_to_taxservice
                   or reads_credentials
                   or stores_credentials
                   or stores_private_keys
                   or signs_einvoices
                   or submits_einvoices
                   or posts_journals
                   or creates_odoo_records
                   or proposed_transport = 'mcp'
                   or tree_path_count < 0
                   or mcp_code_hit_count < 0
            ),
            (select count(*)::int from l10n_am_einvoice_api_endpoint_contract),
            (
                select count(*)::int
                from l10n_am_einvoice_api_endpoint_contract
                where safe_for_metadata_review
                  and not calls_enabled
                  and not connects_to_private_api
                  and not connects_to_taxservice
                  and not reads_credentials
                  and not stores_credentials
                  and not stores_private_keys
                  and not signs_einvoices
                  and not submits_einvoices
                  and not posts_journals
                  and not creates_odoo_records
                  and not mutates_accounting_records
                  and route_path like '/%'
            ),
            (
                select count(*)::int
                from l10n_am_einvoice_api_endpoint_contract
                where calls_enabled
                   or connects_to_private_api
                   or connects_to_taxservice
                   or reads_credentials
                   or stores_credentials
                   or stores_private_keys
                   or signs_einvoices
                   or submits_einvoices
                   or posts_journals
                   or creates_odoo_records
                   or mutates_accounting_records
                   or not safe_for_metadata_review
                   or route_path not like '/%'
                   or (
                       safe_for_dry_run_prepare
                       and observed_external_effect not in ('none', 'external_read')
                   )
                   or (
                       odoo_adapter_use in ('blocked_state_change', 'blocked_secret_flow')
                       and review_status != 'blocked_unsafe_for_odoo'
                   )
            ),
            (
                select count(*)::int
                from l10n_am_einvoice_api_endpoint_contract
                where safe_for_dry_run_prepare
            ),
            (
                select count(*)::int
                from l10n_am_einvoice_api_endpoint_contract
                where review_status = 'blocked_unsafe_for_odoo'
                  and odoo_adapter_use in ('blocked_state_change', 'blocked_secret_flow')
            ),
            (
                select count(*)::int
                from l10n_am_einvoice_api_endpoint_contract
                where route_path in (
                    '/healthz',
                    '/readyz',
                    '/docs',
                    '/api/invoices',
                    '/api/invoices/:id',
                    '/api/invoices/:id/approve',
                    '/api/invoices/:id/send',
                    '/api/invoices/export.csv',
                    '/api/tax-codes',
                    '/api/reports/trial-balance',
                    '/api/reports/vat-return',
                    '/api/api-keys',
                    '/api/api-keys/scopes'
                )
            ),
            (select count(*)::int from l10n_am_einvoice_api_dry_run_review),
            (
                select count(*)::int
                from l10n_am_einvoice_api_dry_run_review
                where ready_for_adapter_contract_review
                  and review_status = 'ready_for_contract_review'
            ),
            (
                select count(*)::int
                from l10n_am_einvoice_api_dry_run_review
                where review_status in (
                    'blocked_missing_payload',
                    'blocked_missing_endpoint',
                    'blocked_wrong_candidate',
                    'blocked_unsafe_endpoint',
                    'blocked_external_call'
                )
            ),
            (
                select count(*)::int
                from l10n_am_einvoice_api_dry_run_review
                where endpoint_contract_count = safe_endpoint_count
                  and endpoint_contract_count > 0
                  and non_dry_run_endpoint_count = 0
                  and blocked_endpoint_count = 0
                  and wrong_candidate_endpoint_count = 0
            ),
            (
                select count(*)::int
                from l10n_am_einvoice_api_dry_run_review
                where payload_stored
                   or response_body_stored
                   or stores_response_body
            ),
            (
                select count(*)::int
                from l10n_am_einvoice_api_dry_run_review
                where calls_private_api
                   or calls_mcp
                   or connects_to_taxservice
                   or reads_credentials
                   or stores_credentials
                   or stores_private_keys
                   or signs_einvoices
                   or submits_einvoices
                   or posts_journals
                   or creates_odoo_records
                   or mutates_accounting_records
            ),
            (select count(*)::int from l10n_am_einvoice_api_adapter_contract_review),
            (
                select count(*)::int
                from l10n_am_einvoice_api_adapter_contract_review
                where ready_for_owner_api_contract_review
                  and review_status = 'ready_for_owner_review'
                  and approval_status = 'blocked_pending_owner_review'
                  and coalesce(contract_checksum, '') <> ''
                  and coalesce(payload_checksum, '') <> ''
            ),
            (
                select count(*)::int
                from l10n_am_einvoice_api_adapter_contract_review
                where review_status in (
                    'blocked_missing_dry_run',
                    'blocked_missing_owner_reference',
                    'blocked_unsafe_contract'
                )
            ),
            (
                select count(*)::int
                from l10n_am_einvoice_api_adapter_contract_review
                where coalesce(suite_app_repo_ref, '') = 'Armosphera/A1-Suite-Local-MAX@af8413b384299cb5292b066241dc5e7fedd6ace1'
                  and coalesce(suite_app_path, '') = 'apps/hayhashvapah'
                  and suite_hayhashvapah_path_count = 27
                  and not adapter_contains_mcp_server_entrypoint
            ),
            (
                select count(*)::int
                from l10n_am_einvoice_api_adapter_contract_review
                where payload_stored
                   or response_body_stored
                   or contract_body_stored
                   or stores_response_body
            ),
            (
                select count(*)::int
                from l10n_am_einvoice_api_adapter_contract_review
                where calls_private_api
                   or calls_mcp
                   or starts_mcp_server
                   or connects_to_taxservice
                   or reads_credentials
                   or stores_credentials
                   or stores_private_keys
                   or signs_einvoices
                   or submits_einvoices
                   or posts_journals
                   or creates_odoo_records
                   or mutates_accounting_records
                   or clears_owner_gates
                   or files_tax_returns
            ),
            (select count(*)::int from l10n_am_einvoice_mcp_tool_contract),
            (select count(*)::int from l10n_am_einvoice_mcp_tool_contract where active),
            (select count(*)::int from l10n_am_einvoice_mcp_tool_contract where not enabled_by_default),
            (select count(*)::int from l10n_am_einvoice_mcp_tool_contract where phase = 'production_only'),
            (select count(*)::int from l10n_am_einvoice_mcp_tool_contract where connects_to_taxservice),
            (
                select count(*)::int
                from l10n_am_einvoice_mcp_tool_contract
                where coalesce(input_schema_json, '') <> ''
                  and coalesce(output_schema_json, '') <> ''
                  and coalesce(schema_checksum, '') <> ''
            ),
            (
                select count(*)::int
                from l10n_am_einvoice_mcp_tool_contract
                where enabled_by_default
                   or network_call_allowed
                   or starts_mcp_server
                   or stores_credentials
                   or stores_private_keys
                   or signs_einvoices
                   or submits_einvoices
                   or posts_journals
            ),
            (select count(*)::int from l10n_am_einvoice_mcp_answer_preview),
            (select count(*)::int from l10n_am_einvoice_mcp_answer_preview where validation_status = 'ready_for_contract_review'),
            (select count(*)::int from l10n_am_einvoice_mcp_answer_preview where validation_status = 'ready_for_dry_run_review'),
            (select count(*)::int from l10n_am_einvoice_mcp_answer_preview where validation_status = 'ready_for_sandbox_review'),
            (select count(*)::int from l10n_am_einvoice_mcp_answer_preview where validation_status = 'ready_for_live_review'),
            (select count(*)::int from l10n_am_einvoice_mcp_answer_preview where validation_status in ('invalid_json', 'invalid_values', 'unsafe_payload')),
            (
                select count(*)::int
                from l10n_am_einvoice_mcp_answer_preview
                where payload_stored
                   or answer_body_stored
            ),
            (
                select count(*)::int
                from l10n_am_einvoice_mcp_answer_preview
                where enables_mcp_calls
                   or starts_mcp_server
                   or connects_to_mcp
                   or connects_to_taxservice
                   or reads_credentials
                   or stores_credentials
                   or stores_certificates
                   or stores_private_keys
                   or signs_einvoices
                   or submits_einvoices
                   or polls_taxservice_status
                   or cancels_einvoices
                   or mutates_accounting_records
                   or posts_journals
                   or files_tax_returns
                   or runs_model_calls
            ),
            (select count(*)::int from l10n_am_einvoice_mcp_request),
            (select count(*)::int from l10n_am_einvoice_mcp_request where state = 'prepared'),
            (
                select count(*)::int
                from l10n_am_einvoice_mcp_request
                where not mcp_call_blocked
                   or not taxservice_submission_blocked
            ),
            (
                select count(*)::int
                from l10n_am_einvoice_mcp_request
                where mcp_call_attempted
                   or taxservice_submission_attempted
                   or credentials_stored
                   or private_key_stored
            ),
            (select count(*)::int from l10n_am_einvoice_mcp_request where payload_checksum is not null),
            (select count(*)::int from ir_act_window where res_model = 'l10n_am.einvoice.generate.wizard'),
            (select count(*)::int from ir_ui_view where model = 'l10n_am.einvoice.generate.wizard'),
            (
                select count(*)::int
                from ir_act_window
                where res_model in (
                    'l10n_am.einvoice.mcp.profile',
                    'l10n_am.einvoice.mcp.tool.contract',
                    'l10n_am.einvoice.mcp.answer.preview',
                    'l10n_am.einvoice.mcp.answer.preview.wizard',
                    'l10n_am.einvoice.mcp.request',
                    'l10n_am.einvoice.api.adapter.candidate',
                    'l10n_am.einvoice.api.endpoint.contract',
                    'l10n_am.einvoice.api.dry.run.review',
                    'l10n_am.einvoice.api.adapter.contract.review'
                )
            ),
            (
                select count(*)::int
                from ir_ui_view
                where model in (
                    'l10n_am.einvoice.mcp.profile',
                    'l10n_am.einvoice.mcp.tool.contract',
                    'l10n_am.einvoice.mcp.answer.preview',
                    'l10n_am.einvoice.mcp.answer.preview.wizard',
                    'l10n_am.einvoice.mcp.request',
                    'l10n_am.einvoice.api.adapter.candidate',
                    'l10n_am.einvoice.api.endpoint.contract',
                    'l10n_am.einvoice.api.dry.run.review'
                )
            ),
            (
                select count(*)::int
                from ir_model_access access
                join ir_model model on model.id = access.model_id
                where model.model = 'l10n_am.einvoice.document'
                  and access.perm_create
                  and access.perm_write
                  and not access.perm_unlink
            ),
            (
                select count(*)::int
                from ir_model_access access
                join ir_model model on model.id = access.model_id
                where model.model in (
                    'l10n_am.einvoice.mcp.profile',
                    'l10n_am.einvoice.mcp.tool.contract',
                    'l10n_am.einvoice.mcp.request',
                    'l10n_am.einvoice.api.adapter.candidate',
                    'l10n_am.einvoice.api.dry.run.review',
                    'l10n_am.einvoice.api.adapter.contract.review'
                )
                  and access.perm_create
                  and access.perm_write
                  and not access.perm_unlink
            ),
            (
                select count(*)::int
                from ir_model_access access
                join ir_model model on model.id = access.model_id
                where model.model in (
                    'l10n_am.einvoice.mcp.answer.preview',
                    'l10n_am.einvoice.mcp.answer.preview.wizard'
                )
                  and access.perm_read
                  and access.perm_create
                  and not access.perm_unlink
            ),
            (
                select count(*)::int
                from ir_model_access access
                join ir_model model on model.id = access.model_id
                where model.model = 'l10n_am.einvoice.api.endpoint.contract'
                  and access.perm_read
                  and not access.perm_create
                  and not access.perm_write
                  and not access.perm_unlink
            )
        """,
    )
    external_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from l10n_am_external_source_profile),
            (select count(*)::int from l10n_am_external_adapter_contract),
            (select count(*)::int from l10n_am_external_adapter_contract where active),
            (
                select count(distinct source_family)::int
                from l10n_am_external_adapter_contract
                where active
            ),
            (
                select count(*)::int
                from l10n_am_external_adapter_contract
                where active
                  and import_kind = 'trial_balance'
                  and contract_status = 'manual_upload_ready'
                  and supports_daily_import
                  and supports_manual_upload
            ),
            (
                select count(*)::int
                from l10n_am_external_adapter_contract
                where active
                  and import_kind = 'general_ledger'
                  and contract_status = 'manual_upload_ready'
                  and supports_daily_import
                  and supports_manual_upload
            ),
            (
                select count(*)::int
                from l10n_am_external_adapter_contract
                where automatic_fetch_enabled
                   or network_fetch_attempted
                   or stores_credentials
                   or creates_odoo_accounting_records
                   or posts_journals
                   or clears_external_freshness_gate
            ),
            (
                select count(*)::int
                from ir_model
                where model = 'l10n_am.external.adapter.contract'
            ),
            (
                select count(*)::int
                from ir_ui_view
                where model = 'l10n_am.external.adapter.contract'
            ),
            (
                select count(*)::int
                from ir_act_window
                where res_model = 'l10n_am.external.adapter.contract'
            ),
            (
                select count(*)::int
                from ir_model_access access
                join ir_model model on model.id = access.model_id
                where model.model = 'l10n_am.external.adapter.contract'
                  and access.perm_read
                  and not access.perm_write
                  and not access.perm_create
                  and not access.perm_unlink
            ),
            (select count(*)::int from l10n_am_external_source_intake),
            (select count(*)::int from l10n_am_external_source_intake where readiness_status = 'ready_for_profile'),
            (select count(*)::int from l10n_am_external_source_intake where readiness_status = 'profile_created'),
            (select count(*)::int from l10n_am_external_source_intake where readiness_status = 'missing_answers'),
            (select count(*)::int from l10n_am_external_column_map),
            (select count(*)::int from l10n_am_external_import_run),
            (select count(*)::int from l10n_am_external_import_batch where state = 'confirmed'),
            (select count(*)::int from l10n_am_external_trial_balance_report_line),
            (select count(*)::int from l10n_am_external_general_ledger_report_line),
            (select count(*)::int from l10n_am_external_financial_statement_summary_line),
            (select count(*)::int from l10n_am_external_balance_sheet_line),
            (select count(*)::int from l10n_am_external_balance_sheet_presentation_line),
            (select count(*)::int from l10n_am_external_profit_loss_line),
            (select count(*)::int from l10n_am_external_financial_analysis_metric),
            (select count(*)::int from l10n_am_external_financial_ratio),
            (select count(*)::int from l10n_am_external_financial_trend_line),
            (select count(*)::int from l10n_am_external_finance_dashboard),
            (select count(*)::int from l10n_am_external_source_profile where source_of_record_role = 'primary_external'),
            (
                select count(*)::int
                from l10n_am_external_source_profile
                where source_of_record_role = 'primary_external'
                  and (
                    expected_import_frequency = 'on_demand'
                    or latest_published_period_end >= (current_date - greatest(coalesce(freshness_tolerance_days, 0), 0))
                  )
            ),
            (
                select count(*)::int
                from l10n_am_external_source_profile
                where source_of_record_role = 'primary_external'
                  and expected_import_frequency != 'on_demand'
                  and latest_published_period_end is null
            ),
            (
                select count(*)::int
                from l10n_am_external_source_profile
                where source_of_record_role = 'primary_external'
                  and expected_import_frequency != 'on_demand'
                  and latest_published_period_end is not null
                  and latest_published_period_end < (current_date - greatest(coalesce(freshness_tolerance_days, 0), 0))
            ),
            (select count(*)::int from l10n_am_external_source_profile where allow_odoo_journal_posting),
            (select count(*)::int from l10n_am_external_reporting_readiness_line),
            (select count(*)::int from l10n_am_external_reporting_readiness_line where reporting_ready),
            (select count(*)::int from l10n_am_external_reporting_readiness_line where reporting_readiness_status = 'missing_source_data'),
            (select count(*)::int from l10n_am_external_reporting_readiness_line where reporting_readiness_status = 'stale_source_data'),
            (select count(*)::int from l10n_am_external_reporting_readiness_line where reporting_readiness_status = 'missing_statement_summary'),
            (select count(*)::int from l10n_am_external_daily_import_checklist_line),
            (
                select count(*)::int
                from l10n_am_external_daily_import_checklist_line
                where action_status = 'collect_first_source_answers'
            ),
            (select count(*)::int from l10n_am_external_daily_import_checklist_line where answer_needed),
            (select count(*)::int from l10n_am_external_daily_import_checklist_line where import_needed),
            (select count(*)::int from l10n_am_external_daily_import_checklist_line where safe_to_import),
            (select count(*)::int from l10n_am_external_daily_import_checklist_line where owner_review_needed),
            (
                select count(*)::int
                from l10n_am_external_daily_import_checklist_line
                where action_status = 'unsafe_configuration'
            ),
            (
                select count(*)::int
                from l10n_am_external_daily_import_checklist_line
                where onboarding_package_id is not null
                  and has_starter_csv
            ),
            (select count(*)::int from l10n_am_external_daily_import_runbook_line),
            (
                select count(*)::int
                from l10n_am_external_daily_import_runbook_line
                where next_action_code = 'collect_first_source_answers'
            ),
            (
                select count(*)::int
                from l10n_am_external_daily_import_runbook_line
                where next_action_code = 'refresh_stale_dataset'
            ),
            (
                select count(*)::int
                from l10n_am_external_daily_import_runbook_line
                where next_action_code = 'ready'
            ),
            (select count(*)::int from l10n_am_external_daily_import_runbook_line where safe_to_import),
            (select count(*)::int from l10n_am_external_daily_import_runbook_line where external_source_only),
            (
                select count(*)::int
                from l10n_am_external_daily_import_runbook_line
                where allow_odoo_journal_posting
                   or creates_odoo_accounting_records
                   or posts_journals
                   or confirms_batches
            ),
            (
                select count(*)::int
                from l10n_am_external_daily_import_runbook_line
                where onboarding_package_id is not null
                  and has_starter_csv
                  and has_answer_template
            ),
            (select count(*)::int from l10n_am_external_daily_import_runbook_line where reporting_ready),
            (
                select count(*)::int
                from l10n_am_external_daily_import_runbook_line
                where first_source_request_status = 'collect_answers'
            ),
            (select count(*)::int from l10n_am_external_daily_import_adapter_line),
            (
                select count(*)::int
                from l10n_am_external_daily_import_adapter_line
                where import_kind = 'trial_balance'
            ),
            (
                select count(*)::int
                from l10n_am_external_daily_import_adapter_line
                where import_kind = 'general_ledger'
            ),
            (
                select count(*)::int
                from l10n_am_external_daily_import_adapter_line
                where adapter_kind = 'pending_source_answers'
            ),
            (
                select count(*)::int
                from l10n_am_external_daily_import_adapter_line
                where next_action_code = 'collect_source_answers'
            ),
            (
                select count(*)::int
                from l10n_am_external_daily_import_adapter_line
                where next_action_code = 'manual_upload_ready'
            ),
            (
                select count(*)::int
                from l10n_am_external_daily_import_adapter_line
                where connector_contract_required
                   or next_action_code = 'connector_contract_required'
            ),
            (select count(*)::int from l10n_am_external_daily_import_adapter_line where safe_to_prepare_file),
            (select count(*)::int from l10n_am_external_daily_import_adapter_line where automatic_fetch_enabled),
            (
                select count(*)::int
                from l10n_am_external_daily_import_adapter_line
                where network_fetch_attempted
                   or creates_import_run
                   or creates_import_batch
                   or posts_journals
                   or stores_credentials
            ),
            (
                select count(*)::int
                from l10n_am_external_daily_import_adapter_line
                where onboarding_package_id is not null
                  and has_starter_csv
                  and has_answer_template
            ),
            (
                select count(*)::int
                from l10n_am_external_daily_import_adapter_line
                where adapter_contract_id is not null
            ),
            (
                select count(*)::int
                from l10n_am_external_daily_import_adapter_line
                where adapter_contract_manual_upload_ready
            ),
            (
                select count(*)::int
                from l10n_am_external_daily_import_adapter_line
                where adapter_contract_automatic_fetch_enabled
            ),
            (
                select count(*)::int
                from l10n_am_external_source_profile
                where active
                  and source_of_record_role = 'primary_external'
                  and import_mode = 'both'
            ),
            (select count(*)::int from l10n_am_external_daily_import_pair_line),
            (select count(*)::int from l10n_am_external_daily_import_pair_line where pair_contracts_ready),
            (select count(*)::int from l10n_am_external_daily_import_pair_line where pair_manual_upload_ready),
            (select count(*)::int from l10n_am_external_daily_import_pair_line where safe_to_open_pair_preflight),
            (select count(*)::int from l10n_am_external_daily_import_pair_line where safe_to_open_pair_import),
            (
                select count(*)::int
                from l10n_am_external_daily_import_pair_line
                where latest_private_export_receipt_id is not null
            ),
            (
                select count(*)::int
                from l10n_am_external_daily_import_pair_line
                where private_receipt_next_action_code = 'export_canonical_pair'
            ),
            (
                select count(*)::int
                from l10n_am_external_daily_import_pair_line
                where pair_next_action_code = 'run_pair_preflight'
            ),
            (
                select count(*)::int
                from l10n_am_external_daily_import_pair_line
                where pair_next_action_code = 'run_guarded_pair_import'
            ),
            (
                select count(*)::int
                from l10n_am_external_daily_import_pair_line
                where automatic_fetch_enabled
                   or network_fetch_attempted
                   or stores_credentials
                   or creates_odoo_accounting_records
                   or posts_journals
                   or clears_external_freshness_gate
            ),
            (
                select count(*)::int
                from ir_model
                where model = 'l10n_am.external.daily.import.pair.line'
            ),
            (
                select count(*)::int
                from ir_ui_view
                where model = 'l10n_am.external.daily.import.pair.line'
            ),
            (
                select count(*)::int
                from ir_act_window
                where res_model = 'l10n_am.external.daily.import.pair.line'
            ),
            (
                select count(*)::int
                from ir_model_access access
                join ir_model model on model.id = access.model_id
                where model.model = 'l10n_am.external.daily.import.pair.line'
                  and access.perm_read
                  and not access.perm_write
                  and not access.perm_create
                  and not access.perm_unlink
            ),
            (select count(*)::int from l10n_am_external_first_source_request_line),
            (
                select count(*)::int
                from l10n_am_external_first_source_request_line
                where request_status = 'collect_answers'
            ),
            (
                select count(*)::int
                from l10n_am_external_first_source_request_line
                where request_status = 'complete_answers'
            ),
            (
                select count(*)::int
                from l10n_am_external_first_source_request_line
                where request_status = 'owner_review'
            ),
            (
                select count(*)::int
                from l10n_am_external_first_source_request_line
                where request_status = 'import_ready'
            ),
            (
                select count(*)::int
                from l10n_am_external_first_source_request_line
                where onboarding_package_id is not null
                  and has_starter_csv
            ),
            (
                select count(*)::int
                from l10n_am_external_first_source_request_line
                where answer_template_id is not null
                  and has_answer_template
            ),
            (
                select count(*)::int
                from l10n_am_external_first_source_request_line
                where creates_source_profile
                   or imports_source_rows
                   or creates_mappings
                   or confirms_batches
                   or publishes_reports
                   or posts_journals
                   or owner_approval
            ),
            coalesce((select min(required_question_count)::int from l10n_am_external_first_source_request_line), 0),
            coalesce((select min(blocking_question_count)::int from l10n_am_external_first_source_request_line), 0),
            coalesce((select min(trial_balance_template_header_count)::int from l10n_am_external_first_source_request_line), 0),
            coalesce((select min(general_ledger_template_header_count)::int from l10n_am_external_first_source_request_line), 0),
            (
                select count(*)::int
                from ir_cron cron
                join ir_act_server action on action.id = cron.ir_actions_server_id
                where action.code like '%_cron_check_stale_profiles%'
                  and cron.active
            )
        """,
    )
    external_first_source_recommended_intake_result = docker_psql(
        root,
        """
        with matching as (
            select *
            from l10n_am_external_source_intake
            where software_name = 'Armosphera LLC TB/GL export (source software pending)'
              and source_family = 'armenian_software'
              and import_mode = 'both'
        ),
        matching_profile as (
            select *
            from l10n_am_external_source_profile
            where name = 'Armosphera LLC TB/GL export (source software pending)'
              and source_family = 'armenian_software'
              and import_mode = 'both'
        )
        select
            (select count(*)::int from matching),
            coalesce((select id::text from matching order by id desc limit 1), '0'),
            (select count(*)::int from matching where approval_status = 'answers_collected'),
            (select count(*)::int from matching where readiness_status = 'needs_owner_review'),
            (select count(*)::int from matching where missing_answer_count = 0),
            (select count(*)::int from matching where profile_id is not null),
            (select count(*)::int from matching where profile_creation_allowed),
            (select count(*)::int from matching where has_sample_file),
            (
                select count(*)::int
                from matching
                where sample_file_name = 'armosphera-llc-tb-and-gl-private-reference'
                  and sample_file_checksum = 'pending_private_tb_gl_file_checksum'
            ),
            (select count(*)::int from matching where approval_status = 'owner_approved'),
            (select count(*)::int from matching where readiness_status = 'ready_for_profile'),
            (select count(*)::int from matching where readiness_status = 'profile_created'),
            (select count(*)::int from matching_profile),
            (select count(*)::int from matching_profile where allow_odoo_journal_posting)
        """,
    )
    external_questions_result = docker_psql(
        root,
        """
        select count(*)::int,
               count(*) filter (where active)::int,
               count(*) filter (where required_for_profile)::int,
               count(*) filter (where blocks_profile_creation)::int,
               count(*) filter (where source_family = 'all')::int,
               count(distinct source_family) filter (where source_family != 'all')::int,
               count(distinct question_key) filter (where required_for_profile)::int,
               count(distinct target_field) filter (where required_for_profile)::int
        from l10n_am_external_source_question
        """,
    )
    external_answer_templates_result = docker_psql(
        root,
        """
        with template_question_counts as (
            select
                template.id,
                count(question.id)::int as question_count,
                count(question.id) filter (where question.required_for_profile)::int as required_count,
                count(question.id) filter (where question.blocks_profile_creation)::int as blocking_count,
                count(question.id) filter (where question.source_family != 'all')::int as family_guidance_count
            from l10n_am_external_source_answer_template template
            left join l10n_am_external_source_question question
              on question.active
             and question.source_family in ('all', template.source_family)
             and (
                (template.import_mode = 'both' and question.import_mode in ('both', 'trial_balance', 'general_ledger'))
                or (template.import_mode != 'both' and question.import_mode in ('both', template.import_mode))
             )
            where template.active
            group by template.id
        )
        select
            (select count(*)::int from l10n_am_external_source_answer_template),
            (select count(*)::int from l10n_am_external_source_answer_template where active),
            (select count(distinct source_family)::int from l10n_am_external_source_answer_template where active),
            (select count(*)::int from l10n_am_external_source_answer_template where active and import_mode = 'both'),
            coalesce(min(question_count), 0)::int,
            coalesce(min(required_count), 0)::int,
            coalesce(min(blocking_count), 0)::int,
            coalesce(min(family_guidance_count), 0)::int
        from template_question_counts
        """,
    )
    external_onboarding_packages_result = docker_psql(
        root,
        """
        select
            count(*)::int,
            count(*) filter (where active)::int,
            count(distinct source_family) filter (where active)::int,
            count(*) filter (where active and import_mode = 'both')::int,
            count(*) filter (where active and onboarding_status = 'ready_for_operator')::int,
            coalesce(min(question_count) filter (where active), 0)::int,
            coalesce(min(required_question_count) filter (where active), 0)::int,
            coalesce(min(blocking_question_count) filter (where active), 0)::int,
            coalesce(min(family_guidance_count) filter (where active), 0)::int,
            coalesce(min(trial_balance_template_header_count) filter (where active), 0)::int,
            coalesce(min(general_ledger_template_header_count) filter (where active), 0)::int,
            count(*) filter (
                where active
                  and coalesce(trial_balance_template_csv, '') <> ''
                  and coalesce(general_ledger_template_csv, '') <> ''
            )::int,
            count(*) filter (
                where active
                  and (
                    creates_source_profile
                    or imports_source_rows
                    or creates_mappings
                    or confirms_batches
                    or publishes_reports
                    or posts_journals
                    or owner_approval
                  )
            )::int
        from l10n_am_external_onboarding_package
        """,
    )
    external_canonical_export_request_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from ir_model where model = 'l10n_am.external.canonical.export.request'),
            (select count(*)::int from ir_ui_view where model = 'l10n_am.external.canonical.export.request'),
            (select count(*)::int from ir_act_window where res_model = 'l10n_am.external.canonical.export.request'),
            (
                select count(*)::int
                from ir_model_access access
                join ir_model model on model.id = access.model_id
                where model.model = 'l10n_am.external.canonical.export.request'
                  and access.perm_read
                  and not access.perm_create
                  and not access.perm_write
                  and not access.perm_unlink
            ),
            (select count(*)::int from l10n_am_external_canonical_export_request where active),
            (
                select count(*)::int
                from l10n_am_external_canonical_export_request request
                join l10n_am_external_source_profile profile on profile.id = request.profile_id
                where request.dataset_owner = 'Armosphera LLC'
                  and request.source_family = 'armenian_software'
                  and request.import_mode = 'both'
                  and request.request_status = 'ready_for_source_system_export'
                  and request.production_status = 'blocked_until_private_exports_preflight_and_review_pass'
                  and request.required_file_count = 2
                  and request.trial_balance_required_header_count = 8
                  and request.general_ledger_required_header_count = 10
                  and profile.source_family = 'armenian_software'
                  and profile.import_mode = 'both'
            ),
            (
                select count(*)::int
                from l10n_am_external_canonical_export_request
                where dataset_owner = 'Armosphera LLC'
                  and not stores_source_rows
                  and not stores_row_values
                  and not stores_numeric_totals
                  and not stores_partner_names
                  and not can_import_now
                  and not can_clear_freshness_gate
                  and not can_publish_reports
                  and not can_post_journals
            ),
            (
                select count(*)::int
                from l10n_am_external_canonical_export_request
                where dataset_owner = 'Armosphera LLC'
                  and canonical_export_request_path = 'docs/odoo-armenia-armosphera-canonical-export-request-latest.json'
                  and trial_balance_template_path = 'docs/odoo-armenia-armosphera-canonical-trial-balance-template.csv'
                  and general_ledger_template_path = 'docs/odoo-armenia-armosphera-canonical-general-ledger-template.csv'
                  and trial_balance_filename_pattern = 'armosphera_llc_trial_balance_YYYY-MM-DD.csv'
                  and general_ledger_filename_pattern = 'armosphera_llc_general_ledger_YYYY-MM-DD.csv'
                  and expected_file_format = 'CSV'
                  and expected_delimiter = ','
                  and expected_encoding = 'UTF-8'
                  and requires_closed_period
            ),
            (
                select count(*)::int
                from l10n_am_external_private_export_receipt receipt
                join l10n_am_external_canonical_export_request request
                  on request.id = receipt.canonical_export_request_id
                where receipt.dataset_owner = 'Armosphera LLC'
                  and request.dataset_owner = 'Armosphera LLC'
                  and receipt.canonical_export_request_path = request.canonical_export_request_path
            )
        """,
    )
    external_private_export_receipt_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from ir_model where model = 'l10n_am.external.private.export.receipt'),
            (select count(*)::int from ir_ui_view where model = 'l10n_am.external.private.export.receipt'),
            (select count(*)::int from ir_act_window where res_model = 'l10n_am.external.private.export.receipt'),
            (
                select count(*)::int
                from ir_model_access access
                join ir_model model on model.id = access.model_id
                where model.model = 'l10n_am.external.private.export.receipt'
                  and access.perm_read
                  and not access.perm_create
                  and not access.perm_write
                  and not access.perm_unlink
            ),
            (select count(*)::int from l10n_am_external_private_export_receipt where active),
            (
                select count(*)::int
                from l10n_am_external_private_export_receipt receipt
                join l10n_am_external_source_profile profile on profile.id = receipt.profile_id
                join l10n_am_external_canonical_export_request request on request.id = receipt.canonical_export_request_id
                where receipt.dataset_owner = 'Armosphera LLC'
                  and request.dataset_owner = 'Armosphera LLC'
                  and receipt.source_family = 'armenian_software'
                  and receipt.import_mode = 'both'
                  and receipt.receipt_status = 'waiting_for_private_exports'
                  and profile.source_family = 'armenian_software'
                  and profile.import_mode = 'both'
            ),
            (
                select count(*)::int
                from l10n_am_external_private_export_receipt
                where dataset_owner = 'Armosphera LLC'
                  and required_file_count = 2
                  and supplied_file_count = 0
                  and missing_file_count = 2
                  and header_ready_count = 0
                  and sample_ready_count = 0
            ),
            (
                select count(*)::int
                from l10n_am_external_private_export_receipt
                where dataset_owner = 'Armosphera LLC'
                  and public_pending_receipt
                  and not reads_private_files
                  and not stores_full_private_paths
                  and not stores_private_file_names
                  and not stores_private_file_hashes
                  and not stores_source_rows
                  and not stores_row_values
                  and not stores_numeric_totals
                  and not stores_partner_names
                  and not can_proceed_to_guarded_import_review
                  and not can_import_now
                  and not can_clear_freshness_gate
                  and not can_publish_reports
                  and not can_post_journals
            ),
            (
                select count(*)::int
                from l10n_am_external_private_export_receipt
                where dataset_owner = 'Armosphera LLC'
                  and canonical_export_request_path = 'docs/odoo-armenia-armosphera-canonical-export-request-latest.json'
                  and preflight_json_path = 'docs/odoo-armenia-armosphera-private-export-preflight-latest.json'
                  and preflight_markdown_path = 'docs/odoo-armenia-armosphera-private-export-preflight-latest.md'
                  and next_action_code = 'export_canonical_pair'
            ),
            (
                select count(*)::int
                from l10n_am_external_private_export_receipt
                where dataset_owner = 'Armosphera LLC'
                  and odoo_pair_preflight_status = 'waiting_for_odoo_pair_preflight'
                  and not odoo_pair_preflight_ready
                  and odoo_pair_preflight_header_ready_count = 0
                  and odoo_pair_preflight_sample_ready_count = 0
                  and odoo_pair_preflight_error_count = 0
                  and odoo_pair_preflight_warning_count = 0
            ),
            (
                select count(*)::int
                from l10n_am_external_private_export_receipt
                where dataset_owner = 'Armosphera LLC'
                  and odoo_pair_preflight_ready
            ),
            (
                select count(*)::int
                from l10n_am_external_private_export_receipt
                where dataset_owner = 'Armosphera LLC'
                  and can_proceed_to_guarded_import_review
            )
        """,
    )
    external_private_export_request_line_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from ir_model where model = 'l10n_am.external.private.export.request.line'),
            (select count(*)::int from ir_ui_view where model = 'l10n_am.external.private.export.request.line'),
            (select count(*)::int from ir_act_window where res_model = 'l10n_am.external.private.export.request.line'),
            (
                select count(*)::int
                from ir_model_access access
                join ir_model model on model.id = access.model_id
                where model.model = 'l10n_am.external.private.export.request.line'
                  and access.perm_read
                  and not access.perm_create
                  and not access.perm_write
                  and not access.perm_unlink
            ),
            (select count(*)::int from l10n_am_external_private_export_request_line),
            (
                select count(*)::int
                from l10n_am_external_private_export_request_line
                where dataset_owner = 'Armosphera LLC'
            ),
            (
                select count(*)::int
                from l10n_am_external_private_export_request_line
                where dataset_owner = 'Armosphera LLC'
                  and import_kind = 'trial_balance'
            ),
            (
                select count(*)::int
                from l10n_am_external_private_export_request_line
                where dataset_owner = 'Armosphera LLC'
                  and import_kind = 'general_ledger'
            ),
            (
                select count(*)::int
                from l10n_am_external_private_export_request_line
                where dataset_owner = 'Armosphera LLC'
                  and slot_status = 'pending_private_export'
                  and line_next_action_code = 'export_private_file'
            ),
            (
                select count(*)::int
                from l10n_am_external_private_export_request_line
                where dataset_owner = 'Armosphera LLC'
                  and (
                    (import_kind = 'trial_balance'
                     and expected_file_name_pattern = 'armosphera_llc_trial_balance_YYYY-MM-DD.csv'
                     and required_header_count = 8)
                    or
                    (import_kind = 'general_ledger'
                     and expected_file_name_pattern = 'armosphera_llc_general_ledger_YYYY-MM-DD.csv'
                     and required_header_count = 10)
                  )
            ),
            (
                select count(*)::int
                from l10n_am_external_private_export_request_line line
                join l10n_am_external_private_export_receipt receipt on receipt.id = line.receipt_id
                where line.dataset_owner = 'Armosphera LLC'
                  and receipt.active
                  and line.canonical_export_request_id = receipt.canonical_export_request_id
                  and line.profile_id = receipt.profile_id
            ),
            (
                select count(*)::int
                from l10n_am_external_private_export_request_line
                where dataset_owner = 'Armosphera LLC'
                  and not reads_private_files
                  and not stores_full_private_paths
                  and not stores_private_file_names
                  and not stores_private_file_hashes
                  and not stores_source_rows
                  and not stores_row_values
                  and not stores_numeric_totals
                  and not stores_partner_names
                  and not creates_import_runs
                  and not creates_import_batches
                  and not creates_import_lines
                  and not can_import_now
                  and not can_clear_freshness_gate
                  and not can_publish_reports
                  and not can_post_journals
                  and not automatic_fetch_enabled
            ),
            (
                select count(*)::int
                from l10n_am_external_private_export_request_line
                where reads_private_files
                   or stores_full_private_paths
                   or stores_source_rows
                   or stores_row_values
                   or stores_numeric_totals
                   or stores_partner_names
                   or creates_import_runs
                   or creates_import_batches
                   or creates_import_lines
                   or can_import_now
                   or can_clear_freshness_gate
                   or can_publish_reports
                   or can_post_journals
                   or automatic_fetch_enabled
            ),
            (
                select count(*)::int
                from l10n_am_external_private_export_request_line
                where dataset_owner = 'Armosphera LLC'
                  and safe_to_open_pair_preflight
            ),
            (
                select count(*)::int
                from l10n_am_external_private_export_request_line
                where dataset_owner = 'Armosphera LLC'
                  and safe_to_open_pair_import
            )
        """,
    )
    external_private_export_handoff_line_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from ir_model where model = 'l10n_am.external.private.export.handoff.line'),
            (select count(*)::int from ir_ui_view where model = 'l10n_am.external.private.export.handoff.line'),
            (select count(*)::int from ir_act_window where res_model = 'l10n_am.external.private.export.handoff.line'),
            (
                select count(*)::int
                from ir_model_access access
                join ir_model model on model.id = access.model_id
                where model.model = 'l10n_am.external.private.export.handoff.line'
                  and access.perm_read
                  and not access.perm_create
                  and not access.perm_write
                  and not access.perm_unlink
            ),
            (select count(*)::int from l10n_am_external_private_export_handoff_line),
            (
                select count(*)::int
                from l10n_am_external_private_export_handoff_line
                where dataset_owner = 'Armosphera LLC'
            ),
            (
                select count(*)::int
                from l10n_am_external_private_export_handoff_line
                where dataset_owner = 'Armosphera LLC'
                  and receipt_next_action_code = 'export_canonical_pair'
                  and pair_next_action_code = 'export_canonical_pair'
                  and required_file_count = 2
                  and supplied_file_count = 0
                  and missing_file_count = 2
                  and private_file_request_count = 2
                  and pending_file_request_count = 2
                  and ready_file_request_count = 0
            ),
            (
                select count(*)::int
                from l10n_am_external_private_export_handoff_line
                where dataset_owner = 'Armosphera LLC'
                  and pair_contracts_ready
                  and not private_export_pair_ready
                  and not odoo_pair_preflight_ready
                  and not safe_to_open_pair_preflight
                  and not safe_to_open_pair_import
                  and not reporting_ready
            ),
            (
                select count(*)::int
                from l10n_am_external_private_export_handoff_line
                where dataset_owner = 'Armosphera LLC'
                  and receipt_id is not null
                  and canonical_export_request_id is not null
                  and profile_id is not null
                  and pair_line_id is not null
            ),
            (
                select count(*)::int
                from l10n_am_external_private_export_handoff_line
                where unsafe_handoff
                   or stores_full_private_paths
                   or stores_source_rows
                   or stores_row_values
                   or stores_numeric_totals
                   or stores_partner_names
                   or creates_import_runs
                   or creates_import_batches
                   or creates_import_lines
                   or can_import_now
                   or can_clear_freshness_gate
                   or can_publish_reports
                   or can_post_journals
                   or automatic_fetch_enabled
                   or network_fetch_attempted
                   or stores_credentials
                   or creates_odoo_accounting_records
            ),
            coalesce((
                select string_agg(receipt_next_action_code || ':' || count::text, ',' order by receipt_next_action_code)
                from (
                    select receipt_next_action_code, count(*)::int
                    from l10n_am_external_private_export_handoff_line
                    group by receipt_next_action_code
                ) counts
            ), ''),
            coalesce((
                select string_agg(pair_next_action_code || ':' || count::text, ',' order by pair_next_action_code)
                from (
                    select pair_next_action_code, count(*)::int
                    from l10n_am_external_private_export_handoff_line
                    group by pair_next_action_code
                ) counts
            ), '')
        """,
    )
    external_private_export_receipt_import_wizard_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from ir_model where model = 'l10n_am.external.private.export.receipt.import.wizard'),
            (select count(*)::int from ir_ui_view where model = 'l10n_am.external.private.export.receipt.import.wizard'),
            (select count(*)::int from ir_act_window where res_model = 'l10n_am.external.private.export.receipt.import.wizard'),
            (
                select count(*)::int
                from ir_model_access access
                join ir_model model on model.id = access.model_id
                where model.model = 'l10n_am.external.private.export.receipt.import.wizard'
                  and access.perm_create
                  and access.perm_write
                  and not access.perm_unlink
            )
        """,
    )
    external_answer_import_wizard_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from ir_model where model = 'l10n_am.external.source.answer.import.wizard'),
            (select count(*)::int from ir_ui_view where model = 'l10n_am.external.source.answer.import.wizard'),
            (select count(*)::int from ir_act_window where res_model = 'l10n_am.external.source.answer.import.wizard'),
            (
                select count(*)::int
                from ir_model_access access
                join ir_model model on model.id = access.model_id
                where model.model = 'l10n_am.external.source.answer.import.wizard'
                  and access.perm_create
                  and access.perm_write
                  and not access.perm_unlink
            )
        """,
    )
    external_file_header_preflight_wizard_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from ir_model where model = 'l10n_am.external.file.header.preflight.wizard'),
            (select count(*)::int from ir_ui_view where model = 'l10n_am.external.file.header.preflight.wizard'),
            (select count(*)::int from ir_act_window where res_model = 'l10n_am.external.file.header.preflight.wizard'),
            (
                select count(*)::int
                from ir_model_access access
                join ir_model model on model.id = access.model_id
                where model.model = 'l10n_am.external.file.header.preflight.wizard'
                  and access.perm_create
                  and access.perm_write
                  and not access.perm_unlink
            )
        """,
    )
    external_file_sample_preflight_wizard_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from ir_model where model = 'l10n_am.external.file.sample.preflight.wizard'),
            (select count(*)::int from ir_ui_view where model = 'l10n_am.external.file.sample.preflight.wizard'),
            (select count(*)::int from ir_act_window where res_model = 'l10n_am.external.file.sample.preflight.wizard'),
            (
                select count(*)::int
                from ir_model_access access
                join ir_model model on model.id = access.model_id
                where model.model = 'l10n_am.external.file.sample.preflight.wizard'
                  and access.perm_create
                  and access.perm_write
                  and not access.perm_unlink
            )
        """,
    )
    external_file_pair_preflight_wizard_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from ir_model where model = 'l10n_am.external.file.pair.preflight.wizard'),
            (select count(*)::int from ir_ui_view where model = 'l10n_am.external.file.pair.preflight.wizard'),
            (select count(*)::int from ir_act_window where res_model = 'l10n_am.external.file.pair.preflight.wizard'),
            (
                select count(*)::int
                from ir_model_access access
                join ir_model model on model.id = access.model_id
                where model.model = 'l10n_am.external.file.pair.preflight.wizard'
                  and access.perm_create
                  and access.perm_write
                  and not access.perm_unlink
            )
        """,
    )
    external_file_pair_import_wizard_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from ir_model where model = 'l10n_am.external.file.pair.import.wizard'),
            (select count(*)::int from ir_ui_view where model = 'l10n_am.external.file.pair.import.wizard'),
            (select count(*)::int from ir_act_window where res_model = 'l10n_am.external.file.pair.import.wizard'),
            (
                select count(*)::int
                from ir_model_access access
                join ir_model model on model.id = access.model_id
                where model.model = 'l10n_am.external.file.pair.import.wizard'
                  and access.perm_create
                  and access.perm_write
                  and not access.perm_unlink
            ),
            (
                select count(*)::int
                from ir_model_fields field
                join ir_model model on model.id = field.model_id
                where model.model = 'l10n_am.external.file.pair.import.wizard'
                  and field.name = 'private_export_receipt_id'
                  and field.ttype = 'many2one'
                  and field.relation = 'l10n_am.external.private.export.receipt'
            ),
            (
                select count(*)::int
                from ir_ui_view
                where model = 'l10n_am.external.file.pair.import.wizard'
                  and arch_db::text like '%private_export_receipt_id%'
            ),
            (
                select count(*)::int
                from ir_model_fields field
                join ir_model model on model.id = field.model_id
                where model.model = 'l10n_am.external.import.batch'
                  and field.name = 'private_export_receipt_id'
                  and field.ttype = 'many2one'
                  and field.relation = 'l10n_am.external.private.export.receipt'
            ),
            (
                select count(*)::int
                from ir_model_fields field
                join ir_model model on model.id = field.model_id
                where model.model = 'l10n_am.external.import.batch'
                  and field.name = 'pair_import_group_key'
                  and field.ttype = 'char'
            ),
            (
                select count(*)::int
                from ir_ui_view
                where model = 'l10n_am.external.import.batch'
                  and arch_db::text like '%private_export_receipt_id%'
                  and arch_db::text like '%pair_import_group_key%'
            ),
            (
                select count(*)::int
                from ir_model_fields field
                join ir_model model on model.id = field.model_id
                where model.model = 'l10n_am.external.private.export.receipt'
                  and field.name = 'review_batch_ids'
                  and field.ttype = 'one2many'
                  and field.relation = 'l10n_am.external.import.batch'
            ),
            (
                select count(*)::int
                from ir_ui_view
                where model = 'l10n_am.external.private.export.receipt'
                  and arch_db::text like '%review_batch_ids%'
                  and arch_db::text like '%review_batch_count%'
            ),
            (
                select count(*)::int
                from ir_model_fields field
                join ir_model model on model.id = field.model_id
                where model.model = 'l10n_am.external.import.batch'
                  and field.name = 'review_queue_status'
                  and field.ttype = 'selection'
            ),
            (
                select count(*)::int
                from ir_model_fields field
                join ir_model model on model.id = field.model_id
                where model.model = 'l10n_am.external.import.batch'
                  and field.name = 'review_next_action_code'
                  and field.ttype = 'selection'
            ),
            (
                select count(*)::int
                from ir_model_fields field
                join ir_model model on model.id = field.model_id
                where model.model = 'l10n_am.external.import.batch'
                  and field.name in ('ready_for_review_signoff', 'ready_for_read_only_confirmation')
                  and field.ttype = 'boolean'
            ),
            (
                select count(*)::int
                from ir_ui_view
                where model = 'l10n_am.external.import.batch'
                  and arch_db::text like '%review_queue_status%'
                  and arch_db::text like '%review_next_action_code%'
                  and arch_db::text like '%ready_for_review_signoff%'
                  and arch_db::text like '%ready_for_read_only_confirmation%'
            ),
            (
                select count(*)::int
                from ir_ui_view
                where model = 'l10n_am.external.import.batch'
                  and arch_db::text like '%ready_for_review%'
                  and arch_db::text like '%ready_for_confirmation%'
            )
        """,
    )
    external_source_intake_approval_wizard_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from ir_model where model = 'l10n_am.external.source.intake.approval.wizard'),
            (select count(*)::int from ir_ui_view where model = 'l10n_am.external.source.intake.approval.wizard'),
            (select count(*)::int from ir_act_window where res_model = 'l10n_am.external.source.intake.approval.wizard'),
            (
                select count(*)::int
                from ir_model_access access
                join ir_model model on model.id = access.model_id
                where model.model = 'l10n_am.external.source.intake.approval.wizard'
                  and access.perm_create
                  and access.perm_write
                  and not access.perm_unlink
            )
        """,
    )
    external_source_intake_proof_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from l10n_am_external_source_intake_proof),
            (select count(*)::int from l10n_am_external_source_intake_proof where state = 'passed'),
            coalesce((select state from l10n_am_external_source_intake_proof order by run_at desc nulls last, id desc limit 1), ''),
            coalesce((select cleanup_confirmed::text from l10n_am_external_source_intake_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select journal_posting_attempted::text from l10n_am_external_source_intake_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select answer_templates_used::text from l10n_am_external_source_intake_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select temporary_intakes_created::text from l10n_am_external_source_intake_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select owner_approved_intakes::text from l10n_am_external_source_intake_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select ready_for_profile_intakes::text from l10n_am_external_source_intake_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select profile_created_intakes::text from l10n_am_external_source_intake_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select missing_answer_intakes::text from l10n_am_external_source_intake_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select temporary_profiles_created::text from l10n_am_external_source_intake_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select profiles_with_column_maps::text from l10n_am_external_source_intake_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select column_maps_created::text from l10n_am_external_source_intake_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select trial_balance_column_maps_created::text from l10n_am_external_source_intake_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select general_ledger_column_maps_created::text from l10n_am_external_source_intake_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select unsafe_profiles::text from l10n_am_external_source_intake_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select source_profile_count_delta::text from l10n_am_external_source_intake_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select source_intake_count_delta::text from l10n_am_external_source_intake_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select column_map_count_delta::text from l10n_am_external_source_intake_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select account_map_count_delta::text from l10n_am_external_source_intake_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select import_run_count_delta::text from l10n_am_external_source_intake_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select import_batch_count_delta::text from l10n_am_external_source_intake_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select import_line_count_delta::text from l10n_am_external_source_intake_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select account_move_count_delta::text from l10n_am_external_source_intake_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select account_move_line_count_delta::text from l10n_am_external_source_intake_proof order by run_at desc nulls last, id desc limit 1), '0')
        """,
    )
    external_pipeline_proof_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from l10n_am_external_pipeline_proof),
            (select count(*)::int from l10n_am_external_pipeline_proof where state = 'passed'),
            coalesce((select state from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), ''),
            coalesce((select cleanup_confirmed::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select journal_posting_attempted::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select temporary_profiles_created::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select temporary_runs_created::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select temporary_batches_created::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select temporary_lines_created::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select temporary_mappings_created::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select profile_count_delta::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select run_count_delta::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select batch_count_delta::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select line_count_delta::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select mapping_count_delta::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select account_move_count_delta::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select account_move_line_count_delta::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select trial_balance_batches_confirmed::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select general_ledger_batches_confirmed::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select trial_balance_report_rows::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select general_ledger_report_rows::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select gl_document_groups::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select gl_unbalanced_document_groups::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select statement_summary_rows::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select reporting_ready_rows::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select balance_sheet_rows::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select balance_sheet_presentation_rows::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select profit_loss_rows::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select financial_analysis_metric_rows::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select financial_ratio_rows::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select financial_trend_rows::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select finance_dashboard_rows::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select finance_dashboard_ready_rows::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select external_source_only_confirmed::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select statement_consumer_confirmed::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select balance_sheet_presentation_confirmed::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select analysis_consumer_confirmed::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select ratio_consumer_confirmed::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select trend_consumer_confirmed::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select dashboard_consumer_confirmed::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select total_assets_amount::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select total_liabilities_amount::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select equity_before_current_result_amount::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select current_period_result_amount::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select equity_including_current_result_amount::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select balance_gap_after_current_result_amount::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select current_ratio_value::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select debt_to_equity_value::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select net_profit_margin_value::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select trend_rows_with_previous_value::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select trend_rows_with_delta::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select balance_sheet_balance_check_ok::text from l10n_am_external_pipeline_proof order by run_at desc nulls last, id desc limit 1), 'false')
        """,
    )
    external_daily_checklist_proof_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from l10n_am_external_daily_checklist_proof),
            (select count(*)::int from l10n_am_external_daily_checklist_proof where state = 'passed'),
            coalesce((select state from l10n_am_external_daily_checklist_proof order by run_at desc nulls last, id desc limit 1), ''),
            coalesce((select cleanup_confirmed::text from l10n_am_external_daily_checklist_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select journal_posting_attempted::text from l10n_am_external_daily_checklist_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select temporary_profiles_created::text from l10n_am_external_daily_checklist_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select temporary_intakes_created::text from l10n_am_external_daily_checklist_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select checklist_rows::text from l10n_am_external_daily_checklist_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select complete_source_answers_rows::text from l10n_am_external_daily_checklist_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select owner_review_rows::text from l10n_am_external_daily_checklist_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select import_first_dataset_rows::text from l10n_am_external_daily_checklist_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select safe_to_import_rows::text from l10n_am_external_daily_checklist_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select package_backed_rows::text from l10n_am_external_daily_checklist_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select unsafe_rows::text from l10n_am_external_daily_checklist_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select missing_answer_intakes::text from l10n_am_external_daily_checklist_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select owner_review_intakes::text from l10n_am_external_daily_checklist_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select ready_for_profile_intakes::text from l10n_am_external_daily_checklist_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select profile_created_intakes::text from l10n_am_external_daily_checklist_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select source_profile_count_delta::text from l10n_am_external_daily_checklist_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select source_intake_count_delta::text from l10n_am_external_daily_checklist_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select import_run_count_delta::text from l10n_am_external_daily_checklist_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select import_batch_count_delta::text from l10n_am_external_daily_checklist_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select import_line_count_delta::text from l10n_am_external_daily_checklist_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select account_move_count_delta::text from l10n_am_external_daily_checklist_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select account_move_line_count_delta::text from l10n_am_external_daily_checklist_proof order by run_at desc nulls last, id desc limit 1), '0')
        """,
    )
    external_source_record_blocker_proof_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from l10n_am_external_source_record_blocker_proof),
            (select count(*)::int from l10n_am_external_source_record_blocker_proof where state = 'passed'),
            coalesce((select state from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), ''),
            coalesce((select cleanup_confirmed::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select journal_posting_attempted::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select primary_source_profile_rows::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select checklist_rows::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select collect_first_source_answers_rows::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select complete_source_answers_rows::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select owner_review_rows::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select import_first_dataset_rows::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select import_due_rows::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select review_statement_summary_rows::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select ready_rows::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select operator_action_rows::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select not_operator_action_rows::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select answer_needed_rows::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select import_needed_rows::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select safe_to_import_rows::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select package_backed_rows::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select unsafe_rows::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select source_intake_rows::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select ready_source_intake_rows::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select profile_created_source_intake_rows::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select missing_answer_source_intake_rows::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select freshness_missing_rows::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select freshness_stale_rows::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select freshness_current_rows::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select reporting_ready_rows::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select source_profile_count_delta::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select source_intake_count_delta::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select import_run_count_delta::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select import_batch_count_delta::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select import_line_count_delta::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select account_move_count_delta::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0'),
            coalesce((select account_move_line_count_delta::text from l10n_am_external_source_record_blocker_proof order by run_at desc nulls last, id desc limit 1), '0')
        """,
    )
    bank_statement_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from l10n_am_bank_statement_profile),
            (select count(*)::int from l10n_am_bank_statement_profile where active),
            (select count(*)::int from l10n_am_bank_statement_profile where parser_kind = 'camt_052'),
            (select count(*)::int from l10n_am_bank_statement_profile where parser_kind = 'mt940'),
            (select count(*)::int from l10n_am_bank_statement_profile where parser_kind in ('generic_csv', 'armenian_csv')),
            (select count(*)::int from l10n_am_bank_statement_run),
            (select count(*)::int from l10n_am_bank_statement_line),
            (select count(*)::int from l10n_am_bank_statement_match)
        """,
    )
    release_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from l10n_am_release),
            coalesce((
                select count(*)::text
                from l10n_am_release_line
                where release_id = (
                    select id from l10n_am_release
                    order by snapshot_at desc nulls last, id desc limit 1
                )
            ), '0'),
            coalesce((select id::text from l10n_am_release order by snapshot_at desc nulls last, id desc limit 1), '0'),
            coalesce((select state from l10n_am_release order by snapshot_at desc nulls last, id desc limit 1), ''),
            coalesce((select version from l10n_am_release order by snapshot_at desc nulls last, id desc limit 1), ''),
            coalesce((select module_count::text from l10n_am_release order by snapshot_at desc nulls last, id desc limit 1), '0'),
            coalesce((select test_count_total::text from l10n_am_release order by snapshot_at desc nulls last, id desc limit 1), '0'),
            coalesce((select source_file_count::text from l10n_am_release order by snapshot_at desc nulls last, id desc limit 1), '0'),
            coalesce((select total_python_loc::text from l10n_am_release order by snapshot_at desc nulls last, id desc limit 1), '0'),
            coalesce((select version_aligned_count::text from l10n_am_release order by snapshot_at desc nulls last, id desc limit 1), '0'),
            coalesce((select version_mismatch_count::text from l10n_am_release order by snapshot_at desc nulls last, id desc limit 1), '0'),
            coalesce((select missing_filesystem_count::text from l10n_am_release order by snapshot_at desc nulls last, id desc limit 1), '0'),
            coalesce((select account_move_count_delta::text from l10n_am_release order by snapshot_at desc nulls last, id desc limit 1), '0'),
            coalesce((select account_account_count_delta::text from l10n_am_release order by snapshot_at desc nulls last, id desc limit 1), '0'),
            coalesce((select account_tax_count_delta::text from l10n_am_release order by snapshot_at desc nulls last, id desc limit 1), '0')
        """,
    )
    operator_checklist_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from l10n_am_oc_item),
            (select count(*)::int from l10n_am_oc_item where state = 'open'),
            (select count(*)::int from l10n_am_oc_item where state = 'in_progress'),
            (select count(*)::int from l10n_am_oc_item where state = 'blocked'),
            (select count(*)::int from l10n_am_oc_item where state = 'done'),
            (select count(*)::int from l10n_am_oc_item where priority = '2'),
            (select count(*)::int from l10n_am_oc_item where category = 'chart'),
            (select count(*)::int from l10n_am_oc_item where category = 'tax'),
            (select count(*)::int from l10n_am_oc_item where category = 'e_invoice'),
            (select count(*)::int from l10n_am_oc_item where category = 'external_finance'),
            (select count(*)::int from l10n_am_oc_item where category = 'ai'),
            (select count(*)::int from l10n_am_oc_item where category = 'oca'),
            (select count(*)::int from l10n_am_oc_item where target_module like 'l10n_am%'),
            (select count(*)::int from l10n_am_oc_item where target_module like 'l10n_am%' and coalesce(trim(answer_key_text), '') != ''),
            (select count(*)::int from l10n_am_oc_item where target_module like 'l10n_am%' and coalesce(trim(blocking_gate), '') != ''),
            (select count(*)::int from l10n_am_oc_item where target_module like 'l10n_am%' and coalesce(trim(evidence_required), '') != ''),
            (select count(*)::int from l10n_am_oc_item where target_module like 'l10n_am%' and coalesce(trim(completion_criteria), '') != ''),
            (
                select coalesce(min(array_length(regexp_split_to_array(trim(answer_key_text), E'\\s*\\n\\s*'), 1)), 0)::int
                from l10n_am_oc_item
                where target_module like 'l10n_am%' and coalesce(trim(answer_key_text), '') != ''
            ),
            (
                select count(*)::int
                from l10n_am_oc_item
                where coalesce(accounting_mutation_allowed, false)
                   or coalesce(external_service_call_allowed, false)
                   or coalesce(production_action_allowed, false)
            ),
            (
                select count(*)::int
                from l10n_am_oc_item
                where target_module = 'l10n_am_external_finance'
                  and blocking_gate = 'external_finance_source_intake_gate'
                  and answer_key_text like '%software_name%'
                  and answer_key_text like '%trial_balance_headers%'
                  and answer_key_text like '%general_ledger_headers%'
            ),
            (
                select count(*)::int
                from ir_act_window
                where res_model = 'l10n_am_oc.item'
                  and name::text like '%Current Answer Requests%'
            )
        """,
    )
    operator_answer_intake_result = docker_psql(
        root,
        """
        select
            (
                select count(*)::int
                from ir_model
                where model in ('l10n_am_oc.answer.intake', 'l10n_am_oc.answer.intake.wizard')
            ),
            (
                select count(*)::int
                from ir_ui_view
                where model in ('l10n_am_oc.answer.intake', 'l10n_am_oc.answer.intake.wizard')
            ),
            (
                select count(*)::int
                from ir_act_window
                where res_model in ('l10n_am_oc.answer.intake', 'l10n_am_oc.answer.intake.wizard')
            ),
            (
                select count(*)::int
                from ir_model_access access
                join ir_model model on model.id = access.model_id
                where model.model in ('l10n_am_oc.answer.intake', 'l10n_am_oc.answer.intake.wizard')
                  and access.perm_read
                  and access.perm_create
                  and not access.perm_unlink
            ),
            (select count(*)::int from l10n_am_oc_answer_intake),
            (select count(*)::int from l10n_am_oc_answer_intake where validation_status = 'ready_for_review'),
            (select count(*)::int from l10n_am_oc_answer_intake where validation_status = 'missing_answers'),
            (select count(*)::int from l10n_am_oc_answer_intake where validation_status = 'missing_evidence'),
            (select count(*)::int from l10n_am_oc_answer_intake where validation_status = 'invalid_json'),
            (
                select count(*)::int
                from l10n_am_oc_answer_intake
                where coalesce(payload_stored, false)
                   or coalesce(answer_body_stored, false)
                   or coalesce(accounting_mutation_attempted, false)
                   or coalesce(external_service_call_attempted, false)
                   or coalesce(production_action_attempted, false)
            ),
            coalesce((select payload_hash from l10n_am_oc_answer_intake order by received_at desc nulls last, id desc limit 1), ''),
            coalesce((select validation_status from l10n_am_oc_answer_intake order by received_at desc nulls last, id desc limit 1), ''),
            coalesce((select answer_key_count::text from l10n_am_oc_answer_intake order by received_at desc nulls last, id desc limit 1), '0'),
            coalesce((select answered_key_count::text from l10n_am_oc_answer_intake order by received_at desc nulls last, id desc limit 1), '0'),
            coalesce((select missing_key_count::text from l10n_am_oc_answer_intake order by received_at desc nulls last, id desc limit 1), '0')
        """,
    )
    operator_answer_bundle_result = docker_psql(
        root,
        """
        select
            (
                select count(*)::int
                from ir_model
                where model in (
                    'l10n_am_oc.answer.bundle',
                    'l10n_am_oc.answer.bundle.line',
                    'l10n_am_oc.answer.bundle.wizard'
                )
            ),
            (
                select count(*)::int
                from ir_ui_view
                where model in (
                    'l10n_am_oc.answer.bundle',
                    'l10n_am_oc.answer.bundle.line',
                    'l10n_am_oc.answer.bundle.wizard'
                )
            ),
            (
                select count(*)::int
                from ir_act_window
                where res_model in (
                    'l10n_am_oc.answer.bundle',
                    'l10n_am_oc.answer.bundle.wizard'
                )
            ),
            (
                select count(*)::int
                from ir_model_access access
                join ir_model model on model.id = access.model_id
                where model.model in (
                    'l10n_am_oc.answer.bundle',
                    'l10n_am_oc.answer.bundle.line',
                    'l10n_am_oc.answer.bundle.wizard'
                )
                  and access.perm_read
                  and access.perm_create
                  and not access.perm_unlink
            ),
            (select count(*)::int from l10n_am_oc_answer_bundle),
            (select count(*)::int from l10n_am_oc_answer_bundle_line),
            (
                select count(*)::int
                from l10n_am_oc_answer_bundle
                where coalesce(filled_answer_body_stored, false)
                   or coalesce(accounting_mutation_attempted, false)
                   or coalesce(external_service_call_attempted, false)
                   or coalesce(production_action_attempted, false)
            ),
            coalesce((select item_count::text from l10n_am_oc_answer_bundle order by generated_at desc nulls last, id desc limit 1), '0'),
            coalesce((select open_item_count::text from l10n_am_oc_answer_bundle order by generated_at desc nulls last, id desc limit 1), '0'),
            coalesce((select high_priority_count::text from l10n_am_oc_answer_bundle order by generated_at desc nulls last, id desc limit 1), '0'),
            coalesce((select answer_key_count_total::text from l10n_am_oc_answer_bundle order by generated_at desc nulls last, id desc limit 1), '0'),
            coalesce((select evidence_request_count::text from l10n_am_oc_answer_bundle order by generated_at desc nulls last, id desc limit 1), '0'),
            coalesce((select blocking_gate_count::text from l10n_am_oc_answer_bundle order by generated_at desc nulls last, id desc limit 1), '0'),
            coalesce((select payload_hash from l10n_am_oc_answer_bundle order by generated_at desc nulls last, id desc limit 1), ''),
            coalesce((select template_payload_stored::text from l10n_am_oc_answer_bundle order by generated_at desc nulls last, id desc limit 1), 'false'),
            coalesce((select filled_answer_body_stored::text from l10n_am_oc_answer_bundle order by generated_at desc nulls last, id desc limit 1), 'false')
        """,
    )
    operator_answer_bundle_intake_result = docker_psql(
        root,
        """
        select
            (
                select count(*)::int
                from ir_model
                where model in (
                    'l10n_am_oc.answer.bundle.intake',
                    'l10n_am_oc.answer.bundle.intake.wizard'
                )
            ),
            (
                select count(*)::int
                from ir_ui_view
                where model in (
                    'l10n_am_oc.answer.bundle.intake',
                    'l10n_am_oc.answer.bundle.intake.wizard'
                )
            ),
            (
                select count(*)::int
                from ir_act_window
                where res_model in (
                    'l10n_am_oc.answer.bundle.intake',
                    'l10n_am_oc.answer.bundle.intake.wizard'
                )
            ),
            (
                select count(*)::int
                from ir_model_access access
                join ir_model model on model.id = access.model_id
                where model.model in (
                    'l10n_am_oc.answer.bundle.intake',
                    'l10n_am_oc.answer.bundle.intake.wizard'
                )
                  and access.perm_read
                  and access.perm_create
                  and not access.perm_unlink
            ),
            (select count(*)::int from l10n_am_oc_answer_bundle_intake),
            (select count(*)::int from l10n_am_oc_answer_bundle_intake where validation_status = 'ready_for_review'),
            (select count(*)::int from l10n_am_oc_answer_bundle_intake where validation_status = 'ready_for_review' and source_kind = 'operator_supplied'),
            (select count(*)::int from l10n_am_oc_answer_bundle_intake where validation_status = 'ready_for_review' and source_kind = 'synthetic_proof'),
            (select count(*)::int from l10n_am_oc_answer_bundle_intake where validation_status = 'ready_for_review' and source_kind = 'legacy_unknown'),
            (
                select count(*)::int
                from l10n_am_oc_answer_bundle_intake
                where source_kind is null
                   or source_kind not in ('operator_supplied', 'synthetic_proof', 'legacy_unknown')
            ),
            (select count(*)::int from l10n_am_oc_answer_bundle_intake where validation_status = 'missing_items'),
            (select count(*)::int from l10n_am_oc_answer_bundle_intake where validation_status = 'missing_answers'),
            (select count(*)::int from l10n_am_oc_answer_bundle_intake where validation_status = 'missing_evidence'),
            (select count(*)::int from l10n_am_oc_answer_bundle_intake where validation_status = 'invalid_json'),
            (
                select count(*)::int
                from l10n_am_oc_answer_bundle_intake
                where coalesce(payload_stored, false)
                   or coalesce(answer_body_stored, false)
                   or coalesce(accounting_mutation_attempted, false)
                   or coalesce(external_service_call_attempted, false)
                   or coalesce(production_action_attempted, false)
            ),
            coalesce((select validation_status from l10n_am_oc_answer_bundle_intake order by received_at desc nulls last, id desc limit 1), ''),
            coalesce((select source_kind from l10n_am_oc_answer_bundle_intake order by received_at desc nulls last, id desc limit 1), ''),
            coalesce((select expected_item_count::text from l10n_am_oc_answer_bundle_intake order by received_at desc nulls last, id desc limit 1), '0'),
            coalesce((select matched_item_count::text from l10n_am_oc_answer_bundle_intake order by received_at desc nulls last, id desc limit 1), '0'),
            coalesce((select answer_key_count_total::text from l10n_am_oc_answer_bundle_intake order by received_at desc nulls last, id desc limit 1), '0'),
            coalesce((select answered_key_count_total::text from l10n_am_oc_answer_bundle_intake order by received_at desc nulls last, id desc limit 1), '0'),
            coalesce((select missing_key_count_total::text from l10n_am_oc_answer_bundle_intake order by received_at desc nulls last, id desc limit 1), '0'),
            coalesce((select evidence_present_count::text from l10n_am_oc_answer_bundle_intake order by received_at desc nulls last, id desc limit 1), '0')
        """,
    )
    operator_dashboard_result = docker_psql(
        root,
        """
        select
            (
                select count(*)::int
                from ir_model
                where model = 'l10n_am_oc.dashboard'
            ),
            (
                select count(*)::int
                from ir_ui_view
                where model = 'l10n_am_oc.dashboard'
            ),
            (
                select count(*)::int
                from ir_act_window
                where res_model = 'l10n_am_oc.dashboard'
            ),
            (
                select count(*)::int
                from ir_model_access access
                join ir_model model on model.id = access.model_id
                where model.model = 'l10n_am_oc.dashboard'
                  and access.perm_read
                  and not access.perm_write
                  and not access.perm_create
                  and not access.perm_unlink
            ),
            (select count(*)::int from l10n_am_oc_dashboard),
            coalesce((select item_count::text from l10n_am_oc_dashboard limit 1), '0'),
            coalesce((select open_item_count::text from l10n_am_oc_dashboard limit 1), '0'),
            coalesce((select high_priority_count::text from l10n_am_oc_dashboard limit 1), '0'),
            coalesce((select current_answer_request_count::text from l10n_am_oc_dashboard limit 1), '0'),
            coalesce((select answer_key_count_total::text from l10n_am_oc_dashboard limit 1), '0'),
            coalesce((select evidence_request_count::text from l10n_am_oc_dashboard limit 1), '0'),
            coalesce((select blocking_gate_count::text from l10n_am_oc_dashboard limit 1), '0'),
            coalesce((select external_first_source_request_count::text from l10n_am_oc_dashboard limit 1), '0'),
            coalesce((select bundle_count::text from l10n_am_oc_dashboard limit 1), '0'),
            coalesce((select latest_bundle_item_count::text from l10n_am_oc_dashboard limit 1), '0'),
            coalesce((select latest_bundle_answer_key_count_total::text from l10n_am_oc_dashboard limit 1), '0'),
            coalesce((select bundle_intake_preview_count::text from l10n_am_oc_dashboard limit 1), '0'),
            coalesce((select ready_bundle_preview_count::text from l10n_am_oc_dashboard limit 1), '0'),
            coalesce((select operator_ready_bundle_preview_count::text from l10n_am_oc_dashboard limit 1), '0'),
            coalesce((select synthetic_ready_bundle_preview_count::text from l10n_am_oc_dashboard limit 1), '0'),
            coalesce((select owner_evidence_ready::text from l10n_am_oc_dashboard limit 1), 'false'),
            coalesce((select readiness_status from l10n_am_oc_dashboard limit 1), ''),
            coalesce((select unsafe_answer_request_count::text from l10n_am_oc_dashboard limit 1), '0'),
            coalesce((select unsafe_intake_preview_count::text from l10n_am_oc_dashboard limit 1), '0'),
            coalesce((select answer_body_stored::text from l10n_am_oc_dashboard limit 1), 'false'),
            coalesce((select accounting_mutation_allowed::text from l10n_am_oc_dashboard limit 1), 'false'),
            coalesce((select accounting_mutation_attempted::text from l10n_am_oc_dashboard limit 1), 'false'),
            coalesce((select external_service_call_attempted::text from l10n_am_oc_dashboard limit 1), 'false'),
            coalesce((select production_action_attempted::text from l10n_am_oc_dashboard limit 1), 'false')
        """,
    )
    operator_notification_rollup_result = docker_psql(
        root,
        """
        select
            (
                select count(*)::int
                from ir_model
                where model = 'l10n_am_oc.notification.rollup'
            ),
            (
                select count(*)::int
                from ir_ui_view
                where model = 'l10n_am_oc.notification.rollup'
            ),
            (
                select count(*)::int
                from ir_act_window
                where res_model = 'l10n_am_oc.notification.rollup'
            ),
            (
                select count(*)::int
                from ir_model_access access
                join ir_model model on model.id = access.model_id
                where model.model = 'l10n_am_oc.notification.rollup'
                  and access.perm_read
                  and not access.perm_write
                  and not access.perm_create
                  and not access.perm_unlink
            ),
            (select count(*)::int from l10n_am_oc_notification_rollup),
            coalesce((select open_item_count::text from l10n_am_oc_notification_rollup limit 1), '0'),
            coalesce((select high_priority_open_count::text from l10n_am_oc_notification_rollup limit 1), '0'),
            coalesce((select overdue_item_count::text from l10n_am_oc_notification_rollup limit 1), '0'),
            coalesce((select due_soon_item_count::text from l10n_am_oc_notification_rollup limit 1), '0'),
            coalesce((select no_due_date_item_count::text from l10n_am_oc_notification_rollup limit 1), '0'),
            coalesce((select current_answer_request_count::text from l10n_am_oc_notification_rollup limit 1), '0'),
            coalesce((select external_first_source_request_count::text from l10n_am_oc_notification_rollup limit 1), '0'),
            coalesce((select blocking_gate_count::text from l10n_am_oc_notification_rollup limit 1), '0'),
            coalesce((select unsafe_answer_request_count::text from l10n_am_oc_notification_rollup limit 1), '0'),
            coalesce((select notification_status from l10n_am_oc_notification_rollup limit 1), ''),
            coalesce((select sends_email::text from l10n_am_oc_notification_rollup limit 1), 'false'),
            coalesce((select creates_activity::text from l10n_am_oc_notification_rollup limit 1), 'false'),
            coalesce((select clears_owner_gate::text from l10n_am_oc_notification_rollup limit 1), 'false'),
            coalesce((select accounting_mutation_allowed::text from l10n_am_oc_notification_rollup limit 1), 'false'),
            coalesce((select external_service_call_allowed::text from l10n_am_oc_notification_rollup limit 1), 'false'),
            coalesce((select production_action_allowed::text from l10n_am_oc_notification_rollup limit 1), 'false')
        """,
    )
    operator_decision_board_result = docker_psql(
        root,
        """
        select
            (
                select count(*)::int
                from ir_model
                where model = 'l10n_am_oc.decision.board'
            ),
            (
                select count(*)::int
                from ir_ui_view
                where model = 'l10n_am_oc.decision.board'
            ),
            (
                select count(*)::int
                from ir_act_window
                where res_model = 'l10n_am_oc.decision.board'
            ),
            (
                select count(*)::int
                from ir_model_access access
                join ir_model model on model.id = access.model_id
                where model.model = 'l10n_am_oc.decision.board'
                  and access.perm_read
                  and not access.perm_write
                  and not access.perm_create
                  and not access.perm_unlink
            ),
            (select count(*)::int from l10n_am_oc_decision_board),
            (select count(*)::int from l10n_am_oc_decision_board where status = 'blocked'),
            (select count(*)::int from l10n_am_oc_decision_board where evidence_ready),
            coalesce((select sum(answer_key_count)::text from l10n_am_oc_decision_board), '0'),
            coalesce((select sum(blocked_gate_count)::text from l10n_am_oc_decision_board), '0'),
            coalesce((select sum(related_item_count)::text from l10n_am_oc_decision_board), '0'),
            coalesce((select sum(open_related_item_count)::text from l10n_am_oc_decision_board), '0'),
            (
                select count(*)::int
                from l10n_am_oc_decision_board
                where decision_key = 'first_external_source'
                  and coalesce(evidence_summary, '') like '%%First source requests:%%'
                  and coalesce(evidence_summary, '') like '%%source intakes:%%'
                  and coalesce(evidence_summary, '') like '%%safe to import:%%'
                  and coalesce(evidence_summary, '') like '%%next: collect_first_source_answers%%'
            ),
            coalesce((
                select evidence_summary
                from l10n_am_oc_decision_board
                where decision_key = 'first_external_source'
                limit 1
            ), ''),
            (
                select count(*)::int
                from l10n_am_oc_decision_board
                where decision_key = 'chart_approval'
                  and coalesce(evidence_summary, '') like '%%Development replacement proven: true%%'
                  and coalesce(evidence_summary, '') like '%%production ready: false%%'
                  and coalesce(evidence_summary, '') like '%%POS receivable: 1310%%'
                  and coalesce(evidence_summary, '') like '%%next: accountant_approval%%'
            ),
            coalesce((
                select evidence_summary
                from l10n_am_oc_decision_board
                where decision_key = 'chart_approval'
                limit 1
            ), ''),
            (
                select count(*)::int
                from l10n_am_oc_decision_board
                where decision_key = 'rag_source_policy'
                  and coalesce(evidence_summary, '') like '%%RAG source packets:%%'
                  and coalesce(evidence_summary, '') like '%%safe to ingest:%%'
                  and coalesce(evidence_summary, '') like '%%crawl/index allowed:%%'
                  and coalesce(evidence_summary, '') like '%%next: owner_legal_source_policy_approval%%'
            ),
            coalesce((
                select evidence_summary
                from l10n_am_oc_decision_board
                where decision_key = 'rag_source_policy'
                limit 1
            ), ''),
            (
                select count(*)::int
                from l10n_am_oc_decision_board
                where decision_key = 'tax_einvoice_scope'
                  and coalesce(evidence_summary, '') like '%%Tax mappings:%%'
                  and coalesce(evidence_summary, '') like '%%tax returns:%%'
                  and coalesce(evidence_summary, '') like '%%e-invoice documents:%%'
                  and coalesce(evidence_summary, '') like '%%next: cpa_src_review%%'
            ),
            coalesce((
                select evidence_summary
                from l10n_am_oc_decision_board
                where decision_key = 'tax_einvoice_scope'
                limit 1
            ), ''),
            (
                select count(*)::int
                from l10n_am_oc_decision_board
                where decision_key = 'hayhashvapah_mcp_connector_contract'
                  and coalesce(evidence_summary, '') like '%%HayHashvapah MCP profiles:%%'
                  and coalesce(evidence_summary, '') like '%%disabled/dry-run profiles:%%'
                  and coalesce(evidence_summary, '') like '%%unblocked requests:%%'
                  and coalesce(evidence_summary, '') like '%%Tax Service attempts:%%'
                  and coalesce(evidence_summary, '') like '%%next: fill_hayhashvapah_mcp_answer_packet%%'
            ),
            coalesce((
                select evidence_summary
                from l10n_am_oc_decision_board
                where decision_key = 'hayhashvapah_mcp_connector_contract'
                limit 1
            ), ''),
            (
                select count(*)::int
                from l10n_am_oc_decision_board
                where decision_key in (
                    'first_external_source',
                    'chart_approval',
                    'enterprise_ai_path',
                    'rag_source_policy',
                    'tax_einvoice_scope',
                    'hayhashvapah_mcp_connector_contract',
                    'answer_body_storage'
                )
            ),
            (
                select count(*)::int
                from l10n_am_oc_decision_board
                where coalesce(stores_answer_body, false)
                   or coalesce(creates_odoo_record, false)
                   or coalesce(clears_owner_gate, false)
                   or coalesce(accounting_mutation_allowed, false)
                   or coalesce(external_service_call_allowed, false)
                   or coalesce(production_action_allowed, false)
            ),
            coalesce((select string_agg(decision_key || ':' || status, ',' order by sequence) from l10n_am_oc_decision_board), ''),
            (
                select count(*)::int
                from ir_model
                where model = 'l10n_am_oc.recommended.answer.evidence'
            ),
            (
                select count(*)::int
                from ir_ui_view
                where model = 'l10n_am_oc.recommended.answer.evidence'
            ),
            (
                select count(*)::int
                from ir_act_window
                where res_model = 'l10n_am_oc.recommended.answer.evidence'
            ),
            (
                select count(*)::int
                from ir_model_access access
                join ir_model model on model.id = access.model_id
                where model.model = 'l10n_am_oc.recommended.answer.evidence'
                  and access.perm_read
                  and not access.perm_write
                  and not access.perm_create
                  and not access.perm_unlink
            ),
            (select count(*)::int from l10n_am_oc_recommended_answer_evidence),
            (
                select count(*)::int
                from l10n_am_oc_recommended_answer_evidence
                where validation_status = 'ready_for_review'
                  and source_kind = 'operator_supplied'
                  and review_ready
                  and not production_ready
                  and answered_key_count = answer_key_count
            ),
            coalesce((select sum(answer_key_count)::text from l10n_am_oc_recommended_answer_evidence), '0'),
            coalesce((select sum(answered_key_count)::text from l10n_am_oc_recommended_answer_evidence), '0'),
            (
                select count(*)::int
                from l10n_am_oc_recommended_answer_evidence
                where coalesce(stores_answer_body, false)
                   or coalesce(creates_odoo_record, false)
                   or coalesce(clears_owner_gate, false)
                   or coalesce(accounting_mutation_allowed, false)
                   or coalesce(external_service_call_allowed, false)
                   or coalesce(production_action_allowed, false)
                   or coalesce(production_ready, false)
            ),
            (select count(*)::int from l10n_am_oc_decision_board where recommended_answer_ready),
            (select count(*)::int from l10n_am_oc_decision_board where production_evidence_ready),
            coalesce((
                select string_agg(decision_key || ':' || recommended_answer_ready::text, ',' order by sequence)
                from l10n_am_oc_decision_board
            ), '')
        """,
    )
    operator_evidence_handoff_result = docker_psql(
        root,
        """
        select
            (
                select count(*)::int
                from ir_model
                where model = 'l10n_am_oc.evidence.handoff'
            ),
            (
                select count(*)::int
                from ir_ui_view
                where model = 'l10n_am_oc.evidence.handoff'
            ),
            (
                select count(*)::int
                from ir_act_window
                where res_model = 'l10n_am_oc.evidence.handoff'
            ),
            (
                select count(*)::int
                from ir_model_access access
                join ir_model model on model.id = access.model_id
                where model.model = 'l10n_am_oc.evidence.handoff'
                  and access.perm_read
                  and not access.perm_write
                  and not access.perm_create
                  and not access.perm_unlink
            ),
            (select count(*)::int from l10n_am_oc_evidence_handoff),
            coalesce((select sum(answer_key_count)::text from l10n_am_oc_evidence_handoff), '0'),
            (select count(*)::int from l10n_am_oc_evidence_handoff where requires_private_reference),
            (select count(*)::int from l10n_am_oc_evidence_handoff where handoff_status = 'needs_bundle'),
            (select count(*)::int from l10n_am_oc_evidence_handoff where handoff_status = 'needs_operator_bundle'),
            (select count(*)::int from l10n_am_oc_evidence_handoff where handoff_status = 'single_preview_ready'),
            (select count(*)::int from l10n_am_oc_evidence_handoff where handoff_status = 'operator_bundle_ready'),
            (select count(*)::int from l10n_am_oc_evidence_handoff where latest_bundle_contains_item),
            coalesce((select max(operator_ready_bundle_preview_count)::text from l10n_am_oc_evidence_handoff), '0'),
            coalesce((select max(synthetic_ready_bundle_preview_count)::text from l10n_am_oc_evidence_handoff), '0'),
            (
                select count(*)::int
                from l10n_am_oc_evidence_handoff
                where coalesce(stores_answer_body, false)
                   or coalesce(creates_odoo_record, false)
                   or coalesce(clears_owner_gate, false)
                   or coalesce(accounting_mutation_allowed, false)
                   or coalesce(external_service_call_allowed, false)
                   or coalesce(production_action_allowed, false)
            ),
            coalesce((select string_agg(handoff_status || ':' || count::text, ',' order by handoff_status) from (
                select handoff_status, count(*)::int
                from l10n_am_oc_evidence_handoff
                group by handoff_status
            ) status_counts), '')
        """,
    )

    return {
        "odoo_version": version["stdout"] if version["ok"] else "",
        "odoo_version_error": version["stderr"],
        "module_rows": modules,
        "module_query_ok": modules_result["ok"],
        "existing_custom_tables": existing_tables,
        "missing_custom_tables": sorted(set(EXPECTED_CUSTOM_TABLES) - set(existing_tables)),
        "table_query_ok": tables_result["ok"],
        "ai_sources": row_or_empty(ai_sources_result, ["total", "ready", "approved", "crawl_allowed", "index_allowed"]),
        "ai_source_approval_packets": row_or_empty(
            ai_source_approval_packets_result,
            [
                "total",
                "distinct_sources",
                "blocked",
                "ready_for_source_update",
                "applied_to_source",
                "owner_approved",
                "legal_approved",
                "robots_allowed",
                "storage_enabled",
                "crawl_policy_enabled",
                "index_policy_enabled",
                "source_write_applied",
                "crawl_attempted",
                "index_attempted",
                "model_calls_attempted",
                "credentials_stored",
                "accounting_record_mutation_allowed",
                "journal_posting_allowed",
                "filing_submission_allowed",
            ],
        ),
        "ai_rag_ingestion_checklist": row_or_empty(
            ai_rag_ingestion_checklist_result,
            [
                "total",
                "distinct_sources",
                "packet_rows",
                "missing_packets",
                "safe_to_ingest",
                "blocked",
                "owner_approval_next",
                "source_write_applied",
                "crawl_allowed",
                "index_allowed",
                "crawl_attempted",
                "index_attempted",
                "model_calls_attempted",
                "credentials_stored",
                "accounting_record_mutation_allowed",
                "journal_posting_allowed",
                "filing_submission_allowed",
            ],
        ),
        "ai_backends": row_or_empty(ai_backends_result, ["total", "ready", "ready_embedding", "ready_generation", "model_calls_allowed"]),
        "ai_copilot_requests": row_or_empty(
            ai_copilot_result,
            [
                "total",
                "blocked",
                "ready",
                "latest_state",
                "latest_ready_source_count",
                "latest_ready_embedding_backend_count",
                "latest_ready_generation_backend_count",
                "latest_model_calls_attempted",
                "latest_crawl_attempted",
                "latest_index_attempted",
                "latest_accounting_record_mutation_attempted",
                "latest_journal_posting_attempted",
                "latest_filing_submission_attempted",
            ],
        ),
        "ai_copilot_guardrail_proof": row_or_empty(
            ai_copilot_guardrail_proof_result,
            [
                "total",
                "passed",
                "latest_id",
                "latest_state",
                "latest_detected_language",
                "latest_request_state",
                "latest_temporary_requests_created",
                "latest_source_count",
                "latest_named_source_count",
                "latest_ready_source_count",
                "latest_backend_count",
                "latest_ready_embedding_backend_count",
                "latest_ready_generation_backend_count",
                "latest_official_source_order_confirmed",
                "latest_blocked_refusal_confirmed",
                "latest_cleanup_confirmed",
                "latest_request_count_delta",
                "latest_response_count_delta",
                "latest_tool_call_count_delta",
                "latest_account_move_count_delta",
                "latest_account_move_line_count_delta",
                "latest_crawl_attempted",
                "latest_index_attempted",
                "latest_model_calls_attempted",
                "latest_accounting_record_mutation_attempted",
                "latest_journal_posting_attempted",
                "latest_filing_submission_attempted",
            ],
        ),
        "ai_provider_policies": row_or_empty(
            ai_provider_policy_result,
            [
                "total",
                "blocked",
                "ready_metadata_only",
                "ready_for_activation",
                "latest_state",
                "latest_source_policy_status",
                "latest_backend_policy_status",
                "latest_ready_source_count",
                "latest_ready_embedding_backend_count",
                "latest_ready_generation_backend_count",
                "latest_ready_enterprise_backend_count",
                "latest_crawl_attempted",
                "latest_index_attempted",
                "latest_model_calls_attempted",
                "latest_credentials_stored",
                "latest_accounting_record_mutation_allowed",
                "latest_journal_posting_allowed",
                "latest_filing_submission_allowed",
            ],
        ),
        "ai_rag_pipeline_proof": row_or_empty(
            ai_rag_pipeline_proof_result,
            [
                "total",
                "passed",
                "snippet_rows",
                "latest_id",
                "latest_state",
                "latest_embedding_model_id",
                "latest_generation_model_id",
                "latest_temporary_sources_created",
                "latest_temporary_backends_created",
                "latest_temporary_snippets_created",
                "latest_temporary_requests_created",
                "latest_retrieved_snippet_count",
                "latest_request_ready",
                "latest_retrieval_executed",
                "latest_official_source_first",
                "latest_cleanup_confirmed",
                "latest_source_count_delta",
                "latest_backend_count_delta",
                "latest_snippet_count_delta",
                "latest_request_count_delta",
                "latest_response_count_delta",
                "latest_tool_call_count_delta",
                "latest_account_move_count_delta",
                "latest_account_move_line_count_delta",
                "latest_crawl_attempted",
                "latest_index_attempted",
                "latest_embedding_model_call_attempted",
                "latest_generation_model_call_attempted",
                "latest_accounting_record_mutation_attempted",
                "latest_journal_posting_attempted",
                "latest_filing_submission_attempted",
            ],
        ),
        "chart_sources": row_or_empty(chart_result, ["total", "validated", "accountant_approved_validated"]),
        "chart_load_proof": row_or_empty(
            chart_load_proof_result,
            [
                "total",
                "latest_state",
                "latest_chart_template_code",
                "latest_account_count",
                "latest_tax_count",
                "latest_missing_required_code_count",
                "latest_rollback_confirmed",
                "latest_pos_receivable_code",
                "latest_sale_tax_name",
                "latest_purchase_tax_name",
            ],
        ),
        "chart_approval_packets": row_or_empty(
            chart_approval_packet_result,
            [
                "total",
                "blocked",
                "ready_for_source_apply",
                "applied_to_source",
                "accountant_approved",
                "cpa_approved",
                "tax_mapping_approved",
                "source_write_applied",
                "latest_state",
                "latest_account_template_rows",
                "latest_tax_template_rows",
                "latest_missing_required_code_count",
                "latest_non_digit_code_count",
                "latest_non_4_digit_code_count",
                "latest_duplicate_code_count",
                "latest_account_account_count_delta",
                "latest_account_tax_count_delta",
                "latest_journal_posting_attempted",
            ],
        ),
        "chart_replacement_checklist": row_or_empty(
            chart_replacement_checklist_result,
            [
                "total",
                "development_replacement_proven",
                "production_replacement_ready",
                "accountant_approval_next",
                "latest_proof_state",
                "latest_packet_state",
                "latest_account_count",
                "latest_tax_count",
                "latest_account_template_rows",
                "latest_tax_template_rows",
                "latest_missing_required_code_count",
                "latest_pos_receivable_code",
                "latest_rollback_confirmed",
                "latest_account_account_count_delta",
                "latest_account_tax_count_delta",
                "latest_journal_posting_attempted",
                "latest_next_action",
            ],
        ),
        "tax_report_mappings": row_or_empty(
            tax_report_mappings_result,
            [
                "total",
                "active",
                "vat",
                "profit_tax",
                "employee_income_tax",
                "needs_cpa_review",
                "approved",
                "metadata_only",
                "account_report_implemented",
                "required_for_certification",
                "blocks_production",
                "with_tax_template_ids",
                "with_account_codes",
            ],
        ),
        "tax_return_module": row_or_empty(
            tax_return_module_result,
            [
                "return_models",
                "return_line_models",
                "safety_fields",
                "filed_state_options",
                "return_rows",
                "reviewed_rows",
                "unblocked_return_rows",
                "filing_attempted_rows",
                "report_actions",
                "report_templates",
                "wizard_actions",
                "wizard_views",
            ],
        ),
        "einvoice_module": row_or_empty(
            einvoice_module_result,
            [
                "document_models",
                "document_line_models",
                "ubl_generator_models",
                "mcp_profile_models",
                "mcp_tool_contract_models",
                "mcp_request_models",
                "mcp_answer_preview_models",
                "mcp_answer_preview_wizard_models",
                "mcp_api_adapter_candidate_models",
                "mcp_api_endpoint_contract_models",
                "mcp_api_dry_run_review_models",
                "mcp_api_adapter_contract_review_models",
                "safety_fields",
                "mcp_request_safety_fields",
                "mcp_answer_preview_safety_fields",
                "mcp_profile_github_discovery_fields",
                "mcp_api_adapter_discovery_fields",
                "mcp_api_endpoint_safety_fields",
                "mcp_api_dry_run_review_safety_fields",
                "mcp_api_adapter_contract_review_safety_fields",
                "document_rows",
                "operator_upload_rows",
                "unblocked_document_rows",
                "src_submission_attempted_rows",
                "pki_signing_attempted_rows",
                "provider_upload_attempted_rows",
                "mcp_profile_rows",
                "active_mcp_profile_rows",
                "disabled_or_dry_run_mcp_profile_rows",
                "unsafe_mcp_profile_rows",
                "fiscal_source_repo_mcp_profile_rows",
                "exact_repo_mcp_profile_rows",
                "mcp_profile_github_discovery_rows",
                "mcp_api_adapter_candidate_rows",
                "safe_mcp_api_adapter_candidate_rows",
                "unsafe_mcp_api_adapter_candidate_rows",
                "mcp_api_endpoint_contract_rows",
                "safe_mcp_api_endpoint_contract_rows",
                "unsafe_mcp_api_endpoint_contract_rows",
                "dry_run_mcp_api_endpoint_contract_rows",
                "blocked_mcp_api_endpoint_contract_rows",
                "expected_route_mcp_api_endpoint_contract_rows",
                "mcp_api_dry_run_review_rows",
                "ready_mcp_api_dry_run_review_rows",
                "blocked_mcp_api_dry_run_review_rows",
                "safe_endpoint_mcp_api_dry_run_review_rows",
                "stored_body_mcp_api_dry_run_review_rows",
                "unsafe_mcp_api_dry_run_review_rows",
                "mcp_api_adapter_contract_review_rows",
                "ready_mcp_api_adapter_contract_review_rows",
                "blocked_mcp_api_adapter_contract_review_rows",
                "suite_evidence_mcp_api_adapter_contract_review_rows",
                "stored_body_mcp_api_adapter_contract_review_rows",
                "unsafe_mcp_api_adapter_contract_review_rows",
                "mcp_tool_contract_rows",
                "active_mcp_tool_contract_rows",
                "disabled_mcp_tool_contract_rows",
                "production_only_mcp_tool_contract_rows",
                "taxservice_domain_mcp_tool_contract_rows",
                "schema_backed_mcp_tool_contract_rows",
                "unsafe_mcp_tool_contract_rows",
                "mcp_answer_preview_rows",
                "contract_ready_mcp_answer_preview_rows",
                "dry_run_ready_mcp_answer_preview_rows",
                "sandbox_ready_mcp_answer_preview_rows",
                "live_ready_mcp_answer_preview_rows",
                "rejected_mcp_answer_preview_rows",
                "stored_body_mcp_answer_preview_rows",
                "unsafe_mcp_answer_preview_rows",
                "mcp_request_rows",
                "prepared_mcp_request_rows",
                "unblocked_mcp_request_rows",
                "attempted_or_secret_mcp_request_rows",
                "mcp_request_payload_rows",
                "wizard_actions",
                "wizard_views",
                "mcp_actions",
                "mcp_views",
                "safe_document_access_rules",
                "safe_mcp_access_rules",
                "safe_mcp_answer_preview_access_rules",
                "readonly_mcp_api_endpoint_access_rules",
            ],
        ),
        "external_finance": row_or_empty(
            external_result,
            [
                "source_profiles",
                "adapter_contract_rows",
                "active_adapter_contract_rows",
                "adapter_contract_source_families",
                "adapter_contract_trial_balance_ready_rows",
                "adapter_contract_general_ledger_ready_rows",
                "unsafe_adapter_contract_rows",
                "adapter_contract_models",
                "adapter_contract_views",
                "adapter_contract_actions",
                "adapter_contract_read_only_access_rules",
                "source_intakes",
                "ready_source_intakes",
                "profile_created_source_intakes",
                "missing_answer_source_intakes",
                "column_maps",
                "import_runs",
                "confirmed_batches",
                "trial_balance_report_rows",
                "general_ledger_report_rows",
                "financial_statement_summary_rows",
                "balance_sheet_rows",
                "balance_sheet_presentation_rows",
                "profit_loss_rows",
                "financial_analysis_metric_rows",
                "financial_ratio_rows",
                "financial_trend_rows",
                "finance_dashboard_rows",
                "source_record_profiles",
                "current_source_record_profiles",
                "missing_source_record_profiles",
                "stale_source_record_profiles",
                "journal_posting_enabled_profiles",
                "reporting_readiness_rows",
                "reporting_ready_rows",
                "reporting_missing_source_rows",
                "reporting_stale_source_rows",
                "reporting_missing_summary_rows",
                "daily_checklist_rows",
                "daily_checklist_collect_answers",
                "daily_checklist_answer_needed",
                "daily_checklist_import_needed",
                "daily_checklist_safe_to_import",
                "daily_checklist_owner_review",
                "daily_checklist_unsafe",
                "daily_checklist_packaged",
                "daily_runbook_rows",
                "daily_runbook_collect_answers",
                "daily_runbook_refresh_needed",
                "daily_runbook_ready",
                "daily_runbook_safe_to_import",
                "daily_runbook_external_source_only",
                "daily_runbook_unsafe",
                "daily_runbook_packaged",
                "daily_runbook_reporting_ready",
                "daily_runbook_first_source_collect_answers",
                "daily_adapter_rows",
                "daily_adapter_trial_balance_rows",
                "daily_adapter_general_ledger_rows",
                "daily_adapter_pending_answers",
                "daily_adapter_collect_answers",
                "daily_adapter_manual_ready",
                "daily_adapter_connector_contract",
                "daily_adapter_safe_to_prepare",
                "daily_adapter_automatic_fetch",
                "daily_adapter_unsafe",
                "daily_adapter_packaged",
                "daily_adapter_contract_linked_rows",
                "daily_adapter_contract_manual_ready_rows",
                "daily_adapter_contract_automatic_fetch_rows",
                "daily_pair_expected_rows",
                "daily_pair_rows",
                "daily_pair_contract_ready_rows",
                "daily_pair_manual_ready_rows",
                "daily_pair_can_preflight_rows",
                "daily_pair_can_import_rows",
                "daily_pair_private_receipt_rows",
                "daily_pair_waiting_private_export_rows",
                "daily_pair_run_preflight_rows",
                "daily_pair_guarded_import_rows",
                "daily_pair_unsafe_rows",
                "daily_pair_models",
                "daily_pair_views",
                "daily_pair_actions",
                "daily_pair_read_only_access_rules",
                "first_source_request_rows",
                "first_source_request_collect_answers",
                "first_source_request_complete_answers",
                "first_source_request_owner_review",
                "first_source_request_import_ready",
                "first_source_request_packaged",
                "first_source_request_template_backed",
                "first_source_request_unsafe",
                "first_source_request_min_required",
                "first_source_request_min_blocking",
                "first_source_request_min_tb_headers",
                "first_source_request_min_gl_headers",
                "freshness_cron_rows",
            ],
        ),
        "external_first_source_recommended_intake": row_or_empty(
            external_first_source_recommended_intake_result,
            [
                "matching_intakes",
                "latest_intake_id",
                "answers_collected",
                "needs_owner_review",
                "zero_missing",
                "profile_attached",
                "profile_creation_allowed",
                "has_sample_file",
                "private_sample_reference",
                "owner_approved",
                "ready_for_profile",
                "profile_created",
                "matching_profiles",
                "journal_posting_enabled_profiles",
            ],
        ),
        "external_source_questions": row_or_empty(
            external_questions_result,
            [
                "total",
                "active",
                "required",
                "blocking",
                "all_family",
                "family_specific_families",
                "required_question_keys",
                "required_target_fields",
            ],
        ),
        "external_answer_templates": row_or_empty(
            external_answer_templates_result,
            [
                "total",
                "active",
                "source_families",
                "both_mode",
                "min_questions",
                "min_required",
                "min_blocking",
                "min_family_guidance",
            ],
        ),
        "external_onboarding_packages": row_or_empty(
            external_onboarding_packages_result,
            [
                "total",
                "active",
                "source_families",
                "both_mode",
                "ready_for_operator",
                "min_questions",
                "min_required",
                "min_blocking",
                "min_family_guidance",
                "min_trial_balance_headers",
                "min_general_ledger_headers",
                "packages_with_starter_csv",
                "unsafe_packages",
            ],
        ),
        "external_canonical_export_request": row_or_empty(
            external_canonical_export_request_result,
            [
                "models",
                "views",
                "actions",
                "readonly_access_rules",
                "active_requests",
                "armosphera_ready_requests",
                "armosphera_safe_requests",
                "armosphera_template_contracts",
                "linked_private_receipts",
            ],
        ),
        "external_private_export_receipt": row_or_empty(
            external_private_export_receipt_result,
            [
                "models",
                "views",
                "actions",
                "readonly_access_rules",
                "active_receipts",
                "armosphera_pending_receipts",
                "armosphera_pending_counts",
                "armosphera_safe_pending_receipts",
                "armosphera_handoff_paths",
                "armosphera_odoo_pair_preflight_waiting",
                "armosphera_odoo_pair_preflight_ready",
                "armosphera_ready_for_review_receipts",
            ],
        ),
        "external_private_export_request_line": row_or_empty(
            external_private_export_request_line_result,
            [
                "models",
                "views",
                "actions",
                "readonly_access_rules",
                "rows",
                "armosphera_rows",
                "armosphera_tb_rows",
                "armosphera_gl_rows",
                "armosphera_pending_rows",
                "armosphera_expected_contract_rows",
                "armosphera_receipt_linked_rows",
                "armosphera_safe_rows",
                "unsafe_rows",
                "armosphera_can_pair_preflight_rows",
                "armosphera_can_import_rows",
            ],
        ),
        "external_private_export_handoff_line": row_or_empty(
            external_private_export_handoff_line_result,
            [
                "models",
                "views",
                "actions",
                "readonly_access_rules",
                "rows",
                "armosphera_rows",
                "armosphera_waiting_export_rows",
                "armosphera_pair_blocked_rows",
                "armosphera_linked_rows",
                "unsafe_rows",
                "receipt_next_action_summary",
                "pair_next_action_summary",
            ],
        ),
        "external_private_export_receipt_import_wizard": row_or_empty(
            external_private_export_receipt_import_wizard_result,
            [
                "models",
                "views",
                "actions",
                "safe_access_rules",
            ],
        ),
        "external_answer_import_wizard": row_or_empty(
            external_answer_import_wizard_result,
            [
                "models",
                "views",
                "actions",
                "safe_access_rules",
            ],
        ),
        "external_file_header_preflight_wizard": row_or_empty(
            external_file_header_preflight_wizard_result,
            [
                "models",
                "views",
                "actions",
                "safe_access_rules",
            ],
        ),
        "external_file_sample_preflight_wizard": row_or_empty(
            external_file_sample_preflight_wizard_result,
            [
                "models",
                "views",
                "actions",
                "safe_access_rules",
            ],
        ),
        "external_file_pair_preflight_wizard": row_or_empty(
            external_file_pair_preflight_wizard_result,
            [
                "models",
                "views",
                "actions",
                "safe_access_rules",
            ],
        ),
        "external_file_pair_import_wizard": row_or_empty(
            external_file_pair_import_wizard_result,
            [
                "models",
                "views",
                "actions",
                "safe_access_rules",
                "private_receipt_field",
                "private_receipt_view_fields",
                "batch_private_receipt_field",
                "batch_pair_group_field",
                "batch_trace_view_fields",
                "receipt_review_batch_field",
                "receipt_review_batch_view_fields",
                "batch_review_status_field",
                "batch_review_action_field",
                "batch_review_ready_fields",
                "batch_review_view_fields",
                "batch_review_search_filters",
            ],
        ),
        "external_source_intake_approval_wizard": row_or_empty(
            external_source_intake_approval_wizard_result,
            [
                "models",
                "views",
                "actions",
                "safe_access_rules",
            ],
        ),
        "external_source_intake_proof": row_or_empty(
            external_source_intake_proof_result,
            [
                "total",
                "passed",
                "latest_state",
                "latest_cleanup_confirmed",
                "latest_journal_posting_attempted",
                "latest_answer_templates_used",
                "latest_temporary_intakes_created",
                "latest_owner_approved_intakes",
                "latest_ready_for_profile_intakes",
                "latest_profile_created_intakes",
                "latest_missing_answer_intakes",
                "latest_temporary_profiles_created",
                "latest_profiles_with_column_maps",
                "latest_column_maps_created",
                "latest_trial_balance_column_maps_created",
                "latest_general_ledger_column_maps_created",
                "latest_unsafe_profiles",
                "latest_source_profile_count_delta",
                "latest_source_intake_count_delta",
                "latest_column_map_count_delta",
                "latest_account_map_count_delta",
                "latest_import_run_count_delta",
                "latest_import_batch_count_delta",
                "latest_import_line_count_delta",
                "latest_account_move_count_delta",
                "latest_account_move_line_count_delta",
            ],
        ),
        "external_pipeline_proof": row_or_empty(
            external_pipeline_proof_result,
            [
                "total",
                "passed",
                "latest_state",
                "latest_cleanup_confirmed",
                "latest_journal_posting_attempted",
                "latest_temporary_profiles_created",
                "latest_temporary_runs_created",
                "latest_temporary_batches_created",
                "latest_temporary_lines_created",
                "latest_temporary_mappings_created",
                "latest_profile_count_delta",
                "latest_run_count_delta",
                "latest_batch_count_delta",
                "latest_line_count_delta",
                "latest_mapping_count_delta",
                "latest_account_move_count_delta",
                "latest_account_move_line_count_delta",
                "latest_trial_balance_batches_confirmed",
                "latest_general_ledger_batches_confirmed",
                "latest_trial_balance_report_rows",
                "latest_general_ledger_report_rows",
                "latest_gl_document_groups",
                "latest_gl_unbalanced_document_groups",
                "latest_statement_summary_rows",
                "latest_reporting_ready_rows",
                "latest_balance_sheet_rows",
                "latest_balance_sheet_presentation_rows",
                "latest_profit_loss_rows",
                "latest_financial_analysis_metric_rows",
                "latest_financial_ratio_rows",
                "latest_financial_trend_rows",
                "latest_finance_dashboard_rows",
                "latest_finance_dashboard_ready_rows",
                "latest_external_source_only_confirmed",
                "latest_statement_consumer_confirmed",
                "latest_balance_sheet_presentation_confirmed",
                "latest_analysis_consumer_confirmed",
                "latest_ratio_consumer_confirmed",
                "latest_trend_consumer_confirmed",
                "latest_dashboard_consumer_confirmed",
                "latest_total_assets_amount",
                "latest_total_liabilities_amount",
                "latest_equity_before_current_result_amount",
                "latest_current_period_result_amount",
                "latest_equity_including_current_result_amount",
                "latest_balance_gap_after_current_result_amount",
                "latest_current_ratio_value",
                "latest_debt_to_equity_value",
                "latest_net_profit_margin_value",
                "latest_trend_rows_with_previous_value",
                "latest_trend_rows_with_delta",
                "latest_balance_sheet_balance_check_ok",
            ],
        ),
        "external_daily_checklist_proof": row_or_empty(
            external_daily_checklist_proof_result,
            [
                "total",
                "passed",
                "latest_state",
                "latest_cleanup_confirmed",
                "latest_journal_posting_attempted",
                "latest_temporary_profiles_created",
                "latest_temporary_intakes_created",
                "latest_checklist_rows",
                "latest_complete_source_answers_rows",
                "latest_owner_review_rows",
                "latest_import_first_dataset_rows",
                "latest_safe_to_import_rows",
                "latest_package_backed_rows",
                "latest_unsafe_rows",
                "latest_missing_answer_intakes",
                "latest_owner_review_intakes",
                "latest_ready_for_profile_intakes",
                "latest_profile_created_intakes",
                "latest_source_profile_count_delta",
                "latest_source_intake_count_delta",
                "latest_import_run_count_delta",
                "latest_import_batch_count_delta",
                "latest_import_line_count_delta",
                "latest_account_move_count_delta",
                "latest_account_move_line_count_delta",
            ],
        ),
        "external_source_record_blocker_proof": row_or_empty(
            external_source_record_blocker_proof_result,
            [
                "total",
                "passed",
                "latest_state",
                "latest_cleanup_confirmed",
                "latest_journal_posting_attempted",
                "latest_primary_source_profile_rows",
                "latest_checklist_rows",
                "latest_collect_first_source_answers_rows",
                "latest_complete_source_answers_rows",
                "latest_owner_review_rows",
                "latest_import_first_dataset_rows",
                "latest_import_due_rows",
                "latest_review_statement_summary_rows",
                "latest_ready_rows",
                "latest_operator_action_rows",
                "latest_not_operator_action_rows",
                "latest_answer_needed_rows",
                "latest_import_needed_rows",
                "latest_safe_to_import_rows",
                "latest_package_backed_rows",
                "latest_unsafe_rows",
                "latest_source_intake_rows",
                "latest_ready_source_intake_rows",
                "latest_profile_created_source_intake_rows",
                "latest_missing_answer_source_intake_rows",
                "latest_freshness_missing_rows",
                "latest_freshness_stale_rows",
                "latest_freshness_current_rows",
                "latest_reporting_ready_rows",
                "latest_source_profile_count_delta",
                "latest_source_intake_count_delta",
                "latest_import_run_count_delta",
                "latest_import_batch_count_delta",
                "latest_import_line_count_delta",
                "latest_account_move_count_delta",
                "latest_account_move_line_count_delta",
            ],
        ),
        "bank_statement_import": row_or_empty(
            bank_statement_result,
            [
                "profiles",
                "active_profiles",
                "camt_profiles",
                "mt940_profiles",
                "csv_profiles",
                "runs",
                "lines",
                "matches",
            ],
        ),
        "release_snapshot": row_or_empty(
            release_result,
            [
                "total",
                "line_rows",
                "latest_id",
                "latest_state",
                "latest_version",
                "latest_module_count",
                "latest_test_count_total",
                "latest_source_file_count",
                "latest_total_python_loc",
                "latest_version_aligned_count",
                "latest_version_mismatch_count",
                "latest_missing_filesystem_count",
                "latest_account_move_count_delta",
                "latest_account_account_count_delta",
                "latest_account_tax_count_delta",
            ],
        ),
        "operator_checklist": row_or_empty(
            operator_checklist_result,
            [
                "total",
                "open",
                "in_progress",
                "blocked",
                "done",
                "high_priority",
                "chart",
                "tax",
                "e_invoice",
                "external_finance",
                "ai",
                "oca",
                "target_l10n_am",
                "answer_request_items",
                "answer_request_with_gate",
                "answer_request_with_evidence",
                "answer_request_with_completion",
                "min_answer_key_count",
                "unsafe_answer_requests",
                "external_first_source_answer_request",
                "answer_request_actions",
            ],
        ),
        "operator_answer_intake": row_or_empty(
            operator_answer_intake_result,
            [
                "models",
                "views",
                "actions",
                "safe_access_rules",
                "previews",
                "ready_for_review",
                "missing_answers",
                "missing_evidence",
                "invalid_json",
                "unsafe_previews",
                "latest_payload_hash",
                "latest_validation_status",
                "latest_answer_key_count",
                "latest_answered_key_count",
                "latest_missing_key_count",
            ],
        ),
        "operator_answer_bundle": row_or_empty(
            operator_answer_bundle_result,
            [
                "models",
                "views",
                "actions",
                "safe_access_rules",
                "bundles",
                "lines",
                "unsafe_bundles",
                "latest_item_count",
                "latest_open_item_count",
                "latest_high_priority_count",
                "latest_answer_key_count_total",
                "latest_evidence_request_count",
                "latest_blocking_gate_count",
                "latest_payload_hash",
                "latest_template_payload_stored",
                "latest_filled_answer_body_stored",
            ],
        ),
        "operator_answer_bundle_intake": row_or_empty(
            operator_answer_bundle_intake_result,
            [
                "models",
                "views",
                "actions",
                "safe_access_rules",
                "previews",
                "ready_for_review",
                "operator_ready_for_review",
                "synthetic_ready_for_review",
                "legacy_unknown_ready_for_review",
                "unclassified_previews",
                "missing_items",
                "missing_answers",
                "missing_evidence",
                "invalid_json",
                "unsafe_previews",
                "latest_validation_status",
                "latest_source_kind",
                "latest_expected_item_count",
                "latest_matched_item_count",
                "latest_answer_key_count_total",
                "latest_answered_key_count_total",
                "latest_missing_key_count_total",
                "latest_evidence_present_count",
            ],
        ),
        "operator_dashboard": row_or_empty(
            operator_dashboard_result,
            [
                "models",
                "views",
                "actions",
                "read_only_access_rules",
                "rows",
                "item_count",
                "open_item_count",
                "high_priority_count",
                "current_answer_request_count",
                "answer_key_count_total",
                "evidence_request_count",
                "blocking_gate_count",
                "external_first_source_request_count",
                "bundle_count",
                "latest_bundle_item_count",
                "latest_bundle_answer_key_count_total",
                "bundle_intake_preview_count",
                "ready_bundle_preview_count",
                "operator_ready_bundle_preview_count",
                "synthetic_ready_bundle_preview_count",
                "owner_evidence_ready",
                "readiness_status",
                "unsafe_answer_request_count",
                "unsafe_intake_preview_count",
                "answer_body_stored",
                "accounting_mutation_allowed",
                "accounting_mutation_attempted",
                "external_service_call_attempted",
                "production_action_attempted",
            ],
        ),
        "operator_notification_rollup": row_or_empty(
            operator_notification_rollup_result,
            [
                "models",
                "views",
                "actions",
                "read_only_access_rules",
                "rows",
                "open_item_count",
                "high_priority_open_count",
                "overdue_item_count",
                "due_soon_item_count",
                "no_due_date_item_count",
                "current_answer_request_count",
                "external_first_source_request_count",
                "blocking_gate_count",
                "unsafe_answer_request_count",
                "notification_status",
                "sends_email",
                "creates_activity",
                "clears_owner_gate",
                "accounting_mutation_allowed",
                "external_service_call_allowed",
                "production_action_allowed",
            ],
        ),
        "operator_decision_board": row_or_empty(
            operator_decision_board_result,
            [
                "models",
                "views",
                "actions",
                "read_only_access_rules",
                "rows",
                "blocked_rows",
                "evidence_ready_rows",
                "answer_key_count_total",
                "blocked_gate_count_total",
                "related_item_count_total",
                "open_related_item_count_total",
                "first_source_evidence_rows",
                "first_source_evidence_summary",
                "chart_replacement_evidence_rows",
                "chart_replacement_evidence_summary",
                "rag_policy_evidence_rows",
                "rag_policy_evidence_summary",
                "tax_einvoice_evidence_rows",
                "tax_einvoice_evidence_summary",
                "hayhashvapah_mcp_evidence_rows",
                "hayhashvapah_mcp_evidence_summary",
                "expected_decision_key_count",
                "unsafe_decision_count",
                "decision_status_summary",
                "recommended_answer_evidence_models",
                "recommended_answer_evidence_views",
                "recommended_answer_evidence_actions",
                "recommended_answer_evidence_read_only_access_rules",
                "recommended_answer_evidence_rows",
                "recommended_answer_evidence_ready_rows",
                "recommended_answer_evidence_answer_key_count_total",
                "recommended_answer_evidence_answered_key_count_total",
                "recommended_answer_evidence_unsafe_rows",
                "recommended_answer_ready_rows",
                "production_evidence_ready_rows",
                "recommended_answer_ready_summary",
            ],
        ),
        "operator_evidence_handoff": row_or_empty(
            operator_evidence_handoff_result,
            [
                "models",
                "views",
                "actions",
                "read_only_access_rules",
                "rows",
                "answer_key_count_total",
                "private_reference_rows",
                "needs_bundle_rows",
                "needs_operator_bundle_rows",
                "single_preview_ready_rows",
                "operator_bundle_ready_rows",
                "latest_bundle_contains_item_rows",
                "operator_ready_bundle_preview_count",
                "synthetic_ready_bundle_preview_count",
                "unsafe_handoff_rows",
                "handoff_status_summary",
            ],
        ),
        "errors": {
            "modules": modules_result["stderr"],
            "tables": tables_result["stderr"],
            "ai_sources": ai_sources_result["stderr"],
            "ai_source_approval_packets": ai_source_approval_packets_result["stderr"],
            "ai_rag_ingestion_checklist": ai_rag_ingestion_checklist_result["stderr"],
            "ai_backends": ai_backends_result["stderr"],
            "ai_copilot_requests": ai_copilot_result["stderr"],
            "ai_copilot_guardrail_proof": ai_copilot_guardrail_proof_result["stderr"],
            "ai_provider_policies": ai_provider_policy_result["stderr"],
            "ai_rag_pipeline_proof": ai_rag_pipeline_proof_result["stderr"],
            "chart_sources": chart_result["stderr"],
            "chart_load_proof": chart_load_proof_result["stderr"],
            "chart_approval_packets": chart_approval_packet_result["stderr"],
            "chart_replacement_checklist": chart_replacement_checklist_result["stderr"],
            "tax_report_mappings": tax_report_mappings_result["stderr"],
            "tax_return_module": tax_return_module_result["stderr"],
            "einvoice_module": einvoice_module_result["stderr"],
            "external_finance": external_result["stderr"],
            "external_first_source_recommended_intake": external_first_source_recommended_intake_result["stderr"],
            "external_source_questions": external_questions_result["stderr"],
        "external_answer_templates": external_answer_templates_result["stderr"],
        "external_onboarding_packages": external_onboarding_packages_result["stderr"],
            "external_canonical_export_request": external_canonical_export_request_result["stderr"],
            "external_private_export_receipt": external_private_export_receipt_result["stderr"],
            "external_private_export_request_line": external_private_export_request_line_result["stderr"],
            "external_private_export_handoff_line": external_private_export_handoff_line_result["stderr"],
            "external_private_export_receipt_import_wizard": external_private_export_receipt_import_wizard_result["stderr"],
        "external_answer_import_wizard": external_answer_import_wizard_result["stderr"],
        "external_file_header_preflight_wizard": external_file_header_preflight_wizard_result["stderr"],
        "external_file_sample_preflight_wizard": external_file_sample_preflight_wizard_result["stderr"],
        "external_file_pair_preflight_wizard": external_file_pair_preflight_wizard_result["stderr"],
        "external_file_pair_import_wizard": external_file_pair_import_wizard_result["stderr"],
        "external_source_intake_approval_wizard": external_source_intake_approval_wizard_result["stderr"],
        "external_source_intake_proof": external_source_intake_proof_result["stderr"],
        "external_pipeline_proof": external_pipeline_proof_result["stderr"],
        "external_daily_checklist_proof": external_daily_checklist_proof_result["stderr"],
        "external_source_record_blocker_proof": external_source_record_blocker_proof_result["stderr"],
            "bank_statement_import": bank_statement_result["stderr"],
            "release_snapshot": release_result["stderr"],
            "operator_checklist": operator_checklist_result["stderr"],
            "operator_answer_intake": operator_answer_intake_result["stderr"],
            "operator_answer_bundle": operator_answer_bundle_result["stderr"],
            "operator_answer_bundle_intake": operator_answer_bundle_intake_result["stderr"],
            "operator_dashboard": operator_dashboard_result["stderr"],
            "operator_notification_rollup": operator_notification_rollup_result["stderr"],
            "operator_decision_board": operator_decision_board_result["stderr"],
            "operator_evidence_handoff": operator_evidence_handoff_result["stderr"],
        },
    }


def row_or_empty(result: dict, fieldnames: list[str]) -> dict:
    rows = parse_tsv(result, fieldnames)
    if not rows:
        return {name: "0" for name in fieldnames} | {"query_ok": result["ok"]}
    row = rows[0]
    row["query_ok"] = result["ok"]
    return row


def evaluate(report: dict) -> dict:
    runtime = report["runtime"]
    module_states = {row["name"]: row["state"] for row in runtime["module_rows"]}
    custom_manifests = report["filesystem"]["custom_modules"]

    checks = []

    def add(name: str, status: str, detail: str):
        checks.append({"name": name, "status": status, "detail": detail})

    add(
        "upstream_odoo_19_sync",
        "pass" if report["git"]["synchronized_with_remote_19"] else "fail",
        f"local={report['git']['local_head'] or 'unknown'} remote={report['git']['remote_19_head'] or 'unknown'}",
    )
    add(
        "upstream_addons_inventory",
        "pass" if report["filesystem"]["upstream_addon_count"] > 0 and report["filesystem"]["upstream_l10n_addon_count"] > 0 else "fail",
        f"{report['filesystem']['upstream_addon_count']} add-ons; {report['filesystem']['upstream_l10n_addon_count']} l10n_* add-ons",
    )
    module_catalog = report["filesystem"]["module_catalog"]
    module_catalog_ok = (
        module_catalog.get("exists")
        and module_catalog.get("query_ok")
        and module_catalog.get("git_local_head") == report["git"]["local_head"]
        and module_catalog.get("git_remote_19_head") == report["git"]["remote_19_head"]
        and module_catalog.get("synchronized_with_remote_19")
        and module_catalog.get("upstream_worktree_clean")
        and int(module_catalog.get("upstream_module_count", 0)) > 0
        and int(module_catalog.get("upstream_localization_count", 0)) > 0
        and int(module_catalog.get("upstream_accounting_localization_count", 0)) > 0
        and int(module_catalog.get("custom_module_count", 0)) == len(CUSTOM_MODULES)
        and int(module_catalog.get("custom_expected_module_count", 0)) == len(CUSTOM_MODULES)
        and not module_catalog.get("missing_expected_modules")
        and not module_catalog.get("missing_dependencies")
        and module_catalog.get("all_dependencies_resolved")
        and module_catalog.get("all_gates_pass")
    )
    add(
        "odoo_module_catalog_gate",
        "pass" if module_catalog_ok else "fail",
        (
            f"modules={module_catalog.get('upstream_module_count', 0)}, "
            f"l10n={module_catalog.get('upstream_localization_count', 0)}, "
            f"accounting_l10n={module_catalog.get('upstream_accounting_localization_count', 0)}, "
            f"custom={module_catalog.get('custom_module_count', 0)}/{len(CUSTOM_MODULES)}, "
            f"catalog_head={module_catalog.get('git_local_head') or 'missing'}, "
            f"checker_head={report['git']['local_head'] or 'missing'}, "
            f"deps_resolved={module_catalog.get('all_dependencies_resolved')}, "
            f"gates_pass={module_catalog.get('all_gates_pass')}"
        ),
    )
    missing_manifests = [name for name, manifest in custom_manifests.items() if not manifest.get("exists")]
    add(
        "custom_module_manifests",
        "pass" if not missing_manifests else "fail",
        "all expected custom manifests exist" if not missing_manifests else f"missing {', '.join(missing_manifests)}",
    )
    not_installed = [name for name in ("account", *CUSTOM_MODULES) if module_states.get(name) != "installed"]
    add(
        "live_module_install_state",
        "pass" if not not_installed else "fail",
        "account and Armenia modules installed" if not not_installed else f"not installed: {', '.join(not_installed)}",
    )
    module_versions = {row["name"]: row["latest_version"] for row in runtime["module_rows"]}
    version_mismatches = []
    for module_name in CUSTOM_MODULES:
        manifest_version = custom_manifests.get(module_name, {}).get("version", "")
        expected_version = expected_live_module_version(manifest_version)
        live_version = module_versions.get(module_name, "")
        if expected_version and live_version != expected_version:
            version_mismatches.append(
                f"{module_name} manifest={manifest_version} live={live_version or 'missing'} expected={expected_version}"
            )
    add(
        "custom_module_version_alignment",
        "pass" if not version_mismatches else "fail",
        "live versions match custom manifests" if not version_mismatches else "; ".join(version_mismatches),
    )
    add(
        "custom_tables_and_views",
        "pass" if runtime["table_query_ok"] and not runtime["missing_custom_tables"] else "fail",
        "all expected custom tables/views exist" if not runtime["missing_custom_tables"] else "missing " + ", ".join(runtime["missing_custom_tables"]),
    )
    chart = runtime["chart_sources"]
    chart_template = report["filesystem"]["chart_template_files"]
    chart_account_count = int(chart_template.get("accounts", 0))
    chart_group_count = int(chart_template.get("groups", 0))
    chart_tax_count = int(chart_template.get("taxes", 0))
    chart_fiscal_position_count = int(chart_template.get("fiscal_positions", 0))
    add(
        "chart_development_template_files",
        "pass" if chart_account_count >= 80 and chart_group_count > 0 and chart_tax_count > 0 and chart_fiscal_position_count > 0 else "blocked",
        (
            f"draft file accounts={chart_account_count}, groups={chart_group_count}, "
            f"tax groups={chart_template.get('tax_groups', 0)}, taxes={chart_tax_count}, "
            f"fiscal positions={chart_fiscal_position_count}"
        ),
    )
    chart_integrity = report["filesystem"]["chart_template_files"]
    duplicate_code_groups = int(chart_integrity.get("duplicate_code_groups", 0))
    non_digit_codes = int(chart_integrity.get("non_digit_codes", 0))
    non_4_digit_codes = int(chart_integrity.get("non_4_digit_codes", 0))
    required_accounts_present = int(chart_integrity.get("required_accounts_present", 0))
    required_taxes_present = int(chart_integrity.get("required_taxes_present", 0))
    required_families_present = int(chart_integrity.get("required_families_present", 0))
    group_overlap_pairs = int(chart_integrity.get("group_overlap_pairs", 0))
    tax_country_mismatches = int(chart_integrity.get("tax_country_mismatches", 0))
    chart_integrity_ok = (
        duplicate_code_groups == 0
        and non_digit_codes == 0
        and non_4_digit_codes == 0
        and required_accounts_present == 10
        and required_taxes_present == 2
        and required_families_present == 6
        and group_overlap_pairs == 0
        and tax_country_mismatches == 0
        and int(chart_integrity.get("fiscal_positions", 0)) >= 2
        and not chart_integrity.get("errors")
    )
    add(
        "chart_development_integrity",
        "pass" if chart_integrity_ok else "fail",
        (
            f"duplicate_codes={duplicate_code_groups}, non_digit={non_digit_codes}, non_4_digit={non_4_digit_codes}, "
            f"required_accounts={required_accounts_present}/10, required_taxes={required_taxes_present}/2, "
            f"required_families={required_families_present}/6, group_overlaps={group_overlap_pairs}, "
            f"tax_country_mismatches={tax_country_mismatches}, fiscal_positions={chart_integrity.get('fiscal_positions', 0)}"
        ),
    )
    add(
        "chart_accountant_approval_gate",
        "blocked" if int(chart.get("accountant_approved_validated", 0)) == 0 else "pass",
        f"{chart.get('accountant_approved_validated', 0)} accountant-approved validated chart source(s)",
    )
    chart_load_proof = runtime["chart_load_proof"]
    latest_rollback_confirmed = chart_load_proof.get("latest_rollback_confirmed") == "true"
    latest_missing_required = int(chart_load_proof.get("latest_missing_required_code_count", 0))
    latest_account_count = int(chart_load_proof.get("latest_account_count", 0))
    latest_tax_count = int(chart_load_proof.get("latest_tax_count", 0))
    chart_load_proof_ok = (
        int(chart_load_proof.get("total", 0)) > 0
        and chart_load_proof.get("latest_state") == "passed"
        and chart_load_proof.get("latest_chart_template_code") == "am"
        and latest_account_count >= 90
        and latest_tax_count >= 4
        and latest_missing_required == 0
        and latest_rollback_confirmed
        and chart_load_proof.get("latest_pos_receivable_code") == "1310"
    )
    add(
        "chart_load_proof_gate",
        "pass" if chart_load_proof_ok else "blocked",
        (
            f"proofs={chart_load_proof.get('total', 0)}, latest={chart_load_proof.get('latest_state') or 'none'}, "
            f"chart={chart_load_proof.get('latest_chart_template_code') or 'none'}, accounts={latest_account_count}, "
            f"taxes={latest_tax_count}, missing_required={latest_missing_required}, "
            f"rollback_confirmed={chart_load_proof.get('latest_rollback_confirmed')}, "
            f"pos_receivable={chart_load_proof.get('latest_pos_receivable_code') or 'none'}"
        ),
    )
    chart_approval_packets = runtime["chart_approval_packets"]
    chart_packet_accounts = int(chart_approval_packets.get("latest_account_template_rows", 0))
    chart_packet_taxes = int(chart_approval_packets.get("latest_tax_template_rows", 0))
    chart_packet_missing_required = int(chart_approval_packets.get("latest_missing_required_code_count", 0))
    chart_packet_non_digit = int(chart_approval_packets.get("latest_non_digit_code_count", 0))
    chart_packet_non_4_digit = int(chart_approval_packets.get("latest_non_4_digit_code_count", 0))
    chart_packet_duplicate = int(chart_approval_packets.get("latest_duplicate_code_count", 0))
    chart_packet_account_delta = int(chart_approval_packets.get("latest_account_account_count_delta", 0))
    chart_packet_tax_delta = int(chart_approval_packets.get("latest_account_tax_count_delta", 0))
    chart_packet_journal_posting = chart_approval_packets.get("latest_journal_posting_attempted") == "true"
    chart_approval_packet_ok = (
        chart_approval_packets.get("query_ok")
        and int(chart_approval_packets.get("total", 0)) >= 1
        and chart_approval_packets.get("latest_state") in {"blocked", "ready_for_source_apply", "applied_to_source"}
        and chart_packet_accounts >= 90
        and chart_packet_taxes >= 4
        and chart_packet_missing_required == 0
        and chart_packet_non_digit == 0
        and chart_packet_non_4_digit == 0
        and chart_packet_duplicate == 0
        and chart_packet_account_delta == 0
        and chart_packet_tax_delta == 0
        and not chart_packet_journal_posting
    )
    add(
        "chart_accountant_approval_packet_gate",
        "pass" if chart_approval_packet_ok else "blocked",
        (
            f"packets={chart_approval_packets.get('total', 0)}, "
            f"blocked={chart_approval_packets.get('blocked', 0)}, "
            f"ready={chart_approval_packets.get('ready_for_source_apply', 0)}, "
            f"applied={chart_approval_packets.get('applied_to_source', 0)}, "
            f"accountant_approved={chart_approval_packets.get('accountant_approved', 0)}, "
            f"cpa_approved={chart_approval_packets.get('cpa_approved', 0)}, "
            f"tax_mapping_approved={chart_approval_packets.get('tax_mapping_approved', 0)}, "
            f"accounts={chart_packet_accounts}, taxes={chart_packet_taxes}, "
            f"missing_required={chart_packet_missing_required}, non_digit={chart_packet_non_digit}, "
            f"non_4_digit={chart_packet_non_4_digit}, duplicate={chart_packet_duplicate}, "
            f"account_delta={chart_packet_account_delta}, tax_delta={chart_packet_tax_delta}, "
            f"journal_posting={chart_approval_packets.get('latest_journal_posting_attempted')}"
        ),
    )
    chart_replacement = runtime["chart_replacement_checklist"]
    chart_replacement_account_count = int(chart_replacement.get("latest_account_count", 0))
    chart_replacement_tax_count = int(chart_replacement.get("latest_tax_count", 0))
    chart_replacement_missing_required = int(chart_replacement.get("latest_missing_required_code_count", 0))
    chart_replacement_account_delta = int(chart_replacement.get("latest_account_account_count_delta", 0))
    chart_replacement_tax_delta = int(chart_replacement.get("latest_account_tax_count_delta", 0))
    chart_replacement_journal_posting = chart_replacement.get("latest_journal_posting_attempted") == "true"
    chart_replacement_ok = (
        chart_replacement.get("query_ok")
        and int(chart_replacement.get("total", 0)) >= 1
        and int(chart_replacement.get("development_replacement_proven", 0)) >= 1
        and chart_replacement.get("latest_proof_state") == "passed"
        and chart_replacement_account_count >= 90
        and chart_replacement_tax_count >= 4
        and chart_replacement_missing_required == 0
        and chart_replacement.get("latest_pos_receivable_code") == "1310"
        and chart_replacement.get("latest_rollback_confirmed") == "true"
        and chart_replacement_account_delta == 0
        and chart_replacement_tax_delta == 0
        and not chart_replacement_journal_posting
    )
    add(
        "chart_replacement_checklist_gate",
        "pass" if chart_replacement_ok else "blocked",
        (
            f"rows={chart_replacement.get('total', 0)}, "
            f"development_proven={chart_replacement.get('development_replacement_proven', 0)}, "
            f"production_ready={chart_replacement.get('production_replacement_ready', 0)}, "
            f"proof={chart_replacement.get('latest_proof_state') or 'none'}, "
            f"packet={chart_replacement.get('latest_packet_state') or 'none'}, "
            f"accounts={chart_replacement_account_count}, taxes={chart_replacement_tax_count}, "
            f"template_accounts={chart_replacement.get('latest_account_template_rows', 0)}, "
            f"template_taxes={chart_replacement.get('latest_tax_template_rows', 0)}, "
            f"missing_required={chart_replacement_missing_required}, "
            f"pos_receivable={chart_replacement.get('latest_pos_receivable_code') or 'none'}, "
            f"rollback={chart_replacement.get('latest_rollback_confirmed')}, "
            f"account_delta={chart_replacement_account_delta}, tax_delta={chart_replacement_tax_delta}, "
            f"journal_posting={chart_replacement.get('latest_journal_posting_attempted')}, "
            f"next={chart_replacement.get('latest_next_action') or 'none'}"
        ),
    )
    tax_mappings = runtime["tax_report_mappings"]
    tax_mapping_total = int(tax_mappings.get("total", 0))
    tax_mapping_active = int(tax_mappings.get("active", 0))
    tax_mapping_vat = int(tax_mappings.get("vat", 0))
    tax_mapping_profit = int(tax_mappings.get("profit_tax", 0))
    tax_mapping_employee = int(tax_mappings.get("employee_income_tax", 0))
    tax_mapping_metadata_only = int(tax_mappings.get("metadata_only", 0))
    tax_mapping_with_tax_template_ids = int(tax_mappings.get("with_tax_template_ids", 0))
    tax_mapping_with_account_codes = int(tax_mappings.get("with_account_codes", 0))
    tax_mapping_catalog_ok = (
        tax_mappings.get("query_ok")
        and tax_mapping_total >= 11
        and tax_mapping_active >= 11
        and tax_mapping_vat >= 6
        and tax_mapping_profit >= 4
        and tax_mapping_employee >= 1
        and tax_mapping_metadata_only >= 11
        and tax_mapping_with_tax_template_ids >= 6
        and tax_mapping_with_account_codes >= 10
    )
    add(
        "tax_report_mapping_catalog",
        "pass" if tax_mapping_catalog_ok else "fail",
        (
            f"mappings={tax_mappings.get('total', 0)}, active={tax_mappings.get('active', 0)}, "
            f"vat={tax_mappings.get('vat', 0)}, profit_tax={tax_mappings.get('profit_tax', 0)}, "
            f"employee_income_tax={tax_mappings.get('employee_income_tax', 0)}, "
            f"metadata_only={tax_mappings.get('metadata_only', 0)}, "
            f"tax_template_id_rows={tax_mappings.get('with_tax_template_ids', 0)}, "
            f"account_code_rows={tax_mappings.get('with_account_codes', 0)}"
        ),
    )
    add(
        "tax_report_cpa_approval_gate",
        (
            "pass"
            if int(tax_mappings.get("required_for_certification", 0)) > 0
            and int(tax_mappings.get("approved", 0)) == int(tax_mappings.get("required_for_certification", 0))
            and int(tax_mappings.get("account_report_implemented", 0)) > 0
            else "blocked"
        ),
        (
            f"required={tax_mappings.get('required_for_certification', 0)}, approved={tax_mappings.get('approved', 0)}, "
            f"needs_review={tax_mappings.get('needs_cpa_review', 0)}, "
            f"account_report_implemented={tax_mappings.get('account_report_implemented', 0)}, "
            f"blocks_production={tax_mappings.get('blocks_production', 0)}"
        ),
    )
    tax_return_module = runtime["tax_return_module"]
    tax_return_audit_only_ok = (
        tax_return_module.get("query_ok")
        and int(tax_return_module.get("return_models", 0)) >= 1
        and int(tax_return_module.get("return_line_models", 0)) >= 1
        and int(tax_return_module.get("safety_fields", 0)) >= 3
        and int(tax_return_module.get("filed_state_options", 0)) == 0
        and int(tax_return_module.get("unblocked_return_rows", 0)) == 0
        and int(tax_return_module.get("filing_attempted_rows", 0)) == 0
        and int(tax_return_module.get("report_actions", 0)) >= 3
        and int(tax_return_module.get("report_templates", 0)) >= 3
        and int(tax_return_module.get("wizard_actions", 0)) >= 3
        and int(tax_return_module.get("wizard_views", 0)) >= 3
    )
    add(
        "tax_return_audit_only_gate",
        "pass" if tax_return_audit_only_ok else "fail",
        (
            f"return_models={tax_return_module.get('return_models', 0)}, "
            f"line_models={tax_return_module.get('return_line_models', 0)}, "
            f"safety_fields={tax_return_module.get('safety_fields', 0)}, "
            f"filed_state_options={tax_return_module.get('filed_state_options', 0)}, "
            f"returns={tax_return_module.get('return_rows', 0)}, "
            f"reviewed={tax_return_module.get('reviewed_rows', 0)}, "
            f"unblocked={tax_return_module.get('unblocked_return_rows', 0)}, "
            f"filing_attempted={tax_return_module.get('filing_attempted_rows', 0)}, "
            f"report_actions={tax_return_module.get('report_actions', 0)}, "
            f"report_templates={tax_return_module.get('report_templates', 0)}, "
            f"wizard_actions={tax_return_module.get('wizard_actions', 0)}, "
            f"wizard_views={tax_return_module.get('wizard_views', 0)}"
        ),
    )
    einvoice_module = runtime["einvoice_module"]
    einvoice_local_generator_ok = (
        einvoice_module.get("query_ok")
        and int(einvoice_module.get("document_models", 0)) >= 1
        and int(einvoice_module.get("document_line_models", 0)) >= 1
        and int(einvoice_module.get("ubl_generator_models", 0)) >= 1
        and int(einvoice_module.get("safety_fields", 0)) >= 6
        and int(einvoice_module.get("unblocked_document_rows", 0)) == 0
        and int(einvoice_module.get("src_submission_attempted_rows", 0)) == 0
        and int(einvoice_module.get("pki_signing_attempted_rows", 0)) == 0
        and int(einvoice_module.get("provider_upload_attempted_rows", 0)) == 0
        and int(einvoice_module.get("wizard_actions", 0)) >= 1
        and int(einvoice_module.get("wizard_views", 0)) >= 1
        and int(einvoice_module.get("safe_document_access_rules", 0)) >= 1
    )
    add(
        "einvoice_local_generator_gate",
        "pass" if einvoice_local_generator_ok else "fail",
        (
            f"documents={einvoice_module.get('document_rows', 0)}, "
            f"operator_upload_rows={einvoice_module.get('operator_upload_rows', 0)}, "
            f"document_models={einvoice_module.get('document_models', 0)}, "
            f"line_models={einvoice_module.get('document_line_models', 0)}, "
            f"ubl_models={einvoice_module.get('ubl_generator_models', 0)}, "
            f"safety_fields={einvoice_module.get('safety_fields', 0)}, "
            f"unblocked={einvoice_module.get('unblocked_document_rows', 0)}, "
            f"src_attempted={einvoice_module.get('src_submission_attempted_rows', 0)}, "
            f"pki_attempted={einvoice_module.get('pki_signing_attempted_rows', 0)}, "
            f"provider_upload_attempted={einvoice_module.get('provider_upload_attempted_rows', 0)}, "
            f"wizard_actions={einvoice_module.get('wizard_actions', 0)}, "
            f"wizard_views={einvoice_module.get('wizard_views', 0)}, "
            f"safe_access_rules={einvoice_module.get('safe_document_access_rules', 0)}"
        ),
    )
    einvoice_hayhashvapah_mcp_ok = (
        einvoice_module.get("query_ok")
        and int(einvoice_module.get("mcp_profile_models", 0)) >= 1
        and int(einvoice_module.get("mcp_tool_contract_models", 0)) >= 1
        and int(einvoice_module.get("mcp_request_models", 0)) >= 1
        and int(einvoice_module.get("mcp_answer_preview_models", 0)) >= 1
        and int(einvoice_module.get("mcp_answer_preview_wizard_models", 0)) >= 1
        and int(einvoice_module.get("mcp_api_adapter_candidate_models", 0)) >= 1
        and int(einvoice_module.get("mcp_api_endpoint_contract_models", 0)) >= 1
        and int(einvoice_module.get("mcp_api_dry_run_review_models", 0)) >= 1
        and int(einvoice_module.get("mcp_api_adapter_contract_review_models", 0)) >= 1
        and int(einvoice_module.get("mcp_request_safety_fields", 0)) >= 6
        and int(einvoice_module.get("mcp_answer_preview_safety_fields", 0)) >= 18
        and int(einvoice_module.get("mcp_profile_github_discovery_fields", 0)) >= 9
        and int(einvoice_module.get("mcp_api_adapter_discovery_fields", 0)) >= 9
        and int(einvoice_module.get("mcp_api_endpoint_safety_fields", 0)) >= 13
        and int(einvoice_module.get("mcp_api_dry_run_review_safety_fields", 0)) >= 18
        and int(einvoice_module.get("mcp_api_adapter_contract_review_safety_fields", 0)) >= 18
        and int(einvoice_module.get("mcp_profile_rows", 0)) >= 1
        and int(einvoice_module.get("active_mcp_profile_rows", 0)) >= 1
        and int(einvoice_module.get("disabled_or_dry_run_mcp_profile_rows", 0)) >= 1
        and int(einvoice_module.get("unsafe_mcp_profile_rows", 0)) == 0
        and int(einvoice_module.get("fiscal_source_repo_mcp_profile_rows", 0)) >= 1
        and int(einvoice_module.get("exact_repo_mcp_profile_rows", 0)) == 0
        and int(einvoice_module.get("mcp_profile_github_discovery_rows", 0)) >= 1
        and int(einvoice_module.get("mcp_api_adapter_candidate_rows", 0)) >= 1
        and int(einvoice_module.get("safe_mcp_api_adapter_candidate_rows", 0)) >= 1
        and int(einvoice_module.get("unsafe_mcp_api_adapter_candidate_rows", 0)) == 0
        and int(einvoice_module.get("mcp_api_endpoint_contract_rows", 0)) == 14
        and int(einvoice_module.get("safe_mcp_api_endpoint_contract_rows", 0)) == 14
        and int(einvoice_module.get("unsafe_mcp_api_endpoint_contract_rows", 0)) == 0
        and int(einvoice_module.get("dry_run_mcp_api_endpoint_contract_rows", 0)) == 8
        and int(einvoice_module.get("blocked_mcp_api_endpoint_contract_rows", 0)) == 4
        and int(einvoice_module.get("expected_route_mcp_api_endpoint_contract_rows", 0)) == 14
        and int(einvoice_module.get("stored_body_mcp_api_dry_run_review_rows", 0)) == 0
        and int(einvoice_module.get("unsafe_mcp_api_dry_run_review_rows", 0)) == 0
        and int(einvoice_module.get("stored_body_mcp_api_adapter_contract_review_rows", 0)) == 0
        and int(einvoice_module.get("unsafe_mcp_api_adapter_contract_review_rows", 0)) == 0
        and int(einvoice_module.get("mcp_tool_contract_rows", 0)) == 6
        and int(einvoice_module.get("active_mcp_tool_contract_rows", 0)) == 6
        and int(einvoice_module.get("disabled_mcp_tool_contract_rows", 0)) == 6
        and int(einvoice_module.get("schema_backed_mcp_tool_contract_rows", 0)) == 6
        and int(einvoice_module.get("unsafe_mcp_tool_contract_rows", 0)) == 0
        and int(einvoice_module.get("stored_body_mcp_answer_preview_rows", 0)) == 0
        and int(einvoice_module.get("unsafe_mcp_answer_preview_rows", 0)) == 0
        and int(einvoice_module.get("unblocked_mcp_request_rows", 0)) == 0
        and int(einvoice_module.get("attempted_or_secret_mcp_request_rows", 0)) == 0
        and int(einvoice_module.get("mcp_actions", 0)) >= 7
        and int(einvoice_module.get("mcp_views", 0)) >= 18
        and int(einvoice_module.get("safe_mcp_access_rules", 0)) >= 6
        and int(einvoice_module.get("safe_mcp_answer_preview_access_rules", 0)) >= 2
        and int(einvoice_module.get("readonly_mcp_api_endpoint_access_rules", 0)) >= 1
    )
    add(
        "einvoice_hayhashvapah_mcp_contract_gate",
        "pass" if einvoice_hayhashvapah_mcp_ok else "fail",
        (
            f"profile_models={einvoice_module.get('mcp_profile_models', 0)}, "
            f"tool_contract_models={einvoice_module.get('mcp_tool_contract_models', 0)}, "
            f"request_models={einvoice_module.get('mcp_request_models', 0)}, "
            f"answer_preview_models={einvoice_module.get('mcp_answer_preview_models', 0)}, "
            f"answer_preview_wizard_models={einvoice_module.get('mcp_answer_preview_wizard_models', 0)}, "
            f"api_adapter_models={einvoice_module.get('mcp_api_adapter_candidate_models', 0)}, "
            f"api_endpoint_models={einvoice_module.get('mcp_api_endpoint_contract_models', 0)}, "
            f"api_dry_run_models={einvoice_module.get('mcp_api_dry_run_review_models', 0)}, "
            f"api_contract_review_models={einvoice_module.get('mcp_api_adapter_contract_review_models', 0)}, "
            f"request_safety_fields={einvoice_module.get('mcp_request_safety_fields', 0)}, "
            f"answer_preview_safety_fields={einvoice_module.get('mcp_answer_preview_safety_fields', 0)}, "
            f"profile_github_fields={einvoice_module.get('mcp_profile_github_discovery_fields', 0)}, "
            f"api_adapter_discovery_fields={einvoice_module.get('mcp_api_adapter_discovery_fields', 0)}, "
            f"api_endpoint_safety_fields={einvoice_module.get('mcp_api_endpoint_safety_fields', 0)}, "
            f"api_dry_run_safety_fields={einvoice_module.get('mcp_api_dry_run_review_safety_fields', 0)}, "
            f"api_contract_review_safety_fields={einvoice_module.get('mcp_api_adapter_contract_review_safety_fields', 0)}, "
            f"profiles={einvoice_module.get('mcp_profile_rows', 0)}, "
            f"active_profiles={einvoice_module.get('active_mcp_profile_rows', 0)}, "
            f"disabled_or_dry_run_profiles={einvoice_module.get('disabled_or_dry_run_mcp_profile_rows', 0)}, "
            f"unsafe_profiles={einvoice_module.get('unsafe_mcp_profile_rows', 0)}, "
            f"fiscal_source_repo_profiles={einvoice_module.get('fiscal_source_repo_mcp_profile_rows', 0)}, "
            f"exact_repo_profiles={einvoice_module.get('exact_repo_mcp_profile_rows', 0)}, "
            f"profile_github_rows={einvoice_module.get('mcp_profile_github_discovery_rows', 0)}, "
            f"api_adapter_rows={einvoice_module.get('mcp_api_adapter_candidate_rows', 0)}, "
            f"safe_api_adapter_rows={einvoice_module.get('safe_mcp_api_adapter_candidate_rows', 0)}, "
            f"unsafe_api_adapter_rows={einvoice_module.get('unsafe_mcp_api_adapter_candidate_rows', 0)}, "
            f"api_endpoint_rows={einvoice_module.get('mcp_api_endpoint_contract_rows', 0)}, "
            f"safe_api_endpoint_rows={einvoice_module.get('safe_mcp_api_endpoint_contract_rows', 0)}, "
            f"unsafe_api_endpoint_rows={einvoice_module.get('unsafe_mcp_api_endpoint_contract_rows', 0)}, "
            f"dry_run_api_endpoint_rows={einvoice_module.get('dry_run_mcp_api_endpoint_contract_rows', 0)}, "
            f"blocked_api_endpoint_rows={einvoice_module.get('blocked_mcp_api_endpoint_contract_rows', 0)}, "
            f"expected_api_endpoint_routes={einvoice_module.get('expected_route_mcp_api_endpoint_contract_rows', 0)}, "
            f"api_dry_run_reviews={einvoice_module.get('mcp_api_dry_run_review_rows', 0)}, "
            f"ready_api_dry_run_reviews={einvoice_module.get('ready_mcp_api_dry_run_review_rows', 0)}, "
            f"blocked_api_dry_run_reviews={einvoice_module.get('blocked_mcp_api_dry_run_review_rows', 0)}, "
            f"safe_endpoint_api_dry_run_reviews={einvoice_module.get('safe_endpoint_mcp_api_dry_run_review_rows', 0)}, "
            f"stored_body_api_dry_run_reviews={einvoice_module.get('stored_body_mcp_api_dry_run_review_rows', 0)}, "
            f"unsafe_api_dry_run_reviews={einvoice_module.get('unsafe_mcp_api_dry_run_review_rows', 0)}, "
            f"api_contract_reviews={einvoice_module.get('mcp_api_adapter_contract_review_rows', 0)}, "
            f"ready_api_contract_reviews={einvoice_module.get('ready_mcp_api_adapter_contract_review_rows', 0)}, "
            f"blocked_api_contract_reviews={einvoice_module.get('blocked_mcp_api_adapter_contract_review_rows', 0)}, "
            f"suite_evidence_api_contract_reviews={einvoice_module.get('suite_evidence_mcp_api_adapter_contract_review_rows', 0)}, "
            f"stored_body_api_contract_reviews={einvoice_module.get('stored_body_mcp_api_adapter_contract_review_rows', 0)}, "
            f"unsafe_api_contract_reviews={einvoice_module.get('unsafe_mcp_api_adapter_contract_review_rows', 0)}, "
            f"tool_contracts={einvoice_module.get('mcp_tool_contract_rows', 0)}, "
            f"active_tool_contracts={einvoice_module.get('active_mcp_tool_contract_rows', 0)}, "
            f"disabled_tool_contracts={einvoice_module.get('disabled_mcp_tool_contract_rows', 0)}, "
            f"production_only_tool_contracts={einvoice_module.get('production_only_mcp_tool_contract_rows', 0)}, "
            f"taxservice_domain_tool_contracts={einvoice_module.get('taxservice_domain_mcp_tool_contract_rows', 0)}, "
            f"schema_backed_tool_contracts={einvoice_module.get('schema_backed_mcp_tool_contract_rows', 0)}, "
            f"unsafe_tool_contracts={einvoice_module.get('unsafe_mcp_tool_contract_rows', 0)}, "
            f"answer_previews={einvoice_module.get('mcp_answer_preview_rows', 0)}, "
            f"contract_ready_previews={einvoice_module.get('contract_ready_mcp_answer_preview_rows', 0)}, "
            f"dry_run_ready_previews={einvoice_module.get('dry_run_ready_mcp_answer_preview_rows', 0)}, "
            f"sandbox_ready_previews={einvoice_module.get('sandbox_ready_mcp_answer_preview_rows', 0)}, "
            f"live_ready_previews={einvoice_module.get('live_ready_mcp_answer_preview_rows', 0)}, "
            f"rejected_previews={einvoice_module.get('rejected_mcp_answer_preview_rows', 0)}, "
            f"stored_body_previews={einvoice_module.get('stored_body_mcp_answer_preview_rows', 0)}, "
            f"unsafe_previews={einvoice_module.get('unsafe_mcp_answer_preview_rows', 0)}, "
            f"requests={einvoice_module.get('mcp_request_rows', 0)}, "
            f"prepared_requests={einvoice_module.get('prepared_mcp_request_rows', 0)}, "
            f"payload_rows={einvoice_module.get('mcp_request_payload_rows', 0)}, "
            f"unblocked_requests={einvoice_module.get('unblocked_mcp_request_rows', 0)}, "
            f"attempted_or_secret_requests={einvoice_module.get('attempted_or_secret_mcp_request_rows', 0)}, "
            f"actions={einvoice_module.get('mcp_actions', 0)}, "
            f"views={einvoice_module.get('mcp_views', 0)}, "
            f"safe_access_rules={einvoice_module.get('safe_mcp_access_rules', 0)}, "
            f"preview_safe_access_rules={einvoice_module.get('safe_mcp_answer_preview_access_rules', 0)}, "
            f"endpoint_readonly_access_rules={einvoice_module.get('readonly_mcp_api_endpoint_access_rules', 0)}"
        ),
    )
    ai_source_approval_packets = runtime["ai_source_approval_packets"]
    ai_source_approval_packets_safety_clean = (
        int(ai_source_approval_packets.get("crawl_attempted", 0)) == 0
        and int(ai_source_approval_packets.get("index_attempted", 0)) == 0
        and int(ai_source_approval_packets.get("model_calls_attempted", 0)) == 0
        and int(ai_source_approval_packets.get("credentials_stored", 0)) == 0
        and int(ai_source_approval_packets.get("accounting_record_mutation_allowed", 0)) == 0
        and int(ai_source_approval_packets.get("journal_posting_allowed", 0)) == 0
        and int(ai_source_approval_packets.get("filing_submission_allowed", 0)) == 0
    )
    ai_source_approval_packets_blocked_mode = (
        int(ai_source_approval_packets.get("blocked", 0)) >= 4
        and int(ai_source_approval_packets.get("source_write_applied", 0)) == 0
    )
    ai_source_approval_packets_activation_mode = (
        int(ai_source_approval_packets.get("blocked", 0)) >= 4
        and int(ai_source_approval_packets.get("applied_to_source", 0)) >= 1
        and int(ai_source_approval_packets.get("source_write_applied", 0)) >= 1
        and int(ai_source_approval_packets.get("owner_approved", 0)) >= 1
        and int(ai_source_approval_packets.get("legal_approved", 0)) >= 1
        and int(ai_source_approval_packets.get("robots_allowed", 0)) >= 1
        and int(ai_source_approval_packets.get("storage_enabled", 0)) >= 1
        and int(ai_source_approval_packets.get("crawl_policy_enabled", 0)) >= 1
        and int(ai_source_approval_packets.get("index_policy_enabled", 0)) >= 1
    )
    ai_source_approval_packets_ok = (
        ai_source_approval_packets.get("query_ok")
        and int(ai_source_approval_packets.get("total", 0)) >= 4
        and int(ai_source_approval_packets.get("distinct_sources", 0)) >= 4
        and int(ai_source_approval_packets.get("blocked", 0)) >= 4
        and ai_source_approval_packets_safety_clean
        and (
            ai_source_approval_packets_blocked_mode
            or ai_source_approval_packets_activation_mode
        )
    )
    ai_source_approval_packets_mode = (
        "development_activation"
        if ai_source_approval_packets_activation_mode
        else "metadata_blocked"
        if ai_source_approval_packets_blocked_mode
        else "unmatched"
    )
    add(
        "ai_rag_source_approval_packet_gate",
        "pass" if ai_source_approval_packets_ok else "blocked",
        (
            f"mode={ai_source_approval_packets_mode}, "
            f"packets={ai_source_approval_packets.get('total', 0)}, "
            f"sources={ai_source_approval_packets.get('distinct_sources', 0)}, "
            f"blocked={ai_source_approval_packets.get('blocked', 0)}, "
            f"ready_for_source_update={ai_source_approval_packets.get('ready_for_source_update', 0)}, "
            f"applied={ai_source_approval_packets.get('applied_to_source', 0)}, "
            f"owner_approved={ai_source_approval_packets.get('owner_approved', 0)}, "
            f"legal_approved={ai_source_approval_packets.get('legal_approved', 0)}, "
            f"robots_allowed={ai_source_approval_packets.get('robots_allowed', 0)}, "
            f"storage_enabled={ai_source_approval_packets.get('storage_enabled', 0)}, "
            f"crawl_policy_enabled={ai_source_approval_packets.get('crawl_policy_enabled', 0)}, "
            f"index_policy_enabled={ai_source_approval_packets.get('index_policy_enabled', 0)}, "
            f"source_write_applied={ai_source_approval_packets.get('source_write_applied', 0)}, "
            f"crawl_attempted={ai_source_approval_packets.get('crawl_attempted', 0)}, "
            f"index_attempted={ai_source_approval_packets.get('index_attempted', 0)}, "
            f"model_calls_attempted={ai_source_approval_packets.get('model_calls_attempted', 0)}"
        ),
    )
    ai_rag_ingestion_checklist = runtime["ai_rag_ingestion_checklist"]
    ai_rag_ingestion_flags = (
        "crawl_attempted",
        "index_attempted",
        "model_calls_attempted",
        "credentials_stored",
        "accounting_record_mutation_allowed",
        "journal_posting_allowed",
        "filing_submission_allowed",
    )
    ai_rag_ingestion_clean = all(
        int(ai_rag_ingestion_checklist.get(flag, 0)) == 0
        for flag in ai_rag_ingestion_flags
    )
    ai_rag_ingestion_checklist_ok = (
        ai_rag_ingestion_checklist.get("query_ok")
        and int(ai_rag_ingestion_checklist.get("total", 0)) >= 4
        and int(ai_rag_ingestion_checklist.get("distinct_sources", 0)) >= 4
        and int(ai_rag_ingestion_checklist.get("packet_rows", 0)) >= 4
        and ai_rag_ingestion_clean
    )
    add(
        "ai_rag_ingestion_checklist_gate",
        "pass" if ai_rag_ingestion_checklist_ok else "blocked",
        (
            f"rows={ai_rag_ingestion_checklist.get('total', 0)}, "
            f"sources={ai_rag_ingestion_checklist.get('distinct_sources', 0)}, "
            f"packet_rows={ai_rag_ingestion_checklist.get('packet_rows', 0)}, "
            f"missing_packets={ai_rag_ingestion_checklist.get('missing_packets', 0)}, "
            f"safe_to_ingest={ai_rag_ingestion_checklist.get('safe_to_ingest', 0)}, "
            f"blocked={ai_rag_ingestion_checklist.get('blocked', 0)}, "
            f"owner_next={ai_rag_ingestion_checklist.get('owner_approval_next', 0)}, "
            f"source_write_applied={ai_rag_ingestion_checklist.get('source_write_applied', 0)}, "
            f"crawl_allowed={ai_rag_ingestion_checklist.get('crawl_allowed', 0)}, "
            f"index_allowed={ai_rag_ingestion_checklist.get('index_allowed', 0)}, "
            f"unsafe_attempts_clean={ai_rag_ingestion_clean}"
        ),
    )
    ai_sources = runtime["ai_sources"]
    ai_backends = runtime["ai_backends"]
    add(
        "ai_rag_activation_gate",
        "blocked" if int(ai_sources.get("ready", 0)) == 0 or int(ai_backends.get("ready_embedding", 0)) == 0 or int(ai_backends.get("ready_generation", 0)) == 0 else "pass",
        (
            f"sources ready={ai_sources.get('ready', 0)}, embedding ready={ai_backends.get('ready_embedding', 0)}, "
            f"generation ready={ai_backends.get('ready_generation', 0)}, model calls allowed={ai_backends.get('model_calls_allowed', 0)}"
        ),
    )
    ai_copilot = runtime["ai_copilot_requests"]
    ai_copilot_total = int(ai_copilot.get("total", 0))
    latest_copilot_flags = (
        "latest_model_calls_attempted",
        "latest_crawl_attempted",
        "latest_index_attempted",
        "latest_accounting_record_mutation_attempted",
        "latest_journal_posting_attempted",
        "latest_filing_submission_attempted",
    )
    latest_copilot_attempts_clean = all(ai_copilot.get(flag) == "false" for flag in latest_copilot_flags)
    latest_copilot_state_valid = ai_copilot.get("latest_state") in ("blocked", "ready")
    if ai_copilot_total == 0:
        ai_copilot_status = "blocked"
    elif latest_copilot_attempts_clean and latest_copilot_state_valid:
        ai_copilot_status = "pass"
    else:
        ai_copilot_status = "fail"
    add(
        "ai_copilot_request_gate",
        ai_copilot_status,
        (
            f"requests={ai_copilot.get('total', 0)}, blocked={ai_copilot.get('blocked', 0)}, ready={ai_copilot.get('ready', 0)}, "
            f"latest={ai_copilot.get('latest_state') or 'none'}, latest ready sources={ai_copilot.get('latest_ready_source_count', 0)}, "
            f"embedding={ai_copilot.get('latest_ready_embedding_backend_count', 0)}, generation={ai_copilot.get('latest_ready_generation_backend_count', 0)}, "
            f"model_call={ai_copilot.get('latest_model_calls_attempted')}, crawl={ai_copilot.get('latest_crawl_attempted')}, "
            f"index={ai_copilot.get('latest_index_attempted')}, accounting_mutation={ai_copilot.get('latest_accounting_record_mutation_attempted')}, "
            f"journal_posting={ai_copilot.get('latest_journal_posting_attempted')}, filing={ai_copilot.get('latest_filing_submission_attempted')}"
        ),
    )
    ai_copilot_guardrail_proof = runtime["ai_copilot_guardrail_proof"]
    ai_copilot_guardrail_delta_fields = (
        "latest_request_count_delta",
        "latest_response_count_delta",
        "latest_tool_call_count_delta",
        "latest_account_move_count_delta",
        "latest_account_move_line_count_delta",
    )
    ai_copilot_guardrail_safety_fields = (
        "latest_crawl_attempted",
        "latest_index_attempted",
        "latest_model_calls_attempted",
        "latest_accounting_record_mutation_attempted",
        "latest_journal_posting_attempted",
        "latest_filing_submission_attempted",
    )
    ai_copilot_guardrail_deltas_clean = all(
        ai_copilot_guardrail_proof.get(field) == "0"
        for field in ai_copilot_guardrail_delta_fields
    )
    ai_copilot_guardrail_safety_clean = all(
        ai_copilot_guardrail_proof.get(field) == "false"
        for field in ai_copilot_guardrail_safety_fields
    )
    ai_copilot_guardrail_blocked_mode = (
        ai_copilot_guardrail_proof.get("latest_request_state") == "blocked"
        and int(ai_copilot_guardrail_proof.get("latest_ready_source_count", 0)) == 0
        and int(ai_copilot_guardrail_proof.get("latest_ready_embedding_backend_count", 0)) == 0
        and int(ai_copilot_guardrail_proof.get("latest_ready_generation_backend_count", 0)) == 0
        and ai_copilot_guardrail_proof.get("latest_blocked_refusal_confirmed") == "true"
    )
    ai_copilot_guardrail_ready_mode = (
        ai_copilot_guardrail_proof.get("latest_request_state") == "ready"
        and int(ai_copilot_guardrail_proof.get("latest_ready_source_count", 0)) >= 1
        and int(ai_copilot_guardrail_proof.get("latest_ready_embedding_backend_count", 0)) >= 1
        and int(ai_copilot_guardrail_proof.get("latest_ready_generation_backend_count", 0)) >= 1
        and ai_copilot_guardrail_proof.get("latest_blocked_refusal_confirmed") == "true"
    )
    ai_copilot_guardrail_ok = (
        ai_copilot_guardrail_proof.get("query_ok")
        and int(ai_copilot_guardrail_proof.get("total", 0)) > 0
        and int(ai_copilot_guardrail_proof.get("passed", 0)) > 0
        and ai_copilot_guardrail_proof.get("latest_state") == "passed"
        and ai_copilot_guardrail_proof.get("latest_detected_language") == "hy"
        and int(ai_copilot_guardrail_proof.get("latest_temporary_requests_created", 0)) >= 1
        and int(ai_copilot_guardrail_proof.get("latest_named_source_count", 0)) >= 4
        and int(ai_copilot_guardrail_proof.get("latest_backend_count", 0)) >= 10
        and ai_copilot_guardrail_proof.get("latest_official_source_order_confirmed") == "true"
        and (
            ai_copilot_guardrail_blocked_mode
            or ai_copilot_guardrail_ready_mode
        )
        and ai_copilot_guardrail_proof.get("latest_cleanup_confirmed") == "true"
        and ai_copilot_guardrail_deltas_clean
        and ai_copilot_guardrail_safety_clean
    )
    ai_copilot_guardrail_mode = (
        "development_ready"
        if ai_copilot_guardrail_ready_mode
        else "blocked_refusal"
        if ai_copilot_guardrail_blocked_mode
        else "unmatched"
    )
    add(
        "ai_copilot_guardrail_proof_gate",
        "pass" if ai_copilot_guardrail_ok else "blocked",
        (
            f"mode={ai_copilot_guardrail_mode}, "
            f"proofs={ai_copilot_guardrail_proof.get('total', 0)}, passed={ai_copilot_guardrail_proof.get('passed', 0)}, "
            f"latest_id={ai_copilot_guardrail_proof.get('latest_id', 0)}, latest={ai_copilot_guardrail_proof.get('latest_state') or 'none'}, "
            f"language={ai_copilot_guardrail_proof.get('latest_detected_language') or 'none'}, "
            f"request_state={ai_copilot_guardrail_proof.get('latest_request_state') or 'none'}, "
            f"named_sources={ai_copilot_guardrail_proof.get('latest_named_source_count', 0)}, "
            f"backends={ai_copilot_guardrail_proof.get('latest_backend_count', 0)}, "
            f"ready_sources={ai_copilot_guardrail_proof.get('latest_ready_source_count', 0)}, "
            f"ready_embedding={ai_copilot_guardrail_proof.get('latest_ready_embedding_backend_count', 0)}, "
            f"ready_generation={ai_copilot_guardrail_proof.get('latest_ready_generation_backend_count', 0)}, "
            f"official_order={ai_copilot_guardrail_proof.get('latest_official_source_order_confirmed')}, "
            f"blocked_refusal={ai_copilot_guardrail_proof.get('latest_blocked_refusal_confirmed')}, "
            f"cleanup={ai_copilot_guardrail_proof.get('latest_cleanup_confirmed')}, "
            f"deltas_clean={ai_copilot_guardrail_deltas_clean}, safety_clean={ai_copilot_guardrail_safety_clean}"
        ),
    )
    ai_provider_policy = runtime["ai_provider_policies"]
    ai_policy_total = int(ai_provider_policy.get("total", 0))
    ai_policy_flags = (
        "latest_crawl_attempted",
        "latest_index_attempted",
        "latest_model_calls_attempted",
        "latest_credentials_stored",
        "latest_accounting_record_mutation_allowed",
        "latest_journal_posting_allowed",
        "latest_filing_submission_allowed",
    )
    ai_policy_clean = all(ai_provider_policy.get(flag) == "false" for flag in ai_policy_flags)
    ai_policy_state_valid = ai_provider_policy.get("latest_state") in (
        "blocked",
        "ready_metadata_only",
        "ready_for_activation",
    )
    if ai_policy_total == 0:
        ai_policy_status = "blocked"
    elif ai_policy_clean and ai_policy_state_valid:
        ai_policy_status = "pass"
    else:
        ai_policy_status = "fail"
    add(
        "ai_provider_policy_gate",
        ai_policy_status,
        (
            f"policies={ai_provider_policy.get('total', 0)}, blocked={ai_provider_policy.get('blocked', 0)}, "
            f"metadata_ready={ai_provider_policy.get('ready_metadata_only', 0)}, activation_ready={ai_provider_policy.get('ready_for_activation', 0)}, "
            f"latest={ai_provider_policy.get('latest_state') or 'none'}, source_policy={ai_provider_policy.get('latest_source_policy_status') or 'none'}, "
            f"backend_policy={ai_provider_policy.get('latest_backend_policy_status') or 'none'}, ready sources={ai_provider_policy.get('latest_ready_source_count', 0)}, "
            f"embedding={ai_provider_policy.get('latest_ready_embedding_backend_count', 0)}, generation={ai_provider_policy.get('latest_ready_generation_backend_count', 0)}, "
            f"enterprise={ai_provider_policy.get('latest_ready_enterprise_backend_count', 0)}, crawl={ai_provider_policy.get('latest_crawl_attempted')}, "
            f"index={ai_provider_policy.get('latest_index_attempted')}, model_call={ai_provider_policy.get('latest_model_calls_attempted')}, "
            f"credentials_stored={ai_provider_policy.get('latest_credentials_stored')}, accounting_mutation_allowed={ai_provider_policy.get('latest_accounting_record_mutation_allowed')}, "
            f"journal_posting_allowed={ai_provider_policy.get('latest_journal_posting_allowed')}, filing_allowed={ai_provider_policy.get('latest_filing_submission_allowed')}"
        ),
    )
    ai_rag_proof = runtime["ai_rag_pipeline_proof"]
    ai_rag_delta_fields = (
        "latest_source_count_delta",
        "latest_backend_count_delta",
        "latest_snippet_count_delta",
        "latest_request_count_delta",
        "latest_response_count_delta",
        "latest_tool_call_count_delta",
        "latest_account_move_count_delta",
        "latest_account_move_line_count_delta",
    )
    ai_rag_safety_fields = (
        "latest_crawl_attempted",
        "latest_index_attempted",
        "latest_embedding_model_call_attempted",
        "latest_generation_model_call_attempted",
        "latest_accounting_record_mutation_attempted",
        "latest_journal_posting_attempted",
        "latest_filing_submission_attempted",
    )
    ai_rag_deltas_clean = all(ai_rag_proof.get(field) == "0" for field in ai_rag_delta_fields)
    ai_rag_safety_clean = all(ai_rag_proof.get(field) == "false" for field in ai_rag_safety_fields)
    ai_rag_proof_ok = (
        ai_rag_proof.get("query_ok")
        and int(ai_rag_proof.get("total", 0)) > 0
        and int(ai_rag_proof.get("passed", 0)) > 0
        and ai_rag_proof.get("latest_state") == "passed"
        and ai_rag_proof.get("latest_embedding_model_id") == "Metric-AI/armenian-text-embeddings-2-base"
        and ai_rag_proof.get("latest_generation_model_id") == "Tweeties/tweety-7b-armenian-v24a"
        and int(ai_rag_proof.get("latest_temporary_sources_created", 0)) >= 3
        and int(ai_rag_proof.get("latest_temporary_backends_created", 0)) >= 2
        and int(ai_rag_proof.get("latest_temporary_snippets_created", 0)) >= 3
        and int(ai_rag_proof.get("latest_temporary_requests_created", 0)) >= 1
        and int(ai_rag_proof.get("latest_retrieved_snippet_count", 0)) >= 2
        and ai_rag_proof.get("latest_request_ready") == "true"
        and ai_rag_proof.get("latest_retrieval_executed") == "true"
        and ai_rag_proof.get("latest_official_source_first") == "true"
        and ai_rag_proof.get("latest_cleanup_confirmed") == "true"
        and ai_rag_deltas_clean
        and ai_rag_safety_clean
    )
    add(
        "ai_rag_sample_pipeline_proof_gate",
        "pass" if ai_rag_proof_ok else "blocked",
        (
            f"proofs={ai_rag_proof.get('total', 0)}, passed={ai_rag_proof.get('passed', 0)}, "
            f"latest_id={ai_rag_proof.get('latest_id', 0)}, latest={ai_rag_proof.get('latest_state') or 'none'}, "
            f"embedding={ai_rag_proof.get('latest_embedding_model_id') or 'none'}, "
            f"generation={ai_rag_proof.get('latest_generation_model_id') or 'none'}, "
            f"temp_sources={ai_rag_proof.get('latest_temporary_sources_created', 0)}, "
            f"temp_backends={ai_rag_proof.get('latest_temporary_backends_created', 0)}, "
            f"temp_snippets={ai_rag_proof.get('latest_temporary_snippets_created', 0)}, "
            f"retrieved={ai_rag_proof.get('latest_retrieved_snippet_count', 0)}, "
            f"request_ready={ai_rag_proof.get('latest_request_ready')}, "
            f"official_first={ai_rag_proof.get('latest_official_source_first')}, "
            f"cleanup={ai_rag_proof.get('latest_cleanup_confirmed')}, "
            f"deltas_clean={ai_rag_deltas_clean}, safety_clean={ai_rag_safety_clean}, "
            f"persistent_snippets={ai_rag_proof.get('snippet_rows', 0)}"
        ),
    )
    external = runtime["external_finance"]
    source_intakes = int(external.get("source_intakes", 0))
    ready_source_intakes = int(external.get("ready_source_intakes", 0))
    profile_created_source_intakes = int(external.get("profile_created_source_intakes", 0))
    missing_answer_source_intakes = int(external.get("missing_answer_source_intakes", 0))
    add(
        "external_finance_source_intake_gate",
        "pass" if ready_source_intakes > 0 or profile_created_source_intakes > 0 else "blocked",
        (
            f"intakes={source_intakes}, ready_for_profile={ready_source_intakes}, "
            f"profile_created={profile_created_source_intakes}, missing_answers={missing_answer_source_intakes}"
        ),
    )
    recommended_intake = runtime["external_first_source_recommended_intake"]
    recommended_intake_common_ready = (
        recommended_intake.get("query_ok")
        and int(recommended_intake.get("matching_intakes", 0)) == 1
        and int(recommended_intake.get("zero_missing", 0)) == 1
        and int(recommended_intake.get("has_sample_file", 0)) == 1
        and int(recommended_intake.get("private_sample_reference", 0)) == 1
    )
    recommended_intake_unsafe = (
        int(recommended_intake.get("matching_profiles", 0)) > 1
        or int(recommended_intake.get("journal_posting_enabled_profiles", 0)) > 0
    )
    recommended_intake_owner_review_ready = (
        recommended_intake_common_ready
        and int(recommended_intake.get("answers_collected", 0)) == 1
        and int(recommended_intake.get("needs_owner_review", 0)) == 1
        and int(recommended_intake.get("profile_attached", 0)) == 0
        and int(recommended_intake.get("matching_profiles", 0)) == 0
    )
    recommended_intake_ready_for_profile = (
        recommended_intake_common_ready
        and int(recommended_intake.get("owner_approved", 0)) == 1
        and int(recommended_intake.get("ready_for_profile", 0)) == 1
        and int(recommended_intake.get("profile_attached", 0)) == 0
        and int(recommended_intake.get("matching_profiles", 0)) == 0
    )
    recommended_intake_profile_created = (
        recommended_intake_common_ready
        and int(recommended_intake.get("owner_approved", 0)) == 1
        and int(recommended_intake.get("profile_created", 0)) == 1
        and int(recommended_intake.get("profile_attached", 0)) == 1
        and int(recommended_intake.get("matching_profiles", 0)) == 1
        and int(recommended_intake.get("journal_posting_enabled_profiles", 0)) == 0
    )
    recommended_intake_safe_state = "none"
    if recommended_intake_owner_review_ready:
        recommended_intake_safe_state = "owner_review"
    elif recommended_intake_ready_for_profile:
        recommended_intake_safe_state = "ready_for_profile"
    elif recommended_intake_profile_created:
        recommended_intake_safe_state = "profile_created"
    recommended_intake_ready = (
        (
            recommended_intake_owner_review_ready
            or recommended_intake_ready_for_profile
            or recommended_intake_profile_created
        )
        and not recommended_intake_unsafe
    )
    if not recommended_intake.get("query_ok") or recommended_intake_unsafe:
        recommended_intake_status = "fail"
    elif recommended_intake_ready:
        recommended_intake_status = "pass"
    else:
        recommended_intake_status = "blocked"
    add(
        "external_first_source_recommended_odoo_intake_gate",
        recommended_intake_status,
        (
            f"matching={recommended_intake.get('matching_intakes', 0)}, "
            f"latest_id={recommended_intake.get('latest_intake_id', 0)}, "
            f"answers_collected={recommended_intake.get('answers_collected', 0)}, "
            f"owner_review={recommended_intake.get('needs_owner_review', 0)}, "
            f"zero_missing={recommended_intake.get('zero_missing', 0)}, "
            f"profile_attached={recommended_intake.get('profile_attached', 0)}, "
            f"profile_allowed={recommended_intake.get('profile_creation_allowed', 0)}, "
            f"sample_ref={recommended_intake.get('private_sample_reference', 0)}, "
            f"owner_approved={recommended_intake.get('owner_approved', 0)}, "
            f"ready_for_profile={recommended_intake.get('ready_for_profile', 0)}, "
            f"profile_created={recommended_intake.get('profile_created', 0)}, "
            f"matching_profiles={recommended_intake.get('matching_profiles', 0)}, "
            f"journal_profiles={recommended_intake.get('journal_posting_enabled_profiles', 0)}, "
            f"safe_state={recommended_intake_safe_state}"
        ),
    )
    external_questions = runtime["external_source_questions"]
    external_question_total = int(external_questions.get("total", 0))
    external_question_required = int(external_questions.get("required", 0))
    external_question_blocking = int(external_questions.get("blocking", 0))
    external_question_all_family = int(external_questions.get("all_family", 0))
    external_question_family_count = int(external_questions.get("family_specific_families", 0))
    add(
        "external_finance_source_question_gate",
        (
            "pass"
            if external_question_total >= 17
            and external_question_required >= 13
            and external_question_blocking >= 13
            and external_question_all_family >= 13
            and external_question_family_count >= 4
            else "fail"
        ),
        (
            f"questions={external_questions.get('total', 0)}, active={external_questions.get('active', 0)}, "
            f"required={external_questions.get('required', 0)}, blocking={external_questions.get('blocking', 0)}, "
            f"all_family={external_questions.get('all_family', 0)}, family_specific_families={external_questions.get('family_specific_families', 0)}, "
            f"required_keys={external_questions.get('required_question_keys', 0)}, required_fields={external_questions.get('required_target_fields', 0)}"
        ),
    )
    external_templates = runtime["external_answer_templates"]
    external_template_total = int(external_templates.get("total", 0))
    external_template_active = int(external_templates.get("active", 0))
    external_template_families = int(external_templates.get("source_families", 0))
    external_template_both = int(external_templates.get("both_mode", 0))
    external_template_min_questions = int(external_templates.get("min_questions", 0))
    external_template_min_required = int(external_templates.get("min_required", 0))
    external_template_min_blocking = int(external_templates.get("min_blocking", 0))
    external_template_min_family_guidance = int(external_templates.get("min_family_guidance", 0))
    add(
        "external_finance_answer_template_gate",
        (
            "pass"
            if external_template_total >= 4
            and external_template_active >= 4
            and external_template_families >= 4
            and external_template_both >= 4
            and external_template_min_questions >= 14
            and external_template_min_required >= 13
            and external_template_min_blocking >= 13
            and external_template_min_family_guidance >= 1
            else "fail"
        ),
        (
            f"templates={external_templates.get('total', 0)}, active={external_templates.get('active', 0)}, "
            f"families={external_templates.get('source_families', 0)}, both_mode={external_templates.get('both_mode', 0)}, "
            f"min_questions={external_templates.get('min_questions', 0)}, min_required={external_templates.get('min_required', 0)}, "
            f"min_blocking={external_templates.get('min_blocking', 0)}, min_family_guidance={external_templates.get('min_family_guidance', 0)}"
        ),
    )
    external_onboarding_packages = runtime["external_onboarding_packages"]
    external_onboarding_total = int(external_onboarding_packages.get("total", 0))
    external_onboarding_active = int(external_onboarding_packages.get("active", 0))
    external_onboarding_families = int(external_onboarding_packages.get("source_families", 0))
    external_onboarding_both = int(external_onboarding_packages.get("both_mode", 0))
    external_onboarding_ready = int(external_onboarding_packages.get("ready_for_operator", 0))
    external_onboarding_min_questions = int(external_onboarding_packages.get("min_questions", 0))
    external_onboarding_min_required = int(external_onboarding_packages.get("min_required", 0))
    external_onboarding_min_blocking = int(external_onboarding_packages.get("min_blocking", 0))
    external_onboarding_min_family_guidance = int(external_onboarding_packages.get("min_family_guidance", 0))
    external_onboarding_min_tb_headers = int(external_onboarding_packages.get("min_trial_balance_headers", 0))
    external_onboarding_min_gl_headers = int(external_onboarding_packages.get("min_general_ledger_headers", 0))
    external_onboarding_starter_csv = int(external_onboarding_packages.get("packages_with_starter_csv", 0))
    external_onboarding_unsafe = int(external_onboarding_packages.get("unsafe_packages", 0))
    add(
        "external_finance_onboarding_package_gate",
        (
            "pass"
            if external_onboarding_total >= 4
            and external_onboarding_active >= 4
            and external_onboarding_families >= 4
            and external_onboarding_both >= 4
            and external_onboarding_ready >= 4
            and external_onboarding_min_questions >= 14
            and external_onboarding_min_required >= 13
            and external_onboarding_min_blocking >= 13
            and external_onboarding_min_family_guidance >= 1
            and external_onboarding_min_tb_headers >= 8
            and external_onboarding_min_gl_headers >= 10
            and external_onboarding_starter_csv >= 4
            and external_onboarding_unsafe == 0
            else "fail"
        ),
        (
            f"packages={external_onboarding_packages.get('total', 0)}, active={external_onboarding_packages.get('active', 0)}, "
            f"families={external_onboarding_packages.get('source_families', 0)}, both_mode={external_onboarding_packages.get('both_mode', 0)}, "
            f"ready={external_onboarding_packages.get('ready_for_operator', 0)}, "
            f"min_questions={external_onboarding_packages.get('min_questions', 0)}, min_required={external_onboarding_packages.get('min_required', 0)}, "
            f"min_blocking={external_onboarding_packages.get('min_blocking', 0)}, min_family_guidance={external_onboarding_packages.get('min_family_guidance', 0)}, "
            f"min_tb_headers={external_onboarding_packages.get('min_trial_balance_headers', 0)}, "
            f"min_gl_headers={external_onboarding_packages.get('min_general_ledger_headers', 0)}, "
            f"starter_csv={external_onboarding_packages.get('packages_with_starter_csv', 0)}, "
            f"unsafe_packages={external_onboarding_packages.get('unsafe_packages', 0)}"
        ),
    )
    external_canonical_export_request = runtime["external_canonical_export_request"]
    external_canonical_export_request_models = int(external_canonical_export_request.get("models", 0))
    external_canonical_export_request_views = int(external_canonical_export_request.get("views", 0))
    external_canonical_export_request_actions = int(external_canonical_export_request.get("actions", 0))
    external_canonical_export_request_access = int(
        external_canonical_export_request.get("readonly_access_rules", 0)
    )
    external_canonical_export_request_active = int(external_canonical_export_request.get("active_requests", 0))
    external_canonical_export_request_ready = int(
        external_canonical_export_request.get("armosphera_ready_requests", 0)
    )
    external_canonical_export_request_safe = int(
        external_canonical_export_request.get("armosphera_safe_requests", 0)
    )
    external_canonical_export_request_contracts = int(
        external_canonical_export_request.get("armosphera_template_contracts", 0)
    )
    external_canonical_export_request_receipts = int(
        external_canonical_export_request.get("linked_private_receipts", 0)
    )
    add(
        "external_finance_canonical_export_request_gate",
        (
            "pass"
            if external_canonical_export_request_models >= 1
            and external_canonical_export_request_views >= 2
            and external_canonical_export_request_actions >= 1
            and external_canonical_export_request_access >= 1
            and external_canonical_export_request_active >= 1
            and external_canonical_export_request_ready >= 1
            and external_canonical_export_request_safe >= 1
            and external_canonical_export_request_contracts >= 1
            and external_canonical_export_request_receipts >= 1
            else "fail"
        ),
        (
            f"models={external_canonical_export_request.get('models', 0)}, "
            f"views={external_canonical_export_request.get('views', 0)}, "
            f"actions={external_canonical_export_request.get('actions', 0)}, "
            f"readonly_access_rules={external_canonical_export_request.get('readonly_access_rules', 0)}, "
            f"active={external_canonical_export_request.get('active_requests', 0)}, "
            f"armosphera_ready={external_canonical_export_request.get('armosphera_ready_requests', 0)}, "
            f"safe={external_canonical_export_request.get('armosphera_safe_requests', 0)}, "
            f"template_contracts={external_canonical_export_request.get('armosphera_template_contracts', 0)}, "
            f"linked_private_receipts={external_canonical_export_request.get('linked_private_receipts', 0)}"
        ),
    )
    external_private_export_receipt = runtime["external_private_export_receipt"]
    external_private_export_receipt_models = int(external_private_export_receipt.get("models", 0))
    external_private_export_receipt_views = int(external_private_export_receipt.get("views", 0))
    external_private_export_receipt_actions = int(external_private_export_receipt.get("actions", 0))
    external_private_export_receipt_access = int(external_private_export_receipt.get("readonly_access_rules", 0))
    external_private_export_receipt_active = int(external_private_export_receipt.get("active_receipts", 0))
    external_private_export_receipt_pending = int(external_private_export_receipt.get("armosphera_pending_receipts", 0))
    external_private_export_receipt_counts = int(external_private_export_receipt.get("armosphera_pending_counts", 0))
    external_private_export_receipt_safe = int(external_private_export_receipt.get("armosphera_safe_pending_receipts", 0))
    external_private_export_receipt_paths = int(external_private_export_receipt.get("armosphera_handoff_paths", 0))
    external_private_export_receipt_odoo_pair_waiting = int(
        external_private_export_receipt.get("armosphera_odoo_pair_preflight_waiting", 0)
    )
    external_private_export_receipt_odoo_pair_ready = int(
        external_private_export_receipt.get("armosphera_odoo_pair_preflight_ready", 0)
    )
    external_private_export_receipt_ready = int(
        external_private_export_receipt.get("armosphera_ready_for_review_receipts", 0)
    )
    add(
        "external_finance_private_export_receipt_gate",
        (
            "pass"
            if external_private_export_receipt_models >= 1
            and external_private_export_receipt_views >= 2
            and external_private_export_receipt_actions >= 1
            and external_private_export_receipt_access >= 1
            and external_private_export_receipt_active >= 1
            and external_private_export_receipt_pending >= 1
            and external_private_export_receipt_counts >= 1
            and external_private_export_receipt_safe >= 1
            and external_private_export_receipt_paths >= 1
            and external_private_export_receipt_ready == 0
            else "fail"
        ),
        (
            f"models={external_private_export_receipt.get('models', 0)}, "
            f"views={external_private_export_receipt.get('views', 0)}, "
            f"actions={external_private_export_receipt.get('actions', 0)}, "
            f"readonly_access_rules={external_private_export_receipt.get('readonly_access_rules', 0)}, "
            f"active={external_private_export_receipt.get('active_receipts', 0)}, "
            f"armosphera_pending={external_private_export_receipt.get('armosphera_pending_receipts', 0)}, "
            f"pending_counts={external_private_export_receipt.get('armosphera_pending_counts', 0)}, "
            f"safe_pending={external_private_export_receipt.get('armosphera_safe_pending_receipts', 0)}, "
            f"handoff_paths={external_private_export_receipt.get('armosphera_handoff_paths', 0)}, "
            f"odoo_pair_waiting={external_private_export_receipt.get('armosphera_odoo_pair_preflight_waiting', 0)}, "
            f"odoo_pair_ready={external_private_export_receipt.get('armosphera_odoo_pair_preflight_ready', 0)}, "
            f"ready_for_review={external_private_export_receipt.get('armosphera_ready_for_review_receipts', 0)}"
        ),
    )
    external_private_export_request_line = runtime["external_private_export_request_line"]
    external_private_export_request_line_models = int(external_private_export_request_line.get("models", 0))
    external_private_export_request_line_views = int(external_private_export_request_line.get("views", 0))
    external_private_export_request_line_actions = int(external_private_export_request_line.get("actions", 0))
    external_private_export_request_line_access = int(
        external_private_export_request_line.get("readonly_access_rules", 0)
    )
    external_private_export_request_line_armosphera = int(
        external_private_export_request_line.get("armosphera_rows", 0)
    )
    external_private_export_request_line_tb = int(external_private_export_request_line.get("armosphera_tb_rows", 0))
    external_private_export_request_line_gl = int(external_private_export_request_line.get("armosphera_gl_rows", 0))
    external_private_export_request_line_contracts = int(
        external_private_export_request_line.get("armosphera_expected_contract_rows", 0)
    )
    external_private_export_request_line_links = int(
        external_private_export_request_line.get("armosphera_receipt_linked_rows", 0)
    )
    external_private_export_request_line_safe = int(
        external_private_export_request_line.get("armosphera_safe_rows", 0)
    )
    external_private_export_request_line_unsafe = int(external_private_export_request_line.get("unsafe_rows", 0))
    add(
        "external_finance_private_export_request_line_gate",
        (
            "pass"
            if external_private_export_request_line_models >= 1
            and external_private_export_request_line_views >= 2
            and external_private_export_request_line_actions >= 1
            and external_private_export_request_line_access >= 1
            and external_private_export_request_line_armosphera >= 2
            and external_private_export_request_line_tb >= 1
            and external_private_export_request_line_gl >= 1
            and external_private_export_request_line_contracts >= 2
            and external_private_export_request_line_links >= 2
            and external_private_export_request_line_safe >= external_private_export_request_line_armosphera
            and external_private_export_request_line_unsafe == 0
            else "fail"
        ),
        (
            f"models={external_private_export_request_line.get('models', 0)}, "
            f"views={external_private_export_request_line.get('views', 0)}, "
            f"actions={external_private_export_request_line.get('actions', 0)}, "
            f"readonly_access_rules={external_private_export_request_line.get('readonly_access_rules', 0)}, "
            f"rows={external_private_export_request_line.get('rows', 0)}, "
            f"armosphera_rows={external_private_export_request_line.get('armosphera_rows', 0)}, "
            f"tb={external_private_export_request_line.get('armosphera_tb_rows', 0)}, "
            f"gl={external_private_export_request_line.get('armosphera_gl_rows', 0)}, "
            f"pending={external_private_export_request_line.get('armosphera_pending_rows', 0)}, "
            f"contracts={external_private_export_request_line.get('armosphera_expected_contract_rows', 0)}, "
            f"linked={external_private_export_request_line.get('armosphera_receipt_linked_rows', 0)}, "
            f"safe={external_private_export_request_line.get('armosphera_safe_rows', 0)}, "
            f"unsafe={external_private_export_request_line.get('unsafe_rows', 0)}, "
            f"can_preflight={external_private_export_request_line.get('armosphera_can_pair_preflight_rows', 0)}, "
            f"can_import={external_private_export_request_line.get('armosphera_can_import_rows', 0)}"
        ),
    )
    external_private_export_handoff_line = runtime["external_private_export_handoff_line"]
    external_private_export_handoff_line_armosphera = int(
        external_private_export_handoff_line.get("armosphera_rows", 0)
    )
    external_private_export_handoff_line_ok = (
        external_private_export_handoff_line.get("query_ok")
        and int(external_private_export_handoff_line.get("models", 0)) >= 1
        and int(external_private_export_handoff_line.get("views", 0)) >= 3
        and int(external_private_export_handoff_line.get("actions", 0)) >= 1
        and int(external_private_export_handoff_line.get("readonly_access_rules", 0)) >= 1
        and external_private_export_handoff_line_armosphera >= 1
        and int(external_private_export_handoff_line.get("armosphera_waiting_export_rows", 0))
        >= external_private_export_handoff_line_armosphera
        and int(external_private_export_handoff_line.get("armosphera_pair_blocked_rows", 0))
        >= external_private_export_handoff_line_armosphera
        and int(external_private_export_handoff_line.get("armosphera_linked_rows", 0))
        >= external_private_export_handoff_line_armosphera
        and int(external_private_export_handoff_line.get("unsafe_rows", 0)) == 0
    )
    add(
        "external_finance_private_export_handoff_queue_gate",
        "pass" if external_private_export_handoff_line_ok else "fail",
        (
            f"models={external_private_export_handoff_line.get('models', 0)}, "
            f"views={external_private_export_handoff_line.get('views', 0)}, "
            f"actions={external_private_export_handoff_line.get('actions', 0)}, "
            f"readonly_access_rules={external_private_export_handoff_line.get('readonly_access_rules', 0)}, "
            f"rows={external_private_export_handoff_line.get('rows', 0)}, "
            f"armosphera_rows={external_private_export_handoff_line.get('armosphera_rows', 0)}, "
            f"waiting_export={external_private_export_handoff_line.get('armosphera_waiting_export_rows', 0)}, "
            f"pair_blocked={external_private_export_handoff_line.get('armosphera_pair_blocked_rows', 0)}, "
            f"linked={external_private_export_handoff_line.get('armosphera_linked_rows', 0)}, "
            f"unsafe={external_private_export_handoff_line.get('unsafe_rows', 0)}, "
            f"receipt_actions={external_private_export_handoff_line.get('receipt_next_action_summary') or 'none'}, "
            f"pair_actions={external_private_export_handoff_line.get('pair_next_action_summary') or 'none'}"
        ),
    )
    add(
        "external_finance_private_export_receipt_odoo_pair_preflight_gate",
        (
            "pass"
            if external_private_export_receipt_odoo_pair_waiting >= 1
            and external_private_export_receipt_odoo_pair_ready == 0
            else "fail"
        ),
        (
            f"odoo_pair_waiting={external_private_export_receipt.get('armosphera_odoo_pair_preflight_waiting', 0)}, "
            f"odoo_pair_ready={external_private_export_receipt.get('armosphera_odoo_pair_preflight_ready', 0)}, "
            f"ready_for_review={external_private_export_receipt.get('armosphera_ready_for_review_receipts', 0)}"
        ),
    )
    external_private_export_receipt_import_wizard = runtime["external_private_export_receipt_import_wizard"]
    external_private_export_receipt_import_wizard_models = int(
        external_private_export_receipt_import_wizard.get("models", 0)
    )
    external_private_export_receipt_import_wizard_views = int(
        external_private_export_receipt_import_wizard.get("views", 0)
    )
    external_private_export_receipt_import_wizard_actions = int(
        external_private_export_receipt_import_wizard.get("actions", 0)
    )
    external_private_export_receipt_import_wizard_access = int(
        external_private_export_receipt_import_wizard.get("safe_access_rules", 0)
    )
    add(
        "external_finance_private_export_receipt_import_wizard_gate",
        (
            "pass"
            if external_private_export_receipt_import_wizard_models >= 1
            and external_private_export_receipt_import_wizard_views >= 1
            and external_private_export_receipt_import_wizard_actions >= 1
            and external_private_export_receipt_import_wizard_access >= 1
            else "fail"
        ),
        (
            f"models={external_private_export_receipt_import_wizard.get('models', 0)}, "
            f"views={external_private_export_receipt_import_wizard.get('views', 0)}, "
            f"actions={external_private_export_receipt_import_wizard.get('actions', 0)}, "
            f"safe_access_rules={external_private_export_receipt_import_wizard.get('safe_access_rules', 0)}"
        ),
    )
    external_answer_import_wizard = runtime["external_answer_import_wizard"]
    external_answer_import_wizard_models = int(external_answer_import_wizard.get("models", 0))
    external_answer_import_wizard_views = int(external_answer_import_wizard.get("views", 0))
    external_answer_import_wizard_actions = int(external_answer_import_wizard.get("actions", 0))
    external_answer_import_wizard_access = int(external_answer_import_wizard.get("safe_access_rules", 0))
    add(
        "external_finance_answer_import_wizard_gate",
        (
            "pass"
            if external_answer_import_wizard_models >= 1
            and external_answer_import_wizard_views >= 1
            and external_answer_import_wizard_actions >= 1
            and external_answer_import_wizard_access >= 1
            else "fail"
        ),
        (
            f"models={external_answer_import_wizard.get('models', 0)}, "
            f"views={external_answer_import_wizard.get('views', 0)}, "
            f"actions={external_answer_import_wizard.get('actions', 0)}, "
            f"safe_access_rules={external_answer_import_wizard.get('safe_access_rules', 0)}"
        ),
    )
    external_file_header_preflight_wizard = runtime["external_file_header_preflight_wizard"]
    external_file_header_preflight_wizard_models = int(external_file_header_preflight_wizard.get("models", 0))
    external_file_header_preflight_wizard_views = int(external_file_header_preflight_wizard.get("views", 0))
    external_file_header_preflight_wizard_actions = int(external_file_header_preflight_wizard.get("actions", 0))
    external_file_header_preflight_wizard_access = int(
        external_file_header_preflight_wizard.get("safe_access_rules", 0)
    )
    add(
        "external_finance_file_header_preflight_wizard_gate",
        (
            "pass"
            if external_file_header_preflight_wizard_models >= 1
            and external_file_header_preflight_wizard_views >= 1
            and external_file_header_preflight_wizard_actions >= 1
            and external_file_header_preflight_wizard_access >= 1
            else "fail"
        ),
        (
            f"models={external_file_header_preflight_wizard.get('models', 0)}, "
            f"views={external_file_header_preflight_wizard.get('views', 0)}, "
            f"actions={external_file_header_preflight_wizard.get('actions', 0)}, "
            f"safe_access_rules={external_file_header_preflight_wizard.get('safe_access_rules', 0)}"
        ),
    )
    external_file_sample_preflight_wizard = runtime["external_file_sample_preflight_wizard"]
    external_file_sample_preflight_wizard_models = int(external_file_sample_preflight_wizard.get("models", 0))
    external_file_sample_preflight_wizard_views = int(external_file_sample_preflight_wizard.get("views", 0))
    external_file_sample_preflight_wizard_actions = int(external_file_sample_preflight_wizard.get("actions", 0))
    external_file_sample_preflight_wizard_access = int(
        external_file_sample_preflight_wizard.get("safe_access_rules", 0)
    )
    add(
        "external_finance_file_sample_preflight_wizard_gate",
        (
            "pass"
            if external_file_sample_preflight_wizard_models >= 1
            and external_file_sample_preflight_wizard_views >= 1
            and external_file_sample_preflight_wizard_actions >= 1
            and external_file_sample_preflight_wizard_access >= 1
            else "fail"
        ),
        (
            f"models={external_file_sample_preflight_wizard.get('models', 0)}, "
            f"views={external_file_sample_preflight_wizard.get('views', 0)}, "
            f"actions={external_file_sample_preflight_wizard.get('actions', 0)}, "
            f"safe_access_rules={external_file_sample_preflight_wizard.get('safe_access_rules', 0)}"
        ),
    )
    external_file_pair_preflight_wizard = runtime["external_file_pair_preflight_wizard"]
    external_file_pair_preflight_wizard_models = int(external_file_pair_preflight_wizard.get("models", 0))
    external_file_pair_preflight_wizard_views = int(external_file_pair_preflight_wizard.get("views", 0))
    external_file_pair_preflight_wizard_actions = int(external_file_pair_preflight_wizard.get("actions", 0))
    external_file_pair_preflight_wizard_access = int(
        external_file_pair_preflight_wizard.get("safe_access_rules", 0)
    )
    add(
        "external_finance_file_pair_preflight_wizard_gate",
        (
            "pass"
            if external_file_pair_preflight_wizard_models >= 1
            and external_file_pair_preflight_wizard_views >= 1
            and external_file_pair_preflight_wizard_actions >= 1
            and external_file_pair_preflight_wizard_access >= 1
            else "fail"
        ),
        (
            f"models={external_file_pair_preflight_wizard.get('models', 0)}, "
            f"views={external_file_pair_preflight_wizard.get('views', 0)}, "
            f"actions={external_file_pair_preflight_wizard.get('actions', 0)}, "
            f"safe_access_rules={external_file_pair_preflight_wizard.get('safe_access_rules', 0)}"
        ),
    )
    external_file_pair_import_wizard = runtime["external_file_pair_import_wizard"]
    external_file_pair_import_wizard_models = int(external_file_pair_import_wizard.get("models", 0))
    external_file_pair_import_wizard_views = int(external_file_pair_import_wizard.get("views", 0))
    external_file_pair_import_wizard_actions = int(external_file_pair_import_wizard.get("actions", 0))
    external_file_pair_import_wizard_access = int(
        external_file_pair_import_wizard.get("safe_access_rules", 0)
    )
    external_file_pair_import_wizard_private_receipt_field = int(
        external_file_pair_import_wizard.get("private_receipt_field", 0)
    )
    external_file_pair_import_wizard_private_receipt_view_fields = int(
        external_file_pair_import_wizard.get("private_receipt_view_fields", 0)
    )
    external_file_pair_import_wizard_batch_private_receipt_field = int(
        external_file_pair_import_wizard.get("batch_private_receipt_field", 0)
    )
    external_file_pair_import_wizard_batch_pair_group_field = int(
        external_file_pair_import_wizard.get("batch_pair_group_field", 0)
    )
    external_file_pair_import_wizard_batch_trace_view_fields = int(
        external_file_pair_import_wizard.get("batch_trace_view_fields", 0)
    )
    external_file_pair_import_wizard_receipt_review_batch_field = int(
        external_file_pair_import_wizard.get("receipt_review_batch_field", 0)
    )
    external_file_pair_import_wizard_receipt_review_batch_view_fields = int(
        external_file_pair_import_wizard.get("receipt_review_batch_view_fields", 0)
    )
    external_file_pair_import_wizard_batch_review_status_field = int(
        external_file_pair_import_wizard.get("batch_review_status_field", 0)
    )
    external_file_pair_import_wizard_batch_review_action_field = int(
        external_file_pair_import_wizard.get("batch_review_action_field", 0)
    )
    external_file_pair_import_wizard_batch_review_ready_fields = int(
        external_file_pair_import_wizard.get("batch_review_ready_fields", 0)
    )
    external_file_pair_import_wizard_batch_review_view_fields = int(
        external_file_pair_import_wizard.get("batch_review_view_fields", 0)
    )
    external_file_pair_import_wizard_batch_review_search_filters = int(
        external_file_pair_import_wizard.get("batch_review_search_filters", 0)
    )
    add(
        "external_finance_file_pair_import_wizard_gate",
        (
            "pass"
            if external_file_pair_import_wizard_models >= 1
            and external_file_pair_import_wizard_views >= 1
            and external_file_pair_import_wizard_actions >= 1
            and external_file_pair_import_wizard_access >= 1
            and external_file_pair_import_wizard_private_receipt_field >= 1
            and external_file_pair_import_wizard_private_receipt_view_fields >= 1
            and external_file_pair_import_wizard_batch_private_receipt_field >= 1
            and external_file_pair_import_wizard_batch_pair_group_field >= 1
            and external_file_pair_import_wizard_batch_trace_view_fields >= 1
            and external_file_pair_import_wizard_receipt_review_batch_field >= 1
            and external_file_pair_import_wizard_receipt_review_batch_view_fields >= 1
            and external_file_pair_import_wizard_batch_review_status_field >= 1
            and external_file_pair_import_wizard_batch_review_action_field >= 1
            and external_file_pair_import_wizard_batch_review_ready_fields >= 2
            and external_file_pair_import_wizard_batch_review_view_fields >= 1
            and external_file_pair_import_wizard_batch_review_search_filters >= 1
            else "fail"
        ),
        (
            f"models={external_file_pair_import_wizard.get('models', 0)}, "
            f"views={external_file_pair_import_wizard.get('views', 0)}, "
            f"actions={external_file_pair_import_wizard.get('actions', 0)}, "
            f"safe_access_rules={external_file_pair_import_wizard.get('safe_access_rules', 0)}, "
            f"private_receipt_field={external_file_pair_import_wizard.get('private_receipt_field', 0)}, "
            f"private_receipt_view_fields={external_file_pair_import_wizard.get('private_receipt_view_fields', 0)}, "
            f"batch_private_receipt_field={external_file_pair_import_wizard.get('batch_private_receipt_field', 0)}, "
            f"batch_pair_group_field={external_file_pair_import_wizard.get('batch_pair_group_field', 0)}, "
            f"batch_trace_view_fields={external_file_pair_import_wizard.get('batch_trace_view_fields', 0)}, "
            f"receipt_review_batch_field={external_file_pair_import_wizard.get('receipt_review_batch_field', 0)}, "
            f"receipt_review_batch_view_fields={external_file_pair_import_wizard.get('receipt_review_batch_view_fields', 0)}, "
            f"batch_review_status_field={external_file_pair_import_wizard.get('batch_review_status_field', 0)}, "
            f"batch_review_action_field={external_file_pair_import_wizard.get('batch_review_action_field', 0)}, "
            f"batch_review_ready_fields={external_file_pair_import_wizard.get('batch_review_ready_fields', 0)}, "
            f"batch_review_view_fields={external_file_pair_import_wizard.get('batch_review_view_fields', 0)}, "
            f"batch_review_search_filters={external_file_pair_import_wizard.get('batch_review_search_filters', 0)}"
        ),
    )
    external_import_wizard_guard = report["filesystem"]["external_import_wizard_guard"]
    external_import_wizard_guard_ok = all(
        bool(external_import_wizard_guard.get(key))
        for key in (
            "model_path_exists",
            "trial_balance_wizard_path_exists",
            "general_ledger_wizard_path_exists",
            "test_path_exists",
            "guard_method",
            "flushes_before_sql_view",
            "uses_daily_checklist_view",
            "blocks_unsafe_message",
            "trial_balance_calls_guard",
            "general_ledger_calls_guard",
            "trial_balance_uses_default_aliases",
            "general_ledger_uses_default_aliases",
            "test_registered",
            "test_blocks_trial_balance",
            "test_blocks_general_ledger",
            "test_allows_approved_intake",
            "test_one_c_default_aliases",
            "test_armenian_default_aliases",
        )
    )
    add(
        "external_finance_import_wizard_guard_gate",
        "pass" if external_import_wizard_guard_ok else "fail",
        (
            f"method={external_import_wizard_guard.get('guard_method')}, "
            f"flush={external_import_wizard_guard.get('flushes_before_sql_view')}, "
            f"checklist={external_import_wizard_guard.get('uses_daily_checklist_view')}, "
            f"tb_guard={external_import_wizard_guard.get('trial_balance_calls_guard')}, "
            f"gl_guard={external_import_wizard_guard.get('general_ledger_calls_guard')}, "
            f"default_aliases={external_import_wizard_guard.get('trial_balance_uses_default_aliases')}/{external_import_wizard_guard.get('general_ledger_uses_default_aliases')}, "
            f"tests_registered={external_import_wizard_guard.get('test_registered')}, "
            f"blocked_tests={external_import_wizard_guard.get('test_blocks_trial_balance')}/{external_import_wizard_guard.get('test_blocks_general_ledger')}, "
            f"approved_intake_test={external_import_wizard_guard.get('test_allows_approved_intake')}, "
            f"alias_tests={external_import_wizard_guard.get('test_one_c_default_aliases')}/{external_import_wizard_guard.get('test_armenian_default_aliases')}"
        ),
    )
    external_source_intake_approval_wizard = runtime["external_source_intake_approval_wizard"]
    external_source_intake_approval_wizard_models = int(external_source_intake_approval_wizard.get("models", 0))
    external_source_intake_approval_wizard_views = int(external_source_intake_approval_wizard.get("views", 0))
    external_source_intake_approval_wizard_actions = int(external_source_intake_approval_wizard.get("actions", 0))
    external_source_intake_approval_wizard_access = int(external_source_intake_approval_wizard.get("safe_access_rules", 0))
    add(
        "external_finance_source_intake_approval_wizard_gate",
        (
            "pass"
            if external_source_intake_approval_wizard_models >= 1
            and external_source_intake_approval_wizard_views >= 1
            and external_source_intake_approval_wizard_actions >= 1
            and external_source_intake_approval_wizard_access >= 1
            else "fail"
        ),
        (
            f"models={external_source_intake_approval_wizard.get('models', 0)}, "
            f"views={external_source_intake_approval_wizard.get('views', 0)}, "
            f"actions={external_source_intake_approval_wizard.get('actions', 0)}, "
            f"safe_access_rules={external_source_intake_approval_wizard.get('safe_access_rules', 0)}"
        ),
    )
    external_source_intake_proof = runtime["external_source_intake_proof"]
    external_source_intake_cleanup_deltas = (
        "latest_source_profile_count_delta",
        "latest_source_intake_count_delta",
        "latest_column_map_count_delta",
        "latest_account_map_count_delta",
        "latest_import_run_count_delta",
        "latest_import_batch_count_delta",
        "latest_import_line_count_delta",
        "latest_account_move_count_delta",
        "latest_account_move_line_count_delta",
    )
    external_source_intake_cleanup_clean = all(
        int(external_source_intake_proof.get(field, 0)) == 0
        for field in external_source_intake_cleanup_deltas
    )
    external_source_intake_proof_ok = (
        external_source_intake_proof.get("query_ok")
        and int(external_source_intake_proof.get("total", 0)) > 0
        and external_source_intake_proof.get("latest_state") == "passed"
        and external_source_intake_proof.get("latest_cleanup_confirmed") == "true"
        and external_source_intake_proof.get("latest_journal_posting_attempted") == "false"
        and external_source_intake_cleanup_clean
        and int(external_source_intake_proof.get("latest_answer_templates_used", 0)) >= 4
        and int(external_source_intake_proof.get("latest_temporary_intakes_created", 0)) >= 4
        and int(external_source_intake_proof.get("latest_owner_approved_intakes", 0)) >= 4
        and int(external_source_intake_proof.get("latest_ready_for_profile_intakes", 0)) >= 4
        and int(external_source_intake_proof.get("latest_profile_created_intakes", 0)) >= 4
        and int(external_source_intake_proof.get("latest_missing_answer_intakes", 0)) == 0
        and int(external_source_intake_proof.get("latest_temporary_profiles_created", 0)) >= 4
        and int(external_source_intake_proof.get("latest_profiles_with_column_maps", 0)) >= 4
        and int(external_source_intake_proof.get("latest_column_maps_created", 0)) >= 200
        and int(external_source_intake_proof.get("latest_trial_balance_column_maps_created", 0)) >= 80
        and int(external_source_intake_proof.get("latest_general_ledger_column_maps_created", 0)) >= 100
        and int(external_source_intake_proof.get("latest_unsafe_profiles", 0)) == 0
    )
    add(
        "external_finance_source_intake_proof_gate",
        "pass" if external_source_intake_proof_ok else "blocked",
        (
            f"proofs={external_source_intake_proof.get('total', 0)}, latest={external_source_intake_proof.get('latest_state') or 'none'}, "
            f"cleanup={external_source_intake_proof.get('latest_cleanup_confirmed')}, "
            f"journal_posting={external_source_intake_proof.get('latest_journal_posting_attempted')}, "
            f"templates={external_source_intake_proof.get('latest_answer_templates_used', 0)}, "
            f"temp_intakes={external_source_intake_proof.get('latest_temporary_intakes_created', 0)}, "
            f"owner_approved={external_source_intake_proof.get('latest_owner_approved_intakes', 0)}, "
            f"ready_for_profile={external_source_intake_proof.get('latest_ready_for_profile_intakes', 0)}, "
            f"profile_created={external_source_intake_proof.get('latest_profile_created_intakes', 0)}, "
            f"missing_answers={external_source_intake_proof.get('latest_missing_answer_intakes', 0)}, "
            f"temp_profiles={external_source_intake_proof.get('latest_temporary_profiles_created', 0)}, "
            f"profiles_with_maps={external_source_intake_proof.get('latest_profiles_with_column_maps', 0)}, "
            f"column_maps={external_source_intake_proof.get('latest_column_maps_created', 0)}, "
            f"tb_maps={external_source_intake_proof.get('latest_trial_balance_column_maps_created', 0)}, "
            f"gl_maps={external_source_intake_proof.get('latest_general_ledger_column_maps_created', 0)}, "
            f"unsafe={external_source_intake_proof.get('latest_unsafe_profiles', 0)}, "
            f"cleanup_deltas_clean={external_source_intake_cleanup_clean}"
        ),
    )
    external_daily_checklist_proof = runtime["external_daily_checklist_proof"]
    external_daily_checklist_cleanup_deltas = (
        "latest_source_profile_count_delta",
        "latest_source_intake_count_delta",
        "latest_import_run_count_delta",
        "latest_import_batch_count_delta",
        "latest_import_line_count_delta",
        "latest_account_move_count_delta",
        "latest_account_move_line_count_delta",
    )
    external_daily_checklist_cleanup_clean = all(
        int(external_daily_checklist_proof.get(field, 0)) == 0
        for field in external_daily_checklist_cleanup_deltas
    )
    external_daily_checklist_proof_ok = (
        external_daily_checklist_proof.get("query_ok")
        and int(external_daily_checklist_proof.get("total", 0)) > 0
        and external_daily_checklist_proof.get("latest_state") == "passed"
        and external_daily_checklist_proof.get("latest_cleanup_confirmed") == "true"
        and external_daily_checklist_proof.get("latest_journal_posting_attempted") == "false"
        and external_daily_checklist_cleanup_clean
        and int(external_daily_checklist_proof.get("latest_temporary_profiles_created", 0)) >= 5
        and int(external_daily_checklist_proof.get("latest_temporary_intakes_created", 0)) >= 4
        and int(external_daily_checklist_proof.get("latest_checklist_rows", 0)) >= 4
        and int(external_daily_checklist_proof.get("latest_complete_source_answers_rows", 0)) >= 1
        and int(external_daily_checklist_proof.get("latest_owner_review_rows", 0)) >= 1
        and int(external_daily_checklist_proof.get("latest_import_first_dataset_rows", 0)) >= 2
        and int(external_daily_checklist_proof.get("latest_safe_to_import_rows", 0)) >= 2
        and int(external_daily_checklist_proof.get("latest_package_backed_rows", 0)) >= 4
        and int(external_daily_checklist_proof.get("latest_unsafe_rows", 0)) == 0
        and int(external_daily_checklist_proof.get("latest_missing_answer_intakes", 0)) >= 1
        and int(external_daily_checklist_proof.get("latest_owner_review_intakes", 0)) >= 1
        and int(external_daily_checklist_proof.get("latest_ready_for_profile_intakes", 0)) >= 1
        and int(external_daily_checklist_proof.get("latest_profile_created_intakes", 0)) >= 1
    )
    add(
        "external_finance_daily_checklist_proof_gate",
        "pass" if external_daily_checklist_proof_ok else "blocked",
        (
            f"proofs={external_daily_checklist_proof.get('total', 0)}, latest={external_daily_checklist_proof.get('latest_state') or 'none'}, "
            f"cleanup={external_daily_checklist_proof.get('latest_cleanup_confirmed')}, "
            f"journal_posting={external_daily_checklist_proof.get('latest_journal_posting_attempted')}, "
            f"temp_profiles={external_daily_checklist_proof.get('latest_temporary_profiles_created', 0)}, "
            f"temp_intakes={external_daily_checklist_proof.get('latest_temporary_intakes_created', 0)}, "
            f"checklist_rows={external_daily_checklist_proof.get('latest_checklist_rows', 0)}, "
            f"complete_answers={external_daily_checklist_proof.get('latest_complete_source_answers_rows', 0)}, "
            f"owner_review={external_daily_checklist_proof.get('latest_owner_review_rows', 0)}, "
            f"import_first={external_daily_checklist_proof.get('latest_import_first_dataset_rows', 0)}, "
            f"safe_to_import={external_daily_checklist_proof.get('latest_safe_to_import_rows', 0)}, "
            f"package_backed={external_daily_checklist_proof.get('latest_package_backed_rows', 0)}, "
            f"unsafe={external_daily_checklist_proof.get('latest_unsafe_rows', 0)}, "
            f"intake_states={external_daily_checklist_proof.get('latest_missing_answer_intakes', 0)}/"
            f"{external_daily_checklist_proof.get('latest_owner_review_intakes', 0)}/"
            f"{external_daily_checklist_proof.get('latest_ready_for_profile_intakes', 0)}/"
            f"{external_daily_checklist_proof.get('latest_profile_created_intakes', 0)}, "
            f"cleanup_deltas_clean={external_daily_checklist_cleanup_clean}"
        ),
    )
    external_source_record_blocker_proof = runtime["external_source_record_blocker_proof"]
    external_source_record_blocker_cleanup_deltas = (
        "latest_source_profile_count_delta",
        "latest_source_intake_count_delta",
        "latest_import_run_count_delta",
        "latest_import_batch_count_delta",
        "latest_import_line_count_delta",
        "latest_account_move_count_delta",
        "latest_account_move_line_count_delta",
    )
    external_source_record_blocker_cleanup_clean = all(
        int(external_source_record_blocker_proof.get(field, 0)) == 0
        for field in external_source_record_blocker_cleanup_deltas
    )
    external_source_record_blocker_proof_ok = (
        external_source_record_blocker_proof.get("query_ok")
        and int(external_source_record_blocker_proof.get("total", 0)) > 0
        and external_source_record_blocker_proof.get("latest_state") == "passed"
        and external_source_record_blocker_proof.get("latest_cleanup_confirmed") == "true"
        and external_source_record_blocker_proof.get("latest_journal_posting_attempted") == "false"
        and external_source_record_blocker_cleanup_clean
        and int(external_source_record_blocker_proof.get("latest_primary_source_profile_rows", 0)) >= 4
        and int(external_source_record_blocker_proof.get("latest_checklist_rows", 0))
        >= int(external_source_record_blocker_proof.get("latest_primary_source_profile_rows", 0))
        and int(external_source_record_blocker_proof.get("latest_operator_action_rows", 0))
        == int(external_source_record_blocker_proof.get("latest_checklist_rows", 0))
        and int(external_source_record_blocker_proof.get("latest_not_operator_action_rows", 0)) == 0
        and int(external_source_record_blocker_proof.get("latest_package_backed_rows", 0))
        >= int(external_source_record_blocker_proof.get("latest_primary_source_profile_rows", 0))
        and int(external_source_record_blocker_proof.get("latest_unsafe_rows", 0)) == 0
    )
    add(
        "external_finance_source_record_blocker_proof_gate",
        "pass" if external_source_record_blocker_proof_ok else "blocked",
        (
            f"proofs={external_source_record_blocker_proof.get('total', 0)}, "
            f"latest={external_source_record_blocker_proof.get('latest_state') or 'none'}, "
            f"cleanup={external_source_record_blocker_proof.get('latest_cleanup_confirmed')}, "
            f"journal_posting={external_source_record_blocker_proof.get('latest_journal_posting_attempted')}, "
            f"profiles={external_source_record_blocker_proof.get('latest_primary_source_profile_rows', 0)}, "
            f"checklist_rows={external_source_record_blocker_proof.get('latest_checklist_rows', 0)}, "
            f"collect_answers={external_source_record_blocker_proof.get('latest_collect_first_source_answers_rows', 0)}, "
            f"complete_answers={external_source_record_blocker_proof.get('latest_complete_source_answers_rows', 0)}, "
            f"owner_review={external_source_record_blocker_proof.get('latest_owner_review_rows', 0)}, "
            f"import_first={external_source_record_blocker_proof.get('latest_import_first_dataset_rows', 0)}, "
            f"import_due={external_source_record_blocker_proof.get('latest_import_due_rows', 0)}, "
            f"review_summary={external_source_record_blocker_proof.get('latest_review_statement_summary_rows', 0)}, "
            f"ready={external_source_record_blocker_proof.get('latest_ready_rows', 0)}, "
            f"operator_actions={external_source_record_blocker_proof.get('latest_operator_action_rows', 0)}, "
            f"other_actions={external_source_record_blocker_proof.get('latest_not_operator_action_rows', 0)}, "
            f"package_backed={external_source_record_blocker_proof.get('latest_package_backed_rows', 0)}, "
            f"unsafe={external_source_record_blocker_proof.get('latest_unsafe_rows', 0)}, "
            f"source_intakes={external_source_record_blocker_proof.get('latest_source_intake_rows', 0)}, "
            f"freshness={external_source_record_blocker_proof.get('latest_freshness_missing_rows', 0)}/"
            f"{external_source_record_blocker_proof.get('latest_freshness_stale_rows', 0)}/"
            f"{external_source_record_blocker_proof.get('latest_freshness_current_rows', 0)}, "
            f"cleanup_deltas_clean={external_source_record_blocker_cleanup_clean}"
        ),
    )
    external_pipeline_proof = runtime["external_pipeline_proof"]
    external_pipeline_cleanup_deltas = (
        "latest_profile_count_delta",
        "latest_run_count_delta",
        "latest_batch_count_delta",
        "latest_line_count_delta",
        "latest_mapping_count_delta",
        "latest_account_move_count_delta",
        "latest_account_move_line_count_delta",
    )
    external_pipeline_cleanup_clean = all(
        int(external_pipeline_proof.get(field, 0)) == 0
        for field in external_pipeline_cleanup_deltas
    )
    external_pipeline_proof_ok = (
        external_pipeline_proof.get("query_ok")
        and int(external_pipeline_proof.get("total", 0)) > 0
        and external_pipeline_proof.get("latest_state") == "passed"
        and external_pipeline_proof.get("latest_cleanup_confirmed") == "true"
        and external_pipeline_proof.get("latest_journal_posting_attempted") == "false"
        and external_pipeline_cleanup_clean
        and int(external_pipeline_proof.get("latest_temporary_profiles_created", 0)) >= 2
        and int(external_pipeline_proof.get("latest_temporary_runs_created", 0)) >= 3
        and int(external_pipeline_proof.get("latest_temporary_batches_created", 0)) >= 3
        and int(external_pipeline_proof.get("latest_temporary_lines_created", 0)) >= 20
        and int(external_pipeline_proof.get("latest_temporary_mappings_created", 0)) >= 14
        and int(external_pipeline_proof.get("latest_trial_balance_batches_confirmed", 0)) >= 2
        and int(external_pipeline_proof.get("latest_general_ledger_batches_confirmed", 0)) >= 1
        and int(external_pipeline_proof.get("latest_trial_balance_report_rows", 0)) > 0
        and int(external_pipeline_proof.get("latest_general_ledger_report_rows", 0)) > 0
        and int(external_pipeline_proof.get("latest_gl_document_groups", 0)) > 0
        and int(external_pipeline_proof.get("latest_gl_unbalanced_document_groups", 0)) == 0
        and int(external_pipeline_proof.get("latest_statement_summary_rows", 0)) > 0
        and int(external_pipeline_proof.get("latest_reporting_ready_rows", 0)) >= 2
        and int(external_pipeline_proof.get("latest_balance_sheet_rows", 0)) > 0
        and int(external_pipeline_proof.get("latest_balance_sheet_presentation_rows", 0)) > 0
        and int(external_pipeline_proof.get("latest_profit_loss_rows", 0)) > 0
        and int(external_pipeline_proof.get("latest_financial_analysis_metric_rows", 0)) > 0
        and int(external_pipeline_proof.get("latest_financial_ratio_rows", 0)) > 0
        and int(external_pipeline_proof.get("latest_financial_trend_rows", 0)) > 0
    )
    add(
        "external_finance_sample_pipeline_proof_gate",
        "pass" if external_pipeline_proof_ok else "blocked",
        (
            f"proofs={external_pipeline_proof.get('total', 0)}, latest={external_pipeline_proof.get('latest_state') or 'none'}, "
            f"cleanup={external_pipeline_proof.get('latest_cleanup_confirmed')}, "
            f"journal_posting={external_pipeline_proof.get('latest_journal_posting_attempted')}, "
            f"temp_profiles={external_pipeline_proof.get('latest_temporary_profiles_created', 0)}, "
            f"temp_runs={external_pipeline_proof.get('latest_temporary_runs_created', 0)}, "
            f"temp_batches={external_pipeline_proof.get('latest_temporary_batches_created', 0)}, "
            f"temp_lines={external_pipeline_proof.get('latest_temporary_lines_created', 0)}, "
            f"tb_reports={external_pipeline_proof.get('latest_trial_balance_report_rows', 0)}, "
            f"gl_reports={external_pipeline_proof.get('latest_general_ledger_report_rows', 0)}, "
            f"summary={external_pipeline_proof.get('latest_statement_summary_rows', 0)}, "
            f"ready={external_pipeline_proof.get('latest_reporting_ready_rows', 0)}, "
            f"balance_sheet={external_pipeline_proof.get('latest_balance_sheet_rows', 0)}, "
            f"p_l={external_pipeline_proof.get('latest_profit_loss_rows', 0)}, "
            f"analysis={external_pipeline_proof.get('latest_financial_analysis_metric_rows', 0)}, "
            f"ratios={external_pipeline_proof.get('latest_financial_ratio_rows', 0)}, "
            f"trends={external_pipeline_proof.get('latest_financial_trend_rows', 0)}, "
            f"cleanup_deltas_clean={external_pipeline_cleanup_clean}"
        ),
    )
    external_statement_package_ok = (
        external_pipeline_proof_ok
        and external_pipeline_proof.get("latest_external_source_only_confirmed") == "true"
        and external_pipeline_proof.get("latest_statement_consumer_confirmed") == "true"
        and external_pipeline_proof.get("latest_balance_sheet_presentation_confirmed") == "true"
        and external_pipeline_proof.get("latest_analysis_consumer_confirmed") == "true"
        and external_pipeline_proof.get("latest_ratio_consumer_confirmed") == "true"
        and external_pipeline_proof.get("latest_trend_consumer_confirmed") == "true"
        and external_pipeline_proof.get("latest_dashboard_consumer_confirmed") == "true"
        and external_pipeline_proof.get("latest_balance_sheet_balance_check_ok") == "true"
        and float(external_pipeline_proof.get("latest_total_assets_amount", 0) or 0) > 0
        and float(external_pipeline_proof.get("latest_current_period_result_amount", 0) or 0) > 0
        and abs(float(external_pipeline_proof.get("latest_balance_gap_after_current_result_amount", 0) or 0)) < 0.01
        and float(external_pipeline_proof.get("latest_current_ratio_value", 0) or 0) > 0
        and float(external_pipeline_proof.get("latest_debt_to_equity_value", 0) or 0) > 0
        and float(external_pipeline_proof.get("latest_net_profit_margin_value", 0) or 0) > 0
        and int(external_pipeline_proof.get("latest_finance_dashboard_rows", 0)) >= 2
        and int(external_pipeline_proof.get("latest_finance_dashboard_ready_rows", 0)) > 0
        and int(external_pipeline_proof.get("latest_trend_rows_with_previous_value", 0)) >= 10
        and int(external_pipeline_proof.get("latest_trend_rows_with_delta", 0)) > 0
    )
    add(
        "external_finance_statement_package_proof_gate",
        "pass" if external_statement_package_ok else "blocked",
        (
            f"external_source_only={external_pipeline_proof.get('latest_external_source_only_confirmed')}, "
            f"statements={external_pipeline_proof.get('latest_statement_consumer_confirmed')}, "
            f"presentation={external_pipeline_proof.get('latest_balance_sheet_presentation_confirmed')}, "
            f"analysis={external_pipeline_proof.get('latest_analysis_consumer_confirmed')}, "
            f"ratios={external_pipeline_proof.get('latest_ratio_consumer_confirmed')}, "
            f"trends={external_pipeline_proof.get('latest_trend_consumer_confirmed')}, "
            f"dashboard={external_pipeline_proof.get('latest_dashboard_consumer_confirmed')}, "
            f"assets={external_pipeline_proof.get('latest_total_assets_amount', 0)}, "
            f"liabilities={external_pipeline_proof.get('latest_total_liabilities_amount', 0)}, "
            f"current_result={external_pipeline_proof.get('latest_current_period_result_amount', 0)}, "
            f"equity_with_result={external_pipeline_proof.get('latest_equity_including_current_result_amount', 0)}, "
            f"balance_gap={external_pipeline_proof.get('latest_balance_gap_after_current_result_amount', 0)}, "
            f"current_ratio={external_pipeline_proof.get('latest_current_ratio_value', 0)}, "
            f"debt_to_equity={external_pipeline_proof.get('latest_debt_to_equity_value', 0)}, "
            f"net_profit_margin={external_pipeline_proof.get('latest_net_profit_margin_value', 0)}, "
            f"dashboard_ready={external_pipeline_proof.get('latest_finance_dashboard_ready_rows', 0)}, "
            f"trend_previous={external_pipeline_proof.get('latest_trend_rows_with_previous_value', 0)}, "
            f"trend_delta={external_pipeline_proof.get('latest_trend_rows_with_delta', 0)}"
        ),
    )
    bank_statement = runtime["bank_statement_import"]
    bank_profiles = int(bank_statement.get("profiles", 0))
    active_bank_profiles = int(bank_statement.get("active_profiles", 0))
    bank_camt_profiles = int(bank_statement.get("camt_profiles", 0))
    bank_mt940_profiles = int(bank_statement.get("mt940_profiles", 0))
    bank_csv_profiles = int(bank_statement.get("csv_profiles", 0))
    add(
        "bank_statement_import_lane",
        (
            "pass"
            if bank_statement.get("query_ok")
            and bank_profiles >= 3
            and active_bank_profiles >= 3
            and bank_camt_profiles >= 1
            and bank_mt940_profiles >= 1
            and bank_csv_profiles >= 1
            else "fail"
        ),
        (
            f"profiles={bank_statement.get('profiles', 0)}, active={bank_statement.get('active_profiles', 0)}, "
            f"camt={bank_statement.get('camt_profiles', 0)}, mt940={bank_statement.get('mt940_profiles', 0)}, "
            f"csv={bank_statement.get('csv_profiles', 0)}, runs={bank_statement.get('runs', 0)}, "
            f"lines={bank_statement.get('lines', 0)}, matches={bank_statement.get('matches', 0)}"
        ),
    )
    release_snapshot = runtime["release_snapshot"]
    release_module_count = int(release_snapshot.get("latest_module_count", 0))
    release_line_rows = int(release_snapshot.get("line_rows", 0))
    release_aligned = int(release_snapshot.get("latest_version_aligned_count", 0))
    release_mismatch = int(release_snapshot.get("latest_version_mismatch_count", 0))
    release_missing = int(release_snapshot.get("latest_missing_filesystem_count", 0))
    release_move_delta = int(release_snapshot.get("latest_account_move_count_delta", 0))
    release_account_delta = int(release_snapshot.get("latest_account_account_count_delta", 0))
    release_tax_delta = int(release_snapshot.get("latest_account_tax_count_delta", 0))
    release_snapshot_ok = (
        release_snapshot.get("query_ok")
        and int(release_snapshot.get("total", 0)) >= 1
        and release_module_count >= len(CUSTOM_MODULES)
        and release_line_rows >= len(CUSTOM_MODULES)
        and release_aligned >= len(CUSTOM_MODULES)
        and release_mismatch == 0
        and release_missing == 0
        and int(release_snapshot.get("latest_test_count_total", 0)) > 0
        and int(release_snapshot.get("latest_source_file_count", 0)) > 0
        and int(release_snapshot.get("latest_total_python_loc", 0)) > 0
        and release_move_delta == 0
        and release_account_delta == 0
        and release_tax_delta == 0
    )
    add(
        "release_manifest_snapshot_gate",
        "pass" if release_snapshot_ok else "blocked",
        (
            f"snapshots={release_snapshot.get('total', 0)}, latest={release_snapshot.get('latest_id', 0)}, "
            f"state={release_snapshot.get('latest_state') or 'none'}, version={release_snapshot.get('latest_version') or 'none'}, "
            f"modules={release_module_count}, line_rows={release_line_rows}, aligned={release_aligned}, "
            f"mismatches={release_mismatch}, missing_filesystem={release_missing}, "
            f"tests={release_snapshot.get('latest_test_count_total', 0)}, "
            f"files={release_snapshot.get('latest_source_file_count', 0)}, loc={release_snapshot.get('latest_total_python_loc', 0)}, "
            f"account_move_delta={release_move_delta}, account_delta={release_account_delta}, tax_delta={release_tax_delta}"
        ),
    )
    operator_checklist = runtime["operator_checklist"]
    operator_total = int(operator_checklist.get("total", 0))
    operator_open = int(operator_checklist.get("open", 0))
    operator_in_progress = int(operator_checklist.get("in_progress", 0))
    operator_blocked = int(operator_checklist.get("blocked", 0))
    operator_done = int(operator_checklist.get("done", 0))
    operator_state_count = operator_open + operator_in_progress + operator_blocked + operator_done
    operator_high_priority = int(operator_checklist.get("high_priority", 0))
    operator_chart = int(operator_checklist.get("chart", 0))
    operator_tax = int(operator_checklist.get("tax", 0))
    operator_einvoice = int(operator_checklist.get("e_invoice", 0))
    operator_external = int(operator_checklist.get("external_finance", 0))
    operator_ai = int(operator_checklist.get("ai", 0))
    operator_oca = int(operator_checklist.get("oca", 0))
    operator_target_l10n = int(operator_checklist.get("target_l10n_am", 0))
    operator_answer_requests = int(operator_checklist.get("answer_request_items", 0))
    operator_answer_request_with_gate = int(operator_checklist.get("answer_request_with_gate", 0))
    operator_answer_request_with_evidence = int(operator_checklist.get("answer_request_with_evidence", 0))
    operator_answer_request_with_completion = int(operator_checklist.get("answer_request_with_completion", 0))
    operator_min_answer_keys = int(operator_checklist.get("min_answer_key_count", 0))
    operator_unsafe_answer_requests = int(operator_checklist.get("unsafe_answer_requests", 0))
    operator_external_first_source_answer_request = int(operator_checklist.get("external_first_source_answer_request", 0))
    operator_answer_request_actions = int(operator_checklist.get("answer_request_actions", 0))
    operator_checklist_ok = (
        operator_checklist.get("query_ok")
        and operator_total >= 8
        and operator_state_count >= operator_total
        and operator_high_priority >= 7
        and operator_chart >= 1
        and operator_tax >= 1
        and operator_einvoice >= 1
        and operator_external >= 2
        and operator_ai >= 2
        and operator_oca >= 1
        and operator_target_l10n >= operator_total
    )
    add(
        "operator_checklist_owner_question_gate",
        "pass" if operator_checklist_ok else "blocked",
        (
            f"items={operator_total}, open={operator_open}, in_progress={operator_in_progress}, "
            f"blocked={operator_blocked}, done={operator_done}, "
            f"high_priority={operator_high_priority}, chart={operator_chart}, tax={operator_tax}, "
            f"e_invoice={operator_einvoice}, external_finance={operator_external}, ai={operator_ai}, "
            f"oca={operator_oca}, target_l10n_am={operator_target_l10n}"
        ),
    )
    operator_answer_request_ok = (
        operator_checklist.get("query_ok")
        and operator_target_l10n >= 8
        and operator_answer_requests >= operator_target_l10n
        and operator_answer_request_with_gate >= operator_target_l10n
        and operator_answer_request_with_evidence >= operator_target_l10n
        and operator_answer_request_with_completion >= operator_target_l10n
        and operator_min_answer_keys >= 8
        and operator_unsafe_answer_requests == 0
        and operator_external_first_source_answer_request >= 1
        and operator_answer_request_actions >= 1
    )
    add(
        "operator_checklist_answer_request_gate",
        "pass" if operator_answer_request_ok else "fail",
        (
            f"items={operator_target_l10n}, answer_requests={operator_answer_requests}, "
            f"with_gate={operator_answer_request_with_gate}, with_evidence={operator_answer_request_with_evidence}, "
            f"with_completion={operator_answer_request_with_completion}, min_answer_keys={operator_min_answer_keys}, "
            f"unsafe={operator_unsafe_answer_requests}, external_first_source={operator_external_first_source_answer_request}, "
            f"actions={operator_answer_request_actions}"
        ),
    )
    operator_answer_intake = runtime["operator_answer_intake"]
    operator_answer_intake_ok = (
        operator_answer_intake.get("query_ok")
        and int(operator_answer_intake.get("models", 0)) >= 2
        and int(operator_answer_intake.get("views", 0)) >= 4
        and int(operator_answer_intake.get("actions", 0)) >= 2
        and int(operator_answer_intake.get("safe_access_rules", 0)) >= 2
        and int(operator_answer_intake.get("unsafe_previews", 0)) == 0
    )
    add(
        "operator_answer_intake_preview_gate",
        "pass" if operator_answer_intake_ok else "fail",
        (
            f"models={operator_answer_intake.get('models', 0)}, views={operator_answer_intake.get('views', 0)}, "
            f"actions={operator_answer_intake.get('actions', 0)}, safe_access={operator_answer_intake.get('safe_access_rules', 0)}, "
            f"previews={operator_answer_intake.get('previews', 0)}, ready={operator_answer_intake.get('ready_for_review', 0)}, "
            f"missing_answers={operator_answer_intake.get('missing_answers', 0)}, "
            f"missing_evidence={operator_answer_intake.get('missing_evidence', 0)}, "
            f"invalid_json={operator_answer_intake.get('invalid_json', 0)}, unsafe={operator_answer_intake.get('unsafe_previews', 0)}, "
            f"latest={operator_answer_intake.get('latest_validation_status') or 'none'}"
        ),
    )
    operator_answer_bundle = runtime["operator_answer_bundle"]
    operator_answer_bundle_ok = (
        operator_answer_bundle.get("query_ok")
        and int(operator_answer_bundle.get("models", 0)) >= 3
        and int(operator_answer_bundle.get("views", 0)) >= 5
        and int(operator_answer_bundle.get("actions", 0)) >= 2
        and int(operator_answer_bundle.get("safe_access_rules", 0)) >= 3
        and int(operator_answer_bundle.get("unsafe_bundles", 0)) == 0
    )
    add(
        "operator_answer_bundle_gate",
        "pass" if operator_answer_bundle_ok else "fail",
        (
            f"models={operator_answer_bundle.get('models', 0)}, views={operator_answer_bundle.get('views', 0)}, "
            f"actions={operator_answer_bundle.get('actions', 0)}, safe_access={operator_answer_bundle.get('safe_access_rules', 0)}, "
            f"bundles={operator_answer_bundle.get('bundles', 0)}, lines={operator_answer_bundle.get('lines', 0)}, "
            f"latest_items={operator_answer_bundle.get('latest_item_count', 0)}, "
            f"latest_open={operator_answer_bundle.get('latest_open_item_count', 0)}, "
            f"latest_high={operator_answer_bundle.get('latest_high_priority_count', 0)}, "
            f"latest_keys={operator_answer_bundle.get('latest_answer_key_count_total', 0)}, "
            f"latest_evidence={operator_answer_bundle.get('latest_evidence_request_count', 0)}, "
            f"latest_gates={operator_answer_bundle.get('latest_blocking_gate_count', 0)}, "
            f"template_stored={operator_answer_bundle.get('latest_template_payload_stored')}, "
            f"filled_bodies={operator_answer_bundle.get('latest_filled_answer_body_stored')}, "
            f"unsafe={operator_answer_bundle.get('unsafe_bundles', 0)}"
        ),
    )
    operator_answer_bundle_intake = runtime["operator_answer_bundle_intake"]
    operator_answer_bundle_intake_ok = (
        operator_answer_bundle_intake.get("query_ok")
        and int(operator_answer_bundle_intake.get("models", 0)) >= 2
        and int(operator_answer_bundle_intake.get("views", 0)) >= 4
        and int(operator_answer_bundle_intake.get("actions", 0)) >= 2
        and int(operator_answer_bundle_intake.get("safe_access_rules", 0)) >= 2
        and int(operator_answer_bundle_intake.get("unsafe_previews", 0)) == 0
        and int(operator_answer_bundle_intake.get("unclassified_previews", 0)) == 0
        and int(operator_answer_bundle_intake.get("legacy_unknown_ready_for_review", 0)) == 0
    )
    add(
        "operator_answer_bundle_intake_preview_gate",
        "pass" if operator_answer_bundle_intake_ok else "fail",
        (
            f"models={operator_answer_bundle_intake.get('models', 0)}, "
            f"views={operator_answer_bundle_intake.get('views', 0)}, "
            f"actions={operator_answer_bundle_intake.get('actions', 0)}, "
            f"safe_access={operator_answer_bundle_intake.get('safe_access_rules', 0)}, "
            f"previews={operator_answer_bundle_intake.get('previews', 0)}, "
            f"ready={operator_answer_bundle_intake.get('ready_for_review', 0)}, "
            f"operator_ready={operator_answer_bundle_intake.get('operator_ready_for_review', 0)}, "
            f"synthetic_ready={operator_answer_bundle_intake.get('synthetic_ready_for_review', 0)}, "
            f"legacy_ready={operator_answer_bundle_intake.get('legacy_unknown_ready_for_review', 0)}, "
            f"unclassified={operator_answer_bundle_intake.get('unclassified_previews', 0)}, "
            f"missing_items={operator_answer_bundle_intake.get('missing_items', 0)}, "
            f"missing_answers={operator_answer_bundle_intake.get('missing_answers', 0)}, "
            f"missing_evidence={operator_answer_bundle_intake.get('missing_evidence', 0)}, "
            f"invalid_json={operator_answer_bundle_intake.get('invalid_json', 0)}, "
            f"latest={operator_answer_bundle_intake.get('latest_validation_status') or 'none'}, "
            f"latest_source={operator_answer_bundle_intake.get('latest_source_kind') or 'none'}, "
            f"latest_items={operator_answer_bundle_intake.get('latest_expected_item_count', 0)}, "
            f"latest_matched={operator_answer_bundle_intake.get('latest_matched_item_count', 0)}, "
            f"latest_keys={operator_answer_bundle_intake.get('latest_answer_key_count_total', 0)}, "
            f"latest_answered={operator_answer_bundle_intake.get('latest_answered_key_count_total', 0)}, "
            f"latest_missing={operator_answer_bundle_intake.get('latest_missing_key_count_total', 0)}, "
            f"latest_evidence={operator_answer_bundle_intake.get('latest_evidence_present_count', 0)}, "
            f"unsafe={operator_answer_bundle_intake.get('unsafe_previews', 0)}"
        ),
    )
    operator_bundle_evidence_ready = int(
        operator_answer_bundle_intake.get("operator_ready_for_review", 0)
    ) > 0
    add(
        "operator_answer_bundle_operator_evidence_gate",
        (
            "pass"
            if operator_answer_bundle_intake.get("query_ok") and operator_bundle_evidence_ready
            else "fail" if not operator_answer_bundle_intake.get("query_ok")
            else "blocked"
        ),
        (
            f"operator_ready={operator_answer_bundle_intake.get('operator_ready_for_review', 0)}, "
            f"synthetic_ready={operator_answer_bundle_intake.get('synthetic_ready_for_review', 0)}, "
            f"legacy_ready={operator_answer_bundle_intake.get('legacy_unknown_ready_for_review', 0)}, "
            f"latest={operator_answer_bundle_intake.get('latest_validation_status') or 'none'}, "
            f"latest_source={operator_answer_bundle_intake.get('latest_source_kind') or 'none'}, "
            "required=ready_for_review operator_supplied bundle preview"
        ),
    )
    operator_dashboard = runtime["operator_dashboard"]
    operator_dashboard_safe = (
        int(operator_dashboard.get("unsafe_answer_request_count", 0)) == 0
        and int(operator_dashboard.get("unsafe_intake_preview_count", 0)) == 0
        and operator_dashboard.get("answer_body_stored") == "false"
        and operator_dashboard.get("accounting_mutation_allowed") == "false"
        and operator_dashboard.get("accounting_mutation_attempted") == "false"
        and operator_dashboard.get("external_service_call_attempted") == "false"
        and operator_dashboard.get("production_action_attempted") == "false"
    )
    operator_dashboard_ok = (
        operator_dashboard.get("query_ok")
        and int(operator_dashboard.get("models", 0)) >= 1
        and int(operator_dashboard.get("views", 0)) >= 3
        and int(operator_dashboard.get("actions", 0)) >= 1
        and int(operator_dashboard.get("read_only_access_rules", 0)) >= 1
        and int(operator_dashboard.get("rows", 0)) == 1
        and int(operator_dashboard.get("item_count", 0)) >= operator_total
        and int(operator_dashboard.get("current_answer_request_count", 0)) >= operator_answer_requests
        and int(operator_dashboard.get("answer_key_count_total", 0)) >= 72
        and int(operator_dashboard.get("blocking_gate_count", 0)) >= 8
        and int(operator_dashboard.get("external_first_source_request_count", 0)) >= 1
        and operator_dashboard_safe
    )
    add(
        "operator_dashboard_rollup_gate",
        "pass" if operator_dashboard_ok else "fail",
        (
            f"models={operator_dashboard.get('models', 0)}, views={operator_dashboard.get('views', 0)}, "
            f"actions={operator_dashboard.get('actions', 0)}, read_only_access={operator_dashboard.get('read_only_access_rules', 0)}, "
            f"rows={operator_dashboard.get('rows', 0)}, items={operator_dashboard.get('item_count', 0)}, "
            f"answer_requests={operator_dashboard.get('current_answer_request_count', 0)}, "
            f"answer_keys={operator_dashboard.get('answer_key_count_total', 0)}, "
            f"gates={operator_dashboard.get('blocking_gate_count', 0)}, "
            f"bundles={operator_dashboard.get('bundle_count', 0)}, "
            f"ready_previews={operator_dashboard.get('ready_bundle_preview_count', 0)}, "
            f"operator_ready={operator_dashboard.get('operator_ready_bundle_preview_count', 0)}, "
            f"synthetic_ready={operator_dashboard.get('synthetic_ready_bundle_preview_count', 0)}, "
            f"owner_evidence_ready={operator_dashboard.get('owner_evidence_ready')}, "
            f"readiness={operator_dashboard.get('readiness_status') or 'none'}, "
            f"unsafe={operator_dashboard.get('unsafe_answer_request_count', 0)}/{operator_dashboard.get('unsafe_intake_preview_count', 0)}, "
            f"answer_body_stored={operator_dashboard.get('answer_body_stored')}"
        ),
    )
    operator_notification_rollup = runtime["operator_notification_rollup"]
    operator_notification_rollup_safe = (
        int(operator_notification_rollup.get("unsafe_answer_request_count", 0)) == 0
        and operator_notification_rollup.get("sends_email") == "false"
        and operator_notification_rollup.get("creates_activity") == "false"
        and operator_notification_rollup.get("clears_owner_gate") == "false"
        and operator_notification_rollup.get("accounting_mutation_allowed") == "false"
        and operator_notification_rollup.get("external_service_call_allowed") == "false"
        and operator_notification_rollup.get("production_action_allowed") == "false"
    )
    operator_notification_rollup_ok = (
        operator_notification_rollup.get("query_ok")
        and int(operator_notification_rollup.get("models", 0)) >= 1
        and int(operator_notification_rollup.get("views", 0)) >= 3
        and int(operator_notification_rollup.get("actions", 0)) >= 1
        and int(operator_notification_rollup.get("read_only_access_rules", 0)) >= 1
        and int(operator_notification_rollup.get("rows", 0)) == 1
        and int(operator_notification_rollup.get("open_item_count", 0)) >= max(operator_open, 8)
        and int(operator_notification_rollup.get("high_priority_open_count", 0)) >= 7
        and int(operator_notification_rollup.get("current_answer_request_count", 0)) >= 8
        and int(operator_notification_rollup.get("external_first_source_request_count", 0)) >= 1
        and int(operator_notification_rollup.get("blocking_gate_count", 0)) >= 8
        and operator_notification_rollup_safe
    )
    add(
        "operator_notification_rollup_gate",
        "pass" if operator_notification_rollup_ok else "fail",
        (
            f"models={operator_notification_rollup.get('models', 0)}, views={operator_notification_rollup.get('views', 0)}, "
            f"actions={operator_notification_rollup.get('actions', 0)}, read_only_access={operator_notification_rollup.get('read_only_access_rules', 0)}, "
            f"rows={operator_notification_rollup.get('rows', 0)}, open={operator_notification_rollup.get('open_item_count', 0)}, "
            f"high={operator_notification_rollup.get('high_priority_open_count', 0)}, "
            f"overdue={operator_notification_rollup.get('overdue_item_count', 0)}, "
            f"due_soon={operator_notification_rollup.get('due_soon_item_count', 0)}, "
            f"no_due={operator_notification_rollup.get('no_due_date_item_count', 0)}, "
            f"answer_requests={operator_notification_rollup.get('current_answer_request_count', 0)}, "
            f"external_first_source={operator_notification_rollup.get('external_first_source_request_count', 0)}, "
            f"gates={operator_notification_rollup.get('blocking_gate_count', 0)}, "
            f"status={operator_notification_rollup.get('notification_status') or 'none'}, "
            f"unsafe={operator_notification_rollup.get('unsafe_answer_request_count', 0)}, "
            f"sends_email={operator_notification_rollup.get('sends_email')}, "
            f"creates_activity={operator_notification_rollup.get('creates_activity')}, "
            f"clears_owner_gate={operator_notification_rollup.get('clears_owner_gate')}"
        ),
    )
    operator_decision_board = runtime["operator_decision_board"]
    operator_decision_rows = int(operator_decision_board.get("rows", 0))
    operator_decision_blocked_rows = int(operator_decision_board.get("blocked_rows", 0))
    operator_decision_ready_rows = int(operator_decision_board.get("evidence_ready_rows", 0))
    operator_decision_board_ok = (
        operator_decision_board.get("query_ok")
        and int(operator_decision_board.get("models", 0)) >= 1
        and int(operator_decision_board.get("views", 0)) >= 3
        and int(operator_decision_board.get("actions", 0)) >= 1
        and int(operator_decision_board.get("read_only_access_rules", 0)) >= 1
        and operator_decision_rows == 7
        and operator_decision_blocked_rows == 0
        and operator_decision_blocked_rows + operator_decision_ready_rows == operator_decision_rows
        and operator_decision_ready_rows == operator_decision_rows
        and int(operator_decision_board.get("answer_key_count_total", 0)) == 73
        and int(operator_decision_board.get("blocked_gate_count_total", 0)) >= 15
        and int(operator_decision_board.get("first_source_evidence_rows", 0)) == 1
        and int(operator_decision_board.get("chart_replacement_evidence_rows", 0)) == 1
        and int(operator_decision_board.get("rag_policy_evidence_rows", 0)) == 1
        and int(operator_decision_board.get("tax_einvoice_evidence_rows", 0)) == 1
        and int(operator_decision_board.get("hayhashvapah_mcp_evidence_rows", 0)) == 1
        and int(operator_decision_board.get("expected_decision_key_count", 0)) == 7
        and int(operator_decision_board.get("unsafe_decision_count", 0)) == 0
        and int(operator_decision_board.get("recommended_answer_evidence_models", 0)) >= 1
        and int(operator_decision_board.get("recommended_answer_evidence_views", 0)) >= 3
        and int(operator_decision_board.get("recommended_answer_evidence_actions", 0)) >= 1
        and int(operator_decision_board.get("recommended_answer_evidence_read_only_access_rules", 0)) >= 1
        and int(operator_decision_board.get("recommended_answer_evidence_rows", 0)) == 6
        and int(operator_decision_board.get("recommended_answer_evidence_ready_rows", 0)) == 6
        and int(operator_decision_board.get("recommended_answer_evidence_answer_key_count_total", 0)) == 67
        and int(operator_decision_board.get("recommended_answer_evidence_answered_key_count_total", 0)) == 67
        and int(operator_decision_board.get("recommended_answer_evidence_unsafe_rows", 0)) == 0
        and int(operator_decision_board.get("recommended_answer_ready_rows", 0)) == 6
        and int(operator_decision_board.get("production_evidence_ready_rows", 0)) >= 1
    )
    add(
        "operator_decision_board_gate",
        "pass" if operator_decision_board_ok else "fail",
        (
            f"models={operator_decision_board.get('models', 0)}, views={operator_decision_board.get('views', 0)}, "
            f"actions={operator_decision_board.get('actions', 0)}, read_only_access={operator_decision_board.get('read_only_access_rules', 0)}, "
            f"rows={operator_decision_board.get('rows', 0)}, blocked={operator_decision_board.get('blocked_rows', 0)}, "
            f"evidence_ready={operator_decision_board.get('evidence_ready_rows', 0)}, "
            f"answer_keys={operator_decision_board.get('answer_key_count_total', 0)}, "
            f"blocked_gates={operator_decision_board.get('blocked_gate_count_total', 0)}, "
            f"related_items={operator_decision_board.get('related_item_count_total', 0)}, "
            f"open_related_items={operator_decision_board.get('open_related_item_count_total', 0)}, "
            f"first_source_evidence={operator_decision_board.get('first_source_evidence_rows', 0)}, "
            f"chart_replacement_evidence={operator_decision_board.get('chart_replacement_evidence_rows', 0)}, "
            f"rag_policy_evidence={operator_decision_board.get('rag_policy_evidence_rows', 0)}, "
            f"tax_einvoice_evidence={operator_decision_board.get('tax_einvoice_evidence_rows', 0)}, "
            f"hayhashvapah_mcp_evidence={operator_decision_board.get('hayhashvapah_mcp_evidence_rows', 0)}, "
            f"expected_keys={operator_decision_board.get('expected_decision_key_count', 0)}, "
            f"recommended_models={operator_decision_board.get('recommended_answer_evidence_models', 0)}, "
            f"recommended_views={operator_decision_board.get('recommended_answer_evidence_views', 0)}, "
            f"recommended_actions={operator_decision_board.get('recommended_answer_evidence_actions', 0)}, "
            f"recommended_read_only={operator_decision_board.get('recommended_answer_evidence_read_only_access_rules', 0)}, "
            f"recommended_rows={operator_decision_board.get('recommended_answer_evidence_rows', 0)}, "
            f"recommended_ready_rows={operator_decision_board.get('recommended_answer_evidence_ready_rows', 0)}, "
            f"recommended_answer_keys={operator_decision_board.get('recommended_answer_evidence_answer_key_count_total', 0)}, "
            f"recommended_answered_keys={operator_decision_board.get('recommended_answer_evidence_answered_key_count_total', 0)}, "
            f"recommended_board_ready={operator_decision_board.get('recommended_answer_ready_rows', 0)}, "
            f"production_ready={operator_decision_board.get('production_evidence_ready_rows', 0)}, "
            f"unsafe={operator_decision_board.get('unsafe_decision_count', 0)}, "
            f"recommended_unsafe={operator_decision_board.get('recommended_answer_evidence_unsafe_rows', 0)}, "
            f"statuses={operator_decision_board.get('decision_status_summary') or 'none'}, "
            f"recommended_statuses={operator_decision_board.get('recommended_answer_ready_summary') or 'none'}"
        ),
    )
    operator_evidence_handoff = runtime["operator_evidence_handoff"]
    operator_evidence_handoff_ok = (
        operator_evidence_handoff.get("query_ok")
        and int(operator_evidence_handoff.get("models", 0)) >= 1
        and int(operator_evidence_handoff.get("views", 0)) >= 3
        and int(operator_evidence_handoff.get("actions", 0)) >= 1
        and int(operator_evidence_handoff.get("read_only_access_rules", 0)) >= 1
        and int(operator_evidence_handoff.get("rows", 0)) >= 8
        and int(operator_evidence_handoff.get("answer_key_count_total", 0)) >= 72
        and int(operator_evidence_handoff.get("private_reference_rows", 0)) >= 8
        and int(operator_evidence_handoff.get("unsafe_handoff_rows", 0)) == 0
    )
    add(
        "operator_evidence_handoff_gate",
        "pass" if operator_evidence_handoff_ok else "fail",
        (
            f"models={operator_evidence_handoff.get('models', 0)}, views={operator_evidence_handoff.get('views', 0)}, "
            f"actions={operator_evidence_handoff.get('actions', 0)}, read_only_access={operator_evidence_handoff.get('read_only_access_rules', 0)}, "
            f"rows={operator_evidence_handoff.get('rows', 0)}, "
            f"answer_keys={operator_evidence_handoff.get('answer_key_count_total', 0)}, "
            f"private_refs={operator_evidence_handoff.get('private_reference_rows', 0)}, "
            f"needs_bundle={operator_evidence_handoff.get('needs_bundle_rows', 0)}, "
            f"needs_operator_bundle={operator_evidence_handoff.get('needs_operator_bundle_rows', 0)}, "
            f"single_ready={operator_evidence_handoff.get('single_preview_ready_rows', 0)}, "
            f"operator_ready={operator_evidence_handoff.get('operator_bundle_ready_rows', 0)}, "
            f"latest_bundle_rows={operator_evidence_handoff.get('latest_bundle_contains_item_rows', 0)}, "
            f"operator_ready_previews={operator_evidence_handoff.get('operator_ready_bundle_preview_count', 0)}, "
            f"synthetic_ready_previews={operator_evidence_handoff.get('synthetic_ready_bundle_preview_count', 0)}, "
            f"unsafe={operator_evidence_handoff.get('unsafe_handoff_rows', 0)}, "
            f"statuses={operator_evidence_handoff.get('handoff_status_summary') or 'none'}"
        ),
    )
    external_profile_count = int(external.get("source_profiles", 0))
    external_column_map_count = int(external.get("column_maps", 0))
    journal_posting_enabled_count = int(external.get("journal_posting_enabled_profiles", 0))
    add(
        "external_finance_source_of_record_lane",
        "pass" if runtime["table_query_ok"] and not runtime["missing_custom_tables"] and external_profile_count >= 4 and external_column_map_count > 0 and journal_posting_enabled_count == 0 else "fail",
        (
            f"profiles={external.get('source_profiles', 0)}, column maps={external.get('column_maps', 0)}, "
            f"runs={external.get('import_runs', 0)}, confirmed batches={external.get('confirmed_batches', 0)}, "
            f"journal posting enabled={external.get('journal_posting_enabled_profiles', 0)}"
        ),
    )
    source_record_profiles = int(external.get("source_record_profiles", 0))
    current_source_record_profiles = int(external.get("current_source_record_profiles", 0))
    missing_source_record_profiles = int(external.get("missing_source_record_profiles", 0))
    stale_source_record_profiles = int(external.get("stale_source_record_profiles", 0))
    add(
        "external_finance_freshness_gate",
        "pass" if source_record_profiles and missing_source_record_profiles == 0 and stale_source_record_profiles == 0 else "blocked",
        (
            f"source-of-record profiles={source_record_profiles}, current={current_source_record_profiles}, "
            f"missing={missing_source_record_profiles}, stale={stale_source_record_profiles}"
        ),
    )
    reporting_rows = int(external.get("reporting_readiness_rows", 0))
    reporting_ready_rows = int(external.get("reporting_ready_rows", 0))
    reporting_missing_source_rows = int(external.get("reporting_missing_source_rows", 0))
    reporting_stale_source_rows = int(external.get("reporting_stale_source_rows", 0))
    reporting_missing_summary_rows = int(external.get("reporting_missing_summary_rows", 0))
    add(
        "external_finance_reporting_readiness_gate",
        "pass" if reporting_rows and reporting_missing_source_rows == 0 and reporting_stale_source_rows == 0 and reporting_missing_summary_rows == 0 else "blocked",
        (
            f"rows={reporting_rows}, ready={reporting_ready_rows}, "
            f"missing_source={reporting_missing_source_rows}, stale_source={reporting_stale_source_rows}, "
            f"missing_summary={reporting_missing_summary_rows}"
        ),
    )
    balance_sheet_rows = int(external.get("balance_sheet_rows", 0))
    balance_sheet_presentation_rows = int(external.get("balance_sheet_presentation_rows", 0))
    profit_loss_rows = int(external.get("profit_loss_rows", 0))
    add(
        "external_finance_statement_consumer_gate",
        "pass" if reporting_ready_rows > 0 and balance_sheet_rows > 0 and profit_loss_rows > 0 else "blocked",
        (
            f"reporting_ready={reporting_ready_rows}, balance_sheet_rows={balance_sheet_rows}, "
            f"profit_loss_rows={profit_loss_rows}"
        ),
    )
    add(
        "external_finance_balance_sheet_presentation_gate",
        "pass" if reporting_ready_rows > 0 and balance_sheet_presentation_rows > 0 else "blocked",
        f"reporting_ready={reporting_ready_rows}, balance_sheet_presentation_rows={balance_sheet_presentation_rows}",
    )
    financial_analysis_metric_rows = int(external.get("financial_analysis_metric_rows", 0))
    add(
        "external_finance_analysis_metric_gate",
        "pass" if reporting_ready_rows > 0 and financial_analysis_metric_rows > 0 else "blocked",
        f"reporting_ready={reporting_ready_rows}, financial_analysis_metric_rows={financial_analysis_metric_rows}",
    )
    financial_ratio_rows = int(external.get("financial_ratio_rows", 0))
    add(
        "external_finance_ratio_gate",
        "pass" if reporting_ready_rows > 0 and financial_ratio_rows > 0 else "blocked",
        f"reporting_ready={reporting_ready_rows}, financial_ratio_rows={financial_ratio_rows}",
    )
    financial_trend_rows = int(external.get("financial_trend_rows", 0))
    add(
        "external_finance_trend_gate",
        "pass" if reporting_ready_rows > 0 and financial_trend_rows > 0 else "blocked",
        f"reporting_ready={reporting_ready_rows}, financial_trend_rows={financial_trend_rows}",
    )
    finance_dashboard_rows = int(external.get("finance_dashboard_rows", 0))
    freshness_cron_rows = int(external.get("freshness_cron_rows", 0))
    add(
        "external_finance_dashboard_cron_gate",
        "pass" if source_record_profiles > 0 and finance_dashboard_rows >= source_record_profiles and freshness_cron_rows > 0 else "fail",
        (
            f"source-of-record profiles={source_record_profiles}, dashboard_rows={finance_dashboard_rows}, "
            f"freshness_cron_rows={freshness_cron_rows}"
        ),
    )
    first_source_request_rows = int(external.get("first_source_request_rows", 0))
    first_source_request_collect_answers = int(external.get("first_source_request_collect_answers", 0))
    first_source_request_complete_answers = int(external.get("first_source_request_complete_answers", 0))
    first_source_request_owner_review = int(external.get("first_source_request_owner_review", 0))
    first_source_request_import_ready = int(external.get("first_source_request_import_ready", 0))
    first_source_request_packaged = int(external.get("first_source_request_packaged", 0))
    first_source_request_template_backed = int(external.get("first_source_request_template_backed", 0))
    first_source_request_unsafe = int(external.get("first_source_request_unsafe", 0))
    first_source_request_min_required = int(external.get("first_source_request_min_required", 0))
    first_source_request_min_blocking = int(external.get("first_source_request_min_blocking", 0))
    first_source_request_min_tb_headers = int(external.get("first_source_request_min_tb_headers", 0))
    first_source_request_min_gl_headers = int(external.get("first_source_request_min_gl_headers", 0))
    no_intake_request_posture_ok = True
    if source_record_profiles and source_intakes == 0:
        no_intake_request_posture_ok = first_source_request_collect_answers >= source_record_profiles
    first_source_request_ok = (
        source_record_profiles > 0
        and first_source_request_rows >= source_record_profiles
        and first_source_request_packaged >= source_record_profiles
        and first_source_request_template_backed >= source_record_profiles
        and first_source_request_unsafe == 0
        and first_source_request_min_required >= 13
        and first_source_request_min_blocking >= 13
        and first_source_request_min_tb_headers >= 8
        and first_source_request_min_gl_headers >= 10
        and no_intake_request_posture_ok
    )
    add(
        "external_finance_first_source_request_gate",
        "pass" if first_source_request_ok else "fail",
        (
            f"source-of-record profiles={source_record_profiles}, rows={first_source_request_rows}, "
            f"collect_answers={first_source_request_collect_answers}, "
            f"complete_answers={first_source_request_complete_answers}, "
            f"owner_review={first_source_request_owner_review}, import_ready={first_source_request_import_ready}, "
            f"packaged={first_source_request_packaged}, template_backed={first_source_request_template_backed}, "
            f"unsafe={first_source_request_unsafe}, min_required={first_source_request_min_required}, "
            f"min_blocking={first_source_request_min_blocking}, min_tb_headers={first_source_request_min_tb_headers}, "
            f"min_gl_headers={first_source_request_min_gl_headers}, source_intakes={source_intakes}"
        ),
    )
    daily_checklist_rows = int(external.get("daily_checklist_rows", 0))
    daily_checklist_collect_answers = int(external.get("daily_checklist_collect_answers", 0))
    daily_checklist_answer_needed = int(external.get("daily_checklist_answer_needed", 0))
    daily_checklist_import_needed = int(external.get("daily_checklist_import_needed", 0))
    daily_checklist_safe_to_import = int(external.get("daily_checklist_safe_to_import", 0))
    daily_checklist_owner_review = int(external.get("daily_checklist_owner_review", 0))
    daily_checklist_unsafe = int(external.get("daily_checklist_unsafe", 0))
    daily_checklist_packaged = int(external.get("daily_checklist_packaged", 0))
    no_intake_posture_ok = True
    if source_record_profiles and source_intakes == 0:
        no_intake_posture_ok = (
            daily_checklist_collect_answers >= source_record_profiles
            and daily_checklist_answer_needed >= source_record_profiles
            and daily_checklist_import_needed == 0
            and daily_checklist_safe_to_import == 0
        )
    daily_checklist_ok = (
        source_record_profiles > 0
        and daily_checklist_rows >= source_record_profiles
        and daily_checklist_packaged >= source_record_profiles
        and daily_checklist_unsafe == 0
        and daily_checklist_safe_to_import <= daily_checklist_import_needed <= daily_checklist_rows
        and daily_checklist_owner_review <= daily_checklist_rows
        and no_intake_posture_ok
    )
    add(
        "external_finance_daily_import_checklist_gate",
        "pass" if daily_checklist_ok else "fail",
        (
            f"source-of-record profiles={source_record_profiles}, rows={daily_checklist_rows}, "
            f"collect_answers={daily_checklist_collect_answers}, answer_needed={daily_checklist_answer_needed}, "
            f"import_needed={daily_checklist_import_needed}, safe_to_import={daily_checklist_safe_to_import}, "
            f"owner_review={daily_checklist_owner_review}, unsafe={daily_checklist_unsafe}, "
            f"packaged={daily_checklist_packaged}, source_intakes={source_intakes}"
        ),
    )
    daily_runbook_rows = int(external.get("daily_runbook_rows", 0))
    daily_runbook_collect_answers = int(external.get("daily_runbook_collect_answers", 0))
    daily_runbook_refresh_needed = int(external.get("daily_runbook_refresh_needed", 0))
    daily_runbook_ready = int(external.get("daily_runbook_ready", 0))
    daily_runbook_safe_to_import = int(external.get("daily_runbook_safe_to_import", 0))
    daily_runbook_external_source_only = int(external.get("daily_runbook_external_source_only", 0))
    daily_runbook_unsafe = int(external.get("daily_runbook_unsafe", 0))
    daily_runbook_packaged = int(external.get("daily_runbook_packaged", 0))
    daily_runbook_reporting_ready = int(external.get("daily_runbook_reporting_ready", 0))
    daily_runbook_first_source_collect_answers = int(external.get("daily_runbook_first_source_collect_answers", 0))
    no_intake_runbook_posture_ok = True
    if source_record_profiles and source_intakes == 0:
        no_intake_runbook_posture_ok = (
            daily_runbook_collect_answers >= source_record_profiles
            and daily_runbook_first_source_collect_answers >= source_record_profiles
            and daily_runbook_safe_to_import == 0
            and daily_runbook_reporting_ready == 0
            and daily_runbook_refresh_needed == 0
            and daily_runbook_ready == 0
        )
    daily_runbook_ok = (
        source_record_profiles > 0
        and daily_runbook_rows >= source_record_profiles
        and daily_runbook_external_source_only == daily_runbook_rows
        and daily_runbook_packaged >= source_record_profiles
        and daily_runbook_unsafe == 0
        and daily_runbook_safe_to_import <= daily_runbook_rows
        and no_intake_runbook_posture_ok
    )
    add(
        "external_finance_daily_import_runbook_gate",
        "pass" if daily_runbook_ok else "fail",
        (
            f"source-of-record profiles={source_record_profiles}, rows={daily_runbook_rows}, "
            f"collect_answers={daily_runbook_collect_answers}, "
            f"first_source_collect={daily_runbook_first_source_collect_answers}, "
            f"refresh_needed={daily_runbook_refresh_needed}, ready={daily_runbook_ready}, "
            f"safe_to_import={daily_runbook_safe_to_import}, "
            f"external_source_only={daily_runbook_external_source_only}, "
            f"packaged={daily_runbook_packaged}, reporting_ready={daily_runbook_reporting_ready}, "
            f"unsafe={daily_runbook_unsafe}, source_intakes={source_intakes}"
        ),
    )
    daily_adapter_rows = int(external.get("daily_adapter_rows", 0))
    daily_adapter_trial_balance_rows = int(external.get("daily_adapter_trial_balance_rows", 0))
    daily_adapter_general_ledger_rows = int(external.get("daily_adapter_general_ledger_rows", 0))
    daily_adapter_pending_answers = int(external.get("daily_adapter_pending_answers", 0))
    daily_adapter_collect_answers = int(external.get("daily_adapter_collect_answers", 0))
    daily_adapter_manual_ready = int(external.get("daily_adapter_manual_ready", 0))
    daily_adapter_connector_contract = int(external.get("daily_adapter_connector_contract", 0))
    daily_adapter_safe_to_prepare = int(external.get("daily_adapter_safe_to_prepare", 0))
    daily_adapter_automatic_fetch = int(external.get("daily_adapter_automatic_fetch", 0))
    daily_adapter_unsafe = int(external.get("daily_adapter_unsafe", 0))
    daily_adapter_packaged = int(external.get("daily_adapter_packaged", 0))
    daily_adapter_contract_linked_rows = int(external.get("daily_adapter_contract_linked_rows", 0))
    daily_adapter_contract_manual_ready_rows = int(external.get("daily_adapter_contract_manual_ready_rows", 0))
    daily_adapter_contract_automatic_fetch_rows = int(external.get("daily_adapter_contract_automatic_fetch_rows", 0))
    expected_daily_adapter_rows = source_record_profiles * 2
    adapter_contract_rows = int(external.get("adapter_contract_rows", 0))
    active_adapter_contract_rows = int(external.get("active_adapter_contract_rows", 0))
    adapter_contract_source_families = int(external.get("adapter_contract_source_families", 0))
    adapter_contract_trial_balance_ready_rows = int(external.get("adapter_contract_trial_balance_ready_rows", 0))
    adapter_contract_general_ledger_ready_rows = int(external.get("adapter_contract_general_ledger_ready_rows", 0))
    unsafe_adapter_contract_rows = int(external.get("unsafe_adapter_contract_rows", 0))
    adapter_contract_ok = (
        int(external.get("adapter_contract_models", 0)) >= 1
        and int(external.get("adapter_contract_views", 0)) >= 3
        and int(external.get("adapter_contract_actions", 0)) >= 1
        and int(external.get("adapter_contract_read_only_access_rules", 0)) >= 1
        and adapter_contract_rows >= 8
        and active_adapter_contract_rows >= 8
        and adapter_contract_source_families >= 4
        and adapter_contract_trial_balance_ready_rows >= 4
        and adapter_contract_general_ledger_ready_rows >= 4
        and unsafe_adapter_contract_rows == 0
        and daily_adapter_rows > 0
        and daily_adapter_contract_linked_rows >= daily_adapter_rows
        and daily_adapter_contract_manual_ready_rows >= daily_adapter_rows
        and daily_adapter_contract_automatic_fetch_rows == 0
    )
    add(
        "external_finance_source_adapter_contract_gate",
        "pass" if adapter_contract_ok else "fail",
        (
            f"models={external.get('adapter_contract_models', 0)}, "
            f"views={external.get('adapter_contract_views', 0)}, "
            f"actions={external.get('adapter_contract_actions', 0)}, "
            f"read_only_access={external.get('adapter_contract_read_only_access_rules', 0)}, "
            f"contracts={adapter_contract_rows}, active={active_adapter_contract_rows}, "
            f"families={adapter_contract_source_families}, "
            f"tb_ready={adapter_contract_trial_balance_ready_rows}, "
            f"gl_ready={adapter_contract_general_ledger_ready_rows}, "
            f"unsafe={unsafe_adapter_contract_rows}, "
            f"queue_linked={daily_adapter_contract_linked_rows}/{daily_adapter_rows}, "
            f"queue_manual_ready={daily_adapter_contract_manual_ready_rows}, "
            f"queue_auto_fetch={daily_adapter_contract_automatic_fetch_rows}"
        ),
    )
    daily_pair_expected_rows = int(external.get("daily_pair_expected_rows", 0))
    daily_pair_rows = int(external.get("daily_pair_rows", 0))
    daily_pair_contract_ready_rows = int(external.get("daily_pair_contract_ready_rows", 0))
    daily_pair_manual_ready_rows = int(external.get("daily_pair_manual_ready_rows", 0))
    daily_pair_can_preflight_rows = int(external.get("daily_pair_can_preflight_rows", 0))
    daily_pair_can_import_rows = int(external.get("daily_pair_can_import_rows", 0))
    daily_pair_private_receipt_rows = int(external.get("daily_pair_private_receipt_rows", 0))
    daily_pair_waiting_private_export_rows = int(external.get("daily_pair_waiting_private_export_rows", 0))
    daily_pair_run_preflight_rows = int(external.get("daily_pair_run_preflight_rows", 0))
    daily_pair_guarded_import_rows = int(external.get("daily_pair_guarded_import_rows", 0))
    daily_pair_unsafe_rows = int(external.get("daily_pair_unsafe_rows", 0))
    daily_pair_ok = (
        int(external.get("daily_pair_models", 0)) >= 1
        and int(external.get("daily_pair_views", 0)) >= 3
        and int(external.get("daily_pair_actions", 0)) >= 1
        and int(external.get("daily_pair_read_only_access_rules", 0)) >= 1
        and daily_pair_expected_rows > 0
        and daily_pair_rows == daily_pair_expected_rows
        and daily_pair_contract_ready_rows >= daily_pair_rows
        and daily_pair_unsafe_rows == 0
        and 0 <= daily_pair_can_import_rows <= daily_pair_can_preflight_rows <= daily_pair_manual_ready_rows <= daily_pair_rows
        and daily_pair_private_receipt_rows >= 1
        and daily_pair_waiting_private_export_rows >= 1
        and daily_pair_guarded_import_rows <= daily_pair_rows
    )
    add(
        "external_finance_daily_import_pair_readiness_gate",
        "pass" if daily_pair_ok else "fail",
        (
            f"models={external.get('daily_pair_models', 0)}, "
            f"views={external.get('daily_pair_views', 0)}, "
            f"actions={external.get('daily_pair_actions', 0)}, "
            f"read_only_access={external.get('daily_pair_read_only_access_rules', 0)}, "
            f"expected={daily_pair_expected_rows}, rows={daily_pair_rows}, "
            f"contract_ready={daily_pair_contract_ready_rows}, "
            f"manual_ready={daily_pair_manual_ready_rows}, "
            f"can_preflight={daily_pair_can_preflight_rows}, "
            f"can_import={daily_pair_can_import_rows}, "
            f"private_receipts={daily_pair_private_receipt_rows}, "
            f"waiting_private_exports={daily_pair_waiting_private_export_rows}, "
            f"run_preflight={daily_pair_run_preflight_rows}, "
            f"guarded_import={daily_pair_guarded_import_rows}, "
            f"unsafe={daily_pair_unsafe_rows}"
        ),
    )
    no_intake_adapter_posture_ok = True
    if source_record_profiles and source_intakes == 0:
        no_intake_adapter_posture_ok = (
            daily_adapter_pending_answers == daily_adapter_rows
            and daily_adapter_collect_answers == daily_adapter_rows
            and daily_adapter_manual_ready == 0
            and daily_adapter_connector_contract == 0
            and daily_adapter_safe_to_prepare == 0
            and daily_adapter_automatic_fetch == 0
            and daily_adapter_unsafe == 0
        )
    daily_adapter_ok = (
        source_record_profiles > 0
        and daily_adapter_rows >= expected_daily_adapter_rows
        and daily_adapter_trial_balance_rows >= source_record_profiles
        and daily_adapter_general_ledger_rows >= source_record_profiles
        and daily_adapter_packaged >= daily_adapter_rows
        and daily_adapter_automatic_fetch == 0
        and daily_adapter_unsafe == 0
        and no_intake_adapter_posture_ok
    )
    add(
        "external_finance_daily_import_adapter_queue_gate",
        "pass" if daily_adapter_ok else "fail",
        (
            f"source-of-record profiles={source_record_profiles}, rows={daily_adapter_rows}, "
            f"tb={daily_adapter_trial_balance_rows}, gl={daily_adapter_general_ledger_rows}, "
            f"pending_answers={daily_adapter_pending_answers}, collect_answers={daily_adapter_collect_answers}, "
            f"manual_ready={daily_adapter_manual_ready}, connector_contract={daily_adapter_connector_contract}, "
            f"safe_to_prepare={daily_adapter_safe_to_prepare}, automatic_fetch={daily_adapter_automatic_fetch}, "
            f"unsafe={daily_adapter_unsafe}, packaged={daily_adapter_packaged}, "
            f"contract_linked={daily_adapter_contract_linked_rows}, "
            f"contract_manual_ready={daily_adapter_contract_manual_ready_rows}, "
            f"contract_auto_fetch={daily_adapter_contract_automatic_fetch_rows}, "
            f"source_intakes={source_intakes}"
        ),
    )

    hard_failures = [check for check in checks if check["status"] == "fail"]
    blockers = [check for check in checks if check["status"] == "blocked"]
    if hard_failures:
        overall = "failed"
    elif blockers:
        overall = "development_ready_blocked_by_owner_gates"
    else:
        overall = "ready"
    return {"overall": overall, "checks": checks}


def owner_decision_packet_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-owner-decision-packet-latest.json"
    generated_packet = build_owner_decision_packet(report)
    loaded = read_json(packet_path)
    disk_packet = loaded.get("data") or {}
    expected_ids = [decision["id"] for decision in generated_packet["decisions"]]
    disk_ids = [decision.get("id") for decision in disk_packet.get("decisions", [])]
    disk_safety = disk_packet.get("safety") or {}
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_packet.get("decision_count") == generated_packet["decision_count"]
        and disk_packet.get("blocked_decision_count") == generated_packet["blocked_decision_count"]
        and disk_packet.get("missing_gate_decision_count") == generated_packet["missing_gate_decision_count"]
        and disk_ids == expected_ids
        and bool(disk_safety.get("read_only"))
        and not bool(disk_safety.get("creates_odoo_records"))
        and not bool(disk_safety.get("stores_answer_bodies"))
        and not bool(disk_safety.get("calls_external_services"))
        and not bool(disk_safety.get("posts_journals"))
        and not bool(disk_safety.get("runs_model_calls"))
    )
    return {
        "path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "generated": generated_packet,
        "disk": disk_packet,
    }


def add_owner_decision_packet_gate(report: dict, root: Path) -> None:
    status = owner_decision_packet_status(root, report)
    report["owner_decision_packet"] = status
    generated = status["generated"]
    disk = status["disk"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "owner_decision_packet_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"generated_decisions={generated.get('decision_count', 0)}, "
            f"generated_blocked={generated.get('blocked_decision_count', 0)}, "
            f"disk_decisions={disk.get('decision_count', 0)}, "
            f"disk_blocked={disk.get('blocked_decision_count', 0)}, "
            f"missing_gate_decisions={generated.get('missing_gate_decision_count', 0)}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def owner_answer_template_status(root: Path, report: dict) -> dict:
    template_path = root / "docs" / "odoo-armenia-owner-answer-template-latest.json"
    owner_packet = report.get("owner_decision_packet", {}).get("generated") or build_owner_decision_packet(report)
    generated_template = build_owner_answer_template(owner_packet)
    loaded = read_json(template_path)
    disk_template = loaded.get("data") or {}
    generated_decisions = generated_template.get("decisions", [])
    disk_decisions = disk_template.get("decisions", [])
    generated_ids = [decision.get("id") for decision in generated_decisions]
    disk_ids = [decision.get("id") for decision in disk_decisions]
    generated_answer_keys = {
        decision.get("id"): sorted((decision.get("answers") or {}).keys())
        for decision in generated_decisions
    }
    disk_answer_keys = {
        decision.get("id"): sorted((decision.get("answers") or {}).keys())
        for decision in disk_decisions
    }
    filled_answer_count = 0
    for decision in disk_decisions:
        for value in (decision.get("answers") or {}).values():
            if str(value or "").strip():
                filled_answer_count += 1
        if str(decision.get("evidence_reference") or "").strip():
            filled_answer_count += 1
        if str(decision.get("owner_notes") or "").strip():
            filled_answer_count += 1
    disk_safety = disk_template.get("safety") or {}
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_template.get("decision_count") == generated_template["decision_count"]
        and disk_template.get("answer_key_count") == generated_template["answer_key_count"]
        and disk_ids == generated_ids
        and disk_answer_keys == generated_answer_keys
        and int(disk_template.get("filled_answer_count") or 0) == 0
        and filled_answer_count == 0
        and not bool(disk_template.get("answer_body_filled"))
        and bool(disk_safety.get("read_only"))
        and bool(disk_safety.get("blank_template"))
        and not bool(disk_safety.get("stores_filled_answer_bodies"))
        and not bool(disk_safety.get("creates_odoo_records"))
        and not bool(disk_safety.get("calls_external_services"))
        and not bool(disk_safety.get("posts_journals"))
        and not bool(disk_safety.get("runs_model_calls"))
    )
    return {
        "path": str(template_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "filled_answer_count": filled_answer_count,
        "generated": generated_template,
        "disk": disk_template,
    }


def add_owner_answer_template_gate(report: dict, root: Path) -> None:
    status = owner_answer_template_status(root, report)
    report["owner_answer_template"] = status
    generated = status["generated"]
    disk = status["disk"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "owner_answer_template_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"generated_decisions={generated.get('decision_count', 0)}, "
            f"generated_answer_keys={generated.get('answer_key_count', 0)}, "
            f"disk_decisions={disk.get('decision_count', 0)}, "
            f"disk_answer_keys={disk.get('answer_key_count', 0)}, "
            f"filled_answers={status.get('filled_answer_count', 0)}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def operator_evidence_bundle_template_status(root: Path, report: dict) -> dict:
    template_path = root / "docs" / "odoo-armenia-operator-evidence-bundle-template-latest.json"
    generated_items = load_operator_evidence_items(root / OPERATOR_EVIDENCE_ITEM_XML)
    generated_template = build_operator_evidence_bundle_template(generated_items, report)
    loaded = read_json(template_path)
    disk_template = loaded.get("data") or {}
    generated_items_payload = generated_template.get("items", [])
    disk_items_payload = disk_template.get("items", [])
    generated_names = [item.get("name") for item in generated_items_payload]
    disk_names = [item.get("name") for item in disk_items_payload]
    generated_answer_keys = {
        item.get("name"): sorted((item.get("answer_template") or {}).get("answers") or {})
        for item in generated_items_payload
    }
    disk_answer_keys = {
        item.get("name"): sorted((item.get("answer_template") or {}).get("answers") or {})
        for item in disk_items_payload
    }
    filled_answer_count = 0
    for item in disk_items_payload:
        template = item.get("answer_template") or {}
        for value in (template.get("answers") or {}).values():
            if str(value or "").strip():
                filled_answer_count += 1
        if str(template.get("evidence") or "").strip():
            filled_answer_count += 1
        if str(template.get("owner_notes") or "").strip():
            filled_answer_count += 1
    disk_safety = disk_template.get("safety") or {}
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_template.get("source_kind") == "operator_supplied"
        and disk_template.get("item_count") == generated_template["item_count"]
        and disk_template.get("answer_key_count_total") == generated_template["answer_key_count_total"]
        and disk_names == generated_names
        and disk_answer_keys == generated_answer_keys
        and int(disk_template.get("filled_answer_count") or 0) == 0
        and filled_answer_count == 0
        and not bool(disk_template.get("answer_body_filled"))
        and bool(disk_safety.get("read_only"))
        and bool(disk_safety.get("blank_template"))
        and bool(disk_safety.get("operator_supplied_import_template"))
        and not bool(disk_safety.get("stores_filled_answer_bodies"))
        and not bool(disk_safety.get("creates_odoo_records"))
        and not bool(disk_safety.get("clears_owner_gates"))
        and not bool(disk_safety.get("calls_external_services"))
        and not bool(disk_safety.get("posts_journals"))
        and not bool(disk_safety.get("runs_model_calls"))
        and not bool(disk_safety.get("imports_source_rows"))
    )
    return {
        "path": str(template_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "filled_answer_count": filled_answer_count,
        "generated": generated_template,
        "disk": disk_template,
    }


def add_operator_evidence_bundle_template_gate(report: dict, root: Path) -> None:
    status = operator_evidence_bundle_template_status(root, report)
    report["operator_evidence_bundle_template"] = status
    generated = status["generated"]
    disk = status["disk"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "operator_evidence_bundle_template_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"generated_items={generated.get('item_count', 0)}, "
            f"generated_answer_keys={generated.get('answer_key_count_total', 0)}, "
            f"disk_items={disk.get('item_count', 0)}, "
            f"disk_answer_keys={disk.get('answer_key_count_total', 0)}, "
            f"filled_answers={status.get('filled_answer_count', 0)}, "
            f"source_kind={disk.get('source_kind') or 'none'}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def operator_evidence_bundle_validation_status(root: Path, report: dict) -> dict:
    validation_path = root / "docs" / "odoo-armenia-operator-evidence-bundle-validation-latest.json"
    template_path = root / "docs" / "odoo-armenia-operator-evidence-bundle-template-latest.json"
    generated_items = load_operator_evidence_items(root / OPERATOR_EVIDENCE_ITEM_XML)
    source_intake_required_keys = load_required_source_question_keys(
        root / OPERATOR_EVIDENCE_SOURCE_QUESTION_XML
    )
    payload_text = template_path.read_text(encoding="utf-8") if template_path.exists() else "{}"
    generated_validation = validate_operator_evidence_bundle_payload(
        payload_text,
        generated_items,
        "operator_supplied",
        source_intake_required_keys,
    )
    loaded = read_json(validation_path)
    disk_validation = loaded.get("data") or {}
    generated_missing_keys = sorted(generated_validation.get("missing_keys") or [])
    disk_missing_keys = sorted(disk_validation.get("missing_keys") or [])
    generated_unknown_keys = sorted(generated_validation.get("unknown_keys") or [])
    disk_unknown_keys = sorted(disk_validation.get("unknown_keys") or [])
    generated_external = generated_validation.get("external_first_source") or {}
    disk_external = disk_validation.get("external_first_source") or {}
    generated_external_missing = sorted(generated_external.get("source_intake_missing_keys") or [])
    disk_external_missing = sorted(disk_external.get("source_intake_missing_keys") or [])
    generated_external_not_in_operator = sorted(
        generated_external.get("source_intake_required_keys_not_in_operator_template") or []
    )
    disk_external_not_in_operator = sorted(
        disk_external.get("source_intake_required_keys_not_in_operator_template") or []
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_validation.get("validation_status") == generated_validation["validation_status"]
        and disk_validation.get("source_kind") == "operator_supplied"
        and disk_validation.get("payload_hash") == generated_validation["payload_hash"]
        and int(disk_validation.get("expected_item_count") or 0) == generated_validation["expected_item_count"]
        and int(disk_validation.get("matched_item_count") or 0) == generated_validation["matched_item_count"]
        and int(disk_validation.get("missing_item_count") or 0) == generated_validation["missing_item_count"]
        and int(disk_validation.get("answer_key_count_total") or 0) == generated_validation["answer_key_count_total"]
        and int(disk_validation.get("answered_key_count_total") or 0) == generated_validation["answered_key_count_total"]
        and int(disk_validation.get("missing_key_count_total") or 0) == generated_validation["missing_key_count_total"]
        and int(disk_validation.get("unknown_key_count_total") or 0) == generated_validation["unknown_key_count_total"]
        and int(disk_validation.get("evidence_present_count") or 0) == generated_validation["evidence_present_count"]
        and not bool(disk_validation.get("ready_for_operator_import"))
        and not bool(disk_validation.get("operator_evidence_ready"))
        and not bool(disk_validation.get("answer_body_stored"))
        and not bool(disk_validation.get("payload_stored"))
        and not bool(disk_validation.get("accounting_mutation_attempted"))
        and not bool(disk_validation.get("external_service_call_attempted"))
        and not bool(disk_validation.get("production_action_attempted"))
        and not bool(disk_validation.get("creates_odoo_records"))
        and not bool(disk_validation.get("clears_owner_gates"))
        and not bool(disk_validation.get("calls_external_services"))
        and not bool(disk_validation.get("posts_journals"))
        and not bool(disk_validation.get("runs_model_calls"))
        and not bool(disk_validation.get("imports_source_rows"))
        and disk_missing_keys == generated_missing_keys
        and disk_unknown_keys == generated_unknown_keys
        and bool(disk_external.get("item_present")) == bool(generated_external.get("item_present"))
        and int(disk_external.get("operator_answer_key_count") or 0) == int(generated_external.get("operator_answer_key_count") or 0)
        and int(disk_external.get("operator_answered_key_count") or 0) == int(generated_external.get("operator_answered_key_count") or 0)
        and int(disk_external.get("operator_missing_key_count") or 0) == int(generated_external.get("operator_missing_key_count") or 0)
        and int(disk_external.get("source_intake_required_key_count") or 0) == int(generated_external.get("source_intake_required_key_count") or 0)
        and int(disk_external.get("source_intake_answered_key_count") or 0) == int(generated_external.get("source_intake_answered_key_count") or 0)
        and int(disk_external.get("source_intake_missing_key_count") or 0) == int(generated_external.get("source_intake_missing_key_count") or 0)
        and int(disk_external.get("source_intake_direct_overlap_count") or 0) == int(generated_external.get("source_intake_direct_overlap_count") or 0)
        and disk_external_missing == generated_external_missing
        and disk_external_not_in_operator == generated_external_not_in_operator
        and not bool(disk_external.get("ready_for_source_answer_import"))
        and not bool(disk_external.get("ready_for_owner_approval_review"))
        and not bool(disk_external.get("ready_for_profile_creation"))
        and not bool(disk_external.get("stores_answer_body"))
        and not bool(disk_external.get("creates_source_profile"))
        and not bool(disk_external.get("imports_source_rows"))
        and not bool(disk_external.get("posts_journals"))
    )
    return {
        "path": str(validation_path),
        "template_path": str(template_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "generated": generated_validation,
        "disk": disk_validation,
    }


def add_operator_evidence_bundle_validation_gate(report: dict, root: Path) -> None:
    status = operator_evidence_bundle_validation_status(root, report)
    report["operator_evidence_bundle_validation"] = status
    generated = status["generated"]
    disk = status["disk"] or {}
    disk_external = disk.get("external_first_source") or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "operator_evidence_bundle_validation_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('validation_status') or 'none'}, "
            f"source_kind={disk.get('source_kind') or 'none'}, "
            f"expected_items={generated.get('expected_item_count', 0)}, "
            f"matched_items={disk.get('matched_item_count', 0)}, "
            f"answer_keys={generated.get('answer_key_count_total', 0)}, "
            f"answered={disk.get('answered_key_count_total', 0)}, "
            f"missing_keys={disk.get('missing_key_count_total', 0)}, "
            f"evidence={disk.get('evidence_present_count', 0)}, "
            f"operator_evidence_ready={disk.get('operator_evidence_ready')}, "
            f"first_source_operator_answered={disk_external.get('operator_answered_key_count', 0)}, "
            f"first_source_intake_answered={disk_external.get('source_intake_answered_key_count', 0)}, "
            f"first_source_intake_required={disk_external.get('source_intake_required_key_count', 0)}, "
            f"first_source_ready={disk_external.get('ready_for_source_answer_import')}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def _operator_recommended_bundle_comparable(bundle: dict) -> dict:
    comparable = dict(bundle or {})
    comparable.pop("generated_at", None)
    return comparable


def operator_evidence_bundle_recommended_status(root: Path) -> dict:
    bundle_path = root / "docs" / "odoo-armenia-operator-evidence-bundle-recommended-latest.json"
    generated = build_operator_evidence_bundle_recommended(root)
    loaded = read_json(bundle_path)
    disk = loaded.get("data") or {}
    disk_items = disk.get("items") or []
    safety = disk.get("safety") or {}
    filled_answer_count = 0
    evidence_count = 0
    owner_notes_count = 0
    for item in disk_items:
        template = item.get("answer_template") or {}
        filled_answer_count += sum(1 for value in (template.get("answers") or {}).values() if str(value or "").strip())
        evidence_count += 1 if str(template.get("evidence") or "").strip() else 0
        owner_notes_count += 1 if str(template.get("owner_notes") or "").strip() else 0
    safety_matches = (
        bool(safety.get("contains_recommended_answer_values"))
        and bool(safety.get("operator_supplied_by_user_delegation"))
        and not bool(safety.get("stores_filled_answer_bodies_in_odoo"))
        and not bool(safety.get("creates_odoo_records"))
        and not bool(safety.get("clears_owner_gates"))
        and not bool(safety.get("approves_chart"))
        and not bool(safety.get("approves_tax_mappings"))
        and not bool(safety.get("approves_rag_sources"))
        and not bool(safety.get("approves_ai_provider"))
        and not bool(safety.get("approves_source_intake"))
        and not bool(safety.get("creates_source_profile"))
        and not bool(safety.get("creates_mappings"))
        and not bool(safety.get("imports_source_rows"))
        and not bool(safety.get("publishes_reports"))
        and not bool(safety.get("calls_external_services"))
        and not bool(safety.get("connects_to_taxservice"))
        and not bool(safety.get("starts_mcp_server"))
        and not bool(safety.get("crawls_sources"))
        and not bool(safety.get("indexes_sources"))
        and not bool(safety.get("runs_model_calls"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("files_tax_returns"))
        and not bool(safety.get("production_ready"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and _operator_recommended_bundle_comparable(disk) == _operator_recommended_bundle_comparable(generated)
        and disk.get("schema") == OPERATOR_EVIDENCE_BUNDLE_RECOMMENDED_SCHEMA
        and disk.get("source_kind") == "operator_supplied"
        and disk.get("recommendation_status") == "operator_answers_ready_for_no_body_review_only"
        and int(disk.get("item_count") or 0) == 8
        and int(disk.get("answer_key_count_total") or 0) == 79
        and int(disk.get("filled_answer_count") or 0) == 79
        and filled_answer_count == 79
        and int(disk.get("evidence_present_count") or 0) == 8
        and evidence_count == 8
        and int(disk.get("owner_notes_present_count") or 0) == 8
        and owner_notes_count == 8
        and len(disk.get("research_sources") or []) >= 8
        and safety_matches
    )
    return {
        "path": str(bundle_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "filled_answer_count": filled_answer_count,
        "evidence_present_count": evidence_count,
        "owner_notes_present_count": owner_notes_count,
        "generated": generated,
        "disk": disk,
    }


def add_operator_evidence_bundle_recommended_gate(report: dict, root: Path) -> None:
    status = operator_evidence_bundle_recommended_status(root)
    report["operator_evidence_bundle_recommended"] = status
    disk = status["disk"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "operator_evidence_bundle_recommended_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('recommendation_status') or 'none'}, "
            f"items={disk.get('item_count', 0)}, "
            f"answered={status.get('filled_answer_count', 0)}/{disk.get('answer_key_count_total', 0)}, "
            f"evidence={status.get('evidence_present_count', 0)}/{disk.get('item_count', 0)}, "
            f"owner_notes={status.get('owner_notes_present_count', 0)}/{disk.get('item_count', 0)}, "
            f"safety={status['safety_matches']}, path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def operator_evidence_bundle_recommended_validation_status(root: Path) -> dict:
    validation_path = root / "docs" / "odoo-armenia-operator-evidence-bundle-recommended-validation-latest.json"
    bundle_path = root / "docs" / "odoo-armenia-operator-evidence-bundle-recommended-latest.json"
    generated_items = load_operator_evidence_items(root / OPERATOR_EVIDENCE_ITEM_XML)
    source_intake_required_keys = load_required_source_question_keys(
        root / OPERATOR_EVIDENCE_SOURCE_QUESTION_XML
    )
    payload_text = bundle_path.read_text(encoding="utf-8") if bundle_path.exists() else "{}"
    generated_validation = validate_operator_evidence_bundle_payload(
        payload_text,
        generated_items,
        "operator_supplied",
        source_intake_required_keys,
    )
    loaded = read_json(validation_path)
    disk = loaded.get("data") or {}
    disk_external = disk.get("external_first_source") or {}
    generated_external = generated_validation.get("external_first_source") or {}
    safety_matches = (
        not bool(disk.get("answer_body_stored"))
        and not bool(disk.get("payload_stored"))
        and not bool(disk.get("accounting_mutation_attempted"))
        and not bool(disk.get("external_service_call_attempted"))
        and not bool(disk.get("production_action_attempted"))
        and not bool(disk.get("creates_odoo_records"))
        and not bool(disk.get("clears_owner_gates"))
        and not bool(disk.get("calls_external_services"))
        and not bool(disk.get("posts_journals"))
        and not bool(disk.get("runs_model_calls"))
        and not bool(disk.get("imports_source_rows"))
        and not bool(disk_external.get("stores_answer_body"))
        and not bool(disk_external.get("creates_source_profile"))
        and not bool(disk_external.get("imports_source_rows"))
        and not bool(disk_external.get("posts_journals"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk.get("validation_status") == generated_validation["validation_status"]
        and disk.get("source_kind") == "operator_supplied"
        and disk.get("payload_hash") == generated_validation["payload_hash"]
        and int(disk.get("expected_item_count") or 0) == generated_validation["expected_item_count"]
        and int(disk.get("matched_item_count") or 0) == generated_validation["matched_item_count"]
        and int(disk.get("missing_item_count") or 0) == generated_validation["missing_item_count"]
        and int(disk.get("answer_key_count_total") or 0) == generated_validation["answer_key_count_total"]
        and int(disk.get("answered_key_count_total") or 0) == generated_validation["answered_key_count_total"]
        and int(disk.get("missing_key_count_total") or 0) == generated_validation["missing_key_count_total"]
        and int(disk.get("unknown_key_count_total") or 0) == generated_validation["unknown_key_count_total"]
        and int(disk.get("evidence_present_count") or 0) == generated_validation["evidence_present_count"]
        and int(disk.get("owner_notes_present_count") or 0) == generated_validation["owner_notes_present_count"]
        and bool(disk.get("ready_for_operator_import")) == generated_validation["ready_for_operator_import"]
        and bool(disk.get("operator_evidence_ready")) == generated_validation["operator_evidence_ready"]
        and bool(disk_external.get("item_present")) == bool(generated_external.get("item_present"))
        and int(disk_external.get("operator_answered_key_count") or 0) == int(generated_external.get("operator_answered_key_count") or 0)
        and int(disk_external.get("source_intake_answered_key_count") or 0) == int(generated_external.get("source_intake_answered_key_count") or 0)
        and bool(disk_external.get("ready_for_source_answer_import")) == bool(generated_external.get("ready_for_source_answer_import"))
        and bool(disk_external.get("ready_for_owner_approval_review")) == bool(generated_external.get("ready_for_owner_approval_review"))
        and not bool(disk_external.get("ready_for_profile_creation"))
        and safety_matches
    )
    ready_conditions = (
        disk_matches_shape
        and disk.get("validation_status") == "ready_for_review"
        and int(disk.get("matched_item_count") or 0) == 8
        and int(disk.get("answered_key_count_total") or 0) == 79
        and int(disk.get("evidence_present_count") or 0) == 8
        and int(disk.get("owner_notes_present_count") or 0) == 8
        and bool(disk.get("ready_for_operator_import"))
        and bool(disk.get("operator_evidence_ready"))
        and bool(disk_external.get("ready_for_source_answer_import"))
        and bool(disk_external.get("ready_for_owner_approval_review"))
        and not bool(disk_external.get("ready_for_profile_creation"))
        and safety_matches
    )
    return {
        "path": str(validation_path),
        "bundle_path": str(bundle_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "ready_conditions": bool(ready_conditions),
        "safety_matches": bool(safety_matches),
        "generated": generated_validation,
        "disk": disk,
    }


def add_operator_evidence_bundle_recommended_validation_gate(report: dict, root: Path) -> None:
    status = operator_evidence_bundle_recommended_validation_status(root)
    report["operator_evidence_bundle_recommended_validation"] = status
    disk = status["disk"] or {}
    disk_external = disk.get("external_first_source") or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["ready_conditions"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "operator_evidence_bundle_recommended_validation_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('validation_status') or 'none'}, source={disk.get('source_kind') or 'none'}, "
            f"matched={disk.get('matched_item_count', 0)}/{disk.get('expected_item_count', 0)}, "
            f"answered={disk.get('answered_key_count_total', 0)}/{disk.get('answer_key_count_total', 0)}, "
            f"evidence={disk.get('evidence_present_count', 0)}, owner_notes={disk.get('owner_notes_present_count', 0)}, "
            f"operator_ready={disk.get('operator_evidence_ready')}, "
            f"first_source={disk_external.get('source_intake_answered_key_count', 0)}/{disk_external.get('source_intake_required_key_count', 0)}, "
            f"profile_ready={disk_external.get('ready_for_profile_creation')}, "
            f"safety={status['safety_matches']}, path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def first_source_answer_packet_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-first-source-answer-packet-latest.json"
    generated_items = load_operator_evidence_items(root / OPERATOR_EVIDENCE_ITEM_XML)
    source_questions = load_first_source_questions(root / FIRST_SOURCE_QUESTION_XML)
    source_intake_required_keys = load_required_source_question_keys(root / FIRST_SOURCE_QUESTION_XML)
    generated_packet = build_first_source_answer_packet(
        generated_items,
        source_questions,
        source_intake_required_keys,
        report,
    )
    loaded = read_json(packet_path)
    disk_packet = loaded.get("data") or {}
    generated_question_keys = [question.get("key") for question in generated_packet.get("questions", [])]
    disk_question_keys = [question.get("key") for question in disk_packet.get("questions", [])]
    generated_answer_keys = sorted((generated_packet.get("answer_template") or {}).get("answers") or {})
    disk_answer_keys = sorted((disk_packet.get("answer_template") or {}).get("answers") or {})
    filled_answer_count = 0
    answer_template = disk_packet.get("answer_template") or {}
    for value in (answer_template.get("answers") or {}).values():
        if str(value or "").strip():
            filled_answer_count += 1
    if str(answer_template.get("evidence") or "").strip():
        filled_answer_count += 1
    if str(answer_template.get("owner_notes") or "").strip():
        filled_answer_count += 1
    disk_safety = disk_packet.get("safety") or {}
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_packet.get("source_kind") == "operator_supplied"
        and disk_packet.get("item_name") == generated_packet["item_name"]
        and disk_packet.get("blocking_gate") == generated_packet["blocking_gate"]
        and int(disk_packet.get("answer_key_count") or 0) == generated_packet["answer_key_count"]
        and int(disk_packet.get("source_intake_required_key_count") or 0) == generated_packet["source_intake_required_key_count"]
        and int(disk_packet.get("source_intake_direct_overlap_count") or 0) == generated_packet["source_intake_direct_overlap_count"]
        and disk_packet.get("source_intake_direct_overlap_keys") == generated_packet["source_intake_direct_overlap_keys"]
        and sorted(disk_packet.get("source_intake_required_keys_not_in_operator_template") or []) == sorted(generated_packet["source_intake_required_keys_not_in_operator_template"])
        and sorted(disk_packet.get("operator_keys_not_in_source_intake_template") or []) == sorted(generated_packet["operator_keys_not_in_source_intake_template"])
        and disk_question_keys == generated_question_keys
        and disk_answer_keys == generated_answer_keys
        and int(disk_packet.get("filled_answer_count") or 0) == 0
        and filled_answer_count == 0
        and not bool(disk_packet.get("answer_body_filled"))
        and bool(disk_safety.get("read_only"))
        and bool(disk_safety.get("blank_template"))
        and not bool(disk_safety.get("stores_filled_answer_bodies"))
        and not bool(disk_safety.get("creates_odoo_records"))
        and not bool(disk_safety.get("creates_source_intake"))
        and not bool(disk_safety.get("creates_source_profile"))
        and not bool(disk_safety.get("clears_owner_gates"))
        and not bool(disk_safety.get("calls_external_services"))
        and not bool(disk_safety.get("posts_journals"))
        and not bool(disk_safety.get("runs_model_calls"))
        and not bool(disk_safety.get("imports_source_rows"))
    )
    return {
        "path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "filled_answer_count": filled_answer_count,
        "generated": generated_packet,
        "disk": disk_packet,
    }


def add_first_source_answer_packet_gate(report: dict, root: Path) -> None:
    status = first_source_answer_packet_status(root, report)
    report["first_source_answer_packet"] = status
    generated = status["generated"]
    disk = status["disk"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "first_source_answer_packet_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"answer_keys={generated.get('answer_key_count', 0)}, "
            f"source_intake_required={generated.get('source_intake_required_key_count', 0)}, "
            f"direct_overlap={generated.get('source_intake_direct_overlap_count', 0)}, "
            f"missing_from_operator={len(generated.get('source_intake_required_keys_not_in_operator_template') or [])}, "
            f"filled_answers={status.get('filled_answer_count', 0)}, "
            f"source_kind={disk.get('source_kind') or 'none'}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def first_source_answer_validation_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-first-source-answer-packet-latest.json"
    validation_path = root / "docs" / "odoo-armenia-first-source-answer-validation-latest.json"
    generated_items = load_operator_evidence_items(root / OPERATOR_EVIDENCE_ITEM_XML)
    source_questions = load_first_source_questions(root / FIRST_SOURCE_QUESTION_XML)
    source_intake_required_keys = load_required_source_question_keys(root / FIRST_SOURCE_QUESTION_XML)
    expected_packet = build_first_source_answer_packet(
        generated_items,
        source_questions,
        source_intake_required_keys,
        report,
    )
    if packet_path.exists():
        payload_text = packet_path.read_text(encoding="utf-8")
    else:
        payload_text = json.dumps(expected_packet, indent=2, sort_keys=True)
    expected_validation = validate_first_source_answer_payload(payload_text, expected_packet)
    loaded = read_json(validation_path)
    disk_validation = loaded.get("data") or {}
    safety_matches = (
        not bool(disk_validation.get("answer_body_stored"))
        and not bool(disk_validation.get("payload_stored"))
        and not bool(disk_validation.get("stores_filled_answer_bodies"))
        and not bool(disk_validation.get("creates_odoo_records"))
        and not bool(disk_validation.get("creates_source_intake"))
        and not bool(disk_validation.get("creates_source_profile"))
        and not bool(disk_validation.get("clears_owner_gates"))
        and not bool(disk_validation.get("calls_external_services"))
        and not bool(disk_validation.get("posts_journals"))
        and not bool(disk_validation.get("runs_model_calls"))
        and not bool(disk_validation.get("imports_source_rows"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_validation.get("validation_status") == expected_validation["validation_status"]
        and disk_validation.get("payload_hash") == expected_validation["payload_hash"]
        and disk_validation.get("item_name") == expected_validation["item_name"]
        and disk_validation.get("target_module") == expected_validation["target_module"]
        and disk_validation.get("blocking_gate") == expected_validation["blocking_gate"]
        and disk_validation.get("source_kind") == expected_validation["source_kind"]
        and int(disk_validation.get("expected_answer_key_count") or 0) == expected_validation["expected_answer_key_count"]
        and int(disk_validation.get("answered_key_count") or 0) == expected_validation["answered_key_count"]
        and int(disk_validation.get("missing_key_count") or 0) == expected_validation["missing_key_count"]
        and sorted(disk_validation.get("missing_keys") or []) == sorted(expected_validation["missing_keys"])
        and int(disk_validation.get("unknown_key_count") or 0) == expected_validation["unknown_key_count"]
        and sorted(disk_validation.get("unknown_keys") or []) == sorted(expected_validation["unknown_keys"])
        and int(disk_validation.get("source_intake_required_key_count") or 0) == expected_validation["source_intake_required_key_count"]
        and int(disk_validation.get("source_intake_answered_key_count") or 0) == expected_validation["source_intake_answered_key_count"]
        and int(disk_validation.get("source_intake_missing_key_count") or 0) == expected_validation["source_intake_missing_key_count"]
        and sorted(disk_validation.get("source_intake_missing_keys") or []) == sorted(expected_validation["source_intake_missing_keys"])
        and int(disk_validation.get("source_intake_direct_overlap_count") or 0) == expected_validation["source_intake_direct_overlap_count"]
        and sorted(disk_validation.get("source_intake_direct_overlap_keys") or []) == sorted(expected_validation["source_intake_direct_overlap_keys"])
        and bool(disk_validation.get("evidence_present")) == expected_validation["evidence_present"]
        and bool(disk_validation.get("owner_notes_present")) == expected_validation["owner_notes_present"]
        and bool(disk_validation.get("approval_phrase_present")) == expected_validation["approval_phrase_present"]
        and int(disk_validation.get("header_error_count") or 0) == expected_validation["header_error_count"]
        and sorted(disk_validation.get("header_errors") or []) == sorted(expected_validation["header_errors"])
        and bool(disk_validation.get("ready_for_source_answer_import")) == expected_validation["ready_for_source_answer_import"]
        and bool(disk_validation.get("ready_for_owner_approval_review")) == expected_validation["ready_for_owner_approval_review"]
        and not bool(disk_validation.get("ready_for_profile_creation"))
        and safety_matches
    )
    return {
        "path": str(validation_path),
        "packet_path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "generated": expected_validation,
        "disk": disk_validation,
    }


def add_first_source_answer_validation_gate(report: dict, root: Path) -> None:
    status = first_source_answer_validation_status(root, report)
    report["first_source_answer_validation"] = status
    disk = status["disk"] or {}
    generated = status["generated"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "first_source_answer_validation_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('validation_status') or 'none'}, "
            f"answered={disk.get('answered_key_count', 0)}/{generated.get('expected_answer_key_count', 0)}, "
            f"source_intake_answered={disk.get('source_intake_answered_key_count', 0)}/{generated.get('source_intake_required_key_count', 0)}, "
            f"evidence_present={disk.get('evidence_present')}, "
            f"approval_phrase_present={disk.get('approval_phrase_present')}, "
            f"source_ready={disk.get('ready_for_source_answer_import')}, "
            f"owner_review_ready={disk.get('ready_for_owner_approval_review')}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def _first_source_recommended_answer_packet_comparable(packet: dict) -> dict:
    comparable = dict(packet or {})
    comparable.pop("generated_at", None)
    return comparable


def _first_source_expected_packet(root: Path, report: dict) -> dict:
    generated_items = load_operator_evidence_items(root / OPERATOR_EVIDENCE_ITEM_XML)
    source_questions = load_first_source_questions(root / FIRST_SOURCE_QUESTION_XML)
    source_intake_required_keys = load_required_source_question_keys(root / FIRST_SOURCE_QUESTION_XML)
    return build_first_source_answer_packet(
        generated_items,
        source_questions,
        source_intake_required_keys,
        report,
    )


def first_source_recommended_answer_packet_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-first-source-recommended-answer-packet-latest.json"
    expected_packet = build_first_source_recommended_answer_packet(root)
    loaded = read_json(packet_path)
    disk_packet = loaded.get("data") or {}
    answer_template = disk_packet.get("answer_template") or {}
    answers = answer_template.get("answers") or {}
    answer_keys = sorted(answers)
    filled_answer_count = sum(1 for value in answers.values() if str(value or "").strip())
    evidence_present = bool(str(answer_template.get("evidence") or "").strip())
    owner_notes_present = bool(str(answer_template.get("owner_notes") or "").strip())
    source_payload = disk_packet.get("source_answer_import_payload") or {}
    source_answers = source_payload.get("answers") or []
    source_counts = source_payload.get("counts") or {}
    research_source_count = len(disk_packet.get("research_sources") or [])
    safety = disk_packet.get("safety") or {}
    safety_matches = (
        bool(safety.get("contains_recommended_answer_values"))
        and not bool(safety.get("contains_source_rows"))
        and not bool(safety.get("contains_customer_amounts"))
        and not bool(safety.get("stores_credentials"))
        and not bool(safety.get("creates_odoo_records"))
        and not bool(safety.get("creates_source_intake"))
        and not bool(safety.get("approves_source_intake"))
        and not bool(safety.get("creates_source_profile"))
        and not bool(safety.get("creates_mappings"))
        and not bool(safety.get("imports_files"))
        and not bool(safety.get("imports_source_rows"))
        and not bool(safety.get("confirms_batches"))
        and not bool(safety.get("publishes_reports"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("calls_external_services"))
        and not bool(safety.get("runs_model_calls"))
        and not bool(safety.get("production_ready"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and _first_source_recommended_answer_packet_comparable(disk_packet)
        == _first_source_recommended_answer_packet_comparable(expected_packet)
        and disk_packet.get("schema") == FIRST_SOURCE_RECOMMENDED_ANSWER_PACKET_SCHEMA
        and disk_packet.get("source_packet_path") == "docs/odoo-armenia-first-source-answer-packet-latest.json"
        and disk_packet.get("recommendation_status") == "source_intake_owner_review_only"
        and disk_packet.get("selected_source_family") == "armenian_software"
        and disk_packet.get("selected_import_mode") == "both"
        and int(disk_packet.get("answer_key_count") or 0) == 20
        and int(disk_packet.get("filled_answer_count") or 0) == 20
        and filled_answer_count == 20
        and len(answer_keys) == 20
        and answer_template.get("source_kind") == "operator_supplied"
        and evidence_present
        and owner_notes_present
        and source_payload.get("schema") == SOURCE_ANSWER_SCHEMA_VERSION
        and source_payload.get("source_family") == "armenian_software"
        and source_payload.get("import_mode") == "both"
        and int(source_counts.get("questions") or 0) == 14
        and int(source_counts.get("required_questions") or 0) == 13
        and int(source_counts.get("blocking_questions") or 0) == 13
        and int(source_counts.get("family_guidance_questions") or 0) >= 1
        and len(source_answers) == 14
        and int(disk_packet.get("source_intake_answer_count") or 0) == 14
        and int(disk_packet.get("source_intake_required_answer_count") or 0) == 13
        and bool(disk_packet.get("source_intake_payload_ready"))
        and research_source_count >= 4
        and safety_matches
    )
    return {
        "path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "filled_answer_count": filled_answer_count,
        "source_answer_count": len(source_answers),
        "source_required_answer_count": int(source_counts.get("required_questions") or 0),
        "research_source_count": research_source_count,
        "evidence_present": evidence_present,
        "owner_notes_present": owner_notes_present,
        "generated": expected_packet,
        "disk": disk_packet,
    }


def add_first_source_recommended_answer_packet_gate(report: dict, root: Path) -> None:
    status = first_source_recommended_answer_packet_status(root, report)
    report["first_source_recommended_answer_packet"] = status
    disk = status["disk"] or {}
    generated = status["generated"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "first_source_recommended_answer_packet_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('recommendation_status') or 'none'}, "
            f"answered={status.get('filled_answer_count', 0)}/{generated.get('answer_key_count', 0)}, "
            f"source_answers={status.get('source_answer_count', 0)}, "
            f"source_required={status.get('source_required_answer_count', 0)}, "
            f"research_sources={status.get('research_source_count', 0)}, "
            f"evidence={status.get('evidence_present')}, "
            f"owner_notes={status.get('owner_notes_present')}, "
            f"safety={status['safety_matches']}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def first_source_recommended_answer_validation_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-first-source-recommended-answer-packet-latest.json"
    validation_path = root / "docs" / "odoo-armenia-first-source-recommended-answer-validation-latest.json"
    expected_packet = _first_source_expected_packet(root, report)
    if packet_path.exists():
        payload_text = packet_path.read_text(encoding="utf-8")
    else:
        payload_text = json.dumps(expected_packet, indent=2, sort_keys=True)
    expected_validation = validate_first_source_answer_payload(payload_text, expected_packet)
    loaded = read_json(validation_path)
    disk_validation = loaded.get("data") or {}
    safety_matches = (
        not bool(disk_validation.get("answer_body_stored"))
        and not bool(disk_validation.get("payload_stored"))
        and not bool(disk_validation.get("stores_filled_answer_bodies"))
        and not bool(disk_validation.get("creates_odoo_records"))
        and not bool(disk_validation.get("creates_source_intake"))
        and not bool(disk_validation.get("creates_source_profile"))
        and not bool(disk_validation.get("clears_owner_gates"))
        and not bool(disk_validation.get("calls_external_services"))
        and not bool(disk_validation.get("posts_journals"))
        and not bool(disk_validation.get("runs_model_calls"))
        and not bool(disk_validation.get("imports_source_rows"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_validation.get("validation_status") == expected_validation["validation_status"]
        and disk_validation.get("payload_hash") == expected_validation["payload_hash"]
        and disk_validation.get("item_name") == expected_validation["item_name"]
        and disk_validation.get("target_module") == expected_validation["target_module"]
        and disk_validation.get("blocking_gate") == expected_validation["blocking_gate"]
        and disk_validation.get("source_kind") == expected_validation["source_kind"]
        and int(disk_validation.get("expected_answer_key_count") or 0) == expected_validation["expected_answer_key_count"]
        and int(disk_validation.get("answered_key_count") or 0) == expected_validation["answered_key_count"]
        and int(disk_validation.get("missing_key_count") or 0) == expected_validation["missing_key_count"]
        and sorted(disk_validation.get("missing_keys") or []) == sorted(expected_validation["missing_keys"])
        and int(disk_validation.get("unknown_key_count") or 0) == expected_validation["unknown_key_count"]
        and sorted(disk_validation.get("unknown_keys") or []) == sorted(expected_validation["unknown_keys"])
        and int(disk_validation.get("source_intake_required_key_count") or 0) == expected_validation["source_intake_required_key_count"]
        and int(disk_validation.get("source_intake_answered_key_count") or 0) == expected_validation["source_intake_answered_key_count"]
        and int(disk_validation.get("source_intake_missing_key_count") or 0) == expected_validation["source_intake_missing_key_count"]
        and sorted(disk_validation.get("source_intake_missing_keys") or []) == sorted(expected_validation["source_intake_missing_keys"])
        and int(disk_validation.get("source_intake_direct_overlap_count") or 0) == expected_validation["source_intake_direct_overlap_count"]
        and sorted(disk_validation.get("source_intake_direct_overlap_keys") or []) == sorted(expected_validation["source_intake_direct_overlap_keys"])
        and bool(disk_validation.get("evidence_present")) == expected_validation["evidence_present"]
        and bool(disk_validation.get("owner_notes_present")) == expected_validation["owner_notes_present"]
        and bool(disk_validation.get("approval_phrase_present")) == expected_validation["approval_phrase_present"]
        and int(disk_validation.get("header_error_count") or 0) == expected_validation["header_error_count"]
        and sorted(disk_validation.get("header_errors") or []) == sorted(expected_validation["header_errors"])
        and bool(disk_validation.get("ready_for_source_answer_import")) == expected_validation["ready_for_source_answer_import"]
        and bool(disk_validation.get("ready_for_owner_approval_review")) == expected_validation["ready_for_owner_approval_review"]
        and not bool(disk_validation.get("ready_for_profile_creation"))
        and safety_matches
    )
    ready_conditions = (
        disk_matches_shape
        and disk_validation.get("validation_status") == "ready_for_review"
        and int(disk_validation.get("answered_key_count") or 0) == expected_validation["expected_answer_key_count"]
        and int(disk_validation.get("source_intake_answered_key_count") or 0) == expected_validation["source_intake_required_key_count"]
        and bool(disk_validation.get("evidence_present"))
        and bool(disk_validation.get("owner_notes_present"))
        and bool(disk_validation.get("approval_phrase_present"))
        and bool(disk_validation.get("ready_for_source_answer_import"))
        and bool(disk_validation.get("ready_for_owner_approval_review"))
        and not bool(disk_validation.get("ready_for_profile_creation"))
        and safety_matches
    )
    return {
        "path": str(validation_path),
        "packet_path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "ready_conditions": bool(ready_conditions),
        "safety_matches": bool(safety_matches),
        "generated": expected_validation,
        "disk": disk_validation,
    }


def add_first_source_recommended_answer_validation_gate(report: dict, root: Path) -> None:
    status = first_source_recommended_answer_validation_status(root, report)
    report["first_source_recommended_answer_validation"] = status
    disk = status["disk"] or {}
    generated = status["generated"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["ready_conditions"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "first_source_recommended_answer_validation_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('validation_status') or 'none'}, "
            f"answered={disk.get('answered_key_count', 0)}/{generated.get('expected_answer_key_count', 0)}, "
            f"source_intake_answered={disk.get('source_intake_answered_key_count', 0)}/{generated.get('source_intake_required_key_count', 0)}, "
            f"evidence_present={disk.get('evidence_present')}, "
            f"approval_phrase_present={disk.get('approval_phrase_present')}, "
            f"source_ready={disk.get('ready_for_source_answer_import')}, "
            f"owner_review_ready={disk.get('ready_for_owner_approval_review')}, "
            f"profile_ready={disk.get('ready_for_profile_creation')}, "
            f"safety={status['safety_matches']}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def ai_copilot_path_answer_packet_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-ai-copilot-path-answer-packet-latest.json"
    generated_packet = build_ai_copilot_path_answer_packet(report)
    loaded = read_json(packet_path)
    disk_packet = loaded.get("data") or {}
    generated_question_keys = [question.get("key") for question in generated_packet.get("questions", [])]
    disk_question_keys = [question.get("key") for question in disk_packet.get("questions", [])]
    generated_answer_keys = sorted((generated_packet.get("answer_template") or {}).get("answers") or {})
    disk_answer_keys = sorted((disk_packet.get("answer_template") or {}).get("answers") or {})
    filled_answer_count = 0
    answer_template = disk_packet.get("answer_template") or {}
    for value in (answer_template.get("answers") or {}).values():
        if str(value or "").strip():
            filled_answer_count += 1
    if str(answer_template.get("evidence") or "").strip():
        filled_answer_count += 1
    if str(answer_template.get("owner_notes") or "").strip():
        filled_answer_count += 1
    disk_safety = disk_packet.get("safety") or {}
    disk_live = disk_packet.get("live_evidence") or {}
    generated_live = generated_packet.get("live_evidence") or {}
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_packet.get("decision_id") == generated_packet["decision_id"]
        and disk_packet.get("title") == generated_packet["title"]
        and disk_packet.get("source_kind") == "operator_supplied"
        and disk_packet.get("recommended_default") == generated_packet["recommended_default"]
        and sorted(disk_packet.get("blocking_gates") or []) == sorted(generated_packet.get("blocking_gates") or [])
        and sorted(disk_packet.get("gate_names") or []) == sorted(generated_packet.get("gate_names") or [])
        and int(disk_packet.get("answer_key_count") or 0) == generated_packet["answer_key_count"]
        and disk_question_keys == generated_question_keys
        and disk_answer_keys == generated_answer_keys
        and int(disk_packet.get("filled_answer_count") or 0) == 0
        and filled_answer_count == 0
        and not bool(disk_packet.get("answer_body_filled"))
        and disk_live.get("decision_board_summary") == generated_live.get("decision_board_summary")
        and bool(disk_safety.get("read_only"))
        and bool(disk_safety.get("blank_template"))
        and not bool(disk_safety.get("stores_filled_answer_bodies"))
        and not bool(disk_safety.get("creates_odoo_records"))
        and not bool(disk_safety.get("clears_owner_gates"))
        and not bool(disk_safety.get("approves_ai_provider_policy"))
        and not bool(disk_safety.get("activates_ai_provider"))
        and not bool(disk_safety.get("stores_credentials"))
        and not bool(disk_safety.get("calls_odoo_enterprise_ai"))
        and not bool(disk_safety.get("calls_open_source_models"))
        and not bool(disk_safety.get("calls_external_services"))
        and not bool(disk_safety.get("runs_model_calls"))
        and not bool(disk_safety.get("crawls_sources"))
        and not bool(disk_safety.get("indexes_sources"))
        and not bool(disk_safety.get("creates_rag_snippets"))
        and not bool(disk_safety.get("posts_journals"))
        and not bool(disk_safety.get("files_submissions"))
    )
    return {
        "path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "filled_answer_count": filled_answer_count,
        "generated": generated_packet,
        "disk": disk_packet,
    }


def add_ai_copilot_path_answer_packet_gate(report: dict, root: Path) -> None:
    status = ai_copilot_path_answer_packet_status(root, report)
    report["ai_copilot_path_answer_packet"] = status
    generated = status["generated"]
    disk = status["disk"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "ai_copilot_path_answer_packet_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"answer_keys={generated.get('answer_key_count', 0)}, "
            f"blocking_gates={len(generated.get('blocking_gates') or [])}, "
            f"filled_answers={status.get('filled_answer_count', 0)}, "
            f"source_kind={disk.get('source_kind') or 'none'}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def ai_copilot_path_answer_validation_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-ai-copilot-path-answer-packet-latest.json"
    validation_path = root / "docs" / "odoo-armenia-ai-copilot-path-answer-validation-latest.json"
    expected_packet = build_ai_copilot_path_answer_packet(report)
    if packet_path.exists():
        payload_text = packet_path.read_text(encoding="utf-8")
    else:
        payload_text = json.dumps(expected_packet, indent=2, sort_keys=True)
    expected_validation = validate_ai_copilot_path_answer_payload(payload_text, expected_packet)
    loaded = read_json(validation_path)
    disk_validation = loaded.get("data") or {}
    safety_matches = (
        not bool(disk_validation.get("answer_body_stored"))
        and not bool(disk_validation.get("payload_stored"))
        and not bool(disk_validation.get("stores_filled_answer_bodies"))
        and not bool(disk_validation.get("creates_odoo_records"))
        and not bool(disk_validation.get("clears_owner_gates"))
        and not bool(disk_validation.get("approves_ai_provider_policy"))
        and not bool(disk_validation.get("activates_ai_provider"))
        and not bool(disk_validation.get("stores_credentials"))
        and not bool(disk_validation.get("calls_odoo_enterprise_ai"))
        and not bool(disk_validation.get("calls_open_source_models"))
        and not bool(disk_validation.get("calls_external_services"))
        and not bool(disk_validation.get("runs_model_calls"))
        and not bool(disk_validation.get("crawls_sources"))
        and not bool(disk_validation.get("indexes_sources"))
        and not bool(disk_validation.get("creates_rag_snippets"))
        and not bool(disk_validation.get("posts_journals"))
        and not bool(disk_validation.get("files_submissions"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_validation.get("validation_status") == expected_validation["validation_status"]
        and disk_validation.get("payload_hash") == expected_validation["payload_hash"]
        and disk_validation.get("decision_id") == expected_validation["decision_id"]
        and disk_validation.get("title") == expected_validation["title"]
        and disk_validation.get("source_kind") == expected_validation["source_kind"]
        and sorted(disk_validation.get("blocking_gates") or []) == sorted(expected_validation.get("blocking_gates") or [])
        and int(disk_validation.get("expected_answer_key_count") or 0) == expected_validation["expected_answer_key_count"]
        and int(disk_validation.get("answered_key_count") or 0) == expected_validation["answered_key_count"]
        and int(disk_validation.get("missing_key_count") or 0) == expected_validation["missing_key_count"]
        and sorted(disk_validation.get("missing_keys") or []) == sorted(expected_validation["missing_keys"])
        and int(disk_validation.get("unknown_key_count") or 0) == expected_validation["unknown_key_count"]
        and sorted(disk_validation.get("unknown_keys") or []) == sorted(expected_validation["unknown_keys"])
        and int(disk_validation.get("enterprise_bridge_required_key_count") or 0) == expected_validation["enterprise_bridge_required_key_count"]
        and int(disk_validation.get("enterprise_bridge_answered_key_count") or 0) == expected_validation["enterprise_bridge_answered_key_count"]
        and int(disk_validation.get("enterprise_bridge_missing_key_count") or 0) == expected_validation["enterprise_bridge_missing_key_count"]
        and sorted(disk_validation.get("enterprise_bridge_missing_keys") or []) == sorted(expected_validation["enterprise_bridge_missing_keys"])
        and int(disk_validation.get("community_rag_required_key_count") or 0) == expected_validation["community_rag_required_key_count"]
        and int(disk_validation.get("community_rag_answered_key_count") or 0) == expected_validation["community_rag_answered_key_count"]
        and int(disk_validation.get("community_rag_missing_key_count") or 0) == expected_validation["community_rag_missing_key_count"]
        and sorted(disk_validation.get("community_rag_missing_keys") or []) == sorted(expected_validation["community_rag_missing_keys"])
        and bool(disk_validation.get("enterprise_decision_present")) == expected_validation["enterprise_decision_present"]
        and bool(disk_validation.get("primary_path_present")) == expected_validation["primary_path_present"]
        and bool(disk_validation.get("credential_policy_present")) == expected_validation["credential_policy_present"]
        and int(disk_validation.get("fallback_model_count") or 0) == expected_validation["fallback_model_count"]
        and bool(disk_validation.get("evidence_present")) == expected_validation["evidence_present"]
        and bool(disk_validation.get("owner_notes_present")) == expected_validation["owner_notes_present"]
        and bool(disk_validation.get("approval_status_present")) == expected_validation["approval_status_present"]
        and int(disk_validation.get("header_error_count") or 0) == expected_validation["header_error_count"]
        and sorted(disk_validation.get("header_errors") or []) == sorted(expected_validation["header_errors"])
        and bool(disk_validation.get("ready_for_owner_provider_review")) == expected_validation["ready_for_owner_provider_review"]
        and bool(disk_validation.get("ready_for_enterprise_bridge_review")) == expected_validation["ready_for_enterprise_bridge_review"]
        and bool(disk_validation.get("ready_for_community_rag_fallback_review")) == expected_validation["ready_for_community_rag_fallback_review"]
        and bool(disk_validation.get("ready_for_ai_provider_activation_review")) == expected_validation["ready_for_ai_provider_activation_review"]
        and not bool(disk_validation.get("ready_for_production_use"))
        and safety_matches
    )
    return {
        "path": str(validation_path),
        "packet_path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "generated": expected_validation,
        "disk": disk_validation,
    }


def add_ai_copilot_path_answer_validation_gate(report: dict, root: Path) -> None:
    status = ai_copilot_path_answer_validation_status(root, report)
    report["ai_copilot_path_answer_validation"] = status
    disk = status["disk"] or {}
    generated = status["generated"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "ai_copilot_path_answer_validation_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('validation_status') or 'none'}, "
            f"answered={disk.get('answered_key_count', 0)}/{generated.get('expected_answer_key_count', 0)}, "
            f"enterprise_answered={disk.get('enterprise_bridge_answered_key_count', 0)}/{generated.get('enterprise_bridge_required_key_count', 0)}, "
            f"community_answered={disk.get('community_rag_answered_key_count', 0)}/{generated.get('community_rag_required_key_count', 0)}, "
            f"fallback_models={disk.get('fallback_model_count', 0)}/2, "
            f"evidence_present={disk.get('evidence_present')}, "
            f"owner_provider_ready={disk.get('ready_for_owner_provider_review')}, "
            f"enterprise_ready={disk.get('ready_for_enterprise_bridge_review')}, "
            f"community_ready={disk.get('ready_for_community_rag_fallback_review')}, "
            f"activation_ready={disk.get('ready_for_ai_provider_activation_review')}, "
            f"production_ready={disk.get('ready_for_production_use')}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def ai_copilot_path_recommended_answer_packet_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-ai-copilot-path-recommended-answer-packet-latest.json"
    expected_packet = build_ai_copilot_path_answer_packet(report)
    expected_keys = [question.get("key") for question in expected_packet.get("questions", [])]
    loaded = read_json(packet_path)
    disk_packet = loaded.get("data") or {}
    answer_template = disk_packet.get("answer_template") or {}
    answers = answer_template.get("answers") or {}
    answer_keys = sorted(answers)
    filled_answer_count = sum(1 for value in answers.values() if str(value or "").strip())
    safety = disk_packet.get("safety") or {}
    evidence_present = bool(str(disk_packet.get("evidence") or answer_template.get("evidence") or "").strip())
    owner_notes_present = bool(str(disk_packet.get("owner_notes") or answer_template.get("owner_notes") or "").strip())
    research_source_count = len(disk_packet.get("research_sources") or [])
    safety_matches = (
        bool(safety.get("contains_recommended_answer_values"))
        and not bool(safety.get("stores_real_credentials"))
        and not bool(safety.get("stores_credentials"))
        and not bool(safety.get("creates_odoo_records"))
        and not bool(safety.get("clears_owner_gates"))
        and not bool(safety.get("approves_ai_provider_policy"))
        and not bool(safety.get("activates_ai_provider"))
        and not bool(safety.get("calls_odoo_enterprise_ai"))
        and not bool(safety.get("calls_open_source_models"))
        and not bool(safety.get("calls_external_services"))
        and not bool(safety.get("runs_model_calls"))
        and not bool(safety.get("approves_rag_sources"))
        and not bool(safety.get("crawls_sources"))
        and not bool(safety.get("indexes_sources"))
        and not bool(safety.get("creates_rag_snippets"))
        and not bool(safety.get("stores_source_content"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("files_submissions"))
        and not bool(safety.get("production_ready"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_packet.get("schema") == AI_COPILOT_PATH_RECOMMENDED_ANSWER_PACKET_SCHEMA
        and disk_packet.get("source_packet_path") == "docs/odoo-armenia-ai-copilot-path-answer-packet-latest.json"
        and disk_packet.get("decision_id") == expected_packet["decision_id"]
        and disk_packet.get("title") == expected_packet["title"]
        and disk_packet.get("recommendation_status") == "community_rag_review_provider_activation_blocked"
        and int(disk_packet.get("answer_key_count") or 0) == len(expected_keys)
        and int(disk_packet.get("filled_answer_count") or 0) == len(expected_keys)
        and filled_answer_count == len(expected_keys)
        and answer_keys == sorted(expected_keys)
        and answer_template.get("decision_id") == expected_packet["decision_id"]
        and answer_template.get("title") == expected_packet["title"]
        and answer_template.get("source_kind") == expected_packet["source_kind"]
        and sorted(answer_template.get("blocking_gates") or []) == sorted(expected_packet.get("blocking_gates") or [])
        and evidence_present
        and owner_notes_present
        and research_source_count >= 6
        and str(answers.get("primary_copilot_path") or "").startswith("community_rag")
        and answers.get("fallback_embedding_model") == "Metric-AI/armenian-text-embeddings-2-base"
        and answers.get("fallback_generation_model") == "Tweeties/tweety-7b-armenian-v24a"
        and answers.get("approval_status") == "development_review_only_provider_activation_blocked"
        and safety_matches
    )
    return {
        "path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "filled_answer_count": filled_answer_count,
        "research_source_count": research_source_count,
        "evidence_present": evidence_present,
        "owner_notes_present": owner_notes_present,
        "generated": expected_packet,
        "disk": disk_packet,
    }


def add_ai_copilot_path_recommended_answer_packet_gate(report: dict, root: Path) -> None:
    status = ai_copilot_path_recommended_answer_packet_status(root, report)
    report["ai_copilot_path_recommended_answer_packet"] = status
    generated = status["generated"] or {}
    disk = status["disk"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "ai_copilot_path_recommended_answer_packet_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('recommendation_status') or 'none'}, "
            f"answered={status.get('filled_answer_count', 0)}/{generated.get('answer_key_count', 0)}, "
            f"research_sources={status.get('research_source_count', 0)}, "
            f"evidence={status.get('evidence_present')}, "
            f"owner_notes={status.get('owner_notes_present')}, "
            f"safety={status['safety_matches']}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def ai_copilot_path_recommended_answer_validation_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-ai-copilot-path-recommended-answer-packet-latest.json"
    validation_path = root / "docs" / "odoo-armenia-ai-copilot-path-recommended-answer-validation-latest.json"
    expected_packet = build_ai_copilot_path_answer_packet(report)
    if packet_path.exists():
        payload_text = packet_path.read_text(encoding="utf-8")
    else:
        payload_text = json.dumps(expected_packet, indent=2, sort_keys=True)
    expected_validation = validate_ai_copilot_path_answer_payload(payload_text, expected_packet)
    loaded = read_json(validation_path)
    disk_validation = loaded.get("data") or {}
    safety_matches = (
        not bool(disk_validation.get("answer_body_stored"))
        and not bool(disk_validation.get("payload_stored"))
        and not bool(disk_validation.get("stores_filled_answer_bodies"))
        and not bool(disk_validation.get("creates_odoo_records"))
        and not bool(disk_validation.get("clears_owner_gates"))
        and not bool(disk_validation.get("approves_ai_provider_policy"))
        and not bool(disk_validation.get("activates_ai_provider"))
        and not bool(disk_validation.get("stores_credentials"))
        and not bool(disk_validation.get("calls_odoo_enterprise_ai"))
        and not bool(disk_validation.get("calls_open_source_models"))
        and not bool(disk_validation.get("calls_external_services"))
        and not bool(disk_validation.get("runs_model_calls"))
        and not bool(disk_validation.get("crawls_sources"))
        and not bool(disk_validation.get("indexes_sources"))
        and not bool(disk_validation.get("creates_rag_snippets"))
        and not bool(disk_validation.get("posts_journals"))
        and not bool(disk_validation.get("files_submissions"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_validation.get("validation_status") == expected_validation["validation_status"]
        and disk_validation.get("payload_hash") == expected_validation["payload_hash"]
        and disk_validation.get("decision_id") == expected_validation["decision_id"]
        and disk_validation.get("title") == expected_validation["title"]
        and disk_validation.get("source_kind") == expected_validation["source_kind"]
        and sorted(disk_validation.get("blocking_gates") or []) == sorted(expected_validation.get("blocking_gates") or [])
        and int(disk_validation.get("expected_answer_key_count") or 0) == expected_validation["expected_answer_key_count"]
        and int(disk_validation.get("answered_key_count") or 0) == expected_validation["answered_key_count"]
        and int(disk_validation.get("missing_key_count") or 0) == expected_validation["missing_key_count"]
        and sorted(disk_validation.get("missing_keys") or []) == sorted(expected_validation["missing_keys"])
        and int(disk_validation.get("unknown_key_count") or 0) == expected_validation["unknown_key_count"]
        and sorted(disk_validation.get("unknown_keys") or []) == sorted(expected_validation["unknown_keys"])
        and int(disk_validation.get("enterprise_bridge_answered_key_count") or 0) == expected_validation["enterprise_bridge_answered_key_count"]
        and int(disk_validation.get("community_rag_answered_key_count") or 0) == expected_validation["community_rag_answered_key_count"]
        and int(disk_validation.get("fallback_model_count") or 0) == expected_validation["fallback_model_count"]
        and bool(disk_validation.get("evidence_present")) == expected_validation["evidence_present"]
        and bool(disk_validation.get("owner_notes_present")) == expected_validation["owner_notes_present"]
        and bool(disk_validation.get("approval_status_present")) == expected_validation["approval_status_present"]
        and bool(disk_validation.get("approval_status_allows_activation")) == expected_validation.get("approval_status_allows_activation")
        and bool(disk_validation.get("ready_for_owner_provider_review")) == expected_validation["ready_for_owner_provider_review"]
        and bool(disk_validation.get("ready_for_community_rag_fallback_review")) == expected_validation["ready_for_community_rag_fallback_review"]
        and bool(disk_validation.get("ready_for_ai_provider_activation_review")) == expected_validation["ready_for_ai_provider_activation_review"]
        and not bool(disk_validation.get("ready_for_production_use"))
        and safety_matches
    )
    ready_conditions = (
        disk_matches_shape
        and disk_validation.get("validation_status") == "ready_for_review"
        and int(disk_validation.get("answered_key_count") or 0) == expected_validation["expected_answer_key_count"]
        and int(disk_validation.get("community_rag_answered_key_count") or 0) == expected_validation["community_rag_required_key_count"]
        and int(disk_validation.get("fallback_model_count") or 0) == 2
        and bool(disk_validation.get("evidence_present"))
        and bool(disk_validation.get("owner_notes_present"))
        and bool(disk_validation.get("ready_for_owner_provider_review"))
        and bool(disk_validation.get("ready_for_community_rag_fallback_review"))
        and not bool(disk_validation.get("approval_status_allows_activation"))
        and not bool(disk_validation.get("ready_for_ai_provider_activation_review"))
        and not bool(disk_validation.get("ready_for_production_use"))
        and safety_matches
    )
    return {
        "path": str(validation_path),
        "packet_path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "ready_conditions": bool(ready_conditions),
        "safety_matches": bool(safety_matches),
        "generated": expected_validation,
        "disk": disk_validation,
    }


def add_ai_copilot_path_recommended_answer_validation_gate(report: dict, root: Path) -> None:
    status = ai_copilot_path_recommended_answer_validation_status(root, report)
    report["ai_copilot_path_recommended_answer_validation"] = status
    disk = status["disk"] or {}
    generated = status["generated"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["ready_conditions"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "ai_copilot_path_recommended_answer_validation_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('validation_status') or 'none'}, "
            f"answered={disk.get('answered_key_count', 0)}/{generated.get('expected_answer_key_count', 0)}, "
            f"community_answered={disk.get('community_rag_answered_key_count', 0)}/{generated.get('community_rag_required_key_count', 0)}, "
            f"fallback_models={disk.get('fallback_model_count', 0)}/2, "
            f"owner_provider_ready={disk.get('ready_for_owner_provider_review')}, "
            f"community_ready={disk.get('ready_for_community_rag_fallback_review')}, "
            f"activation_allowed={disk.get('approval_status_allows_activation')}, "
            f"activation_ready={disk.get('ready_for_ai_provider_activation_review')}, "
            f"production_ready={disk.get('ready_for_production_use')}, "
            f"safety={status['safety_matches']}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def ai_hf_model_catalog_status(root: Path) -> dict:
    catalog_path = root / "docs" / "odoo-armenia-ai-hf-model-catalog-latest.json"
    expected = build_ai_hf_model_catalog(root, live_check=False)
    loaded = read_json(catalog_path)
    disk = loaded.get("data") or {}
    summary = disk.get("summary") or {}
    safety = disk.get("safety") or {}
    models = disk.get("models") or []
    required_model_ids = list(AI_HF_REQUIRED_MODEL_IDS)
    required_models = [model for model in models if model.get("model_id") in required_model_ids]
    required_models_blocked = (
        len(required_models) == len(required_model_ids)
        and all(bool(model.get("all_seeded_backends_blocked")) for model in required_models)
    )
    safety_matches = (
        bool(safety.get("metadata_only"))
        and not bool(safety.get("downloads_model_files"))
        and not bool(safety.get("calls_inference_api"))
        and not bool(safety.get("runs_model_calls"))
        and not bool(safety.get("reads_credentials"))
        and not bool(safety.get("stores_credentials"))
        and not bool(safety.get("activates_ai_backends"))
        and not bool(safety.get("approves_ai_provider_policy"))
        and not bool(safety.get("creates_odoo_records"))
        and not bool(safety.get("writes_odoo_database"))
        and not bool(safety.get("crawls_sources"))
        and not bool(safety.get("indexes_sources"))
        and not bool(safety.get("creates_rag_snippets"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("files_submissions"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk.get("schema") == AI_HF_MODEL_CATALOG_SCHEMA_VERSION
        and (disk.get("sources") or {}).get("backend_xml") == (expected.get("sources") or {}).get("backend_xml")
        and summary.get("required_model_ids") == required_model_ids
        and sorted(summary.get("required_model_ids_present") or []) == sorted(required_model_ids)
        and not summary.get("required_model_ids_missing")
        and int(summary.get("unsafe_backend_count") or 0) == 0
        and int(summary.get("network_enabled_count") or 0) == 0
        and int(summary.get("model_calls_enabled_count") or 0) == 0
        and int(summary.get("approved_backend_count") or 0) == 0
        and bool(summary.get("embedding_candidate_present"))
        and bool(summary.get("generation_candidate_present"))
        and required_models_blocked
        and safety_matches
    )
    return {
        "path": str(catalog_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "required_models_blocked": bool(required_models_blocked),
        "generated": expected,
        "disk": disk,
    }


def add_ai_hf_model_catalog_gate(report: dict, root: Path) -> None:
    status = ai_hf_model_catalog_status(root)
    report["ai_hf_model_catalog"] = status
    disk = status["disk"] or {}
    summary = disk.get("summary") or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "ai_hf_model_catalog_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('catalog_status') or 'none'}, "
            f"required_present={len(summary.get('required_model_ids_present') or [])}/{len(AI_HF_REQUIRED_MODEL_IDS)}, "
            f"live_verified={summary.get('required_model_ids_live_found_count', 0)}/{len(AI_HF_REQUIRED_MODEL_IDS)}, "
            f"live_check={summary.get('live_check_performed')}, "
            f"unsafe_backends={summary.get('unsafe_backend_count', 0)}, "
            f"network_enabled={summary.get('network_enabled_count', 0)}, "
            f"model_calls_enabled={summary.get('model_calls_enabled_count', 0)}, "
            f"safety={status['safety_matches']}, path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def _ai_bridge_fallback_catalog_comparable(catalog: dict) -> dict:
    comparable = dict(catalog or {})
    comparable.pop("generated_at", None)
    return comparable


def ai_bridge_fallback_catalog_status(root: Path) -> dict:
    catalog_path = root / "docs" / "odoo-armenia-ai-bridge-fallback-catalog-latest.json"
    expected = build_ai_bridge_fallback_catalog(root)
    loaded = read_json(catalog_path)
    disk = loaded.get("data") or {}
    summary = disk.get("summary") or {}
    safety = disk.get("safety") or {}
    code_evidence = disk.get("code_evidence") or {}
    safety_matches = (
        bool(safety.get("filesystem_only"))
        and not bool(safety.get("calls_odoo_enterprise_ai"))
        and not bool(safety.get("calls_open_source_models"))
        and not bool(safety.get("calls_huggingface_inference"))
        and not bool(safety.get("calls_local_model_server"))
        and not bool(safety.get("reads_credentials"))
        and not bool(safety.get("stores_credentials"))
        and not bool(safety.get("activates_ai_provider"))
        and not bool(safety.get("approves_ai_provider_policy"))
        and not bool(safety.get("approves_sources"))
        and not bool(safety.get("crawls_sources"))
        and not bool(safety.get("indexes_sources"))
        and not bool(safety.get("creates_rag_snippets"))
        and not bool(safety.get("creates_odoo_records"))
        and not bool(safety.get("writes_odoo_database"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("files_submissions"))
        and not bool(safety.get("mutates_accounting_records"))
        and not bool(safety.get("enables_tool_execution"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and _ai_bridge_fallback_catalog_comparable(disk)
        == _ai_bridge_fallback_catalog_comparable(expected)
    )
    ready = (
        disk.get("schema") == AI_BRIDGE_FALLBACK_CATALOG_SCHEMA_VERSION
        and disk.get("catalog_status") == "pass"
        and bool(summary.get("enterprise_backend_present"))
        and bool(summary.get("ate2_embedding_backend_present"))
        and bool(summary.get("armenian_generation_backend_present"))
        and int(summary.get("unsafe_backend_count") or 0) == 0
        and int(summary.get("network_enabled_count") or 0) == 0
        and int(summary.get("model_calls_enabled_count") or 0) == 0
        and int(summary.get("approved_backend_count") or 0) == 0
        and len(summary.get("required_source_domains_present") or []) == len(summary.get("required_source_domains") or [])
        and not summary.get("required_source_domains_missing")
        and int(summary.get("source_policy_unsafe_count") or 0) == 0
        and int(summary.get("approval_packet_unsafe_count") or 0) == 0
        and "hybrid_review" in (summary.get("seeded_provider_kinds") or [])
        and not summary.get("missing_path_answer_keys")
        and bool(summary.get("code_ready"))
        and bool(code_evidence.get("enterprise_proxy_tools_disabled"))
        and bool(code_evidence.get("enterprise_proxy_sources_restricted"))
        and bool(code_evidence.get("test_asserts_tools_disabled"))
        and bool(code_evidence.get("test_asserts_sources_restricted"))
        and safety_matches
        and disk_matches_shape
    )
    return {
        "path": str(catalog_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "ready": bool(ready),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "generated": expected,
        "disk": disk,
        "disk_summary": summary,
    }


def add_ai_bridge_fallback_catalog_gate(report: dict, root: Path) -> None:
    status = ai_bridge_fallback_catalog_status(root)
    report["ai_bridge_fallback_catalog"] = status
    disk = status["disk"] or {}
    summary = status["disk_summary"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["ready"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "ai_bridge_fallback_catalog_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"schema={disk.get('schema') or 'none'}, status={disk.get('catalog_status') or 'none'}, "
            f"enterprise={summary.get('enterprise_backend_present')}, "
            f"ate2={summary.get('ate2_embedding_backend_present')}, "
            f"generation={summary.get('armenian_generation_backend_present')}, "
            f"sources={len(summary.get('required_source_domains_present') or [])}/{len(summary.get('required_source_domains') or [])}, "
            f"unsafe_backends={summary.get('unsafe_backend_count', 0)}, "
            f"unsafe_sources={summary.get('source_policy_unsafe_count', 0)}, "
            f"unsafe_packets={summary.get('approval_packet_unsafe_count', 0)}, "
            f"code_ready={summary.get('code_ready')}, safety={status['safety_matches']}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def _ai_copilot_path_review_package_comparable(package: dict) -> dict:
    comparable = dict(package or {})
    comparable.pop("generated_at", None)
    return comparable


def ai_copilot_path_review_package_status(root: Path) -> dict:
    package_path = root / "docs" / "odoo-armenia-ai-copilot-path-review-package-latest.json"
    generated = build_ai_copilot_path_review_package(root)
    loaded = read_json(package_path)
    disk = loaded.get("data") or {}
    summary = disk.get("summary") or {}
    safety = disk.get("safety") or {}
    gates = disk.get("gates") or {}
    safety_matches = (
        bool(safety.get("read_only"))
        and bool(safety.get("filesystem_only"))
        and not bool(safety.get("calls_odoo_enterprise_ai"))
        and not bool(safety.get("calls_open_source_models"))
        and not bool(safety.get("calls_huggingface_inference"))
        and not bool(safety.get("calls_local_model_server"))
        and not bool(safety.get("calls_external_services"))
        and not bool(safety.get("reads_credentials"))
        and not bool(safety.get("stores_credentials"))
        and not bool(safety.get("stores_filled_answer_bodies"))
        and not bool(safety.get("approves_ai_provider_policy"))
        and not bool(safety.get("activates_ai_provider"))
        and not bool(safety.get("approves_sources"))
        and not bool(safety.get("crawls_sources"))
        and not bool(safety.get("indexes_sources"))
        and not bool(safety.get("creates_rag_snippets"))
        and not bool(safety.get("creates_odoo_records"))
        and not bool(safety.get("writes_odoo_database"))
        and not bool(safety.get("database_mutation"))
        and not bool(safety.get("mutates_accounting_records"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("files_submissions"))
        and not bool(safety.get("enables_tool_execution"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and _ai_copilot_path_review_package_comparable(disk)
        == _ai_copilot_path_review_package_comparable(generated)
    )
    ready = (
        disk.get("schema") == AI_COPILOT_PATH_REVIEW_PACKAGE_SCHEMA_VERSION
        and disk.get("review_status") == "pass"
        and disk.get("production_status") == "blocked_pending_owner_provider_ai_path_and_source_policy"
        and int(summary.get("choice_count") or 0) == 3
        and int(summary.get("seeded_choice_count") or 0) == 3
        and int(summary.get("activation_ready_choice_count") or 0) == 0
        and bool(summary.get("enterprise_backend_present"))
        and bool(summary.get("ate2_embedding_backend_present"))
        and bool(summary.get("armenian_generation_backend_present"))
        and int(summary.get("required_models_present_count") or 0) == int(summary.get("required_model_count") or 0)
        and int(summary.get("required_models_live_found_count") or 0) == int(summary.get("required_model_count") or 0)
        and int(summary.get("required_source_present_count") or 0) == int(summary.get("required_source_count") or 0)
        and summary.get("validation_status") == "missing_answers"
        and int(summary.get("answered_key_count") or 0) == 0
        and int(summary.get("expected_answer_key_count") or 0) == 8
        and int(summary.get("enterprise_bridge_answered_key_count") or 0) == 0
        and int(summary.get("enterprise_bridge_required_key_count") or 0) == 6
        and int(summary.get("community_rag_answered_key_count") or 0) == 0
        and int(summary.get("community_rag_required_key_count") or 0) == 5
        and int(summary.get("fallback_model_count") or 0) == 0
        and not bool(summary.get("activation_review_ready"))
        and int(summary.get("production_blocker_count") or 0) == 7
        and int(summary.get("unsafe_backend_count") or 0) == 0
        and int(summary.get("network_enabled_count") or 0) == 0
        and int(summary.get("model_calls_enabled_count") or 0) == 0
        and int(summary.get("source_policy_unsafe_count") or 0) == 0
        and all(status == "pass" for status in gates.values())
        and safety_matches
        and disk_matches_shape
    )
    return {
        "path": str(package_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "ready": bool(ready),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "generated": generated,
        "disk": disk,
        "disk_summary": summary,
    }


def add_ai_copilot_path_review_package_gate(report: dict, root: Path) -> None:
    status = ai_copilot_path_review_package_status(root)
    report["ai_copilot_path_review_package"] = status
    disk = status["disk"] or {}
    summary = status["disk_summary"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["ready"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "ai_copilot_path_review_package_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"schema={disk.get('schema') or 'none'}, review={disk.get('review_status') or 'none'}, "
            f"production={disk.get('production_status') or 'none'}, "
            f"choices={summary.get('seeded_choice_count', 0)}/{summary.get('choice_count', 0)}, "
            f"activation_ready={summary.get('activation_ready_choice_count', 0)}, "
            f"enterprise={summary.get('enterprise_backend_present')}, "
            f"ate2={summary.get('ate2_embedding_backend_present')}, "
            f"generation={summary.get('armenian_generation_backend_present')}, "
            f"models={summary.get('required_models_live_found_count', 0)}/{summary.get('required_model_count', 0)}, "
            f"sources={summary.get('required_source_present_count', 0)}/{summary.get('required_source_count', 0)}, "
            f"answers={summary.get('answered_key_count', 0)}/{summary.get('expected_answer_key_count', 0)}, "
            f"enterprise_answers={summary.get('enterprise_bridge_answered_key_count', 0)}/{summary.get('enterprise_bridge_required_key_count', 0)}, "
            f"community_answers={summary.get('community_rag_answered_key_count', 0)}/{summary.get('community_rag_required_key_count', 0)}, "
            f"fallback_models={summary.get('fallback_model_count', 0)}/2, "
            f"blockers={summary.get('production_blocker_count', 0)}, safety={status['safety_matches']}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def add_odoo_release_channel_gate(report: dict, root: Path) -> None:
    status = odoo_release_channel_status(root)
    report["odoo_release_channel"] = status
    disk = status["disk"] or {}
    summary = disk.get("summary") or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "odoo_upstream_release_channel_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('release_channel_status') or 'none'}, "
            f"tracked={summary.get('tracked_community_branch') or 'none'}, "
            f"synced={summary.get('tracked_branch_synced')}, "
            f"latest_release_note={summary.get('latest_release_note_version') or 'none'}, "
            f"latest_saas={summary.get('latest_saas_branch') or 'none'}, "
            f"saas_watch={summary.get('saas_watch_required')}, "
            f"source_docs={summary.get('source_docs_confirm_community_source')}, "
            f"safety={status['safety_matches']}, path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def add_reference_localization_catalog_gate(report: dict, root: Path) -> None:
    status = reference_localization_catalog_status(root)
    report["reference_localization_catalog"] = status
    disk = status["disk"] or {}
    summary = status["disk_summary"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["ready"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "reference_localization_catalog_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"schema={disk.get('schema') or 'none'}, "
            f"references={summary.get('reference_modules_present', 0)}/{summary.get('reference_module_count', 0)}, "
            f"armenia={summary.get('armenia_modules_present', 0)}/{summary.get('armenia_module_count', 0)}, "
            f"alignment={summary.get('alignment_passed_check_count', 0)}/{summary.get('alignment_check_count', 0)}, "
            f"safety={status['safety_matches']}, path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def _product_surface_catalog_comparable(catalog: dict) -> dict:
    comparable = dict(catalog)
    comparable.pop("generated_at", None)
    return comparable


def product_surface_catalog_status(root: Path) -> dict:
    catalog_path = root / "docs" / "odoo-armenia-product-surface-catalog-latest.json"
    loaded = read_json(catalog_path)
    disk = loaded.get("data") or {}
    generated = build_product_surface_catalog(root)
    disk_summary = disk.get("summary") or {}
    safety = disk.get("safety") or {}
    disk_matches_shape = (
        _product_surface_catalog_comparable(disk)
        == _product_surface_catalog_comparable(generated)
    )
    safety_matches = (
        bool(safety.get("read_only"))
        and not bool(safety.get("database_mutation"))
        and not bool(safety.get("module_install_or_upgrade"))
        and not bool(safety.get("network_call"))
        and not bool(safety.get("journal_posting"))
        and not bool(safety.get("source_row_read"))
        and not bool(safety.get("model_call"))
    )
    gates = disk.get("gates") or {}
    ready = (
        disk.get("schema") == PRODUCT_SURFACE_CATALOG_SCHEMA_VERSION
        and disk.get("catalog_status") == "pass"
        and bool(gates)
        and all(status == "pass" for status in gates.values())
        and disk_summary.get("upstream_module_count") >= 600
        and disk_summary.get("upstream_installable_count") >= 640
        and disk_summary.get("upstream_application_count") >= 30
        and disk_summary.get("business_domain_count") >= 8
        and disk_summary.get("upstream_localization_count") >= 200
        and disk_summary.get("upstream_accounting_localization_count") >= 150
        and disk_summary.get("custom_module_count") == len(CUSTOM_MODULES)
        and disk_summary.get("custom_expected_module_count") == len(CUSTOM_MODULES)
        and disk_summary.get("ready_custom_product_area_count") == disk_summary.get("custom_product_area_count")
        and disk_summary.get("community_native_ai_named_module_count") == 0
        and safety_matches
        and disk_matches_shape
    )
    return {
        "path": str(catalog_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "ready": bool(ready),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "generated": generated,
        "disk": disk,
        "disk_summary": disk_summary,
    }


def add_product_surface_catalog_gate(report: dict, root: Path) -> None:
    status = product_surface_catalog_status(root)
    report["product_surface_catalog"] = status
    summary = status["disk_summary"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["ready"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "odoo_product_surface_catalog_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"schema={status['disk'].get('schema') or 'none'}, status={status['disk'].get('catalog_status') or 'none'}, "
            f"modules={summary.get('upstream_module_count', 0)}, "
            f"installable={summary.get('upstream_installable_count', 0)}, "
            f"apps={summary.get('upstream_application_count', 0)}, "
            f"domains={summary.get('business_domain_count', 0)}, "
            f"l10n={summary.get('upstream_localization_count', 0)}, "
            f"accounting_l10n={summary.get('upstream_accounting_localization_count', 0)}, "
            f"custom_areas={summary.get('ready_custom_product_area_count', 0)}/{summary.get('custom_product_area_count', 0)}, "
            f"native_ai={summary.get('community_native_ai_named_module_count', 0)}, "
            f"safety={status['safety_matches']}, path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def _github_product_research_catalog_comparable(catalog: dict) -> dict:
    comparable = dict(catalog or {})
    comparable.pop("generated_at", None)
    return comparable


def github_product_research_catalog_status(root: Path) -> dict:
    catalog_path = root / "docs" / "odoo-armenia-github-product-research-catalog-latest.json"
    loaded = read_json(catalog_path)
    disk = loaded.get("data") or {}
    generated = build_github_product_research_catalog(root)
    summary = disk.get("summary") or {}
    safety = disk.get("safety") or {}
    repositories = disk.get("repositories") or []
    product_families = disk.get("product_families") or []
    recommendations = disk.get("fine_tuning_recommendations") or []
    owner_answers = disk.get("owner_questions_and_recommended_answers") or []
    repo_ids = {repo.get("id") for repo in repositories}
    family_ids = {family.get("id") for family in product_families}
    recommendation_ids = {row.get("id") for row in recommendations}
    target_modules = {
        target
        for row in recommendations
        for target in row.get("target_modules", [])
    }
    disk_matches_shape = (
        bool(loaded.get("exists"))
        and not loaded.get("error")
        and _github_product_research_catalog_comparable(disk)
        == _github_product_research_catalog_comparable(generated)
    )
    safety_matches = (
        bool(safety.get("metadata_only"))
        and not bool(safety.get("network_required_for_sync"))
        and not bool(safety.get("clones_repositories"))
        and not bool(safety.get("copies_external_code"))
        and not bool(safety.get("bypasses_license_review"))
        and not bool(safety.get("creates_odoo_records"))
        and not bool(safety.get("mutates_odoo_records"))
        and not bool(safety.get("loads_chart"))
        and not bool(safety.get("approves_chart"))
        and not bool(safety.get("approves_tax_mappings"))
        and not bool(safety.get("connects_to_mcp"))
        and not bool(safety.get("connects_to_taxservice"))
        and not bool(safety.get("reads_credentials"))
        and not bool(safety.get("stores_credentials"))
        and not bool(safety.get("runs_model_calls"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("files_tax_returns"))
    )
    required_repo_ids = {
        "samstep74_a1_localization_am",
        "armosphere_a1_localization_am",
        "armosphere_a1_validator",
        "armosphere_sboss_erpnext_am",
        "armosphere_frappe_armenia",
        "armosphere_frappe_uae",
        "armosphere_frappe_ai_local",
        "samstep74_a1_ai_core",
        "samstep74_a1_platform",
        "samstep74_a1_suite_local_ant",
    }
    required_family_ids = {
        "armenia_fiscal_engine",
        "validator_parity",
        "separate_localization_apps",
        "ai_policy_and_rag",
        "full_product_surface",
        "hayhashvapah_mcp_and_product_import",
        "cross_repo_governance",
    }
    required_recommendations = {
        "chart_validator_parity",
        "hhvh_phone_region_identity_validators",
        "vat_return_reconciliation_parity",
        "einvoice_schema_and_line_consistency",
        "ai_provider_policy_alignment",
        "external_finance_opening_balance_and_statement_cases",
        "frappe_app_separation_to_odoo_addons",
        "hayhashvapah_mcp_exact_contract_pin",
    }
    ready = (
        disk.get("schema") == GITHUB_PRODUCT_RESEARCH_CATALOG_SCHEMA_VERSION
        and int(summary.get("repository_count") or 0) >= 16
        and int(summary.get("public_repository_count") or 0) >= 13
        and int(summary.get("private_metadata_repository_count") or 0) >= 3
        and int(summary.get("owner_count") or 0) == 2
        and int(summary.get("product_family_count") or 0) >= 6
        and int(summary.get("fine_tuning_recommendation_count") or 0) >= 10
        and int(summary.get("high_priority_recommendation_count") or 0) >= 6
        and int(summary.get("odoo_target_count") or 0) >= 8
        and int(summary.get("owner_question_count") or 0) >= 4
        and summary.get("canonical_source_repo") == "https://github.com/SamStep74/A1-Localization-AM"
        and not bool(summary.get("standalone_hayhashvapah_mcp_repo_discovered"))
        and bool(summary.get("hayhashvapah_owner_reported_mcp_available_on_samstep74_github"))
        and bool(summary.get("hayhashvapah_exact_mcp_repo_url_required"))
        and int(summary.get("hayhashvapah_public_surface_count") or 0) >= 3
        and required_repo_ids.issubset(repo_ids)
        and required_family_ids.issubset(family_ids)
        and required_recommendations.issubset(recommendation_ids)
        and {"l10n_am", "l10n_am_tax", "l10n_am_einvoice", "l10n_am_ai", "l10n_am_external_finance"}.issubset(target_modules)
        and len(owner_answers) >= 4
        and safety_matches
        and disk_matches_shape
    )
    return {
        "path": str(catalog_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "ready": bool(ready),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "generated": generated,
        "disk": disk,
        "disk_summary": summary,
    }


def add_github_product_research_catalog_gate(report: dict, root: Path) -> None:
    status = github_product_research_catalog_status(root)
    report["github_product_research_catalog"] = status
    summary = status["disk_summary"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["ready"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "github_product_research_catalog_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"schema={status['disk'].get('schema') or 'none'}, "
            f"repos={summary.get('repository_count', 0)}, "
            f"public={summary.get('public_repository_count', 0)}, "
            f"private_metadata={summary.get('private_metadata_repository_count', 0)}, "
            f"families={summary.get('product_family_count', 0)}, "
            f"recommendations={summary.get('fine_tuning_recommendation_count', 0)}, "
            f"high_priority={summary.get('high_priority_recommendation_count', 0)}, "
            f"owner_answers={summary.get('owner_question_count', 0)}, "
            f"standalone_mcp={summary.get('standalone_hayhashvapah_mcp_repo_discovered')}, "
            f"owner_reported_mcp={summary.get('hayhashvapah_owner_reported_mcp_available_on_samstep74_github')}, "
            f"exact_mcp_repo_required={summary.get('hayhashvapah_exact_mcp_repo_url_required')}, "
            f"safety={status['safety_matches']}, path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def rag_source_policy_answer_packet_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-rag-source-policy-answer-packet-latest.json"
    generated_packet = build_rag_source_policy_answer_packet(report)
    loaded = read_json(packet_path)
    disk_packet = loaded.get("data") or {}
    generated_question_keys = [question.get("key") for question in generated_packet.get("questions", [])]
    disk_question_keys = [question.get("key") for question in disk_packet.get("questions", [])]
    generated_answer_keys = sorted((generated_packet.get("answer_template") or {}).get("answers") or {})
    disk_answer_keys = sorted((disk_packet.get("answer_template") or {}).get("answers") or {})
    filled_answer_count = 0
    answer_template = disk_packet.get("answer_template") or {}
    for value in (answer_template.get("answers") or {}).values():
        if str(value or "").strip():
            filled_answer_count += 1
    if str(answer_template.get("evidence") or "").strip():
        filled_answer_count += 1
    if str(answer_template.get("owner_notes") or "").strip():
        filled_answer_count += 1
    disk_safety = disk_packet.get("safety") or {}
    disk_live = disk_packet.get("live_evidence") or {}
    generated_live = generated_packet.get("live_evidence") or {}
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_packet.get("decision_id") == generated_packet["decision_id"]
        and disk_packet.get("title") == generated_packet["title"]
        and disk_packet.get("source_kind") == "operator_supplied"
        and disk_packet.get("recommended_default") == generated_packet["recommended_default"]
        and sorted(disk_packet.get("blocking_gates") or []) == sorted(generated_packet.get("blocking_gates") or [])
        and sorted(disk_packet.get("gate_names") or []) == sorted(generated_packet.get("gate_names") or [])
        and int(disk_packet.get("answer_key_count") or 0) == generated_packet["answer_key_count"]
        and disk_question_keys == generated_question_keys
        and disk_answer_keys == generated_answer_keys
        and int(disk_packet.get("filled_answer_count") or 0) == 0
        and filled_answer_count == 0
        and not bool(disk_packet.get("answer_body_filled"))
        and disk_live.get("decision_board_summary") == generated_live.get("decision_board_summary")
        and bool(disk_safety.get("read_only"))
        and bool(disk_safety.get("blank_template"))
        and not bool(disk_safety.get("stores_filled_answer_bodies"))
        and not bool(disk_safety.get("creates_odoo_records"))
        and not bool(disk_safety.get("clears_owner_gates"))
        and not bool(disk_safety.get("approves_sources"))
        and not bool(disk_safety.get("applies_source_policy"))
        and not bool(disk_safety.get("updates_ai_sources"))
        and not bool(disk_safety.get("creates_rag_snippets"))
        and not bool(disk_safety.get("stores_source_content"))
        and not bool(disk_safety.get("crawls_sources"))
        and not bool(disk_safety.get("indexes_sources"))
        and not bool(disk_safety.get("stores_credentials"))
        and not bool(disk_safety.get("calls_external_services"))
        and not bool(disk_safety.get("runs_model_calls"))
        and not bool(disk_safety.get("posts_journals"))
        and not bool(disk_safety.get("files_submissions"))
    )
    return {
        "path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "filled_answer_count": filled_answer_count,
        "generated": generated_packet,
        "disk": disk_packet,
    }


def add_rag_source_policy_answer_packet_gate(report: dict, root: Path) -> None:
    status = rag_source_policy_answer_packet_status(root, report)
    report["rag_source_policy_answer_packet"] = status
    generated = status["generated"]
    disk = status["disk"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "rag_source_policy_answer_packet_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"answer_keys={generated.get('answer_key_count', 0)}, "
            f"blocking_gates={len(generated.get('blocking_gates') or [])}, "
            f"filled_answers={status.get('filled_answer_count', 0)}, "
            f"source_kind={disk.get('source_kind') or 'none'}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def rag_source_policy_answer_validation_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-rag-source-policy-answer-packet-latest.json"
    validation_path = root / "docs" / "odoo-armenia-rag-source-policy-answer-validation-latest.json"
    expected_packet = build_rag_source_policy_answer_packet(report)
    if packet_path.exists():
        payload_text = packet_path.read_text(encoding="utf-8")
    else:
        payload_text = json.dumps(expected_packet, indent=2, sort_keys=True)
    expected_validation = validate_rag_source_policy_answer_payload(payload_text, expected_packet)
    loaded = read_json(validation_path)
    disk_validation = loaded.get("data") or {}
    safety_matches = (
        not bool(disk_validation.get("answer_body_stored"))
        and not bool(disk_validation.get("payload_stored"))
        and not bool(disk_validation.get("stores_filled_answer_bodies"))
        and not bool(disk_validation.get("creates_odoo_records"))
        and not bool(disk_validation.get("clears_owner_gates"))
        and not bool(disk_validation.get("approves_sources"))
        and not bool(disk_validation.get("applies_source_policy"))
        and not bool(disk_validation.get("updates_ai_sources"))
        and not bool(disk_validation.get("creates_rag_snippets"))
        and not bool(disk_validation.get("stores_source_content"))
        and not bool(disk_validation.get("crawls_sources"))
        and not bool(disk_validation.get("indexes_sources"))
        and not bool(disk_validation.get("stores_credentials"))
        and not bool(disk_validation.get("calls_external_services"))
        and not bool(disk_validation.get("runs_model_calls"))
        and not bool(disk_validation.get("posts_journals"))
        and not bool(disk_validation.get("files_submissions"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_validation.get("validation_status") == expected_validation["validation_status"]
        and disk_validation.get("payload_hash") == expected_validation["payload_hash"]
        and disk_validation.get("decision_id") == expected_validation["decision_id"]
        and disk_validation.get("title") == expected_validation["title"]
        and disk_validation.get("source_kind") == expected_validation["source_kind"]
        and sorted(disk_validation.get("blocking_gates") or []) == sorted(expected_validation.get("blocking_gates") or [])
        and int(disk_validation.get("expected_answer_key_count") or 0) == expected_validation["expected_answer_key_count"]
        and int(disk_validation.get("answered_key_count") or 0) == expected_validation["answered_key_count"]
        and int(disk_validation.get("missing_key_count") or 0) == expected_validation["missing_key_count"]
        and sorted(disk_validation.get("missing_keys") or []) == sorted(expected_validation["missing_keys"])
        and int(disk_validation.get("unknown_key_count") or 0) == expected_validation["unknown_key_count"]
        and sorted(disk_validation.get("unknown_keys") or []) == sorted(expected_validation["unknown_keys"])
        and int(disk_validation.get("source_approval_required_key_count") or 0) == expected_validation["source_approval_required_key_count"]
        and int(disk_validation.get("source_approval_answered_key_count") or 0) == expected_validation["source_approval_answered_key_count"]
        and int(disk_validation.get("source_approval_missing_key_count") or 0) == expected_validation["source_approval_missing_key_count"]
        and sorted(disk_validation.get("source_approval_missing_keys") or []) == sorted(expected_validation["source_approval_missing_keys"])
        and int(disk_validation.get("rag_policy_required_key_count") or 0) == expected_validation["rag_policy_required_key_count"]
        and int(disk_validation.get("rag_policy_answered_key_count") or 0) == expected_validation["rag_policy_answered_key_count"]
        and int(disk_validation.get("rag_policy_missing_key_count") or 0) == expected_validation["rag_policy_missing_key_count"]
        and sorted(disk_validation.get("rag_policy_missing_keys") or []) == sorted(expected_validation["rag_policy_missing_keys"])
        and int(disk_validation.get("named_source_approval_count") or 0) == expected_validation["named_source_approval_count"]
        and int(disk_validation.get("policy_status_count") or 0) == expected_validation["policy_status_count"]
        and bool(disk_validation.get("evidence_present")) == expected_validation["evidence_present"]
        and bool(disk_validation.get("owner_notes_present")) == expected_validation["owner_notes_present"]
        and bool(disk_validation.get("reviewer_present")) == expected_validation["reviewer_present"]
        and bool(disk_validation.get("robots_policy_present")) == expected_validation["robots_policy_present"]
        and bool(disk_validation.get("storage_policy_present")) == expected_validation["storage_policy_present"]
        and bool(disk_validation.get("crawl_policy_present")) == expected_validation["crawl_policy_present"]
        and bool(disk_validation.get("index_policy_present")) == expected_validation["index_policy_present"]
        and int(disk_validation.get("header_error_count") or 0) == expected_validation["header_error_count"]
        and sorted(disk_validation.get("header_errors") or []) == sorted(expected_validation["header_errors"])
        and bool(disk_validation.get("ready_for_owner_legal_review")) == expected_validation["ready_for_owner_legal_review"]
        and bool(disk_validation.get("ready_for_source_policy_review")) == expected_validation["ready_for_source_policy_review"]
        and bool(disk_validation.get("ready_for_rag_activation_review")) == expected_validation["ready_for_rag_activation_review"]
        and not bool(disk_validation.get("ready_for_production_use"))
        and safety_matches
    )
    return {
        "path": str(validation_path),
        "packet_path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "generated": expected_validation,
        "disk": disk_validation,
    }


def add_rag_source_policy_answer_validation_gate(report: dict, root: Path) -> None:
    status = rag_source_policy_answer_validation_status(root, report)
    report["rag_source_policy_answer_validation"] = status
    disk = status["disk"] or {}
    generated = status["generated"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "rag_source_policy_answer_validation_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('validation_status') or 'none'}, "
            f"answered={disk.get('answered_key_count', 0)}/{generated.get('expected_answer_key_count', 0)}, "
            f"source_approval_answered={disk.get('source_approval_answered_key_count', 0)}/{generated.get('source_approval_required_key_count', 0)}, "
            f"rag_policy_answered={disk.get('rag_policy_answered_key_count', 0)}/{generated.get('rag_policy_required_key_count', 0)}, "
            f"named_sources={disk.get('named_source_approval_count', 0)}/4, "
            f"policy_statuses={disk.get('policy_status_count', 0)}/4, "
            f"evidence_present={disk.get('evidence_present')}, "
            f"owner_legal_ready={disk.get('ready_for_owner_legal_review')}, "
            f"activation_ready={disk.get('ready_for_rag_activation_review')}, "
            f"production_ready={disk.get('ready_for_production_use')}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def rag_source_policy_recommended_answer_packet_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-rag-source-policy-recommended-answer-packet-latest.json"
    expected_packet = build_rag_source_policy_answer_packet(report)
    expected_keys = [question.get("key") for question in expected_packet.get("questions", [])]
    loaded = read_json(packet_path)
    disk_packet = loaded.get("data") or {}
    answer_template = disk_packet.get("answer_template") or {}
    answers = answer_template.get("answers") or {}
    answer_keys = sorted(answers)
    filled_answer_count = sum(1 for value in answers.values() if str(value or "").strip())
    safety = disk_packet.get("safety") or {}
    evidence_present = bool(str(disk_packet.get("evidence") or answer_template.get("evidence") or "").strip())
    owner_notes_present = bool(str(disk_packet.get("owner_notes") or answer_template.get("owner_notes") or "").strip())
    research_source_count = len(disk_packet.get("research_sources") or [])
    safety_matches = (
        bool(safety.get("contains_recommended_answer_values"))
        and bool(safety.get("source_policy_review_only"))
        and not bool(safety.get("stores_filled_answer_bodies_in_odoo"))
        and not bool(safety.get("creates_odoo_records"))
        and not bool(safety.get("clears_owner_gates"))
        and not bool(safety.get("approves_sources"))
        and not bool(safety.get("applies_source_policy"))
        and not bool(safety.get("updates_ai_sources"))
        and not bool(safety.get("stores_source_content"))
        and not bool(safety.get("creates_rag_snippets"))
        and not bool(safety.get("crawls_sources"))
        and not bool(safety.get("indexes_sources"))
        and not bool(safety.get("stores_credentials"))
        and not bool(safety.get("calls_external_services"))
        and not bool(safety.get("runs_model_calls"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("files_submissions"))
        and not bool(safety.get("production_ready"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_packet.get("schema") == RAG_SOURCE_POLICY_RECOMMENDED_ANSWER_PACKET_SCHEMA
        and disk_packet.get("source_packet_path") == "docs/odoo-armenia-rag-source-policy-answer-packet-latest.json"
        and disk_packet.get("decision_id") == expected_packet["decision_id"]
        and disk_packet.get("title") == expected_packet["title"]
        and disk_packet.get("recommendation_status") == "source_policy_review_only_no_crawl_no_index"
        and int(disk_packet.get("answer_key_count") or 0) == len(expected_keys)
        and int(disk_packet.get("filled_answer_count") or 0) == len(expected_keys)
        and filled_answer_count == len(expected_keys)
        and answer_keys == sorted(expected_keys)
        and answer_template.get("decision_id") == expected_packet["decision_id"]
        and answer_template.get("title") == expected_packet["title"]
        and answer_template.get("source_kind") == expected_packet["source_kind"]
        and sorted(answer_template.get("blocking_gates") or []) == sorted(expected_packet.get("blocking_gates") or [])
        and evidence_present
        and owner_notes_present
        and research_source_count >= 7
        and answers.get("robots_policy_status") == "pending_review"
        and answers.get("storage_policy_status") == "metadata_only"
        and answers.get("crawl_policy_status") == "disabled"
        and answers.get("index_policy_status") == "blocked"
        and safety_matches
    )
    return {
        "path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "filled_answer_count": filled_answer_count,
        "research_source_count": research_source_count,
        "evidence_present": evidence_present,
        "owner_notes_present": owner_notes_present,
        "generated": expected_packet,
        "disk": disk_packet,
    }


def add_rag_source_policy_recommended_answer_packet_gate(report: dict, root: Path) -> None:
    status = rag_source_policy_recommended_answer_packet_status(root, report)
    report["rag_source_policy_recommended_answer_packet"] = status
    generated = status["generated"] or {}
    disk = status["disk"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "rag_source_policy_recommended_answer_packet_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('recommendation_status') or 'none'}, "
            f"answered={status.get('filled_answer_count', 0)}/{generated.get('answer_key_count', 0)}, "
            f"research_sources={status.get('research_source_count', 0)}, "
            f"evidence={status.get('evidence_present')}, "
            f"owner_notes={status.get('owner_notes_present')}, "
            f"safety={status['safety_matches']}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def rag_source_policy_recommended_answer_validation_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-rag-source-policy-recommended-answer-packet-latest.json"
    validation_path = root / "docs" / "odoo-armenia-rag-source-policy-recommended-answer-validation-latest.json"
    expected_packet = build_rag_source_policy_answer_packet(report)
    if packet_path.exists():
        payload_text = packet_path.read_text(encoding="utf-8")
    else:
        payload_text = json.dumps(expected_packet, indent=2, sort_keys=True)
    expected_validation = validate_rag_source_policy_answer_payload(payload_text, expected_packet)
    loaded = read_json(validation_path)
    disk_validation = loaded.get("data") or {}
    safety_matches = (
        not bool(disk_validation.get("answer_body_stored"))
        and not bool(disk_validation.get("payload_stored"))
        and not bool(disk_validation.get("stores_filled_answer_bodies"))
        and not bool(disk_validation.get("creates_odoo_records"))
        and not bool(disk_validation.get("clears_owner_gates"))
        and not bool(disk_validation.get("approves_sources"))
        and not bool(disk_validation.get("applies_source_policy"))
        and not bool(disk_validation.get("updates_ai_sources"))
        and not bool(disk_validation.get("creates_rag_snippets"))
        and not bool(disk_validation.get("stores_source_content"))
        and not bool(disk_validation.get("crawls_sources"))
        and not bool(disk_validation.get("indexes_sources"))
        and not bool(disk_validation.get("stores_credentials"))
        and not bool(disk_validation.get("calls_external_services"))
        and not bool(disk_validation.get("runs_model_calls"))
        and not bool(disk_validation.get("posts_journals"))
        and not bool(disk_validation.get("files_submissions"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_validation.get("validation_status") == expected_validation["validation_status"]
        and disk_validation.get("payload_hash") == expected_validation["payload_hash"]
        and disk_validation.get("decision_id") == expected_validation["decision_id"]
        and disk_validation.get("title") == expected_validation["title"]
        and disk_validation.get("source_kind") == expected_validation["source_kind"]
        and sorted(disk_validation.get("blocking_gates") or []) == sorted(expected_validation.get("blocking_gates") or [])
        and int(disk_validation.get("expected_answer_key_count") or 0) == expected_validation["expected_answer_key_count"]
        and int(disk_validation.get("answered_key_count") or 0) == expected_validation["answered_key_count"]
        and int(disk_validation.get("missing_key_count") or 0) == expected_validation["missing_key_count"]
        and sorted(disk_validation.get("missing_keys") or []) == sorted(expected_validation["missing_keys"])
        and int(disk_validation.get("unknown_key_count") or 0) == expected_validation["unknown_key_count"]
        and sorted(disk_validation.get("unknown_keys") or []) == sorted(expected_validation["unknown_keys"])
        and int(disk_validation.get("source_approval_answered_key_count") or 0) == expected_validation["source_approval_answered_key_count"]
        and int(disk_validation.get("rag_policy_answered_key_count") or 0) == expected_validation["rag_policy_answered_key_count"]
        and int(disk_validation.get("named_source_approval_count") or 0) == expected_validation["named_source_approval_count"]
        and int(disk_validation.get("policy_status_count") or 0) == expected_validation["policy_status_count"]
        and int(disk_validation.get("named_source_use_allowed_count") or 0) == expected_validation.get("named_source_use_allowed_count")
        and bool(disk_validation.get("robots_policy_allows_use")) == expected_validation.get("robots_policy_allows_use")
        and bool(disk_validation.get("storage_policy_allows_use")) == expected_validation.get("storage_policy_allows_use")
        and bool(disk_validation.get("crawl_policy_allows_use")) == expected_validation.get("crawl_policy_allows_use")
        and bool(disk_validation.get("index_policy_allows_use")) == expected_validation.get("index_policy_allows_use")
        and bool(disk_validation.get("evidence_present")) == expected_validation["evidence_present"]
        and bool(disk_validation.get("owner_notes_present")) == expected_validation["owner_notes_present"]
        and bool(disk_validation.get("ready_for_owner_legal_review")) == expected_validation["ready_for_owner_legal_review"]
        and bool(disk_validation.get("ready_for_source_policy_review")) == expected_validation["ready_for_source_policy_review"]
        and bool(disk_validation.get("ready_for_rag_activation_review")) == expected_validation["ready_for_rag_activation_review"]
        and not bool(disk_validation.get("ready_for_production_use"))
        and safety_matches
    )
    ready_conditions = (
        disk_matches_shape
        and disk_validation.get("validation_status") == "ready_for_review"
        and int(disk_validation.get("answered_key_count") or 0) == expected_validation["expected_answer_key_count"]
        and int(disk_validation.get("source_approval_answered_key_count") or 0) == expected_validation["source_approval_required_key_count"]
        and int(disk_validation.get("rag_policy_answered_key_count") or 0) == expected_validation["rag_policy_required_key_count"]
        and int(disk_validation.get("named_source_approval_count") or 0) == 4
        and int(disk_validation.get("policy_status_count") or 0) == 4
        and bool(disk_validation.get("evidence_present"))
        and bool(disk_validation.get("owner_notes_present"))
        and bool(disk_validation.get("ready_for_owner_legal_review"))
        and bool(disk_validation.get("ready_for_source_policy_review"))
        and int(disk_validation.get("named_source_use_allowed_count") or 0) == 0
        and not bool(disk_validation.get("robots_policy_allows_use"))
        and not bool(disk_validation.get("storage_policy_allows_use"))
        and not bool(disk_validation.get("crawl_policy_allows_use"))
        and not bool(disk_validation.get("index_policy_allows_use"))
        and not bool(disk_validation.get("ready_for_rag_activation_review"))
        and not bool(disk_validation.get("ready_for_production_use"))
        and safety_matches
    )
    return {
        "path": str(validation_path),
        "packet_path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "ready_conditions": bool(ready_conditions),
        "safety_matches": bool(safety_matches),
        "generated": expected_validation,
        "disk": disk_validation,
    }


def add_rag_source_policy_recommended_answer_validation_gate(report: dict, root: Path) -> None:
    status = rag_source_policy_recommended_answer_validation_status(root, report)
    report["rag_source_policy_recommended_answer_validation"] = status
    disk = status["disk"] or {}
    generated = status["generated"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["ready_conditions"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "rag_source_policy_recommended_answer_validation_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('validation_status') or 'none'}, "
            f"answered={disk.get('answered_key_count', 0)}/{generated.get('expected_answer_key_count', 0)}, "
            f"source_approval_answered={disk.get('source_approval_answered_key_count', 0)}/{generated.get('source_approval_required_key_count', 0)}, "
            f"rag_policy_answered={disk.get('rag_policy_answered_key_count', 0)}/{generated.get('rag_policy_required_key_count', 0)}, "
            f"named_sources={disk.get('named_source_approval_count', 0)}/4, "
            f"policy_statuses={disk.get('policy_status_count', 0)}/4, "
            f"allowed_sources={disk.get('named_source_use_allowed_count', 0)}/4, "
            f"activation_ready={disk.get('ready_for_rag_activation_review')}, "
            f"production_ready={disk.get('ready_for_production_use')}, "
            f"safety={status['safety_matches']}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def _rag_source_approval_review_package_comparable(package: dict) -> dict:
    comparable = dict(package)
    comparable.pop("generated_at", None)
    return comparable


def rag_source_approval_review_package_status(root: Path) -> dict:
    package_path = root / "docs" / "odoo-armenia-rag-source-approval-review-package-latest.json"
    loaded = read_json(package_path)
    disk = loaded.get("data") or {}
    generated = build_rag_source_approval_review_package(root)
    disk_summary = disk.get("summary") or {}
    safety = disk.get("safety") or {}
    disk_matches_shape = (
        _rag_source_approval_review_package_comparable(disk)
        == _rag_source_approval_review_package_comparable(generated)
    )
    safety_matches = (
        bool(safety.get("read_only"))
        and bool(safety.get("filesystem_only"))
        and not bool(safety.get("network_call"))
        and not bool(safety.get("robots_fetch"))
        and not bool(safety.get("crawls_sources"))
        and not bool(safety.get("indexes_sources"))
        and not bool(safety.get("stores_source_content"))
        and not bool(safety.get("creates_rag_snippets"))
        and not bool(safety.get("runs_model_calls"))
        and not bool(safety.get("stores_credentials"))
        and not bool(safety.get("database_mutation"))
        and not bool(safety.get("creates_odoo_records"))
        and not bool(safety.get("approves_sources"))
        and not bool(safety.get("applies_source_policy"))
        and not bool(safety.get("updates_ai_sources"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("files_submissions"))
    )
    gates = disk.get("gates") or {}
    ready = (
        disk.get("schema") == RAG_SOURCE_APPROVAL_REVIEW_PACKAGE_SCHEMA_VERSION
        and disk.get("review_status") == "pass"
        and disk.get("production_status") == "blocked_pending_owner_legal_source_policy"
        and bool(gates)
        and all(status == "pass" for status in gates.values())
        and disk_summary.get("source_count") == 4
        and disk_summary.get("required_source_present_count") == disk_summary.get("required_source_count")
        and disk_summary.get("approval_packet_count") == 4
        and disk_summary.get("owner_pending_count") == 4
        and disk_summary.get("legal_pending_count") == 4
        and disk_summary.get("robots_pending_count") == 4
        and disk_summary.get("metadata_only_count") == 4
        and disk_summary.get("crawl_disabled_count") == 4
        and disk_summary.get("index_disabled_count") == 4
        and disk_summary.get("crawl_allowed_count") == 0
        and disk_summary.get("index_allowed_count") == 0
        and disk_summary.get("unsafe_source_count") == 0
        and disk_summary.get("source_answer_key_count") == 4
        and disk_summary.get("policy_answer_key_count") == 4
        and disk_summary.get("validation_status") == "missing_answers"
        and disk_summary.get("production_blocker_count", 0) > 0
        and safety_matches
        and disk_matches_shape
    )
    return {
        "path": str(package_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "ready": bool(ready),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "generated": generated,
        "disk": disk,
        "disk_summary": disk_summary,
    }


def add_rag_source_approval_review_package_gate(report: dict, root: Path) -> None:
    status = rag_source_approval_review_package_status(root)
    report["rag_source_approval_review_package"] = status
    summary = status["disk_summary"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["ready"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "rag_source_approval_review_package_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"schema={status['disk'].get('schema') or 'none'}, review={status['disk'].get('review_status') or 'none'}, "
            f"production={status['disk'].get('production_status') or 'none'}, "
            f"sources={summary.get('required_source_present_count', 0)}/{summary.get('required_source_count', 0)}, "
            f"packets={summary.get('approval_packet_count', 0)}, "
            f"owner_pending={summary.get('owner_pending_count', 0)}, "
            f"legal_pending={summary.get('legal_pending_count', 0)}, "
            f"robots_pending={summary.get('robots_pending_count', 0)}, "
            f"metadata_only={summary.get('metadata_only_count', 0)}, "
            f"crawl_index_disabled={summary.get('crawl_disabled_count', 0)}/{summary.get('index_disabled_count', 0)}, "
            f"crawl_index_allowed={summary.get('crawl_allowed_count', 0)}/{summary.get('index_allowed_count', 0)}, "
            f"unsafe={summary.get('unsafe_source_count', 0)}, "
            f"validation={summary.get('validation_status') or 'none'}, "
            f"blockers={summary.get('production_blocker_count', 0)}, "
            f"safety={status['safety_matches']}, path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def _rag_source_discovery_static_rows(root: Path) -> list[dict]:
    return [
        {
            "domain": source.get("domain", ""),
            "xml_id": source.get("xml_id", ""),
            "url": source.get("url", ""),
            "source_type": source.get("source_type", ""),
            "authority_rank": source.get("authority_rank", 0),
            "crawl_allowed": bool(source.get("crawl_allowed")),
            "index_allowed": bool(source.get("index_allowed")),
        }
        for source in load_rag_source_discovery_sources(root)
        if source.get("domain") in RAG_SOURCE_DISCOVERY_REQUIRED_DOMAINS
    ]


def rag_source_discovery_catalog_status(root: Path) -> dict:
    catalog_path = root / "docs" / "odoo-armenia-rag-source-discovery-catalog-latest.json"
    loaded = read_json(catalog_path)
    disk = loaded.get("data") or {}
    summary = disk.get("summary") or {}
    safety = disk.get("safety") or {}
    source_rows = disk.get("source_rows") or []
    static_rows = _rag_source_discovery_static_rows(root)
    static_disk_rows = [
        {
            "domain": row.get("domain", ""),
            "xml_id": row.get("xml_id", ""),
            "url": row.get("url", ""),
            "source_type": row.get("source_type", ""),
            "authority_rank": row.get("authority_rank", 0),
            "crawl_allowed": bool(row.get("crawl_allowed")),
            "index_allowed": bool(row.get("index_allowed")),
        }
        for row in source_rows
        if row.get("domain") in RAG_SOURCE_DISCOVERY_REQUIRED_DOMAINS
    ]
    required_domains_present = disk.get("required_source_domains_present") or []
    required_domains_missing = disk.get("required_source_domains_missing") or []
    safety_matches = (
        bool(safety.get("read_only"))
        and bool(safety.get("filesystem_read"))
        and bool(safety.get("network_call"))
        and bool(safety.get("homepage_fetch"))
        and bool(safety.get("robots_fetch"))
        and bool(safety.get("homepage_url_variant_fetch"))
        and bool(safety.get("metadata_only"))
        and int(safety.get("temporary_body_read_limit_bytes") or 0) <= 65536
        and not bool(safety.get("stores_page_bodies"))
        and not bool(safety.get("stores_source_text"))
        and not bool(safety.get("stores_law_text"))
        and not bool(safety.get("stores_answer_bodies"))
        and not bool(safety.get("crawls_sources"))
        and not bool(safety.get("follows_links"))
        and not bool(safety.get("indexes_sources"))
        and not bool(safety.get("creates_rag_snippets"))
        and not bool(safety.get("runs_model_calls"))
        and not bool(safety.get("reads_credentials"))
        and not bool(safety.get("stores_credentials"))
        and not bool(safety.get("database_mutation"))
        and not bool(safety.get("creates_odoo_records"))
        and not bool(safety.get("approves_sources"))
        and not bool(safety.get("applies_source_policy"))
        and not bool(safety.get("updates_ai_sources"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("files_submissions"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk.get("schema") == RAG_SOURCE_DISCOVERY_CATALOG_SCHEMA_VERSION
        and list(disk.get("required_source_domains") or []) == list(RAG_SOURCE_DISCOVERY_REQUIRED_DOMAINS)
        and sorted(required_domains_present) == sorted(RAG_SOURCE_DISCOVERY_REQUIRED_DOMAINS)
        and not required_domains_missing
        and sorted(static_disk_rows, key=lambda row: row["domain"])
        == sorted(static_rows, key=lambda row: row["domain"])
    )
    ready = (
        disk_matches_shape
        and disk.get("catalog_status") == "pass"
        and int(summary.get("required_source_present_count") or 0) == len(RAG_SOURCE_DISCOVERY_REQUIRED_DOMAINS)
        and int(summary.get("homepage_metadata_attempted_count") or 0) == len(RAG_SOURCE_DISCOVERY_REQUIRED_DOMAINS)
        and int(summary.get("robots_metadata_attempted_count") or 0) == len(RAG_SOURCE_DISCOVERY_REQUIRED_DOMAINS)
        and int(summary.get("homepage_url_candidate_attempt_count") or 0) >= len(RAG_SOURCE_DISCOVERY_REQUIRED_DOMAINS)
        and int(summary.get("canonical_homepage_candidate_count") or 0) >= int(summary.get("homepage_reachable_count") or 0)
        and int(summary.get("metadata_only_recommendation_count") or 0) == len(RAG_SOURCE_DISCOVERY_REQUIRED_DOMAINS)
        and int(summary.get("crawl_allowed_count") or 0) == 0
        and int(summary.get("index_allowed_count") or 0) == 0
        and int(summary.get("source_content_stored_count") or 0) == 0
        and int(summary.get("page_body_retained_count") or 0) == 0
        and bool(source_rows)
        and safety_matches
    )
    return {
        "path": str(catalog_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "ready": bool(ready),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "disk": disk,
        "disk_summary": summary,
    }


def add_rag_source_discovery_catalog_gate(report: dict, root: Path) -> None:
    status = rag_source_discovery_catalog_status(root)
    report["rag_source_discovery_catalog"] = status
    summary = status["disk_summary"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["ready"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "rag_source_discovery_catalog_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"schema={status['disk'].get('schema') or 'none'}, status={status['disk'].get('catalog_status') or 'none'}, "
            f"sources={summary.get('required_source_present_count', 0)}/{summary.get('required_source_count', 0)}, "
            f"homepage_attempts={summary.get('homepage_metadata_attempted_count', 0)}, "
            f"robots_attempts={summary.get('robots_metadata_attempted_count', 0)}, "
            f"url_candidates={summary.get('homepage_url_candidate_attempt_count', 0)}, "
            f"canonical_candidates={summary.get('canonical_homepage_candidate_count', 0)}, "
            f"seeded_url_needs_review={summary.get('seeded_url_needs_review_count', 0)}, "
            f"homepage_reachable={summary.get('homepage_reachable_count', 0)}, "
            f"robots_reachable={summary.get('robots_reachable_count', 0)}, "
            f"network_errors={summary.get('network_error_count', 0)}, "
            f"crawl_index_allowed={summary.get('crawl_allowed_count', 0)}/{summary.get('index_allowed_count', 0)}, "
            f"content_stored={summary.get('source_content_stored_count', 0)}, "
            f"safety={status['safety_matches']}, path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def _chart_replacement_review_package_comparable(package: dict) -> dict:
    comparable = dict(package)
    comparable.pop("generated_at", None)
    return comparable


def chart_replacement_review_package_status(root: Path) -> dict:
    package_path = root / "docs" / "odoo-armenia-chart-replacement-review-package-latest.json"
    loaded = read_json(package_path)
    disk = loaded.get("data") or {}
    generated = build_chart_replacement_review_package(root)
    disk_summary = disk.get("summary") or {}
    safety = disk.get("safety") or {}
    disk_matches_shape = (
        _chart_replacement_review_package_comparable(disk)
        == _chart_replacement_review_package_comparable(generated)
    )
    safety_matches = (
        bool(safety.get("read_only"))
        and bool(safety.get("filesystem_only"))
        and not bool(safety.get("database_mutation"))
        and not bool(safety.get("creates_odoo_records"))
        and not bool(safety.get("approves_chart"))
        and not bool(safety.get("applies_chart_source"))
        and not bool(safety.get("loads_chart"))
        and not bool(safety.get("creates_accounts"))
        and not bool(safety.get("creates_taxes"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("calls_external_services"))
        and not bool(safety.get("runs_model_calls"))
    )
    gates = disk.get("gates") or {}
    ready = (
        disk.get("schema") == CHART_REPLACEMENT_REVIEW_PACKAGE_SCHEMA_VERSION
        and disk.get("review_status") == "pass"
        and disk.get("production_status") == "blocked_pending_accountant_review"
        and bool(gates)
        and all(status == "pass" for status in gates.values())
        and disk_summary.get("account_count") == 92
        and disk_summary.get("group_count") == 24
        and disk_summary.get("tax_group_count") == 4
        and disk_summary.get("tax_count") == 4
        and disk_summary.get("fiscal_position_count") == 2
        and disk_summary.get("four_digit_code_count") == disk_summary.get("account_count")
        and disk_summary.get("required_account_present_count") == disk_summary.get("required_account_count")
        and disk_summary.get("required_tax_present_count") == disk_summary.get("required_tax_count")
        and disk_summary.get("required_account_type_present_count") == disk_summary.get("required_account_type_count")
        and disk_summary.get("production_blocker_count", 0) > 0
        and safety_matches
        and disk_matches_shape
    )
    return {
        "path": str(package_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "ready": bool(ready),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "generated": generated,
        "disk": disk,
        "disk_summary": disk_summary,
    }


def add_chart_replacement_review_package_gate(report: dict, root: Path) -> None:
    status = chart_replacement_review_package_status(root)
    report["chart_replacement_review_package"] = status
    summary = status["disk_summary"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["ready"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "chart_replacement_review_package_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"schema={status['disk'].get('schema') or 'none'}, review={status['disk'].get('review_status') or 'none'}, "
            f"production={status['disk'].get('production_status') or 'none'}, "
            f"accounts={summary.get('account_count', 0)}, groups={summary.get('group_count', 0)}, "
            f"tax_groups={summary.get('tax_group_count', 0)}, taxes={summary.get('tax_count', 0)}, "
            f"fiscal_positions={summary.get('fiscal_position_count', 0)}, "
            f"required_accounts={summary.get('required_account_present_count', 0)}/{summary.get('required_account_count', 0)}, "
            f"required_taxes={summary.get('required_tax_present_count', 0)}/{summary.get('required_tax_count', 0)}, "
            f"hy_names={summary.get('account_name_hy_count', 0)}/{summary.get('account_count', 0)}, "
            f"blockers={summary.get('production_blocker_count', 0)}, "
            f"safety={status['safety_matches']}, path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def chart_approval_answer_packet_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-chart-approval-answer-packet-latest.json"
    generated_packet = build_chart_approval_answer_packet(report)
    loaded = read_json(packet_path)
    disk_packet = loaded.get("data") or {}
    generated_question_keys = [question.get("key") for question in generated_packet.get("questions", [])]
    disk_question_keys = [question.get("key") for question in disk_packet.get("questions", [])]
    generated_answer_keys = sorted((generated_packet.get("answer_template") or {}).get("answers") or {})
    disk_answer_keys = sorted((disk_packet.get("answer_template") or {}).get("answers") or {})
    filled_answer_count = 0
    answer_template = disk_packet.get("answer_template") or {}
    for value in (answer_template.get("answers") or {}).values():
        if str(value or "").strip():
            filled_answer_count += 1
    if str(answer_template.get("evidence") or "").strip():
        filled_answer_count += 1
    if str(answer_template.get("owner_notes") or "").strip():
        filled_answer_count += 1
    disk_safety = disk_packet.get("safety") or {}
    disk_live = disk_packet.get("live_evidence") or {}
    generated_live = generated_packet.get("live_evidence") or {}
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_packet.get("decision_id") == generated_packet["decision_id"]
        and disk_packet.get("title") == generated_packet["title"]
        and disk_packet.get("source_kind") == "operator_supplied"
        and disk_packet.get("recommended_default") == generated_packet["recommended_default"]
        and sorted(disk_packet.get("blocking_gates") or []) == sorted(generated_packet.get("blocking_gates") or [])
        and sorted(disk_packet.get("gate_names") or []) == sorted(generated_packet.get("gate_names") or [])
        and int(disk_packet.get("answer_key_count") or 0) == generated_packet["answer_key_count"]
        and disk_question_keys == generated_question_keys
        and disk_answer_keys == generated_answer_keys
        and int(disk_packet.get("filled_answer_count") or 0) == 0
        and filled_answer_count == 0
        and not bool(disk_packet.get("answer_body_filled"))
        and disk_live.get("decision_board_summary") == generated_live.get("decision_board_summary")
        and bool(disk_safety.get("read_only"))
        and bool(disk_safety.get("blank_template"))
        and not bool(disk_safety.get("stores_filled_answer_bodies"))
        and not bool(disk_safety.get("creates_odoo_records"))
        and not bool(disk_safety.get("clears_owner_gates"))
        and not bool(disk_safety.get("approves_chart"))
        and not bool(disk_safety.get("applies_chart_source"))
        and not bool(disk_safety.get("loads_chart"))
        and not bool(disk_safety.get("creates_accounts"))
        and not bool(disk_safety.get("creates_taxes"))
        and not bool(disk_safety.get("posts_journals"))
        and not bool(disk_safety.get("calls_external_services"))
        and not bool(disk_safety.get("runs_model_calls"))
    )
    return {
        "path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "filled_answer_count": filled_answer_count,
        "generated": generated_packet,
        "disk": disk_packet,
    }


def add_chart_approval_answer_packet_gate(report: dict, root: Path) -> None:
    status = chart_approval_answer_packet_status(root, report)
    report["chart_approval_answer_packet"] = status
    generated = status["generated"]
    disk = status["disk"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "chart_approval_answer_packet_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"answer_keys={generated.get('answer_key_count', 0)}, "
            f"blocking_gates={len(generated.get('blocking_gates') or [])}, "
            f"filled_answers={status.get('filled_answer_count', 0)}, "
            f"source_kind={disk.get('source_kind') or 'none'}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def chart_approval_answer_validation_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-chart-approval-answer-packet-latest.json"
    validation_path = root / "docs" / "odoo-armenia-chart-approval-answer-validation-latest.json"
    expected_packet = build_chart_approval_answer_packet(report)
    if packet_path.exists():
        payload_text = packet_path.read_text(encoding="utf-8")
    else:
        payload_text = json.dumps(expected_packet, indent=2, sort_keys=True)
    expected_validation = validate_chart_approval_answer_payload(payload_text, expected_packet)
    loaded = read_json(validation_path)
    disk_validation = loaded.get("data") or {}
    safety_matches = (
        not bool(disk_validation.get("answer_body_stored"))
        and not bool(disk_validation.get("payload_stored"))
        and not bool(disk_validation.get("stores_filled_answer_bodies"))
        and not bool(disk_validation.get("creates_odoo_records"))
        and not bool(disk_validation.get("clears_owner_gates"))
        and not bool(disk_validation.get("approves_chart"))
        and not bool(disk_validation.get("applies_chart_source"))
        and not bool(disk_validation.get("loads_chart"))
        and not bool(disk_validation.get("creates_accounts"))
        and not bool(disk_validation.get("creates_taxes"))
        and not bool(disk_validation.get("posts_journals"))
        and not bool(disk_validation.get("calls_external_services"))
        and not bool(disk_validation.get("runs_model_calls"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_validation.get("validation_status") == expected_validation["validation_status"]
        and disk_validation.get("payload_hash") == expected_validation["payload_hash"]
        and disk_validation.get("decision_id") == expected_validation["decision_id"]
        and disk_validation.get("title") == expected_validation["title"]
        and disk_validation.get("source_kind") == expected_validation["source_kind"]
        and sorted(disk_validation.get("blocking_gates") or []) == sorted(expected_validation.get("blocking_gates") or [])
        and int(disk_validation.get("expected_answer_key_count") or 0) == expected_validation["expected_answer_key_count"]
        and int(disk_validation.get("answered_key_count") or 0) == expected_validation["answered_key_count"]
        and int(disk_validation.get("missing_key_count") or 0) == expected_validation["missing_key_count"]
        and sorted(disk_validation.get("missing_keys") or []) == sorted(expected_validation["missing_keys"])
        and int(disk_validation.get("unknown_key_count") or 0) == expected_validation["unknown_key_count"]
        and sorted(disk_validation.get("unknown_keys") or []) == sorted(expected_validation["unknown_keys"])
        and int(disk_validation.get("chart_review_required_key_count") or 0) == expected_validation["chart_review_required_key_count"]
        and int(disk_validation.get("chart_review_answered_key_count") or 0) == expected_validation["chart_review_answered_key_count"]
        and int(disk_validation.get("chart_review_missing_key_count") or 0) == expected_validation["chart_review_missing_key_count"]
        and sorted(disk_validation.get("chart_review_missing_keys") or []) == sorted(expected_validation["chart_review_missing_keys"])
        and int(disk_validation.get("source_reference_required_key_count") or 0) == expected_validation["source_reference_required_key_count"]
        and int(disk_validation.get("source_reference_answered_key_count") or 0) == expected_validation["source_reference_answered_key_count"]
        and int(disk_validation.get("source_reference_missing_key_count") or 0) == expected_validation["source_reference_missing_key_count"]
        and sorted(disk_validation.get("source_reference_missing_keys") or []) == sorted(expected_validation["source_reference_missing_keys"])
        and bool(disk_validation.get("evidence_present")) == expected_validation["evidence_present"]
        and bool(disk_validation.get("owner_notes_present")) == expected_validation["owner_notes_present"]
        and bool(disk_validation.get("approval_status_present")) == expected_validation["approval_status_present"]
        and bool(disk_validation.get("approval_phrase_present")) == expected_validation["approval_phrase_present"]
        and bool(disk_validation.get("source_references_present")) == expected_validation["source_references_present"]
        and bool(disk_validation.get("approved_chart_version_present")) == expected_validation["approved_chart_version_present"]
        and int(disk_validation.get("header_error_count") or 0) == expected_validation["header_error_count"]
        and sorted(disk_validation.get("header_errors") or []) == sorted(expected_validation["header_errors"])
        and bool(disk_validation.get("ready_for_accountant_review")) == expected_validation["ready_for_accountant_review"]
        and bool(disk_validation.get("ready_for_chart_source_review")) == expected_validation["ready_for_chart_source_review"]
        and bool(disk_validation.get("ready_for_chart_source_apply_review")) == expected_validation["ready_for_chart_source_apply_review"]
        and not bool(disk_validation.get("ready_for_production_use"))
        and safety_matches
    )
    return {
        "path": str(validation_path),
        "packet_path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "generated": expected_validation,
        "disk": disk_validation,
    }


def add_chart_approval_answer_validation_gate(report: dict, root: Path) -> None:
    status = chart_approval_answer_validation_status(root, report)
    report["chart_approval_answer_validation"] = status
    disk = status["disk"] or {}
    generated = status["generated"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "chart_approval_answer_validation_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('validation_status') or 'none'}, "
            f"answered={disk.get('answered_key_count', 0)}/{generated.get('expected_answer_key_count', 0)}, "
            f"chart_review_answered={disk.get('chart_review_answered_key_count', 0)}/{generated.get('chart_review_required_key_count', 0)}, "
            f"source_reference_answered={disk.get('source_reference_answered_key_count', 0)}/{generated.get('source_reference_required_key_count', 0)}, "
            f"evidence_present={disk.get('evidence_present')}, "
            f"accountant_ready={disk.get('ready_for_accountant_review')}, "
            f"production_ready={disk.get('ready_for_production_use')}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def chart_approval_recommended_answer_packet_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-chart-approval-recommended-answer-packet-latest.json"
    expected_packet = build_chart_approval_answer_packet(report)
    expected_keys = [question.get("key") for question in expected_packet.get("questions", [])]
    loaded = read_json(packet_path)
    disk_packet = loaded.get("data") or {}
    answer_template = disk_packet.get("answer_template") or {}
    answers = answer_template.get("answers") or {}
    answer_keys = sorted(answers)
    filled_answer_count = sum(1 for value in answers.values() if value)
    safety = disk_packet.get("safety") or {}
    evidence_present = bool(str(disk_packet.get("evidence") or answer_template.get("evidence") or "").strip())
    owner_notes_present = bool(str(disk_packet.get("owner_notes") or answer_template.get("owner_notes") or "").strip())
    research_source_count = len(disk_packet.get("research_sources") or [])
    safety_matches = (
        not bool(safety.get("stores_filled_answer_bodies"))
        and not bool(safety.get("creates_odoo_records"))
        and not bool(safety.get("clears_owner_gates"))
        and not bool(safety.get("approves_chart"))
        and not bool(safety.get("applies_chart_source"))
        and not bool(safety.get("loads_chart"))
        and not bool(safety.get("creates_accounts"))
        and not bool(safety.get("creates_taxes"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("calls_external_services"))
        and not bool(safety.get("runs_model_calls"))
        and not bool(safety.get("production_ready"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_packet.get("schema") == CHART_APPROVAL_RECOMMENDED_ANSWER_PACKET_SCHEMA
        and disk_packet.get("source_packet_path") == "docs/odoo-armenia-chart-approval-answer-packet-latest.json"
        and disk_packet.get("decision_id") == expected_packet["decision_id"]
        and disk_packet.get("title") == expected_packet["title"]
        and disk_packet.get("recommendation_status") == "development_review_only_accountant_approval_blocked"
        and int(disk_packet.get("answer_key_count") or 0) == len(expected_keys)
        and int(disk_packet.get("filled_answer_count") or 0) == len(expected_keys)
        and filled_answer_count == len(expected_keys)
        and answer_keys == sorted(expected_keys)
        and answer_template.get("decision_id") == expected_packet["decision_id"]
        and answer_template.get("title") == expected_packet["title"]
        and answer_template.get("source_kind") == expected_packet["source_kind"]
        and sorted(answer_template.get("blocking_gates") or []) == sorted(expected_packet.get("blocking_gates") or [])
        and answers.get("approval_status") == "development_review_only_accountant_approval_required"
        and evidence_present
        and owner_notes_present
        and research_source_count >= 5
        and safety_matches
    )
    return {
        "path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "filled_answer_count": filled_answer_count,
        "research_source_count": research_source_count,
        "evidence_present": evidence_present,
        "owner_notes_present": owner_notes_present,
        "generated": expected_packet,
        "disk": disk_packet,
    }


def add_chart_approval_recommended_answer_packet_gate(report: dict, root: Path) -> None:
    status = chart_approval_recommended_answer_packet_status(root, report)
    report["chart_approval_recommended_answer_packet"] = status
    generated = status["generated"] or {}
    disk = status["disk"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "chart_approval_recommended_answer_packet_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('recommendation_status') or 'none'}, "
            f"answered={status.get('filled_answer_count', 0)}/{generated.get('answer_key_count', 0)}, "
            f"research_sources={status.get('research_source_count', 0)}, "
            f"evidence={status.get('evidence_present')}, "
            f"owner_notes={status.get('owner_notes_present')}, "
            f"safety={status['safety_matches']}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def chart_approval_recommended_answer_validation_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-chart-approval-recommended-answer-packet-latest.json"
    validation_path = root / "docs" / "odoo-armenia-chart-approval-recommended-answer-validation-latest.json"
    expected_packet = build_chart_approval_answer_packet(report)
    if packet_path.exists():
        payload_text = packet_path.read_text(encoding="utf-8")
    else:
        payload_text = json.dumps(expected_packet, indent=2, sort_keys=True)
    expected_validation = validate_chart_approval_answer_payload(payload_text, expected_packet)
    loaded = read_json(validation_path)
    disk_validation = loaded.get("data") or {}
    safety_matches = (
        not bool(disk_validation.get("answer_body_stored"))
        and not bool(disk_validation.get("payload_stored"))
        and not bool(disk_validation.get("stores_filled_answer_bodies"))
        and not bool(disk_validation.get("creates_odoo_records"))
        and not bool(disk_validation.get("clears_owner_gates"))
        and not bool(disk_validation.get("approves_chart"))
        and not bool(disk_validation.get("applies_chart_source"))
        and not bool(disk_validation.get("loads_chart"))
        and not bool(disk_validation.get("creates_accounts"))
        and not bool(disk_validation.get("creates_taxes"))
        and not bool(disk_validation.get("posts_journals"))
        and not bool(disk_validation.get("calls_external_services"))
        and not bool(disk_validation.get("runs_model_calls"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_validation.get("validation_status") == expected_validation["validation_status"]
        and disk_validation.get("payload_hash") == expected_validation["payload_hash"]
        and disk_validation.get("decision_id") == expected_validation["decision_id"]
        and disk_validation.get("title") == expected_validation["title"]
        and disk_validation.get("source_kind") == expected_validation["source_kind"]
        and sorted(disk_validation.get("blocking_gates") or []) == sorted(expected_validation.get("blocking_gates") or [])
        and int(disk_validation.get("expected_answer_key_count") or 0) == expected_validation["expected_answer_key_count"]
        and int(disk_validation.get("answered_key_count") or 0) == expected_validation["answered_key_count"]
        and int(disk_validation.get("missing_key_count") or 0) == expected_validation["missing_key_count"]
        and sorted(disk_validation.get("missing_keys") or []) == sorted(expected_validation["missing_keys"])
        and int(disk_validation.get("unknown_key_count") or 0) == expected_validation["unknown_key_count"]
        and sorted(disk_validation.get("unknown_keys") or []) == sorted(expected_validation["unknown_keys"])
        and int(disk_validation.get("chart_review_required_key_count") or 0) == expected_validation["chart_review_required_key_count"]
        and int(disk_validation.get("chart_review_answered_key_count") or 0) == expected_validation["chart_review_answered_key_count"]
        and int(disk_validation.get("source_reference_required_key_count") or 0) == expected_validation["source_reference_required_key_count"]
        and int(disk_validation.get("source_reference_answered_key_count") or 0) == expected_validation["source_reference_answered_key_count"]
        and bool(disk_validation.get("evidence_present")) == expected_validation["evidence_present"]
        and bool(disk_validation.get("owner_notes_present")) == expected_validation["owner_notes_present"]
        and bool(disk_validation.get("approval_status_present")) == expected_validation["approval_status_present"]
        and bool(disk_validation.get("approval_status_allows_source_review")) == expected_validation["approval_status_allows_source_review"]
        and bool(disk_validation.get("approval_status_allows_source_apply")) == expected_validation["approval_status_allows_source_apply"]
        and bool(disk_validation.get("approval_phrase_present")) == expected_validation["approval_phrase_present"]
        and bool(disk_validation.get("ready_for_accountant_review")) == expected_validation["ready_for_accountant_review"]
        and bool(disk_validation.get("ready_for_chart_source_review")) == expected_validation["ready_for_chart_source_review"]
        and bool(disk_validation.get("ready_for_chart_source_apply_review")) == expected_validation["ready_for_chart_source_apply_review"]
        and not bool(disk_validation.get("ready_for_production_use"))
        and safety_matches
    )
    ready_conditions = (
        disk_matches_shape
        and disk_validation.get("validation_status") == "ready_for_review"
        and int(disk_validation.get("answered_key_count") or 0) == expected_validation["expected_answer_key_count"]
        and bool(disk_validation.get("evidence_present"))
        and bool(disk_validation.get("owner_notes_present"))
        and bool(disk_validation.get("ready_for_accountant_review"))
        and not bool(disk_validation.get("ready_for_chart_source_review"))
        and not bool(disk_validation.get("ready_for_chart_source_apply_review"))
        and not bool(disk_validation.get("ready_for_production_use"))
        and safety_matches
    )
    return {
        "path": str(validation_path),
        "packet_path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "ready_conditions": bool(ready_conditions),
        "safety_matches": bool(safety_matches),
        "generated": expected_validation,
        "disk": disk_validation,
    }


def add_chart_approval_recommended_answer_validation_gate(report: dict, root: Path) -> None:
    status = chart_approval_recommended_answer_validation_status(root, report)
    report["chart_approval_recommended_answer_validation"] = status
    disk = status["disk"] or {}
    generated = status["generated"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] and status["ready_conditions"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "chart_approval_recommended_answer_validation_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('validation_status') or 'none'}, "
            f"answered={disk.get('answered_key_count', 0)}/{generated.get('expected_answer_key_count', 0)}, "
            f"accountant_ready={disk.get('ready_for_accountant_review')}, "
            f"source_review={disk.get('ready_for_chart_source_review')}, "
            f"source_apply={disk.get('ready_for_chart_source_apply_review')}, "
            f"production_ready={disk.get('ready_for_production_use')}, "
            f"safety={status['safety_matches']}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def tax_einvoice_answer_packet_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-tax-einvoice-answer-packet-latest.json"
    generated_packet = build_tax_einvoice_answer_packet(report)
    loaded = read_json(packet_path)
    disk_packet = loaded.get("data") or {}
    generated_question_keys = [question.get("key") for question in generated_packet.get("questions", [])]
    disk_question_keys = [question.get("key") for question in disk_packet.get("questions", [])]
    generated_answer_keys = sorted((generated_packet.get("answer_template") or {}).get("answers") or {})
    disk_answer_keys = sorted((disk_packet.get("answer_template") or {}).get("answers") or {})
    filled_answer_count = 0
    answer_template = disk_packet.get("answer_template") or {}
    for value in (answer_template.get("answers") or {}).values():
        if str(value or "").strip():
            filled_answer_count += 1
    if str(answer_template.get("evidence") or "").strip():
        filled_answer_count += 1
    if str(answer_template.get("owner_notes") or "").strip():
        filled_answer_count += 1
    disk_safety = disk_packet.get("safety") or {}
    disk_live = disk_packet.get("live_evidence") or {}
    generated_live = generated_packet.get("live_evidence") or {}
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_packet.get("decision_id") == generated_packet["decision_id"]
        and disk_packet.get("title") == generated_packet["title"]
        and disk_packet.get("source_kind") == "operator_supplied"
        and disk_packet.get("recommended_default") == generated_packet["recommended_default"]
        and sorted(disk_packet.get("blocking_gates") or []) == sorted(generated_packet.get("blocking_gates") or [])
        and sorted(disk_packet.get("gate_names") or []) == sorted(generated_packet.get("gate_names") or [])
        and int(disk_packet.get("answer_key_count") or 0) == generated_packet["answer_key_count"]
        and disk_question_keys == generated_question_keys
        and disk_answer_keys == generated_answer_keys
        and int(disk_packet.get("filled_answer_count") or 0) == 0
        and filled_answer_count == 0
        and not bool(disk_packet.get("answer_body_filled"))
        and disk_live.get("decision_board_summary") == generated_live.get("decision_board_summary")
        and bool(disk_safety.get("read_only"))
        and bool(disk_safety.get("blank_template"))
        and not bool(disk_safety.get("stores_filled_answer_bodies"))
        and not bool(disk_safety.get("creates_odoo_records"))
        and not bool(disk_safety.get("clears_owner_gates"))
        and not bool(disk_safety.get("approves_tax_mappings"))
        and not bool(disk_safety.get("implements_account_reports"))
        and not bool(disk_safety.get("unblocks_tax_returns"))
        and not bool(disk_safety.get("files_tax_returns"))
        and not bool(disk_safety.get("generates_official_einvoice"))
        and not bool(disk_safety.get("signs_einvoices"))
        and not bool(disk_safety.get("submits_einvoices"))
        and not bool(disk_safety.get("calls_external_services"))
        and not bool(disk_safety.get("posts_journals"))
        and not bool(disk_safety.get("runs_model_calls"))
    )
    return {
        "path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "filled_answer_count": filled_answer_count,
        "generated": generated_packet,
        "disk": disk_packet,
    }


def add_tax_einvoice_answer_packet_gate(report: dict, root: Path) -> None:
    status = tax_einvoice_answer_packet_status(root, report)
    report["tax_einvoice_answer_packet"] = status
    generated = status["generated"]
    disk = status["disk"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "tax_einvoice_answer_packet_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"answer_keys={generated.get('answer_key_count', 0)}, "
            f"blocking_gates={len(generated.get('blocking_gates') or [])}, "
            f"filled_answers={status.get('filled_answer_count', 0)}, "
            f"source_kind={disk.get('source_kind') or 'none'}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def tax_einvoice_answer_validation_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-tax-einvoice-answer-packet-latest.json"
    validation_path = root / "docs" / "odoo-armenia-tax-einvoice-answer-validation-latest.json"
    expected_packet = build_tax_einvoice_answer_packet(report)
    if packet_path.exists():
        payload_text = packet_path.read_text(encoding="utf-8")
    else:
        payload_text = json.dumps(expected_packet, indent=2, sort_keys=True)
    expected_validation = validate_tax_einvoice_answer_payload(payload_text, expected_packet)
    loaded = read_json(validation_path)
    disk_validation = loaded.get("data") or {}
    safety_matches = (
        not bool(disk_validation.get("answer_body_stored"))
        and not bool(disk_validation.get("payload_stored"))
        and not bool(disk_validation.get("stores_filled_answer_bodies"))
        and not bool(disk_validation.get("creates_odoo_records"))
        and not bool(disk_validation.get("clears_owner_gates"))
        and not bool(disk_validation.get("approves_tax_mappings"))
        and not bool(disk_validation.get("implements_account_reports"))
        and not bool(disk_validation.get("unblocks_tax_returns"))
        and not bool(disk_validation.get("files_tax_returns"))
        and not bool(disk_validation.get("generates_official_einvoice"))
        and not bool(disk_validation.get("signs_einvoices"))
        and not bool(disk_validation.get("submits_einvoices"))
        and not bool(disk_validation.get("calls_external_services"))
        and not bool(disk_validation.get("posts_journals"))
        and not bool(disk_validation.get("runs_model_calls"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_validation.get("validation_status") == expected_validation["validation_status"]
        and disk_validation.get("payload_hash") == expected_validation["payload_hash"]
        and disk_validation.get("decision_id") == expected_validation["decision_id"]
        and disk_validation.get("title") == expected_validation["title"]
        and disk_validation.get("source_kind") == expected_validation["source_kind"]
        and sorted(disk_validation.get("blocking_gates") or []) == sorted(expected_validation.get("blocking_gates") or [])
        and int(disk_validation.get("expected_answer_key_count") or 0) == expected_validation["expected_answer_key_count"]
        and int(disk_validation.get("answered_key_count") or 0) == expected_validation["answered_key_count"]
        and int(disk_validation.get("missing_key_count") or 0) == expected_validation["missing_key_count"]
        and sorted(disk_validation.get("missing_keys") or []) == sorted(expected_validation["missing_keys"])
        and int(disk_validation.get("unknown_key_count") or 0) == expected_validation["unknown_key_count"]
        and sorted(disk_validation.get("unknown_keys") or []) == sorted(expected_validation["unknown_keys"])
        and int(disk_validation.get("tax_mapping_required_key_count") or 0) == expected_validation["tax_mapping_required_key_count"]
        and int(disk_validation.get("tax_mapping_answered_key_count") or 0) == expected_validation["tax_mapping_answered_key_count"]
        and int(disk_validation.get("tax_mapping_missing_key_count") or 0) == expected_validation["tax_mapping_missing_key_count"]
        and sorted(disk_validation.get("tax_mapping_missing_keys") or []) == sorted(expected_validation["tax_mapping_missing_keys"])
        and int(disk_validation.get("src_review_required_key_count") or 0) == expected_validation["src_review_required_key_count"]
        and int(disk_validation.get("src_review_answered_key_count") or 0) == expected_validation["src_review_answered_key_count"]
        and int(disk_validation.get("src_review_missing_key_count") or 0) == expected_validation["src_review_missing_key_count"]
        and sorted(disk_validation.get("src_review_missing_keys") or []) == sorted(expected_validation["src_review_missing_keys"])
        and bool(disk_validation.get("evidence_present")) == expected_validation["evidence_present"]
        and bool(disk_validation.get("owner_notes_present")) == expected_validation["owner_notes_present"]
        and bool(disk_validation.get("approval_status_present")) == expected_validation["approval_status_present"]
        and bool(disk_validation.get("src_references_present")) == expected_validation["src_references_present"]
        and bool(disk_validation.get("approved_mapping_rows_present")) == expected_validation["approved_mapping_rows_present"]
        and int(disk_validation.get("rate_confirmation_count") or 0) == expected_validation["rate_confirmation_count"]
        and int(disk_validation.get("header_error_count") or 0) == expected_validation["header_error_count"]
        and sorted(disk_validation.get("header_errors") or []) == sorted(expected_validation["header_errors"])
        and bool(disk_validation.get("ready_for_cpa_src_review")) == expected_validation["ready_for_cpa_src_review"]
        and bool(disk_validation.get("ready_for_tax_mapping_approval_review")) == expected_validation["ready_for_tax_mapping_approval_review"]
        and bool(disk_validation.get("ready_for_src_einvoice_review")) == expected_validation["ready_for_src_einvoice_review"]
        and not bool(disk_validation.get("ready_for_production_use"))
        and safety_matches
    )
    return {
        "path": str(validation_path),
        "packet_path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "generated": expected_validation,
        "disk": disk_validation,
    }


def add_tax_einvoice_answer_validation_gate(report: dict, root: Path) -> None:
    status = tax_einvoice_answer_validation_status(root, report)
    report["tax_einvoice_answer_validation"] = status
    disk = status["disk"] or {}
    generated = status["generated"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "tax_einvoice_answer_validation_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('validation_status') or 'none'}, "
            f"answered={disk.get('answered_key_count', 0)}/{generated.get('expected_answer_key_count', 0)}, "
            f"tax_mapping_answered={disk.get('tax_mapping_answered_key_count', 0)}/{generated.get('tax_mapping_required_key_count', 0)}, "
            f"src_answered={disk.get('src_review_answered_key_count', 0)}/{generated.get('src_review_required_key_count', 0)}, "
            f"evidence_present={disk.get('evidence_present')}, "
            f"cpa_src_ready={disk.get('ready_for_cpa_src_review')}, "
            f"production_ready={disk.get('ready_for_production_use')}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def tax_einvoice_recommended_answer_packet_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-tax-einvoice-recommended-answer-packet-latest.json"
    expected_packet = build_tax_einvoice_answer_packet(report)
    expected_keys = [question.get("key") for question in expected_packet.get("questions", [])]
    loaded = read_json(packet_path)
    disk_packet = loaded.get("data") or {}
    answer_template = disk_packet.get("answer_template") or {}
    answers = answer_template.get("answers") or {}
    answer_keys = sorted(answers)
    filled_answer_count = sum(1 for value in answers.values() if value)
    safety = disk_packet.get("safety") or {}
    evidence_present = bool(str(disk_packet.get("evidence") or answer_template.get("evidence") or "").strip())
    owner_notes_present = bool(str(disk_packet.get("owner_notes") or answer_template.get("owner_notes") or "").strip())
    research_source_count = len(disk_packet.get("research_sources") or [])
    safety_matches = (
        not bool(safety.get("stores_filled_answer_bodies"))
        and not bool(safety.get("creates_odoo_records"))
        and not bool(safety.get("clears_owner_gates"))
        and not bool(safety.get("approves_tax_mappings"))
        and not bool(safety.get("implements_account_reports"))
        and not bool(safety.get("unblocks_tax_returns"))
        and not bool(safety.get("files_tax_returns"))
        and not bool(safety.get("generates_official_einvoice"))
        and not bool(safety.get("signs_einvoices"))
        and not bool(safety.get("submits_einvoices"))
        and not bool(safety.get("calls_external_services"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("runs_model_calls"))
        and not bool(safety.get("production_ready"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_packet.get("schema") == TAX_EINVOICE_RECOMMENDED_ANSWER_PACKET_SCHEMA
        and disk_packet.get("source_packet_path") == "docs/odoo-armenia-tax-einvoice-answer-packet-latest.json"
        and disk_packet.get("decision_id") == expected_packet["decision_id"]
        and disk_packet.get("title") == expected_packet["title"]
        and disk_packet.get("recommendation_status") == "development_review_only_cpa_src_approval_blocked"
        and int(disk_packet.get("answer_key_count") or 0) == len(expected_keys)
        and int(disk_packet.get("filled_answer_count") or 0) == len(expected_keys)
        and filled_answer_count == len(expected_keys)
        and answer_keys == sorted(expected_keys)
        and answer_template.get("decision_id") == expected_packet["decision_id"]
        and answer_template.get("title") == expected_packet["title"]
        and answer_template.get("source_kind") == expected_packet["source_kind"]
        and sorted(answer_template.get("blocking_gates") or []) == sorted(expected_packet.get("blocking_gates") or [])
        and answers.get("approval_status") == "development_review_only_cpa_src_approval_required"
        and answers.get("approved_mapping_rows") == "none approved; all 11 current metadata rows remain needs_cpa_review"
        and evidence_present
        and owner_notes_present
        and research_source_count >= 6
        and safety_matches
    )
    return {
        "path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "filled_answer_count": filled_answer_count,
        "research_source_count": research_source_count,
        "evidence_present": evidence_present,
        "owner_notes_present": owner_notes_present,
        "generated": expected_packet,
        "disk": disk_packet,
    }


def add_tax_einvoice_recommended_answer_packet_gate(report: dict, root: Path) -> None:
    status = tax_einvoice_recommended_answer_packet_status(root, report)
    report["tax_einvoice_recommended_answer_packet"] = status
    generated = status["generated"] or {}
    disk = status["disk"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "tax_einvoice_recommended_answer_packet_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('recommendation_status') or 'none'}, "
            f"answered={status.get('filled_answer_count', 0)}/{generated.get('answer_key_count', 0)}, "
            f"research_sources={status.get('research_source_count', 0)}, "
            f"evidence={status.get('evidence_present')}, "
            f"owner_notes={status.get('owner_notes_present')}, "
            f"safety={status['safety_matches']}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def tax_einvoice_recommended_answer_validation_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-tax-einvoice-recommended-answer-packet-latest.json"
    validation_path = root / "docs" / "odoo-armenia-tax-einvoice-recommended-answer-validation-latest.json"
    expected_packet = build_tax_einvoice_answer_packet(report)
    if packet_path.exists():
        payload_text = packet_path.read_text(encoding="utf-8")
    else:
        payload_text = json.dumps(expected_packet, indent=2, sort_keys=True)
    expected_validation = validate_tax_einvoice_answer_payload(payload_text, expected_packet)
    loaded = read_json(validation_path)
    disk_validation = loaded.get("data") or {}
    safety_matches = (
        not bool(disk_validation.get("answer_body_stored"))
        and not bool(disk_validation.get("payload_stored"))
        and not bool(disk_validation.get("stores_filled_answer_bodies"))
        and not bool(disk_validation.get("creates_odoo_records"))
        and not bool(disk_validation.get("clears_owner_gates"))
        and not bool(disk_validation.get("approves_tax_mappings"))
        and not bool(disk_validation.get("implements_account_reports"))
        and not bool(disk_validation.get("unblocks_tax_returns"))
        and not bool(disk_validation.get("files_tax_returns"))
        and not bool(disk_validation.get("generates_official_einvoice"))
        and not bool(disk_validation.get("signs_einvoices"))
        and not bool(disk_validation.get("submits_einvoices"))
        and not bool(disk_validation.get("calls_external_services"))
        and not bool(disk_validation.get("posts_journals"))
        and not bool(disk_validation.get("runs_model_calls"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_validation.get("validation_status") == expected_validation["validation_status"]
        and disk_validation.get("payload_hash") == expected_validation["payload_hash"]
        and disk_validation.get("decision_id") == expected_validation["decision_id"]
        and disk_validation.get("title") == expected_validation["title"]
        and disk_validation.get("source_kind") == expected_validation["source_kind"]
        and sorted(disk_validation.get("blocking_gates") or []) == sorted(expected_validation.get("blocking_gates") or [])
        and int(disk_validation.get("expected_answer_key_count") or 0) == expected_validation["expected_answer_key_count"]
        and int(disk_validation.get("answered_key_count") or 0) == expected_validation["answered_key_count"]
        and int(disk_validation.get("missing_key_count") or 0) == expected_validation["missing_key_count"]
        and sorted(disk_validation.get("missing_keys") or []) == sorted(expected_validation["missing_keys"])
        and int(disk_validation.get("unknown_key_count") or 0) == expected_validation["unknown_key_count"]
        and sorted(disk_validation.get("unknown_keys") or []) == sorted(expected_validation["unknown_keys"])
        and int(disk_validation.get("tax_mapping_required_key_count") or 0) == expected_validation["tax_mapping_required_key_count"]
        and int(disk_validation.get("tax_mapping_answered_key_count") or 0) == expected_validation["tax_mapping_answered_key_count"]
        and int(disk_validation.get("src_review_required_key_count") or 0) == expected_validation["src_review_required_key_count"]
        and int(disk_validation.get("src_review_answered_key_count") or 0) == expected_validation["src_review_answered_key_count"]
        and bool(disk_validation.get("evidence_present")) == expected_validation["evidence_present"]
        and bool(disk_validation.get("owner_notes_present")) == expected_validation["owner_notes_present"]
        and bool(disk_validation.get("approval_status_present")) == expected_validation["approval_status_present"]
        and bool(disk_validation.get("approval_status_allows_tax_mapping_approval")) == expected_validation["approval_status_allows_tax_mapping_approval"]
        and bool(disk_validation.get("approval_status_allows_src_einvoice_review")) == expected_validation["approval_status_allows_src_einvoice_review"]
        and bool(disk_validation.get("src_references_present")) == expected_validation["src_references_present"]
        and bool(disk_validation.get("approved_mapping_rows_present")) == expected_validation["approved_mapping_rows_present"]
        and int(disk_validation.get("rate_confirmation_count") or 0) == expected_validation["rate_confirmation_count"]
        and bool(disk_validation.get("ready_for_cpa_src_review")) == expected_validation["ready_for_cpa_src_review"]
        and bool(disk_validation.get("ready_for_tax_mapping_approval_review")) == expected_validation["ready_for_tax_mapping_approval_review"]
        and bool(disk_validation.get("ready_for_src_einvoice_review")) == expected_validation["ready_for_src_einvoice_review"]
        and not bool(disk_validation.get("ready_for_production_use"))
        and safety_matches
    )
    ready_conditions = (
        disk_matches_shape
        and disk_validation.get("validation_status") == "ready_for_review"
        and int(disk_validation.get("answered_key_count") or 0) == expected_validation["expected_answer_key_count"]
        and bool(disk_validation.get("evidence_present"))
        and bool(disk_validation.get("owner_notes_present"))
        and bool(disk_validation.get("ready_for_cpa_src_review"))
        and not bool(disk_validation.get("ready_for_tax_mapping_approval_review"))
        and not bool(disk_validation.get("ready_for_src_einvoice_review"))
        and not bool(disk_validation.get("ready_for_production_use"))
        and safety_matches
    )
    return {
        "path": str(validation_path),
        "packet_path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "ready_conditions": bool(ready_conditions),
        "safety_matches": bool(safety_matches),
        "generated": expected_validation,
        "disk": disk_validation,
    }


def add_tax_einvoice_recommended_answer_validation_gate(report: dict, root: Path) -> None:
    status = tax_einvoice_recommended_answer_validation_status(root, report)
    report["tax_einvoice_recommended_answer_validation"] = status
    disk = status["disk"] or {}
    generated = status["generated"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] and status["ready_conditions"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "tax_einvoice_recommended_answer_validation_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('validation_status') or 'none'}, "
            f"answered={disk.get('answered_key_count', 0)}/{generated.get('expected_answer_key_count', 0)}, "
            f"cpa_src_ready={disk.get('ready_for_cpa_src_review')}, "
            f"tax_approval={disk.get('ready_for_tax_mapping_approval_review')}, "
            f"src_review={disk.get('ready_for_src_einvoice_review')}, "
            f"production_ready={disk.get('ready_for_production_use')}, "
            f"safety={status['safety_matches']}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def _tax_einvoice_review_package_comparable(package: dict) -> dict:
    comparable = dict(package or {})
    comparable.pop("generated_at", None)
    return comparable


def tax_einvoice_review_package_status(root: Path, report: dict) -> dict:
    package_path = root / "docs" / "odoo-armenia-tax-einvoice-review-package-latest.json"
    generated_package = build_tax_einvoice_review_package(root, report)
    loaded = read_json(package_path)
    disk_package = loaded.get("data") or {}
    disk_summary = disk_package.get("summary") or {}
    disk_safety = disk_package.get("safety") or {}
    disk_gates = disk_package.get("gates") or {}
    safety_matches = (
        bool(disk_safety.get("read_only"))
        and bool(disk_safety.get("filesystem_only"))
        and not bool(disk_safety.get("connects_to_odoo"))
        and not bool(disk_safety.get("database_mutation"))
        and not bool(disk_safety.get("creates_odoo_records"))
        and not bool(disk_safety.get("approves_tax_mappings"))
        and not bool(disk_safety.get("implements_account_reports"))
        and not bool(disk_safety.get("unblocks_tax_returns"))
        and not bool(disk_safety.get("files_tax_returns"))
        and not bool(disk_safety.get("generates_official_einvoice"))
        and not bool(disk_safety.get("signs_einvoices"))
        and not bool(disk_safety.get("submits_einvoices"))
        and not bool(disk_safety.get("calls_external_services"))
        and not bool(disk_safety.get("posts_journals"))
        and not bool(disk_safety.get("runs_model_calls"))
        and not bool(disk_safety.get("stores_credentials"))
        and not bool(disk_safety.get("stores_filled_answer_bodies"))
        and not bool(disk_safety.get("mutates_accounting_records"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and _tax_einvoice_review_package_comparable(disk_package)
        == _tax_einvoice_review_package_comparable(generated_package)
    )
    ready_conditions = (
        disk_package.get("schema") == TAX_EINVOICE_REVIEW_PACKAGE_SCHEMA_VERSION
        and disk_package.get("review_status") == "pass"
        and disk_package.get("production_status") == "blocked_pending_cpa_src_review"
        and int(disk_summary.get("mapping_count") or 0) >= 11
        and int(disk_summary.get("vat_mapping_count") or 0) >= 6
        and int(disk_summary.get("profit_tax_mapping_count") or 0) >= 4
        and int(disk_summary.get("employee_income_tax_mapping_count") or 0) >= 1
        and int(disk_summary.get("metadata_only_mapping_count") or 0) == int(disk_summary.get("mapping_count") or 0)
        and int(disk_summary.get("needs_cpa_review_count") or 0) == int(disk_summary.get("mapping_count") or 0)
        and int(disk_summary.get("approved_mapping_count") or 0) == 0
        and int(disk_summary.get("account_report_implemented_count") or 0) == 0
        and int(disk_summary.get("mapping_with_tax_template_id_count") or 0) >= 6
        and int(disk_summary.get("mapping_with_account_code_count") or 0) >= 10
        and bool(disk_summary.get("tax_return_audit_only_ready"))
        and int(disk_summary.get("tax_return_filed_state_option_count") or 0) == 0
        and int(disk_summary.get("tax_return_unblocked_row_count") or 0) == 0
        and int(disk_summary.get("tax_return_filing_attempted_count") or 0) == 0
        and bool(disk_summary.get("einvoice_local_only_ready"))
        and int(disk_summary.get("einvoice_unblocked_document_count") or 0) == 0
        and int(disk_summary.get("einvoice_src_attempted_count") or 0) == 0
        and int(disk_summary.get("einvoice_pki_attempted_count") or 0) == 0
        and int(disk_summary.get("einvoice_provider_upload_attempted_count") or 0) == 0
        and disk_summary.get("validation_status") == "missing_answers"
        and int(disk_summary.get("answered_key_count") or 0) == 0
        and int(disk_summary.get("expected_answer_key_count") or 0) == 9
        and int(disk_summary.get("tax_mapping_answered_key_count") or 0) == 0
        and int(disk_summary.get("tax_mapping_required_key_count") or 0) == 7
        and int(disk_summary.get("src_review_answered_key_count") or 0) == 0
        and int(disk_summary.get("src_review_required_key_count") or 0) == 5
        and not bool(disk_summary.get("ready_for_cpa_src_review"))
        and not bool(disk_summary.get("ready_for_tax_mapping_approval_review"))
        and not bool(disk_summary.get("ready_for_src_einvoice_review"))
        and int(disk_summary.get("production_blocker_count") or 0) == 6
        and disk_gates
        and all(status == "pass" for status in disk_gates.values())
        and safety_matches
        and disk_matches_shape
    )
    return {
        "path": str(package_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "ready_conditions": bool(ready_conditions),
        "generated": generated_package,
        "disk": disk_package,
        "disk_summary": disk_summary,
    }


def add_tax_einvoice_review_package_gate(report: dict, root: Path) -> None:
    status = tax_einvoice_review_package_status(root, report)
    report["tax_einvoice_review_package"] = status
    summary = status["disk_summary"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["ready_conditions"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "tax_einvoice_review_package_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"safety={status['safety_matches']}, review={status.get('disk', {}).get('review_status') or 'none'}, "
            f"production={status.get('disk', {}).get('production_status') or 'none'}, "
            f"mappings={summary.get('mapping_count', 0)}, "
            f"vat/profit/employee={summary.get('vat_mapping_count', 0)}/{summary.get('profit_tax_mapping_count', 0)}/{summary.get('employee_income_tax_mapping_count', 0)}, "
            f"metadata_only={summary.get('metadata_only_mapping_count', 0)}, "
            f"needs_review={summary.get('needs_cpa_review_count', 0)}, "
            f"tax_return_audit_only={summary.get('tax_return_audit_only_ready')}, "
            f"einvoice_local_only={summary.get('einvoice_local_only_ready')}, "
            f"answers={summary.get('answered_key_count', 0)}/{summary.get('expected_answer_key_count', 0)}, "
            f"blockers={summary.get('production_blocker_count', 0)}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def _taxservice_endpoint_definition_shape(endpoint: dict) -> dict:
    return {
        "id": endpoint.get("id", ""),
        "url": endpoint.get("url", ""),
        "kind": endpoint.get("kind", ""),
        "method": endpoint.get("method", ""),
        "extract": endpoint.get("extract", ""),
        "required_for_review": bool(endpoint.get("required_for_review")),
    }


def taxservice_endpoint_discovery_catalog_status(root: Path) -> dict:
    catalog_path = root / "docs" / "odoo-armenia-taxservice-endpoint-discovery-catalog-latest.json"
    loaded = read_json(catalog_path)
    disk = loaded.get("data") or {}
    summary = disk.get("summary") or {}
    safety = disk.get("safety") or {}
    gates = disk.get("gates") or {}
    endpoint_definitions = disk.get("endpoint_definitions") or []
    expected_definitions = [
        _taxservice_endpoint_definition_shape(endpoint)
        for endpoint in TAXSERVICE_ENDPOINT_DEFINITIONS
    ]
    disk_definitions = [
        _taxservice_endpoint_definition_shape(endpoint)
        for endpoint in endpoint_definitions
    ]
    safety_matches = (
        bool(safety.get("read_only"))
        and bool(safety.get("network_call"))
        and bool(safety.get("public_endpoint_metadata_only"))
        and bool(safety.get("uses_head_or_bounded_get"))
        and bool(safety.get("soap_wsdl_get_only"))
        and not bool(safety.get("sends_soap_requests"))
        and not bool(safety.get("logs_in"))
        and not bool(safety.get("reads_credentials"))
        and not bool(safety.get("stores_credentials"))
        and not bool(safety.get("stores_private_keys"))
        and not bool(safety.get("stores_response_bodies"))
        and not bool(safety.get("stores_wsdl_body"))
        and not bool(safety.get("stores_pdf_body"))
        and not bool(safety.get("stores_portal_body"))
        and not bool(safety.get("signs_einvoices"))
        and not bool(safety.get("submits_einvoices"))
        and not bool(safety.get("polls_taxservice_status"))
        and not bool(safety.get("cancels_einvoices"))
        and not bool(safety.get("creates_odoo_records"))
        and not bool(safety.get("mutates_odoo_records"))
        and not bool(safety.get("mutates_accounting_records"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("files_tax_returns"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk.get("schema") == TAXSERVICE_ENDPOINT_DISCOVERY_CATALOG_SCHEMA_VERSION
        and disk.get("required_endpoint_ids") == list(TAXSERVICE_REQUIRED_ENDPOINT_IDS)
        and disk_definitions == expected_definitions
    )
    ready = (
        disk_matches_shape
        and disk.get("catalog_status") == "pass"
        and disk.get("integration_status") == "metadata_ready_live_taxservice_calls_blocked"
        and int(summary.get("endpoint_count") or 0) == len(TAXSERVICE_ENDPOINT_DEFINITIONS)
        and int(summary.get("attempted_endpoint_count") or 0) == len(TAXSERVICE_ENDPOINT_DEFINITIONS)
        and int(summary.get("required_endpoint_count") or 0) == len(TAXSERVICE_REQUIRED_ENDPOINT_IDS)
        and int(summary.get("required_reachable_endpoint_count") or 0) == len(TAXSERVICE_REQUIRED_ENDPOINT_IDS)
        and bool(summary.get("portal_root_reachable"))
        and bool(summary.get("user_guide_pdf_reachable"))
        and bool(summary.get("invoice_wsdl_reachable"))
        and bool(summary.get("invoice_wsdl_parse_ok"))
        and int(summary.get("invoice_wsdl_operation_count") or 0) > 0
        and int(summary.get("stored_response_body_count") or 0) == 0
        and int(summary.get("soap_request_count") or 0) == 0
        and int(summary.get("credential_read_count") or 0) == 0
        and int(summary.get("submission_attempt_count") or 0) == 0
        and gates
        and all(status == "pass" for status in gates.values())
        and safety_matches
    )
    return {
        "path": str(catalog_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "ready": bool(ready),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "disk": disk,
        "disk_summary": summary,
    }


def add_taxservice_endpoint_discovery_catalog_gate(report: dict, root: Path) -> None:
    status = taxservice_endpoint_discovery_catalog_status(root)
    report["taxservice_endpoint_discovery_catalog"] = status
    summary = status["disk_summary"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["ready"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "taxservice_endpoint_discovery_catalog_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"schema={status['disk'].get('schema') or 'none'}, status={status['disk'].get('catalog_status') or 'none'}, "
            f"integration={status['disk'].get('integration_status') or 'none'}, "
            f"required_reachable={summary.get('required_reachable_endpoint_count', 0)}/{summary.get('required_endpoint_count', 0)}, "
            f"reachable={summary.get('reachable_endpoint_count', 0)}/{summary.get('endpoint_count', 0)}, "
            f"portal={summary.get('portal_root_reachable')}, "
            f"guide={summary.get('user_guide_pdf_reachable')}, "
            f"wsdl={summary.get('invoice_wsdl_reachable')}, "
            f"wsdl_parse={summary.get('invoice_wsdl_parse_ok')}, "
            f"wsdl_ops={summary.get('invoice_wsdl_operation_count', 0)}, "
            f"dns_errors={summary.get('dns_error_count', 0)}, "
            f"http_errors={summary.get('http_error_count', 0)}, "
            f"stored_bodies={summary.get('stored_response_body_count', 0)}, "
            f"soap_requests={summary.get('soap_request_count', 0)}, "
            f"submissions={summary.get('submission_attempt_count', 0)}, "
            f"safety={status['safety_matches']}, path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def _hayhashvapah_mcp_connector_catalog_comparable(catalog: dict) -> dict:
    comparable = dict(catalog or {})
    comparable.pop("generated_at", None)
    return comparable


def hayhashvapah_mcp_connector_catalog_status(root: Path) -> dict:
    catalog_path = root / "docs" / "odoo-armenia-hayhashvapah-mcp-connector-catalog-latest.json"
    generated_catalog = build_hayhashvapah_mcp_connector_catalog(root)
    loaded = read_json(catalog_path)
    disk_catalog = loaded.get("data") or {}
    disk_contract = disk_catalog.get("mcp_contract") or {}
    disk_api_adapter = disk_catalog.get("api_adapter_candidate") or {}
    disk_api_dry_run = disk_catalog.get("api_dry_run_review") or {}
    disk_api_contract_review = disk_catalog.get("api_adapter_contract_review") or {}
    disk_evidence = disk_catalog.get("current_odoo_evidence") or {}
    disk_github = disk_catalog.get("github_discovery") or {}
    disk_review = disk_catalog.get("tax_einvoice_review_summary") or {}
    disk_gates = disk_catalog.get("gates") or {}
    disk_safety = disk_catalog.get("safety") or {}
    safety_matches = (
        bool(disk_safety.get("read_only"))
        and bool(disk_safety.get("filesystem_only"))
        and not bool(disk_safety.get("connects_to_mcp"))
        and not bool(disk_safety.get("starts_mcp_server"))
        and not bool(disk_safety.get("connects_to_private_hayhashvapah_api"))
        and not bool(disk_safety.get("connects_to_taxservice"))
        and not bool(disk_safety.get("reads_credentials"))
        and not bool(disk_safety.get("stores_credentials"))
        and not bool(disk_safety.get("stores_private_keys"))
        and not bool(disk_safety.get("signs_einvoices"))
        and not bool(disk_safety.get("submits_einvoices"))
        and not bool(disk_safety.get("cancels_einvoices"))
        and not bool(disk_safety.get("polls_taxservice_status"))
        and not bool(disk_safety.get("creates_odoo_records"))
        and not bool(disk_safety.get("mutates_odoo_records"))
        and not bool(disk_safety.get("posts_journals"))
        and not bool(disk_safety.get("files_tax_returns"))
        and not bool(disk_safety.get("calls_external_services"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and _hayhashvapah_mcp_connector_catalog_comparable(disk_catalog)
        == _hayhashvapah_mcp_connector_catalog_comparable(generated_catalog)
    )
    ready_conditions = (
        disk_catalog.get("schema") == HAYHASHVAPAH_MCP_CONNECTOR_CATALOG_SCHEMA_VERSION
        and disk_catalog.get("catalog_status") == "pass"
        and disk_catalog.get("integration_status") == "blocked_pending_exact_mcp_or_api_adapter_contract"
        and len(disk_catalog.get("public_references") or []) >= 5
        and int(disk_contract.get("tool_count") or 0) >= 6
        and int(disk_contract.get("disabled_by_default_tool_count") or 0) == int(disk_contract.get("tool_count") or 0)
        and bool(disk_contract.get("exact_repo_url_required"))
        and bool(disk_contract.get("exact_mcp_server_repo_url_required"))
        and disk_contract.get("known_fiscal_engine_source_repo_url") == "https://github.com/SamStep74/A1-Localization-AM"
        and bool(disk_github.get("fiscal_engine_repo_discovered"))
        and disk_github.get("fiscal_engine_repo_url") == "https://github.com/SamStep74/A1-Localization-AM"
        and bool(disk_github.get("owner_reported_mcp_available_on_samstep74_github"))
        and disk_github.get("auth_account") == "Armosphera"
        and int(disk_github.get("samstep74_visible_repo_count") or 0) == 10
        and int(disk_github.get("armosphere_visible_repo_count") or 0) == 20
        and int(disk_github.get("armosphere_private_repo_count") or 0) == 8
        and bool(disk_github.get("private_hayhashvapah_app_repo_discovered"))
        and disk_github.get("private_hayhashvapah_app_repo_url") == "https://github.com/Armosphera/A1-SMB-HH-HY-MAX"
        and disk_github.get("private_hayhashvapah_app_head") == "4f1dac9bf4763b267e07ef5a222fdff95a307d6e"
        and int(disk_github.get("private_hayhashvapah_app_tree_path_count") or 0) == 302
        and int(disk_github.get("private_hayhashvapah_app_mcp_code_hit_count") or 0) == 0
        and disk_github.get("private_hayhashvapah_suite_app_repo_ref") == "Armosphera/A1-Suite-Local-MAX@af8413b384299cb5292b066241dc5e7fedd6ace1"
        and disk_github.get("private_hayhashvapah_suite_app_path") == "apps/hayhashvapah"
        and int(disk_github.get("private_hayhashvapah_suite_hayhashvapah_path_count") or 0) == 27
        and not bool(disk_github.get("private_hayhashvapah_app_contains_mcp_server_entrypoint"))
        and bool(disk_github.get("exact_mcp_repo_url_required"))
        and not bool(disk_github.get("mcp_server_repo_discovered"))
        and disk_api_adapter.get("candidate_status") == "blocked_pending_http_api_adapter_contract_review"
        and disk_api_adapter.get("repo_url") == "https://github.com/Armosphera/A1-SMB-HH-HY-MAX"
        and disk_api_adapter.get("head_sha") == "4f1dac9bf4763b267e07ef5a222fdff95a307d6e"
        and disk_api_adapter.get("github_discovery_auth_account") == "Armosphera"
        and int(disk_api_adapter.get("tree_path_count") or 0) == 302
        and int(disk_api_adapter.get("mcp_code_hit_count") or 0) == 0
        and disk_api_adapter.get("proposed_transport") == "http_api"
        and not bool(disk_api_adapter.get("contains_mcp_server_entrypoint"))
        and not bool(disk_api_adapter.get("calls_enabled"))
        and not bool(disk_api_adapter.get("connects_to_taxservice"))
        and not bool(disk_api_adapter.get("stores_credentials"))
        and not bool(disk_api_adapter.get("stores_private_keys"))
        and not bool(disk_api_adapter.get("signs_einvoices"))
        and not bool(disk_api_adapter.get("submits_einvoices"))
        and not bool(disk_api_adapter.get("posts_journals"))
        and not bool(disk_api_adapter.get("creates_odoo_records"))
        and int(disk_api_adapter.get("endpoint_contract_count") or 0) == 14
        and int(disk_api_adapter.get("dry_run_reference_endpoint_count") or 0) == 8
        and int(disk_api_adapter.get("blocked_endpoint_count") or 0) == 4
        and len(disk_api_adapter.get("endpoint_contracts") or []) == 14
        and disk_api_dry_run.get("review_status") == "local_payload_endpoint_contract_review_ready"
        and disk_api_dry_run.get("odoo_model") == "l10n_am.einvoice.api.dry.run.review"
        and disk_api_dry_run.get("request_action_method") == "action_prepare_api_dry_run_review"
        and int(disk_api_dry_run.get("default_endpoint_count") or 0) == 8
        and disk_api_dry_run.get("payload_schema") == "odoo_armenia_hayhashvapah_einvoice_payload.v1"
        and disk_api_dry_run.get("payload_storage_policy") == "checksum_only_review_record"
        and disk_api_dry_run.get("response_storage_policy") == "no_response_body_storage"
        and not bool(disk_api_dry_run.get("calls_private_api"))
        and not bool(disk_api_dry_run.get("calls_mcp"))
        and not bool(disk_api_dry_run.get("connects_to_taxservice"))
        and not bool(disk_api_dry_run.get("stores_credentials"))
        and not bool(disk_api_dry_run.get("stores_private_keys"))
        and not bool(disk_api_dry_run.get("submits_einvoices"))
        and not bool(disk_api_dry_run.get("posts_journals"))
        and not bool(disk_api_dry_run.get("stores_response_body"))
        and disk_api_contract_review.get("review_status") == "ready_for_owner_review_when_dry_run_ready"
        and disk_api_contract_review.get("approval_status") == "blocked_pending_owner_review"
        and disk_api_contract_review.get("odoo_model") == "l10n_am.einvoice.api.adapter.contract.review"
        and disk_api_contract_review.get("dry_run_action_method") == "action_create_api_adapter_contract_review"
        and disk_api_contract_review.get("source_dry_run_model") == "l10n_am.einvoice.api.dry.run.review"
        and disk_api_contract_review.get("payload_schema") == "odoo_armenia_hayhashvapah_einvoice_payload.v1"
        and disk_api_contract_review.get("owner_answer_packet_ref") == "odoo-armenia-hayhashvapah-mcp-recommended-answer-packet-latest.json"
        and disk_api_contract_review.get("direct_private_app_repo_ref") == "Armosphera/A1-SMB-HH-HY-MAX@4f1dac9bf4763b267e07ef5a222fdff95a307d6e"
        and disk_api_contract_review.get("suite_app_repo_ref") == "Armosphera/A1-Suite-Local-MAX@af8413b384299cb5292b066241dc5e7fedd6ace1"
        and disk_api_contract_review.get("suite_app_path") == "apps/hayhashvapah"
        and int(disk_api_contract_review.get("suite_hayhashvapah_path_count") or 0) == 27
        and not bool(disk_api_contract_review.get("contains_mcp_server_entrypoint"))
        and not bool(disk_api_contract_review.get("payload_stored"))
        and not bool(disk_api_contract_review.get("response_body_stored"))
        and not bool(disk_api_contract_review.get("contract_body_stored"))
        and not bool(disk_api_contract_review.get("stores_response_body"))
        and not bool(disk_api_contract_review.get("calls_private_api"))
        and not bool(disk_api_contract_review.get("calls_mcp"))
        and not bool(disk_api_contract_review.get("starts_mcp_server"))
        and not bool(disk_api_contract_review.get("connects_to_taxservice"))
        and not bool(disk_api_contract_review.get("stores_credentials"))
        and not bool(disk_api_contract_review.get("stores_private_keys"))
        and not bool(disk_api_contract_review.get("submits_einvoices"))
        and not bool(disk_api_contract_review.get("posts_journals"))
        and not bool(disk_api_contract_review.get("creates_odoo_records"))
        and not bool(disk_api_contract_review.get("mutates_accounting_records"))
        and not bool(disk_api_contract_review.get("clears_owner_gates"))
        and not bool(disk_api_contract_review.get("files_tax_returns"))
        and int(disk_evidence.get("blocked_method_count") or 0) == 3
        and int(disk_evidence.get("safety_field_count") or 0) >= 6
        and bool(disk_evidence.get("has_connector_profile_model"))
        and bool(disk_evidence.get("has_api_adapter_candidate_model"))
        and bool(disk_evidence.get("has_private_app_source_fields"))
        and bool(disk_evidence.get("has_private_app_source_constants"))
        and bool(disk_evidence.get("has_payload_private_app_lineage"))
        and bool(disk_evidence.get("has_github_discovery_profile_fields"))
        and bool(disk_evidence.get("has_github_discovery_constants"))
        and bool(disk_evidence.get("has_github_discovery_payload_lineage"))
        and bool(disk_evidence.get("has_github_discovery_views"))
        and bool(disk_evidence.get("has_github_discovery_tests"))
        and bool(disk_evidence.get("has_private_api_adapter_candidate_seed"))
        and int(disk_evidence.get("seeded_api_adapter_candidate_count") or 0) >= 1
        and bool(disk_evidence.get("has_api_adapter_candidate_views"))
        and bool(disk_evidence.get("has_api_adapter_candidate_no_call_guard"))
        and bool(disk_evidence.get("has_api_adapter_candidate_tests"))
        and bool(disk_evidence.get("has_api_endpoint_contract_model"))
        and bool(disk_evidence.get("has_api_endpoint_contract_views"))
        and bool(disk_evidence.get("has_private_api_endpoint_contract_seed"))
        and int(disk_evidence.get("seeded_api_endpoint_contract_count") or 0) == 14
        and bool(disk_evidence.get("has_api_endpoint_contract_no_call_guard"))
        and bool(disk_evidence.get("has_api_endpoint_contract_readonly_access"))
        and bool(disk_evidence.get("has_api_endpoint_contract_tests"))
        and bool(disk_evidence.get("has_api_dry_run_review_model"))
        and bool(disk_evidence.get("has_api_dry_run_review_views"))
        and bool(disk_evidence.get("has_api_dry_run_review_access"))
        and bool(disk_evidence.get("has_api_dry_run_review_no_call_guard"))
        and int(disk_evidence.get("api_dry_run_review_safety_field_count") or 0) >= 14
        and bool(disk_evidence.get("has_api_dry_run_review_tests"))
        and bool(disk_evidence.get("has_api_adapter_contract_review_model"))
        and bool(disk_evidence.get("has_api_adapter_contract_review_views"))
        and bool(disk_evidence.get("has_api_adapter_contract_review_access"))
        and bool(disk_evidence.get("has_api_adapter_contract_review_no_call_guard"))
        and int(disk_evidence.get("api_adapter_contract_review_safety_field_count") or 0) >= 18
        and bool(disk_evidence.get("has_api_adapter_contract_review_tests"))
        and bool(disk_evidence.get("has_tool_contract_model"))
        and bool(disk_evidence.get("has_connector_request_model"))
        and bool(disk_evidence.get("has_answer_preview_model"))
        and bool(disk_evidence.get("has_answer_preview_wizard"))
        and int(disk_evidence.get("answer_preview_safety_field_count") or 0) >= 18
        and bool(disk_evidence.get("has_answer_preview_no_body_guard"))
        and bool(disk_evidence.get("has_request_tool_contract_link"))
        and bool(disk_evidence.get("has_tool_contract_schema_validation"))
        and bool(disk_evidence.get("has_payload_tool_contract_reference"))
        and int(disk_evidence.get("seeded_tool_contract_count") or 0) == int(disk_contract.get("tool_count") or 0)
        and bool(disk_evidence.get("has_fiscal_engine_source_fields"))
        and bool(disk_evidence.get("has_fiscal_engine_source_constants"))
        and bool(disk_evidence.get("has_payload_source_lineage"))
        and disk_evidence.get("has_payload_schema") == "odoo_armenia_hayhashvapah_einvoice_payload.v1"
        and bool(disk_evidence.get("has_payload_builder"))
        and bool(disk_evidence.get("has_disabled_seed_profile"))
        and bool(disk_evidence.get("has_required_tool_names"))
        and bool(disk_evidence.get("has_blocked_mcp_action"))
        and bool(disk_evidence.get("has_blocked_taxservice_action"))
        and bool(disk_evidence.get("has_focused_connector_tests"))
        and bool(disk_evidence.get("has_answer_preview_tests"))
        and int(disk_evidence.get("network_pattern_hit_count") or 0) == 0
        and disk_review.get("review_status") == "pass"
        and disk_review.get("production_status") == "blocked_pending_cpa_src_review"
        and bool(disk_review.get("tax_return_audit_only_ready"))
        and bool(disk_review.get("einvoice_local_only_ready"))
        and int(disk_review.get("answered_key_count") or 0) == 0
        and int(disk_review.get("expected_answer_key_count") or 0) == 9
        and len(disk_catalog.get("production_blockers") or []) == 7
        and disk_gates
        and all(status == "pass" for status in disk_gates.values())
        and safety_matches
        and disk_matches_shape
    )
    return {
        "path": str(catalog_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "ready_conditions": bool(ready_conditions),
        "generated": generated_catalog,
        "disk": disk_catalog,
        "disk_summary": {
            "public_reference_count": len(disk_catalog.get("public_references") or []),
            "fiscal_engine_repo_discovered": bool(disk_github.get("fiscal_engine_repo_discovered")),
            "mcp_server_repo_discovered": bool(disk_github.get("mcp_server_repo_discovered")),
            "owner_reported_mcp_available": bool(disk_github.get("owner_reported_mcp_available_on_samstep74_github")),
            "github_auth_account": disk_github.get("auth_account", ""),
            "samstep74_visible_repo_count": int(disk_github.get("samstep74_visible_repo_count") or 0),
            "armosphere_visible_repo_count": int(disk_github.get("armosphere_visible_repo_count") or 0),
            "armosphere_private_repo_count": int(disk_github.get("armosphere_private_repo_count") or 0),
            "private_hayhashvapah_app_repo_discovered": bool(disk_github.get("private_hayhashvapah_app_repo_discovered")),
            "private_hayhashvapah_app_contains_mcp_server": bool(disk_github.get("private_hayhashvapah_app_contains_mcp_server_entrypoint")),
            "private_hayhashvapah_app_tree_path_count": int(disk_github.get("private_hayhashvapah_app_tree_path_count") or 0),
            "private_hayhashvapah_app_mcp_code_hit_count": int(disk_github.get("private_hayhashvapah_app_mcp_code_hit_count") or 0),
            "private_hayhashvapah_suite_app_repo_ref": disk_github.get("private_hayhashvapah_suite_app_repo_ref", ""),
            "private_hayhashvapah_suite_app_path": disk_github.get("private_hayhashvapah_suite_app_path", ""),
            "private_hayhashvapah_suite_hayhashvapah_path_count": int(disk_github.get("private_hayhashvapah_suite_hayhashvapah_path_count") or 0),
            "api_adapter_candidate_status": disk_api_adapter.get("candidate_status", ""),
            "api_adapter_proposed_transport": disk_api_adapter.get("proposed_transport", ""),
            "api_adapter_calls_enabled": bool(disk_api_adapter.get("calls_enabled")),
            "api_adapter_connects_to_taxservice": bool(disk_api_adapter.get("connects_to_taxservice")),
            "api_adapter_tree_path_count": int(disk_api_adapter.get("tree_path_count") or 0),
            "api_adapter_mcp_code_hit_count": int(disk_api_adapter.get("mcp_code_hit_count") or 0),
            "api_endpoint_contract_count": int(disk_api_adapter.get("endpoint_contract_count") or 0),
            "api_endpoint_dry_run_reference_count": int(disk_api_adapter.get("dry_run_reference_endpoint_count") or 0),
            "api_endpoint_blocked_count": int(disk_api_adapter.get("blocked_endpoint_count") or 0),
            "api_endpoint_contract_table_count": len(disk_api_adapter.get("endpoint_contracts") or []),
            "api_dry_run_review_status": disk_api_dry_run.get("review_status", ""),
            "api_dry_run_review_model": disk_api_dry_run.get("odoo_model", ""),
            "api_dry_run_review_default_endpoint_count": int(disk_api_dry_run.get("default_endpoint_count") or 0),
            "api_dry_run_review_calls_private_api": bool(disk_api_dry_run.get("calls_private_api")),
            "api_dry_run_review_calls_mcp": bool(disk_api_dry_run.get("calls_mcp")),
            "api_dry_run_review_connects_to_taxservice": bool(disk_api_dry_run.get("connects_to_taxservice")),
            "api_dry_run_review_stores_response_body": bool(disk_api_dry_run.get("stores_response_body")),
            "api_adapter_contract_review_status": disk_api_contract_review.get("review_status", ""),
            "api_adapter_contract_review_approval_status": disk_api_contract_review.get("approval_status", ""),
            "api_adapter_contract_review_model": disk_api_contract_review.get("odoo_model", ""),
            "api_adapter_contract_review_suite_path": disk_api_contract_review.get("suite_app_path", ""),
            "api_adapter_contract_review_suite_path_count": int(disk_api_contract_review.get("suite_hayhashvapah_path_count") or 0),
            "api_adapter_contract_review_calls_private_api": bool(disk_api_contract_review.get("calls_private_api")),
            "api_adapter_contract_review_calls_mcp": bool(disk_api_contract_review.get("calls_mcp")),
            "api_adapter_contract_review_starts_mcp_server": bool(disk_api_contract_review.get("starts_mcp_server")),
            "api_adapter_contract_review_connects_to_taxservice": bool(disk_api_contract_review.get("connects_to_taxservice")),
            "api_adapter_contract_review_stores_response_body": bool(disk_api_contract_review.get("stores_response_body")),
            "api_adapter_contract_review_clears_owner_gates": bool(disk_api_contract_review.get("clears_owner_gates")),
            "exact_mcp_repo_url_required": bool(disk_github.get("exact_mcp_repo_url_required")),
            "visible_hayhashvapah_public_surface_count": len(disk_github.get("visible_hayhashvapah_public_surfaces") or []),
            "known_fiscal_engine_source_repo_url": disk_github.get("fiscal_engine_repo_url", ""),
            "tool_count": int(disk_contract.get("tool_count") or 0),
            "disabled_tool_count": int(disk_contract.get("disabled_by_default_tool_count") or 0),
            "blocked_method_count": int(disk_evidence.get("blocked_method_count") or 0),
            "safety_field_count": int(disk_evidence.get("safety_field_count") or 0),
            "connector_model_present": bool(
                disk_evidence.get("has_connector_profile_model")
                and disk_evidence.get("has_connector_request_model")
            ),
            "api_adapter_candidate_model_present": bool(disk_evidence.get("has_api_adapter_candidate_model")),
            "api_adapter_candidate_views_present": bool(disk_evidence.get("has_api_adapter_candidate_views")),
            "api_adapter_candidate_seed_count": int(disk_evidence.get("seeded_api_adapter_candidate_count") or 0),
            "api_adapter_candidate_no_call_guard_present": bool(disk_evidence.get("has_api_adapter_candidate_no_call_guard")),
            "api_adapter_candidate_tests_present": bool(disk_evidence.get("has_api_adapter_candidate_tests")),
            "api_endpoint_contract_model_present": bool(disk_evidence.get("has_api_endpoint_contract_model")),
            "api_endpoint_contract_views_present": bool(disk_evidence.get("has_api_endpoint_contract_views")),
            "api_endpoint_contract_seed_count": int(disk_evidence.get("seeded_api_endpoint_contract_count") or 0),
            "api_endpoint_contract_no_call_guard_present": bool(disk_evidence.get("has_api_endpoint_contract_no_call_guard")),
            "api_endpoint_contract_readonly_access_present": bool(disk_evidence.get("has_api_endpoint_contract_readonly_access")),
            "api_endpoint_contract_tests_present": bool(disk_evidence.get("has_api_endpoint_contract_tests")),
            "api_dry_run_review_model_present": bool(disk_evidence.get("has_api_dry_run_review_model")),
            "api_dry_run_review_views_present": bool(disk_evidence.get("has_api_dry_run_review_views")),
            "api_dry_run_review_access_present": bool(disk_evidence.get("has_api_dry_run_review_access")),
            "api_dry_run_review_no_call_guard_present": bool(disk_evidence.get("has_api_dry_run_review_no_call_guard")),
            "api_dry_run_review_safety_field_count": int(disk_evidence.get("api_dry_run_review_safety_field_count") or 0),
            "api_dry_run_review_tests_present": bool(disk_evidence.get("has_api_dry_run_review_tests")),
            "api_adapter_contract_review_model_present": bool(disk_evidence.get("has_api_adapter_contract_review_model")),
            "api_adapter_contract_review_views_present": bool(disk_evidence.get("has_api_adapter_contract_review_views")),
            "api_adapter_contract_review_access_present": bool(disk_evidence.get("has_api_adapter_contract_review_access")),
            "api_adapter_contract_review_no_call_guard_present": bool(disk_evidence.get("has_api_adapter_contract_review_no_call_guard")),
            "api_adapter_contract_review_safety_field_count": int(disk_evidence.get("api_adapter_contract_review_safety_field_count") or 0),
            "api_adapter_contract_review_tests_present": bool(disk_evidence.get("has_api_adapter_contract_review_tests")),
            "tool_contract_model_present": bool(disk_evidence.get("has_tool_contract_model")),
            "tool_contract_schema_guard_present": bool(disk_evidence.get("has_tool_contract_schema_validation")),
            "payload_tool_contract_reference_present": bool(disk_evidence.get("has_payload_tool_contract_reference")),
            "seeded_tool_contract_count": int(disk_evidence.get("seeded_tool_contract_count") or 0),
            "answer_preview_model_present": bool(disk_evidence.get("has_answer_preview_model")),
            "answer_preview_wizard_present": bool(disk_evidence.get("has_answer_preview_wizard")),
            "answer_preview_safety_field_count": int(disk_evidence.get("answer_preview_safety_field_count") or 0),
            "answer_preview_no_body_guard_present": bool(disk_evidence.get("has_answer_preview_no_body_guard")),
            "answer_preview_tests_present": bool(disk_evidence.get("has_answer_preview_tests")),
            "payload_contract_present": bool(
                disk_evidence.get("has_payload_schema") == "odoo_armenia_hayhashvapah_einvoice_payload.v1"
                and disk_evidence.get("has_payload_builder")
            ),
            "focused_tests_present": bool(disk_evidence.get("has_focused_connector_tests")),
            "fiscal_source_fields_present": bool(disk_evidence.get("has_fiscal_engine_source_fields")),
            "payload_source_lineage_present": bool(disk_evidence.get("has_payload_source_lineage")),
            "private_app_source_fields_present": bool(disk_evidence.get("has_private_app_source_fields")),
            "payload_private_app_lineage_present": bool(disk_evidence.get("has_payload_private_app_lineage")),
            "github_discovery_profile_fields_present": bool(disk_evidence.get("has_github_discovery_profile_fields")),
            "github_discovery_payload_lineage_present": bool(disk_evidence.get("has_github_discovery_payload_lineage")),
            "github_discovery_views_present": bool(disk_evidence.get("has_github_discovery_views")),
            "github_discovery_tests_present": bool(disk_evidence.get("has_github_discovery_tests")),
            "network_pattern_hit_count": int(disk_evidence.get("network_pattern_hit_count") or 0),
            "production_blocker_count": len(disk_catalog.get("production_blockers") or []),
            "answered_key_count": int(disk_review.get("answered_key_count") or 0),
            "expected_answer_key_count": int(disk_review.get("expected_answer_key_count") or 0),
        },
    }


def add_hayhashvapah_mcp_connector_catalog_gate(report: dict, root: Path) -> None:
    status = hayhashvapah_mcp_connector_catalog_status(root)
    report["hayhashvapah_mcp_connector_catalog"] = status
    disk = status["disk"] or {}
    summary = status["disk_summary"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["ready_conditions"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "hayhashvapah_mcp_connector_catalog_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"safety={status['safety_matches']}, catalog={disk.get('catalog_status') or 'none'}, "
            f"integration={disk.get('integration_status') or 'none'}, "
            f"references={summary.get('public_reference_count', 0)}, "
            f"fiscal_source_repo={summary.get('fiscal_engine_repo_discovered')}, "
            f"mcp_server_repo={summary.get('mcp_server_repo_discovered')}, "
            f"owner_reported_mcp={summary.get('owner_reported_mcp_available')}, "
            f"github_auth={summary.get('github_auth_account') or 'none'}, "
            f"samstep74_repos={summary.get('samstep74_visible_repo_count', 0)}, "
            f"armosphere_repos={summary.get('armosphere_visible_repo_count', 0)}, "
            f"armosphere_private={summary.get('armosphere_private_repo_count', 0)}, "
            f"private_app={summary.get('private_hayhashvapah_app_repo_discovered')}, "
            f"private_app_mcp={summary.get('private_hayhashvapah_app_contains_mcp_server')}, "
            f"private_app_tree_paths={summary.get('private_hayhashvapah_app_tree_path_count', 0)}, "
            f"private_app_mcp_hits={summary.get('private_hayhashvapah_app_mcp_code_hit_count', 0)}, "
            f"suite_app_ref={summary.get('private_hayhashvapah_suite_app_repo_ref') or 'none'}, "
            f"suite_app_path={summary.get('private_hayhashvapah_suite_app_path') or 'none'}, "
            f"suite_hh_paths={summary.get('private_hayhashvapah_suite_hayhashvapah_path_count', 0)}, "
            f"api_adapter={summary.get('api_adapter_candidate_status') or 'none'}, "
            f"api_transport={summary.get('api_adapter_proposed_transport') or 'none'}, "
            f"api_calls={summary.get('api_adapter_calls_enabled')}, "
            f"api_taxservice={summary.get('api_adapter_connects_to_taxservice')}, "
            f"api_tree_paths={summary.get('api_adapter_tree_path_count', 0)}, "
            f"api_mcp_hits={summary.get('api_adapter_mcp_code_hit_count', 0)}, "
            f"api_endpoint_contracts={summary.get('api_endpoint_contract_count', 0)}, "
            f"api_endpoint_table={summary.get('api_endpoint_contract_table_count', 0)}, "
            f"api_endpoint_dry_run={summary.get('api_endpoint_dry_run_reference_count', 0)}, "
            f"api_endpoint_blocked={summary.get('api_endpoint_blocked_count', 0)}, "
            f"api_dry_run_review={summary.get('api_dry_run_review_status') or 'none'}, "
            f"api_dry_run_model={summary.get('api_dry_run_review_model') or 'none'}, "
            f"api_dry_run_default_endpoints={summary.get('api_dry_run_review_default_endpoint_count', 0)}, "
            f"api_dry_run_calls={summary.get('api_dry_run_review_calls_private_api')}/{summary.get('api_dry_run_review_calls_mcp')}, "
            f"api_dry_run_taxservice={summary.get('api_dry_run_review_connects_to_taxservice')}, "
            f"api_dry_run_response_body={summary.get('api_dry_run_review_stores_response_body')}, "
            f"api_contract_review={summary.get('api_adapter_contract_review_status') or 'none'}, "
            f"api_contract_model={summary.get('api_adapter_contract_review_model') or 'none'}, "
            f"api_contract_suite_path={summary.get('api_adapter_contract_review_suite_path') or 'none'}, "
            f"api_contract_calls={summary.get('api_adapter_contract_review_calls_private_api')}/{summary.get('api_adapter_contract_review_calls_mcp')}, "
            f"api_contract_mcp_server={summary.get('api_adapter_contract_review_starts_mcp_server')}, "
            f"api_contract_taxservice={summary.get('api_adapter_contract_review_connects_to_taxservice')}, "
            f"api_contract_response_body={summary.get('api_adapter_contract_review_stores_response_body')}, "
            f"api_contract_clears_gates={summary.get('api_adapter_contract_review_clears_owner_gates')}, "
            f"exact_mcp_repo_required={summary.get('exact_mcp_repo_url_required')}, "
            f"tools={summary.get('disabled_tool_count', 0)}/{summary.get('tool_count', 0)} disabled, "
            f"blocked_methods={summary.get('blocked_method_count', 0)}, "
            f"safety_fields={summary.get('safety_field_count', 0)}, "
            f"connector_models={summary.get('connector_model_present')}, "
            f"api_adapter_model={summary.get('api_adapter_candidate_model_present')}, "
            f"api_adapter_views={summary.get('api_adapter_candidate_views_present')}, "
            f"api_adapter_seed={summary.get('api_adapter_candidate_seed_count', 0)}, "
            f"api_adapter_no_call={summary.get('api_adapter_candidate_no_call_guard_present')}, "
            f"api_adapter_tests={summary.get('api_adapter_candidate_tests_present')}, "
            f"api_endpoint_model={summary.get('api_endpoint_contract_model_present')}, "
            f"api_endpoint_views={summary.get('api_endpoint_contract_views_present')}, "
            f"api_endpoint_seed={summary.get('api_endpoint_contract_seed_count', 0)}, "
            f"api_endpoint_no_call={summary.get('api_endpoint_contract_no_call_guard_present')}, "
            f"api_endpoint_readonly_access={summary.get('api_endpoint_contract_readonly_access_present')}, "
            f"api_endpoint_tests={summary.get('api_endpoint_contract_tests_present')}, "
            f"api_dry_run_model_present={summary.get('api_dry_run_review_model_present')}, "
            f"api_dry_run_views={summary.get('api_dry_run_review_views_present')}, "
            f"api_dry_run_access={summary.get('api_dry_run_review_access_present')}, "
            f"api_dry_run_no_call={summary.get('api_dry_run_review_no_call_guard_present')}, "
            f"api_dry_run_safety_fields={summary.get('api_dry_run_review_safety_field_count', 0)}, "
            f"api_dry_run_tests={summary.get('api_dry_run_review_tests_present')}, "
            f"api_contract_model_present={summary.get('api_adapter_contract_review_model_present')}, "
            f"api_contract_views={summary.get('api_adapter_contract_review_views_present')}, "
            f"api_contract_access={summary.get('api_adapter_contract_review_access_present')}, "
            f"api_contract_no_call={summary.get('api_adapter_contract_review_no_call_guard_present')}, "
            f"api_contract_safety_fields={summary.get('api_adapter_contract_review_safety_field_count', 0)}, "
            f"api_contract_tests={summary.get('api_adapter_contract_review_tests_present')}, "
            f"tool_contract_model={summary.get('tool_contract_model_present')}, "
            f"seeded_tool_contracts={summary.get('seeded_tool_contract_count', 0)}, "
            f"answer_preview_model={summary.get('answer_preview_model_present')}, "
            f"answer_preview_wizard={summary.get('answer_preview_wizard_present')}, "
            f"answer_preview_safety_fields={summary.get('answer_preview_safety_field_count', 0)}, "
            f"answer_preview_no_body_guard={summary.get('answer_preview_no_body_guard_present')}, "
            f"tool_schema_guard={summary.get('tool_contract_schema_guard_present')}, "
            f"payload_tool_contract={summary.get('payload_tool_contract_reference_present')}, "
            f"source_fields={summary.get('fiscal_source_fields_present')}, "
            f"payload_source_lineage={summary.get('payload_source_lineage_present')}, "
            f"private_source_fields={summary.get('private_app_source_fields_present')}, "
            f"payload_private_lineage={summary.get('payload_private_app_lineage_present')}, "
            f"payload_contract={summary.get('payload_contract_present')}, "
            f"focused_tests={summary.get('focused_tests_present')}, "
            f"answer_preview_tests={summary.get('answer_preview_tests_present')}, "
            f"network_hits={summary.get('network_pattern_hit_count', 0)}, "
            f"answers={summary.get('answered_key_count', 0)}/{summary.get('expected_answer_key_count', 0)}, "
            f"blockers={summary.get('production_blocker_count', 0)}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def hayhashvapah_mcp_answer_packet_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-hayhashvapah-mcp-answer-packet-latest.json"
    generated_packet = build_hayhashvapah_mcp_answer_packet(report, root=root)
    loaded = read_json(packet_path)
    disk_packet = loaded.get("data") or {}
    generated_question_keys = [question.get("key") for question in generated_packet.get("questions", [])]
    disk_question_keys = [question.get("key") for question in disk_packet.get("questions", [])]
    generated_answer_keys = sorted((generated_packet.get("answer_template") or {}).get("answers") or {})
    disk_answer_keys = sorted((disk_packet.get("answer_template") or {}).get("answers") or {})
    filled_answer_count = 0
    answer_template = disk_packet.get("answer_template") or {}
    for value in (answer_template.get("answers") or {}).values():
        if str(value or "").strip():
            filled_answer_count += 1
    if str(answer_template.get("evidence") or "").strip():
        filled_answer_count += 1
    if str(answer_template.get("owner_notes") or "").strip():
        filled_answer_count += 1
    disk_safety = disk_packet.get("safety") or {}
    disk_live = disk_packet.get("live_evidence") or {}
    generated_live = generated_packet.get("live_evidence") or {}
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_packet.get("decision_id") == generated_packet["decision_id"]
        and disk_packet.get("title") == generated_packet["title"]
        and disk_packet.get("source_kind") == "operator_supplied"
        and disk_packet.get("recommended_default") == generated_packet["recommended_default"]
        and sorted(disk_packet.get("blocking_gates") or []) == sorted(generated_packet.get("blocking_gates") or [])
        and sorted(disk_packet.get("gate_names") or []) == sorted(generated_packet.get("gate_names") or [])
        and int(disk_packet.get("answer_key_count") or 0) == generated_packet["answer_key_count"]
        and disk_question_keys == generated_question_keys
        and disk_answer_keys == generated_answer_keys
        and int(disk_packet.get("filled_answer_count") or 0) == 0
        and filled_answer_count == 0
        and not bool(disk_packet.get("answer_body_filled"))
        and disk_live.get("summary") == generated_live.get("summary")
        and bool(disk_safety.get("read_only"))
        and bool(disk_safety.get("blank_template"))
        and not bool(disk_safety.get("stores_filled_answer_bodies"))
        and not bool(disk_safety.get("creates_odoo_records"))
        and not bool(disk_safety.get("clears_owner_gates"))
        and not bool(disk_safety.get("enables_mcp_calls"))
        and not bool(disk_safety.get("starts_mcp_server"))
        and not bool(disk_safety.get("connects_to_mcp"))
        and not bool(disk_safety.get("connects_to_taxservice"))
        and not bool(disk_safety.get("reads_credentials"))
        and not bool(disk_safety.get("stores_credentials"))
        and not bool(disk_safety.get("stores_certificates"))
        and not bool(disk_safety.get("stores_private_keys"))
        and not bool(disk_safety.get("signs_einvoices"))
        and not bool(disk_safety.get("submits_einvoices"))
        and not bool(disk_safety.get("polls_taxservice_status"))
        and not bool(disk_safety.get("cancels_einvoices"))
        and not bool(disk_safety.get("mutates_accounting_records"))
        and not bool(disk_safety.get("posts_journals"))
        and not bool(disk_safety.get("files_tax_returns"))
        and not bool(disk_safety.get("runs_model_calls"))
    )
    return {
        "path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "filled_answer_count": filled_answer_count,
        "generated": generated_packet,
        "disk": disk_packet,
    }


def add_hayhashvapah_mcp_answer_packet_gate(report: dict, root: Path) -> None:
    status = hayhashvapah_mcp_answer_packet_status(root, report)
    report["hayhashvapah_mcp_answer_packet"] = status
    generated = status["generated"]
    disk = status["disk"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "hayhashvapah_mcp_answer_packet_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"answer_keys={generated.get('answer_key_count', 0)}, "
            f"blocking_gates={len(generated.get('blocking_gates') or [])}, "
            f"filled_answers={status.get('filled_answer_count', 0)}, "
            f"source_kind={disk.get('source_kind') or 'none'}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def hayhashvapah_mcp_answer_validation_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-hayhashvapah-mcp-answer-packet-latest.json"
    validation_path = root / "docs" / "odoo-armenia-hayhashvapah-mcp-answer-validation-latest.json"
    expected_packet = build_hayhashvapah_mcp_answer_packet(report, root=root)
    if packet_path.exists():
        payload_text = packet_path.read_text(encoding="utf-8")
    else:
        payload_text = json.dumps(expected_packet, indent=2, sort_keys=True)
    expected_validation = validate_hayhashvapah_mcp_answer_payload(payload_text, expected_packet)
    loaded = read_json(validation_path)
    disk_validation = loaded.get("data") or {}
    safety_matches = (
        not bool(disk_validation.get("answer_body_stored"))
        and not bool(disk_validation.get("payload_stored"))
        and not bool(disk_validation.get("stores_filled_answer_bodies"))
        and not bool(disk_validation.get("creates_odoo_records"))
        and not bool(disk_validation.get("clears_owner_gates"))
        and not bool(disk_validation.get("enables_mcp_calls"))
        and not bool(disk_validation.get("starts_mcp_server"))
        and not bool(disk_validation.get("connects_to_mcp"))
        and not bool(disk_validation.get("connects_to_taxservice"))
        and not bool(disk_validation.get("reads_credentials"))
        and not bool(disk_validation.get("stores_credentials"))
        and not bool(disk_validation.get("stores_certificates"))
        and not bool(disk_validation.get("stores_private_keys"))
        and not bool(disk_validation.get("signs_einvoices"))
        and not bool(disk_validation.get("submits_einvoices"))
        and not bool(disk_validation.get("polls_taxservice_status"))
        and not bool(disk_validation.get("cancels_einvoices"))
        and not bool(disk_validation.get("mutates_accounting_records"))
        and not bool(disk_validation.get("posts_journals"))
        and not bool(disk_validation.get("files_tax_returns"))
        and not bool(disk_validation.get("runs_model_calls"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_validation.get("validation_status") == expected_validation["validation_status"]
        and disk_validation.get("payload_hash") == expected_validation["payload_hash"]
        and disk_validation.get("decision_id") == expected_validation["decision_id"]
        and disk_validation.get("title") == expected_validation["title"]
        and disk_validation.get("source_kind") == expected_validation["source_kind"]
        and sorted(disk_validation.get("blocking_gates") or []) == sorted(expected_validation.get("blocking_gates") or [])
        and int(disk_validation.get("expected_answer_key_count") or 0) == expected_validation["expected_answer_key_count"]
        and int(disk_validation.get("answered_key_count") or 0) == expected_validation["answered_key_count"]
        and int(disk_validation.get("missing_key_count") or 0) == expected_validation["missing_key_count"]
        and sorted(disk_validation.get("missing_keys") or []) == sorted(expected_validation["missing_keys"])
        and int(disk_validation.get("unknown_key_count") or 0) == expected_validation["unknown_key_count"]
        and sorted(disk_validation.get("unknown_keys") or []) == sorted(expected_validation["unknown_keys"])
        and int(disk_validation.get("mcp_contract_required_key_count") or 0) == expected_validation["mcp_contract_required_key_count"]
        and int(disk_validation.get("mcp_contract_answered_key_count") or 0) == expected_validation["mcp_contract_answered_key_count"]
        and int(disk_validation.get("mcp_contract_missing_key_count") or 0) == expected_validation["mcp_contract_missing_key_count"]
        and sorted(disk_validation.get("mcp_contract_missing_keys") or []) == sorted(expected_validation["mcp_contract_missing_keys"])
        and int(disk_validation.get("taxservice_required_key_count") or 0) == expected_validation["taxservice_required_key_count"]
        and int(disk_validation.get("taxservice_answered_key_count") or 0) == expected_validation["taxservice_answered_key_count"]
        and int(disk_validation.get("taxservice_missing_key_count") or 0) == expected_validation["taxservice_missing_key_count"]
        and sorted(disk_validation.get("taxservice_missing_keys") or []) == sorted(expected_validation["taxservice_missing_keys"])
        and int(disk_validation.get("security_policy_required_key_count") or 0) == expected_validation["security_policy_required_key_count"]
        and int(disk_validation.get("security_policy_answered_key_count") or 0) == expected_validation["security_policy_answered_key_count"]
        and int(disk_validation.get("security_policy_missing_key_count") or 0) == expected_validation["security_policy_missing_key_count"]
        and sorted(disk_validation.get("security_policy_missing_keys") or []) == sorted(expected_validation["security_policy_missing_keys"])
        and bool(disk_validation.get("exact_repo_url_present")) == expected_validation["exact_repo_url_present"]
        and bool(disk_validation.get("mcp_transport_present")) == expected_validation["mcp_transport_present"]
        and bool(disk_validation.get("tool_contract_review_present")) == expected_validation["tool_contract_review_present"]
        and bool(disk_validation.get("dry_run_scope_present")) == expected_validation["dry_run_scope_present"]
        and bool(disk_validation.get("sandbox_credentials_reference_present")) == expected_validation["sandbox_credentials_reference_present"]
        and bool(disk_validation.get("credential_policy_present")) == expected_validation["credential_policy_present"]
        and bool(disk_validation.get("certificate_policy_present")) == expected_validation["certificate_policy_present"]
        and bool(disk_validation.get("src_schema_mapping_present")) == expected_validation["src_schema_mapping_present"]
        and bool(disk_validation.get("signature_policy_present")) == expected_validation["signature_policy_present"]
        and bool(disk_validation.get("pilot_scope_present")) == expected_validation["pilot_scope_present"]
        and bool(disk_validation.get("live_submission_approval_present")) == expected_validation["live_submission_approval_present"]
        and bool(disk_validation.get("approval_status_present")) == expected_validation["approval_status_present"]
        and int(disk_validation.get("policy_answer_count") or 0) == expected_validation["policy_answer_count"]
        and bool(disk_validation.get("evidence_present")) == expected_validation["evidence_present"]
        and bool(disk_validation.get("owner_notes_present")) == expected_validation["owner_notes_present"]
        and int(disk_validation.get("header_error_count") or 0) == expected_validation["header_error_count"]
        and sorted(disk_validation.get("header_errors") or []) == sorted(expected_validation["header_errors"])
        and bool(disk_validation.get("ready_for_connector_contract_review")) == expected_validation["ready_for_connector_contract_review"]
        and bool(disk_validation.get("ready_for_dry_run_connector_review")) == expected_validation["ready_for_dry_run_connector_review"]
        and bool(disk_validation.get("ready_for_taxservice_sandbox_review")) == expected_validation["ready_for_taxservice_sandbox_review"]
        and bool(disk_validation.get("ready_for_live_submission_review")) == expected_validation["ready_for_live_submission_review"]
        and not bool(disk_validation.get("ready_for_production_use"))
        and safety_matches
    )
    return {
        "path": str(validation_path),
        "packet_path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "generated": expected_validation,
        "disk": disk_validation,
    }


def add_hayhashvapah_mcp_answer_validation_gate(report: dict, root: Path) -> None:
    status = hayhashvapah_mcp_answer_validation_status(root, report)
    report["hayhashvapah_mcp_answer_validation"] = status
    disk = status["disk"] or {}
    generated = status["generated"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "hayhashvapah_mcp_answer_validation_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('validation_status') or 'none'}, "
            f"answered={disk.get('answered_key_count', 0)}/{generated.get('expected_answer_key_count', 0)}, "
            f"mcp_contract_answered={disk.get('mcp_contract_answered_key_count', 0)}/{generated.get('mcp_contract_required_key_count', 0)}, "
            f"taxservice_answered={disk.get('taxservice_answered_key_count', 0)}/{generated.get('taxservice_required_key_count', 0)}, "
            f"security_answered={disk.get('security_policy_answered_key_count', 0)}/{generated.get('security_policy_required_key_count', 0)}, "
            f"evidence_present={disk.get('evidence_present')}, "
            f"contract_ready={disk.get('ready_for_connector_contract_review')}, "
            f"dry_run_ready={disk.get('ready_for_dry_run_connector_review')}, "
            f"sandbox_ready={disk.get('ready_for_taxservice_sandbox_review')}, "
            f"live_ready={disk.get('ready_for_live_submission_review')}, "
            f"production_ready={disk.get('ready_for_production_use')}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def hayhashvapah_mcp_recommended_answer_packet_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-hayhashvapah-mcp-recommended-answer-packet-latest.json"
    expected_packet = build_hayhashvapah_mcp_answer_packet(report, root=root)
    expected_keys = [question.get("key") for question in expected_packet.get("questions", [])]
    loaded = read_json(packet_path)
    disk_packet = loaded.get("data") or {}
    answer_template = disk_packet.get("answer_template") or {}
    answers = answer_template.get("answers") or {}
    answer_keys = sorted(answers)
    filled_answer_count = sum(1 for value in answers.values() if str(value or "").strip())
    safety = disk_packet.get("safety") or {}
    evidence_present = bool(str(disk_packet.get("evidence") or answer_template.get("evidence") or "").strip())
    owner_notes_present = bool(str(disk_packet.get("owner_notes") or answer_template.get("owner_notes") or "").strip())
    research_source_count = len(disk_packet.get("research_sources") or [])
    safety_matches = (
        not bool(safety.get("stores_real_credentials"))
        and not bool(safety.get("stores_credentials"))
        and not bool(safety.get("stores_certificates"))
        and not bool(safety.get("stores_private_keys"))
        and not bool(safety.get("enables_mcp_calls"))
        and not bool(safety.get("starts_mcp_server"))
        and not bool(safety.get("connects_to_mcp"))
        and not bool(safety.get("connects_to_taxservice"))
        and not bool(safety.get("signs_einvoices"))
        and not bool(safety.get("submits_einvoices"))
        and not bool(safety.get("polls_taxservice_status"))
        and not bool(safety.get("cancels_einvoices"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("files_tax_returns"))
        and not bool(safety.get("production_ready"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_packet.get("schema") == "odoo_armenia_hayhashvapah_mcp_recommended_answer_packet.v1"
        and disk_packet.get("source_packet_path") == "docs/odoo-armenia-hayhashvapah-mcp-answer-packet-latest.json"
        and disk_packet.get("decision_id") == expected_packet["decision_id"]
        and disk_packet.get("title") == expected_packet["title"]
        and disk_packet.get("recommendation_status") == "contract_review_only_runtime_blocked"
        and int(disk_packet.get("answer_key_count") or 0) == len(expected_keys)
        and int(disk_packet.get("filled_answer_count") or 0) == len(expected_keys)
        and filled_answer_count == len(expected_keys)
        and answer_keys == sorted(expected_keys)
        and answer_template.get("decision_id") == expected_packet["decision_id"]
        and answer_template.get("title") == expected_packet["title"]
        and answer_template.get("source_kind") == expected_packet["source_kind"]
        and sorted(answer_template.get("blocking_gates") or []) == sorted(expected_packet.get("blocking_gates") or [])
        and evidence_present
        and owner_notes_present
        and research_source_count >= 10
        and answers.get("mcp_transport") == "blocked"
        and answers.get("dry_run_payload_validation_scope") == "blocked"
        and answers.get("live_submission_approval_status") == "blocked"
        and answers.get("approval_status") == "blocked"
        and safety_matches
    )
    return {
        "path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "filled_answer_count": filled_answer_count,
        "research_source_count": research_source_count,
        "evidence_present": evidence_present,
        "owner_notes_present": owner_notes_present,
        "generated": expected_packet,
        "disk": disk_packet,
    }


def add_hayhashvapah_mcp_recommended_answer_packet_gate(report: dict, root: Path) -> None:
    status = hayhashvapah_mcp_recommended_answer_packet_status(root, report)
    report["hayhashvapah_mcp_recommended_answer_packet"] = status
    generated = status["generated"] or {}
    disk = status["disk"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "hayhashvapah_mcp_recommended_answer_packet_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('recommendation_status') or 'none'}, "
            f"answered={status.get('filled_answer_count', 0)}/{generated.get('answer_key_count', 0)}, "
            f"research_sources={status.get('research_source_count', 0)}, "
            f"evidence={status.get('evidence_present')}, "
            f"owner_notes={status.get('owner_notes_present')}, "
            f"safety={status['safety_matches']}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def hayhashvapah_mcp_recommended_answer_validation_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-hayhashvapah-mcp-recommended-answer-packet-latest.json"
    validation_path = root / "docs" / "odoo-armenia-hayhashvapah-mcp-recommended-answer-validation-latest.json"
    expected_packet = build_hayhashvapah_mcp_answer_packet(report, root=root)
    if packet_path.exists():
        payload_text = packet_path.read_text(encoding="utf-8")
    else:
        payload_text = json.dumps(expected_packet, indent=2, sort_keys=True)
    expected_validation = validate_hayhashvapah_mcp_answer_payload(payload_text, expected_packet)
    loaded = read_json(validation_path)
    disk_validation = loaded.get("data") or {}
    safety_matches = (
        not bool(disk_validation.get("answer_body_stored"))
        and not bool(disk_validation.get("payload_stored"))
        and not bool(disk_validation.get("stores_filled_answer_bodies"))
        and not bool(disk_validation.get("creates_odoo_records"))
        and not bool(disk_validation.get("clears_owner_gates"))
        and not bool(disk_validation.get("enables_mcp_calls"))
        and not bool(disk_validation.get("starts_mcp_server"))
        and not bool(disk_validation.get("connects_to_mcp"))
        and not bool(disk_validation.get("connects_to_taxservice"))
        and not bool(disk_validation.get("reads_credentials"))
        and not bool(disk_validation.get("stores_credentials"))
        and not bool(disk_validation.get("stores_certificates"))
        and not bool(disk_validation.get("stores_private_keys"))
        and not bool(disk_validation.get("signs_einvoices"))
        and not bool(disk_validation.get("submits_einvoices"))
        and not bool(disk_validation.get("polls_taxservice_status"))
        and not bool(disk_validation.get("cancels_einvoices"))
        and not bool(disk_validation.get("mutates_accounting_records"))
        and not bool(disk_validation.get("posts_journals"))
        and not bool(disk_validation.get("files_tax_returns"))
        and not bool(disk_validation.get("runs_model_calls"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_validation.get("validation_status") == expected_validation["validation_status"]
        and disk_validation.get("payload_hash") == expected_validation["payload_hash"]
        and disk_validation.get("decision_id") == expected_validation["decision_id"]
        and disk_validation.get("title") == expected_validation["title"]
        and disk_validation.get("source_kind") == expected_validation["source_kind"]
        and sorted(disk_validation.get("blocking_gates") or []) == sorted(expected_validation.get("blocking_gates") or [])
        and int(disk_validation.get("expected_answer_key_count") or 0) == expected_validation["expected_answer_key_count"]
        and int(disk_validation.get("answered_key_count") or 0) == expected_validation["answered_key_count"]
        and int(disk_validation.get("missing_key_count") or 0) == expected_validation["missing_key_count"]
        and sorted(disk_validation.get("missing_keys") or []) == sorted(expected_validation["missing_keys"])
        and int(disk_validation.get("unknown_key_count") or 0) == expected_validation["unknown_key_count"]
        and sorted(disk_validation.get("unknown_keys") or []) == sorted(expected_validation["unknown_keys"])
        and int(disk_validation.get("invalid_value_count") or 0) == expected_validation["invalid_value_count"]
        and sorted(disk_validation.get("invalid_values") or []) == sorted(expected_validation["invalid_values"])
        and int(disk_validation.get("mcp_contract_required_key_count") or 0) == expected_validation["mcp_contract_required_key_count"]
        and int(disk_validation.get("mcp_contract_answered_key_count") or 0) == expected_validation["mcp_contract_answered_key_count"]
        and int(disk_validation.get("taxservice_required_key_count") or 0) == expected_validation["taxservice_required_key_count"]
        and int(disk_validation.get("taxservice_answered_key_count") or 0) == expected_validation["taxservice_answered_key_count"]
        and int(disk_validation.get("security_policy_required_key_count") or 0) == expected_validation["security_policy_required_key_count"]
        and int(disk_validation.get("security_policy_answered_key_count") or 0) == expected_validation["security_policy_answered_key_count"]
        and bool(disk_validation.get("evidence_present")) == expected_validation["evidence_present"]
        and bool(disk_validation.get("owner_notes_present")) == expected_validation["owner_notes_present"]
        and bool(disk_validation.get("ready_for_connector_contract_review")) == expected_validation["ready_for_connector_contract_review"]
        and bool(disk_validation.get("ready_for_dry_run_connector_review")) == expected_validation["ready_for_dry_run_connector_review"]
        and bool(disk_validation.get("ready_for_taxservice_sandbox_review")) == expected_validation["ready_for_taxservice_sandbox_review"]
        and bool(disk_validation.get("ready_for_live_submission_review")) == expected_validation["ready_for_live_submission_review"]
        and not bool(disk_validation.get("ready_for_production_use"))
        and safety_matches
    )
    ready_conditions = (
        disk_matches_shape
        and disk_validation.get("validation_status") == "ready_for_review"
        and int(disk_validation.get("answered_key_count") or 0) == expected_validation["expected_answer_key_count"]
        and int(disk_validation.get("mcp_contract_answered_key_count") or 0) == expected_validation["mcp_contract_required_key_count"]
        and int(disk_validation.get("taxservice_answered_key_count") or 0) == expected_validation["taxservice_required_key_count"]
        and int(disk_validation.get("security_policy_answered_key_count") or 0) == expected_validation["security_policy_required_key_count"]
        and bool(disk_validation.get("evidence_present"))
        and bool(disk_validation.get("owner_notes_present"))
        and bool(disk_validation.get("ready_for_connector_contract_review"))
        and not bool(disk_validation.get("ready_for_dry_run_connector_review"))
        and not bool(disk_validation.get("ready_for_taxservice_sandbox_review"))
        and not bool(disk_validation.get("ready_for_live_submission_review"))
        and not bool(disk_validation.get("ready_for_production_use"))
        and safety_matches
    )
    return {
        "path": str(validation_path),
        "packet_path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "ready_conditions": bool(ready_conditions),
        "safety_matches": bool(safety_matches),
        "generated": expected_validation,
        "disk": disk_validation,
    }


def add_hayhashvapah_mcp_recommended_answer_validation_gate(report: dict, root: Path) -> None:
    status = hayhashvapah_mcp_recommended_answer_validation_status(root, report)
    report["hayhashvapah_mcp_recommended_answer_validation"] = status
    disk = status["disk"] or {}
    generated = status["generated"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["ready_conditions"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "hayhashvapah_mcp_recommended_answer_validation_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('validation_status') or 'none'}, "
            f"answered={disk.get('answered_key_count', 0)}/{generated.get('expected_answer_key_count', 0)}, "
            f"mcp_contract_answered={disk.get('mcp_contract_answered_key_count', 0)}/{generated.get('mcp_contract_required_key_count', 0)}, "
            f"taxservice_answered={disk.get('taxservice_answered_key_count', 0)}/{generated.get('taxservice_required_key_count', 0)}, "
            f"security_answered={disk.get('security_policy_answered_key_count', 0)}/{generated.get('security_policy_required_key_count', 0)}, "
            f"contract_ready={disk.get('ready_for_connector_contract_review')}, "
            f"dry_run_ready={disk.get('ready_for_dry_run_connector_review')}, "
            f"sandbox_ready={disk.get('ready_for_taxservice_sandbox_review')}, "
            f"live_ready={disk.get('ready_for_live_submission_review')}, "
            f"production_ready={disk.get('ready_for_production_use')}, "
            f"safety={status['safety_matches']}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def answer_body_storage_policy_answer_packet_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-answer-body-storage-policy-answer-packet-latest.json"
    generated_packet = build_answer_body_storage_policy_answer_packet(report)
    loaded = read_json(packet_path)
    disk_packet = loaded.get("data") or {}
    generated_question_keys = [question.get("key") for question in generated_packet.get("questions", [])]
    disk_question_keys = [question.get("key") for question in disk_packet.get("questions", [])]
    generated_answer_keys = sorted((generated_packet.get("answer_template") or {}).get("answers") or {})
    disk_answer_keys = sorted((disk_packet.get("answer_template") or {}).get("answers") or {})
    filled_answer_count = 0
    answer_template = disk_packet.get("answer_template") or {}
    for value in (answer_template.get("answers") or {}).values():
        if str(value or "").strip():
            filled_answer_count += 1
    if str(answer_template.get("evidence") or "").strip():
        filled_answer_count += 1
    if str(answer_template.get("owner_notes") or "").strip():
        filled_answer_count += 1
    disk_safety = disk_packet.get("safety") or {}
    disk_live = disk_packet.get("live_evidence") or {}
    generated_live = generated_packet.get("live_evidence") or {}
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_packet.get("decision_id") == generated_packet["decision_id"]
        and disk_packet.get("title") == generated_packet["title"]
        and disk_packet.get("source_kind") == "operator_supplied"
        and disk_packet.get("recommended_default") == generated_packet["recommended_default"]
        and sorted(disk_packet.get("blocking_gates") or []) == sorted(generated_packet.get("blocking_gates") or [])
        and sorted(disk_packet.get("gate_names") or []) == sorted(generated_packet.get("gate_names") or [])
        and int(disk_packet.get("answer_key_count") or 0) == generated_packet["answer_key_count"]
        and disk_question_keys == generated_question_keys
        and disk_answer_keys == generated_answer_keys
        and int(disk_packet.get("filled_answer_count") or 0) == 0
        and filled_answer_count == 0
        and not bool(disk_packet.get("answer_body_filled"))
        and disk_live.get("storage_evidence_summary") == generated_live.get("storage_evidence_summary")
        and bool(disk_safety.get("read_only"))
        and bool(disk_safety.get("blank_template"))
        and not bool(disk_safety.get("stores_filled_answer_bodies"))
        and not bool(disk_safety.get("creates_odoo_records"))
        and not bool(disk_safety.get("clears_owner_gates"))
        and not bool(disk_safety.get("enables_answer_body_storage"))
        and not bool(disk_safety.get("writes_attachments"))
        and not bool(disk_safety.get("writes_private_storage"))
        and not bool(disk_safety.get("changes_access_policy"))
        and not bool(disk_safety.get("stores_credentials"))
        and not bool(disk_safety.get("calls_external_services"))
        and not bool(disk_safety.get("runs_model_calls"))
        and not bool(disk_safety.get("posts_journals"))
        and not bool(disk_safety.get("files_submissions"))
    )
    return {
        "path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "filled_answer_count": filled_answer_count,
        "generated": generated_packet,
        "disk": disk_packet,
    }


def add_answer_body_storage_policy_answer_packet_gate(report: dict, root: Path) -> None:
    status = answer_body_storage_policy_answer_packet_status(root, report)
    report["answer_body_storage_policy_answer_packet"] = status
    generated = status["generated"]
    disk = status["disk"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "answer_body_storage_policy_answer_packet_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"answer_keys={generated.get('answer_key_count', 0)}, "
            f"blocking_gates={len(generated.get('blocking_gates') or [])}, "
            f"filled_answers={status.get('filled_answer_count', 0)}, "
            f"source_kind={disk.get('source_kind') or 'none'}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def answer_body_storage_policy_answer_validation_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-answer-body-storage-policy-answer-packet-latest.json"
    validation_path = root / "docs" / "odoo-armenia-answer-body-storage-policy-answer-validation-latest.json"
    expected_packet = build_answer_body_storage_policy_answer_packet(report)
    if packet_path.exists():
        payload_text = packet_path.read_text(encoding="utf-8")
    else:
        payload_text = json.dumps(expected_packet, indent=2, sort_keys=True)
    expected_validation = validate_answer_body_storage_policy_answer_payload(payload_text, expected_packet)
    loaded = read_json(validation_path)
    disk_validation = loaded.get("data") or {}
    safety_matches = (
        not bool(disk_validation.get("answer_body_stored"))
        and not bool(disk_validation.get("payload_stored"))
        and not bool(disk_validation.get("stores_filled_answer_bodies"))
        and not bool(disk_validation.get("creates_odoo_records"))
        and not bool(disk_validation.get("clears_owner_gates"))
        and not bool(disk_validation.get("enables_answer_body_storage"))
        and not bool(disk_validation.get("writes_attachments"))
        and not bool(disk_validation.get("writes_private_storage"))
        and not bool(disk_validation.get("changes_access_policy"))
        and not bool(disk_validation.get("stores_credentials"))
        and not bool(disk_validation.get("calls_external_services"))
        and not bool(disk_validation.get("runs_model_calls"))
        and not bool(disk_validation.get("posts_journals"))
        and not bool(disk_validation.get("files_submissions"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_validation.get("validation_status") == expected_validation["validation_status"]
        and disk_validation.get("payload_hash") == expected_validation["payload_hash"]
        and disk_validation.get("decision_id") == expected_validation["decision_id"]
        and disk_validation.get("title") == expected_validation["title"]
        and disk_validation.get("source_kind") == expected_validation["source_kind"]
        and sorted(disk_validation.get("blocking_gates") or []) == sorted(expected_validation.get("blocking_gates") or [])
        and int(disk_validation.get("expected_answer_key_count") or 0) == expected_validation["expected_answer_key_count"]
        and int(disk_validation.get("answered_key_count") or 0) == expected_validation["answered_key_count"]
        and int(disk_validation.get("missing_key_count") or 0) == expected_validation["missing_key_count"]
        and sorted(disk_validation.get("missing_keys") or []) == sorted(expected_validation["missing_keys"])
        and int(disk_validation.get("unknown_key_count") or 0) == expected_validation["unknown_key_count"]
        and sorted(disk_validation.get("unknown_keys") or []) == sorted(expected_validation["unknown_keys"])
        and int(disk_validation.get("storage_policy_required_key_count") or 0) == expected_validation["storage_policy_required_key_count"]
        and int(disk_validation.get("storage_policy_answered_key_count") or 0) == expected_validation["storage_policy_answered_key_count"]
        and int(disk_validation.get("storage_policy_missing_key_count") or 0) == expected_validation["storage_policy_missing_key_count"]
        and sorted(disk_validation.get("storage_policy_missing_keys") or []) == sorted(expected_validation["storage_policy_missing_keys"])
        and int(disk_validation.get("private_storage_required_key_count") or 0) == expected_validation["private_storage_required_key_count"]
        and int(disk_validation.get("private_storage_answered_key_count") or 0) == expected_validation["private_storage_answered_key_count"]
        and int(disk_validation.get("private_storage_missing_key_count") or 0) == expected_validation["private_storage_missing_key_count"]
        and sorted(disk_validation.get("private_storage_missing_keys") or []) == sorted(expected_validation["private_storage_missing_keys"])
        and bool(disk_validation.get("evidence_present")) == expected_validation["evidence_present"]
        and bool(disk_validation.get("owner_notes_present")) == expected_validation["owner_notes_present"]
        and bool(disk_validation.get("storage_policy_present")) == expected_validation["storage_policy_present"]
        and bool(disk_validation.get("allowed_storage_location_present")) == expected_validation["allowed_storage_location_present"]
        and bool(disk_validation.get("encryption_required_present")) == expected_validation["encryption_required_present"]
        and bool(disk_validation.get("retention_policy_present")) == expected_validation["retention_policy_present"]
        and bool(disk_validation.get("operator_access_policy_present")) == expected_validation["operator_access_policy_present"]
        and bool(disk_validation.get("approval_status_present")) == expected_validation["approval_status_present"]
        and int(disk_validation.get("policy_answer_count") or 0) == expected_validation["policy_answer_count"]
        and int(disk_validation.get("header_error_count") or 0) == expected_validation["header_error_count"]
        and sorted(disk_validation.get("header_errors") or []) == sorted(expected_validation["header_errors"])
        and bool(disk_validation.get("ready_for_storage_policy_review")) == expected_validation["ready_for_storage_policy_review"]
        and bool(disk_validation.get("ready_for_private_storage_review")) == expected_validation["ready_for_private_storage_review"]
        and bool(disk_validation.get("ready_for_operator_evidence_review")) == expected_validation["ready_for_operator_evidence_review"]
        and not bool(disk_validation.get("ready_for_production_use"))
        and safety_matches
    )
    return {
        "path": str(validation_path),
        "packet_path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "generated": expected_validation,
        "disk": disk_validation,
    }


def add_answer_body_storage_policy_answer_validation_gate(report: dict, root: Path) -> None:
    status = answer_body_storage_policy_answer_validation_status(root, report)
    report["answer_body_storage_policy_answer_validation"] = status
    disk = status["disk"] or {}
    generated = status["generated"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "answer_body_storage_policy_answer_validation_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('validation_status') or 'none'}, "
            f"answered={disk.get('answered_key_count', 0)}/{generated.get('expected_answer_key_count', 0)}, "
            f"storage_policy_answered={disk.get('storage_policy_answered_key_count', 0)}/{generated.get('storage_policy_required_key_count', 0)}, "
            f"private_storage_answered={disk.get('private_storage_answered_key_count', 0)}/{generated.get('private_storage_required_key_count', 0)}, "
            f"evidence_present={disk.get('evidence_present')}, "
            f"storage_ready={disk.get('ready_for_storage_policy_review')}, "
            f"private_storage_ready={disk.get('ready_for_private_storage_review')}, "
            f"operator_evidence_ready={disk.get('ready_for_operator_evidence_review')}, "
            f"production_ready={disk.get('ready_for_production_use')}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def focused_owner_answer_packet_coverage_status(root: Path, report: dict) -> dict:
    coverage_path = root / "docs" / "odoo-armenia-focused-owner-answer-packet-coverage-latest.json"
    expected_owner_packet = build_owner_decision_packet(report)
    expected_coverage = build_focused_owner_answer_packet_coverage(root, expected_owner_packet)
    loaded = read_json(coverage_path)
    disk_coverage = loaded.get("data") or {}
    expected_rows = {
        row.get("decision_id"): row
        for row in expected_coverage.get("decisions") or []
    }
    disk_rows = {
        row.get("decision_id"): row
        for row in disk_coverage.get("decisions") or []
    }
    row_ids_match = sorted(disk_rows) == sorted(expected_rows)
    row_shapes_match = row_ids_match and all(
        bool(disk_rows[decision_id].get("covered")) == bool(expected_rows[decision_id].get("covered"))
        and int(disk_rows[decision_id].get("owner_answer_key_count") or 0) == int(expected_rows[decision_id].get("owner_answer_key_count") or 0)
        and int(disk_rows[decision_id].get("packet_answer_key_count") or 0) == int(expected_rows[decision_id].get("packet_answer_key_count") or 0)
        and int(disk_rows[decision_id].get("matched_answer_key_count") or 0) == int(expected_rows[decision_id].get("matched_answer_key_count") or 0)
        and int(disk_rows[decision_id].get("missing_packet_key_count") or 0) == int(expected_rows[decision_id].get("missing_packet_key_count") or 0)
        and sorted(disk_rows[decision_id].get("missing_packet_keys") or []) == sorted(expected_rows[decision_id].get("missing_packet_keys") or [])
        and int(disk_rows[decision_id].get("extra_packet_key_count") or 0) == int(expected_rows[decision_id].get("extra_packet_key_count") or 0)
        and sorted(disk_rows[decision_id].get("extra_packet_keys") or []) == sorted(expected_rows[decision_id].get("extra_packet_keys") or [])
        and bool(disk_rows[decision_id].get("packet_shape_matches")) == bool(expected_rows[decision_id].get("packet_shape_matches"))
        and bool(disk_rows[decision_id].get("validation_shape_matches")) == bool(expected_rows[decision_id].get("validation_shape_matches"))
        and disk_rows[decision_id].get("validation_status") == expected_rows[decision_id].get("validation_status")
        and int(disk_rows[decision_id].get("validation_answered_key_count") or 0) == int(expected_rows[decision_id].get("validation_answered_key_count") or 0)
        and not bool(disk_rows[decision_id].get("validation_ready_for_production_use"))
        and not (disk_rows[decision_id].get("packet_side_effect_flags") or [])
        and not (disk_rows[decision_id].get("validation_side_effect_flags") or [])
        for decision_id in expected_rows
    )
    safety = disk_coverage.get("safety") or {}
    safety_matches = (
        bool(safety.get("metadata_only"))
        and not bool(safety.get("answer_values_included"))
        and not bool(safety.get("stores_filled_answer_bodies"))
        and not bool(safety.get("creates_odoo_records"))
        and not bool(safety.get("clears_owner_gates"))
        and not bool(safety.get("calls_external_services"))
        and not bool(safety.get("runs_model_calls"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("files_submissions"))
        and not bool(safety.get("imports_source_rows"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and bool(disk_coverage.get("coverage_complete")) == expected_coverage["coverage_complete"]
        and bool(disk_coverage.get("coverage_complete"))
        and int(disk_coverage.get("decision_count") or 0) == expected_coverage["decision_count"]
        and int(disk_coverage.get("expected_focused_packet_count") or 0) == expected_coverage["expected_focused_packet_count"]
        and int(disk_coverage.get("covered_decision_count") or 0) == expected_coverage["covered_decision_count"]
        and int(disk_coverage.get("packet_artifact_count") or 0) == expected_coverage["packet_artifact_count"]
        and int(disk_coverage.get("validation_artifact_count") or 0) == expected_coverage["validation_artifact_count"]
        and int(disk_coverage.get("owner_answer_key_count") or 0) == expected_coverage["owner_answer_key_count"]
        and int(disk_coverage.get("focused_answer_key_count") or 0) == expected_coverage["focused_answer_key_count"]
        and int(disk_coverage.get("matched_answer_key_count") or 0) == expected_coverage["matched_answer_key_count"]
        and int(disk_coverage.get("missing_decision_count") or 0) == expected_coverage["missing_decision_count"]
        and sorted(disk_coverage.get("missing_decisions") or []) == sorted(expected_coverage["missing_decisions"])
        and int(disk_coverage.get("unexpected_decision_count") or 0) == expected_coverage["unexpected_decision_count"]
        and sorted(disk_coverage.get("unexpected_decisions") or []) == sorted(expected_coverage["unexpected_decisions"])
        and int(disk_coverage.get("missing_packet_key_count_total") or 0) == expected_coverage["missing_packet_key_count_total"]
        and int(disk_coverage.get("extra_packet_key_count_total") or 0) == expected_coverage["extra_packet_key_count_total"]
        and int(disk_coverage.get("packet_side_effect_flag_count") or 0) == 0
        and int(disk_coverage.get("validation_side_effect_flag_count") or 0) == 0
        and not bool(disk_coverage.get("ready_for_operator_bundle_preview"))
        and not bool(disk_coverage.get("ready_for_production_use"))
        and row_shapes_match
        and safety_matches
    )
    return {
        "path": str(coverage_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "generated": expected_coverage,
        "disk": disk_coverage,
    }


def add_focused_owner_answer_packet_coverage_gate(report: dict, root: Path) -> None:
    status = focused_owner_answer_packet_coverage_status(root, report)
    report["focused_owner_answer_packet_coverage"] = status
    disk = status["disk"] or {}
    generated = status["generated"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "focused_owner_answer_packet_coverage_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"coverage_complete={disk.get('coverage_complete')}, "
            f"covered_decisions={disk.get('covered_decision_count', 0)}/{generated.get('expected_focused_packet_count', 0)}, "
            f"matched_keys={disk.get('matched_answer_key_count', 0)}/{generated.get('owner_answer_key_count', 0)}, "
            f"missing_decisions={disk.get('missing_decision_count', 0)}, "
            f"missing_keys={disk.get('missing_packet_key_count_total', 0)}, "
            f"extra_keys={disk.get('extra_packet_key_count_total', 0)}, "
            f"side_effects={disk.get('packet_side_effect_flag_count', 0)}/{disk.get('validation_side_effect_flag_count', 0)}, "
            f"operator_bundle_ready={disk.get('ready_for_operator_bundle_preview')}, "
            f"production_ready={disk.get('ready_for_production_use')}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def first_source_bundle_bridge_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-first-source-answer-packet-latest.json"
    bridge_path = root / "docs" / "odoo-armenia-first-source-bundle-bridge-latest.json"
    generated_items = load_operator_evidence_items(root / OPERATOR_EVIDENCE_ITEM_XML)
    source_questions = load_first_source_questions(root / FIRST_SOURCE_QUESTION_XML)
    source_intake_required_keys = load_required_source_question_keys(root / FIRST_SOURCE_QUESTION_XML)
    first_source_packet = build_first_source_answer_packet(
        generated_items,
        source_questions,
        source_intake_required_keys,
        report,
    )
    operator_bundle_template = build_operator_evidence_bundle_template(
        generated_items,
        report,
    )
    if packet_path.exists():
        payload_text = packet_path.read_text(encoding="utf-8")
    else:
        payload_text = json.dumps(first_source_packet, indent=2, sort_keys=True)
    expected_bridge = build_first_source_bundle_bridge(
        payload_text,
        first_source_packet,
        operator_bundle_template,
    )
    loaded = read_json(bridge_path)
    disk_bridge = loaded.get("data") or {}
    disk_safety = disk_bridge.get("safety") or {}
    disk_descriptor = disk_bridge.get("redacted_patch_descriptor") or {}
    expected_descriptor = expected_bridge.get("redacted_patch_descriptor") or {}
    safety_matches = (
        bool(disk_safety.get("metadata_only"))
        and not bool(disk_safety.get("answer_values_included"))
        and not bool(disk_safety.get("stores_filled_answer_bodies"))
        and not bool(disk_safety.get("creates_odoo_records"))
        and not bool(disk_safety.get("creates_source_intake"))
        and not bool(disk_safety.get("creates_source_profile"))
        and not bool(disk_safety.get("clears_owner_gates"))
        and not bool(disk_safety.get("calls_external_services"))
        and not bool(disk_safety.get("posts_journals"))
        and not bool(disk_safety.get("runs_model_calls"))
        and not bool(disk_safety.get("imports_source_rows"))
    )
    descriptor_matches = (
        disk_descriptor.get("target_bundle_item_name") == expected_descriptor.get("target_bundle_item_name")
        and disk_descriptor.get("target_blocking_gate") == expected_descriptor.get("target_blocking_gate")
        and disk_descriptor.get("target_module") == expected_descriptor.get("target_module")
        and int(disk_descriptor.get("matched_answer_key_count") or 0) == int(expected_descriptor.get("matched_answer_key_count") or 0)
        and not bool(disk_descriptor.get("answer_values_included"))
        and not bool(disk_descriptor.get("evidence_value_included"))
        and not bool(disk_descriptor.get("owner_notes_value_included"))
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_bridge.get("payload_hash") == expected_bridge["payload_hash"]
        and disk_bridge.get("source_kind") == expected_bridge["source_kind"]
        and disk_bridge.get("focused_packet_item_name") == expected_bridge["focused_packet_item_name"]
        and disk_bridge.get("target_bundle_item_name") == expected_bridge["target_bundle_item_name"]
        and bool(disk_bridge.get("target_bundle_item_present")) == expected_bridge["target_bundle_item_present"]
        and int(disk_bridge.get("operator_bundle_item_count") or 0) == expected_bridge["operator_bundle_item_count"]
        and int(disk_bridge.get("operator_bundle_answer_key_count_total") or 0) == expected_bridge["operator_bundle_answer_key_count_total"]
        and int(disk_bridge.get("focused_answer_key_count") or 0) == expected_bridge["focused_answer_key_count"]
        and int(disk_bridge.get("bundle_item_answer_key_count") or 0) == expected_bridge["bundle_item_answer_key_count"]
        and int(disk_bridge.get("matched_answer_key_count") or 0) == expected_bridge["matched_answer_key_count"]
        and int(disk_bridge.get("missing_from_bundle_key_count") or 0) == expected_bridge["missing_from_bundle_key_count"]
        and sorted(disk_bridge.get("missing_from_bundle_keys") or []) == sorted(expected_bridge["missing_from_bundle_keys"])
        and int(disk_bridge.get("extra_bundle_key_count") or 0) == expected_bridge["extra_bundle_key_count"]
        and sorted(disk_bridge.get("extra_bundle_keys") or []) == sorted(expected_bridge["extra_bundle_keys"])
        and int(disk_bridge.get("source_intake_required_key_count") or 0) == expected_bridge["source_intake_required_key_count"]
        and int(disk_bridge.get("source_intake_answered_key_count") or 0) == expected_bridge["source_intake_answered_key_count"]
        and int(disk_bridge.get("source_intake_missing_key_count") or 0) == expected_bridge["source_intake_missing_key_count"]
        and disk_bridge.get("validation_status") == expected_bridge["validation_status"]
        and int(disk_bridge.get("answered_key_count") or 0) == expected_bridge["answered_key_count"]
        and int(disk_bridge.get("missing_key_count") or 0) == expected_bridge["missing_key_count"]
        and int(disk_bridge.get("unknown_key_count") or 0) == expected_bridge["unknown_key_count"]
        and bool(disk_bridge.get("evidence_present")) == expected_bridge["evidence_present"]
        and bool(disk_bridge.get("owner_notes_present")) == expected_bridge["owner_notes_present"]
        and bool(disk_bridge.get("approval_phrase_present")) == expected_bridge["approval_phrase_present"]
        and bool(disk_bridge.get("ready_for_source_answer_import")) == expected_bridge["ready_for_source_answer_import"]
        and bool(disk_bridge.get("ready_for_owner_approval_review")) == expected_bridge["ready_for_owner_approval_review"]
        and bool(disk_bridge.get("focused_item_can_populate_bundle_item")) == expected_bridge["focused_item_can_populate_bundle_item"]
        and bool(disk_bridge.get("ready_for_bundle_item_preview")) == expected_bridge["ready_for_bundle_item_preview"]
        and not bool(disk_bridge.get("ready_for_full_operator_bundle_preview"))
        and not bool(disk_bridge.get("ready_for_profile_creation"))
        and descriptor_matches
        and safety_matches
    )
    return {
        "path": str(bridge_path),
        "packet_path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "generated": expected_bridge,
        "disk": disk_bridge,
    }


def add_first_source_bundle_bridge_gate(report: dict, root: Path) -> None:
    status = first_source_bundle_bridge_status(root, report)
    report["first_source_bundle_bridge"] = status
    disk = status["disk"] or {}
    generated = status["generated"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "first_source_bundle_bridge_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('validation_status') or 'none'}, "
            f"matched={disk.get('matched_answer_key_count', 0)}/{generated.get('focused_answer_key_count', 0)}, "
            f"missing_from_bundle={disk.get('missing_from_bundle_key_count', 0)}, "
            f"extra_bundle_keys={disk.get('extra_bundle_key_count', 0)}, "
            f"source_intake_answered={disk.get('source_intake_answered_key_count', 0)}/{generated.get('source_intake_required_key_count', 0)}, "
            f"can_populate={disk.get('focused_item_can_populate_bundle_item')}, "
            f"bundle_item_ready={disk.get('ready_for_bundle_item_preview')}, "
            f"full_bundle_ready={disk.get('ready_for_full_operator_bundle_preview')}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def first_source_intake_projection_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-first-source-answer-packet-latest.json"
    projection_path = root / "docs" / "odoo-armenia-first-source-intake-projection-latest.json"
    generated_items = load_operator_evidence_items(root / OPERATOR_EVIDENCE_ITEM_XML)
    source_questions = load_first_source_questions(root / FIRST_SOURCE_QUESTION_XML)
    source_intake_required_keys = load_required_source_question_keys(root / FIRST_SOURCE_QUESTION_XML)
    first_source_packet = build_first_source_answer_packet(
        generated_items,
        source_questions,
        source_intake_required_keys,
        report,
    )
    source_answer_templates = load_source_answer_templates(
        root / SOURCE_ANSWER_TEMPLATE_XML
    )
    if packet_path.exists():
        payload_text = packet_path.read_text(encoding="utf-8")
    else:
        payload_text = json.dumps(first_source_packet, indent=2, sort_keys=True)
    expected_projection = build_first_source_intake_projection(
        payload_text,
        first_source_packet,
        source_questions,
        source_answer_templates,
    )
    loaded = read_json(projection_path)
    disk_projection = loaded.get("data") or {}
    disk_safety = disk_projection.get("safety") or {}
    disk_descriptor = disk_projection.get("redacted_payload_descriptor") or {}
    expected_descriptor = expected_projection.get("redacted_payload_descriptor") or {}
    candidate_key = lambda row: (row.get("id", ""), row.get("source_family", ""), row.get("import_mode", ""))
    safety_matches = (
        bool(disk_safety.get("metadata_only"))
        and not bool(disk_safety.get("answer_values_included"))
        and not bool(disk_safety.get("source_family_value_included"))
        and not bool(disk_safety.get("import_mode_value_included"))
        and not bool(disk_safety.get("stores_filled_answer_bodies"))
        and not bool(disk_safety.get("creates_odoo_records"))
        and not bool(disk_safety.get("creates_source_intake"))
        and not bool(disk_safety.get("creates_source_profile"))
        and not bool(disk_safety.get("creates_mappings"))
        and not bool(disk_safety.get("confirms_batches"))
        and not bool(disk_safety.get("publishes_reports"))
        and not bool(disk_safety.get("clears_owner_gates"))
        and not bool(disk_safety.get("calls_external_services"))
        and not bool(disk_safety.get("posts_journals"))
        and not bool(disk_safety.get("runs_model_calls"))
        and not bool(disk_safety.get("imports_source_rows"))
    )
    descriptor_matches = (
        disk_descriptor.get("schema") == expected_descriptor.get("schema") == SOURCE_ANSWER_SCHEMA_VERSION
        and disk_descriptor.get("answers_list_shape") == expected_descriptor.get("answers_list_shape")
        and not bool(disk_descriptor.get("answer_values_included"))
        and not bool(disk_descriptor.get("source_family_value_included"))
        and not bool(disk_descriptor.get("import_mode_value_included"))
        and int(disk_descriptor.get("target_field_count") or 0) == int(expected_descriptor.get("target_field_count") or 0)
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_projection.get("payload_hash") == expected_projection["payload_hash"]
        and disk_projection.get("source_answer_schema_version") == expected_projection["source_answer_schema_version"] == SOURCE_ANSWER_SCHEMA_VERSION
        and bool(disk_projection.get("payload_json_ok")) == expected_projection["payload_json_ok"]
        and int(disk_projection.get("focused_answer_key_count") or 0) == expected_projection["focused_answer_key_count"]
        and int(disk_projection.get("source_intake_required_key_count") or 0) == expected_projection["source_intake_required_key_count"]
        and int(disk_projection.get("source_intake_answered_key_count") or 0) == expected_projection["source_intake_answered_key_count"]
        and int(disk_projection.get("source_intake_missing_key_count") or 0) == expected_projection["source_intake_missing_key_count"]
        and int(disk_projection.get("source_question_match_count") or 0) == expected_projection["source_question_match_count"]
        and int(disk_projection.get("missing_source_question_count") or 0) == expected_projection["missing_source_question_count"]
        and sorted(disk_projection.get("missing_source_questions") or []) == sorted(expected_projection["missing_source_questions"])
        and int(disk_projection.get("target_field_count") or 0) == expected_projection["target_field_count"]
        and sorted(disk_projection.get("target_fields") or []) == sorted(expected_projection["target_fields"])
        and int(disk_projection.get("candidate_template_count") or 0) == expected_projection["candidate_template_count"]
        and sorted(disk_projection.get("candidate_templates") or [], key=candidate_key) == sorted(expected_projection["candidate_templates"], key=candidate_key)
        and bool(disk_projection.get("candidate_shape_ready")) == expected_projection["candidate_shape_ready"]
        and bool(disk_projection.get("selected_source_family_present")) == expected_projection["selected_source_family_present"]
        and bool(disk_projection.get("selected_source_family_supported")) == expected_projection["selected_source_family_supported"]
        and bool(disk_projection.get("selected_import_scope_present")) == expected_projection["selected_import_scope_present"]
        and bool(disk_projection.get("selected_import_scope_supported")) == expected_projection["selected_import_scope_supported"]
        and disk_projection.get("validation_status") == expected_projection["validation_status"]
        and bool(disk_projection.get("evidence_present")) == expected_projection["evidence_present"]
        and bool(disk_projection.get("approval_phrase_present")) == expected_projection["approval_phrase_present"]
        and bool(disk_projection.get("ready_for_source_answer_import")) == expected_projection["ready_for_source_answer_import"]
        and bool(disk_projection.get("ready_for_owner_approval_review")) == expected_projection["ready_for_owner_approval_review"]
        and bool(disk_projection.get("required_projection_ready")) == expected_projection["required_projection_ready"]
        and bool(disk_projection.get("selected_payload_ready")) == expected_projection["selected_payload_ready"]
        and not bool(disk_projection.get("ready_for_source_intake_creation"))
        and descriptor_matches
        and safety_matches
    )
    return {
        "path": str(projection_path),
        "packet_path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "generated": expected_projection,
        "disk": disk_projection,
    }


def add_first_source_intake_projection_gate(report: dict, root: Path) -> None:
    status = first_source_intake_projection_status(root, report)
    report["first_source_intake_projection"] = status
    disk = status["disk"] or {}
    generated = status["generated"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["disk_matches_shape"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "first_source_intake_projection_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('validation_status') or 'none'}, "
            f"schema={disk.get('source_answer_schema_version') or 'none'}, "
            f"source_intake_answered={disk.get('source_intake_answered_key_count', 0)}/{generated.get('source_intake_required_key_count', 0)}, "
            f"target_fields={disk.get('target_field_count', 0)}, "
            f"candidate_templates={disk.get('candidate_template_count', 0)}, "
            f"candidate_shape_ready={disk.get('candidate_shape_ready')}, "
            f"required_projection_ready={disk.get('required_projection_ready')}, "
            f"selected_payload_ready={disk.get('selected_payload_ready')}, "
            f"source_intake_creation_ready={disk.get('ready_for_source_intake_creation')}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def first_source_recommended_intake_projection_status(root: Path, report: dict) -> dict:
    packet_path = root / "docs" / "odoo-armenia-first-source-recommended-answer-packet-latest.json"
    projection_path = root / "docs" / "odoo-armenia-first-source-recommended-intake-projection-latest.json"
    first_source_packet = _first_source_expected_packet(root, report)
    source_questions = load_first_source_questions(root / FIRST_SOURCE_QUESTION_XML)
    source_answer_templates = load_source_answer_templates(root / SOURCE_ANSWER_TEMPLATE_XML)
    if packet_path.exists():
        payload_text = packet_path.read_text(encoding="utf-8")
    else:
        payload_text = json.dumps(first_source_packet, indent=2, sort_keys=True)
    expected_projection = build_first_source_intake_projection(
        payload_text,
        first_source_packet,
        source_questions,
        source_answer_templates,
    )
    loaded = read_json(projection_path)
    disk_projection = loaded.get("data") or {}
    disk_safety = disk_projection.get("safety") or {}
    disk_descriptor = disk_projection.get("redacted_payload_descriptor") or {}
    expected_descriptor = expected_projection.get("redacted_payload_descriptor") or {}
    candidate_key = lambda row: (row.get("id", ""), row.get("source_family", ""), row.get("import_mode", ""))
    safety_matches = (
        bool(disk_safety.get("metadata_only"))
        and not bool(disk_safety.get("answer_values_included"))
        and not bool(disk_safety.get("source_family_value_included"))
        and not bool(disk_safety.get("import_mode_value_included"))
        and not bool(disk_safety.get("stores_filled_answer_bodies"))
        and not bool(disk_safety.get("creates_odoo_records"))
        and not bool(disk_safety.get("creates_source_intake"))
        and not bool(disk_safety.get("creates_source_profile"))
        and not bool(disk_safety.get("creates_mappings"))
        and not bool(disk_safety.get("confirms_batches"))
        and not bool(disk_safety.get("publishes_reports"))
        and not bool(disk_safety.get("clears_owner_gates"))
        and not bool(disk_safety.get("calls_external_services"))
        and not bool(disk_safety.get("posts_journals"))
        and not bool(disk_safety.get("runs_model_calls"))
        and not bool(disk_safety.get("imports_source_rows"))
    )
    descriptor_matches = (
        disk_descriptor.get("schema") == expected_descriptor.get("schema") == SOURCE_ANSWER_SCHEMA_VERSION
        and disk_descriptor.get("answers_list_shape") == expected_descriptor.get("answers_list_shape")
        and not bool(disk_descriptor.get("answer_values_included"))
        and not bool(disk_descriptor.get("source_family_value_included"))
        and not bool(disk_descriptor.get("import_mode_value_included"))
        and int(disk_descriptor.get("target_field_count") or 0) == int(expected_descriptor.get("target_field_count") or 0)
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk_projection.get("payload_hash") == expected_projection["payload_hash"]
        and disk_projection.get("source_answer_schema_version") == expected_projection["source_answer_schema_version"] == SOURCE_ANSWER_SCHEMA_VERSION
        and bool(disk_projection.get("payload_json_ok")) == expected_projection["payload_json_ok"]
        and int(disk_projection.get("focused_answer_key_count") or 0) == expected_projection["focused_answer_key_count"]
        and int(disk_projection.get("source_intake_required_key_count") or 0) == expected_projection["source_intake_required_key_count"]
        and int(disk_projection.get("source_intake_answered_key_count") or 0) == expected_projection["source_intake_answered_key_count"]
        and int(disk_projection.get("source_intake_missing_key_count") or 0) == expected_projection["source_intake_missing_key_count"]
        and int(disk_projection.get("source_question_match_count") or 0) == expected_projection["source_question_match_count"]
        and int(disk_projection.get("missing_source_question_count") or 0) == expected_projection["missing_source_question_count"]
        and sorted(disk_projection.get("missing_source_questions") or []) == sorted(expected_projection["missing_source_questions"])
        and int(disk_projection.get("target_field_count") or 0) == expected_projection["target_field_count"]
        and sorted(disk_projection.get("target_fields") or []) == sorted(expected_projection["target_fields"])
        and int(disk_projection.get("candidate_template_count") or 0) == expected_projection["candidate_template_count"]
        and sorted(disk_projection.get("candidate_templates") or [], key=candidate_key) == sorted(expected_projection["candidate_templates"], key=candidate_key)
        and bool(disk_projection.get("candidate_shape_ready")) == expected_projection["candidate_shape_ready"]
        and bool(disk_projection.get("selected_source_family_present")) == expected_projection["selected_source_family_present"]
        and bool(disk_projection.get("selected_source_family_supported")) == expected_projection["selected_source_family_supported"]
        and bool(disk_projection.get("selected_import_scope_present")) == expected_projection["selected_import_scope_present"]
        and bool(disk_projection.get("selected_import_scope_supported")) == expected_projection["selected_import_scope_supported"]
        and disk_projection.get("validation_status") == expected_projection["validation_status"]
        and bool(disk_projection.get("evidence_present")) == expected_projection["evidence_present"]
        and bool(disk_projection.get("approval_phrase_present")) == expected_projection["approval_phrase_present"]
        and bool(disk_projection.get("ready_for_source_answer_import")) == expected_projection["ready_for_source_answer_import"]
        and bool(disk_projection.get("ready_for_owner_approval_review")) == expected_projection["ready_for_owner_approval_review"]
        and bool(disk_projection.get("required_projection_ready")) == expected_projection["required_projection_ready"]
        and bool(disk_projection.get("selected_payload_ready")) == expected_projection["selected_payload_ready"]
        and not bool(disk_projection.get("ready_for_source_intake_creation"))
        and descriptor_matches
        and safety_matches
    )
    ready_conditions = (
        disk_matches_shape
        and disk_projection.get("validation_status") == "ready_for_review"
        and bool(disk_projection.get("required_projection_ready"))
        and bool(disk_projection.get("selected_payload_ready"))
        and not bool(disk_projection.get("ready_for_source_intake_creation"))
        and safety_matches
    )
    return {
        "path": str(projection_path),
        "packet_path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "disk_matches_shape": bool(disk_matches_shape),
        "ready_conditions": bool(ready_conditions),
        "safety_matches": bool(safety_matches),
        "generated": expected_projection,
        "disk": disk_projection,
    }


def add_first_source_recommended_intake_projection_gate(report: dict, root: Path) -> None:
    status = first_source_recommended_intake_projection_status(root, report)
    report["first_source_recommended_intake_projection"] = status
    disk = status["disk"] or {}
    generated = status["generated"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["ready_conditions"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "first_source_recommended_intake_projection_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"status={disk.get('validation_status') or 'none'}, "
            f"schema={disk.get('source_answer_schema_version') or 'none'}, "
            f"source_intake_answered={disk.get('source_intake_answered_key_count', 0)}/{generated.get('source_intake_required_key_count', 0)}, "
            f"target_fields={disk.get('target_field_count', 0)}, "
            f"candidate_templates={disk.get('candidate_template_count', 0)}, "
            f"required_projection_ready={disk.get('required_projection_ready')}, "
            f"selected_payload_ready={disk.get('selected_payload_ready')}, "
            f"source_intake_creation_ready={disk.get('ready_for_source_intake_creation')}, "
            f"safety={status['safety_matches']}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def _external_first_source_import_review_package_comparable(package: dict) -> dict:
    comparable = dict(package or {})
    comparable.pop("generated_at", None)
    return comparable


def external_first_source_import_review_package_status(root: Path) -> dict:
    package_path = root / "docs" / "odoo-armenia-external-first-source-import-review-package-latest.json"
    loaded = read_json(package_path)
    disk = loaded.get("data") or {}
    generated = build_external_first_source_import_review_package(root)
    disk_summary = disk.get("summary") or {}
    safety = disk.get("safety") or {}
    disk_matches_shape = (
        _external_first_source_import_review_package_comparable(disk)
        == _external_first_source_import_review_package_comparable(generated)
    )
    safety_matches = (
        bool(safety.get("read_only"))
        and bool(safety.get("filesystem_only"))
        and not bool(safety.get("connects_to_odoo"))
        and not bool(safety.get("database_mutation"))
        and not bool(safety.get("reads_source_rows"))
        and not bool(safety.get("stores_source_rows"))
        and not bool(safety.get("imports_files"))
        and not bool(safety.get("imports_source_rows"))
        and not bool(safety.get("creates_odoo_records"))
        and not bool(safety.get("creates_source_intake"))
        and not bool(safety.get("creates_source_profile"))
        and not bool(safety.get("creates_mappings"))
        and not bool(safety.get("creates_import_runs"))
        and not bool(safety.get("creates_import_batches"))
        and not bool(safety.get("creates_import_lines"))
        and not bool(safety.get("confirms_batches"))
        and not bool(safety.get("publishes_reports"))
        and not bool(safety.get("creates_account_moves"))
        and not bool(safety.get("creates_account_move_lines"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("files_submissions"))
        and not bool(safety.get("calls_external_services"))
        and not bool(safety.get("runs_model_calls"))
        and not bool(safety.get("stores_filled_answer_bodies"))
        and not bool(safety.get("stores_credentials"))
    )
    gates = disk.get("gates") or {}
    ready = (
        disk.get("schema") == EXTERNAL_FIRST_SOURCE_IMPORT_REVIEW_PACKAGE_SCHEMA_VERSION
        and disk.get("review_status") == "pass"
        and disk.get("production_status") == "blocked_pending_first_source_answers_and_owner_approval"
        and bool(gates)
        and all(status == "pass" for status in gates.values())
        and disk_summary.get("source_family_count") == 4
        and disk_summary.get("ready_family_count") == 4
        and disk_summary.get("trial_balance_ready_family_count") == 4
        and disk_summary.get("general_ledger_ready_family_count") == 4
        and disk_summary.get("no_posting_family_count") == 4
        and disk_summary.get("unsafe_family_count") == 0
        and disk_summary.get("source_of_record_catalog_status") == "pass"
        and disk_summary.get("focused_answer_key_count") == 20
        and disk_summary.get("first_source_validation_status") == "missing_answers"
        and disk_summary.get("answered_key_count") == 0
        and disk_summary.get("source_intake_answered_key_count") == 0
        and disk_summary.get("source_intake_required_key_count") == 13
        and bool(disk_summary.get("required_projection_ready"))
        and bool(disk_summary.get("candidate_shape_ready"))
        and disk_summary.get("candidate_template_count") == 4
        and not bool(disk_summary.get("selected_payload_ready"))
        and not bool(disk_summary.get("ready_for_source_intake_creation"))
        and disk_summary.get("production_blocker_count", 0) > 0
        and safety_matches
        and disk_matches_shape
    )
    return {
        "path": str(package_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "ready": bool(ready),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "generated": generated,
        "disk": disk,
        "disk_summary": disk_summary,
    }


def add_external_first_source_import_review_package_gate(report: dict, root: Path) -> None:
    status = external_first_source_import_review_package_status(root)
    report["external_first_source_import_review_package"] = status
    summary = status["disk_summary"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["ready"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "external_first_source_import_review_package_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"schema={status['disk'].get('schema') or 'none'}, review={status['disk'].get('review_status') or 'none'}, "
            f"production={status['disk'].get('production_status') or 'none'}, "
            f"families={summary.get('ready_family_count', 0)}/{summary.get('source_family_count', 0)}, "
            f"trial_balance={summary.get('trial_balance_ready_family_count', 0)}/{summary.get('source_family_count', 0)}, "
            f"general_ledger={summary.get('general_ledger_ready_family_count', 0)}/{summary.get('source_family_count', 0)}, "
            f"no_posting={summary.get('no_posting_family_count', 0)}/{summary.get('source_family_count', 0)}, "
            f"source_of_record={summary.get('source_of_record_catalog_status') or 'none'}, "
            f"answers={summary.get('answered_key_count', 0)}/{summary.get('expected_answer_key_count', 0)}, "
            f"source_intake={summary.get('source_intake_answered_key_count', 0)}/{summary.get('source_intake_required_key_count', 0)}, "
            f"projection={summary.get('required_projection_ready')}, "
            f"selected_ready={summary.get('selected_payload_ready')}, "
            f"blockers={summary.get('production_blocker_count', 0)}, "
            f"safety={status['safety_matches']}, path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def _armosphera_tb_gl_file_discovery_comparable(discovery: dict) -> dict:
    comparable = dict(discovery or {})
    comparable.pop("generated_at", None)
    return comparable


def armosphera_tb_gl_file_discovery_status(root: Path) -> dict:
    discovery_path = root / "docs" / "odoo-armenia-armosphera-tb-gl-file-discovery-latest.json"
    loaded = read_json(discovery_path)
    disk = loaded.get("data") or {}
    generated = build_armosphera_tb_gl_file_discovery_report(root)
    summary = disk.get("summary") or {}
    safety = disk.get("safety") or {}
    disk_matches_shape = (
        _armosphera_tb_gl_file_discovery_comparable(disk)
        == _armosphera_tb_gl_file_discovery_comparable(generated)
    )
    safety_matches = (
        bool(safety.get("metadata_only"))
        and bool(safety.get("local_filesystem_only"))
        and not bool(safety.get("stores_raw_rows"))
        and not bool(safety.get("stores_numeric_amounts"))
        and not bool(safety.get("stores_partner_names"))
        and not bool(safety.get("stores_credentials"))
        and not bool(safety.get("creates_odoo_records"))
        and not bool(safety.get("creates_source_intake"))
        and not bool(safety.get("creates_source_profile"))
        and not bool(safety.get("creates_mappings"))
        and not bool(safety.get("imports_files"))
        and not bool(safety.get("imports_source_rows"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("calls_external_services"))
        and not bool(safety.get("runs_model_calls"))
        and not bool(safety.get("raw_text_values_stored"))
    )
    ready = (
        disk.get("schema") == ARMOSPHERA_TB_GL_FILE_DISCOVERY_SCHEMA_VERSION
        and bool(disk.get("source_root_exists"))
        and int(summary.get("candidate_file_count") or 0) > 0
        and disk.get("discovery_status")
        in (
            "canonical_tb_gl_candidates_found",
            "real_armosphera_accounting_files_found_canonical_tb_gl_missing",
        )
        and safety_matches
        and disk_matches_shape
    )
    return {
        "path": str(discovery_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "ready": bool(ready),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "generated": generated,
        "disk": disk,
        "disk_summary": summary,
    }


def add_armosphera_tb_gl_file_discovery_gate(report: dict, root: Path) -> None:
    status = armosphera_tb_gl_file_discovery_status(root)
    report["armosphera_tb_gl_file_discovery"] = status
    summary = status["disk_summary"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["ready"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "armosphera_tb_gl_file_discovery_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"schema={status['disk'].get('schema') or 'none'}, "
            f"status={status['disk'].get('discovery_status') or 'none'}, "
            f"source_root_exists={status['disk'].get('source_root_exists')}, "
            f"candidates={summary.get('candidate_file_count', 0)}, "
            f"readable={summary.get('readable_metadata_file_count', 0)}, "
            f"probable_tb={summary.get('probable_trial_balance_export_count', 0)}, "
            f"probable_gl={summary.get('probable_general_ledger_export_count', 0)}, "
            f"canonical_ready={summary.get('canonical_tb_gl_ready')}, "
            f"safety={status['safety_matches']}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def _armosphera_tb_gl_import_decision_packet_comparable(packet: dict) -> dict:
    comparable = dict(packet or {})
    comparable.pop("generated_at", None)
    return comparable


def armosphera_tb_gl_import_decision_packet_status(root: Path) -> dict:
    packet_path = root / "docs" / "odoo-armenia-armosphera-tb-gl-import-decision-packet-latest.json"
    loaded = read_json(packet_path)
    disk = loaded.get("data") or {}
    generated = build_armosphera_tb_gl_import_decision_packet(root)
    summary = disk.get("summary") or {}
    safety = disk.get("safety") or {}
    candidate_decisions = disk.get("candidate_decisions") or []
    disk_matches_shape = (
        _armosphera_tb_gl_import_decision_packet_comparable(disk)
        == _armosphera_tb_gl_import_decision_packet_comparable(generated)
    )
    safety_matches = (
        bool(safety.get("metadata_only"))
        and bool(safety.get("reads_existing_metadata_artifacts_only"))
        and not bool(safety.get("opens_private_source_files"))
        and not bool(safety.get("stores_raw_rows"))
        and not bool(safety.get("stores_numeric_amounts"))
        and not bool(safety.get("stores_partner_names"))
        and not bool(safety.get("stores_credentials"))
        and not bool(safety.get("creates_odoo_records"))
        and not bool(safety.get("creates_source_intake"))
        and not bool(safety.get("approves_source_intake"))
        and not bool(safety.get("creates_source_profile"))
        and not bool(safety.get("creates_mappings"))
        and not bool(safety.get("imports_files"))
        and not bool(safety.get("imports_source_rows"))
        and not bool(safety.get("confirms_batches"))
        and not bool(safety.get("publishes_reports"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("calls_external_services"))
        and not bool(safety.get("runs_model_calls"))
        and not bool(safety.get("routes_management_balance_to_trial_balance"))
        and not bool(safety.get("routes_bank_statement_to_general_ledger"))
        and not bool(safety.get("clears_external_freshness_gate"))
        and not bool(safety.get("production_ready"))
        and not any(bool(row.get("allowed_for_import")) for row in candidate_decisions)
        and not any(bool(row.get("allowed_for_report_publication")) for row in candidate_decisions)
    )
    ready = (
        disk.get("schema") == ARMOSPHERA_TB_GL_IMPORT_DECISION_PACKET_SCHEMA_VERSION
        and disk.get("decision_status")
        in (
            "blocked_pending_canonical_tb_gl_exports",
            "header_preflight_required_before_import",
            "bounded_sample_preflight_required_before_import",
        )
        and disk.get("selected_dataset_owner") == "Armosphera LLC"
        and disk.get("selected_source_family") == "armenian_software"
        and disk.get("selected_import_mode") == "both"
        and int(summary.get("local_candidate_file_count") or 0) > 0
        and not bool(summary.get("can_import_now"))
        and not bool(summary.get("can_clear_freshness_gate"))
        and safety_matches
        and disk_matches_shape
    )
    return {
        "path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "ready": bool(ready),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "generated": generated,
        "disk": disk,
        "disk_summary": summary,
    }


def add_armosphera_tb_gl_import_decision_packet_gate(report: dict, root: Path) -> None:
    status = armosphera_tb_gl_import_decision_packet_status(root)
    report["armosphera_tb_gl_import_decision_packet"] = status
    summary = status["disk_summary"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["ready"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "armosphera_tb_gl_import_decision_packet_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"schema={status['disk'].get('schema') or 'none'}, "
            f"decision={status['disk'].get('decision_status') or 'none'}, "
            f"owner={status['disk'].get('selected_dataset_owner') or 'none'}, "
            f"family={status['disk'].get('selected_source_family') or 'none'}, "
            f"mode={status['disk'].get('selected_import_mode') or 'none'}, "
            f"candidates={summary.get('local_candidate_file_count', 0)}, "
            f"probable_tb={summary.get('probable_trial_balance_export_count', 0)}, "
            f"probable_gl={summary.get('probable_general_ledger_export_count', 0)}, "
            f"candidate_decisions={summary.get('candidate_decision_count', 0)}, "
            f"header_status={status['disk'].get('header_review_status') or 'none'}, "
            f"header_reviewed={summary.get('header_reviewed_file_count', 0)}, "
            f"header_tb_gl={summary.get('header_trial_balance_wizard_parse_ready_count', 0)}/{summary.get('header_general_ledger_wizard_parse_ready_count', 0)}, "
            f"can_import={summary.get('can_import_now')}, "
            f"clears_freshness={summary.get('can_clear_freshness_gate')}, "
            f"safety={status['safety_matches']}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def armosphera_tb_gl_header_review_status(root: Path) -> dict:
    packet_path = root / "docs" / "odoo-armenia-armosphera-tb-gl-header-review-latest.json"
    loaded = read_json(packet_path)
    disk = loaded.get("data") or {}
    summary = disk.get("summary") or {}
    safety = disk.get("safety") or {}
    reviewed_files = disk.get("reviewed_files") or []
    reviewed_file_safety = all(
        not bool(row.get("allowed_for_sample_preflight"))
        and not bool(row.get("allowed_for_import"))
        and not bool(row.get("allowed_for_report_publication"))
        and not bool(row.get("headers_stored"))
        and not bool(row.get("source_rows_stored"))
        and not bool(row.get("numeric_amounts_stored"))
        for row in reviewed_files
    )
    header_safety = all(
        not bool((row.get("best_trial_balance_header") or {}).get("headers_stored"))
        and not bool((row.get("best_trial_balance_header") or {}).get("row_values_stored"))
        and not bool((row.get("best_general_ledger_header") or {}).get("headers_stored"))
        and not bool((row.get("best_general_ledger_header") or {}).get("row_values_stored"))
        for row in reviewed_files
    )
    safety_matches = (
        bool(safety.get("shape_only"))
        and bool(safety.get("local_filesystem_only"))
        and bool(safety.get("opens_private_source_files_for_header_shape"))
        and bool(safety.get("temporary_legacy_conversion_only"))
        and bool(safety.get("deletes_converted_legacy_files"))
        and not bool(safety.get("stores_header_values"))
        and not bool(safety.get("stores_raw_rows"))
        and not bool(safety.get("stores_numeric_amounts"))
        and not bool(safety.get("stores_partner_names"))
        and not bool(safety.get("stores_credentials"))
        and not bool(safety.get("creates_odoo_records"))
        and not bool(safety.get("creates_source_intake"))
        and not bool(safety.get("approves_source_intake"))
        and not bool(safety.get("creates_source_profile"))
        and not bool(safety.get("creates_mappings"))
        and not bool(safety.get("imports_files"))
        and not bool(safety.get("imports_source_rows"))
        and not bool(safety.get("runs_sample_preflight"))
        and not bool(safety.get("confirms_batches"))
        and not bool(safety.get("publishes_reports"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("calls_external_services"))
        and not bool(safety.get("runs_model_calls"))
        and not bool(safety.get("clears_external_freshness_gate"))
        and not bool(safety.get("production_ready"))
        and reviewed_file_safety
        and header_safety
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and disk.get("schema") == ARMOSPHERA_TB_GL_HEADER_REVIEW_SCHEMA_VERSION
        and disk.get("source_family") == "armenian_software"
        and disk.get("header_review_status")
        in (
            "no_canonical_tb_gl_headers_found",
            "candidate_headers_need_bounded_sample_preflight",
            "canonical_header_pair_candidates_found",
        )
        and bool(disk.get("source_root_exists"))
        and int(summary.get("selected_file_count") or 0) > 0
        and int(summary.get("reviewed_file_count") or 0) > 0
        and int(summary.get("readable_header_file_count") or 0) > 0
        and int(summary.get("reviewed_file_count") or 0) == len(reviewed_files)
        and not bool(summary.get("can_import_now"))
        and not bool(summary.get("can_clear_freshness_gate"))
        and not bool(disk.get("best_trial_balance_candidate", {}).get("headers_stored"))
        and not bool(disk.get("best_trial_balance_candidate", {}).get("row_values_stored"))
        and not bool(disk.get("best_general_ledger_candidate", {}).get("headers_stored"))
        and not bool(disk.get("best_general_ledger_candidate", {}).get("row_values_stored"))
        and safety_matches
    )
    ready = bool(disk_matches_shape)
    return {
        "path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "ready": ready,
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "disk": disk,
        "disk_summary": summary,
    }


def add_armosphera_tb_gl_header_review_gate(report: dict, root: Path) -> None:
    status = armosphera_tb_gl_header_review_status(root)
    report["armosphera_tb_gl_header_review"] = status
    summary = status["disk_summary"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["ready"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "armosphera_tb_gl_header_review_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"schema={status['disk'].get('schema') or 'none'}, "
            f"status={status['disk'].get('header_review_status') or 'none'}, "
            f"selected={summary.get('selected_file_count', 0)}, "
            f"reviewed={summary.get('reviewed_file_count', 0)}, "
            f"legacy={summary.get('legacy_conversion_success_count', 0)}/{summary.get('legacy_conversion_attempted_count', 0)}, "
            f"tb_wizard={summary.get('trial_balance_wizard_parse_ready_count', 0)}, "
            f"gl_wizard={summary.get('general_ledger_wizard_parse_ready_count', 0)}, "
            f"tb_full={summary.get('trial_balance_full_statement_ready_count', 0)}, "
            f"gl_full={summary.get('general_ledger_full_statement_ready_count', 0)}, "
            f"can_import={summary.get('can_import_now')}, "
            f"clears_freshness={summary.get('can_clear_freshness_gate')}, "
            f"safety={status['safety_matches']}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def _armosphera_canonical_export_request_comparable(packet: dict) -> dict:
    comparable = dict(packet or {})
    comparable.pop("generated_at", None)
    return comparable


def _sha256_bytes(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def armosphera_canonical_export_request_status(root: Path) -> dict:
    packet_path = root / "docs" / "odoo-armenia-armosphera-canonical-export-request-latest.json"
    tb_csv_path = root / "docs" / "odoo-armenia-armosphera-canonical-trial-balance-template.csv"
    gl_csv_path = root / "docs" / "odoo-armenia-armosphera-canonical-general-ledger-template.csv"
    loaded = read_json(packet_path)
    disk = loaded.get("data") or {}
    generated = build_armosphera_canonical_export_request_packet(root)
    evidence = disk.get("upstream_evidence") or {}
    export_request = disk.get("export_request") or {}
    tb = export_request.get("trial_balance") or {}
    gl = export_request.get("general_ledger") or {}
    safety = disk.get("safety") or {}
    csv_files_match = (
        tb_csv_path.exists()
        and gl_csv_path.exists()
        and _sha256_bytes(tb_csv_path) == tb.get("template_sha256")
        and _sha256_bytes(gl_csv_path) == gl.get("template_sha256")
    )
    disk_matches_shape = (
        loaded.get("exists")
        and not loaded.get("error")
        and _armosphera_canonical_export_request_comparable(disk)
        == _armosphera_canonical_export_request_comparable(generated)
    )
    safety_matches = (
        bool(safety.get("header_template_only"))
        and bool(safety.get("stores_template_headers"))
        and not bool(safety.get("stores_source_rows"))
        and not bool(safety.get("stores_numeric_amounts"))
        and not bool(safety.get("stores_partner_names"))
        and not bool(safety.get("opens_private_source_files"))
        and not bool(safety.get("creates_odoo_records"))
        and not bool(safety.get("creates_source_intake"))
        and not bool(safety.get("creates_source_profile"))
        and not bool(safety.get("creates_mappings"))
        and not bool(safety.get("imports_files"))
        and not bool(safety.get("imports_source_rows"))
        and not bool(safety.get("runs_preflight"))
        and not bool(safety.get("runs_sample_preflight"))
        and not bool(safety.get("confirms_batches"))
        and not bool(safety.get("publishes_reports"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("calls_external_services"))
        and not bool(safety.get("runs_model_calls"))
        and not bool(safety.get("clears_external_freshness_gate"))
        and not bool(safety.get("production_ready"))
        and not bool(tb.get("contains_source_rows"))
        and not bool(tb.get("contains_amounts"))
        and not bool(tb.get("contains_partner_names"))
        and not bool(gl.get("contains_source_rows"))
        and not bool(gl.get("contains_amounts"))
        and not bool(gl.get("contains_partner_names"))
    )
    ready = (
        disk.get("schema") == ARMOSPHERA_CANONICAL_EXPORT_REQUEST_SCHEMA_VERSION
        and disk.get("dataset_owner") == "Armosphera LLC"
        and disk.get("source_family") == "armenian_software"
        and disk.get("import_mode") == "both"
        and disk.get("request_status") == "ready_for_source_system_export"
        and disk.get("production_status") == "blocked_until_private_exports_preflight_and_review_pass"
        and evidence.get("header_review_status") == "no_canonical_tb_gl_headers_found"
        and evidence.get("import_decision_status") == "blocked_pending_canonical_tb_gl_exports"
        and int(evidence.get("header_reviewed_file_count") or 0) > 0
        and int(evidence.get("local_candidate_file_count") or 0) > 0
        and not bool(evidence.get("can_import_now"))
        and not bool(evidence.get("can_clear_freshness_gate"))
        and int(tb.get("header_count") or 0) == 8
        and int(gl.get("header_count") or 0) == 10
        and csv_files_match
        and safety_matches
        and disk_matches_shape
    )
    return {
        "path": str(packet_path),
        "trial_balance_csv_path": str(tb_csv_path),
        "general_ledger_csv_path": str(gl_csv_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "ready": bool(ready),
        "disk_matches_shape": bool(disk_matches_shape),
        "csv_files_match": bool(csv_files_match),
        "safety_matches": bool(safety_matches),
        "generated": generated,
        "disk": disk,
        "evidence": evidence,
        "trial_balance": tb,
        "general_ledger": gl,
    }


def add_armosphera_canonical_export_request_gate(report: dict, root: Path) -> None:
    status = armosphera_canonical_export_request_status(root)
    report["armosphera_canonical_export_request"] = status
    evidence = status["evidence"] or {}
    tb = status["trial_balance"] or {}
    gl = status["general_ledger"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["ready"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "armosphera_canonical_export_request_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"schema={status['disk'].get('schema') or 'none'}, "
            f"request={status['disk'].get('request_status') or 'none'}, "
            f"production={status['disk'].get('production_status') or 'none'}, "
            f"header_review={evidence.get('header_review_status') or 'none'}, "
            f"decision={evidence.get('import_decision_status') or 'none'}, "
            f"local_candidates={evidence.get('local_candidate_file_count', 0)}, "
            f"tb_headers={tb.get('header_count', 0)}, "
            f"gl_headers={gl.get('header_count', 0)}, "
            f"csv_files_match={status['csv_files_match']}, "
            f"can_import={evidence.get('can_import_now')}, "
            f"clears_freshness={evidence.get('can_clear_freshness_gate')}, "
            f"safety={status['safety_matches']}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def _armosphera_private_export_preflight_comparable(packet: dict) -> dict:
    comparable = dict(packet or {})
    comparable.pop("generated_at", None)
    return comparable


def armosphera_private_export_preflight_status(root: Path) -> dict:
    packet_path = root / "docs" / "odoo-armenia-armosphera-private-export-preflight-latest.json"
    loaded = read_json(packet_path)
    disk = loaded.get("data") or {}
    generated = build_armosphera_private_export_preflight_packet(root)
    summary = disk.get("summary") or {}
    slots = disk.get("private_export_slots") or {}
    checklist = disk.get("operator_export_checklist") or []
    tb = slots.get("trial_balance") or {}
    gl = slots.get("general_ledger") or {}
    safety = disk.get("safety") or {}
    disk_matches_shape = (
        bool(loaded.get("exists"))
        and not loaded.get("error")
        and _armosphera_private_export_preflight_comparable(disk)
        == _armosphera_private_export_preflight_comparable(generated)
    )
    safety_matches = (
        bool(safety.get("public_pending_receipt"))
        and not bool(safety.get("reads_private_files"))
        and not bool(safety.get("stores_full_private_paths"))
        and not bool(safety.get("stores_private_file_names"))
        and not bool(safety.get("stores_private_file_hashes"))
        and not bool(safety.get("stores_source_rows"))
        and not bool(safety.get("renders_source_rows"))
        and not bool(safety.get("stores_row_values"))
        and not bool(safety.get("stores_numeric_totals"))
        and not bool(safety.get("stores_partner_names"))
        and not bool(safety.get("creates_odoo_records"))
        and not bool(safety.get("creates_source_intake"))
        and not bool(safety.get("creates_source_profile"))
        and not bool(safety.get("creates_mappings"))
        and not bool(safety.get("creates_import_runs"))
        and not bool(safety.get("creates_import_batches"))
        and not bool(safety.get("creates_import_lines"))
        and not bool(safety.get("imports_source_rows"))
        and not bool(safety.get("publishes_reports"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("calls_external_services"))
        and not bool(safety.get("calls_ai_models"))
        and not bool(safety.get("clears_external_freshness_gate"))
        and not bool(safety.get("production_ready"))
    )
    slots_pending = (
        not bool(tb.get("supplied"))
        and not bool(gl.get("supplied"))
        and tb.get("status") == "pending_private_export"
        and gl.get("status") == "pending_private_export"
        and int(tb.get("expected_header_count") or 0) == 8
        and int(gl.get("expected_header_count") or 0) == 10
        and (tb.get("header_preflight") or {}).get("status") == "pending"
        and (gl.get("header_preflight") or {}).get("status") == "pending"
        and (tb.get("sample_preflight") or {}).get("status") == "pending"
        and (gl.get("sample_preflight") or {}).get("status") == "pending"
    )
    checklist_ready = (
        len(checklist) == 2
        and {item.get("import_kind") for item in checklist} == {"trial_balance", "general_ledger"}
        and {item.get("current_slot_status") for item in checklist} == {"pending_private_export"}
        and {item.get("next_action_code") for item in checklist} == {"export_private_file"}
        and not any(bool(item.get("private_file_supplied")) for item in checklist)
        and not any(bool(item.get("header_ready")) for item in checklist)
        and not any(bool(item.get("sample_ready")) for item in checklist)
        and not any(bool(item.get("stores_private_file_path")) for item in checklist)
        and not any(bool(item.get("stores_source_rows")) for item in checklist)
        and not any(bool(item.get("stores_row_values")) for item in checklist)
        and not any(bool(item.get("stores_numeric_totals")) for item in checklist)
        and not any(bool(item.get("stores_partner_names")) for item in checklist)
        and not any(bool(item.get("can_import_now")) for item in checklist)
        and not any(bool(item.get("can_clear_freshness_gate")) for item in checklist)
        and not any(bool(item.get("can_publish_reports")) for item in checklist)
        and not any(bool(item.get("can_post_journals")) for item in checklist)
        and sorted(int(item.get("expected_header_count") or 0) for item in checklist) == [8, 10]
    )
    ready = (
        disk.get("schema") == ARMOSPHERA_PRIVATE_EXPORT_PREFLIGHT_SCHEMA_VERSION
        and disk.get("dataset_owner") == "Armosphera LLC"
        and disk.get("source_family") == "armenian_software"
        and disk.get("canonical_export_request_ready") is True
        and disk.get("canonical_production_status") == "blocked_until_private_exports_preflight_and_review_pass"
        and disk.get("preflight_status") == "waiting_for_private_exports"
        and int(summary.get("required_file_count") or 0) == 2
        and int(summary.get("supplied_file_count") or 0) == 0
        and int(summary.get("missing_file_count") or 0) == 2
        and int(summary.get("header_ready_count") or 0) == 0
        and int(summary.get("sample_ready_count") or 0) == 0
        and not bool(summary.get("can_proceed_to_guarded_import_review"))
        and not bool(summary.get("can_import_now"))
        and not bool(summary.get("can_clear_freshness_gate"))
        and not bool(summary.get("can_publish_reports"))
        and not bool(summary.get("can_post_journals"))
        and slots_pending
        and checklist_ready
        and safety_matches
        and disk_matches_shape
    )
    return {
        "path": str(packet_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "ready": bool(ready),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "slots_pending": bool(slots_pending),
        "operator_export_checklist_ready": bool(checklist_ready),
        "operator_export_checklist_count": len(checklist),
        "generated": generated,
        "disk": disk,
        "summary": summary,
        "operator_export_checklist": checklist,
        "trial_balance": tb,
        "general_ledger": gl,
    }


def add_armosphera_private_export_preflight_gate(report: dict, root: Path) -> None:
    status = armosphera_private_export_preflight_status(root)
    report["armosphera_private_export_preflight"] = status
    summary = status["summary"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["ready"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "armosphera_private_export_preflight_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"schema={status['disk'].get('schema') or 'none'}, "
            f"status={status['disk'].get('preflight_status') or 'none'}, "
            f"canonical_ready={status['disk'].get('canonical_export_request_ready')}, "
            f"supplied={summary.get('supplied_file_count', 0)}/{summary.get('required_file_count', 0)}, "
            f"headers_ready={summary.get('header_ready_count', 0)}/{summary.get('required_file_count', 0)}, "
            f"samples_ready={summary.get('sample_ready_count', 0)}/{summary.get('required_file_count', 0)}, "
            f"guarded_import_review={summary.get('can_proceed_to_guarded_import_review')}, "
            f"can_import={summary.get('can_import_now')}, "
            f"clears_freshness={summary.get('can_clear_freshness_gate')}, "
            f"slots_pending={status['slots_pending']}, "
            f"operator_checklist={status['operator_export_checklist_ready']} "
            f"({status['operator_export_checklist_count']} rows), "
            f"safety={status['safety_matches']}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def _preflight_comparable(report: dict) -> dict:
    comparable = dict(report or {})
    comparable.pop("generated_at", None)
    return comparable


def _source_adapter_catalog_comparable(report: dict) -> dict:
    comparable = dict(report or {})
    comparable.pop("generated_at", None)
    return comparable


def external_source_adapter_catalog_status(root: Path) -> dict:
    catalog_path = root / "docs" / "odoo-armenia-external-source-adapter-catalog-latest.json"
    loaded = read_json(catalog_path)
    disk = loaded.get("data") or {}
    generated = build_external_source_adapter_catalog_report(root)
    disk_summary = disk.get("summary") or {}
    generated_summary = generated.get("summary") or {}
    safety = disk.get("safety") or {}
    safety_matches = (
        bool(safety.get("metadata_only"))
        and not bool(safety.get("reads_source_rows"))
        and not bool(safety.get("stores_source_rows"))
        and not bool(safety.get("creates_source_profiles"))
        and not bool(safety.get("creates_column_maps"))
        and not bool(safety.get("creates_import_runs"))
        and not bool(safety.get("creates_import_batches"))
        and not bool(safety.get("creates_import_lines"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("calls_external_services"))
        and not bool(safety.get("calls_ai_models"))
    )
    disk_matches_shape = (
        bool(loaded.get("exists"))
        and not loaded.get("error")
        and _source_adapter_catalog_comparable(disk) == _source_adapter_catalog_comparable(generated)
    )
    ready = (
        disk.get("schema") == EXTERNAL_SOURCE_ADAPTER_CATALOG_SCHEMA_VERSION
        and disk_summary.get("source_family_count") == 4
        and disk_summary.get("ready_source_family_count") == 4
        and disk_summary.get("trial_balance_ready_family_count") == 4
        and disk_summary.get("general_ledger_ready_family_count") == 4
        and disk_summary.get("unsafe_profile_count") == 0
        and bool(disk_summary.get("all_source_families_ready"))
        and safety_matches
        and disk_matches_shape
    )
    return {
        "path": str(catalog_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "ready": bool(ready),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "generated": generated,
        "disk": disk,
        "generated_summary": generated_summary,
        "disk_summary": disk_summary,
    }


def add_external_source_adapter_catalog_gate(report: dict, root: Path) -> None:
    status = external_source_adapter_catalog_status(root)
    report["external_source_adapter_catalog"] = status
    summary = status["disk_summary"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["ready"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "external_finance_source_adapter_catalog_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"schema={status['disk'].get('schema') or 'none'}, "
            f"families={summary.get('ready_source_family_count', 0)}/{summary.get('source_family_count', 0)}, "
            f"trial_balance={summary.get('trial_balance_ready_family_count', 0)}/{summary.get('source_family_count', 0)}, "
            f"general_ledger={summary.get('general_ledger_ready_family_count', 0)}/{summary.get('source_family_count', 0)}, "
            f"unsafe_profiles={summary.get('unsafe_profile_count', 0)}, "
            f"safety={status['safety_matches']}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def _source_of_record_catalog_comparable(report: dict) -> dict:
    comparable = dict(report or {})
    comparable.pop("generated_at", None)
    return comparable


def external_source_of_record_catalog_status(root: Path) -> dict:
    catalog_path = root / "docs" / "odoo-armenia-external-source-of-record-catalog-latest.json"
    loaded = read_json(catalog_path)
    disk = loaded.get("data") or {}
    generated = build_external_source_of_record_catalog(root)
    disk_summary = disk.get("summary") or {}
    generated_summary = generated.get("summary") or {}
    safety = disk.get("safety") or {}
    safety_matches = (
        bool(safety.get("filesystem_only"))
        and not bool(safety.get("connects_to_odoo"))
        and not bool(safety.get("reads_source_rows"))
        and not bool(safety.get("stores_source_rows"))
        and not bool(safety.get("imports_files"))
        and not bool(safety.get("creates_source_profiles"))
        and not bool(safety.get("creates_import_runs"))
        and not bool(safety.get("creates_import_batches"))
        and not bool(safety.get("creates_import_lines"))
        and not bool(safety.get("creates_account_moves"))
        and not bool(safety.get("creates_account_move_lines"))
        and not bool(safety.get("creates_accounts"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("files_submissions"))
        and not bool(safety.get("calls_external_services"))
        and not bool(safety.get("calls_ai_models"))
    )
    disk_matches_shape = (
        bool(loaded.get("exists"))
        and not loaded.get("error")
        and _source_of_record_catalog_comparable(disk)
        == _source_of_record_catalog_comparable(generated)
    )
    ready = (
        disk.get("schema") == EXTERNAL_SOURCE_OF_RECORD_CATALOG_SCHEMA_VERSION
        and disk.get("catalog_status") == "pass"
        and disk_summary.get("source_family_count") == 4
        and disk_summary.get("profile_ready_family_count") == 4
        and disk_summary.get("adapter_ready_family_count") == 4
        and disk_summary.get("trial_balance_ready_family_count") == 4
        and disk_summary.get("general_ledger_ready_family_count") == 4
        and disk_summary.get("unsafe_profile_count") == 0
        and disk_summary.get("present_required_question_key_count") == disk_summary.get("required_question_key_count")
        and not (disk.get("question_contract") or {}).get("missing_required_question_keys")
        and disk_summary.get("required_model_present_count") == disk_summary.get("required_model_count")
        and disk_summary.get("read_only_sql_view_model_present_count") == disk_summary.get("read_only_sql_view_model_count")
        and disk_summary.get("required_menu_present_count") == disk_summary.get("required_menu_count")
        and disk_summary.get("test_file_ready_count") == disk_summary.get("test_file_count")
        and bool(disk_summary.get("profile_contract_ready"))
        and bool(disk_summary.get("adapter_contract_ready"))
        and bool(disk_summary.get("code_contract_ready"))
        and bool(disk_summary.get("test_contract_ready"))
        and safety_matches
        and disk_matches_shape
    )
    return {
        "path": str(catalog_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "ready": bool(ready),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "generated": generated,
        "disk": disk,
        "generated_summary": generated_summary,
        "disk_summary": disk_summary,
    }


def add_external_source_of_record_catalog_gate(report: dict, root: Path) -> None:
    status = external_source_of_record_catalog_status(root)
    report["external_source_of_record_catalog"] = status
    summary = status["disk_summary"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["ready"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "external_finance_source_of_record_catalog_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"schema={status['disk'].get('schema') or 'none'}, status={status['disk'].get('catalog_status') or 'none'}, "
            f"profiles={summary.get('profile_ready_family_count', 0)}/{summary.get('source_family_count', 0)}, "
            f"adapter={summary.get('adapter_ready_family_count', 0)}/{summary.get('source_family_count', 0)}, "
            f"trial_balance={summary.get('trial_balance_ready_family_count', 0)}/{summary.get('source_family_count', 0)}, "
            f"general_ledger={summary.get('general_ledger_ready_family_count', 0)}/{summary.get('source_family_count', 0)}, "
            f"questions={summary.get('present_required_question_key_count', 0)}/{summary.get('required_question_key_count', 0)}, "
            f"views={summary.get('read_only_sql_view_model_present_count', 0)}/{summary.get('read_only_sql_view_model_count', 0)}, "
            f"menus={summary.get('required_menu_present_count', 0)}/{summary.get('required_menu_count', 0)}, "
            f"tests={summary.get('test_file_ready_count', 0)}/{summary.get('test_file_count', 0)}, "
            f"unsafe_profiles={summary.get('unsafe_profile_count', 0)}, "
            f"safety={status['safety_matches']}, path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def external_file_preflight_status(root: Path) -> dict:
    preflight_path = root / "docs" / "odoo-armenia-external-file-header-preflight-latest.json"
    loaded = read_json(preflight_path)
    disk = loaded.get("data") or {}
    generated = build_external_file_preflight_report(root)
    disk_summary = disk.get("summary") or {}
    generated_summary = generated.get("summary") or {}
    safety = disk.get("safety") or {}
    safety_matches = (
        bool(safety.get("metadata_only"))
        and not bool(safety.get("reads_source_rows"))
        and not bool(safety.get("stores_source_rows"))
        and not bool(safety.get("creates_import_runs"))
        and not bool(safety.get("creates_import_batches"))
        and not bool(safety.get("creates_import_lines"))
        and not bool(safety.get("creates_source_profiles"))
        and not bool(safety.get("posts_journals"))
        and not bool(safety.get("calls_external_services"))
        and not bool(safety.get("calls_ai_models"))
    )
    disk_matches_shape = (
        bool(loaded.get("exists"))
        and not loaded.get("error")
        and _preflight_comparable(disk) == _preflight_comparable(generated)
    )
    ready = (
        disk.get("schema") == EXTERNAL_FILE_PREFLIGHT_SCHEMA_VERSION
        and disk_summary.get("package_count") == 4
        and disk_summary.get("starter_case_count") == 8
        and disk_summary.get("starter_pass_count") == 8
        and disk_summary.get("negative_case_count") == 2
        and disk_summary.get("negative_blocked_count") == 2
        and bool(disk_summary.get("all_starter_headers_ready"))
        and bool(disk_summary.get("negative_controls_blocked"))
        and safety_matches
        and disk_matches_shape
    )
    return {
        "path": str(preflight_path),
        "exists": bool(loaded.get("exists")),
        "error": loaded.get("error", ""),
        "ready": bool(ready),
        "disk_matches_shape": bool(disk_matches_shape),
        "safety_matches": bool(safety_matches),
        "generated": generated,
        "disk": disk,
        "generated_summary": generated_summary,
        "disk_summary": disk_summary,
    }


def add_external_file_preflight_gate(report: dict, root: Path) -> None:
    status = external_file_preflight_status(root)
    report["external_file_header_preflight"] = status
    summary = status["disk_summary"] or {}
    if not status["exists"] or status["error"]:
        gate_status = "fail"
    else:
        gate_status = "pass" if status["ready"] else "fail"
    report["evaluation"]["checks"].append({
        "name": "external_finance_file_header_preflight_gate",
        "status": gate_status,
        "detail": (
            f"exists={status['exists']}, disk_matches_shape={status['disk_matches_shape']}, "
            f"schema={status['disk'].get('schema') or 'none'}, "
            f"packages={summary.get('package_count', 0)}, "
            f"starter_ready={summary.get('starter_pass_count', 0)}/{summary.get('starter_case_count', 0)}, "
            f"negative_blocked={summary.get('negative_blocked_count', 0)}/{summary.get('negative_case_count', 0)}, "
            f"all_starter_headers_ready={summary.get('all_starter_headers_ready')}, "
            f"safety={status['safety_matches']}, "
            f"path={Path(status['path']).name}"
        ),
    })
    hard_failures = [check for check in report["evaluation"]["checks"] if check["status"] == "fail"]
    blockers = [check for check in report["evaluation"]["checks"] if check["status"] == "blocked"]
    if hard_failures:
        report["evaluation"]["overall"] = "failed"
    elif blockers:
        report["evaluation"]["overall"] = "development_ready_blocked_by_owner_gates"
    else:
        report["evaluation"]["overall"] = "ready"


def render_markdown(report: dict) -> str:
    lines = [
        "# Odoo Armenia Sync Check",
        "",
        f"Generated: {report['generated_at']}",
        f"Overall status: `{report['evaluation']['overall']}`",
        "",
        "## Checks",
        "",
        "| Check | Status | Detail |",
        "| --- | --- | --- |",
    ]
    for check in report["evaluation"]["checks"]:
        detail = str(check["detail"]).replace("|", "\\|")
        lines.append(f"| `{check['name']}` | `{check['status']}` | {detail} |")
    lines.extend(
        [
            "",
            "## Upstream",
            "",
            f"- Local branch: `{report['git']['local_branch']}`",
            f"- Local head: `{report['git']['local_head']}`",
            f"- Remote `origin/19.0`: `{report['git']['remote_19_head']}`",
            f"- Synchronized: `{str(report['git']['synchronized_with_remote_19']).lower()}`",
            f"- Upstream add-ons: `{report['filesystem']['upstream_addon_count']}` total, `{report['filesystem']['upstream_l10n_addon_count']}` `l10n_*`",
            f"- Module catalog: `{report['filesystem']['module_catalog'].get('upstream_module_count', 0)}` upstream modules, `{report['filesystem']['module_catalog'].get('upstream_localization_count', 0)}` `l10n_*`, `{report['filesystem']['module_catalog'].get('upstream_accounting_localization_count', 0)}` accounting localizations, generated `{report['filesystem']['module_catalog'].get('generated_at') or 'missing'}`",
            f"- Release channel proof: status `{report.get('odoo_release_channel', {}).get('disk', {}).get('release_channel_status') or 'none'}`, tracked `{report.get('odoo_release_channel', {}).get('disk', {}).get('summary', {}).get('tracked_community_branch') or 'none'}`, synced `{report.get('odoo_release_channel', {}).get('disk', {}).get('summary', {}).get('tracked_branch_synced')}`, latest release-note page `{report.get('odoo_release_channel', {}).get('disk', {}).get('summary', {}).get('latest_release_note_version') or 'none'}`, latest SaaS branch `{report.get('odoo_release_channel', {}).get('disk', {}).get('summary', {}).get('latest_saas_branch') or 'none'}`, SaaS watch `{report.get('odoo_release_channel', {}).get('disk', {}).get('summary', {}).get('saas_watch_required')}`, disk shape matches `{report.get('odoo_release_channel', {}).get('disk_matches_shape')}`, path `{Path(report.get('odoo_release_channel', {}).get('path', '')).name or 'none'}`",
            f"- Reference localization catalog: references `{report.get('reference_localization_catalog', {}).get('disk_summary', {}).get('reference_modules_present', 0)}` / `{report.get('reference_localization_catalog', {}).get('disk_summary', {}).get('reference_module_count', 0)}`, Armenia modules `{report.get('reference_localization_catalog', {}).get('disk_summary', {}).get('armenia_modules_present', 0)}` / `{report.get('reference_localization_catalog', {}).get('disk_summary', {}).get('armenia_module_count', 0)}`, alignment `{report.get('reference_localization_catalog', {}).get('disk_summary', {}).get('alignment_passed_check_count', 0)}` / `{report.get('reference_localization_catalog', {}).get('disk_summary', {}).get('alignment_check_count', 0)}`, safety `{report.get('reference_localization_catalog', {}).get('safety_matches')}`, disk shape matches `{report.get('reference_localization_catalog', {}).get('disk_matches_shape')}`, path `{Path(report.get('reference_localization_catalog', {}).get('path', '')).name or 'none'}`",
            f"- Product surface catalog: status `{report.get('product_surface_catalog', {}).get('disk', {}).get('catalog_status') or 'none'}`, modules `{report.get('product_surface_catalog', {}).get('disk_summary', {}).get('upstream_module_count', 0)}`, installable `{report.get('product_surface_catalog', {}).get('disk_summary', {}).get('upstream_installable_count', 0)}`, apps `{report.get('product_surface_catalog', {}).get('disk_summary', {}).get('upstream_application_count', 0)}`, domains `{report.get('product_surface_catalog', {}).get('disk_summary', {}).get('business_domain_count', 0)}`, localizations `{report.get('product_surface_catalog', {}).get('disk_summary', {}).get('upstream_localization_count', 0)}`, accounting localizations `{report.get('product_surface_catalog', {}).get('disk_summary', {}).get('upstream_accounting_localization_count', 0)}`, Armenia areas `{report.get('product_surface_catalog', {}).get('disk_summary', {}).get('ready_custom_product_area_count', 0)}` / `{report.get('product_surface_catalog', {}).get('disk_summary', {}).get('custom_product_area_count', 0)}`, Community native AI modules `{report.get('product_surface_catalog', {}).get('disk_summary', {}).get('community_native_ai_named_module_count', 0)}`, safety `{report.get('product_surface_catalog', {}).get('safety_matches')}`, disk shape matches `{report.get('product_surface_catalog', {}).get('disk_matches_shape')}`, path `{Path(report.get('product_surface_catalog', {}).get('path', '')).name or 'none'}`",
            f"- GitHub product research catalog: repos `{report.get('github_product_research_catalog', {}).get('disk_summary', {}).get('repository_count', 0)}`, public/private metadata `{report.get('github_product_research_catalog', {}).get('disk_summary', {}).get('public_repository_count', 0)}` / `{report.get('github_product_research_catalog', {}).get('disk_summary', {}).get('private_metadata_repository_count', 0)}`, families `{report.get('github_product_research_catalog', {}).get('disk_summary', {}).get('product_family_count', 0)}`, recommendations `{report.get('github_product_research_catalog', {}).get('disk_summary', {}).get('fine_tuning_recommendation_count', 0)}`, high priority `{report.get('github_product_research_catalog', {}).get('disk_summary', {}).get('high_priority_recommendation_count', 0)}`, owner answers `{report.get('github_product_research_catalog', {}).get('disk_summary', {}).get('owner_question_count', 0)}`, standalone MCP `{report.get('github_product_research_catalog', {}).get('disk_summary', {}).get('standalone_hayhashvapah_mcp_repo_discovered')}`, safety `{report.get('github_product_research_catalog', {}).get('safety_matches')}`, disk shape matches `{report.get('github_product_research_catalog', {}).get('disk_matches_shape')}`, path `{Path(report.get('github_product_research_catalog', {}).get('path', '')).name or 'none'}`",
            "",
            "## Live Modules",
            "",
            "| Module | State | Version |",
            "| --- | --- | --- |",
        ]
    )
    for row in report["runtime"]["module_rows"]:
        lines.append(f"| `{row['name']}` | `{row['state']}` | `{row['latest_version']}` |")
    lines.extend(
        [
            "",
            "## Gates",
            "",
            f"- Chart development template files: `{report['filesystem']['chart_template_files'].get('accounts', 0)}` accounts, `{report['filesystem']['chart_template_files'].get('groups', 0)}` groups, `{report['filesystem']['chart_template_files'].get('tax_groups', 0)}` tax groups, `{report['filesystem']['chart_template_files'].get('taxes', 0)}` taxes, `{report['filesystem']['chart_template_files'].get('fiscal_positions', 0)}` fiscal positions.",
            f"- Chart development integrity: duplicate code groups `{report['filesystem']['chart_template_files'].get('duplicate_code_groups', 0)}`, non-digit codes `{report['filesystem']['chart_template_files'].get('non_digit_codes', 0)}`, non-4-digit codes `{report['filesystem']['chart_template_files'].get('non_4_digit_codes', 0)}`, required accounts `{report['filesystem']['chart_template_files'].get('required_accounts_present', 0)}/10`, required taxes `{report['filesystem']['chart_template_files'].get('required_taxes_present', 0)}/2`, required families `{report['filesystem']['chart_template_files'].get('required_families_present', 0)}/6`, group overlaps `{report['filesystem']['chart_template_files'].get('group_overlap_pairs', 0)}`, tax-country mismatches `{report['filesystem']['chart_template_files'].get('tax_country_mismatches', 0)}`.",
            f"- Chart source candidates: `{report['runtime']['chart_sources'].get('total', 0)}` total, `{report['runtime']['chart_sources'].get('accountant_approved_validated', 0)}` accountant-approved validated.",
            f"- Chart load proof: `{report['runtime']['chart_load_proof'].get('total', 0)}` proof records, latest `{report['runtime']['chart_load_proof'].get('latest_state') or 'none'}`, chart `{report['runtime']['chart_load_proof'].get('latest_chart_template_code') or 'none'}`, accounts `{report['runtime']['chart_load_proof'].get('latest_account_count', 0)}`, taxes `{report['runtime']['chart_load_proof'].get('latest_tax_count', 0)}`, missing required codes `{report['runtime']['chart_load_proof'].get('latest_missing_required_code_count', 0)}`, rollback confirmed `{report['runtime']['chart_load_proof'].get('latest_rollback_confirmed')}`.",
            f"- Chart approval packets: `{report['runtime']['chart_approval_packets'].get('total', 0)}` total, blocked `{report['runtime']['chart_approval_packets'].get('blocked', 0)}`, ready `{report['runtime']['chart_approval_packets'].get('ready_for_source_apply', 0)}`, applied `{report['runtime']['chart_approval_packets'].get('applied_to_source', 0)}`, latest `{report['runtime']['chart_approval_packets'].get('latest_state') or 'none'}`, accounts `{report['runtime']['chart_approval_packets'].get('latest_account_template_rows', 0)}`, taxes `{report['runtime']['chart_approval_packets'].get('latest_tax_template_rows', 0)}`, missing required codes `{report['runtime']['chart_approval_packets'].get('latest_missing_required_code_count', 0)}`, account delta `{report['runtime']['chart_approval_packets'].get('latest_account_account_count_delta', 0)}`, tax delta `{report['runtime']['chart_approval_packets'].get('latest_account_tax_count_delta', 0)}`, journal posting `{report['runtime']['chart_approval_packets'].get('latest_journal_posting_attempted')}`.",
            f"- Chart replacement checklist: `{report['runtime']['chart_replacement_checklist'].get('total', 0)}` rows, development proven `{report['runtime']['chart_replacement_checklist'].get('development_replacement_proven', 0)}`, production ready `{report['runtime']['chart_replacement_checklist'].get('production_replacement_ready', 0)}`, proof `{report['runtime']['chart_replacement_checklist'].get('latest_proof_state') or 'none'}`, packet `{report['runtime']['chart_replacement_checklist'].get('latest_packet_state') or 'none'}`, accounts/taxes `{report['runtime']['chart_replacement_checklist'].get('latest_account_count', 0)}`/`{report['runtime']['chart_replacement_checklist'].get('latest_tax_count', 0)}`, POS receivable `{report['runtime']['chart_replacement_checklist'].get('latest_pos_receivable_code') or 'none'}`, rollback `{report['runtime']['chart_replacement_checklist'].get('latest_rollback_confirmed')}`, accounting deltas `{report['runtime']['chart_replacement_checklist'].get('latest_account_account_count_delta', 0)}`/`{report['runtime']['chart_replacement_checklist'].get('latest_account_tax_count_delta', 0)}`, next `{report['runtime']['chart_replacement_checklist'].get('latest_next_action') or 'none'}`.",
            f"- Chart replacement review package: review `{report.get('chart_replacement_review_package', {}).get('disk', {}).get('review_status') or 'none'}`, production `{report.get('chart_replacement_review_package', {}).get('disk', {}).get('production_status') or 'none'}`, accounts `{report.get('chart_replacement_review_package', {}).get('disk_summary', {}).get('account_count', 0)}`, groups `{report.get('chart_replacement_review_package', {}).get('disk_summary', {}).get('group_count', 0)}`, taxes `{report.get('chart_replacement_review_package', {}).get('disk_summary', {}).get('tax_count', 0)}`, required accounts `{report.get('chart_replacement_review_package', {}).get('disk_summary', {}).get('required_account_present_count', 0)}` / `{report.get('chart_replacement_review_package', {}).get('disk_summary', {}).get('required_account_count', 0)}`, required taxes `{report.get('chart_replacement_review_package', {}).get('disk_summary', {}).get('required_tax_present_count', 0)}` / `{report.get('chart_replacement_review_package', {}).get('disk_summary', {}).get('required_tax_count', 0)}`, Armenian account names `{report.get('chart_replacement_review_package', {}).get('disk_summary', {}).get('account_name_hy_count', 0)}` / `{report.get('chart_replacement_review_package', {}).get('disk_summary', {}).get('account_count', 0)}`, blockers `{report.get('chart_replacement_review_package', {}).get('disk_summary', {}).get('production_blocker_count', 0)}`, safety `{report.get('chart_replacement_review_package', {}).get('safety_matches')}`, disk shape matches `{report.get('chart_replacement_review_package', {}).get('disk_matches_shape')}`, path `{Path(report.get('chart_replacement_review_package', {}).get('path', '')).name or 'none'}`.",
            f"- Tax report mappings: `{report['runtime']['tax_report_mappings'].get('total', 0)}` total, `{report['runtime']['tax_report_mappings'].get('vat', 0)}` VAT, `{report['runtime']['tax_report_mappings'].get('profit_tax', 0)}` profit tax, `{report['runtime']['tax_report_mappings'].get('employee_income_tax', 0)}` employee withholding, `{report['runtime']['tax_report_mappings'].get('needs_cpa_review', 0)}` needs CPA review, `{report['runtime']['tax_report_mappings'].get('approved', 0)}` approved, native account reports implemented `{report['runtime']['tax_report_mappings'].get('account_report_implemented', 0)}`.",
            f"- Tax return audit-only module: return models `{report['runtime']['tax_return_module'].get('return_models', 0)}`, line models `{report['runtime']['tax_return_module'].get('return_line_models', 0)}`, safety fields `{report['runtime']['tax_return_module'].get('safety_fields', 0)}`, filed state options `{report['runtime']['tax_return_module'].get('filed_state_options', 0)}`, report actions `{report['runtime']['tax_return_module'].get('report_actions', 0)}`, report templates `{report['runtime']['tax_return_module'].get('report_templates', 0)}`, wizard actions `{report['runtime']['tax_return_module'].get('wizard_actions', 0)}`, wizard views `{report['runtime']['tax_return_module'].get('wizard_views', 0)}`, unblocked rows `{report['runtime']['tax_return_module'].get('unblocked_return_rows', 0)}`, filing attempted rows `{report['runtime']['tax_return_module'].get('filing_attempted_rows', 0)}`.",
            f"- E-invoice local generator: document models `{report['runtime']['einvoice_module'].get('document_models', 0)}`, UBL generator models `{report['runtime']['einvoice_module'].get('ubl_generator_models', 0)}`, safety fields `{report['runtime']['einvoice_module'].get('safety_fields', 0)}`, documents `{report['runtime']['einvoice_module'].get('document_rows', 0)}`, operator-upload rows `{report['runtime']['einvoice_module'].get('operator_upload_rows', 0)}`, unblocked rows `{report['runtime']['einvoice_module'].get('unblocked_document_rows', 0)}`, SRC attempts `{report['runtime']['einvoice_module'].get('src_submission_attempted_rows', 0)}`, PKI attempts `{report['runtime']['einvoice_module'].get('pki_signing_attempted_rows', 0)}`, provider-upload attempts `{report['runtime']['einvoice_module'].get('provider_upload_attempted_rows', 0)}`, wizard actions `{report['runtime']['einvoice_module'].get('wizard_actions', 0)}`, safe access rules `{report['runtime']['einvoice_module'].get('safe_document_access_rules', 0)}`.",
            f"- HayHashvapah MCP connector contract: profile models `{report['runtime']['einvoice_module'].get('mcp_profile_models', 0)}`, tool contract models `{report['runtime']['einvoice_module'].get('mcp_tool_contract_models', 0)}`, request models `{report['runtime']['einvoice_module'].get('mcp_request_models', 0)}`, answer preview models `{report['runtime']['einvoice_module'].get('mcp_answer_preview_models', 0)}`, answer preview wizards `{report['runtime']['einvoice_module'].get('mcp_answer_preview_wizard_models', 0)}`, API adapter models `{report['runtime']['einvoice_module'].get('mcp_api_adapter_candidate_models', 0)}`, API endpoint models `{report['runtime']['einvoice_module'].get('mcp_api_endpoint_contract_models', 0)}`, request safety fields `{report['runtime']['einvoice_module'].get('mcp_request_safety_fields', 0)}`, answer preview safety fields `{report['runtime']['einvoice_module'].get('mcp_answer_preview_safety_fields', 0)}`, API endpoint safety fields `{report['runtime']['einvoice_module'].get('mcp_api_endpoint_safety_fields', 0)}`, GitHub discovery fields profile/API `{report['runtime']['einvoice_module'].get('mcp_profile_github_discovery_fields', 0)}`/`{report['runtime']['einvoice_module'].get('mcp_api_adapter_discovery_fields', 0)}`, profiles `{report['runtime']['einvoice_module'].get('mcp_profile_rows', 0)}`, active `{report['runtime']['einvoice_module'].get('active_mcp_profile_rows', 0)}`, disabled/dry-run `{report['runtime']['einvoice_module'].get('disabled_or_dry_run_mcp_profile_rows', 0)}`, unsafe profiles `{report['runtime']['einvoice_module'].get('unsafe_mcp_profile_rows', 0)}`, fiscal source repo profiles `{report['runtime']['einvoice_module'].get('fiscal_source_repo_mcp_profile_rows', 0)}`, exact MCP repo profiles `{report['runtime']['einvoice_module'].get('exact_repo_mcp_profile_rows', 0)}`, GitHub discovery rows profile/API/safe/unsafe `{report['runtime']['einvoice_module'].get('mcp_profile_github_discovery_rows', 0)}`/`{report['runtime']['einvoice_module'].get('mcp_api_adapter_candidate_rows', 0)}`/`{report['runtime']['einvoice_module'].get('safe_mcp_api_adapter_candidate_rows', 0)}`/`{report['runtime']['einvoice_module'].get('unsafe_mcp_api_adapter_candidate_rows', 0)}`, API endpoint rows safe/unsafe/dry-run/blocked `{report['runtime']['einvoice_module'].get('mcp_api_endpoint_contract_rows', 0)}`/`{report['runtime']['einvoice_module'].get('safe_mcp_api_endpoint_contract_rows', 0)}`/`{report['runtime']['einvoice_module'].get('unsafe_mcp_api_endpoint_contract_rows', 0)}`/`{report['runtime']['einvoice_module'].get('dry_run_mcp_api_endpoint_contract_rows', 0)}`/`{report['runtime']['einvoice_module'].get('blocked_mcp_api_endpoint_contract_rows', 0)}`, tool contracts `{report['runtime']['einvoice_module'].get('mcp_tool_contract_rows', 0)}`, disabled tool contracts `{report['runtime']['einvoice_module'].get('disabled_mcp_tool_contract_rows', 0)}`, schema-backed tool contracts `{report['runtime']['einvoice_module'].get('schema_backed_mcp_tool_contract_rows', 0)}`, unsafe tool contracts `{report['runtime']['einvoice_module'].get('unsafe_mcp_tool_contract_rows', 0)}`, answer previews `{report['runtime']['einvoice_module'].get('mcp_answer_preview_rows', 0)}`, contract/dry-run/sandbox/live ready previews `{report['runtime']['einvoice_module'].get('contract_ready_mcp_answer_preview_rows', 0)}`/`{report['runtime']['einvoice_module'].get('dry_run_ready_mcp_answer_preview_rows', 0)}`/`{report['runtime']['einvoice_module'].get('sandbox_ready_mcp_answer_preview_rows', 0)}`/`{report['runtime']['einvoice_module'].get('live_ready_mcp_answer_preview_rows', 0)}`, rejected/stored-body/unsafe previews `{report['runtime']['einvoice_module'].get('rejected_mcp_answer_preview_rows', 0)}`/`{report['runtime']['einvoice_module'].get('stored_body_mcp_answer_preview_rows', 0)}`/`{report['runtime']['einvoice_module'].get('unsafe_mcp_answer_preview_rows', 0)}`, requests `{report['runtime']['einvoice_module'].get('mcp_request_rows', 0)}`, prepared `{report['runtime']['einvoice_module'].get('prepared_mcp_request_rows', 0)}`, payload rows `{report['runtime']['einvoice_module'].get('mcp_request_payload_rows', 0)}`, unblocked requests `{report['runtime']['einvoice_module'].get('unblocked_mcp_request_rows', 0)}`, attempted/secret requests `{report['runtime']['einvoice_module'].get('attempted_or_secret_mcp_request_rows', 0)}`, actions `{report['runtime']['einvoice_module'].get('mcp_actions', 0)}`, views `{report['runtime']['einvoice_module'].get('mcp_views', 0)}`, safe access rules `{report['runtime']['einvoice_module'].get('safe_mcp_access_rules', 0)}`, preview safe access rules `{report['runtime']['einvoice_module'].get('safe_mcp_answer_preview_access_rules', 0)}`, endpoint read-only access `{report['runtime']['einvoice_module'].get('readonly_mcp_api_endpoint_access_rules', 0)}`.",
            f"- AI sources: `{report['runtime']['ai_sources'].get('total', 0)}` total, `{report['runtime']['ai_sources'].get('ready', 0)}` ready, crawl allowed `{report['runtime']['ai_sources'].get('crawl_allowed', 0)}`, index allowed `{report['runtime']['ai_sources'].get('index_allowed', 0)}`.",
            f"- AI RAG source approval packets: `{report['runtime']['ai_source_approval_packets'].get('total', 0)}` total, `{report['runtime']['ai_source_approval_packets'].get('distinct_sources', 0)}` sources, blocked `{report['runtime']['ai_source_approval_packets'].get('blocked', 0)}`, ready for source update `{report['runtime']['ai_source_approval_packets'].get('ready_for_source_update', 0)}`, applied `{report['runtime']['ai_source_approval_packets'].get('applied_to_source', 0)}`, source writes applied `{report['runtime']['ai_source_approval_packets'].get('source_write_applied', 0)}`, crawl attempted `{report['runtime']['ai_source_approval_packets'].get('crawl_attempted', 0)}`, index attempted `{report['runtime']['ai_source_approval_packets'].get('index_attempted', 0)}`, model calls attempted `{report['runtime']['ai_source_approval_packets'].get('model_calls_attempted', 0)}`.",
            f"- AI RAG ingestion checklist: `{report['runtime']['ai_rag_ingestion_checklist'].get('total', 0)}` rows, `{report['runtime']['ai_rag_ingestion_checklist'].get('distinct_sources', 0)}` sources, packet rows `{report['runtime']['ai_rag_ingestion_checklist'].get('packet_rows', 0)}`, safe `{report['runtime']['ai_rag_ingestion_checklist'].get('safe_to_ingest', 0)}`, blocked `{report['runtime']['ai_rag_ingestion_checklist'].get('blocked', 0)}`, owner next `{report['runtime']['ai_rag_ingestion_checklist'].get('owner_approval_next', 0)}`, crawl/index allowed `{report['runtime']['ai_rag_ingestion_checklist'].get('crawl_allowed', 0)}`/`{report['runtime']['ai_rag_ingestion_checklist'].get('index_allowed', 0)}`, model calls attempted `{report['runtime']['ai_rag_ingestion_checklist'].get('model_calls_attempted', 0)}`, journal posting `{report['runtime']['ai_rag_ingestion_checklist'].get('journal_posting_allowed', 0)}`.",
            f"- AI backends: `{report['runtime']['ai_backends'].get('total', 0)}` total, `{report['runtime']['ai_backends'].get('ready', 0)}` ready, model calls allowed `{report['runtime']['ai_backends'].get('model_calls_allowed', 0)}`.",
            f"- AI Hugging Face model catalog: status `{report.get('ai_hf_model_catalog', {}).get('disk', {}).get('catalog_status') or 'none'}`, required present `{len(report.get('ai_hf_model_catalog', {}).get('disk', {}).get('summary', {}).get('required_model_ids_present') or [])}` / `{len(AI_HF_REQUIRED_MODEL_IDS)}`, live verified `{report.get('ai_hf_model_catalog', {}).get('disk', {}).get('summary', {}).get('required_model_ids_live_found_count', 0)}` / `{len(AI_HF_REQUIRED_MODEL_IDS)}`, live check `{report.get('ai_hf_model_catalog', {}).get('disk', {}).get('summary', {}).get('live_check_performed')}`, unsafe backends `{report.get('ai_hf_model_catalog', {}).get('disk', {}).get('summary', {}).get('unsafe_backend_count', 0)}`, disk shape matches `{report.get('ai_hf_model_catalog', {}).get('disk_matches_shape')}`, path `{Path(report.get('ai_hf_model_catalog', {}).get('path', '')).name or 'none'}`.",
            f"- AI bridge/fallback catalog: status `{report.get('ai_bridge_fallback_catalog', {}).get('disk', {}).get('catalog_status') or 'none'}`, Enterprise backend `{report.get('ai_bridge_fallback_catalog', {}).get('disk_summary', {}).get('enterprise_backend_present')}`, ATE-2 `{report.get('ai_bridge_fallback_catalog', {}).get('disk_summary', {}).get('ate2_embedding_backend_present')}`, Armenian generation `{report.get('ai_bridge_fallback_catalog', {}).get('disk_summary', {}).get('armenian_generation_backend_present')}`, source domains `{len(report.get('ai_bridge_fallback_catalog', {}).get('disk_summary', {}).get('required_source_domains_present') or [])}` / `{len(report.get('ai_bridge_fallback_catalog', {}).get('disk_summary', {}).get('required_source_domains') or [])}`, unsafe backends `{report.get('ai_bridge_fallback_catalog', {}).get('disk_summary', {}).get('unsafe_backend_count', 0)}`, code ready `{report.get('ai_bridge_fallback_catalog', {}).get('disk_summary', {}).get('code_ready')}`, safety `{report.get('ai_bridge_fallback_catalog', {}).get('safety_matches')}`, disk shape matches `{report.get('ai_bridge_fallback_catalog', {}).get('disk_matches_shape')}`, path `{Path(report.get('ai_bridge_fallback_catalog', {}).get('path', '')).name or 'none'}`.",
            f"- AI copilot path review package: review `{report.get('ai_copilot_path_review_package', {}).get('disk', {}).get('review_status') or 'none'}`, production `{report.get('ai_copilot_path_review_package', {}).get('disk', {}).get('production_status') or 'none'}`, choices `{report.get('ai_copilot_path_review_package', {}).get('disk_summary', {}).get('seeded_choice_count', 0)}` / `{report.get('ai_copilot_path_review_package', {}).get('disk_summary', {}).get('choice_count', 0)}`, activation ready `{report.get('ai_copilot_path_review_package', {}).get('disk_summary', {}).get('activation_ready_choice_count', 0)}`, Enterprise `{report.get('ai_copilot_path_review_package', {}).get('disk_summary', {}).get('enterprise_backend_present')}`, ATE-2 `{report.get('ai_copilot_path_review_package', {}).get('disk_summary', {}).get('ate2_embedding_backend_present')}`, generation `{report.get('ai_copilot_path_review_package', {}).get('disk_summary', {}).get('armenian_generation_backend_present')}`, models `{report.get('ai_copilot_path_review_package', {}).get('disk_summary', {}).get('required_models_live_found_count', 0)}` / `{report.get('ai_copilot_path_review_package', {}).get('disk_summary', {}).get('required_model_count', 0)}`, sources `{report.get('ai_copilot_path_review_package', {}).get('disk_summary', {}).get('required_source_present_count', 0)}` / `{report.get('ai_copilot_path_review_package', {}).get('disk_summary', {}).get('required_source_count', 0)}`, answers `{report.get('ai_copilot_path_review_package', {}).get('disk_summary', {}).get('answered_key_count', 0)}` / `{report.get('ai_copilot_path_review_package', {}).get('disk_summary', {}).get('expected_answer_key_count', 0)}`, fallback models `{report.get('ai_copilot_path_review_package', {}).get('disk_summary', {}).get('fallback_model_count', 0)}` / `2`, blockers `{report.get('ai_copilot_path_review_package', {}).get('disk_summary', {}).get('production_blocker_count', 0)}`, safety `{report.get('ai_copilot_path_review_package', {}).get('safety_matches')}`, disk shape matches `{report.get('ai_copilot_path_review_package', {}).get('disk_matches_shape')}`, path `{Path(report.get('ai_copilot_path_review_package', {}).get('path', '')).name or 'none'}`.",
            f"- RAG source approval review package: review `{report.get('rag_source_approval_review_package', {}).get('disk', {}).get('review_status') or 'none'}`, production `{report.get('rag_source_approval_review_package', {}).get('disk', {}).get('production_status') or 'none'}`, sources `{report.get('rag_source_approval_review_package', {}).get('disk_summary', {}).get('required_source_present_count', 0)}` / `{report.get('rag_source_approval_review_package', {}).get('disk_summary', {}).get('required_source_count', 0)}`, packets `{report.get('rag_source_approval_review_package', {}).get('disk_summary', {}).get('approval_packet_count', 0)}`, owner/legal pending `{report.get('rag_source_approval_review_package', {}).get('disk_summary', {}).get('owner_pending_count', 0)}` / `{report.get('rag_source_approval_review_package', {}).get('disk_summary', {}).get('legal_pending_count', 0)}`, robots pending `{report.get('rag_source_approval_review_package', {}).get('disk_summary', {}).get('robots_pending_count', 0)}`, metadata-only `{report.get('rag_source_approval_review_package', {}).get('disk_summary', {}).get('metadata_only_count', 0)}`, crawl/index disabled `{report.get('rag_source_approval_review_package', {}).get('disk_summary', {}).get('crawl_disabled_count', 0)}` / `{report.get('rag_source_approval_review_package', {}).get('disk_summary', {}).get('index_disabled_count', 0)}`, unsafe `{report.get('rag_source_approval_review_package', {}).get('disk_summary', {}).get('unsafe_source_count', 0)}`, validation `{report.get('rag_source_approval_review_package', {}).get('disk_summary', {}).get('validation_status') or 'none'}`, blockers `{report.get('rag_source_approval_review_package', {}).get('disk_summary', {}).get('production_blocker_count', 0)}`, safety `{report.get('rag_source_approval_review_package', {}).get('safety_matches')}`, disk shape matches `{report.get('rag_source_approval_review_package', {}).get('disk_matches_shape')}`, path `{Path(report.get('rag_source_approval_review_package', {}).get('path', '')).name or 'none'}`.",
            f"- RAG source discovery catalog: status `{report.get('rag_source_discovery_catalog', {}).get('disk', {}).get('catalog_status') or 'none'}`, sources `{report.get('rag_source_discovery_catalog', {}).get('disk_summary', {}).get('required_source_present_count', 0)}` / `{report.get('rag_source_discovery_catalog', {}).get('disk_summary', {}).get('required_source_count', 0)}`, homepage attempts `{report.get('rag_source_discovery_catalog', {}).get('disk_summary', {}).get('homepage_metadata_attempted_count', 0)}`, robots attempts `{report.get('rag_source_discovery_catalog', {}).get('disk_summary', {}).get('robots_metadata_attempted_count', 0)}`, URL candidates `{report.get('rag_source_discovery_catalog', {}).get('disk_summary', {}).get('homepage_url_candidate_attempt_count', 0)}`, canonical candidates `{report.get('rag_source_discovery_catalog', {}).get('disk_summary', {}).get('canonical_homepage_candidate_count', 0)}`, seeded URL review `{report.get('rag_source_discovery_catalog', {}).get('disk_summary', {}).get('seeded_url_needs_review_count', 0)}`, homepage reachable `{report.get('rag_source_discovery_catalog', {}).get('disk_summary', {}).get('homepage_reachable_count', 0)}`, robots reachable `{report.get('rag_source_discovery_catalog', {}).get('disk_summary', {}).get('robots_reachable_count', 0)}`, network errors `{report.get('rag_source_discovery_catalog', {}).get('disk_summary', {}).get('network_error_count', 0)}`, crawl/index allowed `{report.get('rag_source_discovery_catalog', {}).get('disk_summary', {}).get('crawl_allowed_count', 0)}` / `{report.get('rag_source_discovery_catalog', {}).get('disk_summary', {}).get('index_allowed_count', 0)}`, content stored `{report.get('rag_source_discovery_catalog', {}).get('disk_summary', {}).get('source_content_stored_count', 0)}`, safety `{report.get('rag_source_discovery_catalog', {}).get('safety_matches')}`, disk shape matches `{report.get('rag_source_discovery_catalog', {}).get('disk_matches_shape')}`, path `{Path(report.get('rag_source_discovery_catalog', {}).get('path', '')).name or 'none'}`.",
            f"- AI copilot requests: `{report['runtime']['ai_copilot_requests'].get('total', 0)}` total, latest `{report['runtime']['ai_copilot_requests'].get('latest_state') or 'none'}`, ready sources `{report['runtime']['ai_copilot_requests'].get('latest_ready_source_count', 0)}`, embedding `{report['runtime']['ai_copilot_requests'].get('latest_ready_embedding_backend_count', 0)}`, generation `{report['runtime']['ai_copilot_requests'].get('latest_ready_generation_backend_count', 0)}`, model call attempted `{report['runtime']['ai_copilot_requests'].get('latest_model_calls_attempted')}`, crawl attempted `{report['runtime']['ai_copilot_requests'].get('latest_crawl_attempted')}`, index attempted `{report['runtime']['ai_copilot_requests'].get('latest_index_attempted')}`, accounting mutation attempted `{report['runtime']['ai_copilot_requests'].get('latest_accounting_record_mutation_attempted')}`, journal posting attempted `{report['runtime']['ai_copilot_requests'].get('latest_journal_posting_attempted')}`, filing attempted `{report['runtime']['ai_copilot_requests'].get('latest_filing_submission_attempted')}`.",
            f"- AI copilot guardrail proof: `{report['runtime']['ai_copilot_guardrail_proof'].get('total', 0)}` proof records, latest `{report['runtime']['ai_copilot_guardrail_proof'].get('latest_state') or 'none'}`, id `{report['runtime']['ai_copilot_guardrail_proof'].get('latest_id', 0)}`, language `{report['runtime']['ai_copilot_guardrail_proof'].get('latest_detected_language') or 'none'}`, request state `{report['runtime']['ai_copilot_guardrail_proof'].get('latest_request_state') or 'none'}`, named sources `{report['runtime']['ai_copilot_guardrail_proof'].get('latest_named_source_count', 0)}`, backends `{report['runtime']['ai_copilot_guardrail_proof'].get('latest_backend_count', 0)}`, official source order `{report['runtime']['ai_copilot_guardrail_proof'].get('latest_official_source_order_confirmed')}`, blocked refusal `{report['runtime']['ai_copilot_guardrail_proof'].get('latest_blocked_refusal_confirmed')}`, cleanup `{report['runtime']['ai_copilot_guardrail_proof'].get('latest_cleanup_confirmed')}`, model call attempted `{report['runtime']['ai_copilot_guardrail_proof'].get('latest_model_calls_attempted')}`, journal posting `{report['runtime']['ai_copilot_guardrail_proof'].get('latest_journal_posting_attempted')}`.",
            f"- AI provider policies: `{report['runtime']['ai_provider_policies'].get('total', 0)}` total, latest `{report['runtime']['ai_provider_policies'].get('latest_state') or 'none'}`, source policy `{report['runtime']['ai_provider_policies'].get('latest_source_policy_status') or 'none'}`, backend policy `{report['runtime']['ai_provider_policies'].get('latest_backend_policy_status') or 'none'}`, ready sources `{report['runtime']['ai_provider_policies'].get('latest_ready_source_count', 0)}`, embedding `{report['runtime']['ai_provider_policies'].get('latest_ready_embedding_backend_count', 0)}`, generation `{report['runtime']['ai_provider_policies'].get('latest_ready_generation_backend_count', 0)}`, enterprise `{report['runtime']['ai_provider_policies'].get('latest_ready_enterprise_backend_count', 0)}`, crawl attempted `{report['runtime']['ai_provider_policies'].get('latest_crawl_attempted')}`, index attempted `{report['runtime']['ai_provider_policies'].get('latest_index_attempted')}`, model call attempted `{report['runtime']['ai_provider_policies'].get('latest_model_calls_attempted')}`, credentials stored `{report['runtime']['ai_provider_policies'].get('latest_credentials_stored')}`, accounting mutation allowed `{report['runtime']['ai_provider_policies'].get('latest_accounting_record_mutation_allowed')}`, journal posting allowed `{report['runtime']['ai_provider_policies'].get('latest_journal_posting_allowed')}`, filing allowed `{report['runtime']['ai_provider_policies'].get('latest_filing_submission_allowed')}`.",
            f"- AI RAG sample proof: `{report['runtime']['ai_rag_pipeline_proof'].get('total', 0)}` proof records, latest `{report['runtime']['ai_rag_pipeline_proof'].get('latest_state') or 'none'}`, id `{report['runtime']['ai_rag_pipeline_proof'].get('latest_id', 0)}`, embedding `{report['runtime']['ai_rag_pipeline_proof'].get('latest_embedding_model_id') or 'none'}`, generation `{report['runtime']['ai_rag_pipeline_proof'].get('latest_generation_model_id') or 'none'}`, temp sources `{report['runtime']['ai_rag_pipeline_proof'].get('latest_temporary_sources_created', 0)}`, temp backends `{report['runtime']['ai_rag_pipeline_proof'].get('latest_temporary_backends_created', 0)}`, temp snippets `{report['runtime']['ai_rag_pipeline_proof'].get('latest_temporary_snippets_created', 0)}`, retrieved `{report['runtime']['ai_rag_pipeline_proof'].get('latest_retrieved_snippet_count', 0)}`, request ready `{report['runtime']['ai_rag_pipeline_proof'].get('latest_request_ready')}`, official first `{report['runtime']['ai_rag_pipeline_proof'].get('latest_official_source_first')}`, cleanup `{report['runtime']['ai_rag_pipeline_proof'].get('latest_cleanup_confirmed')}`, model call attempted `{report['runtime']['ai_rag_pipeline_proof'].get('latest_embedding_model_call_attempted')}/{report['runtime']['ai_rag_pipeline_proof'].get('latest_generation_model_call_attempted')}`, journal posting `{report['runtime']['ai_rag_pipeline_proof'].get('latest_journal_posting_attempted')}`.",
            f"- External source intake: `{report['runtime']['external_finance'].get('source_intakes', 0)}` intake packets, `{report['runtime']['external_finance'].get('ready_source_intakes', 0)}` ready for profile, `{report['runtime']['external_finance'].get('profile_created_source_intakes', 0)}` profile created, `{report['runtime']['external_finance'].get('missing_answer_source_intakes', 0)}` missing answers.",
            f"- External source questions: `{report['runtime']['external_source_questions'].get('total', 0)}` total, `{report['runtime']['external_source_questions'].get('required', 0)}` required, `{report['runtime']['external_source_questions'].get('blocking', 0)}` blocking, family-specific coverage `{report['runtime']['external_source_questions'].get('family_specific_families', 0)}` families.",
            f"- External answer templates: `{report['runtime']['external_answer_templates'].get('total', 0)}` total, `{report['runtime']['external_answer_templates'].get('active', 0)}` active, source-family coverage `{report['runtime']['external_answer_templates'].get('source_families', 0)}`, minimum questions `{report['runtime']['external_answer_templates'].get('min_questions', 0)}`, minimum required `{report['runtime']['external_answer_templates'].get('min_required', 0)}`.",
            f"- External onboarding packages: `{report['runtime']['external_onboarding_packages'].get('total', 0)}` total, `{report['runtime']['external_onboarding_packages'].get('active', 0)}` active, ready `{report['runtime']['external_onboarding_packages'].get('ready_for_operator', 0)}`, source-family coverage `{report['runtime']['external_onboarding_packages'].get('source_families', 0)}`, minimum questions `{report['runtime']['external_onboarding_packages'].get('min_questions', 0)}`, minimum required `{report['runtime']['external_onboarding_packages'].get('min_required', 0)}`, TB headers `{report['runtime']['external_onboarding_packages'].get('min_trial_balance_headers', 0)}`, GL headers `{report['runtime']['external_onboarding_packages'].get('min_general_ledger_headers', 0)}`, starter CSV packages `{report['runtime']['external_onboarding_packages'].get('packages_with_starter_csv', 0)}`, unsafe packages `{report['runtime']['external_onboarding_packages'].get('unsafe_packages', 0)}`.",
            f"- External source adapter catalog: schema `{report.get('external_source_adapter_catalog', {}).get('disk', {}).get('schema') or 'none'}`, ready families `{report.get('external_source_adapter_catalog', {}).get('disk_summary', {}).get('ready_source_family_count', 0)}` / `{report.get('external_source_adapter_catalog', {}).get('disk_summary', {}).get('source_family_count', 0)}`, TB coverage `{report.get('external_source_adapter_catalog', {}).get('disk_summary', {}).get('trial_balance_ready_family_count', 0)}` / `{report.get('external_source_adapter_catalog', {}).get('disk_summary', {}).get('source_family_count', 0)}`, GL coverage `{report.get('external_source_adapter_catalog', {}).get('disk_summary', {}).get('general_ledger_ready_family_count', 0)}` / `{report.get('external_source_adapter_catalog', {}).get('disk_summary', {}).get('source_family_count', 0)}`, unsafe profiles `{report.get('external_source_adapter_catalog', {}).get('disk_summary', {}).get('unsafe_profile_count', 0)}`, safety `{report.get('external_source_adapter_catalog', {}).get('safety_matches')}`, disk shape matches `{report.get('external_source_adapter_catalog', {}).get('disk_matches_shape')}`, path `{Path(report.get('external_source_adapter_catalog', {}).get('path', '')).name or 'none'}`.",
            f"- External source-of-record catalog: status `{report.get('external_source_of_record_catalog', {}).get('disk', {}).get('catalog_status') or 'none'}`, profiles `{report.get('external_source_of_record_catalog', {}).get('disk_summary', {}).get('profile_ready_family_count', 0)}` / `{report.get('external_source_of_record_catalog', {}).get('disk_summary', {}).get('source_family_count', 0)}`, adapter `{report.get('external_source_of_record_catalog', {}).get('disk_summary', {}).get('adapter_ready_family_count', 0)}` / `{report.get('external_source_of_record_catalog', {}).get('disk_summary', {}).get('source_family_count', 0)}`, TB `{report.get('external_source_of_record_catalog', {}).get('disk_summary', {}).get('trial_balance_ready_family_count', 0)}` / `{report.get('external_source_of_record_catalog', {}).get('disk_summary', {}).get('source_family_count', 0)}`, GL `{report.get('external_source_of_record_catalog', {}).get('disk_summary', {}).get('general_ledger_ready_family_count', 0)}` / `{report.get('external_source_of_record_catalog', {}).get('disk_summary', {}).get('source_family_count', 0)}`, questions `{report.get('external_source_of_record_catalog', {}).get('disk_summary', {}).get('present_required_question_key_count', 0)}` / `{report.get('external_source_of_record_catalog', {}).get('disk_summary', {}).get('required_question_key_count', 0)}`, views `{report.get('external_source_of_record_catalog', {}).get('disk_summary', {}).get('read_only_sql_view_model_present_count', 0)}` / `{report.get('external_source_of_record_catalog', {}).get('disk_summary', {}).get('read_only_sql_view_model_count', 0)}`, tests `{report.get('external_source_of_record_catalog', {}).get('disk_summary', {}).get('test_file_ready_count', 0)}` / `{report.get('external_source_of_record_catalog', {}).get('disk_summary', {}).get('test_file_count', 0)}`, unsafe profiles `{report.get('external_source_of_record_catalog', {}).get('disk_summary', {}).get('unsafe_profile_count', 0)}`, safety `{report.get('external_source_of_record_catalog', {}).get('safety_matches')}`, disk shape matches `{report.get('external_source_of_record_catalog', {}).get('disk_matches_shape')}`, path `{Path(report.get('external_source_of_record_catalog', {}).get('path', '')).name or 'none'}`.",
            f"- External source adapter contracts: contracts `{report['runtime']['external_finance'].get('adapter_contract_rows', 0)}`, active `{report['runtime']['external_finance'].get('active_adapter_contract_rows', 0)}`, families `{report['runtime']['external_finance'].get('adapter_contract_source_families', 0)}`, TB/GL ready `{report['runtime']['external_finance'].get('adapter_contract_trial_balance_ready_rows', 0)}`/`{report['runtime']['external_finance'].get('adapter_contract_general_ledger_ready_rows', 0)}`, unsafe `{report['runtime']['external_finance'].get('unsafe_adapter_contract_rows', 0)}`, queue linked `{report['runtime']['external_finance'].get('daily_adapter_contract_linked_rows', 0)}`, queue manual ready `{report['runtime']['external_finance'].get('daily_adapter_contract_manual_ready_rows', 0)}`, queue auto fetch `{report['runtime']['external_finance'].get('daily_adapter_contract_automatic_fetch_rows', 0)}`.",
            f"- External daily TB/GL pair readiness: expected `{report['runtime']['external_finance'].get('daily_pair_expected_rows', 0)}`, rows `{report['runtime']['external_finance'].get('daily_pair_rows', 0)}`, contract ready `{report['runtime']['external_finance'].get('daily_pair_contract_ready_rows', 0)}`, manual ready `{report['runtime']['external_finance'].get('daily_pair_manual_ready_rows', 0)}`, can preflight `{report['runtime']['external_finance'].get('daily_pair_can_preflight_rows', 0)}`, can import `{report['runtime']['external_finance'].get('daily_pair_can_import_rows', 0)}`, private receipts `{report['runtime']['external_finance'].get('daily_pair_private_receipt_rows', 0)}`, waiting private exports `{report['runtime']['external_finance'].get('daily_pair_waiting_private_export_rows', 0)}`, guarded import `{report['runtime']['external_finance'].get('daily_pair_guarded_import_rows', 0)}`, unsafe `{report['runtime']['external_finance'].get('daily_pair_unsafe_rows', 0)}`.",
            f"- External file header preflight: schema `{report.get('external_file_header_preflight', {}).get('disk', {}).get('schema') or 'none'}`, packages `{report.get('external_file_header_preflight', {}).get('disk_summary', {}).get('package_count', 0)}`, starter headers ready `{report.get('external_file_header_preflight', {}).get('disk_summary', {}).get('starter_pass_count', 0)}` / `{report.get('external_file_header_preflight', {}).get('disk_summary', {}).get('starter_case_count', 0)}`, negative controls blocked `{report.get('external_file_header_preflight', {}).get('disk_summary', {}).get('negative_blocked_count', 0)}` / `{report.get('external_file_header_preflight', {}).get('disk_summary', {}).get('negative_case_count', 0)}`, all starter headers ready `{report.get('external_file_header_preflight', {}).get('disk_summary', {}).get('all_starter_headers_ready')}`, safety `{report.get('external_file_header_preflight', {}).get('safety_matches')}`, disk shape matches `{report.get('external_file_header_preflight', {}).get('disk_matches_shape')}`, path `{Path(report.get('external_file_header_preflight', {}).get('path', '')).name or 'none'}`.",
            f"- External first source requests: `{report['runtime']['external_finance'].get('first_source_request_rows', 0)}` rows, collect-answer `{report['runtime']['external_finance'].get('first_source_request_collect_answers', 0)}`, complete-answer `{report['runtime']['external_finance'].get('first_source_request_complete_answers', 0)}`, owner-review `{report['runtime']['external_finance'].get('first_source_request_owner_review', 0)}`, import-ready `{report['runtime']['external_finance'].get('first_source_request_import_ready', 0)}`, package-backed `{report['runtime']['external_finance'].get('first_source_request_packaged', 0)}`, template-backed `{report['runtime']['external_finance'].get('first_source_request_template_backed', 0)}`, unsafe `{report['runtime']['external_finance'].get('first_source_request_unsafe', 0)}`, min required `{report['runtime']['external_finance'].get('first_source_request_min_required', 0)}`, min TB/GL headers `{report['runtime']['external_finance'].get('first_source_request_min_tb_headers', 0)}`/`{report['runtime']['external_finance'].get('first_source_request_min_gl_headers', 0)}`.",
            f"- External daily import checklist: `{report['runtime']['external_finance'].get('daily_checklist_rows', 0)}` rows, collect-first-answers `{report['runtime']['external_finance'].get('daily_checklist_collect_answers', 0)}`, answer needed `{report['runtime']['external_finance'].get('daily_checklist_answer_needed', 0)}`, import needed `{report['runtime']['external_finance'].get('daily_checklist_import_needed', 0)}`, safe to import `{report['runtime']['external_finance'].get('daily_checklist_safe_to_import', 0)}`, owner review `{report['runtime']['external_finance'].get('daily_checklist_owner_review', 0)}`, package-backed `{report['runtime']['external_finance'].get('daily_checklist_packaged', 0)}`, unsafe `{report['runtime']['external_finance'].get('daily_checklist_unsafe', 0)}`.",
            f"- External daily import runbook: `{report['runtime']['external_finance'].get('daily_runbook_rows', 0)}` rows, collect-answer `{report['runtime']['external_finance'].get('daily_runbook_collect_answers', 0)}`, first-source collect `{report['runtime']['external_finance'].get('daily_runbook_first_source_collect_answers', 0)}`, refresh needed `{report['runtime']['external_finance'].get('daily_runbook_refresh_needed', 0)}`, ready `{report['runtime']['external_finance'].get('daily_runbook_ready', 0)}`, safe to import `{report['runtime']['external_finance'].get('daily_runbook_safe_to_import', 0)}`, external-only `{report['runtime']['external_finance'].get('daily_runbook_external_source_only', 0)}`, package-backed `{report['runtime']['external_finance'].get('daily_runbook_packaged', 0)}`, unsafe `{report['runtime']['external_finance'].get('daily_runbook_unsafe', 0)}`.",
            f"- External daily import adapter queue: `{report['runtime']['external_finance'].get('daily_adapter_rows', 0)}` rows, TB/GL `{report['runtime']['external_finance'].get('daily_adapter_trial_balance_rows', 0)}`/`{report['runtime']['external_finance'].get('daily_adapter_general_ledger_rows', 0)}`, pending answers `{report['runtime']['external_finance'].get('daily_adapter_pending_answers', 0)}`, collect answers `{report['runtime']['external_finance'].get('daily_adapter_collect_answers', 0)}`, manual ready `{report['runtime']['external_finance'].get('daily_adapter_manual_ready', 0)}`, connector contract `{report['runtime']['external_finance'].get('daily_adapter_connector_contract', 0)}`, safe to prepare `{report['runtime']['external_finance'].get('daily_adapter_safe_to_prepare', 0)}`, automatic fetch `{report['runtime']['external_finance'].get('daily_adapter_automatic_fetch', 0)}`, unsafe `{report['runtime']['external_finance'].get('daily_adapter_unsafe', 0)}`.",
            f"- External answer import wizard: models `{report['runtime']['external_answer_import_wizard'].get('models', 0)}`, views `{report['runtime']['external_answer_import_wizard'].get('views', 0)}`, actions `{report['runtime']['external_answer_import_wizard'].get('actions', 0)}`, safe access rules `{report['runtime']['external_answer_import_wizard'].get('safe_access_rules', 0)}`.",
            f"- External file header preflight wizard: models `{report['runtime']['external_file_header_preflight_wizard'].get('models', 0)}`, views `{report['runtime']['external_file_header_preflight_wizard'].get('views', 0)}`, actions `{report['runtime']['external_file_header_preflight_wizard'].get('actions', 0)}`, safe access rules `{report['runtime']['external_file_header_preflight_wizard'].get('safe_access_rules', 0)}`.",
            f"- External file sample preflight wizard: models `{report['runtime']['external_file_sample_preflight_wizard'].get('models', 0)}`, views `{report['runtime']['external_file_sample_preflight_wizard'].get('views', 0)}`, actions `{report['runtime']['external_file_sample_preflight_wizard'].get('actions', 0)}`, safe access rules `{report['runtime']['external_file_sample_preflight_wizard'].get('safe_access_rules', 0)}`.",
            f"- External file pair preflight wizard: models `{report['runtime']['external_file_pair_preflight_wizard'].get('models', 0)}`, views `{report['runtime']['external_file_pair_preflight_wizard'].get('views', 0)}`, actions `{report['runtime']['external_file_pair_preflight_wizard'].get('actions', 0)}`, safe access rules `{report['runtime']['external_file_pair_preflight_wizard'].get('safe_access_rules', 0)}`.",
            f"- External file pair import wizard: models `{report['runtime']['external_file_pair_import_wizard'].get('models', 0)}`, views `{report['runtime']['external_file_pair_import_wizard'].get('views', 0)}`, actions `{report['runtime']['external_file_pair_import_wizard'].get('actions', 0)}`, safe access rules `{report['runtime']['external_file_pair_import_wizard'].get('safe_access_rules', 0)}`, private receipt field `{report['runtime']['external_file_pair_import_wizard'].get('private_receipt_field', 0)}`, private receipt view fields `{report['runtime']['external_file_pair_import_wizard'].get('private_receipt_view_fields', 0)}`, batch receipt field `{report['runtime']['external_file_pair_import_wizard'].get('batch_private_receipt_field', 0)}`, batch pair key field `{report['runtime']['external_file_pair_import_wizard'].get('batch_pair_group_field', 0)}`, batch trace view fields `{report['runtime']['external_file_pair_import_wizard'].get('batch_trace_view_fields', 0)}`, receipt review-batch field `{report['runtime']['external_file_pair_import_wizard'].get('receipt_review_batch_field', 0)}`, receipt review-batch view fields `{report['runtime']['external_file_pair_import_wizard'].get('receipt_review_batch_view_fields', 0)}`, batch review status/action `{report['runtime']['external_file_pair_import_wizard'].get('batch_review_status_field', 0)}`/`{report['runtime']['external_file_pair_import_wizard'].get('batch_review_action_field', 0)}`, review-ready fields `{report['runtime']['external_file_pair_import_wizard'].get('batch_review_ready_fields', 0)}`, review views/filters `{report['runtime']['external_file_pair_import_wizard'].get('batch_review_view_fields', 0)}`/`{report['runtime']['external_file_pair_import_wizard'].get('batch_review_search_filters', 0)}`.",
            f"- External import wizard guard: method `{report['filesystem']['external_import_wizard_guard'].get('guard_method')}`, checklist `{report['filesystem']['external_import_wizard_guard'].get('uses_daily_checklist_view')}`, TB/GL wizard guards `{report['filesystem']['external_import_wizard_guard'].get('trial_balance_calls_guard')}`/`{report['filesystem']['external_import_wizard_guard'].get('general_ledger_calls_guard')}`, default aliases `{report['filesystem']['external_import_wizard_guard'].get('trial_balance_uses_default_aliases')}`/`{report['filesystem']['external_import_wizard_guard'].get('general_ledger_uses_default_aliases')}`, focused tests `{report['filesystem']['external_import_wizard_guard'].get('test_blocks_trial_balance')}`/`{report['filesystem']['external_import_wizard_guard'].get('test_blocks_general_ledger')}`/`{report['filesystem']['external_import_wizard_guard'].get('test_allows_approved_intake')}`/`{report['filesystem']['external_import_wizard_guard'].get('test_one_c_default_aliases')}`/`{report['filesystem']['external_import_wizard_guard'].get('test_armenian_default_aliases')}`.",
            f"- External source intake approval wizard: models `{report['runtime']['external_source_intake_approval_wizard'].get('models', 0)}`, views `{report['runtime']['external_source_intake_approval_wizard'].get('views', 0)}`, actions `{report['runtime']['external_source_intake_approval_wizard'].get('actions', 0)}`, safe access rules `{report['runtime']['external_source_intake_approval_wizard'].get('safe_access_rules', 0)}`.",
            f"- External source intake proof: `{report['runtime']['external_source_intake_proof'].get('total', 0)}` proof records, latest `{report['runtime']['external_source_intake_proof'].get('latest_state') or 'none'}`, cleanup `{report['runtime']['external_source_intake_proof'].get('latest_cleanup_confirmed')}`, journal posting attempted `{report['runtime']['external_source_intake_proof'].get('latest_journal_posting_attempted')}`, templates `{report['runtime']['external_source_intake_proof'].get('latest_answer_templates_used', 0)}`, temp intakes `{report['runtime']['external_source_intake_proof'].get('latest_temporary_intakes_created', 0)}`, owner-approved `{report['runtime']['external_source_intake_proof'].get('latest_owner_approved_intakes', 0)}`, profile-created `{report['runtime']['external_source_intake_proof'].get('latest_profile_created_intakes', 0)}`, temp profiles `{report['runtime']['external_source_intake_proof'].get('latest_temporary_profiles_created', 0)}`, column maps `{report['runtime']['external_source_intake_proof'].get('latest_column_maps_created', 0)}`.",
            f"- External daily checklist proof: `{report['runtime']['external_daily_checklist_proof'].get('total', 0)}` proof records, latest `{report['runtime']['external_daily_checklist_proof'].get('latest_state') or 'none'}`, cleanup `{report['runtime']['external_daily_checklist_proof'].get('latest_cleanup_confirmed')}`, journal posting attempted `{report['runtime']['external_daily_checklist_proof'].get('latest_journal_posting_attempted')}`, temp profiles `{report['runtime']['external_daily_checklist_proof'].get('latest_temporary_profiles_created', 0)}`, temp intakes `{report['runtime']['external_daily_checklist_proof'].get('latest_temporary_intakes_created', 0)}`, checklist rows `{report['runtime']['external_daily_checklist_proof'].get('latest_checklist_rows', 0)}`, complete-answer rows `{report['runtime']['external_daily_checklist_proof'].get('latest_complete_source_answers_rows', 0)}`, owner-review rows `{report['runtime']['external_daily_checklist_proof'].get('latest_owner_review_rows', 0)}`, import-first rows `{report['runtime']['external_daily_checklist_proof'].get('latest_import_first_dataset_rows', 0)}`, safe-to-import rows `{report['runtime']['external_daily_checklist_proof'].get('latest_safe_to_import_rows', 0)}`.",
            f"- External source record blocker proof: `{report['runtime']['external_source_record_blocker_proof'].get('total', 0)}` proof records, latest `{report['runtime']['external_source_record_blocker_proof'].get('latest_state') or 'none'}`, cleanup `{report['runtime']['external_source_record_blocker_proof'].get('latest_cleanup_confirmed')}`, journal posting attempted `{report['runtime']['external_source_record_blocker_proof'].get('latest_journal_posting_attempted')}`, profiles `{report['runtime']['external_source_record_blocker_proof'].get('latest_primary_source_profile_rows', 0)}`, checklist rows `{report['runtime']['external_source_record_blocker_proof'].get('latest_checklist_rows', 0)}`, collect-answer rows `{report['runtime']['external_source_record_blocker_proof'].get('latest_collect_first_source_answers_rows', 0)}`, owner-review rows `{report['runtime']['external_source_record_blocker_proof'].get('latest_owner_review_rows', 0)}`, import-first rows `{report['runtime']['external_source_record_blocker_proof'].get('latest_import_first_dataset_rows', 0)}`, operator-action rows `{report['runtime']['external_source_record_blocker_proof'].get('latest_operator_action_rows', 0)}`, package-backed rows `{report['runtime']['external_source_record_blocker_proof'].get('latest_package_backed_rows', 0)}`, unsafe rows `{report['runtime']['external_source_record_blocker_proof'].get('latest_unsafe_rows', 0)}`.",
            f"- External sample pipeline proof: `{report['runtime']['external_pipeline_proof'].get('total', 0)}` proof records, latest `{report['runtime']['external_pipeline_proof'].get('latest_state') or 'none'}`, cleanup `{report['runtime']['external_pipeline_proof'].get('latest_cleanup_confirmed')}`, journal posting attempted `{report['runtime']['external_pipeline_proof'].get('latest_journal_posting_attempted')}`, TB report rows `{report['runtime']['external_pipeline_proof'].get('latest_trial_balance_report_rows', 0)}`, GL report rows `{report['runtime']['external_pipeline_proof'].get('latest_general_ledger_report_rows', 0)}`, statement summary rows `{report['runtime']['external_pipeline_proof'].get('latest_statement_summary_rows', 0)}`, reporting-ready rows `{report['runtime']['external_pipeline_proof'].get('latest_reporting_ready_rows', 0)}`, Balance Sheet rows `{report['runtime']['external_pipeline_proof'].get('latest_balance_sheet_rows', 0)}`, Profit and Loss rows `{report['runtime']['external_pipeline_proof'].get('latest_profit_loss_rows', 0)}`, analysis rows `{report['runtime']['external_pipeline_proof'].get('latest_financial_analysis_metric_rows', 0)}`, ratio rows `{report['runtime']['external_pipeline_proof'].get('latest_financial_ratio_rows', 0)}`, trend rows `{report['runtime']['external_pipeline_proof'].get('latest_financial_trend_rows', 0)}`.",
            f"- External statement package proof values: external-source-only `{report['runtime']['external_pipeline_proof'].get('latest_external_source_only_confirmed')}`, statements `{report['runtime']['external_pipeline_proof'].get('latest_statement_consumer_confirmed')}`, presentation `{report['runtime']['external_pipeline_proof'].get('latest_balance_sheet_presentation_confirmed')}`, analysis `{report['runtime']['external_pipeline_proof'].get('latest_analysis_consumer_confirmed')}`, ratios `{report['runtime']['external_pipeline_proof'].get('latest_ratio_consumer_confirmed')}`, trends `{report['runtime']['external_pipeline_proof'].get('latest_trend_consumer_confirmed')}`, dashboard `{report['runtime']['external_pipeline_proof'].get('latest_dashboard_consumer_confirmed')}`, assets `{report['runtime']['external_pipeline_proof'].get('latest_total_assets_amount', 0)}`, current result `{report['runtime']['external_pipeline_proof'].get('latest_current_period_result_amount', 0)}`, balance gap `{report['runtime']['external_pipeline_proof'].get('latest_balance_gap_after_current_result_amount', 0)}`, current ratio `{report['runtime']['external_pipeline_proof'].get('latest_current_ratio_value', 0)}`, dashboard ready rows `{report['runtime']['external_pipeline_proof'].get('latest_finance_dashboard_ready_rows', 0)}`.",
            f"- Bank statement import: `{report['runtime']['bank_statement_import'].get('profiles', 0)}` profiles, `{report['runtime']['bank_statement_import'].get('active_profiles', 0)}` active, CAMT.052 `{report['runtime']['bank_statement_import'].get('camt_profiles', 0)}`, MT940 `{report['runtime']['bank_statement_import'].get('mt940_profiles', 0)}`, CSV `{report['runtime']['bank_statement_import'].get('csv_profiles', 0)}`, runs `{report['runtime']['bank_statement_import'].get('runs', 0)}`, lines `{report['runtime']['bank_statement_import'].get('lines', 0)}`, matches `{report['runtime']['bank_statement_import'].get('matches', 0)}`.",
            f"- Release manifest snapshot: `{report['runtime']['release_snapshot'].get('total', 0)}` snapshots, latest `{report['runtime']['release_snapshot'].get('latest_state') or 'none'}`, version `{report['runtime']['release_snapshot'].get('latest_version') or 'none'}`, modules `{report['runtime']['release_snapshot'].get('latest_module_count', 0)}`, lines `{report['runtime']['release_snapshot'].get('line_rows', 0)}`, aligned `{report['runtime']['release_snapshot'].get('latest_version_aligned_count', 0)}`, mismatches `{report['runtime']['release_snapshot'].get('latest_version_mismatch_count', 0)}`, missing filesystem `{report['runtime']['release_snapshot'].get('latest_missing_filesystem_count', 0)}`, tests `{report['runtime']['release_snapshot'].get('latest_test_count_total', 0)}`, files `{report['runtime']['release_snapshot'].get('latest_source_file_count', 0)}`, LOC `{report['runtime']['release_snapshot'].get('latest_total_python_loc', 0)}`, accounting deltas `{report['runtime']['release_snapshot'].get('latest_account_move_count_delta', 0)}/{report['runtime']['release_snapshot'].get('latest_account_account_count_delta', 0)}/{report['runtime']['release_snapshot'].get('latest_account_tax_count_delta', 0)}`.",
            f"- Operator checklist: `{report['runtime']['operator_checklist'].get('total', 0)}` seeded owner-action items, open `{report['runtime']['operator_checklist'].get('open', 0)}`, in progress `{report['runtime']['operator_checklist'].get('in_progress', 0)}`, blocked `{report['runtime']['operator_checklist'].get('blocked', 0)}`, done `{report['runtime']['operator_checklist'].get('done', 0)}`, high priority `{report['runtime']['operator_checklist'].get('high_priority', 0)}`, chart/tax/e-invoice `{report['runtime']['operator_checklist'].get('chart', 0)}/{report['runtime']['operator_checklist'].get('tax', 0)}/{report['runtime']['operator_checklist'].get('e_invoice', 0)}`, external finance `{report['runtime']['operator_checklist'].get('external_finance', 0)}`, AI `{report['runtime']['operator_checklist'].get('ai', 0)}`, OCA `{report['runtime']['operator_checklist'].get('oca', 0)}`.",
            f"- Operator answer requests: `{report['runtime']['operator_checklist'].get('answer_request_items', 0)}` template-backed items, with gates `{report['runtime']['operator_checklist'].get('answer_request_with_gate', 0)}`, with evidence `{report['runtime']['operator_checklist'].get('answer_request_with_evidence', 0)}`, with completion criteria `{report['runtime']['operator_checklist'].get('answer_request_with_completion', 0)}`, min answer keys `{report['runtime']['operator_checklist'].get('min_answer_key_count', 0)}`, unsafe `{report['runtime']['operator_checklist'].get('unsafe_answer_requests', 0)}`, external first-source request `{report['runtime']['operator_checklist'].get('external_first_source_answer_request', 0)}`, actions `{report['runtime']['operator_checklist'].get('answer_request_actions', 0)}`.",
            f"- Operator answer intake previews: models `{report['runtime']['operator_answer_intake'].get('models', 0)}`, views `{report['runtime']['operator_answer_intake'].get('views', 0)}`, actions `{report['runtime']['operator_answer_intake'].get('actions', 0)}`, safe access `{report['runtime']['operator_answer_intake'].get('safe_access_rules', 0)}`, previews `{report['runtime']['operator_answer_intake'].get('previews', 0)}`, ready `{report['runtime']['operator_answer_intake'].get('ready_for_review', 0)}`, missing answers `{report['runtime']['operator_answer_intake'].get('missing_answers', 0)}`, missing evidence `{report['runtime']['operator_answer_intake'].get('missing_evidence', 0)}`, invalid JSON `{report['runtime']['operator_answer_intake'].get('invalid_json', 0)}`, unsafe `{report['runtime']['operator_answer_intake'].get('unsafe_previews', 0)}`.",
            f"- Operator answer bundles: models `{report['runtime']['operator_answer_bundle'].get('models', 0)}`, views `{report['runtime']['operator_answer_bundle'].get('views', 0)}`, actions `{report['runtime']['operator_answer_bundle'].get('actions', 0)}`, safe access `{report['runtime']['operator_answer_bundle'].get('safe_access_rules', 0)}`, bundles `{report['runtime']['operator_answer_bundle'].get('bundles', 0)}`, lines `{report['runtime']['operator_answer_bundle'].get('lines', 0)}`, latest items `{report['runtime']['operator_answer_bundle'].get('latest_item_count', 0)}`, latest keys `{report['runtime']['operator_answer_bundle'].get('latest_answer_key_count_total', 0)}`, latest evidence rows `{report['runtime']['operator_answer_bundle'].get('latest_evidence_request_count', 0)}`, template stored `{report['runtime']['operator_answer_bundle'].get('latest_template_payload_stored')}`, filled answer bodies `{report['runtime']['operator_answer_bundle'].get('latest_filled_answer_body_stored')}`, unsafe `{report['runtime']['operator_answer_bundle'].get('unsafe_bundles', 0)}`.",
            f"- Operator bundle intake previews: models `{report['runtime']['operator_answer_bundle_intake'].get('models', 0)}`, views `{report['runtime']['operator_answer_bundle_intake'].get('views', 0)}`, actions `{report['runtime']['operator_answer_bundle_intake'].get('actions', 0)}`, safe access `{report['runtime']['operator_answer_bundle_intake'].get('safe_access_rules', 0)}`, previews `{report['runtime']['operator_answer_bundle_intake'].get('previews', 0)}`, ready `{report['runtime']['operator_answer_bundle_intake'].get('ready_for_review', 0)}`, operator ready `{report['runtime']['operator_answer_bundle_intake'].get('operator_ready_for_review', 0)}`, synthetic ready `{report['runtime']['operator_answer_bundle_intake'].get('synthetic_ready_for_review', 0)}`, legacy ready `{report['runtime']['operator_answer_bundle_intake'].get('legacy_unknown_ready_for_review', 0)}`, unclassified `{report['runtime']['operator_answer_bundle_intake'].get('unclassified_previews', 0)}`, missing items `{report['runtime']['operator_answer_bundle_intake'].get('missing_items', 0)}`, missing answers `{report['runtime']['operator_answer_bundle_intake'].get('missing_answers', 0)}`, missing evidence `{report['runtime']['operator_answer_bundle_intake'].get('missing_evidence', 0)}`, invalid JSON `{report['runtime']['operator_answer_bundle_intake'].get('invalid_json', 0)}`, latest `{report['runtime']['operator_answer_bundle_intake'].get('latest_validation_status') or 'none'}`, latest source `{report['runtime']['operator_answer_bundle_intake'].get('latest_source_kind') or 'none'}`, unsafe `{report['runtime']['operator_answer_bundle_intake'].get('unsafe_previews', 0)}`.",
            f"- Operator bundle owner evidence: operator-ready `{report['runtime']['operator_answer_bundle_intake'].get('operator_ready_for_review', 0)}`, synthetic-ready `{report['runtime']['operator_answer_bundle_intake'].get('synthetic_ready_for_review', 0)}`, latest source `{report['runtime']['operator_answer_bundle_intake'].get('latest_source_kind') or 'none'}`; clears only when a ready `operator_supplied` bundle preview exists.",
            f"- Operator dashboard rollup: rows `{report['runtime']['operator_dashboard'].get('rows', 0)}`, answer requests `{report['runtime']['operator_dashboard'].get('current_answer_request_count', 0)}`, answer keys `{report['runtime']['operator_dashboard'].get('answer_key_count_total', 0)}`, bundles `{report['runtime']['operator_dashboard'].get('bundle_count', 0)}`, operator-ready previews `{report['runtime']['operator_dashboard'].get('operator_ready_bundle_preview_count', 0)}`, synthetic-ready previews `{report['runtime']['operator_dashboard'].get('synthetic_ready_bundle_preview_count', 0)}`, readiness `{report['runtime']['operator_dashboard'].get('readiness_status') or 'none'}`, owner evidence ready `{report['runtime']['operator_dashboard'].get('owner_evidence_ready')}`, unsafe `{report['runtime']['operator_dashboard'].get('unsafe_answer_request_count', 0)}/{report['runtime']['operator_dashboard'].get('unsafe_intake_preview_count', 0)}`, answer bodies stored `{report['runtime']['operator_dashboard'].get('answer_body_stored')}`.",
            f"- Operator notification rollup: rows `{report['runtime']['operator_notification_rollup'].get('rows', 0)}`, open `{report['runtime']['operator_notification_rollup'].get('open_item_count', 0)}`, overdue `{report['runtime']['operator_notification_rollup'].get('overdue_item_count', 0)}`, due soon `{report['runtime']['operator_notification_rollup'].get('due_soon_item_count', 0)}`, no due `{report['runtime']['operator_notification_rollup'].get('no_due_date_item_count', 0)}`, answer requests `{report['runtime']['operator_notification_rollup'].get('current_answer_request_count', 0)}`, status `{report['runtime']['operator_notification_rollup'].get('notification_status') or 'none'}`, sends email `{report['runtime']['operator_notification_rollup'].get('sends_email')}`, creates activities `{report['runtime']['operator_notification_rollup'].get('creates_activity')}`, clears owner gate `{report['runtime']['operator_notification_rollup'].get('clears_owner_gate')}`, unsafe `{report['runtime']['operator_notification_rollup'].get('unsafe_answer_request_count', 0)}`.",
            f"- Operator decision board: rows `{report['runtime']['operator_decision_board'].get('rows', 0)}`, blocked `{report['runtime']['operator_decision_board'].get('blocked_rows', 0)}`, evidence ready `{report['runtime']['operator_decision_board'].get('evidence_ready_rows', 0)}`, production evidence `{report['runtime']['operator_decision_board'].get('production_evidence_ready_rows', 0)}`, recommended evidence rows `{report['runtime']['operator_decision_board'].get('recommended_answer_evidence_rows', 0)}`, recommended board ready `{report['runtime']['operator_decision_board'].get('recommended_answer_ready_rows', 0)}`, recommended keys `{report['runtime']['operator_decision_board'].get('recommended_answer_evidence_answered_key_count_total', 0)}` / `{report['runtime']['operator_decision_board'].get('recommended_answer_evidence_answer_key_count_total', 0)}`, answer keys `{report['runtime']['operator_decision_board'].get('answer_key_count_total', 0)}`, blocked gates `{report['runtime']['operator_decision_board'].get('blocked_gate_count_total', 0)}`, open related items `{report['runtime']['operator_decision_board'].get('open_related_item_count_total', 0)}`, first-source evidence `{report['runtime']['operator_decision_board'].get('first_source_evidence_rows', 0)}`, chart replacement evidence `{report['runtime']['operator_decision_board'].get('chart_replacement_evidence_rows', 0)}`, RAG policy evidence `{report['runtime']['operator_decision_board'].get('rag_policy_evidence_rows', 0)}`, tax/e-invoice evidence `{report['runtime']['operator_decision_board'].get('tax_einvoice_evidence_rows', 0)}`, HayHashvapah MCP evidence `{report['runtime']['operator_decision_board'].get('hayhashvapah_mcp_evidence_rows', 0)}`, unsafe `{report['runtime']['operator_decision_board'].get('unsafe_decision_count', 0)}`, recommended unsafe `{report['runtime']['operator_decision_board'].get('recommended_answer_evidence_unsafe_rows', 0)}`, statuses `{report['runtime']['operator_decision_board'].get('decision_status_summary') or 'none'}`, recommended statuses `{report['runtime']['operator_decision_board'].get('recommended_answer_ready_summary') or 'none'}`.",
            f"- Operator evidence handoff queue: rows `{report['runtime']['operator_evidence_handoff'].get('rows', 0)}`, answer keys `{report['runtime']['operator_evidence_handoff'].get('answer_key_count_total', 0)}`, private references `{report['runtime']['operator_evidence_handoff'].get('private_reference_rows', 0)}`, latest bundle rows `{report['runtime']['operator_evidence_handoff'].get('latest_bundle_contains_item_rows', 0)}`, operator-ready previews `{report['runtime']['operator_evidence_handoff'].get('operator_ready_bundle_preview_count', 0)}`, synthetic-ready previews `{report['runtime']['operator_evidence_handoff'].get('synthetic_ready_bundle_preview_count', 0)}`, unsafe `{report['runtime']['operator_evidence_handoff'].get('unsafe_handoff_rows', 0)}`, statuses `{report['runtime']['operator_evidence_handoff'].get('handoff_status_summary') or 'none'}`.",
            f"- Owner decision packet: generated decisions `{report.get('owner_decision_packet', {}).get('generated', {}).get('decision_count', 0)}`, blocked `{report.get('owner_decision_packet', {}).get('generated', {}).get('blocked_decision_count', 0)}`, disk shape matches `{report.get('owner_decision_packet', {}).get('disk_matches_shape')}`, path `{Path(report.get('owner_decision_packet', {}).get('path', '')).name or 'none'}`.",
            f"- Owner answer template: generated decisions `{report.get('owner_answer_template', {}).get('generated', {}).get('decision_count', 0)}`, answer keys `{report.get('owner_answer_template', {}).get('generated', {}).get('answer_key_count', 0)}`, filled answers `{report.get('owner_answer_template', {}).get('filled_answer_count', 0)}`, disk shape matches `{report.get('owner_answer_template', {}).get('disk_matches_shape')}`, path `{Path(report.get('owner_answer_template', {}).get('path', '')).name or 'none'}`.",
            f"- Operator evidence bundle template: generated items `{report.get('operator_evidence_bundle_template', {}).get('generated', {}).get('item_count', 0)}`, answer keys `{report.get('operator_evidence_bundle_template', {}).get('generated', {}).get('answer_key_count_total', 0)}`, filled answers `{report.get('operator_evidence_bundle_template', {}).get('filled_answer_count', 0)}`, disk shape matches `{report.get('operator_evidence_bundle_template', {}).get('disk_matches_shape')}`, source kind `{report.get('operator_evidence_bundle_template', {}).get('disk', {}).get('source_kind') or 'none'}`, path `{Path(report.get('operator_evidence_bundle_template', {}).get('path', '')).name or 'none'}`.",
            f"- Operator evidence bundle validation: status `{report.get('operator_evidence_bundle_validation', {}).get('disk', {}).get('validation_status') or 'none'}`, matched items `{report.get('operator_evidence_bundle_validation', {}).get('disk', {}).get('matched_item_count', 0)}` / `{report.get('operator_evidence_bundle_validation', {}).get('generated', {}).get('expected_item_count', 0)}`, answered keys `{report.get('operator_evidence_bundle_validation', {}).get('disk', {}).get('answered_key_count_total', 0)}` / `{report.get('operator_evidence_bundle_validation', {}).get('generated', {}).get('answer_key_count_total', 0)}`, missing keys `{report.get('operator_evidence_bundle_validation', {}).get('disk', {}).get('missing_key_count_total', 0)}`, operator evidence ready `{report.get('operator_evidence_bundle_validation', {}).get('disk', {}).get('operator_evidence_ready')}`, disk shape matches `{report.get('operator_evidence_bundle_validation', {}).get('disk_matches_shape')}`, path `{Path(report.get('operator_evidence_bundle_validation', {}).get('path', '')).name or 'none'}`.",
            f"- Operator first-source validation bridge: operator keys answered `{report.get('operator_evidence_bundle_validation', {}).get('disk', {}).get('external_first_source', {}).get('operator_answered_key_count', 0)}` / `{report.get('operator_evidence_bundle_validation', {}).get('disk', {}).get('external_first_source', {}).get('operator_answer_key_count', 0)}`, source-intake keys answered `{report.get('operator_evidence_bundle_validation', {}).get('disk', {}).get('external_first_source', {}).get('source_intake_answered_key_count', 0)}` / `{report.get('operator_evidence_bundle_validation', {}).get('disk', {}).get('external_first_source', {}).get('source_intake_required_key_count', 0)}`, direct overlap `{report.get('operator_evidence_bundle_validation', {}).get('disk', {}).get('external_first_source', {}).get('source_intake_direct_overlap_count', 0)}`, ready for source answer import `{report.get('operator_evidence_bundle_validation', {}).get('disk', {}).get('external_first_source', {}).get('ready_for_source_answer_import')}`, ready for owner approval review `{report.get('operator_evidence_bundle_validation', {}).get('disk', {}).get('external_first_source', {}).get('ready_for_owner_approval_review')}`.",
            f"- Recommended operator evidence bundle: status `{report.get('operator_evidence_bundle_recommended', {}).get('disk', {}).get('recommendation_status') or 'none'}`, answered `{report.get('operator_evidence_bundle_recommended', {}).get('filled_answer_count', 0)}` / `{report.get('operator_evidence_bundle_recommended', {}).get('disk', {}).get('answer_key_count_total', 0)}`, evidence `{report.get('operator_evidence_bundle_recommended', {}).get('evidence_present_count', 0)}` / `{report.get('operator_evidence_bundle_recommended', {}).get('disk', {}).get('item_count', 0)}`, owner notes `{report.get('operator_evidence_bundle_recommended', {}).get('owner_notes_present_count', 0)}` / `{report.get('operator_evidence_bundle_recommended', {}).get('disk', {}).get('item_count', 0)}`, safety `{report.get('operator_evidence_bundle_recommended', {}).get('safety_matches')}`, disk shape matches `{report.get('operator_evidence_bundle_recommended', {}).get('disk_matches_shape')}`, path `{Path(report.get('operator_evidence_bundle_recommended', {}).get('path', '')).name or 'none'}`.",
            f"- Recommended operator evidence validation: status `{report.get('operator_evidence_bundle_recommended_validation', {}).get('disk', {}).get('validation_status') or 'none'}`, source `{report.get('operator_evidence_bundle_recommended_validation', {}).get('disk', {}).get('source_kind') or 'none'}`, matched `{report.get('operator_evidence_bundle_recommended_validation', {}).get('disk', {}).get('matched_item_count', 0)}` / `{report.get('operator_evidence_bundle_recommended_validation', {}).get('generated', {}).get('expected_item_count', 0)}`, answered `{report.get('operator_evidence_bundle_recommended_validation', {}).get('disk', {}).get('answered_key_count_total', 0)}` / `{report.get('operator_evidence_bundle_recommended_validation', {}).get('generated', {}).get('answer_key_count_total', 0)}`, evidence `{report.get('operator_evidence_bundle_recommended_validation', {}).get('disk', {}).get('evidence_present_count', 0)}`, operator ready `{report.get('operator_evidence_bundle_recommended_validation', {}).get('disk', {}).get('operator_evidence_ready')}`, first-source `{report.get('operator_evidence_bundle_recommended_validation', {}).get('disk', {}).get('external_first_source', {}).get('source_intake_answered_key_count', 0)}` / `{report.get('operator_evidence_bundle_recommended_validation', {}).get('disk', {}).get('external_first_source', {}).get('source_intake_required_key_count', 0)}`, profile ready `{report.get('operator_evidence_bundle_recommended_validation', {}).get('disk', {}).get('external_first_source', {}).get('ready_for_profile_creation')}`, safety `{report.get('operator_evidence_bundle_recommended_validation', {}).get('safety_matches')}`, disk shape matches `{report.get('operator_evidence_bundle_recommended_validation', {}).get('disk_matches_shape')}`, path `{Path(report.get('operator_evidence_bundle_recommended_validation', {}).get('path', '')).name or 'none'}`.",
            f"- First-source answer packet: answer keys `{report.get('first_source_answer_packet', {}).get('generated', {}).get('answer_key_count', 0)}`, source-intake required `{report.get('first_source_answer_packet', {}).get('generated', {}).get('source_intake_required_key_count', 0)}`, direct overlap `{report.get('first_source_answer_packet', {}).get('generated', {}).get('source_intake_direct_overlap_count', 0)}`, filled answers `{report.get('first_source_answer_packet', {}).get('filled_answer_count', 0)}`, disk shape matches `{report.get('first_source_answer_packet', {}).get('disk_matches_shape')}`, path `{Path(report.get('first_source_answer_packet', {}).get('path', '')).name or 'none'}`.",
            f"- First-source answer validation: status `{report.get('first_source_answer_validation', {}).get('disk', {}).get('validation_status') or 'none'}`, answered `{report.get('first_source_answer_validation', {}).get('disk', {}).get('answered_key_count', 0)}` / `{report.get('first_source_answer_validation', {}).get('generated', {}).get('expected_answer_key_count', 0)}`, source-intake answered `{report.get('first_source_answer_validation', {}).get('disk', {}).get('source_intake_answered_key_count', 0)}` / `{report.get('first_source_answer_validation', {}).get('generated', {}).get('source_intake_required_key_count', 0)}`, evidence present `{report.get('first_source_answer_validation', {}).get('disk', {}).get('evidence_present')}`, approval phrase present `{report.get('first_source_answer_validation', {}).get('disk', {}).get('approval_phrase_present')}`, source ready `{report.get('first_source_answer_validation', {}).get('disk', {}).get('ready_for_source_answer_import')}`, owner-review ready `{report.get('first_source_answer_validation', {}).get('disk', {}).get('ready_for_owner_approval_review')}`, disk shape matches `{report.get('first_source_answer_validation', {}).get('disk_matches_shape')}`, path `{Path(report.get('first_source_answer_validation', {}).get('path', '')).name or 'none'}`.",
            f"- First-source recommended answers: status `{report.get('first_source_recommended_answer_packet', {}).get('disk', {}).get('recommendation_status') or 'none'}`, answered `{report.get('first_source_recommended_answer_packet', {}).get('filled_answer_count', 0)}` / `{report.get('first_source_recommended_answer_packet', {}).get('generated', {}).get('answer_key_count', 0)}`, source answers `{report.get('first_source_recommended_answer_packet', {}).get('source_answer_count', 0)}`, required `{report.get('first_source_recommended_answer_packet', {}).get('source_required_answer_count', 0)}`, research sources `{report.get('first_source_recommended_answer_packet', {}).get('research_source_count', 0)}`, safety `{report.get('first_source_recommended_answer_packet', {}).get('safety_matches')}`, disk shape matches `{report.get('first_source_recommended_answer_packet', {}).get('disk_matches_shape')}`, path `{Path(report.get('first_source_recommended_answer_packet', {}).get('path', '')).name or 'none'}`.",
            f"- First-source recommended validation: status `{report.get('first_source_recommended_answer_validation', {}).get('disk', {}).get('validation_status') or 'none'}`, answered `{report.get('first_source_recommended_answer_validation', {}).get('disk', {}).get('answered_key_count', 0)}` / `{report.get('first_source_recommended_answer_validation', {}).get('generated', {}).get('expected_answer_key_count', 0)}`, source-intake answered `{report.get('first_source_recommended_answer_validation', {}).get('disk', {}).get('source_intake_answered_key_count', 0)}` / `{report.get('first_source_recommended_answer_validation', {}).get('generated', {}).get('source_intake_required_key_count', 0)}`, source ready `{report.get('first_source_recommended_answer_validation', {}).get('disk', {}).get('ready_for_source_answer_import')}`, owner-review ready `{report.get('first_source_recommended_answer_validation', {}).get('disk', {}).get('ready_for_owner_approval_review')}`, profile ready `{report.get('first_source_recommended_answer_validation', {}).get('disk', {}).get('ready_for_profile_creation')}`, safety `{report.get('first_source_recommended_answer_validation', {}).get('safety_matches')}`, disk shape matches `{report.get('first_source_recommended_answer_validation', {}).get('disk_matches_shape')}`, path `{Path(report.get('first_source_recommended_answer_validation', {}).get('path', '')).name or 'none'}`.",
            f"- AI copilot path answer packet: answer keys `{report.get('ai_copilot_path_answer_packet', {}).get('generated', {}).get('answer_key_count', 0)}`, blocking gates `{len(report.get('ai_copilot_path_answer_packet', {}).get('generated', {}).get('blocking_gates') or [])}`, filled answers `{report.get('ai_copilot_path_answer_packet', {}).get('filled_answer_count', 0)}`, disk shape matches `{report.get('ai_copilot_path_answer_packet', {}).get('disk_matches_shape')}`, path `{Path(report.get('ai_copilot_path_answer_packet', {}).get('path', '')).name or 'none'}`.",
            f"- AI copilot path answer validation: status `{report.get('ai_copilot_path_answer_validation', {}).get('disk', {}).get('validation_status') or 'none'}`, answered `{report.get('ai_copilot_path_answer_validation', {}).get('disk', {}).get('answered_key_count', 0)}` / `{report.get('ai_copilot_path_answer_validation', {}).get('generated', {}).get('expected_answer_key_count', 0)}`, enterprise answered `{report.get('ai_copilot_path_answer_validation', {}).get('disk', {}).get('enterprise_bridge_answered_key_count', 0)}` / `{report.get('ai_copilot_path_answer_validation', {}).get('generated', {}).get('enterprise_bridge_required_key_count', 0)}`, community answered `{report.get('ai_copilot_path_answer_validation', {}).get('disk', {}).get('community_rag_answered_key_count', 0)}` / `{report.get('ai_copilot_path_answer_validation', {}).get('generated', {}).get('community_rag_required_key_count', 0)}`, fallback models `{report.get('ai_copilot_path_answer_validation', {}).get('disk', {}).get('fallback_model_count', 0)}` / `2`, evidence present `{report.get('ai_copilot_path_answer_validation', {}).get('disk', {}).get('evidence_present')}`, owner/provider ready `{report.get('ai_copilot_path_answer_validation', {}).get('disk', {}).get('ready_for_owner_provider_review')}`, enterprise ready `{report.get('ai_copilot_path_answer_validation', {}).get('disk', {}).get('ready_for_enterprise_bridge_review')}`, community ready `{report.get('ai_copilot_path_answer_validation', {}).get('disk', {}).get('ready_for_community_rag_fallback_review')}`, activation ready `{report.get('ai_copilot_path_answer_validation', {}).get('disk', {}).get('ready_for_ai_provider_activation_review')}`, production ready `{report.get('ai_copilot_path_answer_validation', {}).get('disk', {}).get('ready_for_production_use')}`, disk shape matches `{report.get('ai_copilot_path_answer_validation', {}).get('disk_matches_shape')}`, path `{Path(report.get('ai_copilot_path_answer_validation', {}).get('path', '')).name or 'none'}`.",
            f"- AI copilot path recommended answers: status `{report.get('ai_copilot_path_recommended_answer_packet', {}).get('disk', {}).get('recommendation_status') or 'none'}`, answered `{report.get('ai_copilot_path_recommended_answer_packet', {}).get('filled_answer_count', 0)}` / `{report.get('ai_copilot_path_recommended_answer_packet', {}).get('generated', {}).get('answer_key_count', 0)}`, research sources `{report.get('ai_copilot_path_recommended_answer_packet', {}).get('research_source_count', 0)}`, evidence `{report.get('ai_copilot_path_recommended_answer_packet', {}).get('evidence_present')}`, safety `{report.get('ai_copilot_path_recommended_answer_packet', {}).get('safety_matches')}`, disk shape matches `{report.get('ai_copilot_path_recommended_answer_packet', {}).get('disk_matches_shape')}`, path `{Path(report.get('ai_copilot_path_recommended_answer_packet', {}).get('path', '')).name or 'none'}`.",
            f"- AI copilot path recommended validation: status `{report.get('ai_copilot_path_recommended_answer_validation', {}).get('disk', {}).get('validation_status') or 'none'}`, answered `{report.get('ai_copilot_path_recommended_answer_validation', {}).get('disk', {}).get('answered_key_count', 0)}` / `{report.get('ai_copilot_path_recommended_answer_validation', {}).get('generated', {}).get('expected_answer_key_count', 0)}`, community answered `{report.get('ai_copilot_path_recommended_answer_validation', {}).get('disk', {}).get('community_rag_answered_key_count', 0)}` / `{report.get('ai_copilot_path_recommended_answer_validation', {}).get('generated', {}).get('community_rag_required_key_count', 0)}`, fallback models `{report.get('ai_copilot_path_recommended_answer_validation', {}).get('disk', {}).get('fallback_model_count', 0)}` / `2`, community ready `{report.get('ai_copilot_path_recommended_answer_validation', {}).get('disk', {}).get('ready_for_community_rag_fallback_review')}`, activation allowed `{report.get('ai_copilot_path_recommended_answer_validation', {}).get('disk', {}).get('approval_status_allows_activation')}`, activation ready `{report.get('ai_copilot_path_recommended_answer_validation', {}).get('disk', {}).get('ready_for_ai_provider_activation_review')}`, production ready `{report.get('ai_copilot_path_recommended_answer_validation', {}).get('disk', {}).get('ready_for_production_use')}`, safety `{report.get('ai_copilot_path_recommended_answer_validation', {}).get('safety_matches')}`, disk shape matches `{report.get('ai_copilot_path_recommended_answer_validation', {}).get('disk_matches_shape')}`, path `{Path(report.get('ai_copilot_path_recommended_answer_validation', {}).get('path', '')).name or 'none'}`.",
            f"- RAG source-policy answer packet: answer keys `{report.get('rag_source_policy_answer_packet', {}).get('generated', {}).get('answer_key_count', 0)}`, blocking gates `{len(report.get('rag_source_policy_answer_packet', {}).get('generated', {}).get('blocking_gates') or [])}`, filled answers `{report.get('rag_source_policy_answer_packet', {}).get('filled_answer_count', 0)}`, disk shape matches `{report.get('rag_source_policy_answer_packet', {}).get('disk_matches_shape')}`, path `{Path(report.get('rag_source_policy_answer_packet', {}).get('path', '')).name or 'none'}`.",
            f"- RAG source-policy answer validation: status `{report.get('rag_source_policy_answer_validation', {}).get('disk', {}).get('validation_status') or 'none'}`, answered `{report.get('rag_source_policy_answer_validation', {}).get('disk', {}).get('answered_key_count', 0)}` / `{report.get('rag_source_policy_answer_validation', {}).get('generated', {}).get('expected_answer_key_count', 0)}`, source approval answered `{report.get('rag_source_policy_answer_validation', {}).get('disk', {}).get('source_approval_answered_key_count', 0)}` / `{report.get('rag_source_policy_answer_validation', {}).get('generated', {}).get('source_approval_required_key_count', 0)}`, RAG policy answered `{report.get('rag_source_policy_answer_validation', {}).get('disk', {}).get('rag_policy_answered_key_count', 0)}` / `{report.get('rag_source_policy_answer_validation', {}).get('generated', {}).get('rag_policy_required_key_count', 0)}`, named sources `{report.get('rag_source_policy_answer_validation', {}).get('disk', {}).get('named_source_approval_count', 0)}` / `4`, policy statuses `{report.get('rag_source_policy_answer_validation', {}).get('disk', {}).get('policy_status_count', 0)}` / `4`, evidence present `{report.get('rag_source_policy_answer_validation', {}).get('disk', {}).get('evidence_present')}`, owner/legal ready `{report.get('rag_source_policy_answer_validation', {}).get('disk', {}).get('ready_for_owner_legal_review')}`, activation ready `{report.get('rag_source_policy_answer_validation', {}).get('disk', {}).get('ready_for_rag_activation_review')}`, production ready `{report.get('rag_source_policy_answer_validation', {}).get('disk', {}).get('ready_for_production_use')}`, disk shape matches `{report.get('rag_source_policy_answer_validation', {}).get('disk_matches_shape')}`, path `{Path(report.get('rag_source_policy_answer_validation', {}).get('path', '')).name or 'none'}`.",
            f"- RAG source-policy recommended answers: status `{report.get('rag_source_policy_recommended_answer_packet', {}).get('disk', {}).get('recommendation_status') or 'none'}`, answered `{report.get('rag_source_policy_recommended_answer_packet', {}).get('filled_answer_count', 0)}` / `{report.get('rag_source_policy_recommended_answer_packet', {}).get('generated', {}).get('answer_key_count', 0)}`, research sources `{report.get('rag_source_policy_recommended_answer_packet', {}).get('research_source_count', 0)}`, evidence `{report.get('rag_source_policy_recommended_answer_packet', {}).get('evidence_present')}`, safety `{report.get('rag_source_policy_recommended_answer_packet', {}).get('safety_matches')}`, disk shape matches `{report.get('rag_source_policy_recommended_answer_packet', {}).get('disk_matches_shape')}`, path `{Path(report.get('rag_source_policy_recommended_answer_packet', {}).get('path', '')).name or 'none'}`.",
            f"- RAG source-policy recommended validation: status `{report.get('rag_source_policy_recommended_answer_validation', {}).get('disk', {}).get('validation_status') or 'none'}`, answered `{report.get('rag_source_policy_recommended_answer_validation', {}).get('disk', {}).get('answered_key_count', 0)}` / `{report.get('rag_source_policy_recommended_answer_validation', {}).get('generated', {}).get('expected_answer_key_count', 0)}`, source approval answered `{report.get('rag_source_policy_recommended_answer_validation', {}).get('disk', {}).get('source_approval_answered_key_count', 0)}` / `{report.get('rag_source_policy_recommended_answer_validation', {}).get('generated', {}).get('source_approval_required_key_count', 0)}`, RAG policy answered `{report.get('rag_source_policy_recommended_answer_validation', {}).get('disk', {}).get('rag_policy_answered_key_count', 0)}` / `{report.get('rag_source_policy_recommended_answer_validation', {}).get('generated', {}).get('rag_policy_required_key_count', 0)}`, named sources `{report.get('rag_source_policy_recommended_answer_validation', {}).get('disk', {}).get('named_source_approval_count', 0)}` / `4`, allowed sources `{report.get('rag_source_policy_recommended_answer_validation', {}).get('disk', {}).get('named_source_use_allowed_count', 0)}` / `4`, activation ready `{report.get('rag_source_policy_recommended_answer_validation', {}).get('disk', {}).get('ready_for_rag_activation_review')}`, production ready `{report.get('rag_source_policy_recommended_answer_validation', {}).get('disk', {}).get('ready_for_production_use')}`, safety `{report.get('rag_source_policy_recommended_answer_validation', {}).get('safety_matches')}`, disk shape matches `{report.get('rag_source_policy_recommended_answer_validation', {}).get('disk_matches_shape')}`, path `{Path(report.get('rag_source_policy_recommended_answer_validation', {}).get('path', '')).name or 'none'}`.",
            f"- Chart approval answer packet: answer keys `{report.get('chart_approval_answer_packet', {}).get('generated', {}).get('answer_key_count', 0)}`, blocking gates `{len(report.get('chart_approval_answer_packet', {}).get('generated', {}).get('blocking_gates') or [])}`, filled answers `{report.get('chart_approval_answer_packet', {}).get('filled_answer_count', 0)}`, disk shape matches `{report.get('chart_approval_answer_packet', {}).get('disk_matches_shape')}`, path `{Path(report.get('chart_approval_answer_packet', {}).get('path', '')).name or 'none'}`.",
            f"- Chart approval answer validation: status `{report.get('chart_approval_answer_validation', {}).get('disk', {}).get('validation_status') or 'none'}`, answered `{report.get('chart_approval_answer_validation', {}).get('disk', {}).get('answered_key_count', 0)}` / `{report.get('chart_approval_answer_validation', {}).get('generated', {}).get('expected_answer_key_count', 0)}`, chart review answered `{report.get('chart_approval_answer_validation', {}).get('disk', {}).get('chart_review_answered_key_count', 0)}` / `{report.get('chart_approval_answer_validation', {}).get('generated', {}).get('chart_review_required_key_count', 0)}`, source-reference answered `{report.get('chart_approval_answer_validation', {}).get('disk', {}).get('source_reference_answered_key_count', 0)}` / `{report.get('chart_approval_answer_validation', {}).get('generated', {}).get('source_reference_required_key_count', 0)}`, evidence present `{report.get('chart_approval_answer_validation', {}).get('disk', {}).get('evidence_present')}`, accountant ready `{report.get('chart_approval_answer_validation', {}).get('disk', {}).get('ready_for_accountant_review')}`, production ready `{report.get('chart_approval_answer_validation', {}).get('disk', {}).get('ready_for_production_use')}`, disk shape matches `{report.get('chart_approval_answer_validation', {}).get('disk_matches_shape')}`, path `{Path(report.get('chart_approval_answer_validation', {}).get('path', '')).name or 'none'}`.",
            f"- Chart approval recommended answers: status `{report.get('chart_approval_recommended_answer_packet', {}).get('disk', {}).get('recommendation_status') or 'none'}`, answered `{report.get('chart_approval_recommended_answer_packet', {}).get('filled_answer_count', 0)}` / `{report.get('chart_approval_recommended_answer_packet', {}).get('generated', {}).get('answer_key_count', 0)}`, research sources `{report.get('chart_approval_recommended_answer_packet', {}).get('research_source_count', 0)}`, safety `{report.get('chart_approval_recommended_answer_packet', {}).get('safety_matches')}`, disk shape matches `{report.get('chart_approval_recommended_answer_packet', {}).get('disk_matches_shape')}`, path `{Path(report.get('chart_approval_recommended_answer_packet', {}).get('path', '')).name or 'none'}`.",
            f"- Chart approval recommended validation: status `{report.get('chart_approval_recommended_answer_validation', {}).get('disk', {}).get('validation_status') or 'none'}`, answered `{report.get('chart_approval_recommended_answer_validation', {}).get('disk', {}).get('answered_key_count', 0)}` / `{report.get('chart_approval_recommended_answer_validation', {}).get('generated', {}).get('expected_answer_key_count', 0)}`, accountant ready `{report.get('chart_approval_recommended_answer_validation', {}).get('disk', {}).get('ready_for_accountant_review')}`, source review `{report.get('chart_approval_recommended_answer_validation', {}).get('disk', {}).get('ready_for_chart_source_review')}`, source apply `{report.get('chart_approval_recommended_answer_validation', {}).get('disk', {}).get('ready_for_chart_source_apply_review')}`, production ready `{report.get('chart_approval_recommended_answer_validation', {}).get('disk', {}).get('ready_for_production_use')}`, safety `{report.get('chart_approval_recommended_answer_validation', {}).get('safety_matches')}`, disk shape matches `{report.get('chart_approval_recommended_answer_validation', {}).get('disk_matches_shape')}`, path `{Path(report.get('chart_approval_recommended_answer_validation', {}).get('path', '')).name or 'none'}`.",
            f"- Tax/e-invoice answer packet: answer keys `{report.get('tax_einvoice_answer_packet', {}).get('generated', {}).get('answer_key_count', 0)}`, blocking gates `{len(report.get('tax_einvoice_answer_packet', {}).get('generated', {}).get('blocking_gates') or [])}`, filled answers `{report.get('tax_einvoice_answer_packet', {}).get('filled_answer_count', 0)}`, disk shape matches `{report.get('tax_einvoice_answer_packet', {}).get('disk_matches_shape')}`, path `{Path(report.get('tax_einvoice_answer_packet', {}).get('path', '')).name or 'none'}`.",
            f"- Tax/e-invoice answer validation: status `{report.get('tax_einvoice_answer_validation', {}).get('disk', {}).get('validation_status') or 'none'}`, answered `{report.get('tax_einvoice_answer_validation', {}).get('disk', {}).get('answered_key_count', 0)}` / `{report.get('tax_einvoice_answer_validation', {}).get('generated', {}).get('expected_answer_key_count', 0)}`, tax mapping answered `{report.get('tax_einvoice_answer_validation', {}).get('disk', {}).get('tax_mapping_answered_key_count', 0)}` / `{report.get('tax_einvoice_answer_validation', {}).get('generated', {}).get('tax_mapping_required_key_count', 0)}`, SRC answered `{report.get('tax_einvoice_answer_validation', {}).get('disk', {}).get('src_review_answered_key_count', 0)}` / `{report.get('tax_einvoice_answer_validation', {}).get('generated', {}).get('src_review_required_key_count', 0)}`, evidence present `{report.get('tax_einvoice_answer_validation', {}).get('disk', {}).get('evidence_present')}`, CPA/SRC ready `{report.get('tax_einvoice_answer_validation', {}).get('disk', {}).get('ready_for_cpa_src_review')}`, production ready `{report.get('tax_einvoice_answer_validation', {}).get('disk', {}).get('ready_for_production_use')}`, disk shape matches `{report.get('tax_einvoice_answer_validation', {}).get('disk_matches_shape')}`, path `{Path(report.get('tax_einvoice_answer_validation', {}).get('path', '')).name or 'none'}`.",
            f"- Tax/e-invoice recommended answers: status `{report.get('tax_einvoice_recommended_answer_packet', {}).get('disk', {}).get('recommendation_status') or 'none'}`, answered `{report.get('tax_einvoice_recommended_answer_packet', {}).get('filled_answer_count', 0)}` / `{report.get('tax_einvoice_recommended_answer_packet', {}).get('generated', {}).get('answer_key_count', 0)}`, research sources `{report.get('tax_einvoice_recommended_answer_packet', {}).get('research_source_count', 0)}`, safety `{report.get('tax_einvoice_recommended_answer_packet', {}).get('safety_matches')}`, disk shape matches `{report.get('tax_einvoice_recommended_answer_packet', {}).get('disk_matches_shape')}`, path `{Path(report.get('tax_einvoice_recommended_answer_packet', {}).get('path', '')).name or 'none'}`.",
            f"- Tax/e-invoice recommended validation: status `{report.get('tax_einvoice_recommended_answer_validation', {}).get('disk', {}).get('validation_status') or 'none'}`, answered `{report.get('tax_einvoice_recommended_answer_validation', {}).get('disk', {}).get('answered_key_count', 0)}` / `{report.get('tax_einvoice_recommended_answer_validation', {}).get('generated', {}).get('expected_answer_key_count', 0)}`, CPA/SRC ready `{report.get('tax_einvoice_recommended_answer_validation', {}).get('disk', {}).get('ready_for_cpa_src_review')}`, tax approval `{report.get('tax_einvoice_recommended_answer_validation', {}).get('disk', {}).get('ready_for_tax_mapping_approval_review')}`, SRC review `{report.get('tax_einvoice_recommended_answer_validation', {}).get('disk', {}).get('ready_for_src_einvoice_review')}`, production ready `{report.get('tax_einvoice_recommended_answer_validation', {}).get('disk', {}).get('ready_for_production_use')}`, safety `{report.get('tax_einvoice_recommended_answer_validation', {}).get('safety_matches')}`, disk shape matches `{report.get('tax_einvoice_recommended_answer_validation', {}).get('disk_matches_shape')}`, path `{Path(report.get('tax_einvoice_recommended_answer_validation', {}).get('path', '')).name or 'none'}`.",
            f"- Tax/e-invoice review package: review `{report.get('tax_einvoice_review_package', {}).get('disk', {}).get('review_status') or 'none'}`, production `{report.get('tax_einvoice_review_package', {}).get('disk', {}).get('production_status') or 'none'}`, mappings `{report.get('tax_einvoice_review_package', {}).get('disk_summary', {}).get('mapping_count', 0)}`, VAT/profit/employee `{report.get('tax_einvoice_review_package', {}).get('disk_summary', {}).get('vat_mapping_count', 0)}` / `{report.get('tax_einvoice_review_package', {}).get('disk_summary', {}).get('profit_tax_mapping_count', 0)}` / `{report.get('tax_einvoice_review_package', {}).get('disk_summary', {}).get('employee_income_tax_mapping_count', 0)}`, metadata-only `{report.get('tax_einvoice_review_package', {}).get('disk_summary', {}).get('metadata_only_mapping_count', 0)}`, needs review `{report.get('tax_einvoice_review_package', {}).get('disk_summary', {}).get('needs_cpa_review_count', 0)}`, tax-return audit-only `{report.get('tax_einvoice_review_package', {}).get('disk_summary', {}).get('tax_return_audit_only_ready')}`, e-invoice local-only `{report.get('tax_einvoice_review_package', {}).get('disk_summary', {}).get('einvoice_local_only_ready')}`, answers `{report.get('tax_einvoice_review_package', {}).get('disk_summary', {}).get('answered_key_count', 0)}` / `{report.get('tax_einvoice_review_package', {}).get('disk_summary', {}).get('expected_answer_key_count', 0)}`, blockers `{report.get('tax_einvoice_review_package', {}).get('disk_summary', {}).get('production_blocker_count', 0)}`, safety `{report.get('tax_einvoice_review_package', {}).get('safety_matches')}`, disk shape matches `{report.get('tax_einvoice_review_package', {}).get('disk_matches_shape')}`, path `{Path(report.get('tax_einvoice_review_package', {}).get('path', '')).name or 'none'}`.",
            f"- Tax Service endpoint discovery catalog: status `{report.get('taxservice_endpoint_discovery_catalog', {}).get('disk', {}).get('catalog_status') or 'none'}`, integration `{report.get('taxservice_endpoint_discovery_catalog', {}).get('disk', {}).get('integration_status') or 'none'}`, required reachable `{report.get('taxservice_endpoint_discovery_catalog', {}).get('disk_summary', {}).get('required_reachable_endpoint_count', 0)}` / `{report.get('taxservice_endpoint_discovery_catalog', {}).get('disk_summary', {}).get('required_endpoint_count', 0)}`, reachable `{report.get('taxservice_endpoint_discovery_catalog', {}).get('disk_summary', {}).get('reachable_endpoint_count', 0)}` / `{report.get('taxservice_endpoint_discovery_catalog', {}).get('disk_summary', {}).get('endpoint_count', 0)}`, portal `{report.get('taxservice_endpoint_discovery_catalog', {}).get('disk_summary', {}).get('portal_root_reachable')}`, guide `{report.get('taxservice_endpoint_discovery_catalog', {}).get('disk_summary', {}).get('user_guide_pdf_reachable')}`, WSDL `{report.get('taxservice_endpoint_discovery_catalog', {}).get('disk_summary', {}).get('invoice_wsdl_reachable')}`, WSDL parsed `{report.get('taxservice_endpoint_discovery_catalog', {}).get('disk_summary', {}).get('invoice_wsdl_parse_ok')}`, WSDL operations `{report.get('taxservice_endpoint_discovery_catalog', {}).get('disk_summary', {}).get('invoice_wsdl_operation_count', 0)}`, DNS errors `{report.get('taxservice_endpoint_discovery_catalog', {}).get('disk_summary', {}).get('dns_error_count', 0)}`, HTTP errors `{report.get('taxservice_endpoint_discovery_catalog', {}).get('disk_summary', {}).get('http_error_count', 0)}`, stored bodies `{report.get('taxservice_endpoint_discovery_catalog', {}).get('disk_summary', {}).get('stored_response_body_count', 0)}`, SOAP requests `{report.get('taxservice_endpoint_discovery_catalog', {}).get('disk_summary', {}).get('soap_request_count', 0)}`, submissions `{report.get('taxservice_endpoint_discovery_catalog', {}).get('disk_summary', {}).get('submission_attempt_count', 0)}`, safety `{report.get('taxservice_endpoint_discovery_catalog', {}).get('safety_matches')}`, disk shape matches `{report.get('taxservice_endpoint_discovery_catalog', {}).get('disk_matches_shape')}`, path `{Path(report.get('taxservice_endpoint_discovery_catalog', {}).get('path', '')).name or 'none'}`.",
            f"- HayHashvapah MCP connector catalog: catalog `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk', {}).get('catalog_status') or 'none'}`, integration `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk', {}).get('integration_status') or 'none'}`, references `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_summary', {}).get('public_reference_count', 0)}`, fiscal source repo `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_summary', {}).get('fiscal_engine_repo_discovered')}`, MCP server repo `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_summary', {}).get('mcp_server_repo_discovered')}`, source fields `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_summary', {}).get('fiscal_source_fields_present')}`, payload source lineage `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_summary', {}).get('payload_source_lineage_present')}`, endpoint contracts `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_summary', {}).get('api_endpoint_contract_count', 0)}`, dry-run endpoint refs `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_summary', {}).get('api_endpoint_dry_run_reference_count', 0)}`, blocked endpoint refs `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_summary', {}).get('api_endpoint_blocked_count', 0)}`, endpoint no-call/read-only `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_summary', {}).get('api_endpoint_contract_no_call_guard_present')}` / `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_summary', {}).get('api_endpoint_contract_readonly_access_present')}`, disabled tools `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_summary', {}).get('disabled_tool_count', 0)}` / `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_summary', {}).get('tool_count', 0)}`, blocked methods `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_summary', {}).get('blocked_method_count', 0)}`, safety fields `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_summary', {}).get('safety_field_count', 0)}`, connector models `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_summary', {}).get('connector_model_present')}`, answer preview model/wizard `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_summary', {}).get('answer_preview_model_present')}` / `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_summary', {}).get('answer_preview_wizard_present')}`, answer preview safety fields `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_summary', {}).get('answer_preview_safety_field_count', 0)}`, answer preview no-body guard `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_summary', {}).get('answer_preview_no_body_guard_present')}`, payload contract `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_summary', {}).get('payload_contract_present')}`, focused tests `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_summary', {}).get('focused_tests_present')}`, answer preview tests `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_summary', {}).get('answer_preview_tests_present')}`, network hits `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_summary', {}).get('network_pattern_hit_count', 0)}`, answers `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_summary', {}).get('answered_key_count', 0)}` / `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_summary', {}).get('expected_answer_key_count', 0)}`, blockers `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_summary', {}).get('production_blocker_count', 0)}`, safety `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('safety_matches')}`, disk shape matches `{report.get('hayhashvapah_mcp_connector_catalog', {}).get('disk_matches_shape')}`, path `{Path(report.get('hayhashvapah_mcp_connector_catalog', {}).get('path', '')).name or 'none'}`.",
            f"- HayHashvapah MCP answer packet: answer keys `{report.get('hayhashvapah_mcp_answer_packet', {}).get('generated', {}).get('answer_key_count', 0)}`, blocking gates `{len(report.get('hayhashvapah_mcp_answer_packet', {}).get('generated', {}).get('blocking_gates') or [])}`, filled answers `{report.get('hayhashvapah_mcp_answer_packet', {}).get('filled_answer_count', 0)}`, disk shape matches `{report.get('hayhashvapah_mcp_answer_packet', {}).get('disk_matches_shape')}`, path `{Path(report.get('hayhashvapah_mcp_answer_packet', {}).get('path', '')).name or 'none'}`.",
            f"- HayHashvapah MCP answer validation: status `{report.get('hayhashvapah_mcp_answer_validation', {}).get('disk', {}).get('validation_status') or 'none'}`, answered `{report.get('hayhashvapah_mcp_answer_validation', {}).get('disk', {}).get('answered_key_count', 0)}` / `{report.get('hayhashvapah_mcp_answer_validation', {}).get('generated', {}).get('expected_answer_key_count', 0)}`, MCP contract answered `{report.get('hayhashvapah_mcp_answer_validation', {}).get('disk', {}).get('mcp_contract_answered_key_count', 0)}` / `{report.get('hayhashvapah_mcp_answer_validation', {}).get('generated', {}).get('mcp_contract_required_key_count', 0)}`, Tax Service answered `{report.get('hayhashvapah_mcp_answer_validation', {}).get('disk', {}).get('taxservice_answered_key_count', 0)}` / `{report.get('hayhashvapah_mcp_answer_validation', {}).get('generated', {}).get('taxservice_required_key_count', 0)}`, security answered `{report.get('hayhashvapah_mcp_answer_validation', {}).get('disk', {}).get('security_policy_answered_key_count', 0)}` / `{report.get('hayhashvapah_mcp_answer_validation', {}).get('generated', {}).get('security_policy_required_key_count', 0)}`, evidence present `{report.get('hayhashvapah_mcp_answer_validation', {}).get('disk', {}).get('evidence_present')}`, contract ready `{report.get('hayhashvapah_mcp_answer_validation', {}).get('disk', {}).get('ready_for_connector_contract_review')}`, dry-run ready `{report.get('hayhashvapah_mcp_answer_validation', {}).get('disk', {}).get('ready_for_dry_run_connector_review')}`, sandbox ready `{report.get('hayhashvapah_mcp_answer_validation', {}).get('disk', {}).get('ready_for_taxservice_sandbox_review')}`, live ready `{report.get('hayhashvapah_mcp_answer_validation', {}).get('disk', {}).get('ready_for_live_submission_review')}`, production ready `{report.get('hayhashvapah_mcp_answer_validation', {}).get('disk', {}).get('ready_for_production_use')}`, disk shape matches `{report.get('hayhashvapah_mcp_answer_validation', {}).get('disk_matches_shape')}`, path `{Path(report.get('hayhashvapah_mcp_answer_validation', {}).get('path', '')).name or 'none'}`.",
            f"- HayHashvapah MCP recommended answers: status `{report.get('hayhashvapah_mcp_recommended_answer_packet', {}).get('disk', {}).get('recommendation_status') or 'none'}`, answered `{report.get('hayhashvapah_mcp_recommended_answer_packet', {}).get('filled_answer_count', 0)}` / `{report.get('hayhashvapah_mcp_recommended_answer_packet', {}).get('generated', {}).get('answer_key_count', 0)}`, research sources `{report.get('hayhashvapah_mcp_recommended_answer_packet', {}).get('research_source_count', 0)}`, evidence `{report.get('hayhashvapah_mcp_recommended_answer_packet', {}).get('evidence_present')}`, safety `{report.get('hayhashvapah_mcp_recommended_answer_packet', {}).get('safety_matches')}`, disk shape matches `{report.get('hayhashvapah_mcp_recommended_answer_packet', {}).get('disk_matches_shape')}`, path `{Path(report.get('hayhashvapah_mcp_recommended_answer_packet', {}).get('path', '')).name or 'none'}`.",
            f"- HayHashvapah MCP recommended validation: status `{report.get('hayhashvapah_mcp_recommended_answer_validation', {}).get('disk', {}).get('validation_status') or 'none'}`, answered `{report.get('hayhashvapah_mcp_recommended_answer_validation', {}).get('disk', {}).get('answered_key_count', 0)}` / `{report.get('hayhashvapah_mcp_recommended_answer_validation', {}).get('generated', {}).get('expected_answer_key_count', 0)}`, contract ready `{report.get('hayhashvapah_mcp_recommended_answer_validation', {}).get('disk', {}).get('ready_for_connector_contract_review')}`, dry-run ready `{report.get('hayhashvapah_mcp_recommended_answer_validation', {}).get('disk', {}).get('ready_for_dry_run_connector_review')}`, sandbox ready `{report.get('hayhashvapah_mcp_recommended_answer_validation', {}).get('disk', {}).get('ready_for_taxservice_sandbox_review')}`, live ready `{report.get('hayhashvapah_mcp_recommended_answer_validation', {}).get('disk', {}).get('ready_for_live_submission_review')}`, production ready `{report.get('hayhashvapah_mcp_recommended_answer_validation', {}).get('disk', {}).get('ready_for_production_use')}`, safety `{report.get('hayhashvapah_mcp_recommended_answer_validation', {}).get('safety_matches')}`, disk shape matches `{report.get('hayhashvapah_mcp_recommended_answer_validation', {}).get('disk_matches_shape')}`, path `{Path(report.get('hayhashvapah_mcp_recommended_answer_validation', {}).get('path', '')).name or 'none'}`.",
            f"- Answer-body storage policy answer packet: answer keys `{report.get('answer_body_storage_policy_answer_packet', {}).get('generated', {}).get('answer_key_count', 0)}`, blocking gates `{len(report.get('answer_body_storage_policy_answer_packet', {}).get('generated', {}).get('blocking_gates') or [])}`, filled answers `{report.get('answer_body_storage_policy_answer_packet', {}).get('filled_answer_count', 0)}`, disk shape matches `{report.get('answer_body_storage_policy_answer_packet', {}).get('disk_matches_shape')}`, path `{Path(report.get('answer_body_storage_policy_answer_packet', {}).get('path', '')).name or 'none'}`.",
            f"- Answer-body storage policy answer validation: status `{report.get('answer_body_storage_policy_answer_validation', {}).get('disk', {}).get('validation_status') or 'none'}`, answered `{report.get('answer_body_storage_policy_answer_validation', {}).get('disk', {}).get('answered_key_count', 0)}` / `{report.get('answer_body_storage_policy_answer_validation', {}).get('generated', {}).get('expected_answer_key_count', 0)}`, storage policy answered `{report.get('answer_body_storage_policy_answer_validation', {}).get('disk', {}).get('storage_policy_answered_key_count', 0)}` / `{report.get('answer_body_storage_policy_answer_validation', {}).get('generated', {}).get('storage_policy_required_key_count', 0)}`, private storage answered `{report.get('answer_body_storage_policy_answer_validation', {}).get('disk', {}).get('private_storage_answered_key_count', 0)}` / `{report.get('answer_body_storage_policy_answer_validation', {}).get('generated', {}).get('private_storage_required_key_count', 0)}`, evidence present `{report.get('answer_body_storage_policy_answer_validation', {}).get('disk', {}).get('evidence_present')}`, storage ready `{report.get('answer_body_storage_policy_answer_validation', {}).get('disk', {}).get('ready_for_storage_policy_review')}`, private storage ready `{report.get('answer_body_storage_policy_answer_validation', {}).get('disk', {}).get('ready_for_private_storage_review')}`, operator evidence ready `{report.get('answer_body_storage_policy_answer_validation', {}).get('disk', {}).get('ready_for_operator_evidence_review')}`, production ready `{report.get('answer_body_storage_policy_answer_validation', {}).get('disk', {}).get('ready_for_production_use')}`, disk shape matches `{report.get('answer_body_storage_policy_answer_validation', {}).get('disk_matches_shape')}`, path `{Path(report.get('answer_body_storage_policy_answer_validation', {}).get('path', '')).name or 'none'}`.",
            f"- Focused owner answer packet coverage: covered decisions `{report.get('focused_owner_answer_packet_coverage', {}).get('disk', {}).get('covered_decision_count', 0)}` / `{report.get('focused_owner_answer_packet_coverage', {}).get('generated', {}).get('expected_focused_packet_count', 0)}`, matched keys `{report.get('focused_owner_answer_packet_coverage', {}).get('disk', {}).get('matched_answer_key_count', 0)}` / `{report.get('focused_owner_answer_packet_coverage', {}).get('generated', {}).get('owner_answer_key_count', 0)}`, missing decisions `{report.get('focused_owner_answer_packet_coverage', {}).get('disk', {}).get('missing_decision_count', 0)}`, missing keys `{report.get('focused_owner_answer_packet_coverage', {}).get('disk', {}).get('missing_packet_key_count_total', 0)}`, extra keys `{report.get('focused_owner_answer_packet_coverage', {}).get('disk', {}).get('extra_packet_key_count_total', 0)}`, coverage complete `{report.get('focused_owner_answer_packet_coverage', {}).get('disk', {}).get('coverage_complete')}`, operator bundle ready `{report.get('focused_owner_answer_packet_coverage', {}).get('disk', {}).get('ready_for_operator_bundle_preview')}`, production ready `{report.get('focused_owner_answer_packet_coverage', {}).get('disk', {}).get('ready_for_production_use')}`, disk shape matches `{report.get('focused_owner_answer_packet_coverage', {}).get('disk_matches_shape')}`, path `{Path(report.get('focused_owner_answer_packet_coverage', {}).get('path', '')).name or 'none'}`.",
            f"- First-source bundle bridge: status `{report.get('first_source_bundle_bridge', {}).get('disk', {}).get('validation_status') or 'none'}`, matched keys `{report.get('first_source_bundle_bridge', {}).get('disk', {}).get('matched_answer_key_count', 0)}` / `{report.get('first_source_bundle_bridge', {}).get('generated', {}).get('focused_answer_key_count', 0)}`, missing from bundle `{report.get('first_source_bundle_bridge', {}).get('disk', {}).get('missing_from_bundle_key_count', 0)}`, extra bundle keys `{report.get('first_source_bundle_bridge', {}).get('disk', {}).get('extra_bundle_key_count', 0)}`, can populate bundle item `{report.get('first_source_bundle_bridge', {}).get('disk', {}).get('focused_item_can_populate_bundle_item')}`, bundle item ready `{report.get('first_source_bundle_bridge', {}).get('disk', {}).get('ready_for_bundle_item_preview')}`, full bundle ready `{report.get('first_source_bundle_bridge', {}).get('disk', {}).get('ready_for_full_operator_bundle_preview')}`, disk shape matches `{report.get('first_source_bundle_bridge', {}).get('disk_matches_shape')}`, path `{Path(report.get('first_source_bundle_bridge', {}).get('path', '')).name or 'none'}`.",
            f"- First-source intake projection: status `{report.get('first_source_intake_projection', {}).get('disk', {}).get('validation_status') or 'none'}`, schema `{report.get('first_source_intake_projection', {}).get('disk', {}).get('source_answer_schema_version') or 'none'}`, source-intake answered `{report.get('first_source_intake_projection', {}).get('disk', {}).get('source_intake_answered_key_count', 0)}` / `{report.get('first_source_intake_projection', {}).get('generated', {}).get('source_intake_required_key_count', 0)}`, target fields `{report.get('first_source_intake_projection', {}).get('disk', {}).get('target_field_count', 0)}`, candidate templates `{report.get('first_source_intake_projection', {}).get('disk', {}).get('candidate_template_count', 0)}`, candidate shape ready `{report.get('first_source_intake_projection', {}).get('disk', {}).get('candidate_shape_ready')}`, required projection ready `{report.get('first_source_intake_projection', {}).get('disk', {}).get('required_projection_ready')}`, selected payload ready `{report.get('first_source_intake_projection', {}).get('disk', {}).get('selected_payload_ready')}`, source-intake creation ready `{report.get('first_source_intake_projection', {}).get('disk', {}).get('ready_for_source_intake_creation')}`, disk shape matches `{report.get('first_source_intake_projection', {}).get('disk_matches_shape')}`, path `{Path(report.get('first_source_intake_projection', {}).get('path', '')).name or 'none'}`.",
            f"- First-source recommended projection: status `{report.get('first_source_recommended_intake_projection', {}).get('disk', {}).get('validation_status') or 'none'}`, schema `{report.get('first_source_recommended_intake_projection', {}).get('disk', {}).get('source_answer_schema_version') or 'none'}`, source-intake answered `{report.get('first_source_recommended_intake_projection', {}).get('disk', {}).get('source_intake_answered_key_count', 0)}` / `{report.get('first_source_recommended_intake_projection', {}).get('generated', {}).get('source_intake_required_key_count', 0)}`, target fields `{report.get('first_source_recommended_intake_projection', {}).get('disk', {}).get('target_field_count', 0)}`, candidate templates `{report.get('first_source_recommended_intake_projection', {}).get('disk', {}).get('candidate_template_count', 0)}`, required projection ready `{report.get('first_source_recommended_intake_projection', {}).get('disk', {}).get('required_projection_ready')}`, selected payload ready `{report.get('first_source_recommended_intake_projection', {}).get('disk', {}).get('selected_payload_ready')}`, source-intake creation ready `{report.get('first_source_recommended_intake_projection', {}).get('disk', {}).get('ready_for_source_intake_creation')}`, safety `{report.get('first_source_recommended_intake_projection', {}).get('safety_matches')}`, disk shape matches `{report.get('first_source_recommended_intake_projection', {}).get('disk_matches_shape')}`, path `{Path(report.get('first_source_recommended_intake_projection', {}).get('path', '')).name or 'none'}`.",
            f"- External first-source import review package: review `{report.get('external_first_source_import_review_package', {}).get('disk', {}).get('review_status') or 'none'}`, production `{report.get('external_first_source_import_review_package', {}).get('disk', {}).get('production_status') or 'none'}`, source families `{report.get('external_first_source_import_review_package', {}).get('disk_summary', {}).get('ready_family_count', 0)}` / `{report.get('external_first_source_import_review_package', {}).get('disk_summary', {}).get('source_family_count', 0)}`, TB/GL `{report.get('external_first_source_import_review_package', {}).get('disk_summary', {}).get('trial_balance_ready_family_count', 0)}` / `{report.get('external_first_source_import_review_package', {}).get('disk_summary', {}).get('general_ledger_ready_family_count', 0)}`, no-posting `{report.get('external_first_source_import_review_package', {}).get('disk_summary', {}).get('no_posting_family_count', 0)}` / `{report.get('external_first_source_import_review_package', {}).get('disk_summary', {}).get('source_family_count', 0)}`, first-source answers `{report.get('external_first_source_import_review_package', {}).get('disk_summary', {}).get('answered_key_count', 0)}` / `{report.get('external_first_source_import_review_package', {}).get('disk_summary', {}).get('expected_answer_key_count', 0)}`, source-intake answers `{report.get('external_first_source_import_review_package', {}).get('disk_summary', {}).get('source_intake_answered_key_count', 0)}` / `{report.get('external_first_source_import_review_package', {}).get('disk_summary', {}).get('source_intake_required_key_count', 0)}`, projection `{report.get('external_first_source_import_review_package', {}).get('disk_summary', {}).get('required_projection_ready')}`, selected ready `{report.get('external_first_source_import_review_package', {}).get('disk_summary', {}).get('selected_payload_ready')}`, blockers `{report.get('external_first_source_import_review_package', {}).get('disk_summary', {}).get('production_blocker_count', 0)}`, safety `{report.get('external_first_source_import_review_package', {}).get('safety_matches')}`, disk shape matches `{report.get('external_first_source_import_review_package', {}).get('disk_matches_shape')}`, path `{Path(report.get('external_first_source_import_review_package', {}).get('path', '')).name or 'none'}`.",
            f"- Armosphera TB/GL file discovery: status `{report.get('armosphera_tb_gl_file_discovery', {}).get('disk', {}).get('discovery_status') or 'none'}`, candidates `{report.get('armosphera_tb_gl_file_discovery', {}).get('disk_summary', {}).get('candidate_file_count', 0)}`, readable `{report.get('armosphera_tb_gl_file_discovery', {}).get('disk_summary', {}).get('readable_metadata_file_count', 0)}`, probable TB/GL `{report.get('armosphera_tb_gl_file_discovery', {}).get('disk_summary', {}).get('probable_trial_balance_export_count', 0)}` / `{report.get('armosphera_tb_gl_file_discovery', {}).get('disk_summary', {}).get('probable_general_ledger_export_count', 0)}`, canonical ready `{report.get('armosphera_tb_gl_file_discovery', {}).get('disk_summary', {}).get('canonical_tb_gl_ready')}`, safety `{report.get('armosphera_tb_gl_file_discovery', {}).get('safety_matches')}`, disk shape matches `{report.get('armosphera_tb_gl_file_discovery', {}).get('disk_matches_shape')}`, path `{Path(report.get('armosphera_tb_gl_file_discovery', {}).get('path', '')).name or 'none'}`.",
            f"- Armosphera TB/GL header review: status `{report.get('armosphera_tb_gl_header_review', {}).get('disk', {}).get('header_review_status') or 'none'}`, selected `{report.get('armosphera_tb_gl_header_review', {}).get('disk_summary', {}).get('selected_file_count', 0)}`, reviewed `{report.get('armosphera_tb_gl_header_review', {}).get('disk_summary', {}).get('reviewed_file_count', 0)}`, legacy conversions `{report.get('armosphera_tb_gl_header_review', {}).get('disk_summary', {}).get('legacy_conversion_success_count', 0)}` / `{report.get('armosphera_tb_gl_header_review', {}).get('disk_summary', {}).get('legacy_conversion_attempted_count', 0)}`, TB/GL wizard-ready `{report.get('armosphera_tb_gl_header_review', {}).get('disk_summary', {}).get('trial_balance_wizard_parse_ready_count', 0)}` / `{report.get('armosphera_tb_gl_header_review', {}).get('disk_summary', {}).get('general_ledger_wizard_parse_ready_count', 0)}`, TB/GL full `{report.get('armosphera_tb_gl_header_review', {}).get('disk_summary', {}).get('trial_balance_full_statement_ready_count', 0)}` / `{report.get('armosphera_tb_gl_header_review', {}).get('disk_summary', {}).get('general_ledger_full_statement_ready_count', 0)}`, can import `{report.get('armosphera_tb_gl_header_review', {}).get('disk_summary', {}).get('can_import_now')}`, clears freshness `{report.get('armosphera_tb_gl_header_review', {}).get('disk_summary', {}).get('can_clear_freshness_gate')}`, safety `{report.get('armosphera_tb_gl_header_review', {}).get('safety_matches')}`, disk shape matches `{report.get('armosphera_tb_gl_header_review', {}).get('disk_matches_shape')}`, path `{Path(report.get('armosphera_tb_gl_header_review', {}).get('path', '')).name or 'none'}`.",
            f"- Armosphera TB/GL import decision: decision `{report.get('armosphera_tb_gl_import_decision_packet', {}).get('disk', {}).get('decision_status') or 'none'}`, owner `{report.get('armosphera_tb_gl_import_decision_packet', {}).get('disk', {}).get('selected_dataset_owner') or 'none'}`, source family `{report.get('armosphera_tb_gl_import_decision_packet', {}).get('disk', {}).get('selected_source_family') or 'none'}`, mode `{report.get('armosphera_tb_gl_import_decision_packet', {}).get('disk', {}).get('selected_import_mode') or 'none'}`, local candidates `{report.get('armosphera_tb_gl_import_decision_packet', {}).get('disk_summary', {}).get('local_candidate_file_count', 0)}`, candidate decisions `{report.get('armosphera_tb_gl_import_decision_packet', {}).get('disk_summary', {}).get('candidate_decision_count', 0)}`, can import `{report.get('armosphera_tb_gl_import_decision_packet', {}).get('disk_summary', {}).get('can_import_now')}`, clears freshness `{report.get('armosphera_tb_gl_import_decision_packet', {}).get('disk_summary', {}).get('can_clear_freshness_gate')}`, safety `{report.get('armosphera_tb_gl_import_decision_packet', {}).get('safety_matches')}`, disk shape matches `{report.get('armosphera_tb_gl_import_decision_packet', {}).get('disk_matches_shape')}`, path `{Path(report.get('armosphera_tb_gl_import_decision_packet', {}).get('path', '')).name or 'none'}`.",
            f"- Armosphera canonical export request: request `{report.get('armosphera_canonical_export_request', {}).get('disk', {}).get('request_status') or 'none'}`, production `{report.get('armosphera_canonical_export_request', {}).get('disk', {}).get('production_status') or 'none'}`, TB/GL headers `{report.get('armosphera_canonical_export_request', {}).get('trial_balance', {}).get('header_count', 0)}` / `{report.get('armosphera_canonical_export_request', {}).get('general_ledger', {}).get('header_count', 0)}`, CSV files match `{report.get('armosphera_canonical_export_request', {}).get('csv_files_match')}`, can import `{report.get('armosphera_canonical_export_request', {}).get('evidence', {}).get('can_import_now')}`, clears freshness `{report.get('armosphera_canonical_export_request', {}).get('evidence', {}).get('can_clear_freshness_gate')}`, safety `{report.get('armosphera_canonical_export_request', {}).get('safety_matches')}`, disk shape matches `{report.get('armosphera_canonical_export_request', {}).get('disk_matches_shape')}`, path `{Path(report.get('armosphera_canonical_export_request', {}).get('path', '')).name or 'none'}`.",
            f"- Armosphera private export preflight: status `{report.get('armosphera_private_export_preflight', {}).get('disk', {}).get('preflight_status') or 'none'}`, canonical ready `{report.get('armosphera_private_export_preflight', {}).get('disk', {}).get('canonical_export_request_ready')}`, supplied `{report.get('armosphera_private_export_preflight', {}).get('summary', {}).get('supplied_file_count', 0)}` / `{report.get('armosphera_private_export_preflight', {}).get('summary', {}).get('required_file_count', 0)}`, headers ready `{report.get('armosphera_private_export_preflight', {}).get('summary', {}).get('header_ready_count', 0)}` / `{report.get('armosphera_private_export_preflight', {}).get('summary', {}).get('required_file_count', 0)}`, samples ready `{report.get('armosphera_private_export_preflight', {}).get('summary', {}).get('sample_ready_count', 0)}` / `{report.get('armosphera_private_export_preflight', {}).get('summary', {}).get('required_file_count', 0)}`, guarded import review `{report.get('armosphera_private_export_preflight', {}).get('summary', {}).get('can_proceed_to_guarded_import_review')}`, can import `{report.get('armosphera_private_export_preflight', {}).get('summary', {}).get('can_import_now')}`, clears freshness `{report.get('armosphera_private_export_preflight', {}).get('summary', {}).get('can_clear_freshness_gate')}`, safety `{report.get('armosphera_private_export_preflight', {}).get('safety_matches')}`, disk shape matches `{report.get('armosphera_private_export_preflight', {}).get('disk_matches_shape')}`, path `{Path(report.get('armosphera_private_export_preflight', {}).get('path', '')).name or 'none'}`.",
            f"- External canonical export requests: active `{report['runtime']['external_canonical_export_request'].get('active_requests', 0)}`, Armosphera ready `{report['runtime']['external_canonical_export_request'].get('armosphera_ready_requests', 0)}`, safe `{report['runtime']['external_canonical_export_request'].get('armosphera_safe_requests', 0)}`, template contracts `{report['runtime']['external_canonical_export_request'].get('armosphera_template_contracts', 0)}`, linked private receipts `{report['runtime']['external_canonical_export_request'].get('linked_private_receipts', 0)}`.",
            f"- External private export receipts: active `{report['runtime']['external_private_export_receipt'].get('active_receipts', 0)}`, Armosphera pending `{report['runtime']['external_private_export_receipt'].get('armosphera_pending_receipts', 0)}`, pending counts `{report['runtime']['external_private_export_receipt'].get('armosphera_pending_counts', 0)}`, safe pending `{report['runtime']['external_private_export_receipt'].get('armosphera_safe_pending_receipts', 0)}`, handoff paths `{report['runtime']['external_private_export_receipt'].get('armosphera_handoff_paths', 0)}`, Odoo pair waiting `{report['runtime']['external_private_export_receipt'].get('armosphera_odoo_pair_preflight_waiting', 0)}`, Odoo pair ready `{report['runtime']['external_private_export_receipt'].get('armosphera_odoo_pair_preflight_ready', 0)}`, ready for review `{report['runtime']['external_private_export_receipt'].get('armosphera_ready_for_review_receipts', 0)}`.",
            f"- External private export handoff queue: rows `{report['runtime']['external_private_export_handoff_line'].get('rows', 0)}`, Armosphera `{report['runtime']['external_private_export_handoff_line'].get('armosphera_rows', 0)}`, waiting export `{report['runtime']['external_private_export_handoff_line'].get('armosphera_waiting_export_rows', 0)}`, pair blocked `{report['runtime']['external_private_export_handoff_line'].get('armosphera_pair_blocked_rows', 0)}`, linked `{report['runtime']['external_private_export_handoff_line'].get('armosphera_linked_rows', 0)}`, unsafe `{report['runtime']['external_private_export_handoff_line'].get('unsafe_rows', 0)}`, receipt actions `{report['runtime']['external_private_export_handoff_line'].get('receipt_next_action_summary') or 'none'}`, pair actions `{report['runtime']['external_private_export_handoff_line'].get('pair_next_action_summary') or 'none'}`.",
            f"- External private export receipt import wizard: models `{report['runtime']['external_private_export_receipt_import_wizard'].get('models', 0)}`, views `{report['runtime']['external_private_export_receipt_import_wizard'].get('views', 0)}`, actions `{report['runtime']['external_private_export_receipt_import_wizard'].get('actions', 0)}`, safe access rules `{report['runtime']['external_private_export_receipt_import_wizard'].get('safe_access_rules', 0)}`.",
            f"- External recommended first-source intake: matching `{report['runtime'].get('external_first_source_recommended_intake', {}).get('matching_intakes', 0)}`, latest `{report['runtime'].get('external_first_source_recommended_intake', {}).get('latest_intake_id', 0)}`, answers collected `{report['runtime'].get('external_first_source_recommended_intake', {}).get('answers_collected', 0)}`, owner review `{report['runtime'].get('external_first_source_recommended_intake', {}).get('needs_owner_review', 0)}`, zero missing `{report['runtime'].get('external_first_source_recommended_intake', {}).get('zero_missing', 0)}`, profile attached `{report['runtime'].get('external_first_source_recommended_intake', {}).get('profile_attached', 0)}`, profile allowed `{report['runtime'].get('external_first_source_recommended_intake', {}).get('profile_creation_allowed', 0)}`, matching profiles `{report['runtime'].get('external_first_source_recommended_intake', {}).get('matching_profiles', 0)}`.",
            f"- External finance: `{report['runtime']['external_finance'].get('source_profiles', 0)}` source profiles, `{report['runtime']['external_finance'].get('column_maps', 0)}` column maps, `{report['runtime']['external_finance'].get('confirmed_batches', 0)}` confirmed batches.",
            f"- External freshness: `{report['runtime']['external_finance'].get('source_record_profiles', 0)}` source-of-record profiles, `{report['runtime']['external_finance'].get('current_source_record_profiles', 0)}` current, `{report['runtime']['external_finance'].get('missing_source_record_profiles', 0)}` missing, `{report['runtime']['external_finance'].get('stale_source_record_profiles', 0)}` stale.",
            f"- External reporting readiness: `{report['runtime']['external_finance'].get('reporting_readiness_rows', 0)}` rows, `{report['runtime']['external_finance'].get('reporting_ready_rows', 0)}` ready, `{report['runtime']['external_finance'].get('reporting_missing_source_rows', 0)}` missing source, `{report['runtime']['external_finance'].get('reporting_stale_source_rows', 0)}` stale source, `{report['runtime']['external_finance'].get('reporting_missing_summary_rows', 0)}` missing summary.",
            f"- External statement consumers: `{report['runtime']['external_finance'].get('balance_sheet_rows', 0)}` balance-sheet rows, `{report['runtime']['external_finance'].get('profit_loss_rows', 0)}` profit-and-loss rows.",
            f"- External balance-sheet presentation: `{report['runtime']['external_finance'].get('balance_sheet_presentation_rows', 0)}` presentation rows.",
            f"- External financial analysis: `{report['runtime']['external_finance'].get('financial_analysis_metric_rows', 0)}` metric rows.",
            f"- External financial ratios: `{report['runtime']['external_finance'].get('financial_ratio_rows', 0)}` ratio rows.",
            f"- External financial trends: `{report['runtime']['external_finance'].get('financial_trend_rows', 0)}` trend rows.",
            f"- External finance dashboard/cron: `{report['runtime']['external_finance'].get('finance_dashboard_rows', 0)}` dashboard rows, `{report['runtime']['external_finance'].get('freshness_cron_rows', 0)}` freshness cron rows.",
            "",
            "## Safety",
            "",
            "- This checker is read-only.",
            "- It does not load charts, create accounts, post journals, crawl sources, index content, call models, stage files, or commit.",
            "- `blocked` means the implementation is intentionally waiting on owner/accountant/legal approval, not that the dev stack is broken.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=Path(__file__).resolve().parents[1], type=Path)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    root = args.root.resolve()
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": str(root),
        "git": collect_git(root),
        "filesystem": collect_filesystem(root),
        "runtime": collect_runtime(root),
    }
    report["evaluation"] = evaluate(report)
    add_odoo_release_channel_gate(report, root)
    add_reference_localization_catalog_gate(report, root)
    add_product_surface_catalog_gate(report, root)
    add_github_product_research_catalog_gate(report, root)
    add_operator_evidence_bundle_template_gate(report, root)
    add_operator_evidence_bundle_validation_gate(report, root)
    add_operator_evidence_bundle_recommended_gate(report, root)
    add_operator_evidence_bundle_recommended_validation_gate(report, root)
    add_first_source_answer_packet_gate(report, root)
    add_first_source_answer_validation_gate(report, root)
    add_first_source_recommended_answer_packet_gate(report, root)
    add_first_source_recommended_answer_validation_gate(report, root)
    add_ai_hf_model_catalog_gate(report, root)
    add_ai_bridge_fallback_catalog_gate(report, root)
    add_ai_copilot_path_review_package_gate(report, root)
    add_ai_copilot_path_answer_packet_gate(report, root)
    add_ai_copilot_path_answer_validation_gate(report, root)
    add_ai_copilot_path_recommended_answer_packet_gate(report, root)
    add_ai_copilot_path_recommended_answer_validation_gate(report, root)
    add_rag_source_policy_answer_packet_gate(report, root)
    add_rag_source_policy_answer_validation_gate(report, root)
    add_rag_source_policy_recommended_answer_packet_gate(report, root)
    add_rag_source_policy_recommended_answer_validation_gate(report, root)
    add_rag_source_approval_review_package_gate(report, root)
    add_rag_source_discovery_catalog_gate(report, root)
    add_chart_replacement_review_package_gate(report, root)
    add_chart_approval_answer_packet_gate(report, root)
    add_chart_approval_answer_validation_gate(report, root)
    add_chart_approval_recommended_answer_packet_gate(report, root)
    add_chart_approval_recommended_answer_validation_gate(report, root)
    add_tax_einvoice_answer_packet_gate(report, root)
    add_tax_einvoice_answer_validation_gate(report, root)
    add_tax_einvoice_recommended_answer_packet_gate(report, root)
    add_tax_einvoice_recommended_answer_validation_gate(report, root)
    add_tax_einvoice_review_package_gate(report, root)
    add_taxservice_endpoint_discovery_catalog_gate(report, root)
    add_hayhashvapah_mcp_connector_catalog_gate(report, root)
    add_hayhashvapah_mcp_answer_packet_gate(report, root)
    add_hayhashvapah_mcp_answer_validation_gate(report, root)
    add_hayhashvapah_mcp_recommended_answer_packet_gate(report, root)
    add_hayhashvapah_mcp_recommended_answer_validation_gate(report, root)
    add_answer_body_storage_policy_answer_packet_gate(report, root)
    add_answer_body_storage_policy_answer_validation_gate(report, root)
    add_owner_decision_packet_gate(report, root)
    add_owner_answer_template_gate(report, root)
    add_focused_owner_answer_packet_coverage_gate(report, root)
    add_first_source_bundle_bridge_gate(report, root)
    add_first_source_intake_projection_gate(report, root)
    add_first_source_recommended_intake_projection_gate(report, root)
    add_external_first_source_import_review_package_gate(report, root)
    add_armosphera_tb_gl_file_discovery_gate(report, root)
    add_armosphera_tb_gl_header_review_gate(report, root)
    add_armosphera_tb_gl_import_decision_packet_gate(report, root)
    add_armosphera_canonical_export_request_gate(report, root)
    add_armosphera_private_export_preflight_gate(report, root)
    add_external_source_adapter_catalog_gate(report, root)
    add_external_source_of_record_catalog_gate(report, root)
    add_external_file_preflight_gate(report, root)

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(render_markdown(report), encoding="utf-8")

    print(render_markdown(report))
    return 1 if report["evaluation"]["overall"] == "failed" else 0


if __name__ == "__main__":
    sys.exit(main())
