from __future__ import annotations

import argparse
import json
import tarfile
from io import BytesIO
from pathlib import Path

import pytest

from scripts.exact_translation_graph import build
from scripts.validate_translation_roundtrip import validate_roundtrip


def _catalog_entries(entries: list[tuple[str, str, list[str]]]) -> bytes:
    header = 'msgid ""\nmsgstr ""\n"Language: hy_AM\\n"\n\n'
    body = ""
    for msgid, msgstr, references in entries:
        if references:
            body += f"#: {' '.join(references)}\n"
        body += f'msgid "{msgid}"\nmsgstr "{msgstr}"\n\n'
    return (header + body).encode()


def _catalog(msgid: str, msgstr: str = "", references: list[str] | None = None) -> bytes:
    return _catalog_entries([(msgid, msgstr, references or [])])


def _archive(path: Path, files: dict[str, bytes]) -> None:
    with tarfile.open(path, "w:gz") as archive:
        for name, payload in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(payload)
            archive.addfile(info, BytesIO(payload))


def _root(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    matrix = root / "data/governance/odoo_install_matrix_v0.8.json"
    matrix.parent.mkdir(parents=True)
    matrix.write_text('{"install_order": ["base"]}\n', encoding="utf-8")
    modules = root / "installed.txt"
    modules.write_text("base\n", encoding="utf-8")
    pot = root / "pot.tgz"
    native = root / "native.tgz"
    _archive(pot, {"base/i18n/base.pot": _catalog("Save")})
    _archive(native, {"base/i18n/hy_AM.po": _catalog("Save", "Պահպանել")})
    build(
        argparse.Namespace(
            root=root,
            modules=modules,
            pot_archive=pot,
            native_archive=native,
            odoo_image_id="sha256:test",
            reference_root=None,
        )
    )
    return root


def test_roundtrip_requires_exact_imported_translation(tmp_path):
    root = _root(tmp_path)
    archive = root / "roundtrip.tgz"
    overlay = (root / "i18n/overlays/base/hy.po").read_bytes()
    _archive(archive, {"base/i18n/hy_AM.po": overlay})
    report = validate_roundtrip(root, archive)
    assert isinstance(report["graph_sha256"], str)
    assert isinstance(report["installed_modules_sha256"], str)
    assert {
        key: value
        for key, value in report.items()
        if key not in {"graph_sha256", "installed_modules_sha256"}
    } == {
        "schema_version": 4,
        "modules": 1,
        "expected_entries": 1,
        "compared_entries": 1,
        "ownership_normalized_entries": 0,
        "source_equal_normalized_entries": 0,
        "issues": [],
        "ok": True,
    }

    _archive(archive, {"base/i18n/hy_AM.po": _catalog("Save", "Պահել")})
    report = validate_roundtrip(root, archive)
    assert report["ok"] is False
    assert report["issues"] == ["base: translation drift 'Save'"]


def test_roundtrip_accepts_odoo_source_equal_normalization(tmp_path):
    root = _root(tmp_path)
    overlay = root / "i18n/overlays/base/hy.po"
    overlay.write_bytes(_catalog("Save", "Save"))
    archive = root / "roundtrip.tgz"
    _archive(archive, {"base/i18n/hy_AM.po": _catalog("Save")})
    report = validate_roundtrip(root, archive)
    assert report["ok"] is True
    assert report["compared_entries"] == 1
    assert report["source_equal_normalized_entries"] == 1


def test_roundtrip_accepts_only_exact_inherited_field_ownership_relocation(tmp_path):
    root = _root(tmp_path)
    inventory_path = root / "i18n/exact_pot/inventory.json"
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    inventory["modules"]["extension"] = {"translated": 1}
    inventory_path.write_text(json.dumps(inventory), encoding="utf-8")

    expected_reference = (
        "model:ir.model.fields,field_description:"
        "extension.field_fsm_location__buyer_id"
    )
    extension_overlay = root / "i18n/overlays/extension/hy.po"
    extension_overlay.parent.mkdir(parents=True)
    extension_overlay.write_bytes(_catalog("Buyer", "Գնորդ", [expected_reference]))

    archive = root / "roundtrip.tgz"
    exported_reference = (
        "model:ir.model.fields,field_description:base.field_fsm_location__buyer_id"
    )
    _archive(
        archive,
        {
            "base/i18n/hy_AM.po": _catalog_entries(
                [
                    ("Save", "Պահպանել", []),
                    ("Buyer", "Գնորդ", [exported_reference]),
                ]
            ),
            "extension/i18n/hy_AM.po": _catalog_entries([]),
        },
    )
    report = validate_roundtrip(root, archive)
    assert report["ok"] is True
    assert report["compared_entries"] == 2
    assert report["ownership_normalized_entries"] == 1


@pytest.mark.parametrize(
    ("exported_translation", "exported_field"),
    [
        ("Գնորդ", "field_res_partner__buyer_id"),
        ("Վաճառող", "field_fsm_location__buyer_id"),
    ],
)
def test_roundtrip_rejects_relocation_without_exact_field_and_translation(
    tmp_path,
    exported_translation,
    exported_field,
):
    root = _root(tmp_path)
    inventory_path = root / "i18n/exact_pot/inventory.json"
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    inventory["modules"]["extension"] = {"translated": 1}
    inventory_path.write_text(json.dumps(inventory), encoding="utf-8")

    extension_overlay = root / "i18n/overlays/extension/hy.po"
    extension_overlay.parent.mkdir(parents=True)
    extension_overlay.write_bytes(
        _catalog(
            "Buyer",
            "Գնորդ",
            [
                "model:ir.model.fields,field_description:"
                "extension.field_fsm_location__buyer_id"
            ],
        )
    )
    archive = root / "roundtrip.tgz"
    _archive(
        archive,
        {
            "base/i18n/hy_AM.po": _catalog_entries(
                [
                    ("Save", "Պահպանել", []),
                    (
                        "Buyer",
                        exported_translation,
                        [
                            "model:ir.model.fields,field_description:"
                            f"base.{exported_field}"
                        ],
                    ),
                ]
            ),
            "extension/i18n/hy_AM.po": _catalog_entries([]),
        },
    )
    report = validate_roundtrip(root, archive)
    assert report["ok"] is False
    assert report["ownership_normalized_entries"] == 0
    assert report["issues"] == ["extension: missing imported identity 'Buyer'"]
