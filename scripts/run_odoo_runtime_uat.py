#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


def run(cmd: list[str], cwd: Path, stdout_path: Path | None = None, stderr_path: Path | None = None) -> int:
    print("+", " ".join(cmd))
    stdout = stdout_path.open("w", encoding="utf-8") if stdout_path else None
    stderr = stderr_path.open("w", encoding="utf-8") if stderr_path else None
    try:
        return subprocess.call(cmd, cwd=str(cwd), stdout=stdout, stderr=stderr)
    finally:
        if stdout:
            stdout.close()
        if stderr:
            stderr.close()


def dry_run(root: Path, evidence_dir: Path) -> int:
    evidence_dir.mkdir(parents=True, exist_ok=True)
    plan = {
        "schema_version": "0.9",
        "mode": "dry-run",
        "compose_file": "packaging/odoo_runtime_uat/docker-compose.runtime-uat.yml",
        "actions": [
            "verify Docker availability",
            "start disposable postgres:15 and odoo:19 services",
            "install all A1 modules using --stop-after-init",
            "execute post-install tests tagged a1_install",
            "collect Docker logs",
            "parse runtime logs",
            "write and validate runtime evidence manifest",
            "destroy disposable Docker volumes unless kept explicitly",
        ],
        "guards": [
            "no legacy ERP live connection",
            "no real credentials",
            "no Enterprise addon path",
            "no accounting write enablement",
        ],
    }
    (evidence_dir / "runtime_uat_dry_run_plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    print(evidence_dir / "runtime_uat_dry_run_plan.json")
    return 0


def docker_run(root: Path, evidence_dir: Path, keep_volumes: bool) -> int:
    docker = shutil.which("docker")
    if not docker:
        print("Docker is not available. Use --mode dry-run or run on a Docker-enabled dev host.", file=sys.stderr)
        return 2
    compose_file = root / "packaging/odoo_runtime_uat/docker-compose.runtime-uat.yml"
    if not compose_file.exists():
        print(f"Missing compose file: {compose_file}", file=sys.stderr)
        return 2
    evidence_dir.mkdir(parents=True, exist_ok=True)
    stdout_path = evidence_dir / "docker-compose.stdout.log"
    stderr_path = evidence_dir / "docker-compose.stderr.log"
    code = 130
    try:
        code = run(
            [docker, "compose", "-f", str(compose_file), "up", "--abort-on-container-exit", "--exit-code-from", "odoo-runtime-uat", "odoo-runtime-uat"],
            root,
            stdout_path=stdout_path,
            stderr_path=stderr_path,
        )
        run([docker, "compose", "-f", str(compose_file), "logs", "--no-color"], root, stdout_path=evidence_dir / "docker-compose.full.log")
        subprocess.call([sys.executable, "scripts/parse_odoo_runtime_logs.py", str(evidence_dir / "docker-compose.full.log"), "--json-out", str(evidence_dir / "runtime_log_parse.json")], cwd=str(root))
        subprocess.call([sys.executable, "scripts/write_runtime_evidence_manifest.py", "--root", str(root), "--evidence-dir", str(evidence_dir), "--exit-code", str(code)], cwd=str(root))
        manifest = evidence_dir / "runtime_evidence_manifest.json"
        if manifest.exists():
            subprocess.call([sys.executable, "scripts/validate_runtime_evidence.py", str(manifest)], cwd=str(root))
        return code
    finally:
        if not keep_volumes:
            run([docker, "compose", "-f", str(compose_file), "down", "-v"], root)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="A1 Suite, built on Odoo Community 19 - v0.9 runtime UAT harness"
    )
    parser.add_argument("--root", default=".")
    parser.add_argument("--mode", choices=["dry-run", "docker"], default="dry-run")
    parser.add_argument("--evidence-dir", default="data/evidence/runtime/dry-run")
    parser.add_argument("--keep-docker-volumes", action="store_true")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    evidence_dir = (root / args.evidence_dir).resolve() if not Path(args.evidence_dir).is_absolute() else Path(args.evidence_dir).resolve()
    if args.mode == "dry-run":
        return dry_run(root, evidence_dir)
    return docker_run(root, evidence_dir, keep_volumes=args.keep_docker_volumes)


if __name__ == "__main__":
    raise SystemExit(main())
