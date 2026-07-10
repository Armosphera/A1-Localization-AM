from __future__ import annotations

import csv
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_static_odoo_addon_lint_passes(tmp_path):
    report = tmp_path / "static_lint.json"
    subprocess.run(
        [sys.executable, "scripts/static_odoo_addon_lint.py", "--root", ".", "--json-out", str(report)],
        cwd=ROOT,
        check=True,
    )
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["ok"] is True
    assert data["addon_count"] == 8
    assert "a1_security_lockdown" in data["addons"]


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
    assert set(matrix["install_order"]) == addons
    assert matrix["optional_docker_runtime"]["odoo_image"] == "odoo:19"
    assert matrix["optional_docker_runtime"]["postgres_image"] == "postgres:15"


def test_docker_compose_install_harness_is_community_and_disposable():
    compose = (ROOT / "packaging/odoo_install_test/docker-compose.install-test.yml").read_text(encoding="utf-8")
    assert "image: odoo:19" in compose
    assert "image: postgres:15" in compose
    assert "enterprise" not in compose.lower()
    assert "172.16.10.111" not in compose
    assert "--stop-after-init" in compose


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
    ]
    for rel in expected:
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "@tagged" in text
        assert "a1_install" in text
