#!/usr/bin/env python3
"""Build a public placement packet for private Odoo Armenia evidence.

The packet consolidates the remaining-blocker intake template, private-review
runbook, workspace manifest, and bootstrap report into one operator checklist.
It is public metadata only: it never reads private folders, lists private file
names, stores filled evidence, imports files, approves anything, or clears
gates.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = "odoo_armenia_private_evidence_placement_packet.v1"
DEFAULT_INTAKE_JSON = Path("docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.json")
DEFAULT_VALIDATION_JSON = Path("docs/odoo-armenia-remaining-blocker-evidence-intake-validation-latest.json")
DEFAULT_RUNBOOK_JSON = Path("docs/odoo-armenia-remaining-blocker-private-review-runbook-latest.json")
DEFAULT_MANIFEST_JSON = Path("docs/odoo-armenia-private-evidence-workspace-manifest-latest.json")
DEFAULT_BOOTSTRAP_JSON = Path("docs/odoo-armenia-private-evidence-workspace-bootstrap-latest.json")
ARMOSPHERA_BUNDLE_ID = "armosphera_current_tb_gl_bundle"
ARMOSPHERA_LIVE_COUNT_GATE = "armosphera_private_drop_zone_live_count_gate"


def public_live_count_metadata(bundle_id: str) -> dict:
    if bundle_id != ARMOSPHERA_BUNDLE_ID:
        return {
            "public_live_count_gate_name": "",
            "public_live_count_artifact_path": "",
            "public_live_count_status_expected": "",
            "public_live_count_refresh_command": "",
            "public_live_count_safety_text": "",
        }
    return {
        "public_live_count_gate_name": ARMOSPHERA_LIVE_COUNT_GATE,
        "public_live_count_artifact_path": "docs/odoo-armenia-sync-check-latest.json",
        "public_live_count_status_expected": "live_counts_match_generated_preflight_counts",
        "public_live_count_refresh_command": (
            "./tools/odoo_armenia_sync_check.py --json-out "
            "docs/odoo-armenia-sync-check-latest.json --markdown-out "
            "docs/odoo-armenia-sync-check-latest.md"
        ),
        "public_live_count_safety_text": (
            "Counts-only public sync comparison; no private filenames, full paths, hashes, "
            "source rows, partner names, amounts, or totals."
        ),
    }


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _by_id(rows: list[dict], key: str = "id") -> dict[str, dict]:
    return {str(row.get(key) or ""): row for row in rows if row.get(key)}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_packet(intake: dict, validation: dict, runbook: dict, manifest: dict, bootstrap: dict) -> dict:
    validation_by_id = _by_id(validation.get("bundles") or [])
    runbook_by_id = _by_id(runbook.get("steps") or [], "bundle_id")
    manifest_by_id = _by_id(manifest.get("bundles") or [], "bundle_id")
    bootstrap_by_id = _by_id(bootstrap.get("targets") or [], "bundle_id")
    placements = []
    blocked_gates = set()

    for bundle in intake.get("bundles") or []:
        bundle_id = str(bundle.get("id") or "")
        validation_row = validation_by_id.get(bundle_id, {})
        runbook_row = runbook_by_id.get(bundle_id, {})
        manifest_row = manifest_by_id.get(bundle_id, {})
        bootstrap_row = bootstrap_by_id.get(bundle_id, {})
        gates = list(bundle.get("applies_to") or [])
        blocked_gates.update(gates)
        required_items = [
            {
                "key": item.get("key", ""),
                "label": item.get("label", ""),
            }
            for item in bundle.get("required_evidence_items") or []
        ]
        live_count = public_live_count_metadata(bundle_id)
        placements.append({
            "bundle_id": bundle_id,
            "bundle_name": bundle.get("name", ""),
            "phase": runbook_row.get("phase", ""),
            "private_evidence_location_template": bundle.get("private_evidence_location", ""),
            "directory_exists_now": bool(bootstrap_row.get("directory_exists_now")),
            "safe_private_directory_template": bool(bootstrap_row.get("safe_private_directory_template")),
            "blocked_gates": gates,
            "verification_gates": list(bundle.get("verification_gates") or []),
            "required_evidence_items": required_items,
            "evidence_slot_count": int(validation_row.get("evidence_slot_count") or len(required_items)),
            "missing_evidence_slot_count": int(validation_row.get("missing_evidence_slot_count") or 0),
            "complete_evidence_slot_count": int(validation_row.get("complete_evidence_slot_count") or 0),
            "missing_evidence_item_keys": list(validation_row.get("missing_evidence_item_keys") or []),
            "approval_phrase_required": bundle.get("approval_phrase_required", ""),
            "approval_phrase_entered_present": bool(bundle.get("approval_phrase_entered")),
            "approval_phrase_matches_required": bool(validation_row.get("approval_phrase_matches_required")),
            "regulated_approval_required": bool(bundle.get("regulated_approval_required")),
            "private_data_required": bool(bundle.get("private_data_required")),
            "ready_for_private_review": bool(validation_row.get("ready_for_private_review")),
            "safe_public_output": bundle.get("safe_public_output", ""),
            "directory_creation_command": manifest_row.get("directory_creation_command", ""),
            "private_review_goal": runbook_row.get("private_review_goal", ""),
            "public_refresh_commands": list(runbook_row.get("public_refresh_commands") or []),
            **live_count,
            "odoo_surfaces": list(runbook_row.get("odoo_surfaces") or []),
            "expected_public_outputs": list(runbook_row.get("expected_public_outputs") or []),
            "forbidden_until_validated": list(bundle.get("forbidden_until_validated") or []),
            "can_clear_gate_from_placement": False,
        })

    bootstrap_summary = bootstrap.get("summary") or {}
    validation_summary = validation.get("summary") or {}
    ready_directories = sum(1 for placement in placements if placement["directory_exists_now"])
    safe_directories = sum(1 for placement in placements if placement["safe_private_directory_template"])
    evidence_slots = sum(placement["evidence_slot_count"] for placement in placements)
    missing_slots = sum(placement["missing_evidence_slot_count"] for placement in placements)
    complete_slots = sum(placement["complete_evidence_slot_count"] for placement in placements)
    ready_bundles = sum(1 for placement in placements if placement["ready_for_private_review"])
    approval_phrase_required_count = sum(1 for placement in placements if placement["approval_phrase_required"])
    approval_phrase_match_count = sum(1 for placement in placements if placement["approval_phrase_matches_required"])

    status = "ready_for_private_evidence_collection"
    if (bootstrap.get("bootstrap_status") != "ready_for_operator_upload"
            or safe_directories != len(placements)
            or ready_directories != len(placements)):
        status = "private_workspace_not_ready"
    elif ready_bundles:
        status = "private_review_ready_bundles_present"

    return {
        "schema": SCHEMA_VERSION,
        "generated_at": _now(),
        "source_intake_template_generated_at": intake.get("generated_at", ""),
        "source_validation_generated_at": validation.get("validated_at", ""),
        "source_runbook_generated_at": runbook.get("generated_at", ""),
        "source_manifest_generated_at": manifest.get("generated_at", ""),
        "source_bootstrap_generated_at": bootstrap.get("generated_at", ""),
        "source_bootstrap_status": bootstrap.get("bootstrap_status", ""),
        "placement_status": status,
        "summary": {
            "bundle_count": len(placements),
            "blocked_gate_count": len(blocked_gates),
            "target_directory_count": int(bootstrap_summary.get("target_directory_count") or len(placements)),
            "safe_target_directory_count": safe_directories,
            "directory_ready_count": ready_directories,
            "missing_directory_count": int(bootstrap_summary.get("missing_directory_count") or 0),
            "evidence_slot_count": evidence_slots,
            "complete_evidence_slot_count": complete_slots,
            "missing_evidence_slot_count": missing_slots,
            "ready_for_private_review_bundle_count": ready_bundles,
            "approval_phrase_required_count": approval_phrase_required_count,
            "approval_phrase_match_count": approval_phrase_match_count,
            "regulated_bundle_count": sum(1 for placement in placements if placement["regulated_approval_required"]),
            "private_data_bundle_count": sum(1 for placement in placements if placement["private_data_required"]),
            "public_refresh_command_count": sum(len(placement["public_refresh_commands"]) for placement in placements),
            "public_live_count_gate_bundle_count": sum(
                1 for placement in placements if placement["public_live_count_gate_name"] == ARMOSPHERA_LIVE_COUNT_GATE
            ),
            "odoo_surface_count": sum(len(placement["odoo_surfaces"]) for placement in placements),
            "expected_public_output_count": sum(len(placement["expected_public_outputs"]) for placement in placements),
            "validation_bundle_count": int(validation_summary.get("bundle_count") or len(placements)),
            "can_clear_gate_from_placement_count": 0,
            "production_ready": False,
        },
        "blocked_gates": sorted(blocked_gates),
        "placements": placements,
        "operator_sequence": [
            "Use the listed private drop-zone template for the bundle.",
            "Place only private evidence in the git-ignored private location; do not put source rows or signed approvals in public docs.",
            "Fill or review the private evidence intake metadata outside public git.",
            "Run the bundle-specific private preflight or Odoo review surfaces.",
            "For Armosphera TB/GL, rerun the sync check so the public live-count gate compares only aggregate drop-zone counts with the generated preflight packet.",
            "Regenerate only public aggregate receipts and the full sync check after private review.",
        ],
        "safety": {
            "read_only": True,
            "filesystem_only": True,
            "metadata_only": True,
            "public_packet_only": True,
            "live_count_gate_count_only": True,
            "uses_private_location_templates_only": True,
            "creates_directories": False,
            "creates_files": False,
            "reads_private_files": False,
            "lists_private_file_names": False,
            "stores_live_private_file_names": False,
            "stores_live_private_full_paths": False,
            "stores_live_private_hashes": False,
            "stores_filled_evidence": False,
            "stores_private_file_paths": False,
            "stores_private_file_names": False,
            "stores_source_rows": False,
            "stores_amounts_or_totals": False,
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


def comparable(packet: dict) -> dict:
    result = dict(packet or {})
    result.pop("generated_at", None)
    result.pop("source_intake_template_generated_at", None)
    result.pop("source_validation_generated_at", None)
    result.pop("source_runbook_generated_at", None)
    result.pop("source_manifest_generated_at", None)
    result.pop("source_bootstrap_generated_at", None)
    return result


def md_escape(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def render_markdown(packet: dict) -> str:
    summary = packet["summary"]
    lines = [
        "# Odoo Armenia Private Evidence Placement Packet",
        "",
        f"Generated: `{packet['generated_at']}`",
        f"Schema: `{packet['schema']}`",
        f"Source bootstrap status: `{packet['source_bootstrap_status']}`",
        f"Placement status: `{packet['placement_status']}`",
        f"Bundles: `{summary['bundle_count']}`",
        f"Directories ready: `{summary['directory_ready_count']}` / `{summary['target_directory_count']}`",
        f"Blocked gates represented: `{summary['blocked_gate_count']}`",
        f"Evidence slots: `{summary['complete_evidence_slot_count']}` complete, `{summary['missing_evidence_slot_count']}` missing, `{summary['evidence_slot_count']}` total",
        f"Approval phrases matched: `{summary['approval_phrase_match_count']}` / `{summary['approval_phrase_required_count']}`",
        f"Can clear gates from placement packet: `{summary['can_clear_gate_from_placement_count']}`",
        "",
        "## Placement Matrix",
        "",
        "| Bundle | Location Template | Directory Ready | Required Items | Approval Phrase Matched | Gates | Live Count Gate | Ready For Private Review |",
        "| --- | --- | --- | ---: | --- | ---: | --- | --- |",
    ]
    for placement in packet["placements"]:
        live_gate = placement["public_live_count_gate_name"] or "-"
        lines.append(
            f"| {md_escape(placement['bundle_name'])} | "
            f"`{md_escape(placement['private_evidence_location_template'])}` | "
            f"`{str(placement['directory_exists_now']).lower()}` | "
            f"`{placement['evidence_slot_count']}` | "
            f"`{str(placement['approval_phrase_matches_required']).lower()}` | "
            f"`{len(placement['blocked_gates'])}` | "
            f"`{md_escape(live_gate)}` | "
            f"`{str(placement['ready_for_private_review']).lower()}` |"
        )
    lines.extend([
        "",
        "## Bundle Details",
        "",
    ])
    for placement in packet["placements"]:
        lines.extend([
            f"### {placement['bundle_name']}",
            "",
            f"- Phase: `{placement['phase']}`",
            f"- Private location template: `{placement['private_evidence_location_template']}`",
            f"- Private review goal: {placement['private_review_goal']}",
            f"- Approval phrase required: `{placement['approval_phrase_required']}`",
            f"- Public live-count gate: `{placement['public_live_count_gate_name'] or '-'}`",
            f"- Public live-count artifact: `{placement['public_live_count_artifact_path'] or '-'}`",
            "- Required evidence items:",
        ])
        for item in placement["required_evidence_items"]:
            lines.append(f"  - `{item['key']}`: {item['label']}")
        lines.append("- Odoo/public review surfaces:")
        for surface in placement["odoo_surfaces"]:
            lines.append(f"  - {surface}")
        lines.append("- Forbidden until validated:")
        for forbidden in placement["forbidden_until_validated"]:
            lines.append(f"  - {forbidden}")
        lines.append("")
    lines.extend([
        "## Operator Sequence",
        "",
    ])
    for step in packet["operator_sequence"]:
        lines.append(f"- {step}")
    lines.extend([
        "",
        "## Safety",
        "",
        "- Public metadata packet only.",
        "- Does not create directories or files, read private files, list private file names, store live private filenames, full paths, hashes, filled evidence, import files, connect to Odoo, create records, clear gates, approve chart/tax mappings, publish reports, post journals, call external services, or call AI models.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--intake-json", type=Path, default=DEFAULT_INTAKE_JSON)
    parser.add_argument("--validation-json", type=Path, default=DEFAULT_VALIDATION_JSON)
    parser.add_argument("--runbook-json", type=Path, default=DEFAULT_RUNBOOK_JSON)
    parser.add_argument("--manifest-json", type=Path, default=DEFAULT_MANIFEST_JSON)
    parser.add_argument("--bootstrap-json", type=Path, default=DEFAULT_BOOTSTRAP_JSON)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    packet = build_packet(
        read_json(args.intake_json),
        read_json(args.validation_json),
        read_json(args.runbook_json),
        read_json(args.manifest_json),
        read_json(args.bootstrap_json),
    )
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
