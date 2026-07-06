#!/usr/bin/env python3
"""Bootstrap and report empty private evidence drop zones for Odoo Armenia.

The default mode is read-only: it checks the private evidence location
templates from the manifest and writes public metadata only. With
``--create-directories`` it creates the empty git-ignored directories named by
the manifest, but still does not read private files, store private file names,
store evidence, import data, approve anything, or clear gates.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = "odoo_armenia_private_evidence_workspace_bootstrap.v1"
DEFAULT_MANIFEST_JSON = Path("docs/odoo-armenia-private-evidence-workspace-manifest-latest.json")


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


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


def safe_private_directory(root: Path, location: str) -> tuple[bool, Path | None]:
    if not location or location.startswith("/"):
        return False, None
    if ".." in Path(location).parts:
        return False, None
    private_root = (root / "private").resolve()
    target = (root / location.rstrip("/")).resolve()
    try:
        target.relative_to(private_root)
    except ValueError:
        return False, None
    return True, target


def target_rows(root: Path, manifest: dict) -> list[dict]:
    rows = []
    for bundle in manifest.get("bundles") or []:
        location = str(bundle.get("private_evidence_location_template") or "")
        safe, target = safe_private_directory(root, location)
        rows.append({
            "bundle_id": bundle.get("bundle_id", ""),
            "bundle_name": bundle.get("bundle_name", ""),
            "phase": bundle.get("phase", ""),
            "private_evidence_location_template": location,
            "safe_private_directory_template": safe,
            "directory_exists_now": bool(target and target.is_dir()),
            "directory_creation_command": bundle.get("directory_creation_command", ""),
            "blocked_gates": list(bundle.get("blocked_gates") or []),
            "evidence_slot_count": int(bundle.get("evidence_slot_count") or 0),
            "missing_evidence_slot_count": int(bundle.get("missing_evidence_slot_count") or 0),
            "ready_for_private_review": bool(bundle.get("ready_for_private_review")),
            "can_clear_gate_from_bootstrap": False,
        })
    return rows


def create_directories(root: Path, manifest: dict) -> int:
    created = 0
    for bundle in manifest.get("bundles") or []:
        location = str(bundle.get("private_evidence_location_template") or "")
        safe, target = safe_private_directory(root, location)
        if not safe or target is None:
            raise ValueError(f"unsafe private evidence location template: {location!r}")
        existed = target.is_dir()
        target.mkdir(parents=True, exist_ok=True)
        if not existed:
            created += 1
    return created


def build_bootstrap(root: Path, manifest: dict) -> dict:
    targets = target_rows(root, manifest)
    private_root_ignored = private_root_is_ignored(root)
    safe_target_count = sum(1 for row in targets if row["safe_private_directory_template"])
    existing_count = sum(1 for row in targets if row["directory_exists_now"])
    missing_count = len(targets) - existing_count
    status = "ready_for_operator_upload"
    if not private_root_ignored or safe_target_count != len(targets):
        status = "workspace_contract_needs_review"
    elif missing_count:
        status = "waiting_for_directory_bootstrap"
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": _now(),
        "source_manifest_generated_at": manifest.get("generated_at", ""),
        "source_manifest_status": manifest.get("workspace_status", ""),
        "bootstrap_status": status,
        "summary": {
            "target_directory_count": len(targets),
            "safe_target_directory_count": safe_target_count,
            "existing_directory_count": existing_count,
            "missing_directory_count": missing_count,
            "blocked_gate_count": len({gate for row in targets for gate in row["blocked_gates"]}),
            "evidence_slot_count": sum(row["evidence_slot_count"] for row in targets),
            "missing_evidence_slot_count": sum(row["missing_evidence_slot_count"] for row in targets),
            "ready_for_private_review_bundle_count": sum(1 for row in targets if row["ready_for_private_review"]),
            "private_root_gitignored": private_root_ignored,
            "can_clear_gate_from_bootstrap_count": 0,
            "production_ready": False,
        },
        "targets": targets,
        "operator_next_steps": [
            "Place signed chart approval evidence only in the accountant chart private drop zone.",
            "Place CPA/SRC tax, e-invoice, credential-custody, and HayHashvapah contract evidence only in the CPA/SRC private drop zone.",
            "Place the current Armosphera LLC canonical trial-balance and general-ledger exports only in the Armosphera TB/GL private drop zone.",
            "After evidence is present, run the private preflight/review commands from the private-review runbook and regenerate public aggregate receipts.",
        ],
        "safety": {
            "filesystem_only": True,
            "metadata_only": True,
            "public_report_only": True,
            "default_mode_read_only": True,
            "creates_empty_directories_only_with_flag": True,
            "creates_directories_by_default": False,
            "creates_files": False,
            "reads_private_files": False,
            "lists_private_file_names": False,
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


def comparable(report: dict) -> dict:
    result = dict(report or {})
    result.pop("generated_at", None)
    result.pop("source_manifest_generated_at", None)
    return result


def md_escape(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def render_markdown(report: dict) -> str:
    summary = report["summary"]
    lines = [
        "# Odoo Armenia Private Evidence Workspace Bootstrap",
        "",
        f"Generated: `{report['generated_at']}`",
        f"Schema: `{report['schema']}`",
        f"Source manifest status: `{report['source_manifest_status']}`",
        f"Bootstrap status: `{report['bootstrap_status']}`",
        f"Target directories: `{summary['existing_directory_count']}` existing, `{summary['missing_directory_count']}` missing, `{summary['target_directory_count']}` total",
        f"Private root gitignored: `{str(summary['private_root_gitignored']).lower()}`",
        f"Blocked gates represented: `{summary['blocked_gate_count']}`",
        f"Evidence slots still missing: `{summary['missing_evidence_slot_count']}` / `{summary['evidence_slot_count']}`",
        f"Can clear gates from bootstrap: `{summary['can_clear_gate_from_bootstrap_count']}`",
        "",
        "## Drop Zones",
        "",
        "| Bundle | Phase | Location Template | Safe | Exists Now | Gates | Missing Slots |",
        "| --- | --- | --- | --- | --- | ---: | ---: |",
    ]
    for target in report["targets"]:
        lines.append(
            f"| {md_escape(target['bundle_name'])} | `{md_escape(target['phase'])}` | "
            f"`{md_escape(target['private_evidence_location_template'])}` | "
            f"`{str(target['safe_private_directory_template']).lower()}` | "
            f"`{str(target['directory_exists_now']).lower()}` | "
            f"`{len(target['blocked_gates'])}` | `{target['missing_evidence_slot_count']}` |"
        )
    lines.extend([
        "",
        "## Operator Next Steps",
        "",
    ])
    for step in report["operator_next_steps"]:
        lines.append(f"- {step}")
    lines.extend([
        "",
        "## Safety",
        "",
        "- Default reporting mode is read-only and public-metadata only.",
        "- `--create-directories` creates only empty directories under the git-ignored `private/` root.",
        "- Does not create files, read private files, list private file names, store filled evidence, import files, connect to Odoo, create records, clear gates, approve chart/tax mappings, publish reports, post journals, call external services, or call AI models.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--manifest-json", type=Path, default=DEFAULT_MANIFEST_JSON)
    parser.add_argument("--create-directories", action="store_true")
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    root = args.root.resolve()
    manifest_path = args.manifest_json
    if not manifest_path.is_absolute():
        manifest_path = root / manifest_path
    manifest = read_json(manifest_path)

    if args.create_directories:
        create_directories(root, manifest)

    report = build_bootstrap(root, manifest)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown = render_markdown(report)
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
