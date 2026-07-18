from __future__ import annotations

import csv
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_static_odoo_addon_lint_passes(tmp_path):
    report = tmp_path / "static_lint.json"
    subprocess.run(
        [sys.executable, "scripts/static_odoo_addon_lint.py", "--root", ".", "--json-out", str(report)],
        cwd=ROOT,
        check=True,
    )
    data = json.loads(report.read_text(encoding="utf-8"))
    expected_addons = {
        path.parent.name
        for path in (ROOT / "addons_a1").glob("*/__manifest__.py")
    }
    assert data["ok"] is True
    assert data["addon_count"] == len(expected_addons)
    assert set(data["addons"]) == expected_addons
    assert "a1_security_lockdown" in data["addons"]
    assert "a1_suite_accounting_lockdown" in data["addons"]
    assert "a1_suite_stock_account_lockdown" in data["addons"]
    assert "a1_suite_armsoft_trace" in data["addons"]
    assert "a1_suite_pack_core_operations" in data["addons"]
    assert "a1_suite_pack_sales_procurement_warehouse" in data["addons"]
    assert "a1_suite_pack_sales_procurement_warehouse_optional" in data["addons"]
    assert "a1_suite_pack_manufacturing" in data["addons"]
    assert "a1_suite_pack_manufacturing_quality_optional" in data["addons"]
    assert "a1_suite_pack_project_service" in data["addons"]
    assert "a1_suite_pack_project_service_optional" in data["addons"]
    assert "a1_suite_pack_barcode_optional" in data["addons"]


def test_static_lint_rejects_data_csv_without_a_matching_model(tmp_path):
    addon = tmp_path / "addons_a1" / "a1_bad_csv"
    (addon / "data").mkdir(parents=True)
    (tmp_path / "data" / "governance").mkdir(parents=True)
    (addon / "__manifest__.py").write_text(
        repr(
            {
                "name": "A1 Bad CSV",
                "version": "19.0.1.0.0",
                "license": "LGPL-3",
                "depends": ["base"],
                "data": ["data/not_a_model.csv", "data/groups.xml"],
                "installable": True,
            }
        ),
        encoding="utf-8",
    )
    (addon / "models.py").write_text(
        "class Example:\n    _name = 'a1.example'\n    _sql_constraints = []\n",
        encoding="utf-8",
    )
    (addon / "data" / "not_a_model.csv").write_text("id,name\nrow,Example\n", encoding="utf-8")
    (addon / "data" / "groups.xml").write_text(
        "<odoo><record id='bad_group' model='res.groups'>"
        "<field name='name'>Bad Group</field>"
        "<field name='category_id' ref='base.module_category_hidden'/>"
        "</record></odoo>\n",
        encoding="utf-8",
    )
    (tmp_path / "data" / "governance" / "odoo_install_matrix_v0.8.json").write_text(
        json.dumps(
            {
                "install_order": ["a1_bad_csv"],
                "blocked_odoo_models_for_legacy_staging": [
                    "account.move",
                    "account.move.line",
                    "account.account",
                    "account.journal",
                    "account.tax",
                ],
            }
        ),
        encoding="utf-8",
    )

    report = tmp_path / "lint.json"
    completed = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/static_odoo_addon_lint.py"),
            "--root",
            str(tmp_path),
            "--json-out",
            str(report),
        ],
        cwd=ROOT,
        check=False,
    )

    assert completed.returncode == 1
    errors = json.loads(report.read_text(encoding="utf-8"))["errors"]
    assert any("CSV filename resolves to unknown model 'not_a_model'" in error for error in errors)
    assert any("res.groups.category_id was removed in Odoo 19" in error for error in errors)
    assert any("_sql_constraints is unsupported in Odoo 19" in error for error in errors)


