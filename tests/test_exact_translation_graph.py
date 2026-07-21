from __future__ import annotations

import argparse
import json
import tarfile
from io import BytesIO
from pathlib import Path

import pytest

from scripts.exact_translation_graph import (
    PoEntry,
    TranslationGraphError,
    _a1_candidate_order,
    archive_files,
    build,
    install_phases,
    parse_po,
    sha256_file,
    validate,
    validate_installed_profile,
    validate_translation,
)


def _catalog(
    msgid: str,
    msgstr: str = "",
    *,
    context: str = "",
    plural: tuple[str, str, str] | None = None,
) -> bytes:
    lines = ['msgid ""', 'msgstr ""', '"Language: hy_AM\\n"', ""]
    if context:
        lines.append(f'msgctxt "{context}"')
    lines.append(f'msgid "{msgid}"')
    if plural:
        plural_id, form_0, form_1 = plural
        lines.extend(
            [
                f'msgid_plural "{plural_id}"',
                f'msgstr[0] "{form_0}"',
                f'msgstr[1] "{form_1}"',
            ]
        )
    else:
        lines.append(f'msgstr "{msgstr}"')
    return ("\n".join(lines) + "\n").encode()


def _catalog_with_timestamp(msgid: str, msgstr: str, timestamp: str) -> bytes:
    return (
        'msgid ""\n'
        'msgstr ""\n'
        f'"POT-Creation-Date: {timestamp}\\n"\n'
        f'"PO-Revision-Date: {timestamp}\\n"\n'
        '"Language: hy_AM\\n"\n\n'
        f'msgid "{msgid}"\n'
        f'msgstr "{msgstr}"\n'
    ).encode()


def _archive(path: Path, files: dict[str, bytes]) -> None:
    with tarfile.open(path, "w:gz") as archive:
        for name, payload in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(payload)
            archive.addfile(info, BytesIO(payload))


def _manifest(root: Path, directory: str, module: str) -> None:
    module_dir = root / directory / module
    module_dir.mkdir(parents=True, exist_ok=True)
    (module_dir / "__manifest__.py").write_text("{'name': 'test'}\n", encoding="utf-8")


def _profile_contract(root: Path) -> None:
    matrix = root / "data/governance/odoo_install_matrix_v0.8.json"
    matrix.parent.mkdir(parents=True)
    matrix.write_text(
        json.dumps(
            {
                "install_order": ["a1_guard", "a1_pack"],
                "install_phases": [
                    {"id": "foundation", "modules": ["a1_guard"]},
                    {"id": "operations", "modules": ["a1_pack"]},
                ],
            }
        ),
        encoding="utf-8",
    )
    policy = root / "release/module_policy.yml"
    policy.parent.mkdir(parents=True)
    policy.write_text(
        """schema_version: 1
allowed_accounting_dependencies:
  account: a1_guard
native_valuation_bridges: [stock_account]
guarded_native_bridges:
  stock_account: a1_guard
disable_auto_install: [mrp_account, quality_control_oca, stock_account]
forbidden_oca_modules: [purchase_landed_cost]
""",
        encoding="utf-8",
    )
    pins = root / "addons_oca/pins.yml"
    pins.parent.mkdir(parents=True)
    pins.write_text(
        """schema_version: 1
certified_modules:
  - module: oca_default
    distribution_tier: default
  - module: quality_control_oca
    distribution_tier: optional
""",
        encoding="utf-8",
    )
    for module in ("a1_guard", "a1_pack"):
        _manifest(root, "addons_a1", module)
    for module in ("oca_default", "quality_control_oca", "oca_unpinned"):
        _manifest(root, "addons_oca", module)


def test_parser_preserves_context_plural_and_structure(tmp_path):
    path = tmp_path / "hy.po"
    path.write_bytes(
        _catalog(
            "One {name}",
            context="button",
            plural=("Many {name}", "Մեկ {name}", "Շատ {name}"),
        )
    )
    [entry] = parse_po(path)
    assert entry.identity == ("button", "One {name}", "Many {name}")
    assert entry.translated is True
    assert validate_translation(entry, entry) == []

    entry.msgstr_plural[1] = "Շատ"
    assert validate_translation(parse_po(path)[0], entry) == ["plural[1] brace mismatch"]


