#!/usr/bin/env python3
"""Build a read-only source-of-record substitution catalog.

This catalog proves the optional External Finance lane can be used as an
accounting source-of-record substitute for reporting and analysis without
posting into Odoo Accounting. It checks the filesystem contract for:

* generic, Armenian accounting software, 1C, and UAE source families
* daily primary external TB/GL starter profiles
* owner-intake and daily-checklist gates before import
* read-only trial-balance/general-ledger report views
* downstream statement, readiness, analysis, ratio, trend, and dashboard views
* proof/test coverage for no journal posting and no accounting mutations

It does not connect to Odoo, read source rows, create records, import files, or
post journals.
"""

from __future__ import annotations

import argparse
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

from odoo_external_source_adapter_catalog import (
    SOURCE_FAMILIES,
    build_report as build_adapter_report,
    load_records,
)


SCHEMA_VERSION = "odoo_armenia_external_source_of_record_catalog.v1"
MODEL_PY = "custom-addons/l10n_am_external_finance/models/external_finance.py"
VIEWS_XML = "custom-addons/l10n_am_external_finance/views/external_finance_views.xml"
SOURCE_INTAKE_QUESTIONS_XML = "custom-addons/l10n_am_external_finance/data/source_intake_questions.xml"
SOURCE_PROFILES_XML = "custom-addons/l10n_am_external_finance/data/source_profiles.xml"
SOURCE_ANSWER_TEMPLATES_XML = "custom-addons/l10n_am_external_finance/data/source_answer_templates.xml"
SOURCE_ONBOARDING_PACKAGES_XML = "custom-addons/l10n_am_external_finance/data/source_onboarding_packages.xml"

