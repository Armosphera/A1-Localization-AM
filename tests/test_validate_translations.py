from pathlib import Path

from scripts.generate_translation_coverage_report import parse_po as parse_coverage
from scripts.sync_a1_hy_catalogs import build_catalog, synchronize
from scripts.validate_translations import placeholders, parse_po, validate_po

ROOT = Path(__file__).resolve().parents[1]


def test_valid_po_has_no_blocking_issues():
    issues = validate_po(ROOT / "tests" / "fixtures" / "translations" / "hy_valid.po")
    assert not [issue for issue in issues if issue.severity == "blocking"]


def test_invalid_po_detects_placeholder_and_tag_mismatch():
    issues = validate_po(ROOT / "tests" / "fixtures" / "translations" / "hy_invalid.po")
    codes = {issue.code for issue in issues}
    assert "printf_placeholder_mismatch" in codes
    assert "html_tag_mismatch" in codes


def test_printf_parser_ignores_natural_percent_phrases_but_preserves_escaped_percent():
    assert placeholders("Displayed as % of total")[0] == []
    assert placeholders("100% free")[0] == []
    assert placeholders("Field '%%(field)s' has value %(value)s")[0] == ["%%", "%(value)s"]
    assert placeholders("Field '%(field)s' has value %(value)s")[0] == ["%(field)s", "%(value)s"]


def test_po_parser_preserves_armenian_multiline_utf8_and_fuzzy_state(tmp_path):
    po_path = tmp_path / "hy.po"
    po_path.write_text(
        '''msgid ""
msgstr ""
"Language: hy\\n"

#, fuzzy
msgid ""
"Reporting ledger "
"line"
msgstr ""
"Հաշվետվական մատյանի "
"տող"
''',
        encoding="utf-8",
    )

    entries = parse_po(po_path)

    assert len(entries) == 1
    assert entries[0].msgid == "Reporting ledger line"
    assert entries[0].msgstr == "Հաշվետվական մատյանի տող"
    assert entries[0].fuzzy is True

    stats = parse_coverage(po_path, tmp_path)
    assert (stats.strings, stats.translated, stats.empty, stats.fuzzy) == (1, 0, 0, 1)


def test_catalog_builder_escapes_multiline_translation(tmp_path):
    pot_path = tmp_path / "example" / "i18n" / "example.pot"
    pot_path.parent.mkdir(parents=True)
    pot_path.write_text(
        r'''msgid ""
msgstr ""
"Language: \n"

msgid ""
"First line\n"
"Second line"
msgstr ""
''',
        encoding="utf-8",
    )

    rendered = build_catalog(
        pot_path,
        {"First line\nSecond line": "Առաջին տող\nԵրկրորդ տող"},
    )

    assert 'msgstr "Առաջին տող\\nԵրկրորդ տող"' in rendered
    assert 'msgstr "Առաջին տող\nԵրկրորդ տող"' not in rendered


def test_a1_armenian_catalogs_match_their_module_templates():
    templates = [
        (path, parse_po(path))
        for path in sorted((ROOT / "addons_a1").glob("*/i18n/*.pot"))
    ]
    templates = [(path, entries) for path, entries in templates if entries]
    expected_terms = {entry.msgid for _path, entries in templates for entry in entries}
    messages = synchronize(
        ROOT / "addons_a1",
        ROOT
        / "addons_a1"
        / "a1_hy_translation_pack"
        / "glossary"
        / "a1_hy_translation_memory.json",
        write=False,
    )

    assert any(
        f"verified {len(templates)} module catalog(s), "
        f"{len(expected_terms)} unique terms" in message
        for message in messages
    )
    assert not list((ROOT / "addons_a1").glob("*/i18n/hy_AM.po"))