def test_rst_control_tokens_cannot_be_translated_or_dropped():
    source = PoEntry(
        msgid=(
            ".. image:: https://example.am/banner.png\n"
            "   :target: https://example.am\n"
            "   :alt: Field Service\n\n"
            "|badge1| **Configuration** `Guide <https://example.am/guide>`__"
        )
    )
    valid = PoEntry(
        msgid=source.msgid,
        msgstr=(
            ".. image:: https://example.am/banner.png\n"
            "   :target: https://example.am\n"
            "   :alt: Դաշտային սպասարկում\n\n"
            "|badge1| **Կարգավորում** `Ուղեցույց <https://example.am/guide>`__"
        ),
    )
    assert validate_translation(source, valid) == []

    invalid = PoEntry(
        msgid=source.msgid,
        msgstr=valid.msgstr.replace(".. image::", ".. պատկեր::").replace(":target:", ":թիրախ:"),
    )
    assert validate_translation(source, invalid) == ["rst-token mismatch"]


def test_pipe_delimited_units_are_not_rst_substitution_references():
    source = PoEntry(msgid="Bytes|Kb|Mb|Gb|Tb|Pb|Eb|Zb|Yb")
    translated = PoEntry(msgid=source.msgid, msgstr="Բայթ|ԿԲ|ՄԲ|ԳԲ|ՏԲ|ՊԲ|ԷԲ|ԶԲ|ՅԲ")
    assert validate_translation(source, translated) == []


def test_install_phases_and_default_profile_are_fail_closed(tmp_path):
    root = tmp_path / "repo"
    _profile_contract(root)
    modules = root / "installed.txt"
    modules.write_text(
        "a1_guard\na1_pack\naccount\nbase\noca_default\nstock_account\n",
        encoding="utf-8",
    )

    assert install_phases(root) == [
        ("foundation", ["a1_guard"]),
        ("operations", ["a1_pack"]),
    ]
    assert validate_installed_profile(root, modules) == {
        "schema_version": 1,
        "installed_modules": 6,
        "required_a1_modules": 2,
        "default_oca_modules": 1,
        "install_phases": ["foundation", "operations"],
        "profile_safe": True,
    }


@pytest.mark.parametrize(
    ("extra_module", "message"),
    [
        ("mrp_account", "disabled auto-install modules"),
        ("quality_control_oca", "optional or held OCA modules"),
        ("oca_unpinned", "non-default or unpinned OCA modules"),
        ("purchase_landed_cost", "forbidden finance modules"),
    ],
)
def test_default_profile_rejects_modules_outside_release_contract(tmp_path, extra_module, message):
    root = tmp_path / "repo"
    _profile_contract(root)
    modules = root / "installed.txt"
    installed = sorted({"a1_guard", "a1_pack", "account", "base", "oca_default", extra_module})
    modules.write_text("\n".join(installed) + "\n", encoding="utf-8")

    with pytest.raises(TranslationGraphError, match=message):
        validate_installed_profile(root, modules)


def test_install_phases_reject_order_drift(tmp_path):
    root = tmp_path / "repo"
    _profile_contract(root)
    matrix = root / "data/governance/odoo_install_matrix_v0.8.json"
    payload = json.loads(matrix.read_text(encoding="utf-8"))
    payload["install_order"].reverse()
    matrix.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(TranslationGraphError, match="flatten exactly"):
        install_phases(root)


