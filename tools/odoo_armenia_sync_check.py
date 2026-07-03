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


CUSTOM_MODULES = (
    "l10n_am",
    "l10n_am_ai",
    "l10n_am_external_finance",
    "l10n_am_bank_import",
    "l10n_am_tax",
    "l10n_am_einvoice",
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
    "l10n_am_tax_report_mapping",
    "l10n_am_tax_return",
    "l10n_am_tax_return_line",
    "l10n_am_tax_vat_return_wizard",
    "l10n_am_tax_profit_wizard",
    "l10n_am_tax_employee_wizard",
    "l10n_am_ai_source",
    "l10n_am_ai_source_approval_packet",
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
    "l10n_am_external_source_intake_proof",
    "l10n_am_external_source_question",
    "l10n_am_external_source_answer_template",
    "l10n_am_external_onboarding_package",
    "l10n_am_external_pipeline_proof",
    "l10n_am_external_daily_checklist_proof",
    "l10n_am_external_import_run",
    "l10n_am_external_import_batch",
    "l10n_am_external_import_line",
    "l10n_am_external_trial_balance_report_line",
    "l10n_am_external_general_ledger_report_line",
    "l10n_am_external_general_ledger_document_diagnostic",
    "l10n_am_external_financial_statement_summary_line",
    "l10n_am_external_reporting_readiness_line",
    "l10n_am_external_daily_import_checklist_line",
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
            (select count(*)::int from l10n_am_einvoice_document),
            (select count(*)::int from l10n_am_einvoice_document where state in ('ready_for_upload', 'archived')),
            (select count(*)::int from l10n_am_einvoice_document where not src_submission_blocked),
            (select count(*)::int from l10n_am_einvoice_document where src_submission_attempted),
            (select count(*)::int from l10n_am_einvoice_document where pki_signing_attempted),
            (select count(*)::int from l10n_am_einvoice_document where provider_upload_attempted),
            (select count(*)::int from ir_act_window where res_model = 'l10n_am.einvoice.generate.wizard'),
            (select count(*)::int from ir_ui_view where model = 'l10n_am.einvoice.generate.wizard'),
            (
                select count(*)::int
                from ir_model_access access
                join ir_model model on model.id = access.model_id
                where model.model = 'l10n_am.einvoice.document'
                  and access.perm_create
                  and access.perm_write
                  and not access.perm_unlink
            )
        """,
    )
    external_result = docker_psql(
        root,
        """
        select
            (select count(*)::int from l10n_am_external_source_profile),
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
            (
                select count(*)::int
                from ir_cron cron
                join ir_act_server action on action.id = cron.ir_actions_server_id
                where action.code like '%_cron_check_stale_profiles%'
                  and cron.active
            )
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
                "safety_fields",
                "document_rows",
                "operator_upload_rows",
                "unblocked_document_rows",
                "src_submission_attempted_rows",
                "pki_signing_attempted_rows",
                "provider_upload_attempted_rows",
                "wizard_actions",
                "wizard_views",
                "safe_document_access_rules",
            ],
        ),
        "external_finance": row_or_empty(
            external_result,
            [
                "source_profiles",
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
                "freshness_cron_rows",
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
        "external_answer_import_wizard": row_or_empty(
            external_answer_import_wizard_result,
            [
                "models",
                "views",
                "actions",
                "safe_access_rules",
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
        "errors": {
            "modules": modules_result["stderr"],
            "tables": tables_result["stderr"],
            "ai_sources": ai_sources_result["stderr"],
            "ai_source_approval_packets": ai_source_approval_packets_result["stderr"],
            "ai_backends": ai_backends_result["stderr"],
            "ai_copilot_requests": ai_copilot_result["stderr"],
            "ai_copilot_guardrail_proof": ai_copilot_guardrail_proof_result["stderr"],
            "ai_provider_policies": ai_provider_policy_result["stderr"],
            "ai_rag_pipeline_proof": ai_rag_pipeline_proof_result["stderr"],
            "chart_sources": chart_result["stderr"],
            "chart_load_proof": chart_load_proof_result["stderr"],
            "chart_approval_packets": chart_approval_packet_result["stderr"],
            "tax_report_mappings": tax_report_mappings_result["stderr"],
            "tax_return_module": tax_return_module_result["stderr"],
            "einvoice_module": einvoice_module_result["stderr"],
            "external_finance": external_result["stderr"],
            "external_source_questions": external_questions_result["stderr"],
        "external_answer_templates": external_answer_templates_result["stderr"],
        "external_onboarding_packages": external_onboarding_packages_result["stderr"],
        "external_answer_import_wizard": external_answer_import_wizard_result["stderr"],
        "external_source_intake_approval_wizard": external_source_intake_approval_wizard_result["stderr"],
        "external_source_intake_proof": external_source_intake_proof_result["stderr"],
        "external_pipeline_proof": external_pipeline_proof_result["stderr"],
        "external_daily_checklist_proof": external_daily_checklist_proof_result["stderr"],
            "bank_statement_import": bank_statement_result["stderr"],
            "release_snapshot": release_result["stderr"],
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
    ai_source_approval_packets = runtime["ai_source_approval_packets"]
    ai_source_approval_packets_ok = (
        ai_source_approval_packets.get("query_ok")
        and int(ai_source_approval_packets.get("total", 0)) >= 4
        and int(ai_source_approval_packets.get("distinct_sources", 0)) >= 4
        and int(ai_source_approval_packets.get("blocked", 0)) >= 4
        and int(ai_source_approval_packets.get("source_write_applied", 0)) == 0
        and int(ai_source_approval_packets.get("crawl_attempted", 0)) == 0
        and int(ai_source_approval_packets.get("index_attempted", 0)) == 0
        and int(ai_source_approval_packets.get("model_calls_attempted", 0)) == 0
        and int(ai_source_approval_packets.get("credentials_stored", 0)) == 0
        and int(ai_source_approval_packets.get("accounting_record_mutation_allowed", 0)) == 0
        and int(ai_source_approval_packets.get("journal_posting_allowed", 0)) == 0
        and int(ai_source_approval_packets.get("filing_submission_allowed", 0)) == 0
    )
    add(
        "ai_rag_source_approval_packet_gate",
        "pass" if ai_source_approval_packets_ok else "blocked",
        (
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
    ai_copilot_guardrail_ok = (
        ai_copilot_guardrail_proof.get("query_ok")
        and int(ai_copilot_guardrail_proof.get("total", 0)) > 0
        and int(ai_copilot_guardrail_proof.get("passed", 0)) > 0
        and ai_copilot_guardrail_proof.get("latest_state") == "passed"
        and ai_copilot_guardrail_proof.get("latest_detected_language") == "hy"
        and ai_copilot_guardrail_proof.get("latest_request_state") == "blocked"
        and int(ai_copilot_guardrail_proof.get("latest_temporary_requests_created", 0)) >= 1
        and int(ai_copilot_guardrail_proof.get("latest_named_source_count", 0)) >= 4
        and int(ai_copilot_guardrail_proof.get("latest_ready_source_count", 0)) == 0
        and int(ai_copilot_guardrail_proof.get("latest_backend_count", 0)) >= 10
        and int(ai_copilot_guardrail_proof.get("latest_ready_embedding_backend_count", 0)) == 0
        and int(ai_copilot_guardrail_proof.get("latest_ready_generation_backend_count", 0)) == 0
        and ai_copilot_guardrail_proof.get("latest_official_source_order_confirmed") == "true"
        and ai_copilot_guardrail_proof.get("latest_blocked_refusal_confirmed") == "true"
        and ai_copilot_guardrail_proof.get("latest_cleanup_confirmed") == "true"
        and ai_copilot_guardrail_deltas_clean
        and ai_copilot_guardrail_safety_clean
    )
    add(
        "ai_copilot_guardrail_proof_gate",
        "pass" if ai_copilot_guardrail_ok else "blocked",
        (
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

    hard_failures = [check for check in checks if check["status"] == "fail"]
    blockers = [check for check in checks if check["status"] == "blocked"]
    if hard_failures:
        overall = "failed"
    elif blockers:
        overall = "development_ready_blocked_by_owner_gates"
    else:
        overall = "ready"
    return {"overall": overall, "checks": checks}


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
            f"- Tax report mappings: `{report['runtime']['tax_report_mappings'].get('total', 0)}` total, `{report['runtime']['tax_report_mappings'].get('vat', 0)}` VAT, `{report['runtime']['tax_report_mappings'].get('profit_tax', 0)}` profit tax, `{report['runtime']['tax_report_mappings'].get('employee_income_tax', 0)}` employee withholding, `{report['runtime']['tax_report_mappings'].get('needs_cpa_review', 0)}` needs CPA review, `{report['runtime']['tax_report_mappings'].get('approved', 0)}` approved, native account reports implemented `{report['runtime']['tax_report_mappings'].get('account_report_implemented', 0)}`.",
            f"- Tax return audit-only module: return models `{report['runtime']['tax_return_module'].get('return_models', 0)}`, line models `{report['runtime']['tax_return_module'].get('return_line_models', 0)}`, safety fields `{report['runtime']['tax_return_module'].get('safety_fields', 0)}`, filed state options `{report['runtime']['tax_return_module'].get('filed_state_options', 0)}`, report actions `{report['runtime']['tax_return_module'].get('report_actions', 0)}`, report templates `{report['runtime']['tax_return_module'].get('report_templates', 0)}`, wizard actions `{report['runtime']['tax_return_module'].get('wizard_actions', 0)}`, wizard views `{report['runtime']['tax_return_module'].get('wizard_views', 0)}`, unblocked rows `{report['runtime']['tax_return_module'].get('unblocked_return_rows', 0)}`, filing attempted rows `{report['runtime']['tax_return_module'].get('filing_attempted_rows', 0)}`.",
            f"- E-invoice local generator: document models `{report['runtime']['einvoice_module'].get('document_models', 0)}`, UBL generator models `{report['runtime']['einvoice_module'].get('ubl_generator_models', 0)}`, safety fields `{report['runtime']['einvoice_module'].get('safety_fields', 0)}`, documents `{report['runtime']['einvoice_module'].get('document_rows', 0)}`, operator-upload rows `{report['runtime']['einvoice_module'].get('operator_upload_rows', 0)}`, unblocked rows `{report['runtime']['einvoice_module'].get('unblocked_document_rows', 0)}`, SRC attempts `{report['runtime']['einvoice_module'].get('src_submission_attempted_rows', 0)}`, PKI attempts `{report['runtime']['einvoice_module'].get('pki_signing_attempted_rows', 0)}`, provider-upload attempts `{report['runtime']['einvoice_module'].get('provider_upload_attempted_rows', 0)}`, wizard actions `{report['runtime']['einvoice_module'].get('wizard_actions', 0)}`, safe access rules `{report['runtime']['einvoice_module'].get('safe_document_access_rules', 0)}`.",
            f"- AI sources: `{report['runtime']['ai_sources'].get('total', 0)}` total, `{report['runtime']['ai_sources'].get('ready', 0)}` ready, crawl allowed `{report['runtime']['ai_sources'].get('crawl_allowed', 0)}`, index allowed `{report['runtime']['ai_sources'].get('index_allowed', 0)}`.",
            f"- AI RAG source approval packets: `{report['runtime']['ai_source_approval_packets'].get('total', 0)}` total, `{report['runtime']['ai_source_approval_packets'].get('distinct_sources', 0)}` sources, blocked `{report['runtime']['ai_source_approval_packets'].get('blocked', 0)}`, ready for source update `{report['runtime']['ai_source_approval_packets'].get('ready_for_source_update', 0)}`, applied `{report['runtime']['ai_source_approval_packets'].get('applied_to_source', 0)}`, source writes applied `{report['runtime']['ai_source_approval_packets'].get('source_write_applied', 0)}`, crawl attempted `{report['runtime']['ai_source_approval_packets'].get('crawl_attempted', 0)}`, index attempted `{report['runtime']['ai_source_approval_packets'].get('index_attempted', 0)}`, model calls attempted `{report['runtime']['ai_source_approval_packets'].get('model_calls_attempted', 0)}`.",
            f"- AI backends: `{report['runtime']['ai_backends'].get('total', 0)}` total, `{report['runtime']['ai_backends'].get('ready', 0)}` ready, model calls allowed `{report['runtime']['ai_backends'].get('model_calls_allowed', 0)}`.",
            f"- AI copilot requests: `{report['runtime']['ai_copilot_requests'].get('total', 0)}` total, latest `{report['runtime']['ai_copilot_requests'].get('latest_state') or 'none'}`, ready sources `{report['runtime']['ai_copilot_requests'].get('latest_ready_source_count', 0)}`, embedding `{report['runtime']['ai_copilot_requests'].get('latest_ready_embedding_backend_count', 0)}`, generation `{report['runtime']['ai_copilot_requests'].get('latest_ready_generation_backend_count', 0)}`, model call attempted `{report['runtime']['ai_copilot_requests'].get('latest_model_calls_attempted')}`, crawl attempted `{report['runtime']['ai_copilot_requests'].get('latest_crawl_attempted')}`, index attempted `{report['runtime']['ai_copilot_requests'].get('latest_index_attempted')}`, accounting mutation attempted `{report['runtime']['ai_copilot_requests'].get('latest_accounting_record_mutation_attempted')}`, journal posting attempted `{report['runtime']['ai_copilot_requests'].get('latest_journal_posting_attempted')}`, filing attempted `{report['runtime']['ai_copilot_requests'].get('latest_filing_submission_attempted')}`.",
            f"- AI copilot guardrail proof: `{report['runtime']['ai_copilot_guardrail_proof'].get('total', 0)}` proof records, latest `{report['runtime']['ai_copilot_guardrail_proof'].get('latest_state') or 'none'}`, id `{report['runtime']['ai_copilot_guardrail_proof'].get('latest_id', 0)}`, language `{report['runtime']['ai_copilot_guardrail_proof'].get('latest_detected_language') or 'none'}`, request state `{report['runtime']['ai_copilot_guardrail_proof'].get('latest_request_state') or 'none'}`, named sources `{report['runtime']['ai_copilot_guardrail_proof'].get('latest_named_source_count', 0)}`, backends `{report['runtime']['ai_copilot_guardrail_proof'].get('latest_backend_count', 0)}`, official source order `{report['runtime']['ai_copilot_guardrail_proof'].get('latest_official_source_order_confirmed')}`, blocked refusal `{report['runtime']['ai_copilot_guardrail_proof'].get('latest_blocked_refusal_confirmed')}`, cleanup `{report['runtime']['ai_copilot_guardrail_proof'].get('latest_cleanup_confirmed')}`, model call attempted `{report['runtime']['ai_copilot_guardrail_proof'].get('latest_model_calls_attempted')}`, journal posting `{report['runtime']['ai_copilot_guardrail_proof'].get('latest_journal_posting_attempted')}`.",
            f"- AI provider policies: `{report['runtime']['ai_provider_policies'].get('total', 0)}` total, latest `{report['runtime']['ai_provider_policies'].get('latest_state') or 'none'}`, source policy `{report['runtime']['ai_provider_policies'].get('latest_source_policy_status') or 'none'}`, backend policy `{report['runtime']['ai_provider_policies'].get('latest_backend_policy_status') or 'none'}`, ready sources `{report['runtime']['ai_provider_policies'].get('latest_ready_source_count', 0)}`, embedding `{report['runtime']['ai_provider_policies'].get('latest_ready_embedding_backend_count', 0)}`, generation `{report['runtime']['ai_provider_policies'].get('latest_ready_generation_backend_count', 0)}`, enterprise `{report['runtime']['ai_provider_policies'].get('latest_ready_enterprise_backend_count', 0)}`, crawl attempted `{report['runtime']['ai_provider_policies'].get('latest_crawl_attempted')}`, index attempted `{report['runtime']['ai_provider_policies'].get('latest_index_attempted')}`, model call attempted `{report['runtime']['ai_provider_policies'].get('latest_model_calls_attempted')}`, credentials stored `{report['runtime']['ai_provider_policies'].get('latest_credentials_stored')}`, accounting mutation allowed `{report['runtime']['ai_provider_policies'].get('latest_accounting_record_mutation_allowed')}`, journal posting allowed `{report['runtime']['ai_provider_policies'].get('latest_journal_posting_allowed')}`, filing allowed `{report['runtime']['ai_provider_policies'].get('latest_filing_submission_allowed')}`.",
            f"- AI RAG sample proof: `{report['runtime']['ai_rag_pipeline_proof'].get('total', 0)}` proof records, latest `{report['runtime']['ai_rag_pipeline_proof'].get('latest_state') or 'none'}`, id `{report['runtime']['ai_rag_pipeline_proof'].get('latest_id', 0)}`, embedding `{report['runtime']['ai_rag_pipeline_proof'].get('latest_embedding_model_id') or 'none'}`, generation `{report['runtime']['ai_rag_pipeline_proof'].get('latest_generation_model_id') or 'none'}`, temp sources `{report['runtime']['ai_rag_pipeline_proof'].get('latest_temporary_sources_created', 0)}`, temp backends `{report['runtime']['ai_rag_pipeline_proof'].get('latest_temporary_backends_created', 0)}`, temp snippets `{report['runtime']['ai_rag_pipeline_proof'].get('latest_temporary_snippets_created', 0)}`, retrieved `{report['runtime']['ai_rag_pipeline_proof'].get('latest_retrieved_snippet_count', 0)}`, request ready `{report['runtime']['ai_rag_pipeline_proof'].get('latest_request_ready')}`, official first `{report['runtime']['ai_rag_pipeline_proof'].get('latest_official_source_first')}`, cleanup `{report['runtime']['ai_rag_pipeline_proof'].get('latest_cleanup_confirmed')}`, model call attempted `{report['runtime']['ai_rag_pipeline_proof'].get('latest_embedding_model_call_attempted')}/{report['runtime']['ai_rag_pipeline_proof'].get('latest_generation_model_call_attempted')}`, journal posting `{report['runtime']['ai_rag_pipeline_proof'].get('latest_journal_posting_attempted')}`.",
            f"- External source intake: `{report['runtime']['external_finance'].get('source_intakes', 0)}` intake packets, `{report['runtime']['external_finance'].get('ready_source_intakes', 0)}` ready for profile, `{report['runtime']['external_finance'].get('profile_created_source_intakes', 0)}` profile created, `{report['runtime']['external_finance'].get('missing_answer_source_intakes', 0)}` missing answers.",
            f"- External source questions: `{report['runtime']['external_source_questions'].get('total', 0)}` total, `{report['runtime']['external_source_questions'].get('required', 0)}` required, `{report['runtime']['external_source_questions'].get('blocking', 0)}` blocking, family-specific coverage `{report['runtime']['external_source_questions'].get('family_specific_families', 0)}` families.",
            f"- External answer templates: `{report['runtime']['external_answer_templates'].get('total', 0)}` total, `{report['runtime']['external_answer_templates'].get('active', 0)}` active, source-family coverage `{report['runtime']['external_answer_templates'].get('source_families', 0)}`, minimum questions `{report['runtime']['external_answer_templates'].get('min_questions', 0)}`, minimum required `{report['runtime']['external_answer_templates'].get('min_required', 0)}`.",
            f"- External onboarding packages: `{report['runtime']['external_onboarding_packages'].get('total', 0)}` total, `{report['runtime']['external_onboarding_packages'].get('active', 0)}` active, ready `{report['runtime']['external_onboarding_packages'].get('ready_for_operator', 0)}`, source-family coverage `{report['runtime']['external_onboarding_packages'].get('source_families', 0)}`, minimum questions `{report['runtime']['external_onboarding_packages'].get('min_questions', 0)}`, minimum required `{report['runtime']['external_onboarding_packages'].get('min_required', 0)}`, TB headers `{report['runtime']['external_onboarding_packages'].get('min_trial_balance_headers', 0)}`, GL headers `{report['runtime']['external_onboarding_packages'].get('min_general_ledger_headers', 0)}`, starter CSV packages `{report['runtime']['external_onboarding_packages'].get('packages_with_starter_csv', 0)}`, unsafe packages `{report['runtime']['external_onboarding_packages'].get('unsafe_packages', 0)}`.",
            f"- External daily import checklist: `{report['runtime']['external_finance'].get('daily_checklist_rows', 0)}` rows, collect-first-answers `{report['runtime']['external_finance'].get('daily_checklist_collect_answers', 0)}`, answer needed `{report['runtime']['external_finance'].get('daily_checklist_answer_needed', 0)}`, import needed `{report['runtime']['external_finance'].get('daily_checklist_import_needed', 0)}`, safe to import `{report['runtime']['external_finance'].get('daily_checklist_safe_to_import', 0)}`, owner review `{report['runtime']['external_finance'].get('daily_checklist_owner_review', 0)}`, package-backed `{report['runtime']['external_finance'].get('daily_checklist_packaged', 0)}`, unsafe `{report['runtime']['external_finance'].get('daily_checklist_unsafe', 0)}`.",
            f"- External answer import wizard: models `{report['runtime']['external_answer_import_wizard'].get('models', 0)}`, views `{report['runtime']['external_answer_import_wizard'].get('views', 0)}`, actions `{report['runtime']['external_answer_import_wizard'].get('actions', 0)}`, safe access rules `{report['runtime']['external_answer_import_wizard'].get('safe_access_rules', 0)}`.",
            f"- External source intake approval wizard: models `{report['runtime']['external_source_intake_approval_wizard'].get('models', 0)}`, views `{report['runtime']['external_source_intake_approval_wizard'].get('views', 0)}`, actions `{report['runtime']['external_source_intake_approval_wizard'].get('actions', 0)}`, safe access rules `{report['runtime']['external_source_intake_approval_wizard'].get('safe_access_rules', 0)}`.",
            f"- External source intake proof: `{report['runtime']['external_source_intake_proof'].get('total', 0)}` proof records, latest `{report['runtime']['external_source_intake_proof'].get('latest_state') or 'none'}`, cleanup `{report['runtime']['external_source_intake_proof'].get('latest_cleanup_confirmed')}`, journal posting attempted `{report['runtime']['external_source_intake_proof'].get('latest_journal_posting_attempted')}`, templates `{report['runtime']['external_source_intake_proof'].get('latest_answer_templates_used', 0)}`, temp intakes `{report['runtime']['external_source_intake_proof'].get('latest_temporary_intakes_created', 0)}`, owner-approved `{report['runtime']['external_source_intake_proof'].get('latest_owner_approved_intakes', 0)}`, profile-created `{report['runtime']['external_source_intake_proof'].get('latest_profile_created_intakes', 0)}`, temp profiles `{report['runtime']['external_source_intake_proof'].get('latest_temporary_profiles_created', 0)}`, column maps `{report['runtime']['external_source_intake_proof'].get('latest_column_maps_created', 0)}`.",
            f"- External daily checklist proof: `{report['runtime']['external_daily_checklist_proof'].get('total', 0)}` proof records, latest `{report['runtime']['external_daily_checklist_proof'].get('latest_state') or 'none'}`, cleanup `{report['runtime']['external_daily_checklist_proof'].get('latest_cleanup_confirmed')}`, journal posting attempted `{report['runtime']['external_daily_checklist_proof'].get('latest_journal_posting_attempted')}`, temp profiles `{report['runtime']['external_daily_checklist_proof'].get('latest_temporary_profiles_created', 0)}`, temp intakes `{report['runtime']['external_daily_checklist_proof'].get('latest_temporary_intakes_created', 0)}`, checklist rows `{report['runtime']['external_daily_checklist_proof'].get('latest_checklist_rows', 0)}`, complete-answer rows `{report['runtime']['external_daily_checklist_proof'].get('latest_complete_source_answers_rows', 0)}`, owner-review rows `{report['runtime']['external_daily_checklist_proof'].get('latest_owner_review_rows', 0)}`, import-first rows `{report['runtime']['external_daily_checklist_proof'].get('latest_import_first_dataset_rows', 0)}`, safe-to-import rows `{report['runtime']['external_daily_checklist_proof'].get('latest_safe_to_import_rows', 0)}`.",
            f"- External sample pipeline proof: `{report['runtime']['external_pipeline_proof'].get('total', 0)}` proof records, latest `{report['runtime']['external_pipeline_proof'].get('latest_state') or 'none'}`, cleanup `{report['runtime']['external_pipeline_proof'].get('latest_cleanup_confirmed')}`, journal posting attempted `{report['runtime']['external_pipeline_proof'].get('latest_journal_posting_attempted')}`, TB report rows `{report['runtime']['external_pipeline_proof'].get('latest_trial_balance_report_rows', 0)}`, GL report rows `{report['runtime']['external_pipeline_proof'].get('latest_general_ledger_report_rows', 0)}`, statement summary rows `{report['runtime']['external_pipeline_proof'].get('latest_statement_summary_rows', 0)}`, reporting-ready rows `{report['runtime']['external_pipeline_proof'].get('latest_reporting_ready_rows', 0)}`, Balance Sheet rows `{report['runtime']['external_pipeline_proof'].get('latest_balance_sheet_rows', 0)}`, Profit and Loss rows `{report['runtime']['external_pipeline_proof'].get('latest_profit_loss_rows', 0)}`, analysis rows `{report['runtime']['external_pipeline_proof'].get('latest_financial_analysis_metric_rows', 0)}`, ratio rows `{report['runtime']['external_pipeline_proof'].get('latest_financial_ratio_rows', 0)}`, trend rows `{report['runtime']['external_pipeline_proof'].get('latest_financial_trend_rows', 0)}`.",
            f"- External statement package proof values: external-source-only `{report['runtime']['external_pipeline_proof'].get('latest_external_source_only_confirmed')}`, statements `{report['runtime']['external_pipeline_proof'].get('latest_statement_consumer_confirmed')}`, presentation `{report['runtime']['external_pipeline_proof'].get('latest_balance_sheet_presentation_confirmed')}`, analysis `{report['runtime']['external_pipeline_proof'].get('latest_analysis_consumer_confirmed')}`, ratios `{report['runtime']['external_pipeline_proof'].get('latest_ratio_consumer_confirmed')}`, trends `{report['runtime']['external_pipeline_proof'].get('latest_trend_consumer_confirmed')}`, dashboard `{report['runtime']['external_pipeline_proof'].get('latest_dashboard_consumer_confirmed')}`, assets `{report['runtime']['external_pipeline_proof'].get('latest_total_assets_amount', 0)}`, current result `{report['runtime']['external_pipeline_proof'].get('latest_current_period_result_amount', 0)}`, balance gap `{report['runtime']['external_pipeline_proof'].get('latest_balance_gap_after_current_result_amount', 0)}`, current ratio `{report['runtime']['external_pipeline_proof'].get('latest_current_ratio_value', 0)}`, dashboard ready rows `{report['runtime']['external_pipeline_proof'].get('latest_finance_dashboard_ready_rows', 0)}`.",
            f"- Bank statement import: `{report['runtime']['bank_statement_import'].get('profiles', 0)}` profiles, `{report['runtime']['bank_statement_import'].get('active_profiles', 0)}` active, CAMT.052 `{report['runtime']['bank_statement_import'].get('camt_profiles', 0)}`, MT940 `{report['runtime']['bank_statement_import'].get('mt940_profiles', 0)}`, CSV `{report['runtime']['bank_statement_import'].get('csv_profiles', 0)}`, runs `{report['runtime']['bank_statement_import'].get('runs', 0)}`, lines `{report['runtime']['bank_statement_import'].get('lines', 0)}`, matches `{report['runtime']['bank_statement_import'].get('matches', 0)}`.",
            f"- Release manifest snapshot: `{report['runtime']['release_snapshot'].get('total', 0)}` snapshots, latest `{report['runtime']['release_snapshot'].get('latest_state') or 'none'}`, version `{report['runtime']['release_snapshot'].get('latest_version') or 'none'}`, modules `{report['runtime']['release_snapshot'].get('latest_module_count', 0)}`, lines `{report['runtime']['release_snapshot'].get('line_rows', 0)}`, aligned `{report['runtime']['release_snapshot'].get('latest_version_aligned_count', 0)}`, mismatches `{report['runtime']['release_snapshot'].get('latest_version_mismatch_count', 0)}`, missing filesystem `{report['runtime']['release_snapshot'].get('latest_missing_filesystem_count', 0)}`, tests `{report['runtime']['release_snapshot'].get('latest_test_count_total', 0)}`, files `{report['runtime']['release_snapshot'].get('latest_source_file_count', 0)}`, LOC `{report['runtime']['release_snapshot'].get('latest_total_python_loc', 0)}`, accounting deltas `{report['runtime']['release_snapshot'].get('latest_account_move_count_delta', 0)}/{report['runtime']['release_snapshot'].get('latest_account_account_count_delta', 0)}/{report['runtime']['release_snapshot'].get('latest_account_tax_count_delta', 0)}`.",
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
