from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_runtime_uat_matrix_declares_disposable_odoo19():
    matrix = json.loads((ROOT / "data/governance/odoo_runtime_uat_matrix_v0.9.json").read_text(encoding="utf-8"))
    assert matrix["schema_version"] == "0.9"
    assert matrix["docker_runtime"]["odoo_image"] == "odoo:19"
    assert matrix["docker_runtime"]["postgres_image"] == "postgres:15"
    assert matrix["docker_runtime"]["database"] == "a1_runtime_uat"
    assert "a1_security_lockdown" in matrix["install_order"]
    assert "a1_suite_stock_account_lockdown" in matrix["install_order"]
    assert "a1_suite_pack_project_service" in matrix["install_order"]
    assert "live call to 172.16.10.111" in matrix["blocked_runtime_behaviors"]


def test_runtime_compose_is_local_disposable_and_blocks_legacy():
    compose_path = ROOT / "packaging/odoo_runtime_uat/docker-compose.runtime-uat.yml"
    compose = compose_path.read_text(encoding="utf-8")
    install_matrix = json.loads(
        (ROOT / "data/governance/odoo_install_matrix_v0.8.json").read_text(
            encoding="utf-8"
        )
    )
    assert "image: odoo:19" in compose
    assert "image: postgres:15" in compose
    assert "--stop-after-init" in compose
    assert "--test-enable" in compose
    assert "a1_install" in compose
    assert "A1_DISABLE_LEGACY_LIVE_CONNECTORS" in compose
    assert "a1_suite_pack_core_operations" in compose
    assert "a1_suite_pack_manufacturing" in compose
    assert "a1_suite_pack_project_service" in compose
    assert "../../addons_oca:/mnt/oca-addons:ro" in compose
    assert "../../vendor/python:/opt/a1/vendor/python:ro" in compose
    assert "openupgradelib-3.13.5-py2.py3-none-any.whl" in compose
    assert "python_barcode-0.16.1-py3-none-any.whl" in compose
    assert "172.16.10.111" not in compose
    assert "enterprise" not in compose.lower()

    command_lines = compose.splitlines()
    install_flags = [
        index for index, line in enumerate(command_lines) if line == "      - -i"
    ]
    assert len(install_flags) == 2
    runtime_modules = (
        command_lines[install_flags[-1] + 1].strip().removeprefix("- ").split(",")
    )
    assert runtime_modules == install_matrix["install_order"]

    # db + lockdown seed pass + main runtime pass, all on the isolated net.
    assert compose.count("      - a1_odoo_runtime_uat_net") == 3
    assert "      - --test-tags\n      - a1_install\n" in compose
    assert "post_install,-at_install,a1_install" not in compose
    runtime_conf = (
        ROOT / "packaging/odoo_runtime_uat/odoo-runtime-uat.conf"
    ).read_text(encoding="utf-8")
    assert "/mnt/oca-addons" in runtime_conf


def test_translation_export_uses_disposable_runtime_and_default_only_addons_mounts():
    override = (
        ROOT / "packaging/odoo_runtime_uat/docker-compose.translation-export.yml"
    ).read_text(encoding="utf-8")
    script = (ROOT / "scripts/update_translations.sh").read_text(encoding="utf-8")
    profile_tool = (ROOT / "scripts/exact_translation_graph.py").read_text(
        encoding="utf-8"
    )

    assert (
        "${A1_TRANSLATION_A1_ADDONS:?Set A1_TRANSLATION_A1_ADDONS}"
        ":/mnt/extra-addons:ro"
    ) in override
    assert (
        "${A1_TRANSLATION_OCA_ADDONS:?Set A1_TRANSLATION_OCA_ADDONS}"
        ":/mnt/oca-addons:ro"
    ) in override
    assert "assemble_default_addons.py" in script
    assert 'A1_TRANSLATION_A1_ADDONS="${DEFAULT_ADDONS_DIR}/a1"' in script
    assert 'A1_TRANSLATION_OCA_ADDONS="${DEFAULT_ADDONS_DIR}/oca"' in script
    assert "odoo i18n export" in script
    assert "odoo_install_matrix_v0.8.json" in profile_tool
    assert "sync_a1_hy_catalogs.py" in script
    assert "validate_translations.py" in script
    assert "install-phases" in script
    assert "validate-profile" in script
    assert "phase=${phase_ids[${index}]}" in script
    assert "A1_TRANSLATION_RUNTIME_CERTIFY" in script
    assert "certify_translation_runtime.sh" in script
    assert "A1_TRANSLATION_IMPORT_APPROVED" in script
    assert 'graph_args+=(--reference-root "${ROOT_DIR}")' in script
    assert "down -v --remove-orphans" in script