def test_overlay_preserves_odoo_code_translation_marker(tmp_path):
    root = tmp_path / "repo"
    _manifest(root, "addons_a1", "a1_mod")
    matrix = root / "data/governance/odoo_install_matrix_v0.8.json"
    matrix.parent.mkdir(parents=True)
    matrix.write_text('{"install_order": ["a1_mod"]}\n', encoding="utf-8")
    modules = root / "installed.txt"
    modules.write_text("a1_mod\n", encoding="utf-8")
    payload = (
        'msgid ""\nmsgstr ""\n"Language: hy_AM\\n"\n\n'
        "#. module: a1_mod\n#. odoo-python\n"
        "#: code:addons/a1_mod/models/example.py:0\n"
        'msgid "Save"\nmsgstr "Պահպանել"\n'
    ).encode()
    pot = root / "pot.tgz"
    native = root / "native.tgz"
    _archive(pot, {"a1_mod/i18n/a1_mod.pot": payload.replace("Պահպանել".encode(), b"")})
    _archive(native, {"a1_mod/i18n/hy_AM.po": payload})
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
    overlay = (root / "i18n/overlays/a1_mod/hy.po").read_text(encoding="utf-8")
    assert "#. odoo-python" in overlay
    assert "#: code:addons/a1_mod/models/example.py:0" in overlay


def test_archive_reader_rejects_path_traversal(tmp_path):
    path = tmp_path / "unsafe.tgz"
    _archive(path, {"../outside.po": b"bad"})
    with pytest.raises(TranslationGraphError, match="unsafe archive member"):
        archive_files(path)


