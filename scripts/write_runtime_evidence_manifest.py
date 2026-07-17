#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

A1_MODULES = [
    "a1_l10n_am",
    "a1_base_branding",
    "a1_hy_translation_pack",
    "a1_l10n_am_coa_reference",
    "a1_armsoft_import",
    "a1_finance_reporting_readonly",
    "a1_legacy_bridge",
    "a1_security_lockdown",
]


def load_parse(evidence_dir: Path) -> dict:
    path = evidence_dir / "runtime_log_parse.json"
    if not path.exists():
        return {"ok": False, "a1_modules_seen": [], "post_install_tests_seen": [], "blocked_patterns_seen": ["missing parse file"]}
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Write A1 Odoo runtime UAT evidence manifest")
    parser.add_argument("--root", default=".")
    parser.add_argument("--evidence-dir", required=True)
    parser.add_argument("--exit-code", type=int, default=0)
    parser.add_argument("--release", default="v0.9-runtime-uat")
    args = parser.parse_args()
    evidence_dir = Path(args.evidence_dir).resolve()
    evidence_dir.mkdir(parents=True, exist_ok=True)
    parsed = load_parse(evidence_dir)
    modules_seen = set(parsed.get("a1_modules_seen", []))
    tests_seen = parsed.get("post_install_tests_seen", [])
    manifest = {
        "schema_version": "0.9",
        "product": "A1 Suite, built on Odoo Community 19",
        "release": args.release,
        "run_mode": "docker",
        "odoo_image": "odoo:19",
        "postgres_image": "postgres:15",
        "database": "a1_runtime_uat",
        "legacy_live_connection": False,
        "real_credentials_present": False,
        "accounting_write_enabled": False,
        "enterprise_code_present": False,
        "exit_code": args.exit_code,
        "artifacts": [
            {"path": "docker-compose.full.log", "kind": "log"},
            {"path": "runtime_log_parse.json", "kind": "json"},
        ],
        "checks": {
            "runtime_log_parse_ok": bool(parsed.get("ok")),
            "all_a1_modules_seen": all(module in modules_seen for module in A1_MODULES),
            "post_install_tests_seen": bool(tests_seen),
            "no_blocked_runtime_behaviors": not bool(parsed.get("blocked_patterns_seen")),
        },
    }
    (evidence_dir / "runtime_evidence_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(evidence_dir / "runtime_evidence_manifest.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