def test_install_matrix_covers_all_a1_addons():
    matrix = json.loads((ROOT / "data/governance/odoo_install_matrix_v0.8.json").read_text(encoding="utf-8"))
    addons = {p.name for p in (ROOT / "addons_a1").iterdir() if (p / "__manifest__.py").exists()}
    assert set(matrix["install_order"]) | set(matrix["optional_install_order"]) == addons
    assert not set(matrix["install_order"]).intersection(matrix["optional_install_order"])
    phased = [
        module
        for phase in matrix["install_phases"]
        for module in phase["modules"]
    ]
    assert phased == matrix["install_order"]
    assert [phase["id"] for phase in matrix["install_phases"]] == [
        "external_finance_foundation",
        "guarded_operations",
        "manufacturing",
        "project_service",
        "documents_sign_and_configuration",
    ]
    assert matrix["optional_docker_runtime"]["odoo_image"] == (
        "odoo:19@sha256:f54272f31d5f77e4146b887efb3761c98480317daf687e4b4b5e76ed8bcc08c5"
    )
    assert matrix["optional_docker_runtime"]["postgres_image"] == (
        "postgres:16.14@sha256:17e67d7b9890c99b055ba1e0d5c5be4ec27c9d3a72bda32db24a5e5d8a85af0c"
    )


def test_harness_exposes_isolated_oca_and_clone_upgrade_modes():
    from scripts.run_odoo_install_harness import (
        OCA_DEFAULT_MODULES,
        OCA_HELD_SECURITY_REVIEW_MODULES,
        OCA_OPTIONAL_SAFE_MODULES,
        disposable_odoo_command,
        install_modules,
        install_phases,
        optional_install_modules,
    )

    assert set(OCA_DEFAULT_MODULES) == {
        "auth_session_timeout",
        "base_exception",
        "base_location",
        "base_territory",
        "base_tier_validation",
        "fieldservice",
        "helpdesk_mgmt",
        "mrp_bom_tracking",
        "mrp_warehouse_calendar",
        "queue_job",
        "report_xlsx",
        "purchase_security",
        "stock_warehouse_calendar",
        "web_responsive",
    }
    assert "a1_suite_pack_core_operations" in install_modules(ROOT)
    assert "a1_suite_pack_sales_procurement_warehouse" in install_modules(ROOT)
    assert "a1_suite_pack_manufacturing" in install_modules(ROOT)
    assert "a1_suite_pack_project_service" in install_modules(ROOT)
    assert "a1_suite_documents_sign" in install_modules(ROOT)
    assert "a1_suite_configuration" in install_modules(ROOT)
    assert install_phases(ROOT)[0][0] == "external_finance_foundation"
    assert install_phases(ROOT)[1][1][0] == "a1_suite_stock_account_lockdown"
    assert [phase_id for phase_id, _modules in install_phases(ROOT)] == [
        "external_finance_foundation",
        "guarded_operations",
        "manufacturing",
        "project_service",
        "documents_sign_and_configuration",
    ]
    assert optional_install_modules(ROOT) == [
        "a1_suite_copilot",
        "a1_suite_pack_sales_procurement_warehouse_optional",
        "a1_suite_pack_manufacturing_quality_optional",
        "a1_suite_pack_project_service_optional",
        "a1_suite_pack_barcode_optional",
    ]
    assert set(OCA_OPTIONAL_SAFE_MODULES) == {
        "barcodes_generator_abstract",
        "barcodes_generator_product",
        "fieldservice_calendar",
        "fieldservice_kanban_info",
        "helpdesk_product",
        "helpdesk_type",
        "purchase_order_type",
        "quality_control_oca",
        "purchase_tier_validation",
        "sale_delivery_state",
        "sale_exception",
        "stock_inventory",
        "stock_no_negative",
        "stock_picking_tier_validation",
        "stock_request",
        "project_key",
        "project_milestone_status",
        "project_pivot",
        "project_task_code",
        "project_task_description_template",
    }
    assert OCA_HELD_SECURITY_REVIEW_MODULES == ("sign_oca",)
    command = disposable_odoo_command(
        "docker",
        ROOT / "packaging/odoo_install_test/docker-compose.install-test.yml",
        database="a1_test",
        operation="-i",
        modules=OCA_DEFAULT_MODULES,
        test_tags=",".join(f"/{module}" for module in OCA_DEFAULT_MODULES),
    )
    assert "--test-enable" in command
    assert "--test-tags=/auth_session_timeout,/base_exception,/base_location,/base_territory,/base_tier_validation,/fieldservice,/helpdesk_mgmt,/mrp_bom_tracking,/mrp_warehouse_calendar,/queue_job,/report_xlsx,/purchase_security,/stock_warehouse_calendar,/web_responsive" in command
    source = (ROOT / "scripts/run_odoo_install_harness.py").read_text(encoding="utf-8")
    assert "docker-oca" in source
    assert "docker-oca-optional" in source
    assert "docker-oca-sign-review" in source
    assert "docker-optional" in source
    assert "docker-optional-upgrade" in source
    assert "docker-upgrade" in source
    assert "docker-restore-rollback" in source
    assert "docker-site-restore" in source
    assert "include_optional=True" in source
    assert "CREATE DATABASE" in source
    assert "WITH TEMPLATE" in source
    assert "shutil.copytree" in source
    assert "PASS_EXACT_BUNDLE_RESTORE_ROLLBACK" in source
    assert "PASS_DEPLOYED_SITE_BACKUP_RESTORE" in source
    assert '"validation_volumes_destroyed": True' in source
    assert "source_volumes_destroyed_before_restore" in source
    assert "failed_upgrade_mutation" in source
    assert "_validate_exact_release_artifact" in source
    assert "release artifact does not match the exact source root" in source