def test_parse_sample_runtime_log(tmp_path):
    out = tmp_path / "parse.json"
    subprocess.run(
        [sys.executable, "scripts/parse_odoo_runtime_logs.py", "data/evidence/sample_v0.9/docker-compose.full.log", "--json-out", str(out)],
        cwd=ROOT,
        check=True,
    )
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["ok"] is True
    assert data["error_count"] == 0
    assert "a1_armsoft_import" in data["a1_modules_seen"]
    assert any("a1_finance_reporting_readonly" in test for test in data["post_install_tests_seen"])


def test_runtime_parser_ignores_upstream_docutils_noise_but_catches_connection_failure(tmp_path):
    from scripts.parse_odoo_runtime_logs import parse_log

    log = tmp_path / "runtime.log"
    log.write_text("<string>:38: (ERROR/3) Unexpected indentation.\n", encoding="utf-8")
    assert parse_log(log)["ok"] is True

    log.write_text("Database connection failure: host db not found\n", encoding="utf-8")
    parsed = parse_log(log)
    assert parsed["ok"] is False
    assert parsed["error_count"] == 1


def test_runtime_parser_treats_lockdown_enforcement_as_evidence_not_activity(tmp_path):
    from scripts.parse_odoo_runtime_logs import parse_log

    log = tmp_path / "runtime.log"
    enforcement = (
        "odoo-runtime-uat-1  | 2026-07-21 09:29:10,280 1 WARNING a1_runtime_uat "
        "odoo.addons.a1_suite_accounting_lockdown.models.mixins: "
        "A1 accounting mutation blocked model=account.move operation=create uid=2\n"
    )
    log.write_text(enforcement, encoding="utf-8")
    parsed = parse_log(log)
    assert parsed["ok"] is True
    assert parsed["blocked_patterns_seen"] == []

    # The same account.move signal from any non-lockdown logger is still
    # forbidden runtime activity and must keep failing the gate.
    activity = (
        "odoo-runtime-uat-1  | 2026-07-21 09:29:10,280 1 INFO a1_runtime_uat "
        "odoo.models.unlink: User #2 deleted account.move records\n"
    )
    log.write_text(activity, encoding="utf-8")
    parsed = parse_log(log)
    assert parsed["ok"] is False

    # Absolute signals (live legacy endpoint, credential dumps) stay
    # disqualifying even when a lockdown logger emits them.
    absolute = (
        "odoo-runtime-uat-1  | 2026-07-21 09:29:10,280 1 WARNING a1_runtime_uat "
        "odoo.addons.a1_suite_accounting_lockdown.models.mixins: "
        "A1 accounting mutation blocked origin=172.16.10.111\n"
    )
    log.write_text(absolute, encoding="utf-8")
    parsed = parse_log(log)
    assert parsed["ok"] is False


def test_runtime_evidence_sample_validates():
    subprocess.run(
        [sys.executable, "scripts/validate_runtime_evidence.py", "data/evidence/sample_v0.9/runtime_evidence_manifest.json"],
        cwd=ROOT,
        check=True,
    )


def test_runtime_dry_run_writes_plan(tmp_path):
    subprocess.run(
        [sys.executable, "scripts/run_odoo_runtime_uat.py", "--mode", "dry-run", "--evidence-dir", str(tmp_path)],
        cwd=ROOT,
        check=True,
    )
    plan = json.loads((tmp_path / "runtime_uat_dry_run_plan.json").read_text(encoding="utf-8"))
    assert plan["mode"] == "dry-run"
    assert "no legacy ERP live connection" in plan["guards"]


def test_error_triage_has_expected_categories():
    triage = json.loads((ROOT / "data/governance/odoo_runtime_error_triage_v0.9.json").read_text(encoding="utf-8"))
    ids = {item["id"] for item in triage["categories"]}
    assert {"missing_dependency", "manifest_or_xml", "registry_load", "security_acl", "accounting_guard"}.issubset(ids)
