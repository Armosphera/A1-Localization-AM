from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.mirror_translation_overlays import TranslationLayerError, build_layer


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fixture(tmp_path: Path, *, production_ready: bool = True):
    root = tmp_path / "repo"
    addons = root / "addons"
    module = addons / "base"
    module.mkdir(parents=True)
    (module / "__manifest__.py").write_text("{'name': 'Base'}\n", encoding="utf-8")
    (module / "source.py").write_text("VALUE = 1\n", encoding="utf-8")
    overlay = root / "i18n/overlays/base/hy.po"
    overlay.parent.mkdir(parents=True)
    overlay.write_text('msgid "Save"\nmsgstr "Պահպանել"\n', encoding="utf-8")
    exact_pot = root / "i18n/exact_pot/base.pot"
    exact_pot.parent.mkdir(parents=True)
    exact_pot.write_text('msgid "Save"\nmsgstr ""\n', encoding="utf-8")
    inventory = root / "i18n/overlays/inventory.json"
    inventory.write_text(
        json.dumps(
            {
                "structurally_complete": True,
                "production_ready": production_ready,
                "review_pending": 0 if production_ready else 1,
                "graph_sha256": "graph",
                "odoo_image_id": "sha256:image",
                "modules": {
                    "base": {
                        "origin": "odoo",
                        "terms": 1,
                        "overlay_sha256": _sha256(overlay),
                        "pot_sha256": _sha256(exact_pot),
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    return inventory, overlay.parent.parent, exact_pot.parent, addons


def test_build_layer_copies_module_and_replaces_catalog(tmp_path):
    inventory, overlays, exact_pot, addons = _fixture(tmp_path)
    output = tmp_path / "layer"
    report = build_layer(
        inventory, overlays, exact_pot, output, [addons], allow_review_pending=False
    )
    assert report["production_ready"] is True
    assert (output / "base/source.py").is_file()
    assert (output / "base/i18n/base.pot").is_file()
    assert (output / "base/i18n/hy.po").read_text(encoding="utf-8").endswith(
        'msgstr "Պահպանել"\n'
    )
    assert json.loads((output / "a1_translation_layer_manifest.json").read_text())[
        "modules"
    ][0]["module"] == "base"


def test_build_layer_fails_closed_on_review_pending_and_drift(tmp_path):
    inventory, overlays, exact_pot, addons = _fixture(tmp_path, production_ready=False)
    with pytest.raises(TranslationLayerError, match="review is pending"):
        build_layer(
            inventory,
            overlays,
            exact_pot,
            tmp_path / "layer",
            [addons],
            allow_review_pending=False,
        )

    overlay = overlays / "base/hy.po"
    overlay.write_text('msgid "Save"\nmsgstr "Փոխված"\n', encoding="utf-8")
    with pytest.raises(TranslationLayerError, match="drifted Armenian overlay"):
        build_layer(
            inventory,
            overlays,
            exact_pot,
            tmp_path / "layer",
            [addons],
            allow_review_pending=True,
        )


def test_build_layer_refuses_unmarked_nonempty_output(tmp_path):
    inventory, overlays, exact_pot, addons = _fixture(tmp_path)
    output = tmp_path / "layer"
    output.mkdir()
    (output / "unrelated.txt").write_text("keep", encoding="utf-8")
    with pytest.raises(TranslationLayerError, match="unmarked non-empty"):
        build_layer(
            inventory,
            overlays,
            exact_pot,
            output,
            [addons],
            allow_review_pending=False,
        )
