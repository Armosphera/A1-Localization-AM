from __future__ import annotations

import importlib.util
import stat
from pathlib import Path

import pytest
import yaml

from scripts.validate_onprem_deployment import (
    OnPremValidationError,
    _images,
    build_lock,
    validate,
    validate_compose,
)

ROOT = Path(__file__).resolve().parents[1]


def _renderer():
    path = ROOT / "packaging/onprem/render_odoo_config.py"
    spec = importlib.util.spec_from_file_location("a1_onprem_renderer", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _compose_copy(tmp_path: Path) -> Path:
    source = ROOT / "packaging/onprem/docker-compose.onprem.yml"
    target = tmp_path / "compose.yml"
    target.write_bytes(source.read_bytes())
    return target


def test_onprem_lock_is_current_and_profile_passes() -> None:
    result = validate(ROOT)

    assert result["status"] == "PASS_ONPREM_DEPLOYMENT"
    assert build_lock(ROOT)["security_boundary"]["external_integrations_enabled"] is False


def test_compose_is_digest_pinned_private_and_secret_file_only() -> None:
    document = yaml.safe_load((ROOT / "packaging/onprem/docker-compose.onprem.yml").read_text(encoding="utf-8"))

    assert document["services"]["db"].get("ports") is None
    assert document["networks"]["backend"]["internal"] is True
    assert document["services"]["db"]["networks"] == ["backend"]
    assert document["services"]["odoo-init"]["networks"] == ["backend"]
    assert document["services"]["odoo"]["networks"] == ["backend", "frontend"]
    assert document["networks"]["frontend"]["driver_opts"]["com.docker.network.bridge.host_binding_ipv4"] == "127.0.0.1"
    assert document["services"]["odoo"]["ports"] == [
        "${A1_ODOO_BIND_ADDRESS:-127.0.0.1}:${A1_ODOO_BIND_PORT:-8069}:8069"
    ]
    assert all("@sha256:" in document["services"][name]["image"] for name in ("db", "odoo", "odoo-init"))
    assert "POSTGRES_PASSWORD" not in document["services"]["db"]["environment"]
    assert document["services"]["odoo"]["group_add"] == ["${A1_SECRET_GID:?Set A1_SECRET_GID}"]
    assert document["services"]["odoo-init"]["group_add"] == ["${A1_SECRET_GID:?Set A1_SECRET_GID}"]
    assert "./preflight_runtime_mounts.py:/opt/a1/preflight-runtime-mounts.py:ro" in document["services"]["odoo"]["volumes"]
    assert "./preflight_runtime_mounts.py:/opt/a1/preflight-runtime-mounts.py:ro" in document["services"]["odoo-init"]["volumes"]
    assert build_lock(ROOT)["security_boundary"]["docker_secret_reader_group_required"] is True
    assert build_lock(ROOT)["security_boundary"]["odoo_outbound_egress_firewall_required"] is True
    assert build_lock(ROOT)["security_boundary"]["backup_requires_native_linux"] is True
    assert build_lock(ROOT)["security_boundary"]["named_volume_backup_supported"] is True
    assert "backup_acquisition_sha256" in build_lock(ROOT)["support_files"]


def test_compose_validator_rejects_public_database_port(tmp_path) -> None:
    path = _compose_copy(tmp_path)
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    document["services"]["db"]["ports"] = ["5432:5432"]
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")

    with pytest.raises(OnPremValidationError, match="PostgreSQL must not publish"):
        validate_compose(path, images=_images(ROOT))


def test_compose_validator_rejects_mutable_odoo_image(tmp_path) -> None:
    path = _compose_copy(tmp_path)
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    document["services"]["odoo"]["image"] = "odoo:19"
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")

    with pytest.raises(OnPremValidationError, match="Odoo image differs"):
        validate_compose(path, images=_images(ROOT))


def test_compose_validator_rejects_missing_secret_reader_group(tmp_path) -> None:
    path = _compose_copy(tmp_path)
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    document["services"]["odoo"].pop("group_add")
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")

    with pytest.raises(OnPremValidationError, match="secret-reader group"):
        validate_compose(path, images=_images(ROOT))


def test_compose_validator_rejects_missing_runtime_mount_preflight(tmp_path) -> None:
    path = _compose_copy(tmp_path)
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    document["services"]["odoo"]["volumes"].remove(
        "./preflight_runtime_mounts.py:/opt/a1/preflight-runtime-mounts.py:ro"
    )
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")

    with pytest.raises(OnPremValidationError, match="runtime mount preflight"):
        validate_compose(path, images=_images(ROOT))


def test_renderer_writes_owner_only_tmpfs_config(monkeypatch, tmp_path) -> None:
    module = _renderer()
    secret_dir = tmp_path / "secrets"
    secret_dir.mkdir(mode=0o700)
    postgres = secret_dir / "postgres"
    administrator = secret_dir / "administrator"
    postgres.write_text("a" * 64 + "\n", encoding="ascii")
    administrator.write_text("b" * 64 + "\n", encoding="ascii")
    output_dir = tmp_path / "run"
    output_dir.mkdir(mode=0o700)
    output = output_dir / "odoo.conf"
    monkeypatch.setenv("A1_DATABASE", "a1suite")
    monkeypatch.setenv("A1_DB_USER", "odoo")
    monkeypatch.setenv("A1_ODOO_MODE", "serve")
    monkeypatch.setenv("A1_POSTGRES_PASSWORD_FILE", str(postgres))
    monkeypatch.setenv("A1_ODOO_ADMIN_PASSWORD_FILE", str(administrator))

    payload = module.render(output=output)

    assert output.read_bytes() == payload
    assert stat.S_IMODE(output.stat().st_mode) == 0o600
    assert b"db_password = " + b"a" * 64 in payload
    assert b"admin_passwd = " + b"b" * 64 in payload
    assert b"list_db = False" in payload


def test_renderer_rejects_symlinked_secret(monkeypatch, tmp_path) -> None:
    module = _renderer()
    real = tmp_path / "real"
    real.write_text("a" * 64, encoding="ascii")
    linked = tmp_path / "linked"
    linked.symlink_to(real)

    with pytest.raises(module.OnPremConfigError, match="regular file"):
        module.read_secret(linked, label="test secret")


@pytest.mark.parametrize("value", ["short", "a" * 31, "a" * 64 + "\nsecond", "a" * 129, "a" * 63 + "!"])
def test_renderer_rejects_malformed_secret(tmp_path, value) -> None:
    module = _renderer()
    path = tmp_path / "secret"
    path.write_text(value, encoding="ascii")

    with pytest.raises(module.OnPremConfigError):
        module.read_secret(path, label="test secret")


def test_installer_supports_explicit_config_and_database_without_literal_secret() -> None:
    installer = (ROOT / "packaging/odoo_install_test/install-full-suite.sh").read_text(encoding="utf-8")

    assert '${A1_ODOO_CONFIG:-/etc/odoo/odoo.conf}' in installer
    assert '${A1_DATABASE:-a1_install_test}' in installer
    assert "change_me" not in installer
    assert "admin_passwd" not in installer


def test_startup_exports_rendered_config_as_odoo_rc() -> None:
    startup = (ROOT / "packaging/onprem/start-odoo.sh").read_text(encoding="utf-8")

    assert "python3 /opt/a1/render-odoo-config.py\nexport ODOO_RC=/run/a1/odoo.conf" in startup


def test_runbook_creates_bridge_and_firewall_before_starting_odoo() -> None:
    readme = (ROOT / "packaging/onprem/README.md").read_text(encoding="utf-8")

    assert readme.index("  create odoo") < readme.index("sudo packaging/onprem/apply-egress-firewall.sh")
    assert readme.index("sudo packaging/onprem/apply-egress-firewall.sh") < readme.index("  start odoo")
    assert "  up -d odoo" not in readme