REQUIRED_SOURCE_PROFILE_DEFAULTS = {
    "import_mode": "both",
    "source_of_record_role": "primary_external",
    "expected_import_frequency": "daily",
    "freshness_tolerance_days": "1",
    "allow_odoo_journal_posting": False,
}
REQUIRED_QUESTION_KEYS = (
    "software_name",
    "delivery_method",
    "file_format",
    "sample_export_file",
    "header_row_status",
    "account_code_sample",
    "currency_source",
    "chart_alignment_status",
    "trial_balance_headers",
    "general_ledger_headers",
    "freshness_tolerance_days",
)
REQUIRED_MODEL_NAMES = (
    "l10n_am.external.source.profile",
    "l10n_am.external.source.intake",
    "l10n_am.external.import.run",
    "l10n_am.external.import.batch",
    "l10n_am.external.import.line",
    "l10n_am.external.trial.balance.report.line",
    "l10n_am.external.general.ledger.report.line",
    "l10n_am.external.financial.statement.summary.line",
    "l10n_am.external.reporting.readiness.line",
    "l10n_am.external.daily.import.checklist.line",
    "l10n_am.external.daily.import.runbook.line",
    "l10n_am.external.daily.import.adapter.line",
    "l10n_am.external.balance.sheet.line",
    "l10n_am.external.balance.sheet.presentation.line",
    "l10n_am.external.profit.loss.line",
    "l10n_am.external.financial.analysis.metric",
    "l10n_am.external.financial.ratio",
    "l10n_am.external.financial.trend.line",
    "l10n_am.external.finance.dashboard",
)
REQUIRED_READ_ONLY_SQL_VIEW_MODELS = (
    "l10n_am.external.trial.balance.report.line",
    "l10n_am.external.general.ledger.report.line",
    "l10n_am.external.financial.statement.summary.line",
    "l10n_am.external.reporting.readiness.line",
    "l10n_am.external.daily.import.checklist.line",
    "l10n_am.external.daily.import.runbook.line",
    "l10n_am.external.daily.import.adapter.line",
    "l10n_am.external.balance.sheet.line",
    "l10n_am.external.balance.sheet.presentation.line",
    "l10n_am.external.profit.loss.line",
    "l10n_am.external.financial.analysis.metric",
    "l10n_am.external.financial.ratio",
    "l10n_am.external.financial.trend.line",
    "l10n_am.external.finance.dashboard",
)
REQUIRED_MENU_NAMES = (
    "Import Trial Balance",
    "Import General Ledger",
    "Trial Balance Report",
    "General Ledger Report",
    "Reporting Readiness",
    "Daily Import Checklist",
    "Daily Import Runbook",
    "Daily Import Adapter Queue",
    "Balance Sheet",
    "Balance Sheet Presentation",
    "Profit and Loss",
    "Financial Analysis",
    "Financial Ratios",
    "Financial Trends",
    "Finance Dashboard",
)
REQUIRED_TEST_EVIDENCE = {
    "custom-addons/l10n_am_external_finance/tests/test_import_wizard_guard.py": (
        "test_trial_balance_import_blocks_until_daily_checklist_safe",
        "test_general_ledger_import_blocks_until_daily_checklist_safe",
        "Daily import is not safe",
        "self.assertEqual(after[\"moves\"], before[\"moves\"])",
        "self.assertEqual(after[\"move_lines\"], before[\"move_lines\"])",
    ),
    "custom-addons/l10n_am_external_finance/tests/test_daily_checklist_proof.py": (
        "test_daily_checklist_proof_persists_counters_only",
        "self.assertFalse(proof.journal_posting_attempted)",
        "self.assertEqual(proof.account_move_count_delta, 0)",
        "self.assertEqual(proof.account_move_line_count_delta, 0)",
    ),
    "custom-addons/l10n_am_external_finance/tests/test_phase2_views.py": (
        "test_daily_import_runbook_view_present",
        "test_daily_import_runbook_returns_one_row_per_primary_profile",
        "test_daily_import_runbook_blocks_until_source_answers_exist",
        "test_daily_import_runbook_query_has_no_accounting_side_effects",
        "test_daily_import_adapter_view_present",
        "test_daily_import_adapter_returns_dataset_rows_per_primary_profile",
        "test_daily_import_adapter_blocks_until_source_answers_exist",
        "test_daily_import_adapter_query_has_no_accounting_side_effects",
        "self.assertFalse(row.posts_journals)",
    ),
    "custom-addons/l10n_am_external_finance/tests/test_source_record_blocker_proof.py": (
        "test_source_record_blocker_proof_persists_current_counters_only",
        "self.assertEqual(proof.operator_action_rows, proof.checklist_rows)",
        "self.assertEqual(proof.unsafe_rows, 0)",
        "self.assertEqual(proof.account_move_count_delta, 0)",
    ),
    "custom-addons/l10n_am_external_finance/tests/test_pipeline_proof.py": (
        "test_sample_pipeline_proof_persists_counters_only",
        "self.assertTrue(proof.external_source_only_confirmed)",
        "self.assertTrue(proof.statement_consumer_confirmed)",
        "self.assertTrue(proof.analysis_consumer_confirmed)",
        "self.assertTrue(proof.ratio_consumer_confirmed)",
        "self.assertTrue(proof.trend_consumer_confirmed)",
        "self.assertTrue(proof.dashboard_consumer_confirmed)",
        "self.assertEqual(proof.account_move_count_delta, 0)",
        "self.assertEqual(proof.account_move_line_count_delta, 0)",
    ),
}


def xml_field(record: ET.Element, name: str) -> str:
    field = record.find(f"./field[@name='{name}']")
    if field is None:
        return ""
    if "eval" in field.attrib:
        return field.attrib["eval"]
    if "ref" in field.attrib:
        return field.attrib["ref"]
    return (field.text or "").strip()


def xml_bool(value: str) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes"}


def read_text(root: Path, rel_path: str) -> str:
    return (root / rel_path).read_text(encoding="utf-8")


def source_profile_contract(records: list[dict]) -> list[dict]:
    rows = []
    by_family = {}
    for record in records:
        by_family.setdefault(record.get("source_family") or "", []).append(record)
    for family in SOURCE_FAMILIES:
        record = (by_family.get(family) or [{}])[0]
        issues = []
        if not record:
            issues.append("missing starter source profile")
        else:
            for field_name, expected in REQUIRED_SOURCE_PROFILE_DEFAULTS.items():
                actual = record.get(field_name)
                if isinstance(expected, bool):
                    actual_value = xml_bool(actual)
                else:
                    actual_value = str(actual or "")
                if actual_value != expected:
                    issues.append(f"{field_name} expected {expected!r}, got {actual_value!r}")
        rows.append({
            "source_family": family,
            "exists": bool(record),
            "xml_id": record.get("xml_id", ""),
            "name": record.get("name", ""),
            "import_mode": record.get("import_mode", ""),
            "source_of_record_role": record.get("source_of_record_role", ""),
            "expected_import_frequency": record.get("expected_import_frequency", ""),
            "freshness_tolerance_days": record.get("freshness_tolerance_days", ""),
            "allow_odoo_journal_posting": xml_bool(record.get("allow_odoo_journal_posting")),
            "ready": not issues,
            "issues": issues,
        })
    return rows


