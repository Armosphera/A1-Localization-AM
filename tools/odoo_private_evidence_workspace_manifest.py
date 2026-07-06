#!/usr/bin/env python3
"""Build a private-evidence workspace manifest for Odoo Armenia.

The manifest describes where the remaining accountant, CPA/SRC, and Armosphera
TB/GL evidence should be collected outside public git. It records only
directory templates, counts, gate names, and safety rules. It does not create
directories, read private files, store evidence references, import data, approve
anything, or clear gates.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = "odoo_armenia_private_evidence_workspace_manifest.v1"
DEFAULT_RESOLUTION_JSON = Path("docs/odoo-armenia-remaining-blocker-resolution-packet-latest.json")
DEFAULT_INTAKE_JSON = Path("docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.json")
DEFAULT_VALIDATION_JSON = Path("docs/odoo-armenia-remaining-blocker-evidence-intake-validation-latest.json")
DEFAULT_RUNBOOK_JSON = Path("docs/odoo-armenia-remaining-blocker-private-review-runbook-latest.json")

FORBIDDEN_PUBLIC_FIELDS = (
    "private file paths",
    "private file names",
    "source row values",
    "source row counts beyond aggregate reviewed counts",
    "amount totals from private exports",
    "partner names",
    "credentials",
    "certificates",
    "private keys",
    "full signed approvals",
    "full private contracts",
)

ALLOWED_PUBLIC_METADATA = (
    "bundle id",
    "blocked gate names",
    "private evidence location template",
    "evidence slot count",
    "missing evidence slot count",
    "approval phrase match count",
    "aggregate preflight status/counts",
    "safe public output path",
)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def private_root_is_ignored(root: Path) -> bool:
    gitignore = root / ".gitignore"
    if not gitignore.exists():
        return False
    lines = {
        line.strip()
        for line in gitignore.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }
    return bool({"/private/", "private", "private/"} & lines)


def location_exists(root: Path, location: str) -> bool:
    if not location or location.startswith("/"):
        return False
    return (root / location).is_dir()


def validation_by_id(validation: dict) -> dict[str, dict]:
    return {
        str(row.get("id") or ""): row
        for row in validation.get("bundles") or []
        if row.get("id")
    }


def runbook_by_id(runbook: dict) -> dict[str, dict]:
    return {
        str(row.get("bundle_id") or ""): row
        for row in runbook.get("steps") or []
        if row.get("bundle_id")
    }


def bundle_rows(root: Path, intake: dict, validation: dict, runbook: dict) -> list[dict]:
    validation_rows = validation_by_id(validation)
    runbook_rows = runbook_by_id(runbook)
    rows = []
    for bundle in intake.get("bundles") or []:
        bundle_id = str(bundle.get("id") or "")
        validation_row = validation_rows.get(bundle_id, {})
        runbook_row = runbook_rows.get(bundle_id, {})
        location = str(bundle.get("private_evidence_location") or "")
        rows.append({
            "bundle_id": bundle_id,
            "bundle_name": bundle.get("name", ""),
            "phase": runbook_row.get("phase", ""),
            "private_evidence_location_template": location,
            "directory_exists_now": location_exists(root, location),
            "directory_creation_command": runbook_row.get("private_directory_command", ""),
            "blocked_gates": list(bundle.get("applies_to") or []),
            "verification_gates": list(bundle.get("verification_gates") or []),
            "evidence_slot_count": len(bundle.get("required_evidence_items") or []),
            "complete_evidence_slot_count": int(validation_row.get("complete_evidence_slot_count") or 0),
            "missing_evidence_slot_count": int(validation_row.get("missing_evidence_slot_count") or 0),
            "approval_phrase_required": bool(validation_row.get("approval_phrase_required")),
            "approval_phrase_matches_required": bool(validation_row.get("approval_phrase_matches_required")),
            "ready_for_private_review": bool(validation_row.get("ready_for_private_review")),
            "regulated_approval_required": bool(bundle.get("regulated_approval_required")),
            "private_data_required": bool(bundle.get("private_data_required")),
            "allowed_public_metadata": list(ALLOWED_PUBLIC_METADATA),
            "forbidden_public_fields": list(FORBIDDEN_PUBLIC_FIELDS),
            "safe_public_output": bundle.get("safe_public_output", ""),
            "can_clear_gate_from_manifest": False,
        })
    return rows


def build_manifest(root: Path, resolution: dict, intake: dict, validation: dict, runbook: dict) -> dict:
    bundles = bundle_rows(root, intake, validation, runbook)
    blocked_gates = sorted({gate for bundle in bundles for gate in bundle["blocked_gates"]})
    private_root_ignored = private_root_is_ignored(root)
    status = "ready_for_private_workspace_handoff"
    if not private_root_ignored or len(bundles) != 3:
        status = "workspace_contract_needs_review"
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_resolution_packet_generated_at": resolution.get("generated_at", ""),
        "source_intake_template_generated_at": intake.get("generated_at", ""),
        "source_validation_generated_at": validation.get("validated_at", ""),
        "source_runbook_generated_at": runbook.get("generated_at", ""),
        "source_sync_overall": resolution.get("source_sync_overall", ""),
        "workspace_status": status,
        "summary": {
            "bundle_count": len(bundles),
            "private_location_count": len({bundle["private_evidence_location_template"] for bundle in bundles}),
            "directory_exists_count": sum(1 for bundle in bundles if bundle["directory_exists_now"]),
            "directory_missing_count": sum(1 for bundle in bundles if not bundle["directory_exists_now"]),
            "blocked_gate_count": len(blocked_gates),
            "evidence_slot_count": sum(bundle["evidence_slot_count"] for bundle in bundles),
            "complete_evidence_slot_count": sum(bundle["complete_evidence_slot_count"] for bundle in bundles),
            "missing_evidence_slot_count": sum(bundle["missing_evidence_slot_count"] for bundle in bundles),
            "ready_for_private_review_bundle_count": sum(1 for bundle in bundles if bundle["ready_for_private_review"]),
            "regulated_bundle_count": sum(1 for bundle in bundles if bundle["regulated_approval_required"]),
            "private_data_bundle_count": sum(1 for bundle in bundles if bundle["private_data_required"]),
            "private_root_gitignored": private_root_ignored,
            "allowed_public_metadata_count": len(ALLOWED_PUBLIC_METADATA),
            "forbidden_public_field_count": len(FORBIDDEN_PUBLIC_FIELDS),
            "can_clear_gate_from_manifest_count": 0,
            "production_ready": False,
        },
        "blocked_gates": blocked_gates,
        "bundles": bundles,
        "public_refresh_after_private_review": list(runbook.get("public_refresh_sequence") or []),
        "operator_rules": [
            "Use the listed private evidence locations as templates only; public artifacts may cite the template path but not filled private paths or filenames.",
            "Keep signed chart approvals, CPA/SRC review evidence, credentials, certificates, and Armosphera TB/GL exports outside public git.",
            "Record only aggregate preflight status/counts and reviewed public output paths after private review.",
            "Re-run the remaining-blocker validator, private-review runbook, production cutover rehearsal, and full sync after private evidence changes.",
        ],
        "safety": {
            "read_only": True,
            "filesystem_only": True,
            "metadata_only": True,
            "directory_templates_only": True,
            "creates_directories": False,
            "reads_private_files": False,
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


def comparable(manifest: dict) -> dict:
    result = dict(manifest or {})
    result.pop("generated_at", None)
    result.pop("source_resolution_packet_generated_at", None)
    result.pop("source_intake_template_generated_at", None)
    result.pop("source_validation_generated_at", None)
    result.pop("source_runbook_generated_at", None)
    return result


def md_escape(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def render_markdown(manifest: dict) -> str:
    summary = manifest["summary"]
    lines = [
        "# Odoo Armenia Private Evidence Workspace Manifest",
        "",
        f"Generated: `{manifest['generated_at']}`",
        f"Schema: `{manifest['schema']}`",
        f"Workspace status: `{manifest['workspace_status']}`",
        f"Source sync overall: `{manifest['source_sync_overall']}`",
        f"Bundles: `{summary['bundle_count']}`",
        f"Private locations: `{summary['private_location_count']}` (`{summary['directory_exists_count']}` existing, `{summary['directory_missing_count']}` not present)",
        f"Blocked gates: `{summary['blocked_gate_count']}`",
        f"Evidence slots: `{summary['complete_evidence_slot_count']}` complete, `{summary['missing_evidence_slot_count']}` missing, `{summary['evidence_slot_count']}` total",
        f"Private root gitignored: `{str(summary['private_root_gitignored']).lower()}`",
        f"Can clear gates from manifest: `{summary['can_clear_gate_from_manifest_count']}`",
        "",
        "## Bundle Locations",
        "",
        "| Bundle | Phase | Location Template | Exists Now | Gates | Slots Missing | Ready For Private Review |",
        "| --- | --- | --- | --- | ---: | ---: | --- |",
    ]
    for bundle in manifest["bundles"]:
        lines.append(
            f"| {md_escape(bundle['bundle_name'])} | `{md_escape(bundle['phase'])}` | "
            f"`{md_escape(bundle['private_evidence_location_template'])}` | "
            f"`{str(bundle['directory_exists_now']).lower()}` | "
            f"`{len(bundle['blocked_gates'])}` | `{bundle['missing_evidence_slot_count']}` | "
            f"`{str(bundle['ready_for_private_review']).lower()}` |"
        )
    lines.extend([
        "",
        "## Allowed Public Metadata",
        "",
    ])
    for item in ALLOWED_PUBLIC_METADATA:
        lines.append(f"- {item}")
    lines.extend([
        "",
        "## Forbidden Public Fields",
        "",
    ])
    for item in FORBIDDEN_PUBLIC_FIELDS:
        lines.append(f"- {item}")
    lines.extend([
        "",
        "## Safety",
        "",
        "- Read-only manifest over existing public evidence packets.",
        "- Does not create directories, read private files, store filled evidence, import files, connect to Odoo, create records, clear gates, approve chart/tax mappings, publish reports, post journals, call external services, or call AI models.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=Path(__file__).resolve().parents[1], type=Path)
    parser.add_argument("--resolution-json", type=Path, default=DEFAULT_RESOLUTION_JSON)
    parser.add_argument("--intake-json", type=Path, default=DEFAULT_INTAKE_JSON)
    parser.add_argument("--validation-json", type=Path, default=DEFAULT_VALIDATION_JSON)
    parser.add_argument("--runbook-json", type=Path, default=DEFAULT_RUNBOOK_JSON)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    root = args.root.resolve()
    manifest = build_manifest(
        root=root,
        resolution=read_json(args.resolution_json),
        intake=read_json(args.intake_json),
        validation=read_json(args.validation_json),
        runbook=read_json(args.runbook_json),
    )
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown = render_markdown(manifest)
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
