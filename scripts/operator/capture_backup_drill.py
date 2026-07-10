#!/usr/bin/env python3
"""G3 helper — scaffold a backup-drill evidence bundle from the DRILL-001/002/003 spec.

Why this script exists
======================
GAP G3 ("capture backup drill evidence") is a hands-on operator action:
it requires running ``scripts/backup.sh`` (or an equivalent) on a host
with PostgreSQL, the Odoo filestore, and the release artifact in scope,
then capturing the dry-run output and the manifest. The coder/agent
cannot perform those hands. What the coder CAN do is produce a
deterministic scaffold that:

1. Reads the drill spec from ``data/governance/backup_restore_drills.json``.
2. Pre-fills the evidence template from
   ``docs/backup_restore_dr_runbook.md`` ("Evidence template" section).
3. Writes a JSON manifest that the operator only has to hand-edit with
   real timestamps, host names, and checksums once the drill runs.
4. Optionally calls ``scripts/backup_manifest.py`` for the operator so
   the bundle has a real machine-generated manifest alongside the
   human-filled one.

The operator never has to remember the template fields — the script
spells them out and writes them in the correct evidence location.

Usage
=====

::

    python3 scripts/operator/capture_backup_drill.py \\
        --drill-id DRILL-001 \\
        --operator "Sam Stepanyan" \\
        --site pilot-uam-01 \\
        --release 1.0.0-rc1 \\
        --components /var/backups/a1/db.dump /var/backups/a1/filestore.tgz
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

DRILL_SPEC = Path("data/governance/backup_restore_drills.json")
EVIDENCE_DIR = Path("data/evidence/backup")
EVIDENCE_TEMPLATE_FIELDS = [
    "Drill ID",
    "Date/time",
    "Operator",
    "Source backup timestamp",
    "Target host",
    "Database checksum",
    "Filestore checksum",
    "Release artifact checksum",
    "Smoke test result",
    "Finance tie-out sample",
    "Legal RAG citation sample",
    "Decision",
    "Reviewer",
]


def load_drill_spec() -> dict:
    return json.loads(DRILL_SPEC.read_text(encoding="utf-8"))


def find_drill(spec: dict, drill_id: str) -> dict:
    for d in spec.get("drills", []):
        if d.get("id") == drill_id:
            return d
    available = ", ".join(d.get("id", "?") for d in spec.get("drills", []))
    raise SystemExit(f"unknown drill id {drill_id!r}; available: {available}")


def write_template(out: Path, drill: dict, operator: str, site: str, release: str) -> None:
    ts = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    lines: list[str] = [
        f"# Backup drill evidence — {drill['id']} ({drill['frequency']})",
        "",
        f"Scenario: {drill['scenario']}",
        f"Required evidence items (from drill spec): {', '.join(drill['evidence'])}",
        "",
        "## Evidence form (operator fills in)",
        "",
    ]
    for field in EVIDENCE_TEMPLATE_FIELDS:
        if field == "Drill ID":
            value = drill["id"]
        elif field == "Date/time":
            value = ts
        elif field == "Operator":
            value = operator
        elif field == "Reviewer":
            value = "<reviewer name>"
        elif field == "Smoke test result":
            value = "pass / fail — fill in after `bash scripts/test.sh`"
        elif field == "Decision":
            value = "passed / failed"
        else:
            value = "<fill in>"
        lines.append(f"- {field}: {value}")
    lines.append("")
    out.write_text("\n".join(lines), encoding="utf-8")


def write_manifest(
    out: Path,
    drill: dict,
    operator: str,
    site: str,
    release: str,
    components: list[Path],
) -> None:
    cmd: list[str] = [
        sys.executable,
        "scripts/backup_manifest.py",
        "--site",
        site,
        "--release",
        release,
        "--out",
        str(out),
    ]
    for c in components:
        cmd.extend(["--component", str(c.resolve())])
    print("+", " ".join(cmd))
    rc = subprocess.call(cmd)
    if rc != 0:
        print(f"backup_manifest.py exited {rc} — manifest may be incomplete", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=".")
    parser.add_argument(
        "--drill-id",
        default="DRILL-001",
        help="drill id from data/governance/backup_restore_drills.json (default: DRILL-001)",
    )
    parser.add_argument("--operator", required=True)
    parser.add_argument("--site", required=True, help="e.g. pilot-uam-01")
    parser.add_argument("--release", required=True, help="e.g. 1.0.0-rc1")
    parser.add_argument(
        "--components",
        nargs="*",
        default=[],
        help="component file paths to checksum (db dump, filestore archive, release zip, etc.)",
    )
    parser.add_argument(
        "--out-dir",
        help="output dir (default: data/evidence/backup/<drill-id>_<YYYYMMDD-HHMMSS>)",
    )
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    spec = load_drill_spec()
    drill = find_drill(spec, args.drill_id)

    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    out_dir = (
        Path(args.out_dir).resolve()
        if args.out_dir
        else (root / EVIDENCE_DIR / f"{args.drill_id}_{ts}").resolve()
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    template_path = out_dir / "drill_evidence_form.md"
    write_template(template_path, drill, args.operator, args.site, args.release)
    print(f"wrote {template_path}")

    manifest_path = out_dir / "backup_manifest.json"
    components_paths = [Path(c) for c in args.components]
    write_manifest(manifest_path, drill, args.operator, args.site, args.release, components_paths)
    print(f"wrote {manifest_path}")

    print(
        "\nnext steps (operator):\n"
        f"  1. run the drill: {drill['scenario']}\n"
        f"  2. open {template_path} and fill in the bracketed fields\n"
        f"  3. attach both files to docs/release_gate_report_rc1.md GATE-011\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
