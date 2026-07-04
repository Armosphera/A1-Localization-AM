#!/usr/bin/env python3
"""Build the Armosphera canonical TB/GL export request packet.

This packet is the operator/source-system handoff after local discovery and
shape-only header review prove that current Armosphera files are not importable
as source-of-record trial balance or general ledger data.

It emits parser-compatible blank header templates only. It does not read or
store accounting rows, amounts, partner names, private source files, Odoo
records, imports, reports, or journals.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from datetime import datetime, timezone
from pathlib import Path

from odoo_external_file_preflight import MODEL_PY, load_literal_constant


SCHEMA_VERSION = "odoo_armenia_armosphera_canonical_export_request.v1"
HEADER_REVIEW_JSON = "docs/odoo-armenia-armosphera-tb-gl-header-review-latest.json"
IMPORT_DECISION_JSON = "docs/odoo-armenia-armosphera-tb-gl-import-decision-packet-latest.json"
SOURCE_FAMILY = "armenian_software"
DATASET_OWNER = "Armosphera LLC"
DATASET_DESCRIPTION = "Armosphera LLC trial balance and general ledger"
FRESHNESS_TOLERANCE_DAYS = 1
PRIVATE_EVIDENCE_LOCATION = "private/armosphera-llc-tb-gl/"
PRIVATE_PREFLIGHT_COMMAND_TEMPLATE = (
    'python3 tools/odoo_armosphera_private_export_preflight.py --root "$ODOO_ARMENIA_ROOT" '
    '--trial-balance-file "$PRIVATE_TB_CSV" --general-ledger-file "$PRIVATE_GL_CSV" '
    '--period-start YYYY-MM-DD --period-end YYYY-MM-DD '
    '--json-out "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.json" '
    '--markdown-out "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.md"'
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _headers_to_csv(headers: list[str]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(headers)
    return buffer.getvalue()


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8-sig")).hexdigest()


def _starter_headers(root: Path, import_kind: str) -> list[str]:
    base_aliases = load_literal_constant(root / MODEL_PY, "BASE_COLUMN_ALIASES")
    family_aliases = load_literal_constant(root / MODEL_PY, "SOURCE_FAMILY_COLUMN_ALIASES")
    headers = []
    for normalized_field in base_aliases.get(import_kind, {}):
        candidates = family_aliases.get(SOURCE_FAMILY, {}).get(import_kind, {}).get(normalized_field)
        if not candidates:
            candidates = base_aliases.get(import_kind, {}).get(normalized_field, [])
        if candidates:
            headers.append(candidates[0])
    return headers


def _canonical_fields(root: Path, import_kind: str) -> list[dict]:
    base_aliases = load_literal_constant(root / MODEL_PY, "BASE_COLUMN_ALIASES")
    family_aliases = load_literal_constant(root / MODEL_PY, "SOURCE_FAMILY_COLUMN_ALIASES")
    fields = []
    for normalized_field, base in base_aliases.get(import_kind, {}).items():
        family = family_aliases.get(SOURCE_FAMILY, {}).get(import_kind, {}).get(normalized_field, [])
        fields.append({
            "field": normalized_field,
            "preferred_header": (family or base)[0],
            "aliases": list(dict.fromkeys([*(family or []), *(base or [])])),
            "required_for_parser": normalized_field in (
                ("account_code",)
                if import_kind == "trial_balance"
                else ("posting_date", "account_code", "document_ref")
            ),
            "amount_group_member": normalized_field in (
                ("period_debit", "period_credit", "closing_debit", "closing_credit")
                if import_kind == "trial_balance"
                else ("debit", "credit")
            ),
        })
    return fields


def _template(import_kind: str, headers: list[str]) -> dict:
    filename_kind = "trial_balance" if import_kind == "trial_balance" else "general_ledger"
    file_name = f"armosphera_llc_{filename_kind}_YYYY-MM-DD.csv"
    csv_text = _headers_to_csv(headers)
    return {
        "import_kind": import_kind,
        "file_name_pattern": file_name,
        "encoding": "UTF-8 with BOM preferred; UTF-16 or CP1251 accepted by preflight",
        "delimiter": "comma preferred; semicolon or tab accepted by preflight",
        "header_count": len(headers),
        "headers": headers,
        "template_csv": csv_text,
        "template_sha256": _sha256_text(csv_text),
        "contains_source_rows": False,
        "contains_amounts": False,
        "contains_partner_names": False,
    }


def build_packet(root: Path) -> dict:
    header_review = read_json(root / HEADER_REVIEW_JSON)
    import_decision = read_json(root / IMPORT_DECISION_JSON)
    header_summary = header_review.get("summary") or {}
    decision_summary = import_decision.get("summary") or {}

    tb_headers = _starter_headers(root, "trial_balance")
    gl_headers = _starter_headers(root, "general_ledger")
    tb_template = _template("trial_balance", tb_headers)
    gl_template = _template("general_ledger", gl_headers)
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": _now(),
        "dataset_owner": DATASET_OWNER,
        "dataset_description": DATASET_DESCRIPTION,
        "source_family": SOURCE_FAMILY,
        "import_mode": "both",
        "request_status": "ready_for_source_system_export",
        "production_status": "blocked_until_private_exports_preflight_and_review_pass",
        "private_evidence_location": PRIVATE_EVIDENCE_LOCATION,
        "private_preflight_command_template": PRIVATE_PREFLIGHT_COMMAND_TEMPLATE,
        "upstream_evidence": {
            "header_review_path": HEADER_REVIEW_JSON,
            "header_review_status": header_review.get("header_review_status", ""),
            "header_reviewed_file_count": int(header_summary.get("reviewed_file_count") or 0),
            "header_trial_balance_wizard_ready_count": int(header_summary.get("trial_balance_wizard_parse_ready_count") or 0),
            "header_general_ledger_wizard_ready_count": int(header_summary.get("general_ledger_wizard_parse_ready_count") or 0),
            "import_decision_path": IMPORT_DECISION_JSON,
            "import_decision_status": import_decision.get("decision_status", ""),
            "local_candidate_file_count": int(decision_summary.get("local_candidate_file_count") or 0),
            "can_import_now": bool(decision_summary.get("can_import_now")),
            "can_clear_freshness_gate": bool(decision_summary.get("can_clear_freshness_gate")),
        },
        "export_request": {
            "cadence": "daily_manual_export",
            "freshness_tolerance_days": FRESHNESS_TOLERANCE_DAYS,
            "period_policy": "Use one closed accounting day per file set until the first pilot period is approved.",
            "trial_balance": tb_template,
            "general_ledger": gl_template,
            "required_pairing": "Export both files for the same company and same period end.",
            "balance_requirements": [
                "Trial-balance debit and credit amounts must balance or include an accountant-approved explanation before reporting.",
                "General-ledger debit and credit totals must balance by document where the source system can provide document grouping.",
                "Account codes must match the source accounting software export and be mapped to the Armenian Odoo statement sections before publication.",
            ],
        },
        "field_contract": {
            "trial_balance": _canonical_fields(root, "trial_balance"),
            "general_ledger": _canonical_fields(root, "general_ledger"),
        },
        "next_steps": [
            "Export the trial balance CSV using the provided header row.",
            "Export the general ledger CSV using the provided header row for the same company and period.",
            "Keep private exported files out of git; store them only in the approved private evidence location.",
            "Run Odoo header preflight on both private files.",
            "Run bounded sample preflight if header preflight passes.",
            "Only then use guarded manual import, mapping/classification review, and read-only confirmation.",
        ],
        "blocked_actions": [
            "source_profile_current",
            "source_rows_imported",
            "report_publication",
            "freshness_gate_clearance",
            "statement_publication",
            "ratio_or_trend_publication",
            "journal_posting",
            "production_use",
        ],
        "safety": {
            "header_template_only": True,
            "stores_template_headers": True,
            "stores_source_rows": False,
            "stores_numeric_amounts": False,
            "stores_partner_names": False,
            "opens_private_source_files": False,
            "creates_odoo_records": False,
            "creates_source_intake": False,
            "creates_source_profile": False,
            "creates_mappings": False,
            "imports_files": False,
            "imports_source_rows": False,
            "runs_preflight": False,
            "runs_sample_preflight": False,
            "confirms_batches": False,
            "publishes_reports": False,
            "posts_journals": False,
            "calls_external_services": False,
            "runs_model_calls": False,
            "clears_external_freshness_gate": False,
            "production_ready": False,
        },
    }


def render_markdown(packet: dict) -> str:
    evidence = packet["upstream_evidence"]
    request = packet["export_request"]
    tb = request["trial_balance"]
    gl = request["general_ledger"]
    lines = [
        "# Odoo Armenia Armosphera Canonical Export Request",
        "",
        f"Generated: `{packet['generated_at']}`",
        f"Schema: `{packet['schema']}`",
        f"Dataset owner: `{packet['dataset_owner']}`",
        f"Source family: `{packet['source_family']}`",
        f"Request status: `{packet['request_status']}`",
        f"Production status: `{packet['production_status']}`",
        f"Private evidence location: `{packet['private_evidence_location']}`",
        f"Header review status: `{evidence['header_review_status']}`",
        f"Header-reviewed files: `{evidence['header_reviewed_file_count']}`",
        f"TB/GL wizard-ready headers found locally: `{evidence['header_trial_balance_wizard_ready_count']}` / `{evidence['header_general_ledger_wizard_ready_count']}`",
        f"Local candidate files: `{evidence['local_candidate_file_count']}`",
        f"Can import now: `{str(evidence['can_import_now']).lower()}`",
        f"Can clear freshness gate: `{str(evidence['can_clear_freshness_gate']).lower()}`",
        "",
        "## Export Files Required",
        "",
        "| File | Filename Pattern | Headers | Template SHA-256 |",
        "| --- | --- | ---: | --- |",
        f"| Trial balance | `{tb['file_name_pattern']}` | `{tb['header_count']}` | `{tb['template_sha256']}` |",
        f"| General ledger | `{gl['file_name_pattern']}` | `{gl['header_count']}` | `{gl['template_sha256']}` |",
        "",
        "## Trial Balance Header",
        "",
        "```csv",
        tb["template_csv"].strip(),
        "```",
        "",
        "## General Ledger Header",
        "",
        "```csv",
        gl["template_csv"].strip(),
        "```",
        "",
        "## Next Steps",
        "",
    ]
    lines.extend(f"- {step}" for step in packet["next_steps"])
    lines.extend([
        "",
        "## Private Preflight Command Template",
        "",
        "```bash",
        packet["private_preflight_command_template"],
        "```",
        "",
        "## Safety",
        "",
        "- Header-template request only.",
        "- Does not store source rows, amounts, partner names, credentials, private file bodies, or private exports.",
        "- Does not create Odoo records, source profiles, mappings, imports, reports, journals, external calls, model calls, production changes, staging, or commits.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--json-out", type=Path, default=Path("docs/odoo-armenia-armosphera-canonical-export-request-latest.json"))
    parser.add_argument("--markdown-out", type=Path, default=Path("docs/odoo-armenia-armosphera-canonical-export-request-latest.md"))
    parser.add_argument("--trial-balance-csv-out", type=Path, default=Path("docs/odoo-armenia-armosphera-canonical-trial-balance-template.csv"))
    parser.add_argument("--general-ledger-csv-out", type=Path, default=Path("docs/odoo-armenia-armosphera-canonical-general-ledger-template.csv"))
    args = parser.parse_args()

    root = args.root.resolve()
    packet = build_packet(root)
    json_out = root / args.json_out
    markdown_out = root / args.markdown_out
    tb_out = root / args.trial_balance_csv_out
    gl_out = root / args.general_ledger_csv_out
    for path in (json_out, markdown_out, tb_out, gl_out):
        path.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(packet, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown_out.write_text(render_markdown(packet), encoding="utf-8")
    tb_out.write_text(packet["export_request"]["trial_balance"]["template_csv"], encoding="utf-8-sig")
    gl_out.write_text(packet["export_request"]["general_ledger"]["template_csv"], encoding="utf-8-sig")
    print(render_markdown(packet))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
