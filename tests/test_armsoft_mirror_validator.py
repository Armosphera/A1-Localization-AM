"""Static release-boundary regression for the Armsoft source mirror."""

from scripts.validate_armsoft_mirror import _active_catalog_entries, validate


def test_armsoft_mirror_static_contract_is_valid():
    assert validate() == []


def test_translation_catalog_parser_requires_bound_nonempty_entries():
    entries = _active_catalog_entries(
        '#. module: sample\n#: code:addons/sample.py:0\nmsgid "Source"\nmsgstr "Թարգմանություն"\n'
    )

    assert entries == {"Source": ("Թարգմանություն", True)}
