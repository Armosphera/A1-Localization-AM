from pathlib import Path

from scripts.generate_translation_coverage_report import parse_po as parse_coverage
from scripts.sync_a1_hy_catalogs import synchronize
from scripts.validate_translations import parse_po, validate_po

ROOT = Path(__file__).resolve().parents[1]


def test_valid_po_has_no_blocking_issues():
    issues = validate_po(ROOT / "tests" / "fixtures" / "translations" / "hy_valid.po")
    assert not [issue for issue in issues if issue.severity == "blocking"]


def test_invalid_po_detects_placeholder_and_tag_mismatch():
    issues = validate_po(ROOT / "tests" / "fixtures" / "translations" / "hy_invalid.po")
    codes = {issue.code for issue in issues}
    assert "printf_placeholder_mismatch" in codes
    assert "html_tag_mismatch" in codes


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


def test_a1_armenian_catalogs_match_their_module_templates():
    messages = synchronize(
        ROOT / "addons_a1",
        ROOT
        / "addons_a1"
        / "a1_hy_translation_pack"
        / "glossary"
        / "a1_hy_translation_memory.json",
        write=False,
    )

    assert any("217 unique terms" in message for message in messages)
    assert not list((ROOT / "addons_a1").glob("*/i18n/hy_AM.po"))
