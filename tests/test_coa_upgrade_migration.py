import importlib.util
import sys
import types
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / "addons_a1" / "a1_l10n_am_coa_reference"
MIGRATION = ADDON / "migrations" / "19.0.1.4.0" / "post-migrate.py"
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


class FakeVersion:
    id = 7


class FakeAccount:
    def __init__(self, code, version):
        self.account_code = code
        self.class_code = code[0]
        self.version_id = version
        self.account_name_hy = (
            "Ոչ ընթացիկ նյութական ակտիվների կառուցման (ստեղծման) ծախսումներ" if code == "821" else f"Հաշիվ {code}"
        )
        self.normal_balance = "off_balance" if code == "959" else "debit"


class FakeRecordSet(list):
    def mapped(self, field):
        return [getattr(record, field) for record in self]

    def exists(self):
        return self


class FakeModelData:
    def __init__(self, res_id):
        self.res_id = res_id


class FakeModel:
    def __init__(self, records):
        self.records = FakeRecordSet(records)

    def search(self, _domain):
        return self.records

    def browse(self, ids):
        expected = set(ids)
        return FakeRecordSet(record for index, record in enumerate(self.records, start=1) if index in expected)


class FakeEnvironment:
    def __init__(self, source, row_count=961):
        self.source = source
        self.version = FakeVersion()
        self.refs = []
        codes = [str(index) for index in range(1000, 1000 + row_count)]
        if row_count == 961:
            codes[-2:] = ["821", "959"]
            for class_code in "123456789":
                codes[int(class_code) - 1] = class_code
        accounts = [FakeAccount(code, self.version) for code in codes]
        self.models = {
            "ir.model.data": FakeModel([FakeModelData(index) for index in range(1, row_count + 1)]),
            "a1.coa.account": FakeModel(accounts),
        }

    def ref(self, xmlid, raise_if_not_found=False):
        self.refs.append((xmlid, raise_if_not_found))
        if xmlid.endswith("a1_coa_source_arlis_39n_2026"):
            return self.source
        if xmlid.endswith("a1_coa_version_arlis_39n_2026"):
            return self.version
        return None

    def __getitem__(self, model):
        return self.models[model]


def _load_migration(monkeypatch, source, row_count=961):
    environment = FakeEnvironment(source, row_count=row_count)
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
    assert "'version': '19.0.1.4.0'" in manifest
    assert MIGRATION.is_file()


def test_fresh_install_source_identity_matches_upgrade_target(monkeypatch):
    migration, _environment = _load_migration(monkeypatch, FakeSource(EXPECTED_HASH))
    root = ET.parse(ADDON / "data" / "coa_source.xml").getroot()
    source = root.find("./record[@id='a1_coa_source_arlis_39n_2026']")
    fields = {field.attrib["name"]: field.text for field in source.findall("field")}

    assert fields["document_hash"] == migration.TARGET_DOCUMENT_HASH
    assert fields["notes"] == migration.TARGET_NOTES


def test_migration_updates_promoted_notes_for_exact_source(monkeypatch):
    source = FakeSource(EXPECTED_HASH, notes="legacy class-only notes")
    migration, environment = _load_migration(monkeypatch, source)

    migration.migrate(object(), "19.0.1.3.0")

    assert environment.refs == [(migration.SOURCE_XMLID, False), (migration.VERSION_XMLID, False)]
    assert source.document_hash == EXPECTED_HASH
    assert "approved through the hash-bound H3 workflow" in source.notes
    assert source.context == {"a1_coa_source_migration": True}
    assert len(source.writes) == 1


def test_migration_rebinds_only_the_known_legacy_placeholder(monkeypatch):
    source = FakeSource("pending_full_extraction_hash", notes="legacy placeholder")
    migration, _environment = _load_migration(monkeypatch, source)

    migration.migrate(object(), "19.0.1.3.0")

    assert source.document_hash == EXPECTED_HASH
    assert source.notes == migration.TARGET_NOTES
    assert source.writes == [{"document_hash": EXPECTED_HASH, "notes": migration.TARGET_NOTES}]


def test_migration_is_idempotent_for_exact_source(monkeypatch):
    source = FakeSource(EXPECTED_HASH)
    migration, _environment = _load_migration(monkeypatch, source)
    source.notes = migration.TARGET_NOTES

    migration.migrate(object(), "19.0.1.3.0")

    assert source.writes == []


def test_migration_rejects_unknown_source_hash(monkeypatch):
    source = FakeSource("f" * 64)
    migration, _environment = _load_migration(monkeypatch, source)

    with pytest.raises(RuntimeError, match="unknown source document hash"):
        migration.migrate(object(), "19.0.1.3.0")
    assert source.writes == []


def test_migration_rejects_missing_source_record(monkeypatch):
    migration, _environment = _load_migration(monkeypatch, None)

    with pytest.raises(RuntimeError, match="COA source or version record is missing"):
        migration.migrate(object(), "19.0.1.3.0")


def test_migration_rejects_incomplete_promoted_inventory(monkeypatch):
    migration, _environment = _load_migration(monkeypatch, FakeSource(EXPECTED_HASH), row_count=960)

    with pytest.raises(RuntimeError, match="inventory is incomplete"):
        migration.migrate(object(), "19.0.1.3.0")
