#!/usr/bin/env python3
"""Build the Armosphera TB/GL import decision packet.

This packet bridges local file discovery and the first-source recommendation.
It answers the practical question: can any currently discovered local file be
used as the current source-of-record trial balance or general ledger?

The answer is intentionally fail-closed. The tool reads only existing metadata
artifacts. It does not open private accounting files, store rows or amounts,
create Odoo records, import data, publish reports, or post journals.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = "odoo_armenia_armosphera_tb_gl_import_decision_packet.v1"
DISCOVERY_JSON = "docs/odoo-armenia-armosphera-tb-gl-file-discovery-latest.json"
HEADER_REVIEW_JSON = "docs/odoo-armenia-armosphera-tb-gl-header-review-latest.json"
RECOMMENDED_ANSWERS_JSON = "docs/odoo-armenia-first-source-recommended-answer-packet-latest.json"

TRIAL_BALANCE_REQUIRED_COLUMNS = [
    "Account Code",
    "Account Name",
    "Opening Debit",
    "Opening Credit",
    "Period Debit",
    "Period Credit",
    "Closing Debit",
    "Closing Credit",
]

GENERAL_LEDGER_REQUIRED_COLUMNS = [
    "Date",
    "Document",
    "Journal",
    "Partner",
    "Account Code",
    "Account Name",
    "Description",
    "Debit",
    "Credit",
    "Currency",
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def read_optional_json(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _candidate_row(role: str, row: dict, decision_status: str, next_action: str) -> dict:
    return {
        "role": role,
        "relative_path": row.get("relative_path", ""),
        "sha256": row.get("sha256", ""),
        "classification": row.get("classification", ""),
        "import_readiness": row.get("import_readiness", ""),
        "mtime_utc": row.get("mtime_utc", ""),
        "decision_status": decision_status,
        "next_action": next_action,
        "allowed_for_header_preflight": False,
        "allowed_for_sample_preflight": False,
        "allowed_for_import": False,
        "allowed_for_report_publication": False,
    }


def _probable_candidates(discovery: dict, classification: str, import_kind: str) -> list[dict]:
    rows = []
    for row in discovery.get("files") or []:
        if row.get("classification") != classification:
            continue
        rows.append({
            "role": import_kind,
            "relative_path": row.get("relative_path", ""),
            "sha256": row.get("sha256", ""),
            "classification": row.get("classification", ""),
            "import_readiness": row.get("import_readiness", ""),
            "mtime_utc": row.get("mtime_utc", ""),
            "decision_status": "candidate_header_preflight_required",
            "next_action": "Run Odoo header preflight, then bounded sample preflight, before any guarded manual import.",
            "allowed_for_header_preflight": True,
            "allowed_for_sample_preflight": False,
            "allowed_for_import": False,
            "allowed_for_report_publication": False,
        })
    return rows


def build_packet(root: Path) -> dict:
    discovery = read_json(root / DISCOVERY_JSON)
    header_review = read_optional_json(root / HEADER_REVIEW_JSON)
    recommended = read_json(root / RECOMMENDED_ANSWERS_JSON)
    summary = discovery.get("summary") or {}
    header_summary = header_review.get("summary") or {}
    recommended_answers = ((recommended.get("answer_template") or {}).get("answers") or {})

    canonical_ready = bool(summary.get("canonical_tb_gl_ready"))
    canonical_header_pair_ready = bool(header_summary.get("canonical_header_pair_ready"))
    decision_status = (
        "bounded_sample_preflight_required_before_import"
        if canonical_header_pair_ready
        else
        "header_preflight_required_before_import"
        if canonical_ready
        else "blocked_pending_canonical_tb_gl_exports"
    )
    can_import_now = False
    candidate_decisions = []
    management = summary.get("best_management_balance_candidate") or {}
    if management.get("relative_path"):
        candidate_decisions.append(_candidate_row(
            "management_balance_reference",
            management,
            "reference_only_not_trial_balance",
            "Use only as management-balance context. Export a canonical trial balance before source-of-record import.",
        ))
    bank = summary.get("best_bank_statement_candidate") or {}
    if bank.get("relative_path"):
        candidate_decisions.append(_candidate_row(
            "bank_statement_reference",
            bank,
            "route_to_bank_statement_lane_not_general_ledger",
            "Use the bank-statement import lane if needed. Do not treat this file as general ledger.",
        ))
    candidate_decisions.extend(
        _probable_candidates(discovery, "probable_trial_balance_export", "trial_balance")
    )
    candidate_decisions.extend(
        _probable_candidates(discovery, "probable_general_ledger_export", "general_ledger")
    )

    return {
        "schema": SCHEMA_VERSION,
        "generated_at": _now(),
        "discovery_path": DISCOVERY_JSON,
        "header_review_path": HEADER_REVIEW_JSON if header_review else "",
        "recommended_answer_packet_path": RECOMMENDED_ANSWERS_JSON,
        "decision_status": decision_status,
        "header_review_status": header_review.get("header_review_status", ""),
        "selected_dataset_owner": recommended.get("selected_dataset_owner", "Armosphera LLC"),
        "selected_dataset_description": recommended.get(
            "selected_dataset_description",
            "Armosphera LLC trial balance and general ledger",
        ),
        "selected_source_family": recommended.get("selected_source_family", "armenian_software"),
        "selected_import_mode": recommended.get("selected_import_mode", "both"),
        "selected_software_name": recommended.get("selected_software_name", ""),
        "sample_file_status": recommended_answers.get("sample_file_status", ""),
        "summary": {
            "source_root": discovery.get("source_root", ""),
            "source_root_exists": bool(discovery.get("source_root_exists")),
            "local_candidate_file_count": int(summary.get("candidate_file_count") or 0),
            "readable_metadata_file_count": int(summary.get("readable_metadata_file_count") or 0),
            "probable_trial_balance_export_count": int(summary.get("probable_trial_balance_export_count") or 0),
            "probable_general_ledger_export_count": int(summary.get("probable_general_ledger_export_count") or 0),
            "canonical_tb_gl_ready": canonical_ready,
            "header_review_selected_file_count": int(header_summary.get("selected_file_count") or 0),
            "header_reviewed_file_count": int(header_summary.get("reviewed_file_count") or 0),
            "header_review_legacy_xls_file_count": int(header_summary.get("legacy_xls_file_count") or 0),
            "header_review_legacy_xls_reviewed_file_count": int(
                header_summary.get("legacy_xls_reviewed_file_count") or 0
            ),
            "header_review_legacy_xls_skipped_file_count": int(
                header_summary.get("legacy_xls_skipped_file_count") or 0
            ),
            "header_review_legacy_xls_unreviewed_unskipped_count": int(
                header_summary.get("legacy_xls_unreviewed_unskipped_count") or 0
            ),
            "header_review_legacy_xls_coverage_complete": bool(
                header_summary.get("legacy_xls_coverage_complete")
            ),
            "header_review_legacy_conversion_success_count": int(header_summary.get("legacy_conversion_success_count") or 0),
            "header_review_legacy_conversion_attempted_count": int(header_summary.get("legacy_conversion_attempted_count") or 0),
            "header_trial_balance_wizard_parse_ready_count": int(header_summary.get("trial_balance_wizard_parse_ready_count") or 0),
            "header_general_ledger_wizard_parse_ready_count": int(header_summary.get("general_ledger_wizard_parse_ready_count") or 0),
            "header_trial_balance_full_statement_ready_count": int(header_summary.get("trial_balance_full_statement_ready_count") or 0),
            "header_general_ledger_full_statement_ready_count": int(header_summary.get("general_ledger_full_statement_ready_count") or 0),
            "canonical_header_pair_ready": canonical_header_pair_ready,
            "candidate_decision_count": len(candidate_decisions),
            "reference_only_candidate_count": sum(
                1 for row in candidate_decisions if "not_" in row["decision_status"] or "reference" in row["role"]
            ),
            "candidate_header_preflight_count": sum(
                1 for row in candidate_decisions if row["allowed_for_header_preflight"]
            ),
            "can_import_now": can_import_now,
            "can_clear_freshness_gate": False,
            "recommended_next_action": (
                "Export canonical Armosphera LLC trial balance and general ledger CSV files with the required "
                "columns, then run header preflight, bounded sample preflight, guarded manual import, mapping/"
                "classification review, and read-only batch confirmation."
            ),
        },
        "required_export_contract": {
            "trial_balance": {
                "required_columns": TRIAL_BALANCE_REQUIRED_COLUMNS,
                "minimum_columns": len(TRIAL_BALANCE_REQUIRED_COLUMNS),
                "must_balance": True,
            },
            "general_ledger": {
                "required_columns": GENERAL_LEDGER_REQUIRED_COLUMNS,
                "minimum_columns": len(GENERAL_LEDGER_REQUIRED_COLUMNS),
                "must_balance_by_document": True,
            },
        },
        "candidate_decisions": candidate_decisions,
        "next_steps": [
            "Export a true Armosphera LLC trial balance CSV from the source accounting software.",
            "Export a true Armosphera LLC general ledger CSV from the same source and period.",
            "Run Odoo header preflight on both files before any import.",
            "Run bounded sample preflight without storing private rows in git.",
            "Use the guarded manual import wizards only after the daily checklist row is safe to import.",
            "Prepare account mappings and statement classifications before read-only confirmation.",
        ],
        "safety": {
            "metadata_only": True,
            "reads_existing_metadata_artifacts_only": True,
            "reads_header_review_metadata_artifact": bool(header_review),
            "opens_private_source_files": False,
            "stores_raw_rows": False,
            "stores_numeric_amounts": False,
            "stores_partner_names": False,
            "stores_credentials": False,
            "creates_odoo_records": False,
            "creates_source_intake": False,
            "approves_source_intake": False,
            "creates_source_profile": False,
            "creates_mappings": False,
            "imports_files": False,
            "imports_source_rows": False,
            "confirms_batches": False,
            "publishes_reports": False,
            "posts_journals": False,
            "calls_external_services": False,
            "runs_model_calls": False,
            "routes_management_balance_to_trial_balance": False,
            "routes_bank_statement_to_general_ledger": False,
            "clears_external_freshness_gate": False,
            "production_ready": False,
        },
    }


def render_markdown(packet: dict) -> str:
    summary = packet["summary"]
    lines = [
        "# Odoo Armenia Armosphera TB/GL Import Decision Packet",
        "",
        f"Generated: `{packet['generated_at']}`",
        f"Schema: `{packet['schema']}`",
        f"Decision status: `{packet['decision_status']}`",
        f"Selected dataset owner: `{packet['selected_dataset_owner']}`",
        f"Selected dataset: `{packet['selected_dataset_description']}`",
        f"Selected source family: `{packet['selected_source_family']}`",
        f"Selected import mode: `{packet['selected_import_mode']}`",
        f"Local candidates: `{summary['local_candidate_file_count']}`",
        f"Probable TB/GL exports: `{summary['probable_trial_balance_export_count']}` / `{summary['probable_general_ledger_export_count']}`",
        f"Header review status: `{packet.get('header_review_status') or 'none'}`",
        f"Header-reviewed files: `{summary.get('header_reviewed_file_count', 0)}`",
        f"Legacy XLS coverage complete: `{str(summary.get('header_review_legacy_xls_coverage_complete')).lower()}` "
        f"(`{summary.get('header_review_legacy_xls_reviewed_file_count', 0)}` reviewed, "
        f"`{summary.get('header_review_legacy_xls_skipped_file_count', 0)}` skipped, "
        f"`{summary.get('header_review_legacy_xls_unreviewed_unskipped_count', 0)}` unaccounted)",
        f"Header TB/GL wizard-ready: `{summary.get('header_trial_balance_wizard_parse_ready_count', 0)}` / `{summary.get('header_general_ledger_wizard_parse_ready_count', 0)}`",
        f"Header TB/GL full-ready: `{summary.get('header_trial_balance_full_statement_ready_count', 0)}` / `{summary.get('header_general_ledger_full_statement_ready_count', 0)}`",
        f"Can import now: `{str(summary['can_import_now']).lower()}`",
        f"Can clear freshness gate: `{str(summary['can_clear_freshness_gate']).lower()}`",
        "",
        "## Recommended Decision",
        "",
        summary["recommended_next_action"],
        "",
        "## Required Export Contract",
        "",
        "- Trial balance columns: `" + "`, `".join(packet["required_export_contract"]["trial_balance"]["required_columns"]) + "`",
        "- General ledger columns: `" + "`, `".join(packet["required_export_contract"]["general_ledger"]["required_columns"]) + "`",
        "",
        "## Candidate Decisions",
        "",
        "| Role | Relative Path | Classification | Decision | Import Allowed | SHA-256 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in packet["candidate_decisions"]:
        lines.append(
            f"| `{row['role']}` | `{row['relative_path']}` | `{row['classification']}` | "
            f"`{row['decision_status']}` | `{str(row['allowed_for_import']).lower()}` | `{row['sha256']}` |"
        )
    if not packet["candidate_decisions"]:
        lines.append("| `none` |  |  | `no local candidates classified` | `false` |  |")
    lines.extend([
        "",
        "## Next Steps",
        "",
    ])
    lines.extend(f"- {step}" for step in packet["next_steps"])
    lines.extend([
        "",
        "## Safety",
        "",
        "- Reads existing metadata artifacts only; does not open private accounting files.",
        "- Does not store source rows, amounts, partner names, credentials, or private file bodies.",
        "- Does not create Odoo records, source profiles, mappings, imports, report rows, or journals.",
        "- Management-balance files are blocked from trial-balance import.",
        "- Bank-statement files are blocked from general-ledger import.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--json-out",
        type=Path,
        default=Path("docs/odoo-armenia-armosphera-tb-gl-import-decision-packet-latest.json"),
    )
    parser.add_argument(
        "--markdown-out",
        type=Path,
        default=Path("docs/odoo-armenia-armosphera-tb-gl-import-decision-packet-latest.md"),
    )
    args = parser.parse_args()

    root = args.root.resolve()
    packet = build_packet(root)
    json_out = root / args.json_out
    markdown_out = root / args.markdown_out
    json_out.parent.mkdir(parents=True, exist_ok=True)
    markdown_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(packet, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown = render_markdown(packet)
    markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
