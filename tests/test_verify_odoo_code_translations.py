from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.verify_odoo_code_translations import (
    RuntimeTranslationError,
    collect_expectations,
    load_graph_identity,
)


def _write_fixture(tmp_path: Path, marker: str) -> tuple[Path, Path]:
    overlays = tmp_path / "overlays"
    po = overlays / "web/hy.po"
    po.parent.mkdir(parents=True)
    po.write_text(
        'msgid ""\nmsgstr ""\n\n'
        f"#. module: web\n{marker}"
        "#: code:addons/web/example.js:0\n"
        'msgid "Search"\nmsgstr "Որոնել"\n',
        encoding="utf-8",
    )
    inventory = overlays / "inventory.json"
    inventory.write_text(json.dumps({"modules": {"web": {}}}), encoding="utf-8")
    return overlays, inventory


def test_collects_javascript_runtime_expectation(tmp_path):
    overlays, inventory = _write_fixture(tmp_path, "#. odoo-javascript\n")
    python_expected, javascript_expected = collect_expectations(overlays, inventory)
    assert python_expected == {}
    assert javascript_expected == {"web": {"Search": "Որոնել"}}


def test_rejects_code_translation_without_runtime_marker(tmp_path):
    overlays, inventory = _write_fixture(tmp_path, "")
    with pytest.raises(RuntimeTranslationError, match="no Odoo runtime marker"):
        collect_expectations(overlays, inventory)


def test_runtime_report_identity_is_bound_to_exact_graph(tmp_path):
    inventory = tmp_path / "inventory.json"
    inventory.write_text(
        json.dumps(
            {
                "graph_sha256": "graph",
                "installed_modules_sha256": "modules",
            }
        ),
        encoding="utf-8",
    )
    assert load_graph_identity(inventory) == {
        "graph_sha256": "graph",
        "installed_modules_sha256": "modules",
    }

    inventory.write_text(json.dumps({"graph_sha256": "graph"}), encoding="utf-8")
    with pytest.raises(RuntimeTranslationError, match="no graph identity"):
        load_graph_identity(inventory)
