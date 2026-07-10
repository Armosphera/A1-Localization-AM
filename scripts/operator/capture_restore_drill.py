#!/usr/bin/env python3
"""G4 helper — scaffold a restore-drill evidence bundle that points to a restore_manifest.json.

Why this script exists
======================
GAP G4 ("capture restore drill evidence") is a hands-on operator action:
the operator must perform DRILL-001 / DRILL-002 from
``data/governance/backup_restore_drills.json`` against an isolated
restore host, then capture
``data/evidence/runtime/<run>/restore_manifest.json``. The coder/agent
cannot perform those hands. What the coder CAN do is produce a
deterministic scaffold that:

1. Asks for the source run dir (typically a backup-drill evidence dir).
2. Creates ``data/evidence/runtime/<run>/restore_manifest.json`` with the
   expected fields (timestamp, operator, source manifest, target host,
   smoke-test result) — the operator only has to edit the values.
3. Writes a matching ``restore_evidence_form.md`` with the 11 evidence
   lines from ``docs/backup_restore_dr_runbook.md`` §"Restore drill
   procedure".
4. Optionally creates an evidence dir under
   ``data/evidence/runtime/<run>/restore/`` for the operator to copy
   ``psql`` output / ``pg_restore`` logs / Odoo startup logs.

The output of this script is the artifact the operator attaches to
RC1-GATE-011 and references in the go/no-go decision record's
"restore drill evidence attached" condition.

Usage
=====

::
    python3 scripts/operator/capture_restore_drill.py \\
        --source-manifest data/evidence/backup/DRILL-001_20260710-120000/backup_manifest.json \\
        --target-host pilot-restore-01 \\
        --operator "Sam Stepanyan" \\
        --run-name 20260710_a1_restore_drill
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

EVIDENCE_ROOT = Path("data/evidence/runtime")
RESTORE_STEPS = [
    "Provision isolated restore host or VM.",
    "Install the same A1 release artifact.",
    "Restore PostgreSQL database.",
    "Restore filestore.",
    "Restore Legal RAG store if used.",
    "Start Odoo.",
    "Open a sample ERP screen.",
    "Open a sample imported finance report.",
    "Run a Legal RAG fixture query.",
    "Run `bash scripts/test.sh`.",
    "Record evidence and sign the drill.",
]


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def write_form(out: Path, run_name: str, target_host: str, operator: str) -> None:
    lines: list[str] = [
        f"# Restore drill evidence — {run_name}",
        "",
        "Procedure (from docs/backup_restore_dr_runbook.md §Restore drill procedure):",
        "",
    ]
    for i, step in enumerate(RESTORE_STEPS, start=1):
        lines.append(f"{i}. {step}")
    lines.extend(
        [
            "",
            "## Evidence captured",
            "",
            f"- Date/time: {now_iso()}",
            f"- Operator: {operator}",
            f"- Target host: {target_host}",
            f"- Source manifest: <path to backup_manifest.json>",
            f"- Database restored (psql/pg_restore exit code): <code>",
            f"- Filestore restored (checksum match): <yes/no>",
            f"- Odoo startup log: <path>",
            f"- Finance tie-out sample: <path>",
            f"- Legal RAG citation sample: <path>",
            f"- scripts/test.sh result: pass / fail",
            f"- Reviewer: <name>",
            f"- Decision: passed / failed",
            "",
        ]
    )
    out.write_text("\n".join(lines), encoding="utf-8")


def write_manifest(
    out: Path,
    run_name: str,
    target_host: str,
    operator: str,
    source_manifest: Path,
) -> None:
    payload = {
        "schema_version": "1.0",
        "kind": "restore_manifest",
        "release": "1.0.0-rc1",
        "run_name": run_name,
        "target_host": target_host,
        "operator": operator,
        "generated_at": now_iso(),
        "source_manifest": str(source_manifest),
        "restore_steps": RESTORE_STEPS,
        "smoke_test": {
            "command": "bash scripts/test.sh",
            "result": "<pass/fail — operator fills in>",
        },
        "decision": "<passed/failed — operator fills in>",
        "reviewer": "<name>",
        "notes": "<operator notes>",
    }
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=".")
    parser.add_argument("--source-manifest", required=True, help="path to backup_manifest.json")
    parser.add_argument("--target-host", required=True)
    parser.add_argument("--operator", required=True)
    parser.add_argument(
        "--run-name",
        default=None,
        help="run dir name (default: <UTC date>_a1_restore_drill)",
    )
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    source_manifest = Path(args.source_manifest).resolve()
    if not source_manifest.exists():
        print(f"source manifest not found: {source_manifest}", file=sys.stderr)
        return 2

    run_name = args.run_name or datetime.now(timezone.utc).strftime("%Y%m%d") + "_a1_restore_drill"
    run_dir = root / EVIDENCE_ROOT / run_name
    run_dir.mkdir(parents=True, exist_ok=True)

    manifest_path = run_dir / "restore_manifest.json"
    write_manifest(manifest_path, run_name, args.target_host, args.operator, source_manifest)
    print(f"wrote {manifest_path}")

    form_path = run_dir / "restore_evidence_form.md"
    write_form(form_path, run_name, args.target_host, args.operator)
    print(f"wrote {form_path}")

    print(
        "\nnext steps (operator):\n"
        f"  1. perform the restore drill against {args.target_host}\n"
        f"  2. edit {form_path} with the captured checksums and timestamps\n"
        f"  3. open {manifest_path} and replace <placeholders>\n"
        f"  4. attach both files to docs/release_gate_report_rc1.md GATE-011\n"
        f"  5. confirm go/no-go decision record references this manifest path\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
