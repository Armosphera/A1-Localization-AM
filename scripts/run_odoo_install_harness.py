#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


def run(cmd: list[str], cwd: Path) -> int:
    print("+", " ".join(cmd))
    return subprocess.call(cmd, cwd=str(cwd))


def main() -> int:
    parser = argparse.ArgumentParser(description="A1 Suite by Odoo v0.8 module install harness")
    parser.add_argument("--root", default=".")
    parser.add_argument("--mode", choices=["static", "docker"], default="static")
    parser.add_argument("--keep-docker-volumes", action="store_true")
    args = parser.parse_args()
    root = Path(args.root).resolve()

    if args.mode == "static":
        return run([sys.executable, "scripts/static_odoo_addon_lint.py", "--root", str(root)], root)

    # Docker mode is intentionally opt-in because it creates a disposable Odoo database.
    docker = shutil.which("docker")
    if not docker:
        print("Docker is not available. Run --mode static or install Docker on the local dev host.", file=sys.stderr)
        return 2
    compose_file = root / "packaging/odoo_install_test/docker-compose.install-test.yml"
    if not compose_file.exists():
        print(f"Missing compose file: {compose_file}", file=sys.stderr)
        return 2
    code = run([docker, "compose", "-f", str(compose_file), "up", "--abort-on-container-exit", "--exit-code-from", "odoo-install", "odoo-install"], root)
    if not args.keep_docker_volumes:
        run([docker, "compose", "-f", str(compose_file), "down", "-v"], root)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