def test_build_inventories_all_modules_and_holds_missing_coverage(tmp_path):
    root = tmp_path / "repo"
    _manifest(root, "addons_a1", "a1_mod")
    _manifest(root, "addons_oca/repo", "oca_mod")
    matrix = root / "data/governance/odoo_install_matrix_v0.8.json"
    matrix.parent.mkdir(parents=True)
    matrix.write_text('{"install_order": ["a1_mod"]}\n', encoding="utf-8")
    modules = root / "installed.txt"
    modules.write_text("a1_mod\nbase\noca_mod\n", encoding="utf-8")

    pot_archive = root / "pot.tgz"
    _archive(
        pot_archive,
        {
            "a1_mod/i18n/a1_mod.pot": _catalog("A1 label"),
            "base/i18n/base.pot": _catalog("Save"),
            "oca_mod/i18n/oca_mod.pot": _catalog("Needs review"),
        },
    )
    native_archive = root / "native.tgz"
    _archive(
        native_archive,
        {
            "a1_mod/i18n/hy_AM.po": _catalog("A1 label", "A1 պիտակ"),
            "base/i18n/hy_AM.po": _catalog("Save"),
            "oca_mod/i18n/hy_AM.po": _catalog("Needs review"),
        },
    )
    reference = root / "reference"
    reference_po = reference / "i18n/overlays/other/hy.po"
    reference_po.parent.mkdir(parents=True)
    reference_po.write_bytes(_catalog("Save", "Պահպանել"))

    inventory = build(
        argparse.Namespace(
            root=root,
            modules=modules,
            pot_archive=pot_archive,
            native_archive=native_archive,
            odoo_image_id="sha256:test",
            reference_root=reference,
        )
    )
    assert inventory["totals"] == {
        "modules": 3,
        "a1_modules": 1,
        "oca_modules": 1,
        "odoo_modules": 1,
        "terms": 3,
        "translated": 2,
        "missing": 1,
        "coverage_percent": pytest.approx(66.6667),
    }
    assert inventory["modules"]["a1_mod"]["origin"] == "a1"
    assert inventory["modules"]["base"]["origin"] == "odoo"
    assert inventory["modules"]["oca_mod"]["origin"] == "oca"
    assert inventory["provenance"] == {
        "current-a1-module-catalog": 1,
        "reference-global-exact:reference-module:other": 1,
    }
    assert "#. module: base" in (root / "i18n/overlays/base/hy.po").read_text(encoding="utf-8")

    status = validate(root, modules)
    assert status["complete"] is False
    assert status["totals"]["missing"] == 1
    [work_item] = (root / "i18n/work_queue.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(work_item)["msgid"] == "Needs review"


def test_legacy_machine_draft_reference_is_not_promoted_to_owner_reviewed(tmp_path):
    root = tmp_path / "repo"
    matrix = root / "data/governance/odoo_install_matrix_v0.8.json"
    matrix.parent.mkdir(parents=True)
    matrix.write_text('{"install_order": ["base"]}\n', encoding="utf-8")
    modules = root / "installed.txt"
    modules.write_text("base\n", encoding="utf-8")
    pot_archive = root / "pot.tgz"
    native_archive = root / "native.tgz"
    _archive(pot_archive, {"base/i18n/base.pot": _catalog("Open")})
    _archive(native_archive, {"base/i18n/hy_AM.po": _catalog("Open")})
    reference = root / "reference/i18n/overlays/base/hy.po"
    reference.parent.mkdir(parents=True)
    reference.write_text(
        'msgid ""\n'
        'msgstr ""\n'
        '"Language: hy_AM\\n"\n\n'
        "# A1 provenance:\n"
        "# ollama:test-model@sha256:test\n"
        "# A1 review-state: machine_draft\n"
        'msgid "Open"\n'
        'msgstr "Բացել"\n',
        encoding="utf-8",
    )

    build(
        argparse.Namespace(
            root=root,
            modules=modules,
            pot_archive=pot_archive,
            native_archive=native_archive,
            odoo_image_id="sha256:test",
            reference_root=root / "reference",
        )
    )
    overlay = (root / "i18n/overlays/base/hy.po").read_text(encoding="utf-8")
    assert "#. A1 provenance: reference-module-exact:ollama:test-model@sha256:test" in overlay
    assert "#. A1 review-state: machine_draft" in overlay
    status = validate(root, modules)
    assert status["review_states"] == {"machine_draft": 1}
    assert status["review_pending"] == 1
    assert status["production_ready"] is False


def test_later_reference_root_preserves_current_overlay_during_rebuild(tmp_path):
    root = tmp_path / "repo"
    matrix = root / "data/governance/odoo_install_matrix_v0.8.json"
    matrix.parent.mkdir(parents=True)
    matrix.write_text('{"install_order": ["base"]}\n', encoding="utf-8")
    modules = root / "installed.txt"
    modules.write_text("base\n", encoding="utf-8")
    pot_archive = root / "pot.tgz"
    native_archive = root / "native.tgz"
    _archive(pot_archive, {"base/i18n/base.pot": _catalog("Open")})
    _archive(native_archive, {"base/i18n/hy_AM.po": _catalog("Open")})

    external = tmp_path / "external/i18n/overlays/base/hy.po"
    external.parent.mkdir(parents=True)
    external.write_bytes(_catalog("Open", "Բացել հին"))
    current = root / "i18n/overlays/base/hy.po"
    current.parent.mkdir(parents=True)
    current.write_text(
        'msgid ""\n'
        'msgstr ""\n'
        '"Language: hy_AM\\n"\n\n'
        "#. A1 provenance: ollama:current@sha256:test\n"
        "#. A1 review-state: machine_draft\n"
        'msgid "Open"\n'
        'msgstr "Բացել նոր"\n',
        encoding="utf-8",
    )

    build(
        argparse.Namespace(
            root=root,
            modules=modules,
            pot_archive=pot_archive,
            native_archive=native_archive,
            odoo_image_id="sha256:test",
            reference_root=[tmp_path / "external", root],
        )
    )

    overlay = current.read_text(encoding="utf-8")
    assert 'msgstr "Բացել նոր"' in overlay
    assert 'msgstr "Բացել հին"' not in overlay
    assert "#. A1 review-state: machine_draft" in overlay
    assert validate(root, modules)["review_states"] == {"machine_draft": 1}


def test_rebuild_is_stable_and_preserves_identical_a1_owner_review(tmp_path):
    root = tmp_path / "repo"
    _manifest(root, "addons_a1", "a1_mod")
    matrix = root / "data/governance/odoo_install_matrix_v0.8.json"
    matrix.parent.mkdir(parents=True)
    matrix.write_text('{"install_order": ["a1_mod"]}\n', encoding="utf-8")
    modules = root / "installed.txt"
    modules.write_text("a1_mod\n", encoding="utf-8")
    reference = root / "reference/i18n/overlays/a1_mod/hy.po"
    reference.parent.mkdir(parents=True)
    reference.write_text(
        'msgid ""\n'
        'msgstr ""\n'
        '"Language: hy_AM\\n"\n\n'
        "#. A1 provenance: owner-approved\n"
        "#. A1 review-state: owner_reviewed_reference\n"
        'msgid "Open"\n'
        'msgstr "Բացել"\n',
        encoding="utf-8",
    )

    first_pot = root / "first-pot.tgz"
    first_native = root / "first-native.tgz"
    _archive(
        first_pot,
        {"a1_mod/i18n/a1_mod.pot": _catalog_with_timestamp("Open", "", "2026-07-19 10:00+0000")},
    )
    _archive(first_native, {"a1_mod/i18n/hy_AM.po": _catalog("Open", "Բացել")})
    first = build(
        argparse.Namespace(
            root=root,
            modules=modules,
            pot_archive=first_pot,
            native_archive=first_native,
            odoo_image_id="sha256:test",
            reference_root=root / "reference",
        )
    )
    first_pot_bytes = (root / "i18n/exact_pot/a1_mod.pot").read_bytes()
    first_overlay = (root / "i18n/overlays/a1_mod/hy.po").read_bytes()

    second_pot = root / "second-pot.tgz"
    _archive(
        second_pot,
        {"a1_mod/i18n/a1_mod.pot": _catalog_with_timestamp("Open", "", "2026-07-19 17:19+0000")},
    )
    second = build(
        argparse.Namespace(
            root=root,
            modules=modules,
            pot_archive=second_pot,
            native_archive=first_native,
            odoo_image_id="sha256:test",
            reference_root=root,
        )
    )

    overlay = (root / "i18n/overlays/a1_mod/hy.po").read_text(encoding="utf-8")
    assert first["graph_sha256"] == second["graph_sha256"]
    assert first_pot_bytes == (root / "i18n/exact_pot/a1_mod.pot").read_bytes()
    assert first_overlay == overlay.encode()
    assert "POT-Creation-Date: 2026-07-19 11:28+0000" in (root / "i18n/exact_pot/a1_mod.pot").read_text(
        encoding="utf-8"
    )
    assert "#. A1 provenance: reference-module-exact:owner-approved" in overlay
    assert "reference-module-exact:reference-module-exact:" not in overlay
    assert validate(root, modules)["review_states"] == {"owner_reviewed_reference": 1}


def test_changed_a1_translation_does_not_inherit_owner_review(tmp_path):
    native = PoEntry(msgid="Open", msgstr="Բացել նոր")
    reviewed = PoEntry(msgid="Open", msgstr="Բացել")
    selected = _a1_candidate_order(
        native,
        (
            reviewed,
            "reference-module-exact:owner-approved",
            "owner_reviewed_reference",
        ),
        (None, "reference-global-exact", "existing_unreviewed"),
    )

    assert selected[0] == (
        native,
        "current-a1-module-catalog",
        "automated_qa_only",
    )


def test_a1_module_catalog_wins_when_database_export_loses_shared_label(tmp_path):
    root = tmp_path / "repo"
    _manifest(root, "addons_a1", "a1_mod")
    module_catalog = root / "addons_a1/a1_mod/i18n/hy.po"
    module_catalog.parent.mkdir(parents=True)
    module_catalog.write_bytes(_catalog("Partner Name", "Գործընկերոջ անվանում"))
    matrix = root / "data/governance/odoo_install_matrix_v0.8.json"
    matrix.parent.mkdir(parents=True)
    matrix.write_text('{"install_order": ["a1_mod"]}\n', encoding="utf-8")
    modules = root / "installed.txt"
    modules.write_text("a1_mod\n", encoding="utf-8")
    pot_archive = root / "pot.tgz"
    native_archive = root / "native.tgz"
    _archive(pot_archive, {"a1_mod/i18n/a1_mod.pot": _catalog("Partner Name")})
    _archive(native_archive, {"a1_mod/i18n/hy_AM.po": _catalog("Partner Name")})

    inventory = build(
        argparse.Namespace(
            root=root,
            modules=modules,
            pot_archive=pot_archive,
            native_archive=native_archive,
            odoo_image_id="sha256:test",
            reference_root=None,
        )
    )

    overlay = (root / "i18n/overlays/a1_mod/hy.po").read_text(encoding="utf-8")
    assert inventory["totals"]["missing"] == 0
    assert 'msgstr "Գործընկերոջ անվանում"' in overlay
    assert "#. A1 provenance: current-a1-module-catalog" in overlay


def test_conflicting_global_reference_is_not_silently_selected(tmp_path):
    root = tmp_path / "repo"
    matrix = root / "data/governance/odoo_install_matrix_v0.8.json"
    matrix.parent.mkdir(parents=True)
    matrix.write_text('{"install_order": ["base"]}\n', encoding="utf-8")
    modules = root / "installed.txt"
    modules.write_text("base\n", encoding="utf-8")
    pot_archive = root / "pot.tgz"
    native_archive = root / "native.tgz"
    _archive(pot_archive, {"base/i18n/base.pot": _catalog("Open")})
    _archive(native_archive, {"base/i18n/hy_AM.po": _catalog("Open")})
    reference = root / "reference/i18n/overlays"
    for module, translation in (("one", "Բացել"), ("two", "Բացեք")):
        path = reference / module / "hy.po"
        path.parent.mkdir(parents=True)
        path.write_bytes(_catalog("Open", translation))

    inventory = build(
        argparse.Namespace(
            root=root,
            modules=modules,
            pot_archive=pot_archive,
            native_archive=native_archive,
            odoo_image_id="sha256:test",
            reference_root=root / "reference",
        )
    )
    assert inventory["totals"]["translated"] == 0
    assert inventory["reference_conflicting_identities"] == 1
    [row] = (root / "i18n/work_queue.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(row)["reference_conflict"] is True


def test_installed_module_without_terms_is_explicitly_inventoried(tmp_path):
    root = tmp_path / "repo"
    matrix = root / "data/governance/odoo_install_matrix_v0.8.json"
    matrix.parent.mkdir(parents=True)
    matrix.write_text('{"install_order": ["shell"]}\n', encoding="utf-8")
    modules = root / "installed.txt"
    modules.write_text("shell\n", encoding="utf-8")
    pot_archive = root / "pot.tgz"
    native_archive = root / "native.tgz"
    _archive(pot_archive, {})
    _archive(native_archive, {})

    inventory = build(
        argparse.Namespace(
            root=root,
            modules=modules,
            pot_archive=pot_archive,
            native_archive=native_archive,
            odoo_image_id="sha256:test",
            reference_root=None,
        )
    )
    assert inventory["modules"]["shell"]["source_export_state"] == "no_terms"
    assert inventory["modules"]["shell"]["terms"] == 0
    assert validate(root, modules)["complete"] is True


def _scoped_graph(root: Path) -> Path:
    """A 3-module graph where oca_mod is deliberately left untranslated."""
    _manifest(root, "addons_a1", "a1_mod")
    _manifest(root, "addons_oca/repo", "oca_mod")
    matrix = root / "data/governance/odoo_install_matrix_v0.8.json"
    matrix.parent.mkdir(parents=True)
    matrix.write_text('{"install_order": ["a1_mod"]}\n', encoding="utf-8")
    modules = root / "installed.txt"
    modules.write_text("a1_mod\nbase\noca_mod\n", encoding="utf-8")
    pot_archive = root / "pot.tgz"
    _archive(
        pot_archive,
        {
            "a1_mod/i18n/a1_mod.pot": _catalog("A1 label"),
            "base/i18n/base.pot": _catalog("Save"),
            "oca_mod/i18n/oca_mod.pot": _catalog("Needs review"),
        },
    )
    native_archive = root / "native.tgz"
    _archive(
        native_archive,
        {
            "a1_mod/i18n/hy_AM.po": _catalog("A1 label", "A1 պիտակ"),
            "base/i18n/hy_AM.po": _catalog("Save"),
            "oca_mod/i18n/hy_AM.po": _catalog("Needs review"),
        },
    )
    reference = root / "reference"
    reference_po = reference / "i18n/overlays/other/hy.po"
    reference_po.parent.mkdir(parents=True)
    reference_po.write_bytes(_catalog("Save", "Պահպանել"))
    build(
        argparse.Namespace(
            root=root,
            modules=modules,
            pot_archive=pot_archive,
            native_archive=native_archive,
            odoo_image_id="sha256:test",
            reference_root=reference,
        )
    )
    return modules


def test_subset_scope_excludes_uninstalled_modules_from_the_gate(tmp_path):
    """A module that is not installed cannot hold back a scoped import.

    This is the whole point of the scoped path: the live databases install a
    subset of the certified graph, and an incomplete module they never load
    is irrelevant to what gets imported into them.
    """
    root = tmp_path / "repo"
    _scoped_graph(root)

    installed = root / "live_installed.txt"
    installed.write_text("a1_mod\nbase\n", encoding="utf-8")

    status = validate(root, installed, scope="subset")

    assert status["scope"] == "subset"
    assert status["scoped_modules"] == ["a1_mod", "base"]
    assert status["totals"]["modules"] == 2
    assert status["modules"]["base"]["overlay_sha256"] == sha256_file(
        root / "i18n/overlays/base/hy.po"
    )
    assert status["issues"] == []
    assert status["structurally_complete"] is True
    # oca_mod is untranslated but not installed, so it must not appear.
    assert "oca_mod" not in status["modules"]


def test_exact_scope_remains_the_fail_closed_default(tmp_path):
    """Scoping must be opt-in; the default equality gate is unchanged."""
    root = tmp_path / "repo"
    _scoped_graph(root)

    installed = root / "live_installed.txt"
    installed.write_text("a1_mod\nbase\n", encoding="utf-8")

    with pytest.raises(TranslationGraphError, match="does not match installed modules"):
        validate(root, installed)
    with pytest.raises(TranslationGraphError, match="does not match installed modules"):
        validate(root, installed, scope="exact")


def test_subset_scope_refuses_modules_outside_the_certified_graph(tmp_path):
    """An installed module with no certified overlay must fail closed."""
    root = tmp_path / "repo"
    _scoped_graph(root)

    installed = root / "live_installed.txt"
    installed.write_text("a1_mod\nbase\nrogue_mod\n", encoding="utf-8")

    with pytest.raises(TranslationGraphError, match="rogue_mod"):
        validate(root, installed, scope="subset")


def test_subset_scope_still_holds_when_a_scoped_module_is_incomplete(tmp_path):
    """Scoping narrows the gate; it does not lower it."""
    root = tmp_path / "repo"
    _scoped_graph(root)

    installed = root / "live_installed.txt"
    installed.write_text("a1_mod\nbase\noca_mod\n", encoding="utf-8")

    status = validate(root, installed, scope="subset")

    assert status["scoped_modules"] == ["a1_mod", "base", "oca_mod"]
    assert status["structurally_complete"] is False
    assert status["production_ready"] is False


def test_subset_scope_refuses_a_symbolic_overlay(tmp_path):
    root = tmp_path / "repo"
    _scoped_graph(root)
    installed = root / "live_installed.txt"
    installed.write_text("a1_mod\nbase\n", encoding="utf-8")
    overlay = root / "i18n/overlays/base/hy.po"
    external = tmp_path / "external.po"
    external.write_bytes(overlay.read_bytes())
    overlay.unlink()
    overlay.symlink_to(external)

    status = validate(root, installed, scope="subset")

    assert status["structurally_complete"] is False
    assert status["issues"] == ["base: symbolic Armenian overlay is forbidden"]


def test_unknown_scope_is_rejected(tmp_path):
    root = tmp_path / "repo"
    installed = _scoped_graph(root)

    with pytest.raises(TranslationGraphError, match="unsupported scope"):
        validate(root, installed, scope="everything")
