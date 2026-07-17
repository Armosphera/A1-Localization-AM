#!/usr/bin/env python3
"""Validate production dependency pins without fetching external sources."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

try:
    from scripts.fetch_oca import OcaSourceError, load_pins
    from scripts.validate_odoo_source_lock import (
        OdooSourceLockError,
    )
    from scripts.validate_odoo_source_lock import (
        validate as validate_odoo_source,
    )
except ModuleNotFoundError:  # Direct `python scripts/...` execution.
    from fetch_oca import OcaSourceError, load_pins
    from validate_odoo_source_lock import (
        OdooSourceLockError,
    )
    from validate_odoo_source_lock import (
        validate as validate_odoo_source,
    )

FLOATING = {"latest", "*", "x"}
DIGEST_IMAGE = re.compile(r"[a-z0-9./_-]+:[A-Za-z0-9._-]+@sha256:[0-9a-f]{64}\Z")
EXACT_PYTHON_REQUIREMENT = re.compile(r"[A-Za-z0-9_.-]+==[^\s]+\Z")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--production", action="store_true")
    arguments = parser.parse_args()
    root = Path(arguments.root).resolve()
    warnings: list[str] = []
    errors: list[str] = []

    for package in sorted((root / "mcp").glob("*/package.json")):
        data = json.loads(package.read_text(encoding="utf-8"))
        if arguments.production and not str(data.get("license", "")).strip():
            errors.append(f"{package.relative_to(root)} has no package license")
        for section in ("dependencies", "devDependencies"):
            for name, version in (data.get(section) or {}).items():
                value = str(version).strip()
                if value.lower() in FLOATING or value.startswith(("^", "~")):
                    message = (
                        f"{package.relative_to(root)} {section} {name}={value} "
                        "is not an exact production pin"
                    )
                    (errors if arguments.production else warnings).append(message)
        if arguments.production:
            lock_path = package.with_name("package-lock.json")
            try:
                lock = json.loads(lock_path.read_text(encoding="utf-8"))
                root_lock = lock["packages"][""]
            except (OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
                errors.append(f"{lock_path.relative_to(root)} is missing or invalid: {exc}")
                continue
            if lock.get("lockfileVersion") != 3:
                errors.append(f"{lock_path.relative_to(root)} must use lockfileVersion 3")
            missing_lock_licenses = sorted(
                name
                for name, record in lock.get("packages", {}).items()
                if name and isinstance(record, dict) and not record.get("license")
            )
            if missing_lock_licenses:
                errors.append(
                    f"{lock_path.relative_to(root)} has dependencies without license metadata: "
                    + ", ".join(missing_lock_licenses[:10])
                )
            for section in ("dependencies", "devDependencies"):
                expected = data.get(section) or {}
                if root_lock.get(section, {}) != expected:
                    errors.append(f"{lock_path.relative_to(root)} {section} does not match package.json")
                for name, version in expected.items():
                    resolved = lock.get("packages", {}).get(f"node_modules/{name}", {})
                    if resolved.get("version") != version or not resolved.get("integrity"):
                        errors.append(
                            f"{lock_path.relative_to(root)} does not integrity-lock {name}={version}"
                        )

    requirements = root / "requirements.txt"
    python_license_lock_path = root / "data/governance/python_dependency_license_lock.json"
    try:
        python_license_document = json.loads(python_license_lock_path.read_text(encoding="utf-8"))
        if python_license_document.get("schema_version") != 1:
            raise ValueError("unsupported schema version")
        python_license_lock = python_license_document["packages"]
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        python_license_lock = {}
        if arguments.production:
            errors.append(f"Python dependency license lock is missing or invalid: {exc}")
    if requirements.is_file():
        for raw_line in requirements.read_text(encoding="utf-8").splitlines():
            line = raw_line.split(" #", 1)[0].strip()
            if line and not line.startswith("#") and not EXACT_PYTHON_REQUIREMENT.fullmatch(line):
                message = f"requirements.txt dependency is not an exact production pin: {line}"
                (errors if arguments.production else warnings).append(message)
            elif line and not line.startswith("#") and line not in python_license_lock:
                message = f"requirements.txt dependency has no license lock: {line}"
                (errors if arguments.production else warnings).append(message)

    active_lock = root / "addons_oca/pins.yml"
    try:
        pins = load_pins(active_lock)
    except (OcaSourceError, OSError) as exc:
        errors.append(f"active OCA source lock is invalid: {exc}")
    else:
        default_modules = [
            pin["module"] for pin in pins if pin["distribution_tier"] == "default"
        ]
        if not default_modules:
            errors.append("active OCA source lock has no default modules")
        print(
            f"OCA exact source lock: {len(pins)} module(s), "
            f"{len(default_modules)} default"
        )

    matrix_path = root / "data/governance/odoo_install_matrix_v0.8.json"
    try:
        matrix = json.loads(matrix_path.read_text(encoding="utf-8"))
        runtime = matrix["optional_docker_runtime"]
    except (OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        errors.append(f"install runtime image lock is invalid: {exc}")
    else:
        compose = root / runtime.get("compose_file", "")
        try:
            compose_text = compose.read_text(encoding="utf-8")
        except OSError as exc:
            errors.append(f"install runtime compose cannot be read: {exc}")
        else:
            for key in ("odoo_image", "postgres_image"):
                image = runtime.get(key)
                if not isinstance(image, str) or not DIGEST_IMAGE.fullmatch(image):
                    errors.append(f"{key} must be tag-and-digest pinned")
                elif f"image: {image}" not in compose_text:
                    errors.append(f"{key} does not match the install compose file")
            if not str(runtime.get("postgres_image", "")).startswith("postgres:16."):
                errors.append("install certification must use the approved PostgreSQL 16 line")

    odoo_source_lock = root / "vendor/source/odoo-community-19-source.lock.json"
    if odoo_source_lock.is_file():
        try:
            source_result = validate_odoo_source(root)
        except (OdooSourceLockError, OSError) as exc:
            errors.append(f"Odoo corresponding-source lock is invalid: {exc}")
        else:
            print(
                "Odoo exact corresponding source: "
                f"{source_result['package_version']} @ {source_result['source_commit']}"
            )
    else:
        message = "Odoo corresponding-source lock is missing"
        (errors if arguments.production else warnings).append(message)

    for warning in warnings:
        print("WARN:", warning)
    for error in errors:
        print("ERROR:", error)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
