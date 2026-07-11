#!/usr/bin/env python3
"""G3 helper — scaffold a backup-drill evidence bundle from the DRILL-001/002/003 spec.

Why this script exists
======================
GAP G3 ("capture backup drill evidence") is a hands-on operator action:
it requires running ``scripts/backup.sh`` (or an equivalent) on a host
with PostgreSQL, the Odoo filestore, and the release artifact in scope,
then capturing the dry-run output and the manifest. The coder/agent
cannot perform those hands. What the coder CAN do is produce a
deterministic evidence bundle that:

1. Reads the drill spec from ``data/governance/backup_restore_drills.json``.
2. Renders the evidence form from explicit operator-supplied results using
   ``docs/backup_restore_dr_runbook.md`` ("Evidence template" section).
3. Writes the form without placeholders or hand-editing generated evidence.
4. Calls ``scripts/backup_manifest.py`` for the operator so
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
        --database-dump /var/backups/a1/db.dump \
        --filestore-archive /var/backups/a1/filestore.tgz \
        --release-artifact /var/backups/a1/a1-suite-by-odoo.zip \
        --source-backup-timestamp 2026-07-10T18:00:00Z \
        --target-host backup-vault-01 \
        --smoke-test-result pass \
        --finance-tie-out-sample private/evidence/finance-tie-out.txt \
        --legal-rag-citation-sample private/evidence/legal-rag.txt \
        --decision passed \
        --reviewer "Operations Owner"
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

DRILL_SPEC = Path("data/governance/backup_restore_drills.json")
EVIDENCE_DIR = Path("data/evidence/backup")


def load_drill_spec(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def find_drill(spec: dict, drill_id: str) -> dict:
    for d in spec.get("drills", []):
        if d.get("id") == drill_id:
            return d
    available = ", ".join(d.get("id", "?") for d in spec.get("drills", []))
    raise SystemExit(f"unknown drill id {drill_id!r}; available: {available}")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_evidence_form(
    out: Path,
    drill: dict,
    operator: str,
    source_backup_timestamp: str,
    target_host: str,
    database_dump: Path,
    filestore_archive: Path,
    release_artifact: Path,
    smoke_test_result: str,
    finance_tie_out_sample: Path,
    legal_rag_citation_sample: Path,
    decision: str,
    reviewer: str,
) -> None:
    ts = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    lines: list[str] = [
        f"# Backup drill evidence — {drill['id']} ({drill['frequency']})",
        "",
        f"Scenario: {drill['scenario']}",
        f"Required evidence items (from drill spec): {', '.join(drill['evidence'])}",
        "",
        "## Evidence form",
        "",
        f"- Drill ID: {drill['id']}",
        f"- Date/time: {ts}",
        f"- Operator: {operator}",
        f"- Source backup timestamp: {source_backup_timestamp}",
        f"- Target host: {target_host}",
        f"- Database checksum: {sha256(database_dump)}",
        f"- Filestore checksum: {sha256(filestore_archive)}",
        f"- Release artifact checksum: {sha256(release_artifact)}",
        f"- Smoke test result: {smoke_test_result}",
        f"- Finance tie-out sample: {finance_tie_out_sample}",
        f"- Legal RAG citation sample: {legal_rag_citation_sample}",
        f"- Decision: {decision}",
        f"- Reviewer: {reviewer}",
        "",
    ]
    out.write_text("\n".join(lines), encoding="utf-8")


def write_manifest(
    root: Path,
    out: Path,
    site: str,
    release: str,
    components: list[Path],
) -> int:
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
    rc = subprocess.call(cmd, cwd=root)
    if rc != 0:
        print(f"backup_manifest.py exited {rc} — no usable evidence was produced", file=sys.stderr)
    return rc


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
    parser.add_argument("--database-dump", required=True)
    parser.add_argument("--filestore-archive", required=True)
    parser.add_argument("--release-artifact", required=True)
    parser.add_argument("--source-backup-timestamp", required=True)
    parser.add_argument("--target-host", required=True)
    parser.add_argument("--smoke-test-result", required=True, choices=["pass", "fail"])
    parser.add_argument("--finance-tie-out-sample", required=True)
    parser.add_argument("--legal-rag-citation-sample", required=True)
    parser.add_argument("--decision", required=True, choices=["passed", "failed"])
    parser.add_argument("--reviewer", required=True)
    parser.add_argument(
        "--component",
        action="append",
        default=[],
        help="additional component file to include in backup_manifest.json (repeatable)",
    )
    parser.add_argument(
        "--out-dir",
        help="output dir (default: data/evidence/backup/<drill-id>_<YYYYMMDD-HHMMSS>)",
    )
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    spec = load_drill_spec(root / DRILL_SPEC)
    drill = find_drill(spec, args.drill_id)

    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    out_dir = (
        (Path(args.out_dir).resolve() if Path(args.out_dir).is_absolute() else (root / args.out_dir).resolve())
        if args.out_dir
        else (root / EVIDENCE_DIR / f"{args.drill_id}_{ts}").resolve()
    )
    required_paths = [
        Path(args.database_dump),
        Path(args.filestore_archive),
        Path(args.release_artifact),
        Path(args.finance_tie_out_sample),
        Path(args.legal_rag_citation_sample),
    ]
    extra_components = [
        path.resolve() if path.is_absolute() else (root / path).resolve()
        for path in map(Path, args.component)
    ]
    resolved_required = [path.resolve() if path.is_absolute() else (root / path).resolve() for path in required_paths]
    database_dump, filestore_archive, release_artifact, finance_sample, legal_sample = resolved_required
    components_paths = resolved_required[:3] + extra_components
    missing_files = [str(path) for path in [*components_paths, finance_sample, legal_sample] if not path.is_file()]
    if missing_files:
        print(f"cannot capture backup evidence: missing files: {missing_files}", file=sys.stderr)
        return 2
    if args.decision == "passed" and args.smoke_test_result != "pass":
        print("cannot record a passed backup drill when the smoke test failed", file=sys.stderr)
        return 2

    out_dir.mkdir(parents=True, exist_ok=True)

    form_path = out_dir / "drill_evidence_form.md"
    write_evidence_form(
        form_path,
        drill,
        args.operator,
        args.source_backup_timestamp,
        args.target_host,
        database_dump,
        filestore_archive,
        release_artifact,
        args.smoke_test_result,
        finance_sample,
        legal_sample,
        args.decision,
        args.reviewer,
    )
    print(f"wrote {form_path}")

    manifest_path = out_dir / "backup_manifest.json"
    rc = write_manifest(root, manifest_path, args.site, args.release, components_paths)
    if rc != 0:
        return rc
    print(f"wrote {manifest_path}")

    print(
        "\nnext steps (operator):\n"
        f"  1. run the drill: {drill['scenario']}\n"
        f"  2. review {form_path}; regenerate it with corrected arguments if needed\n"
        f"  3. attach both generated files to docs/release_gate_report_rc1.md GATE-011\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
