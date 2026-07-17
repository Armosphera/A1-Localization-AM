#!/usr/bin/env python3
"""Assemble an allowlisted addon view for the exact default product graph."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

import yaml


MARKER = ".a1_default_addons_layer"


class AddonAssemblyError(RuntimeError):
    """Raised when the default addon layer cannot be assembled safely."""


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_default_modules(root: Path) -> tuple[list[str], list[str]]:
    matrix_path = root / "data/governance/odoo_install_matrix_v0.8.json"
    try:
        matrix = json.loads(matrix_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise AddonAssemblyError(f"cannot read install matrix: {exc}") from exc
    phases = matrix.get("install_phases")
    if not isinstance(phases, list) or not phases:
        raise AddonAssemblyError("install matrix has no install_phases")
    a1_modules: list[str] = []
    for index, phase in enumerate(phases):
        modules = phase.get("modules") if isinstance(phase, dict) else None
        if not isinstance(modules, list) or not all(isinstance(item, str) for item in modules):
            raise AddonAssemblyError(f"install_phases[{index}] has invalid modules")
        a1_modules.extend(modules)
    if len(a1_modules) != len(set(a1_modules)):
        raise AddonAssemblyError("install matrix contains duplicate A1 modules")

    pins_path = root / "addons_oca/pins.yml"
    try:
        pins = yaml.safe_load(pins_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise AddonAssemblyError(f"cannot read OCA source lock: {exc}") from exc
    certified = pins.get("certified_modules") if isinstance(pins, dict) else None
    if not isinstance(certified, list) or not certified:
        raise AddonAssemblyError("OCA source lock has no certified_modules")
    oca_modules = sorted(
        pin["module"]
        for pin in certified
        if isinstance(pin, dict) and pin.get("distribution_tier") == "default"
    )
    if not oca_modules or len(oca_modules) != len(set(oca_modules)):
        raise AddonAssemblyError("OCA default module list is empty or duplicated")
    return a1_modules, oca_modules


def _validate_output(root: Path, output: Path) -> None:
    expected_parent = (root / "i18n/.export").resolve()
    try:
        output.relative_to(expected_parent)
    except ValueError as exc:
        raise AddonAssemblyError(f"output must be below {expected_parent}") from exc
    if output == expected_parent or output.is_symlink():
        raise AddonAssemblyError(f"unsafe addon-layer output: {output}")
    if output.exists() and not output.is_dir():
        raise AddonAssemblyError("addon-layer output is not a directory")
    if output.exists() and any(output.iterdir()) and not (output / MARKER).is_file():
        raise AddonAssemblyError(f"refusing to replace unmarked directory {output}")


def _copy_modules(source_root: Path, destination_root: Path, modules: list[str]) -> list[dict[str, str]]:
    records: list[dict[str, str]] = []
    destination_root.mkdir(parents=True, exist_ok=True)
    for module in modules:
        source = source_root / module
        manifest = source / "__manifest__.py"
        if not manifest.is_file() or source.is_symlink():
            raise AddonAssemblyError(f"{module}: exact source module is missing or unsafe")
        destination = destination_root / module
        shutil.copytree(
            source,
            destination,
            symlinks=False,
            ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc", "*.pyo"),
        )
        copied_manifest = destination / "__manifest__.py"
        if _sha256(copied_manifest) != _sha256(manifest):
            raise AddonAssemblyError(f"{module}: copied manifest hash mismatch")
        records.append(
            {
                "module": module,
                "manifest_sha256": _sha256(manifest),
            }
        )
    return records


def assemble(root: Path, output: Path) -> dict[str, object]:
    root = root.resolve()
    output = output.resolve()
    _validate_output(root, output)
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)
    (output / MARKER).write_text("A1 Suite default addon layer\n", encoding="utf-8")

    a1_modules, oca_modules = _load_default_modules(root)
    a1_records = _copy_modules(root / "addons_a1", output / "a1", a1_modules)
    oca_records = _copy_modules(root / "addons_oca", output / "oca", oca_modules)
    manifest = {
        "schema_version": 1,
        "a1_modules": a1_records,
        "oca_modules": oca_records,
        "excluded_distribution_tiers": ["optional", "held"],
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = assemble(args.root, args.output)
    except (OSError, ValueError, AddonAssemblyError) as exc:
        print(f"[default-addons] FAIL {exc}", file=sys.stderr)
        return 2
    print(
        f"[default-addons] PASS a1={len(result['a1_modules'])} "
        f"oca={len(result['oca_modules'])} optional_held=excluded"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
