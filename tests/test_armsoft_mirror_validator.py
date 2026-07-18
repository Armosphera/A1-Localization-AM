"""Static release-boundary regression for the Armsoft source mirror."""

import copy
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml
from a1_armsoft_mirror.linux_certification import load_linux_certification_lock

from scripts.validate_armsoft_mirror import (
    _active_catalog_entries,
    _validate_linux_development_status,
    validate,
)

ROOT = Path(__file__).resolve().parents[1]
TRACE_MODULE = ROOT / "addons_a1" / "a1_suite_armsoft_trace"


def test_armsoft_mirror_static_contract_is_valid():
    assert validate() == []


def test_value_free_linux_matrix_is_exact_tree_bound_and_cannot_overclaim():
    development = yaml.safe_load((ROOT / "release/armsoft_mirror_development.yml").read_text(encoding="utf-8"))
    status = development["connector"]["linux_certification"]
    _lock, lock_sha256 = load_linux_certification_lock(
        ROOT / "packaging/armsoft_linux_cert/lock.json",
        ROOT / "packaging/armsoft_linux_cert/lock.sha256",
    )

    assert _validate_linux_development_status(status, lock_sha256=lock_sha256) == []
    for field, value in (
        ("connector_tree_sha256", "0" * 64),
        ("matrix_receipt_sha256", "0" * 64),
        ("production_customer_certified", True),
        ("microsoft_odbc_driver_certified", True),
    ):
        candidate = copy.deepcopy(status)
        candidate[field] = value
        assert _validate_linux_development_status(candidate, lock_sha256=lock_sha256) == [
            "Armsoft Linux development evidence is stale or overclaims certification"
        ]


def test_translation_catalog_parser_requires_bound_nonempty_entries():
    entries = _active_catalog_entries(
        '#. module: sample\n#: code:addons/sample.py:0\nmsgid "Source"\nmsgstr "Թարգմանություն"\n'
    )

    assert entries == {"Source": ("Թարգմանություն", True)}


def test_deleted_document_status_is_visible_and_bilingual():
    template = ET.parse(TRACE_MODULE / "static" / "src" / "trace" / "trace.xml").getroot()
    status_terms = {
        (element.text or "").strip(): element.attrib.get("t-if") or element.attrib.get("t-elif")
        for element in template.iter("span")
        if (element.text or "").strip() in {"Deleted", "Registered", "Not registered"}
    }
    small_terms = {
        (element.text or "").strip(): element.attrib.get("t-if")
        for element in template.iter("small")
    }

    assert status_terms == {
        "Deleted": "record.payload.is_deleted",
        "Registered": "record.payload.is_registered",
        "Not registered": None,
    }
    assert small_terms["Excluded from financial reporting"] == (
        "!record.payload.financial_reporting_eligible"
    )
    for language in ("hy", "ru"):
        entries = _active_catalog_entries(
            (TRACE_MODULE / "i18n" / f"{language}.po").read_text(encoding="utf-8")
        )
        for term in {
            "Deleted",
            "Excluded from financial reporting",
            "Not registered",
            "Registered",
            "Source status",
        }:
            assert entries[term][0]
