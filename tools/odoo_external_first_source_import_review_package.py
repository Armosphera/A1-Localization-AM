#!/usr/bin/env python3
"""Build a first-source import review package for Odoo Armenia.

This package answers the practical first-source question for the external
finance lane: which source family can be piloted first, what TB/GL contract is
ready, and what still blocks a real import. It is metadata-only and does not
create source intakes, profiles, mappings, imports, batches, source rows, or
accounting records.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from odoo_external_source_adapter_catalog import (
    REQUIRED_FIELDS,
    SCHEMA_VERSION as EXTERNAL_SOURCE_ADAPTER_CATALOG_SCHEMA_VERSION,
    SOURCE_FAMILIES,
    build_report as build_external_source_adapter_catalog_report,
)
from odoo_external_source_of_record_catalog import (
    SCHEMA_VERSION as EXTERNAL_SOURCE_OF_RECORD_CATALOG_SCHEMA_VERSION,
    build_catalog as build_external_source_of_record_catalog,
)


SCHEMA_VERSION = "odoo_armenia_external_first_source_import_review_package.v1"
FIRST_SOURCE_ANSWER_PACKET_JSON = "docs/odoo-armenia-first-source-answer-packet-latest.json"
FIRST_SOURCE_ANSWER_VALIDATION_JSON = "docs/odoo-armenia-first-source-answer-validation-latest.json"
FIRST_SOURCE_INTAKE_PROJECTION_JSON = "docs/odoo-armenia-first-source-intake-projection-latest.json"
EXTERNAL_SOURCE_ADAPTER_CATALOG_JSON = "docs/odoo-armenia-external-source-adapter-catalog-latest.json"
EXTERNAL_SOURCE_OF_RECORD_CATALOG_JSON = "docs/odoo-armenia-external-source-of-record-catalog-latest.json"

PRODUCTION_BLOCKERS = (
    "first_source_family_selection_missing",
    "filled_first_source_answer_packet_missing",
    "private_sample_file_reference_missing",
    "owner_source_intake_approval_missing",
    "first_real_tb_gl_import_missing",
    "external_source_freshness_missing",
)


def read_json(path: Path) -> dict:
    if not path.exists():
        return {"exists": False, "error": "file missing", "data": {}}
    try:
        return {"exists": True, "error": "", "data": json.loads(path.read_text(encoding="utf-8"))}
    except Exception as exc:  # pragma: no cover - defensive for local evidence files.
        return {"exists": True, "error": str(exc), "data": {}}


def _alias_status(row: dict, import_kind: str) -> dict:
    for alias in row.get("aliases") or []:
        if alias.get("import_kind") == import_kind:
            return alias
    return {
        "import_kind": import_kind,
        "required_field_count": len(REQUIRED_FIELDS[import_kind]),
        "covered_field_count": 0,
        "missing_fields": list(REQUIRED_FIELDS[import_kind]),
        "family_specific_alias_count": 0,
        "family_specific_field_count": 0,
        "ready": False,
    }


def build_family_rows(adapter: dict, source_of_record: dict) -> list[dict]:
    adapter_rows = {row.get("source_family"): row for row in adapter.get("families") or []}
    profiles = {row.get("source_family"): row for row in source_of_record.get("source_profiles") or []}
    rows = []
    for family in SOURCE_FAMILIES:
        adapter_row = adapter_rows.get(family) or {}
        profile = adapter_row.get("profile") or profiles.get(family) or {}
        answer_template = adapter_row.get("answer_template") or {}
        onboarding_package = adapter_row.get("onboarding_package") or {}
        tb = _alias_status(adapter_row, "trial_balance")
        gl = _alias_status(adapter_row, "general_ledger")
        issues = list(adapter_row.get("issues") or [])
        if profile.get("allow_odoo_journal_posting"):
            issues.append("profile allows Odoo journal posting")
        rows.append({
            "source_family": family,
            "profile_xml_id": profile.get("xml_id", ""),
            "profile_name": profile.get("name", ""),
            "answer_template_xml_id": answer_template.get("xml_id", ""),
            "onboarding_package_xml_id": onboarding_package.get("xml_id", ""),
            "import_mode": profile.get("import_mode", ""),
            "source_of_record_role": profile.get("source_of_record_role", ""),
            "expected_import_frequency": profile.get("expected_import_frequency", ""),
            "freshness_tolerance_days": profile.get("freshness_tolerance_days", ""),
            "allow_odoo_journal_posting": bool(profile.get("allow_odoo_journal_posting")),
            "trial_balance_required_field_count": tb.get("required_field_count", 0),
            "trial_balance_covered_field_count": tb.get("covered_field_count", 0),
            "trial_balance_family_specific_alias_count": tb.get("family_specific_alias_count", 0),
            "trial_balance_ready": bool(tb.get("ready")),
            "general_ledger_required_field_count": gl.get("required_field_count", 0),
            "general_ledger_covered_field_count": gl.get("covered_field_count", 0),
            "general_ledger_family_specific_alias_count": gl.get("family_specific_alias_count", 0),
            "general_ledger_ready": bool(gl.get("ready")),
            "answer_template_ready": bool(answer_template.get("ready")),
            "onboarding_package_ready": bool(onboarding_package.get("ready")),
            "ready_for_operator_selection": bool(adapter_row.get("ready")) and not issues,
            "current_live_status": "collect_first_source_answers",
            "next_action": "fill_first_source_answer_packet",
            "issues": issues,
        })
    return rows


def build_package(root: Path) -> dict:
    adapter_generated = build_external_source_adapter_catalog_report(root)
    source_of_record_generated = build_external_source_of_record_catalog(root)
    packet_loaded = read_json(root / FIRST_SOURCE_ANSWER_PACKET_JSON)
    validation_loaded = read_json(root / FIRST_SOURCE_ANSWER_VALIDATION_JSON)
    projection_loaded = read_json(root / FIRST_SOURCE_INTAKE_PROJECTION_JSON)
    adapter_loaded = read_json(root / EXTERNAL_SOURCE_ADAPTER_CATALOG_JSON)
    source_of_record_loaded = read_json(root / EXTERNAL_SOURCE_OF_RECORD_CATALOG_JSON)
    adapter_disk = adapter_loaded.get("data") or {}
    source_of_record_disk = source_of_record_loaded.get("data") or {}
    adapter = adapter_disk or adapter_generated
    source_of_record = source_of_record_disk or source_of_record_generated
    validation = validation_loaded.get("data") or {}
    projection = projection_loaded.get("data") or {}
    packet = packet_loaded.get("data") or {}
    family_rows = build_family_rows(adapter, source_of_record)
    ready_family_count = sum(1 for row in family_rows if row["ready_for_operator_selection"])
    tb_ready_count = sum(1 for row in family_rows if row["trial_balance_ready"])
    gl_ready_count = sum(1 for row in family_rows if row["general_ledger_ready"])
    no_posting_count = sum(1 for row in family_rows if not row["allow_odoo_journal_posting"])
    unsafe_family_count = sum(1 for row in family_rows if row["issues"] or row["allow_odoo_journal_posting"])
    adapter_summary = adapter.get("summary") or {}
    source_of_record_summary = source_of_record.get("summary") or {}

    gates = {
        "adapter_catalog_present": "pass" if adapter_loaded["exists"] and not adapter_loaded["error"] else "fail",
        "adapter_catalog_schema": (
            "pass"
            if adapter.get("schema") == EXTERNAL_SOURCE_ADAPTER_CATALOG_SCHEMA_VERSION
            else "fail"
        ),
        "adapter_families_ready": (
            "pass"
            if ready_family_count == len(SOURCE_FAMILIES)
            and tb_ready_count == len(SOURCE_FAMILIES)
            and gl_ready_count == len(SOURCE_FAMILIES)
            else "fail"
        ),
        "source_of_record_catalog_present": (
            "pass"
            if source_of_record_loaded["exists"] and not source_of_record_loaded["error"]
            else "fail"
        ),
        "source_of_record_catalog_schema": (
            "pass"
            if source_of_record.get("schema") == EXTERNAL_SOURCE_OF_RECORD_CATALOG_SCHEMA_VERSION
            else "fail"
        ),
        "source_of_record_contract_ready": (
            "pass"
            if source_of_record.get("catalog_status") == "pass"
            and source_of_record_summary.get("profile_ready_family_count") == len(SOURCE_FAMILIES)
            and source_of_record_summary.get("test_file_ready_count") == source_of_record_summary.get("test_file_count")
            else "fail"
        ),
        "first_source_answer_packet_present": (
            "pass"
            if packet_loaded["exists"] and not packet_loaded["error"]
            and int(packet.get("answer_key_count") or 0) == 20
            else "fail"
        ),
        "first_source_validation_missing_answers": (
            "pass"
            if validation_loaded["exists"] and not validation_loaded["error"]
            and validation.get("validation_status") == "missing_answers"
            and int(validation.get("answered_key_count") or 0) == 0
            and int(validation.get("source_intake_answered_key_count") or 0) == 0
            else "fail"
        ),
        "first_source_projection_ready_shape": (
            "pass"
            if projection_loaded["exists"] and not projection_loaded["error"]
            and bool(projection.get("required_projection_ready"))
            and bool(projection.get("candidate_shape_ready"))
            and int(projection.get("candidate_template_count") or 0) == len(SOURCE_FAMILIES)
            else "fail"
        ),
        "selected_payload_not_ready_without_answers": (
            "pass"
            if not bool(projection.get("selected_payload_ready"))
            and not bool(projection.get("ready_for_source_intake_creation"))
            else "fail"
        ),
        "no_unsafe_family_rows": "pass" if unsafe_family_count == 0 else "fail",
        "no_odoo_posting_enabled": "pass" if no_posting_count == len(SOURCE_FAMILIES) else "fail",
    }
    review_status = "pass" if all(status == "pass" for status in gates.values()) else "fail"
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": str(root),
        "review_status": review_status,
        "production_status": "blocked_pending_first_source_answers_and_owner_approval",
        "source_files": {
            "first_source_answer_packet_json": str(root / FIRST_SOURCE_ANSWER_PACKET_JSON),
            "first_source_answer_validation_json": str(root / FIRST_SOURCE_ANSWER_VALIDATION_JSON),
            "first_source_intake_projection_json": str(root / FIRST_SOURCE_INTAKE_PROJECTION_JSON),
            "external_source_adapter_catalog_json": str(root / EXTERNAL_SOURCE_ADAPTER_CATALOG_JSON),
            "external_source_of_record_catalog_json": str(root / EXTERNAL_SOURCE_OF_RECORD_CATALOG_JSON),
        },
        "summary": {
            "source_family_count": len(SOURCE_FAMILIES),
            "ready_family_count": ready_family_count,
            "trial_balance_ready_family_count": tb_ready_count,
            "general_ledger_ready_family_count": gl_ready_count,
            "no_posting_family_count": no_posting_count,
            "unsafe_family_count": unsafe_family_count,
            "adapter_catalog_status": "pass" if adapter_summary.get("all_source_families_ready") else "blocked",
            "source_of_record_catalog_status": source_of_record.get("catalog_status", ""),
            "profile_ready_family_count": int(source_of_record_summary.get("profile_ready_family_count") or 0),
            "read_only_sql_view_model_present_count": int(
                source_of_record_summary.get("read_only_sql_view_model_present_count") or 0
            ),
            "read_only_sql_view_model_count": int(source_of_record_summary.get("read_only_sql_view_model_count") or 0),
            "test_file_ready_count": int(source_of_record_summary.get("test_file_ready_count") or 0),
            "test_file_count": int(source_of_record_summary.get("test_file_count") or 0),
            "focused_answer_key_count": int(packet.get("answer_key_count") or 0),
            "first_source_validation_status": validation.get("validation_status", ""),
            "answered_key_count": int(validation.get("answered_key_count") or 0),
            "expected_answer_key_count": int(validation.get("expected_answer_key_count") or 0),
            "source_intake_answered_key_count": int(validation.get("source_intake_answered_key_count") or 0),
            "source_intake_required_key_count": int(validation.get("source_intake_required_key_count") or 0),
            "required_projection_ready": bool(projection.get("required_projection_ready")),
            "candidate_shape_ready": bool(projection.get("candidate_shape_ready")),
            "candidate_template_count": int(projection.get("candidate_template_count") or 0),
            "selected_payload_ready": bool(projection.get("selected_payload_ready")),
            "ready_for_source_intake_creation": False,
            "production_blocker_count": len(PRODUCTION_BLOCKERS),
        },
        "source_families": family_rows,
        "operator_choice": {
            "ready_choices": [row["source_family"] for row in family_rows if row["ready_for_operator_selection"]],
            "recommended_default": "armenian_software",
            "allowed_values": list(SOURCE_FAMILIES),
            "answer_key": "source_family",
            "next_answer_packet": FIRST_SOURCE_ANSWER_PACKET_JSON,
        },
        "first_source_answer_evidence": {
            "packet_exists": bool(packet_loaded["exists"]),
            "validation_exists": bool(validation_loaded["exists"]),
            "projection_exists": bool(projection_loaded["exists"]),
            "validation_status": validation.get("validation_status", ""),
            "missing_keys": validation.get("missing_keys") or [],
            "target_fields": projection.get("target_fields") or [],
            "answer_values_included": False,
        },
        "production_blockers": list(PRODUCTION_BLOCKERS),
        "gates": gates,
        "safety": {
            "read_only": True,
            "filesystem_only": True,
            "connects_to_odoo": False,
            "database_mutation": False,
            "reads_source_rows": False,
            "stores_source_rows": False,
            "imports_files": False,
            "imports_source_rows": False,
            "creates_odoo_records": False,
            "creates_source_intake": False,
            "creates_source_profile": False,
            "creates_mappings": False,
            "creates_import_runs": False,
            "creates_import_batches": False,
            "creates_import_lines": False,
            "confirms_batches": False,
            "publishes_reports": False,
            "creates_account_moves": False,
            "creates_account_move_lines": False,
            "posts_journals": False,
            "files_submissions": False,
            "calls_external_services": False,
            "runs_model_calls": False,
            "stores_filled_answer_bodies": False,
            "stores_credentials": False,
        },
    }


def render_markdown(package: dict) -> str:
    summary = package["summary"]
    lines = [
        "# Odoo Armenia External First Source Import Review Package",
        "",
        f"Generated: `{package['generated_at']}`",
        f"Schema: `{package['schema']}`",
        f"Review status: `{package['review_status']}`",
        f"Production status: `{package['production_status']}`",
        "",
        "## Summary",
        "",
        f"- Ready source families: `{summary['ready_family_count']}` / `{summary['source_family_count']}`",
        f"- Trial-balance family coverage: `{summary['trial_balance_ready_family_count']}` / `{summary['source_family_count']}`",
        f"- General-ledger family coverage: `{summary['general_ledger_ready_family_count']}` / `{summary['source_family_count']}`",
        f"- No-posting source families: `{summary['no_posting_family_count']}` / `{summary['source_family_count']}`",
        f"- Source-of-record catalog status: `{summary['source_of_record_catalog_status']}`",
        f"- Focused first-source answers: `{summary['answered_key_count']}` / `{summary['expected_answer_key_count']}`",
        f"- Source-intake answers: `{summary['source_intake_answered_key_count']}` / `{summary['source_intake_required_key_count']}`",
        f"- Required projection ready: `{str(summary['required_projection_ready']).lower()}`",
        f"- Selected payload ready: `{str(summary['selected_payload_ready']).lower()}`",
        "",
        "## Source Family Choices",
        "",
        "| Family | Profile | TB Fields | GL Fields | TB Aliases | GL Aliases | No Posting | Next Action |",
        "| --- | --- | ---: | ---: | ---: | ---: | --- | --- |",
    ]
    for row in package["source_families"]:
        lines.append(
            f"| `{row['source_family']}` | {row['profile_name']} | "
            f"{row['trial_balance_covered_field_count']}/{row['trial_balance_required_field_count']} | "
            f"{row['general_ledger_covered_field_count']}/{row['general_ledger_required_field_count']} | "
            f"{row['trial_balance_family_specific_alias_count']} | "
            f"{row['general_ledger_family_specific_alias_count']} | "
            f"`{str(not row['allow_odoo_journal_posting']).lower()}` | "
            f"`{row['next_action']}` |"
        )

    lines.extend([
        "",
        "## Operator Choice",
        "",
        f"- Ready choices: `{', '.join(package['operator_choice']['ready_choices'])}`",
        f"- Recommended default for first pilot: `{package['operator_choice']['recommended_default']}`",
        f"- Answer key to fill: `{package['operator_choice']['answer_key']}`",
        f"- Next answer packet: `{package['operator_choice']['next_answer_packet']}`",
        "",
        "## Production Blockers",
        "",
    ])
    lines.extend(f"- `{blocker}`" for blocker in package["production_blockers"])
    lines.extend([
        "",
        "## Gates",
        "",
        "| Gate | Status |",
        "| --- | --- |",
    ])
    for gate, status in package["gates"].items():
        lines.append(f"| `{gate}` | `{status}` |")

    lines.extend([
        "",
        "## Safety",
        "",
        "- Reads only local seed files and generated metadata evidence.",
        "- Does not connect to Odoo, import files, read or store source rows, create intakes/profiles/mappings/imports, confirm batches, publish reports, or post journals.",
        "- Does not store filled answer bodies, credentials, or call external services or AI models.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=Path(__file__).resolve().parents[1], type=Path)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    package = build_package(args.root.resolve())
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(package, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(render_markdown(package), encoding="utf-8")
    print(render_markdown(package))
    return 0 if package["review_status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
