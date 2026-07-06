#!/usr/bin/env python3
"""Build the recommended first closed-period packet for Armosphera TB/GL.

This packet answers the operator question "which period should the first real
Armosphera trial-balance/general-ledger export cover?" without reading private
files. It uses the latest fully closed calendar month as the conservative
default and renders prefilled private-preflight command templates for review.

It never reads private exports, stores source rows, imports files, publishes
reports, clears freshness, posts journals, calls external services, or calls AI
models.
"""

from __future__ import annotations

import argparse
import calendar
import json
from datetime import date, datetime, timezone
from pathlib import Path

try:
    from zoneinfo import ZoneInfo
except Exception:  # pragma: no cover - Python fallback only.
    ZoneInfo = None


SCHEMA_VERSION = "odoo_armenia_armosphera_pilot_period_recommendation.v1"
DATASET_OWNER = "Armosphera LLC"
SOURCE_FAMILY = "armenian_software"
IMPORT_MODE = "both"
TIMEZONE_NAME = "Asia/Yerevan"
PRIVATE_EVIDENCE_LOCATION = "private/armosphera-llc-tb-gl/"
CANONICAL_EXPORT_REQUEST_JSON = "docs/odoo-armenia-armosphera-canonical-export-request-latest.json"
PRIVATE_PREFLIGHT_JSON = "docs/odoo-armenia-armosphera-private-export-preflight-latest.json"


def _local_today() -> date:
    if ZoneInfo is None:
        return datetime.now(timezone.utc).date()
    return datetime.now(ZoneInfo(TIMEZONE_NAME)).date()


def _latest_closed_month(today: date) -> tuple[date, date]:
    year = today.year
    month = today.month - 1
    if month == 0:
        year -= 1
        month = 12
    start = date(year, month, 1)
    end = date(year, month, calendar.monthrange(year, month)[1])
    return start, end


def _command(period_start: date, period_end: date, auto_detect: bool = False) -> str:
    output_stem = f"armosphera-private-export-preflight-{period_end.isoformat()}"
    if auto_detect:
        file_args = "--auto-detect-private-pair"
    else:
        file_args = '--trial-balance-file "$PRIVATE_TB_CSV" --general-ledger-file "$PRIVATE_GL_CSV"'
    return (
        'python3 tools/odoo_armosphera_private_export_preflight.py --root "$ODOO_ARMENIA_ROOT" '
        f"{file_args} --period-start {period_start.isoformat()} --period-end {period_end.isoformat()} "
        f'--json-out "private/armosphera-llc-tb-gl/{output_stem}.json" '
        f'--markdown-out "private/armosphera-llc-tb-gl/{output_stem}.md"'
    )


def build_packet(root: Path, today: date | None = None) -> dict:
    today = today or _local_today()
    period_start, period_end = _latest_closed_month(today)
    as_of_month = f"{today.year:04d}-{today.month:02d}"
    period_label = f"{period_start.year:04d}-{period_start.month:02d}"
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "dataset_owner": DATASET_OWNER,
        "source_family": SOURCE_FAMILY,
        "import_mode": IMPORT_MODE,
        "recommendation_status": "recommended_closed_period_selected",
        "production_status": "blocked_until_private_exports_preflight_and_review_pass",
        "recommendation_policy": "latest_fully_closed_calendar_month",
        "as_of_month": as_of_month,
        "timezone": TIMEZONE_NAME,
        "recommended_period": {
            "period_label": period_label,
            "period_start": period_start.isoformat(),
            "period_end": period_end.isoformat(),
            "period_is_closed": True,
            "period_is_partial_current_month": False,
            "same_company_and_period_pair_required": True,
            "trial_balance_and_general_ledger_required": True,
        },
        "operator_answer": {
            "question": "What closed period should the first Armosphera LLC TB/GL export cover?",
            "recommended_answer": (
                f"Use {period_start.isoformat()} through {period_end.isoformat()} "
                "as the first pilot export period, because it is the latest fully "
                "closed calendar month before the current planning month."
            ),
            "answer_source": "sam_delegated_recommended_answer",
            "requires_operator_review": True,
            "can_be_supplied_without_private_data": True,
        },
        "export_request": {
            "canonical_export_request_path": CANONICAL_EXPORT_REQUEST_JSON,
            "private_preflight_reference_path": PRIVATE_PREFLIGHT_JSON,
            "private_evidence_location": PRIVATE_EVIDENCE_LOCATION,
            "trial_balance_filename": f"armosphera_llc_trial_balance_{period_end.isoformat()}.csv",
            "general_ledger_filename": f"armosphera_llc_general_ledger_{period_end.isoformat()}.csv",
            "explicit_private_preflight_command": _command(period_start, period_end),
            "auto_detect_private_preflight_command": _command(period_start, period_end, auto_detect=True),
            "next_action": "export_canonical_pair_for_recommended_period",
        },
        "review_requirements": [
            "Use one Armosphera LLC company scope for both files.",
            "Use the same closed period start and end for both files.",
            "Export a true trial balance and a true general ledger, not a management balance workbook or bank statement.",
            "Place private files only in the approved git-ignored private evidence location.",
            "Run private preflight before Odoo pair preflight or guarded import review.",
        ],
        "source_artifacts": [
            CANONICAL_EXPORT_REQUEST_JSON,
            PRIVATE_PREFLIGHT_JSON,
            "docs/odoo-armenia-armosphera-tb-gl-import-decision-packet-latest.json",
            "docs/odoo-armenia-goal-recommended-answer-synthesis-latest.json",
        ],
        "safety": {
            "read_only": True,
            "metadata_only": True,
            "stores_recommended_period_only": True,
            "stores_private_file_names": False,
            "stores_private_file_paths": False,
            "stores_private_file_hashes": False,
            "reads_private_files": False,
            "stores_source_rows": False,
            "stores_row_values": False,
            "stores_amounts": False,
            "stores_partner_names": False,
            "imports_files": False,
            "creates_odoo_records": False,
            "creates_import_batches": False,
            "publishes_reports": False,
            "clears_external_freshness_gate": False,
            "posts_journals": False,
            "calls_external_services": False,
            "calls_ai_models": False,
            "production_ready": False,
        },
    }


