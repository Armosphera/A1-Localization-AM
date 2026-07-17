from __future__ import annotations

import copy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts import fetch_oca


class TestOcaSourceLock(unittest.TestCase):
    def test_current_lock_has_all_certified_pack_profiles(self):
        pins = fetch_oca.load_pins()

        self.assertEqual(
            {pin["module"] for pin in pins},
            {
                "auditlog",
                "auth_session_timeout",
                "barcodes_generator_abstract",
                "barcodes_generator_product",
                "base_exception",
                "base_location",
                "base_territory",
                "base_tier_validation",
                "fieldservice",
                "fieldservice_calendar",
                "fieldservice_kanban_info",
                "fieldservice_portal",
                "fieldservice_recurring",
                "helpdesk_mgmt",
                "helpdesk_product",
                "helpdesk_type",
                "queue_job",
                "mrp_bom_tracking",
                "mrp_warehouse_calendar",
                "quality_control_oca",
                "report_xlsx",
                "base_revision",
                "purchase_order_type",
                "purchase_reception_status",
                "purchase_request",
                "purchase_request_tier_validation",
                "purchase_security",
                "purchase_tier_validation",
                "project_key",
                "project_milestone_status",
                "project_pivot",
                "project_task_code",
                "project_task_description_template",
                "sale_delivery_state",
                "sale_exception",
                "sale_order_revision",
                "sale_order_type",
                "sign_oca",
                "stock_inventory",
                "stock_no_negative",
                "stock_picking_tier_validation",
                "stock_request",
                "stock_request_purchase",
                "stock_warehouse_calendar",
                "web_responsive",
            },
        )
        defaults = [pin for pin in pins if pin["distribution_tier"] == "default"]
        optional = [pin for pin in pins if pin["distribution_tier"] == "optional"]
        held = [pin for pin in pins if pin["distribution_tier"] == "held"]
        self.assertEqual(len(defaults), 14)
        self.assertTrue(all(pin["maturity"] not in {"Alpha", "Beta"} for pin in defaults))
        self.assertEqual(len(optional), 21)
        self.assertEqual(len(held), 10)
        self.assertTrue(all(pin["hold_reason"].strip() for pin in held))
        self.assertEqual(
            {pin["module"] for pin in optional if pin["maturity"] == "Alpha"},
            {"stock_picking_tier_validation"},
        )
        self.assertTrue(
            all(pin["maturity"] == "Beta" for pin in optional if pin["maturity"] != "Alpha")
        )
        self.assertEqual(
            {pin["pack"] for pin in pins},
            {
                "core-operations",
                "documents-sign",
                "barcode",
                "manufacturing-quality",
                "project-service",
                "sales-procurement-warehouse",
            },
        )
        self.assertEqual(
            {pack: sum(pin["pack"] == pack for pin in pins) for pack in {pin["pack"] for pin in pins}},
            {
                "barcode": 2,
                "core-operations": 8,
                "documents-sign": 1,
                "manufacturing-quality": 3,
                "project-service": 14,
                "sales-procurement-warehouse": 17,
            },
        )

        runtime_dependencies = fetch_oca.load_runtime_dependencies()
        self.assertEqual(len(runtime_dependencies), 2)
        by_name = {dependency["name"]: dependency for dependency in runtime_dependencies}
        self.assertEqual(by_name["openupgradelib"]["required_by"], ["queue_job"])
        self.assertEqual(
            by_name["python-barcode"]["required_by"],
            ["barcodes_generator_abstract"],
        )
        self.assertEqual(by_name["python-barcode"]["license"], "MIT")
        for dependency in runtime_dependencies:
            fetch_oca.verify_runtime_dependency(dependency)

    def test_active_lock_policy_is_fail_closed(self):
        document = fetch_oca.yaml.safe_load(fetch_oca.DEFAULT_PINS.read_text(encoding="utf-8"))
        document["policy"]["default_profile_allows_prerelease"] = True
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "pins.yml"
            path.write_text(fetch_oca.yaml.safe_dump(document), encoding="utf-8")
            with self.assertRaises(fetch_oca.OcaSourceError):
                fetch_oca.load_pins(path)

    def test_validate_only_never_materializes_sources(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "vendors"
            result = subprocess.run(
                [
                    sys.executable,
                    str(fetch_oca.ROOT / "scripts/fetch_oca.py"),
                    "--validate-only",
                    "--target",
                    str(target),
                ],
                cwd=fetch_oca.ROOT,
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertFalse(target.exists())

    def test_pin_schema_rejects_non_oca_urls_and_non_19_versions(self):
        pin = {
            "repo": "OCA/example",
            "url": "http://example.invalid/repository.git",
            "branch": "19.0",
            "commit": "a" * 40,
            "module": "example_module",
            "tree_sha": "b" * 40,
            "content_sha256": "c" * 64,
            "manifest_version": "19.0.1.0.0",
            "license": "AGPL-3",
            "maturity": "Production/Stable",
            "pack": "test-pack",
            "distribution_tier": "default",
            "corresponding_source_required": True,
            "certified_at": "2026-07-10",
        }
        with self.assertRaises(fetch_oca.OcaSourceError):
            fetch_oca.validate_pin(pin)

    def test_prerelease_module_cannot_enter_default_profile(self):
        pin = {
            "repo": "OCA/example",
            "url": "https://github.com/OCA/example.git",
            "branch": "19.0",
            "commit": "a" * 40,
            "module": "example_module",
            "tree_sha": "b" * 40,
            "content_sha256": "c" * 64,
            "manifest_version": "19.0.1.0.0",
            "license": "LGPL-3",
            "maturity": "Beta",
            "pack": "test-pack",
            "distribution_tier": "default",
            "corresponding_source_required": False,
            "certified_at": "2026-07-10",
        }

        with self.assertRaises(fetch_oca.OcaSourceError):
            fetch_oca.validate_pin(pin)
        pin["url"] = "https://github.com/OCA/example.git"
        pin["manifest_version"] = "18.0.1.0.0"
        with self.assertRaises(fetch_oca.OcaSourceError):
            fetch_oca.validate_pin(pin)

    def test_agpl_corresponding_source_flag_cannot_be_dropped(self):
        pin = copy.deepcopy(fetch_oca.load_pins()[0])
        pin["corresponding_source_required"] = False

        with self.assertRaises(fetch_oca.OcaSourceError):
            fetch_oca.validate_pin(pin)

    def test_held_pin_requires_an_exact_reason(self):
        pin = copy.deepcopy(fetch_oca.load_pins()[0])
        pin["distribution_tier"] = "held"

        with self.assertRaises(fetch_oca.OcaSourceError, msg=pin["module"]):
            fetch_oca.validate_pin(pin)

        pin["hold_reason"] = "upstream runtime test failure"
        self.assertIs(fetch_oca.validate_pin(pin), pin)

    def test_vendored_runtime_hash_mismatch_fails_closed(self):
        dependency = copy.deepcopy(fetch_oca.load_runtime_dependencies()[0])
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for field in ("wheel", "source_archive", "license_file"):
                path = root / dependency[field]
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"not the locked artifact")

            with self.assertRaises(fetch_oca.OcaSourceError):
                fetch_oca.verify_runtime_dependency(dependency, root)

    def test_vendored_runtime_rejects_an_unreviewed_license(self):
        document = fetch_oca.yaml.safe_load(
            fetch_oca.DEFAULT_PINS.read_text(encoding="utf-8")
        )
        document["runtime_dependencies"][0]["license"] = "LicenseRef-Unknown"
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "pins.yml"
            path.write_text(fetch_oca.yaml.safe_dump(document), encoding="utf-8")

            with self.assertRaises(fetch_oca.OcaSourceError):
                fetch_oca.load_runtime_dependencies(path)

    def test_directory_digest_is_stable_and_content_sensitive(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            (directory / "models").mkdir()
            source = directory / "models" / "example.py"
            source.write_text("VALUE = 1\n", encoding="utf-8")
            first = fetch_oca.directory_digest(directory)
            second = fetch_oca.directory_digest(directory)
            self.assertEqual(first, second)
            source.write_text("VALUE = 2\n", encoding="utf-8")
            self.assertNotEqual(first, fetch_oca.directory_digest(directory))

    def test_directory_digest_ignores_generated_python_cache(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            source = directory / "example.py"
            source.write_text("VALUE = 1\n", encoding="utf-8")
            expected = fetch_oca.directory_digest(directory)
            cache = directory / "__pycache__"
            cache.mkdir()
            (cache / "example.cpython-314.pyc").write_bytes(b"generated bytecode")

            self.assertEqual(fetch_oca.directory_digest(directory), expected)

    def test_groups_modules_from_the_same_exact_repository_commit(self):
        pins = [
            {"url": "https://github.com/OCA/one.git", "commit": "a" * 40},
            {"url": "https://github.com/OCA/one.git", "commit": "a" * 40},
            {"url": "https://github.com/OCA/two.git", "commit": "b" * 40},
            {"url": "https://github.com/OCA/one.git", "commit": "c" * 40},
        ]

        groups = fetch_oca.group_pins(pins)

        self.assertEqual([len(group) for group in groups], [2, 1, 1])
        self.assertIs(groups[0][0], pins[0])
        self.assertIs(groups[0][1], pins[1])
