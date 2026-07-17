#!/usr/bin/env python3
"""Offline static checks for A1/Odoo addon install readiness.

This script intentionally does not import Odoo. It validates the packaging contract
that should be true before running a real Odoo registry install test.
"""
from __future__ import annotations

import argparse
import ast
import csv
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REQUIRED_MANIFEST_KEYS = {"name", "version", "license", "depends", "data", "installable"}
ALLOWED_LICENSES = {"LGPL-3", "LGPL-3 or later", "AGPL-3", "MIT", "OPL-1"}
BANNED_LEGACY_TARGET_MODELS = {"account.move", "account.move.line", "account.account", "account.journal", "account.tax"}

MODEL_RE = re.compile(r"_name\s*=\s*['\"]([^'\"]+)['\"]")
INHERIT_ONLY_RE = re.compile(r"_inherit\s*=\s*['\"]([^'\"]+)['\"]")


@dataclass
class Addon:
    name: str
    path: Path
    manifest: dict[str, Any]
    declared_models: set[str] = field(default_factory=set)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def load_manifest(path: Path) -> dict[str, Any]:
    try:
        return ast.literal_eval(path.read_text(encoding="utf-8"))
    except Exception as exc:  # pragma: no cover - diagnostic path
        raise ValueError(f"cannot parse manifest: {exc}") from exc


def discover_models(addon_path: Path) -> set[str]:
    models: set[str] = set()
    for py_file in addon_path.rglob("*.py"):
        if "__pycache__" in py_file.parts:
            continue
        text = py_file.read_text(encoding="utf-8")
        for match in MODEL_RE.finditer(text):
            models.add(match.group(1))
    return models


def expected_model_xml_id(model_name: str) -> str:
    return "model_" + model_name.replace(".", "_")


def validate_manifest(addon: Addon, all_addons: set[str]) -> None:
    m = addon.manifest
    missing = sorted(REQUIRED_MANIFEST_KEYS - set(m))
    if missing:
        addon.errors.append(f"manifest missing keys: {', '.join(missing)}")
    if not str(m.get("version", "")).startswith("19.0."):
        addon.errors.append("manifest version must start with 19.0.")
    if m.get("license") not in ALLOWED_LICENSES:
        addon.errors.append(f"license not in allowed set: {m.get('license')!r}")
    if not isinstance(m.get("depends"), list):
        addon.errors.append("manifest depends must be a list")
    if not isinstance(m.get("data"), list):
        addon.errors.append("manifest data must be a list")
    if m.get("installable") is not True:
        addon.errors.append("manifest installable must be True")
    for dep in m.get("depends", []):
        if not isinstance(dep, str):
            addon.errors.append(f"non-string dependency: {dep!r}")
    for data_file in m.get("data", []):
        target = addon.path / data_file
        if not target.exists():
            addon.errors.append(f"manifest data file missing: {data_file}")
        elif target.suffix == ".xml":
            try:
                ET.parse(target)
            except ET.ParseError as exc:
                addon.errors.append(f"invalid XML {data_file}: {exc}")
    if addon.name.startswith("a1_") and addon.name != addon.path.name:
        addon.errors.append("manifest/module path name mismatch")


def validate_data_csv_models(addon: Addon) -> None:
    for data_file in addon.manifest.get("data", []):
        path = Path(data_file)
        if path.suffix != ".csv" or path.parent.name == "security":
            continue
        model_name = path.name.removesuffix(".csv")
        if model_name not in addon.declared_models and "." not in model_name:
            addon.errors.append(
                f"{data_file}: CSV filename resolves to unknown model {model_name!r}; "
                "Odoo data CSV files must be named <model.name>.csv"
            )


