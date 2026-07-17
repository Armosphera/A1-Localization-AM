from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from scripts.assemble_default_addons import AddonAssemblyError, assemble


def _addon(root: Path, family: str, name: str) -> None:
    path = root / family / name
    path.mkdir(parents=True)
    (path / "__manifest__.py").write_text("{'name': 'fixture'}\n", encoding="utf-8")


def _fixture_root(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / "data/governance").mkdir(parents=True)
    (root / "addons_a1").mkdir()
    (root / "addons_oca").mkdir()
    (root / "i18n/.export").mkdir(parents=True)
    (root / "data/governance/odoo_install_matrix_v0.8.json").write_text(
        json.dumps(
            {
                "install_phases": [
                    {"id": "foundation", "modules": ["a1_default"]},
                ]
            }
        ),
        encoding="utf-8",
    )
    (root / "addons_oca/pins.yml").write_text(
        yaml.safe_dump(
            {
                "certified_modules": [
                    {"module": "oca_default", "distribution_tier": "default"},
                    {"module": "oca_optional", "distribution_tier": "optional"},
                    {"module": "oca_held", "distribution_tier": "held"},
                ]
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    for family, module in (
        ("addons_a1", "a1_default"),
        ("addons_oca", "oca_default"),
        ("addons_oca", "oca_optional"),
        ("addons_oca", "oca_held"),
    ):
        _addon(root, family, module)
    return root


def test_assemble_copies_only_default_product_modules(tmp_path):
    root = _fixture_root(tmp_path)
    output = root / "i18n/.export/default-addons"

    result = assemble(root, output)

    assert [item["module"] for item in result["a1_modules"]] == ["a1_default"]
    assert [item["module"] for item in result["oca_modules"]] == ["oca_default"]
    assert (output / "a1/a1_default/__manifest__.py").is_file()
    assert (output / "oca/oca_default/__manifest__.py").is_file()
    assert not (output / "oca/oca_optional").exists()
    assert not (output / "oca/oca_held").exists()


def test_assemble_refuses_unmarked_or_out_of_scope_output(tmp_path):
    root = _fixture_root(tmp_path)
    unmarked = root / "i18n/.export/default-addons"
    unmarked.mkdir()
    (unmarked / "unrelated.txt").write_text("keep\n", encoding="utf-8")

    with pytest.raises(AddonAssemblyError, match="unmarked"):
        assemble(root, unmarked)
    with pytest.raises(AddonAssemblyError, match="must be below"):
        assemble(root, root / "runtime-addons")
