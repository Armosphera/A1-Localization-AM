import importlib.util
import sys
import types
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / "addons_a1" / "a1_l10n_am_coa_reference"
MIGRATION = ADDON / "migrations" / "19.0.1.3.0" / "post-migrate.py"
EXPECTED_HASH = "6cb38cdcf79b9f5f4a439ee2c1c41366e0e562148ba4f4e671768f67ea0ef2c3"


class FakeSource:
    def __init__(self, document_hash, notes="legacy"):
        self.document_hash = document_hash
        self.notes = notes
        self.context = {}
        self.writes = []

    def with_context(self, **context):
        self.context = context
        return self

    def write(self, values):
        self.writes.append(dict(values))
        for key, value in values.items():
            setattr(self, key, value)


class FakeEnvironment:
    def __init__(self, source):
        self.source = source
        self.refs = []

    def ref(self, xmlid, raise_if_not_found=False):
        self.refs.append((xmlid, raise_if_not_found))
        return self.source


def _load_migration(monkeypatch, source):
    environment = FakeEnvironment(source)
    odoo = types.ModuleType("odoo")
    odoo.SUPERUSER_ID = 1
    odoo.api = types.SimpleNamespace(Environment=lambda cr, uid, context: environment)
    monkeypatch.setitem(sys.modules, "odoo", odoo)
    spec = importlib.util.spec_from_file_location("a1_test_coa_post_migrate", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, environment


def test_manifest_version_has_matching_migration_directory():
    manifest = (ADDON / "__manifest__.py").read_text(encoding="utf-8")
    assert "'version': '19.0.1.3.0'" in manifest
    assert MIGRATION.is_file()


def test_fresh_install_source_identity_matches_upgrade_target(monkeypatch):
    migration, _environment = _load_migration(monkeypatch, FakeSource(EXPECTED_HASH))
    root = ET.parse(ADDON / "data" / "coa_source.xml").getroot()
    source = root.find("./record[@id='a1_coa_source_arlis_39n_2026']")
    fields = {field.attrib["name"]: field.text for field in source.findall("field")}

    assert fields["document_hash"] == migration.TARGET_DOCUMENT_HASH
    assert fields["notes"] == migration.TARGET_NOTES


def test_migration_updates_only_known_placeholder(monkeypatch):
    source = FakeSource("pending_full_extraction_hash")
    migration, environment = _load_migration(monkeypatch, source)

    migration.migrate(object(), "19.0.1.2.0")

    assert environment.refs == [(migration.SOURCE_XMLID, False)]
    assert source.document_hash == EXPECTED_HASH
    assert "961-row hash-bound candidate" in source.notes
    assert source.context == {"a1_coa_source_migration": True}
    assert len(source.writes) == 1


def test_migration_is_idempotent_for_exact_source(monkeypatch):
    source = FakeSource(EXPECTED_HASH)
    migration, _environment = _load_migration(monkeypatch, source)
    source.notes = migration.TARGET_NOTES

    migration.migrate(object(), "19.0.1.2.0")

    assert source.writes == []


def test_migration_rejects_unknown_source_hash(monkeypatch):
    source = FakeSource("f" * 64)
    migration, _environment = _load_migration(monkeypatch, source)

    with pytest.raises(RuntimeError, match="unknown ARLIS COA source hash"):
        migration.migrate(object(), "19.0.1.2.0")
    assert source.writes == []


def test_migration_rejects_missing_source_record(monkeypatch):
    migration, _environment = _load_migration(monkeypatch, None)

    with pytest.raises(RuntimeError, match="source record .* is missing"):
        migration.migrate(object(), "19.0.1.2.0")
