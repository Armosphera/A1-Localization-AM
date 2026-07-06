#!/usr/bin/env python3
"""Build the private-review runbook for remaining Odoo Armenia blockers.

The runbook bridges the public remaining-blocker packet, blank evidence intake,
and metadata-only validation into exact next actions. It is intentionally
metadata-only: it never stores filled evidence references, reviewer details,
private file names, source rows, credentials, or gate-clearing decisions.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from odoo_armosphera_private_export_preflight import (
    PRIVATE_AUTO_DETECT_PREFLIGHT_COMMAND_TEMPLATE as ARMOSPHERA_PRIVATE_AUTO_DETECT_PREFLIGHT_COMMAND_TEMPLATE,
    PRIVATE_EVIDENCE_DIRECTORY_COMMAND as ARMOSPHERA_PRIVATE_DIRECTORY_COMMAND,
    PRIVATE_PREFLIGHT_COMMAND_TEMPLATE as ARMOSPHERA_PRIVATE_PREFLIGHT_COMMAND_TEMPLATE,
)
from odoo_armosphera_private_preflight_receipt_bridge import (
    PRIVATE_RECEIPT_BRIDGE_COMMAND_TEMPLATE as ARMOSPHERA_PRIVATE_RECEIPT_BRIDGE_COMMAND_TEMPLATE,
)
from odoo_private_review_receipt_validate import (
    ARMOSPHERA_PREFLIGHT_RECEIPT_VALIDATION_COMMAND_TEMPLATE,
)


SCHEMA_VERSION = "odoo_armenia_remaining_blocker_private_review_runbook.v1"
DEFAULT_PACKET_JSON = Path("docs/odoo-armenia-remaining-blocker-resolution-packet-latest.json")
DEFAULT_INTAKE_JSON = Path("docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.json")
DEFAULT_VALIDATION_JSON = Path("docs/odoo-armenia-remaining-blocker-evidence-intake-validation-latest.json")

STEP_META = {
    "accountant_chart_approval_bundle": {
        "phase": "regulated_chart_review",
        "private_directory_command": 'mkdir -p "$ODOO_ARMENIA_ROOT/private/accountant-chart-approval"',
        "public_refresh_commands": (
            './tools/odoo_chart_replacement_review_package.py --root "$ODOO_ARMENIA_ROOT" '
            "--json-out docs/odoo-armenia-chart-replacement-review-package-latest.json "
            "--markdown-out docs/odoo-armenia-chart-replacement-review-package-latest.md",
        ),
        "odoo_surfaces": (
            "Armenia Chart Review > Import Chart Source",
            "Armenia Chart Review > Run Chart Load Proof",
            "Armenia Chart Review > Chart Replacement Checklist",
            "Armenia Chart Review > Chart Approval Packets",
        ),
        "expected_public_outputs": (
            "docs/odoo-armenia-chart-replacement-review-package-latest.json",
            "docs/odoo-armenia-chart-replacement-review-package-latest.md",
            "docs/odoo-armenia-sync-check-latest.json",
            "docs/odoo-armenia-sync-check-latest.md",
        ),
        "private_review_goal": (
            "A licensed Armenian accountant/CPA approves the numbered chart source, "
            "source checksum, review scope, and non-production chart-load proof."
        ),
    },
    "cpa_src_tax_and_e_invoice_approval_bundle": {
        "phase": "regulated_tax_einvoice_review",
        "private_directory_command": 'mkdir -p "$ODOO_ARMENIA_ROOT/private/cpa-src-tax-einvoice-approval"',
        "public_refresh_commands": (
            './tools/odoo_tax_einvoice_review_package.py --root "$ODOO_ARMENIA_ROOT" '
            "--sync-check docs/odoo-armenia-sync-check-latest.json "
            "--json-out docs/odoo-armenia-tax-einvoice-review-package-latest.json "
            "--markdown-out docs/odoo-armenia-tax-einvoice-review-package-latest.md",
            './tools/odoo_hayhashvapah_mcp_connector_catalog.py --root "$ODOO_ARMENIA_ROOT" '
            "--json-out docs/odoo-armenia-hayhashvapah-mcp-connector-catalog-latest.json "
            "--markdown-out docs/odoo-armenia-hayhashvapah-mcp-connector-catalog-latest.md",
        ),
        "odoo_surfaces": (
            "Armenia Chart Review > Tax Report Mappings",
            "Armenia Tax > DRAFT tax return wizards and reports",
            "Armenia E-Invoice > HayHashvapah MCP Tool Contracts",
            "Armenia E-Invoice > API Adapter Candidates",
            "Armenia E-Invoice > Answer Previews",
        ),
        "expected_public_outputs": (
            "docs/odoo-armenia-tax-einvoice-review-package-latest.json",
            "docs/odoo-armenia-tax-einvoice-review-package-latest.md",
            "docs/odoo-armenia-hayhashvapah-mcp-connector-catalog-latest.json",
            "docs/odoo-armenia-hayhashvapah-mcp-connector-catalog-latest.md",
            "docs/odoo-armenia-sync-check-latest.json",
            "docs/odoo-armenia-sync-check-latest.md",
        ),
        "private_review_goal": (
            "A CPA/SRC reviewer approves tax mappings, filing/submission scope, "
            "credential custody, and the TaxService/HayHashvapah contract path."
        ),
    },
    "armosphera_current_tb_gl_bundle": {
        "phase": "private_armosphera_tb_gl_review",
        "private_directory_command": ARMOSPHERA_PRIVATE_DIRECTORY_COMMAND,
        "public_refresh_commands": (
            ARMOSPHERA_PRIVATE_PREFLIGHT_COMMAND_TEMPLATE,
            ARMOSPHERA_PRIVATE_AUTO_DETECT_PREFLIGHT_COMMAND_TEMPLATE,
            "Import the private preflight aggregate JSON through "
            "External Finance > Private Export Receipts > Import Private Preflight JSON.",
            "Run External Finance > Daily TB/GL Pair Readiness > Preflight TB/GL Pair, "
            "then Import TB/GL Pair only after both private and Odoo pair preflights are ready.",
            ARMOSPHERA_PRIVATE_RECEIPT_BRIDGE_COMMAND_TEMPLATE,
            ARMOSPHERA_PREFLIGHT_RECEIPT_VALIDATION_COMMAND_TEMPLATE,
        ),
        "odoo_surfaces": (
            "External Finance > Canonical Export Requests",
            "External Finance > Private Export Receipts",
            "External Finance > Private Export File Requests",
            "External Finance > Daily TB/GL Pair Readiness",
            "External Finance > Import Private Preflight JSON",
            "External Finance > paired TB/GL import-for-review wizard",
        ),
        "expected_public_outputs": (
            "docs/odoo-armenia-armosphera-private-export-preflight-latest.json",
            "docs/odoo-armenia-armosphera-private-export-preflight-latest.md",
            "docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.json",
            "docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.md",
            "docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.json",
            "docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.md",
            "docs/odoo-armenia-sync-check-latest.json",
            "docs/odoo-armenia-sync-check-latest.md",
        ),
        "private_review_goal": (
            "The current Armosphera LLC canonical TB/GL pair is privately preflighted, "
            "Odoo pair-preflighted, imported to draft review batches, reviewed, and "
            "published through the no-posting external source-of-record lane."
        ),
    },
}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _by_id(rows: list[dict]) -> dict[str, dict]:
    return {str(row.get("id") or ""): row for row in rows if row.get("id")}


def build_runbook(packet: dict, intake: dict, validation: dict) -> dict:
    validation_by_id = _by_id(validation.get("bundles") or [])
    steps = []
    all_gates = set()
    command_count = 0
    odoo_surface_count = 0
    expected_output_count = 0
    for bundle in intake.get("bundles") or []:
        bundle_id = bundle.get("id", "")
        validation_row = validation_by_id.get(bundle_id, {})
        meta = STEP_META.get(bundle_id, {})
        applies_to = list(bundle.get("applies_to") or [])
        all_gates.update(applies_to)
        public_refresh_commands = list(meta.get("public_refresh_commands") or [])
        odoo_surfaces = list(meta.get("odoo_surfaces") or [])
        expected_public_outputs = list(meta.get("expected_public_outputs") or [])
        command_count += 1 + len(public_refresh_commands)
        odoo_surface_count += len(odoo_surfaces)
        expected_output_count += len(expected_public_outputs)
        ready = bool(validation_row.get("ready_for_private_review"))
        missing_slot_count = int(validation_row.get("missing_evidence_slot_count") or 0)
        if ready:
            next_action_code = "submit_for_private_review"
        elif missing_slot_count:
            next_action_code = "collect_missing_evidence"
        else:
            next_action_code = "validate_filled_intake_again"
        steps.append({
            "bundle_id": bundle_id,
            "bundle_name": bundle.get("name", ""),
            "phase": meta.get("phase", "private_review"),
            "applies_to": applies_to,
            "private_evidence_location": bundle.get("private_evidence_location", ""),
            "private_directory_command": meta.get("private_directory_command", ""),
            "private_review_goal": meta.get("private_review_goal", ""),
            "validation_status": validation.get("validation_status", ""),
            "ready_for_private_review": ready,
            "next_action_code": next_action_code,
            "evidence_slot_count": int(validation_row.get("evidence_slot_count") or 0),
            "complete_evidence_slot_count": int(validation_row.get("complete_evidence_slot_count") or 0),
            "missing_evidence_slot_count": missing_slot_count,
            "missing_evidence_item_keys": list(validation_row.get("missing_evidence_item_keys") or []),
            "approval_phrase_required": bool(validation_row.get("approval_phrase_required")),
            "approval_phrase_matches_required": bool(validation_row.get("approval_phrase_matches_required")),
            "regulated_approval_required": bool(validation_row.get("regulated_approval_required")),
            "private_data_required": bool(validation_row.get("private_data_required")),
            "public_refresh_commands": public_refresh_commands,
            "odoo_surfaces": odoo_surfaces,
            "expected_public_outputs": expected_public_outputs,
            "forbidden_until_validated": list(bundle.get("forbidden_until_validated") or []),
            "can_clear_gate_from_runbook": False,
        })

    validation_summary = validation.get("summary") or {}
    ready_count = sum(1 for step in steps if step["ready_for_private_review"])
    status = "ready_for_private_review" if steps and ready_count == len(steps) else "waiting_for_evidence"
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": _now(),
        "source_resolution_packet_generated_at": packet.get("generated_at", ""),
        "source_intake_template_generated_at": intake.get("generated_at", ""),
        "source_validation_generated_at": validation.get("validated_at", ""),
        "source_sync_overall": packet.get("source_sync_overall", ""),
        "runbook_status": status,
        "summary": {
            "bundle_count": len(steps),
            "gate_count": len(all_gates),
            "evidence_slot_count": int(validation_summary.get("evidence_slot_count") or 0),
            "complete_evidence_slot_count": int(validation_summary.get("complete_evidence_slot_count") or 0),
            "missing_evidence_slot_count": int(validation_summary.get("missing_evidence_slot_count") or 0),
            "ready_for_private_review_bundle_count": ready_count,
            "regulated_bundle_count": sum(1 for step in steps if step["regulated_approval_required"]),
            "private_data_bundle_count": sum(1 for step in steps if step["private_data_required"]),
            "command_template_count": command_count,
            "odoo_surface_count": odoo_surface_count,
            "expected_public_output_count": expected_output_count,
            "can_clear_gate_from_runbook_count": 0,
            "production_ready": False,
        },
        "steps": steps,
        "public_refresh_sequence": [
            "./tools/odoo_remaining_blocker_resolution_packet.py --sync-json docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-remaining-blocker-resolution-packet-latest.json --markdown-out docs/odoo-armenia-remaining-blocker-resolution-packet-latest.md",
            "./tools/odoo_remaining_blocker_evidence_intake_template.py --packet-json docs/odoo-armenia-remaining-blocker-resolution-packet-latest.json --json-out docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.json --markdown-out docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.md",
            "./tools/odoo_remaining_blocker_evidence_intake_validate.py --intake-json docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.json --json-out docs/odoo-armenia-remaining-blocker-evidence-intake-validation-latest.json --markdown-out docs/odoo-armenia-remaining-blocker-evidence-intake-validation-latest.md",
            "./tools/odoo_remaining_blocker_private_review_runbook.py --json-out docs/odoo-armenia-remaining-blocker-private-review-runbook-latest.json --markdown-out docs/odoo-armenia-remaining-blocker-private-review-runbook-latest.md",
            'python3 tools/odoo_armenia_sync_check.py --root "$ODOO_ARMENIA_ROOT" --json-out docs/odoo-armenia-sync-check-latest.json --markdown-out docs/odoo-armenia-sync-check-latest.md',
        ],
        "safety": {
            "read_only": True,
            "metadata_only": True,
            "uses_private_location_templates_only": True,
            "stores_filled_evidence": False,
            "stores_private_file_paths": False,
            "stores_private_file_names": False,
            "stores_source_rows": False,
            "stores_credentials": False,
            "stores_certificates": False,
            "stores_private_keys": False,
            "imports_files": False,
            "connects_to_odoo": False,
            "creates_odoo_records": False,
            "clears_owner_gates": False,
            "approves_chart": False,
            "approves_tax_mapping": False,
            "publishes_reports": False,
            "posts_journals": False,
            "calls_external_services": False,
            "calls_ai_models": False,
        },
    }


def comparable(runbook: dict) -> dict:
    result = dict(runbook or {})
    result.pop("generated_at", None)
    result.pop("source_resolution_packet_generated_at", None)
    result.pop("source_intake_template_generated_at", None)
    result.pop("source_validation_generated_at", None)
    return result


def md_escape(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def render_markdown(runbook: dict) -> str:
    summary = runbook["summary"]
    lines = [
        "# Odoo Armenia Remaining Blocker Private Review Runbook",
        "",
        f"Generated: `{runbook['generated_at']}`",
        f"Schema: `{runbook['schema']}`",
        f"Runbook status: `{runbook['runbook_status']}`",
        f"Source sync overall: `{runbook['source_sync_overall']}`",
        f"Bundles: `{summary['bundle_count']}`; gates: `{summary['gate_count']}`",
        (
            f"Evidence slots complete: `{summary['complete_evidence_slot_count']}` / "
            f"`{summary['evidence_slot_count']}`; missing: "
            f"`{summary['missing_evidence_slot_count']}`"
        ),
        f"Ready private-review bundles: `{summary['ready_for_private_review_bundle_count']}`",
        f"Can clear gates from this runbook: `{summary['can_clear_gate_from_runbook_count']}`",
        "",
        "## Bundle Steps",
        "",
        "| Bundle | Phase | Ready | Next action | Slots complete | Approval phrase | Odoo surfaces |",
        "| --- | --- | --- | --- | ---: | --- | ---: |",
    ]
    for step in runbook["steps"]:
        lines.append(
            f"| {md_escape(step['bundle_name'])} | `{step['phase']}` | "
            f"`{str(step['ready_for_private_review']).lower()}` | `{step['next_action_code']}` | "
            f"`{step['complete_evidence_slot_count']}` / `{step['evidence_slot_count']}` | "
            f"`{str(step['approval_phrase_matches_required']).lower()}` | "
            f"`{len(step['odoo_surfaces'])}` |"
        )

    for step in runbook["steps"]:
        lines.extend([
            "",
            f"## {step['bundle_name']}",
            "",
            f"Private evidence location template: `{step['private_evidence_location']}`",
            f"Private review goal: {md_escape(step['private_review_goal'])}",
            f"Next action: `{step['next_action_code']}`",
            "",
            "Required private command/setup template:",
            "",
            "```bash",
            step["private_directory_command"],
            "```",
            "",
            "Public refresh or Odoo action templates:",
            "",
        ])
        for command in step["public_refresh_commands"]:
            lines.append(f"- `{md_escape(command)}`")
        lines.extend(["", "Odoo surfaces:", ""])
        lines.extend(f"- {surface}" for surface in step["odoo_surfaces"])
        lines.extend(["", "Expected public outputs:", ""])
        lines.extend(f"- `{output}`" for output in step["expected_public_outputs"])
        if step["missing_evidence_item_keys"]:
            lines.extend(["", "Missing evidence slot keys:", ""])
            lines.extend(f"- `{key}`" for key in step["missing_evidence_item_keys"])
        lines.extend(["", "Forbidden until validated:", ""])
        lines.extend(f"- {item}" for item in step["forbidden_until_validated"])

    lines.extend([
        "",
        "## Public Refresh Sequence",
        "",
        "```bash",
        *runbook["public_refresh_sequence"],
        "```",
        "",
        "## Safety",
        "",
        "- Metadata-only runbook over public generated packets.",
        "- Uses private location templates only; does not store filled evidence, private file paths, file names, source rows, credentials, certificates, private keys, or reviewer details.",
        "- Does not import files, connect to Odoo, create records, clear gates, approve chart/tax mappings, publish reports, post journals, call external services, or call AI models.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet-json", type=Path, default=DEFAULT_PACKET_JSON)
    parser.add_argument("--intake-json", type=Path, default=DEFAULT_INTAKE_JSON)
    parser.add_argument("--validation-json", type=Path, default=DEFAULT_VALIDATION_JSON)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    packet = read_json(args.packet_json)
    intake = read_json(args.intake_json)
    validation = read_json(args.validation_json)
    runbook = build_runbook(packet, intake, validation)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(runbook, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown = render_markdown(runbook)
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