def test_compose_install_always_starts_from_an_empty_database(monkeypatch, tmp_path):
    from scripts import run_odoo_install_harness as harness

    calls = []

    def record(command, cwd):
        calls.append((command, cwd))
        return 0

    monkeypatch.setattr(harness, "run", record)
    compose_file = tmp_path / "compose.yml"

    assert harness.run_compose_install(
        "docker",
        compose_file,
        tmp_path,
        keep_docker_volumes=False,
    ) == 0
    assert calls[0][0][-3:] == ["down", "-v", "--remove-orphans"]
    assert calls[1][0][-5:] == [
        "up",
        "--abort-on-container-exit",
        "--exit-code-from",
        "odoo-install",
        "odoo-install",
    ]
    assert calls[2][0][-3:] == ["down", "-v", "--remove-orphans"]

    calls.clear()
    assert harness.run_compose_install(
        "docker",
        compose_file,
        tmp_path,
        keep_docker_volumes=True,
    ) == 0
    assert calls[0][0][-3:] == ["down", "-v", "--remove-orphans"]
    assert calls[1][0][-1] == "odoo-install"
    assert len(calls) == 2


def test_disposable_database_refuses_to_start_when_volume_reset_fails(monkeypatch, tmp_path):
    from scripts import run_odoo_install_harness as harness

    calls = []

    def fail_reset(command, cwd):
        calls.append((command, cwd))
        return 17

    monkeypatch.setattr(harness, "run", fail_reset)
    compose_file = tmp_path / "compose.yml"

    assert harness.start_disposable_database("docker", compose_file, tmp_path) == 17
    assert len(calls) == 1
    assert calls[0][0][-3:] == ["down", "-v", "--remove-orphans"]