def load_question_keys(root: Path) -> list[str]:
    tree = ET.parse(root / SOURCE_INTAKE_QUESTIONS_XML)
    keys = []
    for record in tree.findall(".//record[@model='l10n_am.external.source.question']"):
        key = xml_field(record, "question_key")
        if key:
            keys.append(key)
    return keys


def extract_model_names(model_text: str) -> set[str]:
    return set(re.findall(r"_name\s*=\s*[\"']([^\"']+)[\"']", model_text))


def extract_read_only_view_models(model_text: str) -> set[str]:
    read_only = set()
    for match in re.finditer(
        r"_name\s*=\s*[\"']([^\"']+)[\"'](?P<body>.*?)(?=\nclass |\Z)",
        model_text,
        flags=re.DOTALL,
    ):
        if "_auto = False" in match.group("body"):
            read_only.add(match.group(1))
    return read_only


def view_menu_names(root: Path) -> set[str]:
    tree = ET.parse(root / VIEWS_XML)
    return {
        menu.attrib.get("name", "")
        for menu in tree.findall(".//menuitem")
        if menu.attrib.get("name")
    }


def code_evidence(root: Path) -> dict:
    model_text = read_text(root, MODEL_PY)
    models = extract_model_names(model_text)
    read_only_models = extract_read_only_view_models(model_text)
    menu_names = view_menu_names(root)
    required_models_present = [model for model in REQUIRED_MODEL_NAMES if model in models]
    required_models_missing = [model for model in REQUIRED_MODEL_NAMES if model not in models]
    read_only_present = [model for model in REQUIRED_READ_ONLY_SQL_VIEW_MODELS if model in read_only_models]
    read_only_missing = [model for model in REQUIRED_READ_ONLY_SQL_VIEW_MODELS if model not in read_only_models]
    menu_present = [name for name in REQUIRED_MENU_NAMES if name in menu_names]
    menu_missing = [name for name in REQUIRED_MENU_NAMES if name not in menu_names]
    guard_strings = {
        "read_only_confirm_blocks_journal_posting": (
            "Read-only confirmation is blocked while Odoo journal posting is enabled" in model_text
        ),
        "daily_checklist_unsafe_configuration": "unsafe_configuration" in model_text and "allow_odoo_journal_posting" in model_text,
        "reporting_readiness_requires_source_ready": "source_of_record_ready AND counts.statement_summary_line_count > 0" in model_text,
        "balance_sheet_joins_reporting_ready": "l10n_am_external_balance_sheet_line" in model_text and "AND readiness.reporting_ready" in model_text,
        "profit_loss_joins_reporting_ready": "l10n_am_external_profit_loss_line" in model_text and "AND readiness.reporting_ready" in model_text,
        "analysis_joins_reporting_ready": "l10n_am_external_financial_analysis_metric" in model_text and "AND readiness.reporting_ready" in model_text,
        "proof_tracks_account_move_deltas": "account_move_count_delta" in model_text and "account_move_line_count_delta" in model_text,
        "proof_marks_journal_posting_false": '"journal_posting_attempted": False' in model_text,
    }
    return {
        "model_py": MODEL_PY,
        "views_xml": VIEWS_XML,
        "required_models_present": required_models_present,
        "required_models_missing": required_models_missing,
        "read_only_sql_view_models_present": read_only_present,
        "read_only_sql_view_models_missing": read_only_missing,
        "menu_names_present": menu_present,
        "menu_names_missing": menu_missing,
        "guard_strings": guard_strings,
        "all_required_models_present": not required_models_missing,
        "all_required_read_only_views_present": not read_only_missing,
        "all_required_menus_present": not menu_missing,
        "all_guard_strings_present": all(guard_strings.values()),
    }