def validate_odoo19_python(addon: Addon) -> None:
    for py_file in addon.path.rglob("*.py"):
        if "__pycache__" in py_file.parts:
            continue
        try:
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        assignments = (
            target
            for node in ast.walk(tree)
            if isinstance(node, ast.Assign)
            for target in node.targets
        )
        if any(isinstance(target, ast.Name) and target.id == "_sql_constraints" for target in assignments):
            addon.errors.append(
                f"{py_file.relative_to(addon.path)}: _sql_constraints is unsupported in Odoo 19; "
                "use models.Constraint"
            )


def validate_security_csv(addon: Addon) -> None:
    model_ids = {expected_model_xml_id(m) for m in addon.declared_models}
    for csv_file in (addon.path / "security").glob("ir.model.access.csv"):
        with csv_file.open(newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            required = {"id", "name", "model_id:id", "group_id:id", "perm_read", "perm_write", "perm_create", "perm_unlink"}
            if set(reader.fieldnames or []) != required:
                addon.errors.append(f"{csv_file.relative_to(addon.path)} has unexpected header")
                continue
            for line_no, row in enumerate(reader, start=2):
                model_xml_id = row.get("model_id:id", "")
                if model_xml_id and model_xml_id not in model_ids:
                    addon.errors.append(
                        f"{csv_file.relative_to(addon.path)} line {line_no}: model_id {model_xml_id} not declared in this addon"
                    )
                for perm in ("perm_read", "perm_write", "perm_create", "perm_unlink"):
                    if row.get(perm) not in {"0", "1"}:
                        addon.errors.append(f"{csv_file.relative_to(addon.path)} line {line_no}: {perm} must be 0 or 1")


def validate_xml_refs(addon: Addon) -> None:
    for xml_file in addon.path.rglob("*.xml"):
        try:
            root = ET.parse(xml_file).getroot()
        except ET.ParseError:
            continue
        for record in root.iter("record"):
            if record.attrib.get("model") != "res.groups":
                continue
            if any(field.attrib.get("name") == "category_id" for field in record.findall("field")):
                addon.errors.append(
                    f"{xml_file.relative_to(addon.path)}: res.groups.category_id was removed in Odoo 19; "
                    "define res.groups.privilege and use privilege_id"
                )
        for elem in root.iter():
            if elem.tag == "menuitem" and elem.attrib.get("parent") == "base.module_category_accounting":
                addon.errors.append(f"{xml_file.relative_to(addon.path)}: menu parent should not reference accounting category")
            if elem.tag == "field" and elem.attrib.get("name") == "category_id":
                ref = elem.attrib.get("ref") or ""
                if ref == "base.module_category_accounting":
                    addon.errors.append(f"{xml_file.relative_to(addon.path)}: group category must not depend on account module")


def validate_legacy_blocklist(addon: Addon) -> None:
    if addon.name != "a1_legacy_bridge":
        return
    text = "\n".join(p.read_text(encoding="utf-8") for p in addon.path.rglob("*") if p.is_file() and p.suffix in {".py", ".xml", ".csv"})
    # A blocklist may be mentioned in docs elsewhere, but the bridge implementation should not default to accounting targets.
    for model in BANNED_LEGACY_TARGET_MODELS:
        if f'"{model}"' in text or f"'{model}'" in text:
            addon.errors.append(f"legacy bridge implementation must not target blocked accounting model: {model}")


def topo_sort(addons: dict[str, Addon]) -> tuple[list[str], list[str]]:
    internal_deps: dict[str, set[str]] = {}
    reverse: dict[str, set[str]] = defaultdict(set)
    for name, addon in addons.items():
        deps = {dep for dep in addon.manifest.get("depends", []) if dep in addons}
        internal_deps[name] = deps
        for dep in deps:
            reverse[dep].add(name)
    ready = deque(sorted(name for name, deps in internal_deps.items() if not deps))
    order: list[str] = []
    while ready:
        name = ready.popleft()
        order.append(name)
        for dependent in sorted(reverse.get(name, [])):
            internal_deps[dependent].discard(name)
            if not internal_deps[dependent]:
                ready.append(dependent)
    cycles = sorted(name for name, deps in internal_deps.items() if deps)
    return order, cycles


def validate_install_matrix(root: Path, addons: dict[str, Addon], errors: list[str]) -> dict[str, Any] | None:
    matrix_path = root / "data/governance/odoo_install_matrix_v0.8.json"
    if not matrix_path.exists():
        errors.append("missing data/governance/odoo_install_matrix_v0.8.json")
        return None
    matrix = json.loads(matrix_path.read_text(encoding="utf-8"))
    order = matrix.get("install_order", [])
    optional_order = matrix.get("optional_install_order", [])
    if not isinstance(optional_order, list) or not all(
        isinstance(module, str) and module for module in optional_order
    ):
        errors.append("optional_install_order must be a list of module names")
        optional_order = []
    combined_order = [*order, *optional_order]
    duplicates = sorted(
        {name for name in combined_order if combined_order.count(name) > 1}
    )
    if duplicates:
        errors.append(f"install matrix repeats addons: {', '.join(duplicates)}")
    missing = sorted(set(addons) - set(combined_order))
    extra = sorted(set(combined_order) - set(addons))
    if missing:
        errors.append(f"install matrix missing addons: {', '.join(missing)}")
    if extra:
        errors.append(f"install matrix has unknown addons: {', '.join(extra)}")
    position = {name: idx for idx, name in enumerate(combined_order)}
    for name, addon in addons.items():
        for dep in addon.manifest.get("depends", []):
            if dep in addons and position.get(dep, 9999) > position.get(name, -1):
                errors.append(f"install_order places {name} before its dependency {dep}")
    blocked = set(matrix.get("blocked_odoo_models_for_legacy_staging", []))
    if not BANNED_LEGACY_TARGET_MODELS.issubset(blocked):
        errors.append("install matrix blocklist must include all banned accounting models")
    return matrix


def lint(root: Path, addons_path: Path) -> dict[str, Any]:
    addons: dict[str, Addon] = {}
    for manifest_path in sorted(addons_path.glob("*/__manifest__.py")):
        addon_path = manifest_path.parent
        addon = Addon(name=addon_path.name, path=addon_path, manifest=load_manifest(manifest_path))
        addon.declared_models = discover_models(addon_path)
        addons[addon.name] = addon
    all_addons = set(addons)
    for addon in addons.values():
        validate_manifest(addon, all_addons)
        validate_data_csv_models(addon)
        validate_odoo19_python(addon)
        validate_security_csv(addon)
        validate_xml_refs(addon)
        validate_legacy_blocklist(addon)
    topo_order, cycles = topo_sort(addons)
    global_errors: list[str] = []
    if cycles:
        global_errors.append(f"dependency cycle detected: {', '.join(cycles)}")
    matrix = validate_install_matrix(root, addons, global_errors)
    errors = global_errors + [f"{addon.name}: {err}" for addon in addons.values() for err in addon.errors]
    warnings = [f"{addon.name}: {warn}" for addon in addons.values() for warn in addon.warnings]
    return {
        "ok": not errors,
        "addon_count": len(addons),
        "addons": sorted(addons),
        "topological_order": topo_order,
        "matrix_order": matrix.get("install_order", []) if matrix else [],
        "matrix_optional_order": matrix.get("optional_install_order", []) if matrix else [],
        "errors": errors,
        "warnings": warnings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Offline static lint for A1 Odoo addons")
    parser.add_argument("--root", default=".", help="Repository root")
    parser.add_argument("--addons", default="addons_a1", help="Addon directory relative to root")
    parser.add_argument("--json-out", help="Optional JSON report path")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    report = lint(root, root / args.addons)
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if report["ok"]:
        print(f"A1 Odoo static addon lint OK ({report['addon_count']} addons)")
        return 0
    print(json.dumps(report, indent=2, ensure_ascii=False), file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