def comparable(packet: dict) -> dict:
    result = dict(packet or {})
    result.pop("generated_at", None)
    return result


def render_markdown(packet: dict) -> str:
    period = packet["recommended_period"]
    export = packet["export_request"]
    lines = [
        "# Odoo Armenia Armosphera Pilot Period Recommendation",
        "",
        f"Generated: `{packet['generated_at']}`",
        f"Schema: `{packet['schema']}`",
        f"Dataset owner: `{packet['dataset_owner']}`",
        f"Source family: `{packet['source_family']}`",
        f"Recommendation status: `{packet['recommendation_status']}`",
        f"Production status: `{packet['production_status']}`",
        f"Policy: `{packet['recommendation_policy']}`",
        f"As-of month: `{packet['as_of_month']}`",
        f"Recommended period: `{period['period_start']}` to `{period['period_end']}`",
        f"Same company/period pair required: `{str(period['same_company_and_period_pair_required']).lower()}`",
        "",
        "## Recommended Answer",
        "",
        packet["operator_answer"]["recommended_answer"],
        "",
        "## Export Request",
        "",
        f"- Trial balance filename: `{export['trial_balance_filename']}`",
        f"- General ledger filename: `{export['general_ledger_filename']}`",
        f"- Private evidence location: `{export['private_evidence_location']}`",
        "",
        "## Private Preflight Commands",
        "",
        "Explicit private paths:",
        "",
        "```bash",
        export["explicit_private_preflight_command"],
        "```",
        "",
        "Auto-detect after placing exactly one canonical TB file and one canonical GL file:",
        "",
        "```bash",
        export["auto_detect_private_preflight_command"],
        "```",
        "",
        "## Review Requirements",
        "",
    ]
    lines.extend(f"- {item}" for item in packet["review_requirements"])
    lines.extend([
        "",
        "## Safety",
        "",
        "- Read-only, metadata-only period recommendation.",
        "- Does not read private files, store private file identifiers, import rows, create Odoo records, clear freshness/reporting gates, publish reports, post journals, call external services, or call AI models.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--json-out", type=Path, default=Path("docs/odoo-armenia-armosphera-pilot-period-recommendation-latest.json"))
    parser.add_argument("--markdown-out", type=Path, default=Path("docs/odoo-armenia-armosphera-pilot-period-recommendation-latest.md"))
    args = parser.parse_args()

    root = args.root.resolve()
    packet = build_packet(root)
    json_out = root / args.json_out
    markdown_out = root / args.markdown_out
    json_out.parent.mkdir(parents=True, exist_ok=True)
    markdown_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(packet, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown_out.write_text(render_markdown(packet), encoding="utf-8")
    print(render_markdown(packet))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
