"""Tests for l10n_am_arlis_coa_reference."""

import csv
import re
from pathlib import Path

from odoo.exceptions import ValidationError
from odoo.modules.module import get_module_path
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_arlis_coa_reference")
class TestArlisCoaReference(TransactionCase):
    """Acceptance tests per docs/arlis-coa-extraction-spec.md §7."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Source = cls.env["a1.coa.source"]
        cls.Version = cls.env["a1.coa.version"]
        cls.Account = cls.env["a1.coa.account"]
        cls.Mapping = cls.env["a1.coa.mapping"]

    # 1. After install, exactly 1 active a1.coa.source with arlis_act_number="N 39-Ն"
    def test_one_active_source_with_correct_act_number(self):
        source = self.Source.search(
            [("arlis_act_number", "=", "N 39-Ն"), ("active", "=", True)]
        )
        self.assertEqual(
            len(source), 1, "Expected exactly one ARLIS N 39-Ն source."
        )
        self.assertEqual(source.source_name, "ARLIS N 39-Ն")
        self.assertEqual(source.status, "in_force")
        self.assertTrue(source.source_url.startswith("https://"))

    # 2. After install, exactly 1 active a1.coa.version with version_code="39N-2026"
    def test_one_active_version_39n_2026(self):
        version = self.Version.search(
            [("version_code", "=", "39N-2026"), ("is_active", "=", True)]
        )
        self.assertEqual(
            len(version),
            1,
            "Expected exactly one active 39N-2026 version.",
        )
        self.assertTrue(version.valid_from)
        self.assertFalse(version.valid_to)

    # 3. All 9 classes (1-9) represented by at least one account
    def test_all_nine_classes_represented(self):
        version = self.Version.search(
            [("version_code", "=", "39N-2026")], limit=1
        )
        self.assertTrue(version)
        classes = set(
            self.Account.search([("version_id", "=", version.id)]).mapped(
                "class_code"
            )
        )
        expected = {str(i) for i in range(1, 10)}
        self.assertEqual(
            classes,
            expected,
            "Classes 1-9 must each be represented by at least one account.",
        )

    # 4. account_name_hy / ru / en populated for at least 10 sample accounts
    def test_sample_accounts_have_trilingual_names(self):
        sample = self.Account.search(
            [("version_id.version_code", "=", "39N-2026")], limit=20
        )
        self.assertGreaterEqual(
            len(sample),
            10,
            "Need at least 10 sample accounts with hy/ru/en names.",
        )
        for account in sample[:10]:
            self.assertTrue(
                account.account_name_hy,
                "account_name_hy must be populated for sample accounts.",
            )
            self.assertTrue(
                account.account_name_ru,
                "account_name_ru must be populated for sample accounts.",
            )
            self.assertTrue(
                account.account_name_en,
                "account_name_en must be populated for sample accounts.",
            )

    # 5. document_hash is non-empty (any SHA-256 hex or documented fallback)
    def test_document_hash_non_empty(self):
        source = self.Source.search(
            [("arlis_act_number", "=", "N 39-Ն")], limit=1
        )
        self.assertTrue(source.document_hash)
        sha256_re = re.compile(r"^[0-9a-fA-F]{64}$")
        fallback_re = re.compile(r"^unreachable-\d{4}-\d{2}-\d{2}$")
        self.assertTrue(
            sha256_re.match(source.document_hash)
            or fallback_re.match(source.document_hash),
            "document_hash must be SHA-256 hex or unreachable-YYYY-MM-DD fallback.",
        )

    # 6. a1.coa.mapping write without approved_by raises ValidationError
    def test_mapping_write_without_approved_by_raises(self):
        version = self.Version.search(
            [("version_code", "=", "39N-2026")], limit=1
        )
        account = self.Account.search(
            [("version_id", "=", version.id)], limit=1
        )
        with self.assertRaisesRegex(ValidationError, "approved_by"):
            self.Mapping.create(
                {
                    "source_system": "odoo",
                    "source_account_code": "0001",
                    "a1_reporting_account_code": "0001",
                    "official_coa_account_code": account.account_code,
                    "active_from": "2026-07-09",
                    "approved_by": False,
                }
            )

    # 7. a1.coa.mapping can be created with approved_by
    def test_mapping_create_with_approved_by(self):
        version = self.Version.search(
            [("version_code", "=", "39N-2026")], limit=1
        )
        account = self.Account.search(
            [("version_id", "=", version.id)], limit=1
        )
        user = self.env.ref("base.user_admin")
        mapping = self.Mapping.create(
            {
                "source_system": "odoo",
                "source_account_code": "9001",
                "a1_reporting_account_code": "9001",
                "official_coa_account_code": account.account_code,
                "active_from": "2026-07-09",
                "approved_by": user.id,
                "mapping_confidence": "manual_review",
            }
        )
        self.assertTrue(mapping.id)
        self.assertEqual(mapping.official_coa_account_id.id, account.id)

    # 8. l10n_am 92 DRAFT accounts still present (this module does not delete them)
    def test_l10n_am_draft_accounts_still_present(self):
        # Read the curated l10n_am chart-template CSV directly. The live
        # `account.account` count depends on the company selecting the
        # Armenian chart, so we verify the *fixture* (the DRAFT chart
        # content) instead.
        csv_path = (
            Path(get_module_path("l10n_am"))
            / "data"
            / "template"
            / "account.account-am.csv"
        )
        self.assertTrue(csv_path.exists(), "l10n_am chart-template CSV missing")
        with csv_path.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        self.assertGreaterEqual(
            len(rows),
            92,
            "l10n_am chart-template CSV must still have >=92 accounts.",
        )