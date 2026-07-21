from __future__ import annotations

from pathlib import Path

import pytest

from scripts.exact_translation_graph import TranslationGraphError
from scripts.verify_menu_overlay_coverage import parse_menu_dump, verify_menus

OVERLAY = """\
msgid ""
msgstr ""

#. module: base
#: model:ir.ui.menu,name:base.menu_settings model_terms:ir.ui.view,arch_db:base.view_x
msgid "Settings"
msgstr "Կարգավորումներ"

#. module: base
#: model:ir.ui.menu,name:base.menu_apps
msgid "Apps"
msgstr "Հավելվածներ"

#. module: base
#: model:ir.ui.menu,name:base.menu_tests
msgid "Tests"
msgstr ""
"""


def _root(tmp_path: Path) -> Path:
    overlay = tmp_path / "i18n/overlays/base/hy.po"
    overlay.parent.mkdir(parents=True)
    overlay.write_text(OVERLAY, encoding="utf-8")
    return tmp_path


def _dump(tmp_path: Path, rows: list[str]) -> Path:
    dump = tmp_path / "menus.tsv"
    dump.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return dump


def test_covered_and_already_translated_rows_pass(tmp_path):
    root = _root(tmp_path)
    dump = _dump(
        tmp_path,
        [
            "base\tmenu_settings\tSettings\t(missing)",
            "base\tmenu_apps\tApps\tՀավելվածներ",
        ],
    )
    report = verify_menus(root, dump)
    assert report["ok"] is True
    assert report["totals"]["covered_pending_import"] == 1
    assert report["totals"]["already_translated"] == 1
    assert report["issues"] == []


def test_database_drift_is_an_issue(tmp_path):
    root = _root(tmp_path)
    dump = _dump(tmp_path, ["base\tmenu_settings\tSettings\tՀիմանակն լարքեր"])
    report = verify_menus(root, dump)
    assert report["ok"] is False
    assert "drifted" in report["issues"][0]


def test_untranslated_overlay_term_is_an_issue(tmp_path):
    root = _root(tmp_path)
    dump = _dump(tmp_path, ["base\tmenu_tests\tTests\t(missing)"])
    report = verify_menus(root, dump)
    assert report["ok"] is False
    assert "untranslated" in report["issues"][0]


def test_renamed_menu_is_a_warning_not_an_issue(tmp_path):
    root = _root(tmp_path)
    dump = _dump(tmp_path, ["base\tmenu_settings\tRenamed by admin\t(missing)"])
    report = verify_menus(root, dump)
    assert report["ok"] is True
    assert "no exact overlay term" in report["warnings"][0]


def test_menu_without_xmlid_is_a_warning(tmp_path):
    root = _root(tmp_path)
    dump = _dump(tmp_path, ["(no-xmlid)\t?\tUser menu\tSomething"])
    report = verify_menus(root, dump)
    assert report["ok"] is True
    assert "no XML ID" in report["warnings"][0]


def test_module_without_overlay_is_an_issue(tmp_path):
    root = _root(tmp_path)
    dump = _dump(tmp_path, ["studio\tmenu_x\tStudio\t(missing)"])
    report = verify_menus(root, dump)
    assert report["ok"] is False
    assert "no Armenian overlay" in report["issues"][0]


def test_malformed_dump_row_is_rejected(tmp_path):
    root = _root(tmp_path)
    dump = _dump(tmp_path, ["base\tonly-two-columns"])
    with pytest.raises(TranslationGraphError, match="4 tab-separated columns"):
        verify_menus(root, dump)


def test_empty_dump_is_rejected(tmp_path):
    dump = tmp_path / "menus.tsv"
    dump.write_text("\n", encoding="utf-8")
    with pytest.raises(TranslationGraphError, match="empty"):
        parse_menu_dump(dump)
