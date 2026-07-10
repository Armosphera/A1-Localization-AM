#!/usr/bin/env python3
"""Build a compact checksum manifest for RC1-critical files."""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

CRITICAL_FILES = [
    "VERSION",
    "data/governance/rc1_release_gate_matrix_v1.0.json",
    "data/governance/release_blockers_v1.0.json",
    "data/governance/odoo_json2_contract.json",
    "data/governance/tool_policy_v0.7.json",
    "data/governance/accounting_blocklist.json",
    "docs/release_gate_report_rc1.md",
    "docs/release_candidate_rc1_plan_v1.0.md",
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--output", default="data/release/rc1_checksum_manifest.json")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    files = []
    for rel in CRITICAL_FILES:
        path = root / rel
        if path.exists():
            files.append({"path": rel, "sha256": sha256(path), "size": path.stat().st_size})
    payload = {
        "schema_version": "1.0",
        "release": "1.0.0-rc1",
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "files": files,
    }
    out = root / args.output
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
