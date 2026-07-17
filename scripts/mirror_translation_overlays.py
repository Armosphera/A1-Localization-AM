#!/usr/bin/env python3
"""Build an immutable translated-addon layer without editing upstream trees."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any


MODULE_RE = re.compile(r"[a-z0-9_]+")
MARKER = ".a1_translation_layer"
MANIFEST = "a1_translation_layer_manifest.json"


class TranslationLayerError(RuntimeError):
    """Raised when a translated addon layer cannot be built safely."""


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ) + "\n"


def _load_inventory(path: Path, allow_review_pending: bool) -> dict[str, Any]:
    try:
        inventory = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise TranslationLayerError(f"cannot read overlay inventory {path}: {exc}") from exc
    modules = inventory.get("modules")
    if not isinstance(modules, dict) or not modules:
        raise TranslationLayerError("overlay inventory has no module graph")
    if not inventory.get("structurally_complete"):
        raise TranslationLayerError("overlay inventory is not structurally complete")
    if not inventory.get("production_ready") and not allow_review_pending:
        raise TranslationLayerError(
            "overlay review is pending; production translation layer is blocked"
        )
    for module in modules:
        if not MODULE_RE.fullmatch(module):
            raise TranslationLayerError(f"invalid module identifier {module!r}")
    return inventory


def _addon_roots(values: list[str]) -> list[Path]:
    roots: list[Path] = []
    for value in values:
        for raw in value.split(":"):
            if not raw:
                continue
            root = Path(raw).resolve()
            if not root.is_dir():
                raise TranslationLayerError(f"addon root does not exist: {root}")
            if root not in roots:
                roots.append(root)
    if not roots:
        raise TranslationLayerError("at least one addon root is required")
    return roots


def _find_module(roots: list[Path], module: str) -> Path:
    matches = []
    for root in roots:
        candidate = root / module
        if (candidate / "__manifest__.py").is_file():
            matches.append(candidate.resolve())
    matches = sorted(set(matches))
    if not matches:
        raise TranslationLayerError(f"{module}: source module not found in addon roots")
    if len(matches) != 1:
        rendered = ", ".join(str(path) for path in matches)
        raise TranslationLayerError(f"{module}: ambiguous source modules: {rendered}")
    return matches[0]


def _validate_output(output: Path, protected: list[Path]) -> None:
    if output == Path(output.anchor) or output in protected:
        raise TranslationLayerError(f"unsafe translation layer output: {output}")
    if output.is_symlink():
        raise TranslationLayerError("translation layer output must not be a symlink")
    if output.exists() and not output.is_dir():
        raise TranslationLayerError("translation layer output is not a directory")


def _clear_output(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    children = list(output.iterdir())
    if children and not (output / MARKER).is_file():
        raise TranslationLayerError(
            f"refusing to replace unmarked non-empty output directory {output}"
        )
    for child in children:
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child)
        else:
            child.unlink()
    (output / MARKER).write_text("A1 Suite translated addon layer\n", encoding="utf-8")


def _copy_ignore(_directory: str, names: list[str]) -> set[str]:
    return {
        name
        for name in names
        if name in {".git", ".pytest_cache", "__pycache__"}
        or name.endswith((".pyc", ".pyo"))
    }


def build_layer(
    inventory_path: Path,
    overlays_root: Path,
    exact_pot_root: Path,
    output: Path,
    addon_roots: list[Path],
    *,
    allow_review_pending: bool,
) -> dict[str, Any]:
    inventory_path = inventory_path.resolve()
    overlays_root = overlays_root.resolve()
    exact_pot_root = exact_pot_root.resolve()
    output = output.resolve()
    inventory = _load_inventory(inventory_path, allow_review_pending)
    _validate_output(output, [inventory_path.parent, overlays_root, *addon_roots])
    _clear_output(output)

    records: list[dict[str, Any]] = []
    for module, module_record in sorted(inventory["modules"].items()):
        source = _find_module(addon_roots, module)
        overlay = overlays_root / module / "hy.po"
        exact_pot = exact_pot_root / f"{module}.pot"
        expected_hash = module_record.get("overlay_sha256")
        expected_pot_hash = module_record.get("pot_sha256")
        if not overlay.is_file() or _sha256(overlay) != expected_hash:
            raise TranslationLayerError(f"{module}: missing or drifted Armenian overlay")
        if not exact_pot.is_file() or _sha256(exact_pot) != expected_pot_hash:
            raise TranslationLayerError(f"{module}: missing or drifted exact POT")
        destination = output / module
        shutil.copytree(source, destination, ignore=_copy_ignore, symlinks=False)
        translated_catalog = destination / "i18n" / "hy.po"
        translated_pot = destination / "i18n" / f"{module}.pot"
        translated_catalog.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(overlay, translated_catalog)
        shutil.copyfile(exact_pot, translated_pot)
        if _sha256(translated_catalog) != expected_hash:
            raise TranslationLayerError(f"{module}: copied overlay hash mismatch")
        if _sha256(translated_pot) != expected_pot_hash:
            raise TranslationLayerError(f"{module}: copied POT hash mismatch")
        records.append(
            {
                "module": module,
                "origin": module_record.get("origin"),
                "source_manifest_sha256": _sha256(source / "__manifest__.py"),
                "overlay_sha256": expected_hash,
                "pot_sha256": expected_pot_hash,
                "terms": module_record.get("terms"),
            }
        )

    manifest = {
        "schema_version": 1,
        "graph_sha256": inventory.get("graph_sha256"),
        "odoo_image_id": inventory.get("odoo_image_id"),
        "production_ready": inventory.get("production_ready"),
        "review_pending": inventory.get("review_pending"),
        "modules": records,
    }
    (output / MANIFEST).write_text(_canonical_json(manifest), encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--overlays", type=Path, required=True)
    parser.add_argument("--exact-pot", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--addons-path", action="append", required=True)
    parser.add_argument("--allow-review-pending", action="store_true")
    args = parser.parse_args(argv)
    try:
        manifest = build_layer(
            args.inventory,
            args.overlays,
            args.exact_pot,
            args.output,
            _addon_roots(args.addons_path),
            allow_review_pending=args.allow_review_pending,
        )
    except (OSError, UnicodeError, ValueError, TranslationLayerError) as exc:
        print(f"[i18n-layer] FAIL {exc}", file=sys.stderr)
        return 2
    print(
        f"[i18n-layer] PASS modules={len(manifest['modules'])} "
        f"production_ready={str(manifest['production_ready']).lower()} "
        f"review_pending={manifest['review_pending']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
