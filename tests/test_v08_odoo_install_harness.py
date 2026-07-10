from __future__ import annotations

import csv
import json
import subprocess
import sys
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
    groups = (ROOT / "addons_a1/a1_security_lockdown/security/a1_groups.xml").read_text(encoding="utf-8")
    assert "module_category_a1_suite" in groups
    assert "base.module_category_accounting" not in groups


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
