from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.install_translation_overlays import (
    TranslationInstallError,
    install_overlays,
)


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fixture(tmp_path: Path, *, production_ready: bool = True):
    roots = {"odoo": tmp_path / "odoo", "a1": tmp_path / "a1"}
    for origin, root in roots.items():
        module = root / f"{origin}_module"
        module.mkdir(parents=True)
        (module / "__manifest__.py").write_text("{'name': 'test'}\n", encoding="utf-8")
    overlays = tmp_path / "overlays"
    exact_pot = tmp_path / "exact_pot"
    exact_pot.mkdir()
    modules = {}
    for origin in roots:
        name = f"{origin}_module"
        po = overlays / name / "hy.po"
        po.parent.mkdir(parents=True)
        po.write_text(f'msgid "{name}"\nmsgstr "թարգմանություն"\n', encoding="utf-8")
        pot = exact_pot / f"{name}.pot"
        pot.write_text(f'msgid "{name}"\nmsgstr ""\n', encoding="utf-8")
        modules[name] = {
            "origin": origin,
            "terms": 1,
            "overlay_sha256": _hash(po),
            "pot_sha256": _hash(pot),
        }
    inventory = overlays / "inventory.json"
    inventory.write_text(
        json.dumps(
            {
                "structurally_complete": True,
                "production_ready": production_ready,
                "review_pending": 0 if production_ready else 2,
                "graph_sha256": "graph",
                "odoo_image_id": "sha256:image",
                "modules": modules,
            }
        ),
        encoding="utf-8",
    )
    return inventory, overlays, exact_pot, roots


def test_installs_hash_bound_catalogs_into_origin_module_trees(tmp_path):
    inventory, overlays, exact_pot, roots = _fixture(tmp_path)
    output = tmp_path / "manifest.json"
    result = install_overlays(
        inventory, overlays, exact_pot, roots, output, allow_review_pending=False
    )
    assert len(result["modules"]) == 2
    for origin, root in roots.items():
        installed = root / f"{origin}_module/i18n/hy.po"
        assert installed.read_text(encoding="utf-8").endswith(
            'msgstr "թարգմանություն"\n'
        )
        assert (root / f"{origin}_module/i18n/{origin}_module.pot").is_file()
    assert json.loads(output.read_text())["graph_sha256"] == "graph"


def test_image_install_blocks_review_pending_without_explicit_uat_override(tmp_path):
    inventory, overlays, exact_pot, roots = _fixture(tmp_path, production_ready=False)
    with pytest.raises(TranslationInstallError, match="production image build is blocked"):
        install_overlays(
            inventory,
            overlays,
            exact_pot,
            roots,
            tmp_path / "manifest.json",
            allow_review_pending=False,
        )
