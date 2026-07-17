#!/usr/bin/env python3
"""Install exact Armenian catalogs into module trees in a derived image layer."""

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
ORIGIN_RE = re.compile(r"[a-z0-9_]+")


class TranslationInstallError(RuntimeError):
    """Raised when a derived-image translation install is unsafe or incomplete."""


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _origin_roots(values: list[str]) -> dict[str, Path]:
    roots: dict[str, Path] = {}
    for value in values:
        origin, separator, raw_path = value.partition("=")
        if not separator or not ORIGIN_RE.fullmatch(origin) or not raw_path:
            raise TranslationInstallError(
                f"invalid --origin-root {value!r}; expected origin=/absolute/path"
            )
        path = Path(raw_path).resolve()
        if not path.is_dir():
            raise TranslationInstallError(f"{origin}: module root does not exist: {path}")
        if origin in roots:
            raise TranslationInstallError(f"duplicate origin root: {origin}")
        roots[origin] = path
    if not roots:
        raise TranslationInstallError("at least one origin root is required")
    return roots


def install_overlays(
    inventory_path: Path,
    overlays_root: Path,
    exact_pot_root: Path,
    roots: dict[str, Path],
    manifest_out: Path,
    *,
    allow_review_pending: bool,
) -> dict[str, Any]:
    inventory_path = inventory_path.resolve()
    overlays_root = overlays_root.resolve()
    exact_pot_root = exact_pot_root.resolve()
    try:
        inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise TranslationInstallError(f"cannot read overlay inventory: {exc}") from exc
    modules = inventory.get("modules")
    if not isinstance(modules, dict) or not modules:
        raise TranslationInstallError("overlay inventory has no module graph")
    if not inventory.get("structurally_complete"):
        raise TranslationInstallError("overlay inventory is not structurally complete")
    if not inventory.get("production_ready") and not allow_review_pending:
        raise TranslationInstallError(
            "overlay review is pending; production image build is blocked"
        )

    installed: list[dict[str, Any]] = []
    for module, record in sorted(modules.items()):
        if not MODULE_RE.fullmatch(module):
            raise TranslationInstallError(f"invalid module identifier {module!r}")
        origin = record.get("origin")
        root = roots.get(origin)
        if root is None:
            raise TranslationInstallError(f"{module}: no module root for origin {origin!r}")
        module_root = root / module
        manifest = module_root / "__manifest__.py"
        if not manifest.is_file():
            raise TranslationInstallError(
                f"{module}: source module not found under {origin} root"
            )
        overlay = overlays_root / module / "hy.po"
        exact_pot = exact_pot_root / f"{module}.pot"
        expected = record.get("overlay_sha256")
        expected_pot = record.get("pot_sha256")
        if not overlay.is_file() or _sha256(overlay) != expected:
            raise TranslationInstallError(f"{module}: missing or drifted Armenian overlay")
        if not exact_pot.is_file() or _sha256(exact_pot) != expected_pot:
            raise TranslationInstallError(f"{module}: missing or drifted exact POT")
        destination = module_root / "i18n" / "hy.po"
        destination_pot = module_root / "i18n" / f"{module}.pot"
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(overlay, destination)
        shutil.copyfile(exact_pot, destination_pot)
        if _sha256(destination) != expected:
            raise TranslationInstallError(f"{module}: installed catalog hash mismatch")
        if _sha256(destination_pot) != expected_pot:
            raise TranslationInstallError(f"{module}: installed POT hash mismatch")
        installed.append(
            {
                "module": module,
                "origin": origin,
                "source_manifest_sha256": _sha256(manifest),
                "overlay_sha256": expected,
                "pot_sha256": expected_pot,
                "terms": record.get("terms"),
            }
        )

    result = {
        "schema_version": 1,
        "graph_sha256": inventory.get("graph_sha256"),
        "odoo_image_id": inventory.get("odoo_image_id"),
        "production_ready": inventory.get("production_ready"),
        "review_pending": inventory.get("review_pending"),
        "modules": installed,
    }
    manifest_out.parent.mkdir(parents=True, exist_ok=True)
    manifest_out.write_text(
        json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n",
        encoding="utf-8",
    )
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--overlays", type=Path, required=True)
    parser.add_argument("--exact-pot", type=Path, required=True)
    parser.add_argument("--origin-root", action="append", required=True)
    parser.add_argument("--manifest-out", type=Path, required=True)
    parser.add_argument("--allow-review-pending", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = install_overlays(
            args.inventory,
            args.overlays,
            args.exact_pot,
            _origin_roots(args.origin_root),
            args.manifest_out,
            allow_review_pending=args.allow_review_pending,
        )
    except (OSError, UnicodeError, ValueError, TranslationInstallError) as exc:
        print(f"[i18n-image] FAIL {exc}", file=sys.stderr)
        return 2
    print(
        f"[i18n-image] PASS modules={len(result['modules'])} "
        f"production_ready={str(result['production_ready']).lower()} "
        f"review_pending={result['review_pending']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
