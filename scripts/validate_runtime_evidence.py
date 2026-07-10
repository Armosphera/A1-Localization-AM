#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REQUIRED_TOP_LEVEL = {
    "schema_version",
    "product",
    "release",
    "run_mode",
    "odoo_image",
    "postgres_image",
    "database",
    "legacy_live_connection",
    "real_credentials_present",
    "accounting_write_enabled",
    "enterprise_code_present",
    "exit_code",
    "artifacts",
    "checks",
}
FAIL_TRUE = ["legacy_live_connection", "real_credentials_present", "accounting_write_enabled", "enterprise_code_present"]
REQUIRED_CHECKS = ["runtime_log_parse_ok", "all_a1_modules_seen", "post_install_tests_seen", "no_blocked_runtime_behaviors"]


def validate(path: Path) -> list[str]:
    errors: list[str] = []
    data = json.loads(path.read_text(encoding="utf-8"))
    missing = REQUIRED_TOP_LEVEL - set(data)
    if missing:
        errors.append(f"missing top-level fields: {sorted(missing)}")
    if data.get("schema_version") != "0.9":
        errors.append("schema_version must be 0.9")
    if data.get("odoo_image") != "odoo:19":
        errors.append("odoo_image must be odoo:19 for v0.9 runtime UAT")
    if not str(data.get("postgres_image", "")).startswith("postgres:"):
        errors.append("postgres_image must be explicit")
    for key in FAIL_TRUE:
        if data.get(key) is not False:
            errors.append(f"{key} must be false")
    if int(data.get("exit_code", 1)) != 0:
        errors.append("runtime exit_code must be 0")
    checks = data.get("checks", {})
    for key in REQUIRED_CHECKS:
        if checks.get(key) is not True:
            errors.append(f"checks.{key} must be true")
    base = path.parent
    for artifact in data.get("artifacts", []):
        artifact_path = base / artifact.get("path", "")
        if not artifact_path.exists():
            errors.append(f"missing artifact: {artifact_path}")
    # Validate parse artifact if present.
    parse_file = base / "runtime_log_parse.json"
    if parse_file.exists():
        parsed = json.loads(parse_file.read_text(encoding="utf-8"))
        if not parsed.get("ok"):
            errors.append("runtime_log_parse.json is not OK")
        if parsed.get("error_count", 0) != 0:
            errors.append("runtime log contains errors")
        if parsed.get("blocked_patterns_seen"):
            errors.append("runtime log contains blocked patterns")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate A1 Odoo runtime UAT evidence manifest")
    parser.add_argument("manifest")
    args = parser.parse_args(argv)
    errors = validate(Path(args.manifest))
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 2
    print("A1 runtime evidence manifest OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
