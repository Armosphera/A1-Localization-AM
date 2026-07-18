from pathlib import Path

from odoo.modules.module import load_script
from odoo.tests.common import TransactionCase, tagged


EXPECTED_SOURCE_HASH = "6cb38cdcf79b9f5f4a439ee2c1c41366e0e562148ba4f4e671768f67ea0ef2c3"


@tagged("post_install", "-at_install", "a1_install")
class TestA1CoaSeed(TransactionCase):
    def test_active_coa_version_and_classes_exist(self):
        version = self.env["a1.coa.version"].search([("is_active", "=", True)], limit=1)
        self.assertTrue(version, "An active Armenian COA reference version must be loaded")
        classes = self.env["a1.coa.account"].search([("version_id", "=", version.id)]).mapped("class_code")
        self.assertEqual(set(classes), set(str(i) for i in range(1, 10)))
        self.assertEqual(len(classes), 9, "Unreviewed full COA candidates must not enter the installed seed")

    def test_exact_arlis_source_hash_is_installed(self):
        source = self.env.ref("a1_l10n_am_coa_reference.a1_coa_source_arlis_39n_2026")
        self.assertEqual(source.document_hash, EXPECTED_SOURCE_HASH)
        self.assertIn("961-row hash-bound candidate", source.notes)

    def test_upgrade_migration_rebinds_only_known_legacy_source_hash(self):
        source = self.env.ref("a1_l10n_am_coa_reference.a1_coa_source_arlis_39n_2026")
        source.write({"document_hash": "pending_full_extraction_hash", "notes": "legacy placeholder"})
        migration_path = (
            Path(__file__).resolve().parents[1]
            / "migrations"
            / "19.0.1.3.0"
            / "post-migrate.py"
        )
        migration = load_script(str(migration_path), "a1_l10n_am_coa_reference_test_migration")

        migration.migrate(self.env.cr, "19.0.1.2.0")

        source.invalidate_recordset(["document_hash", "notes"])
        self.assertEqual(source.document_hash, EXPECTED_SOURCE_HASH)
        self.assertIn("promotion requires a clean finance review", source.notes)

    def test_armenian_coa_action_translation_is_loaded(self):
        action = self.env.ref(
            "a1_l10n_am_coa_reference.a1_coa_account_action"
        ).with_context(lang="hy_AM")

        self.assertEqual(action.name, "A1 պաշտոնական հաշվային պլանի տեղեկատու")