def test_deployed_site_restore_writes_pass_only_after_volume_cleanup(monkeypatch, tmp_path):
    from scripts import run_odoo_install_harness as harness

    root = tmp_path / "source"
    (root / "i18n").mkdir(parents=True)
    (root / "i18n/coverage.json").write_text(json.dumps({"totals": {"modules": 2}}), encoding="utf-8")
    backup_dir = tmp_path / "backup"
    backup_dir.mkdir()
    release_artifact = backup_dir / "release.zip"
    release_artifact.write_bytes(b"exact-release")
    database_dump = backup_dir / "database.dump"
    database_dump.write_bytes(b"database")
    filestore = backup_dir / "filestore.tar"
    filestore.write_bytes(b"filestore")
    evidence = tmp_path / "private" / "site-restore.json"
    cleanup_calls = []
    capture_values = iter([(0, "2\n"), (0, "2\n")])

    monkeypatch.setattr(
        harness,
        "verify_backup",
        lambda _path: {
            "filestore_file_count": 2,
            "manifest": {"source_database": "a1_source"},
            "manifest_sha256": "1" * 64,
        },
    )
    monkeypatch.setattr(
        harness,
        "component_path",
        lambda _backup, _manifest, kind: {
            "release_artifact": release_artifact,
            "postgresql_dump": database_dump,
            "odoo_filestore": filestore,
        }[kind],
    )
    monkeypatch.setattr(
        harness,
        "_validate_exact_release_artifact",
        lambda _root, _artifact: {"tuple_sha256": "2" * 64},
    )
    monkeypatch.setattr(harness, "start_disposable_database", lambda *_args: 0)
    monkeypatch.setattr(harness, "stop_disposable_database", lambda *_args: cleanup_calls.append(True) or 0)
    monkeypatch.setattr(harness, "run", lambda *_args: 0)
    monkeypatch.setattr(harness, "run_with_input", lambda *_args: 0)
    monkeypatch.setattr(harness, "run_capture", lambda *_args: next(capture_values))
    monkeypatch.setattr(harness, "install_modules", lambda _root: ["base", "a1_suite_base"])

    assert (
        harness.run_site_restore(
            "docker",
            tmp_path / "compose.yml",
            root,
            backup_dir=backup_dir,
            evidence_output=evidence,
            target_database="a1_restored",
        )
        == 0
    )
    payload = json.loads(evidence.read_text(encoding="utf-8"))
    assert cleanup_calls == [True]
    assert payload["status"] == "PASS_DEPLOYED_SITE_BACKUP_RESTORE"
    assert payload["checks"]["validation_volumes_destroyed"] is True


def test_docker_compose_install_harness_is_community_and_disposable():
    compose = (ROOT / "packaging/odoo_install_test/docker-compose.install-test.yml").read_text(encoding="utf-8")
    phased_installer = (
        ROOT / "packaging/odoo_install_test/install-full-suite.sh"
    ).read_text(encoding="utf-8")
    parsed = yaml.safe_load(compose)
    assert "image: odoo:19@sha256:f54272" in compose
    assert "image: postgres:16.14@sha256:17e67" in compose
    assert "enterprise" not in compose.lower()
    assert "172.16.10.111" not in compose
    assert "a1_suite_accounting_lockdown" in phased_installer
    assert "a1_suite_stock_account_lockdown" in phased_installer
    assert "a1_suite_armsoft_trace" in phased_installer
    assert "a1_suite_pack_core_operations" in phased_installer
    assert "a1_suite_pack_sales_procurement_warehouse" in phased_installer
    assert "a1_suite_pack_manufacturing" in phased_installer
    assert "a1_suite_pack_project_service" in phased_installer
    assert "a1_suite_documents_sign" in phased_installer
    assert "a1_suite_configuration" in phased_installer
    assert phased_installer.count("--stop-after-init") == 5
    assert "--test-tags=a1_install" in phased_installer
    assert phased_installer.count("--without-demo=true") == 5
    assert parsed["services"]["odoo-install"]["command"] == [
        "sh",
        "/opt/a1/install-full-suite.sh",
    ]
    assert parsed["networks"]["a1_odoo_install_net"]["internal"] is True
    assert "../../addons_oca:/mnt/oca-addons:ro" in compose
    assert "../../vendor/python:/opt/a1/vendor/python:ro" in compose
    assert "openupgradelib-3.13.5-py2.py3-none-any.whl" in compose
    assert "python_barcode-0.16.1-py3-none-any.whl" in compose
    odoo_conf = (ROOT / "packaging/odoo_install_test/odoo-install-test.conf").read_text(
        encoding="utf-8"
    )
    assert "/mnt/oca-addons" in odoo_conf
    assert parsed["services"]["db"]["networks"] == ["a1_odoo_install_net"]
    assert parsed["services"]["odoo-install"]["networks"] == ["a1_odoo_install_net"]