def test_evidence(root: Path) -> list[dict]:
    rows = []
    for rel_path, required_strings in REQUIRED_TEST_EVIDENCE.items():
        text = read_text(root, rel_path)
        missing = [needle for needle in required_strings if needle not in text]
        rows.append({
            "path": rel_path,
            "required_marker_count": len(required_strings),
            "present_marker_count": len(required_strings) - len(missing),
            "missing_markers": missing,
            "ready": not missing,
        })
    return rows


def build_catalog(root: Path) -> dict:
    adapter = build_adapter_report(root)
    profiles = load_records(root / SOURCE_PROFILES_XML, "l10n_am.external.source.profile")
    profile_rows = source_profile_contract(profiles)
    question_keys = load_question_keys(root)
    missing_question_keys = [key for key in REQUIRED_QUESTION_KEYS if key not in question_keys]
    code = code_evidence(root)
    tests = test_evidence(root)
    profile_ready = all(row["ready"] for row in profile_rows)
    adapter_summary = adapter.get("summary") or {}
    adapter_ready = bool(adapter_summary.get("all_source_families_ready"))
    tests_ready = all(row["ready"] for row in tests)
    catalog_ready = (
        profile_ready
        and adapter_ready
        and not missing_question_keys
        and code["all_required_models_present"]
        and code["all_required_read_only_views_present"]
        and code["all_required_menus_present"]
        and code["all_guard_strings_present"]
        and tests_ready
    )
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "catalog_status": "pass" if catalog_ready else "blocked",
        "sources": {
            "model_py": MODEL_PY,
            "views_xml": VIEWS_XML,
            "source_profiles_xml": SOURCE_PROFILES_XML,
            "source_answer_templates_xml": SOURCE_ANSWER_TEMPLATES_XML,
            "source_onboarding_packages_xml": SOURCE_ONBOARDING_PACKAGES_XML,
            "source_intake_questions_xml": SOURCE_INTAKE_QUESTIONS_XML,
        },
        "summary": {
            "source_family_count": len(SOURCE_FAMILIES),
            "profile_ready_family_count": sum(1 for row in profile_rows if row["ready"]),
            "adapter_ready_family_count": int(adapter_summary.get("ready_source_family_count") or 0),
            "trial_balance_ready_family_count": int(adapter_summary.get("trial_balance_ready_family_count") or 0),
            "general_ledger_ready_family_count": int(adapter_summary.get("general_ledger_ready_family_count") or 0),
            "unsafe_profile_count": int(adapter_summary.get("unsafe_profile_count") or 0),
            "required_question_key_count": len(REQUIRED_QUESTION_KEYS),
            "present_required_question_key_count": len(REQUIRED_QUESTION_KEYS) - len(missing_question_keys),
            "missing_required_question_keys": missing_question_keys,
            "required_model_count": len(REQUIRED_MODEL_NAMES),
            "required_model_present_count": len(code["required_models_present"]),
            "read_only_sql_view_model_count": len(REQUIRED_READ_ONLY_SQL_VIEW_MODELS),
            "read_only_sql_view_model_present_count": len(code["read_only_sql_view_models_present"]),
            "required_menu_count": len(REQUIRED_MENU_NAMES),
            "required_menu_present_count": len(code["menu_names_present"]),
            "test_file_count": len(tests),
            "test_file_ready_count": sum(1 for row in tests if row["ready"]),
            "profile_contract_ready": profile_ready,
            "adapter_contract_ready": adapter_ready,
            "code_contract_ready": (
                code["all_required_models_present"]
                and code["all_required_read_only_views_present"]
                and code["all_required_menus_present"]
                and code["all_guard_strings_present"]
            ),
            "test_contract_ready": tests_ready,
        },
        "source_profiles": profile_rows,
        "adapter_contract_summary": adapter_summary,
        "question_contract": {
            "required_question_keys": list(REQUIRED_QUESTION_KEYS),
            "present_required_question_keys": [key for key in REQUIRED_QUESTION_KEYS if key in question_keys],
            "missing_required_question_keys": missing_question_keys,
            "all_question_keys": question_keys,
        },
        "code_evidence": code,
        "test_evidence": tests,
        "safety": {
            "filesystem_only": True,
            "connects_to_odoo": False,
            "reads_source_rows": False,
            "stores_source_rows": False,
            "imports_files": False,
            "creates_source_profiles": False,
            "creates_import_runs": False,
            "creates_import_batches": False,
            "creates_import_lines": False,
            "creates_account_moves": False,
            "creates_account_move_lines": False,
            "creates_accounts": False,
            "posts_journals": False,
            "files_submissions": False,
            "calls_external_services": False,
            "calls_ai_models": False,
        },
    }