def test_a1_security_groups_use_a1_category_not_accounting_category():
    path = ROOT / "addons_a1/a1_security_lockdown/security/a1_groups.xml"
    groups = path.read_text(encoding="utf-8")
    assert "module_category_a1_suite" in groups
    assert "base.module_category_accounting" not in groups

    records = list(ET.parse(path).getroot().iter("record"))
    privileges = [record for record in records if record.attrib.get("model") == "res.groups.privilege"]
    assert len(privileges) == 1
    assert any(field.attrib.get("name") == "category_id" for field in privileges[0].findall("field"))
    security_groups = [record for record in records if record.attrib.get("model") == "res.groups"]
    assert len(security_groups) == 3
    for group in security_groups:
        field_names = {field.attrib.get("name") for field in group.findall("field")}
        assert "privilege_id" in field_names
        assert "category_id" not in field_names


def test_finance_ledger_has_admin_create_acl_but_no_write_unlink():
    with (ROOT / "addons_a1/a1_finance_reporting_readonly/security/ir.model.access.csv").open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    admin = next(r for r in rows if r["id"] == "access_a1_finance_ledger_admin")
    assert admin["perm_read"] == "1"
    assert admin["perm_create"] == "1"
    assert admin["perm_write"] == "0"
    assert admin["perm_unlink"] == "0"


def test_odoo_module_post_install_tests_exist():
    expected = [
        "addons_a1/a1_l10n_am_coa_reference/tests/test_coa_seed.py",
        "addons_a1/a1_armsoft_import/tests/test_import_batch.py",
        "addons_a1/a1_finance_reporting_readonly/tests/test_readonly_ledger.py",
        "addons_a1/a1_legacy_bridge/tests/test_json2_staging.py",
        "addons_a1/a1_suite_accounting_lockdown/tests/test_accounting_lockdown.py",
        "addons_a1/a1_suite_stock_account_lockdown/tests/test_stock_account_lockdown.py",
        "addons_a1/a1_suite_armsoft_trace/tests/test_armsoft_trace.py",
        "addons_a1/a1_suite_pack_core_operations/tests/test_core_operations_pack.py",
        "addons_a1/a1_suite_pack_sales_procurement_warehouse/tests/test_sales_procurement_warehouse_pack.py",
        "addons_a1/a1_suite_pack_sales_procurement_warehouse_optional/tests/test_optional_operations_pack.py",
        "addons_a1/a1_suite_pack_manufacturing/tests/test_manufacturing_pack.py",
        "addons_a1/a1_suite_pack_manufacturing_quality_optional/tests/test_manufacturing_quality_optional_pack.py",
        "addons_a1/a1_suite_pack_project_service/tests/test_project_service_pack.py",
        "addons_a1/a1_suite_pack_project_service_optional/tests/test_project_service_optional_pack.py",
        "addons_a1/a1_suite_pack_barcode_optional/tests/test_barcode_optional_pack.py",
    ]
    for rel in expected:
        test_path = ROOT / rel
        text = test_path.read_text(encoding="utf-8")
        assert "@tagged" in text
        assert "a1_install" in text
        tests_init = (test_path.parent / "__init__.py").read_text(encoding="utf-8")
        assert f"from . import {test_path.stem}" in tests_init