def render_markdown(catalog: dict) -> str:
    summary = catalog["summary"]
    lines = [
        "# Odoo Armenia External Source-of-Record Catalog",
        "",
        f"Generated: `{catalog['generated_at']}`",
        f"Schema: `{catalog['schema']}`",
        f"Status: `{catalog['catalog_status']}`",
        f"Profile-ready families: `{summary['profile_ready_family_count']}` / `{summary['source_family_count']}`",
        f"Adapter-ready families: `{summary['adapter_ready_family_count']}` / `{summary['source_family_count']}`",
        f"Trial-balance family coverage: `{summary['trial_balance_ready_family_count']}` / `{summary['source_family_count']}`",
        f"General-ledger family coverage: `{summary['general_ledger_ready_family_count']}` / `{summary['source_family_count']}`",
        f"Unsafe profiles: `{summary['unsafe_profile_count']}`",
        f"Required source-intake questions: `{summary['present_required_question_key_count']}` / `{summary['required_question_key_count']}`",
        f"Read-only SQL view models: `{summary['read_only_sql_view_model_present_count']}` / `{summary['read_only_sql_view_model_count']}`",
        f"Required menus: `{summary['required_menu_present_count']}` / `{summary['required_menu_count']}`",
        f"Test evidence files ready: `{summary['test_file_ready_count']}` / `{summary['test_file_count']}`",
        "",
        "## Source Families",
        "",
        "| Family | Daily Primary External | TB/GL | No Odoo Posting | Ready | Issues |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in catalog["source_profiles"]:
        daily_primary = (
            row["source_of_record_role"] == "primary_external"
            and row["expected_import_frequency"] == "daily"
        )
        tb_gl = row["import_mode"] == "both"
        issues = "; ".join(row["issues"]) or "-"
        lines.append(
            f"| `{row['source_family']}` | `{str(daily_primary).lower()}` | "
            f"`{str(tb_gl).lower()}` | `{str(not row['allow_odoo_journal_posting']).lower()}` | "
            f"`{str(row['ready']).lower()}` | {issues} |"
        )

    code = catalog["code_evidence"]
    lines.extend([
        "",
        "## Code Evidence",
        "",
        f"- Required models present: `{len(code['required_models_present'])}` / `{len(REQUIRED_MODEL_NAMES)}`.",
        f"- Read-only SQL view models present: `{len(code['read_only_sql_view_models_present'])}` / `{len(REQUIRED_READ_ONLY_SQL_VIEW_MODELS)}`.",
        f"- Required menus present: `{len(code['menu_names_present'])}` / `{len(REQUIRED_MENU_NAMES)}`.",
        f"- Guard strings all present: `{str(code['all_guard_strings_present']).lower()}`.",
        "",
        "## Test Evidence",
        "",
        "| Test file | Markers | Ready |",
        "| --- | --- | --- |",
    ])
    for row in catalog["test_evidence"]:
        lines.append(
            f"| `{row['path']}` | `{row['present_marker_count']}/{row['required_marker_count']}` | "
            f"`{str(row['ready']).lower()}` |"
        )

    lines.extend([
        "",
        "## Safety",
        "",
        "- Filesystem-only source-of-record substitution contract proof.",
        "- Does not connect to Odoo, import files, read or store source rows, or create records.",
        "- Does not create accounts, account moves, move lines, journals, filings, or submissions.",
        "- Does not call external services or AI models.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    root = args.root.resolve()
    catalog = build_catalog(root)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown = render_markdown(catalog)
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
