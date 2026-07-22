from __future__ import annotations

import stat
from pathlib import Path

import pytest

from scripts.backup_onprem_compose import (
    OnPremComposeBackupError,
    create_compose_backup,
    read_environment,
    validate_release_artifact,
)
from scripts.backup_restore import verify_backup

ROOT = Path(__file__).resolve().parents[1]


class FakeComposeClient:
    def __init__(self, *, odoo_running: bool = True, db_healthy: bool = True, fail_dump: bool = False) -> None:
        self.odoo_running = odoo_running
        self.db_healthy = db_healthy
        self.fail_dump = fail_dump
        self.stopped = False
        self.started = False

    def service_container(self, service: str) -> str:
        return ("a" if service == "db" else "b") * 64

    def inspect_service(self, _container: str, *, service: str) -> dict:
        if service == "db":
            return {
                "Running": True,
                "Status": "running",
                "Health": {"Status": "healthy" if self.db_healthy else "unhealthy"},
            }
        return {
            "Running": self.odoo_running,
            "Status": "running" if self.odoo_running else "exited",
            "Health": {"Status": "healthy" if self.odoo_running else "unhealthy"},
        }

    def stop_odoo(self) -> None:
        self.stopped = True
        self.odoo_running = False

    def start_odoo(self) -> None:
        self.started = True
        self.odoo_running = True

    def wait_odoo_healthy(self, _container: str, *, timeout: int = 240) -> None:
        assert timeout == 240
        assert self.odoo_running is True

    def dump_database(self, _container: str, *, database: str, user: str, output: Path) -> None:
        assert database == "a1suite"
        assert user == "odoo"
        if self.fail_dump:
            raise OnPremComposeBackupError("injected dump failure")
        output.write_bytes(b"PGDMP\x01\x0f compose backup contract fixture")
        output.chmod(0o600)

    def copy_filestore(self, _container: str, *, database: str, output: Path) -> None:
        assert database == "a1suite"
        (output / "ab").mkdir(parents=True, mode=0o700)
        (output / "ab" / "attachment").write_bytes(b"immutable attachment\n")


def _inputs(tmp_path: Path) -> dict[str, Path]:
    env_file = tmp_path / "onprem.env"
    env_file.write_text(
        "\n".join(
            [
                "A1_DATABASE=a1suite",
                "A1_DB_USER=odoo",
                "A1_ODOO_ADMIN_PASSWORD_FILE=/etc/a1-suite/secrets/odoo_admin_password",
                "A1_POSTGRES_PASSWORD_FILE=/etc/a1-suite/secrets/postgres_password",
                "",
            ]
        ),
        encoding="utf-8",
    )
    env_file.chmod(0o600)
    release = tmp_path / "release.zip"
    release.write_bytes(b"exact release artifact fixture")
    release.chmod(0o600)
    configuration = tmp_path / "site-configuration.tar"
    configuration.write_bytes(b"secret-free configuration fixture")
    configuration.chmod(0o600)
    output = tmp_path / "backups"
    output.mkdir(mode=0o700)
    return {
        "env_file": env_file,
        "release": release,
        "configuration": configuration,
        "output": output,
    }


def _create(monkeypatch, tmp_path: Path, client: FakeComposeClient) -> dict:
    paths = _inputs(tmp_path)
    monkeypatch.setattr("scripts.backup_onprem_compose.platform.system", lambda: "Linux")
    monkeypatch.setattr(
        "scripts.backup_onprem_compose.inspect_native_linux_host",
        lambda **_kwargs: {"platform": "linux/arm64"},
    )
    monkeypatch.setattr("scripts.backup_onprem_compose.validate_onprem_deployment", lambda _root: {})
    monkeypatch.setattr(
        "scripts.backup_onprem_compose.validate_release_artifact",
        lambda _path: {
            "archive": str(paths["release"]),
            "holds": [
                {"code": "signed_release_tuple_candidate_only", "detail": "candidate"},
                {"code": "signed_release_tuple_required_hold", "detail": "native Linux site"},
            ],
        },
    )
    return create_compose_backup(
        root=ROOT,
        compose_file=ROOT / "packaging/onprem/docker-compose.onprem.yml",
        env_file=paths["env_file"],
        project="a1-suite-production",
        output_root=paths["output"],
        release_artifact=paths["release"],
        configuration_snapshot=paths["configuration"],
        site="production-candidate-site",
        operator="site-operator",
        docker="docker",
        acknowledge_native_linux=True,
        acknowledge_encrypted_storage=True,
        client=client,
    )


def test_compose_backup_quiesces_seals_and_restores_service(monkeypatch, tmp_path: Path) -> None:
    client = FakeComposeClient()

    result = _create(monkeypatch, tmp_path, client)
    verified = verify_backup(Path(result["backup_dir"]))

    assert result["status"] == "PASS_ONPREM_COMPOSE_BACKUP"
    assert result["host_platform"] == "linux/arm64"
    assert result["source_was_running"] is True
    assert result["source_service_restored"] is True
    assert result["release_candidate_hold_codes"] == [
        "signed_release_tuple_candidate_only",
        "signed_release_tuple_required_hold",
    ]
    assert client.stopped is True
    assert client.started is True
    assert verified["status"] == "PASS_BACKUP_VERIFICATION"
    assert verified["filestore_file_count"] == 1
    assert {item["kind"] for item in verified["manifest"]["components"]} == {
        "odoo_filestore",
        "postgresql_dump",
        "release_artifact",
        "site_configuration",
    }
    for path in Path(result["backup_dir"]).rglob("*"):
        if path.is_file():
            assert stat.S_IMODE(path.stat().st_mode) & 0o077 == 0


def test_compose_backup_restores_service_after_acquisition_failure(monkeypatch, tmp_path: Path) -> None:
    client = FakeComposeClient(fail_dump=True)

    with pytest.raises(OnPremComposeBackupError, match="injected dump failure"):
        _create(monkeypatch, tmp_path, client)

    assert client.stopped is True
    assert client.started is True
    assert not list((tmp_path / "backups").glob("a1-backup-*"))


def test_compose_backup_preserves_an_already_stopped_service(monkeypatch, tmp_path: Path) -> None:
    client = FakeComposeClient(odoo_running=False)

    result = _create(monkeypatch, tmp_path, client)

    assert result["source_was_running"] is False
    assert result["source_service_restored"] is True
    assert client.stopped is False
    assert client.started is False


def test_compose_backup_rejects_unhealthy_database_before_quiesce(monkeypatch, tmp_path: Path) -> None:
    client = FakeComposeClient(db_healthy=False)

    with pytest.raises(OnPremComposeBackupError, match="PostgreSQL must be running and healthy"):
        _create(monkeypatch, tmp_path, client)

    assert client.stopped is False
    assert client.started is False


@pytest.mark.parametrize(
    "contents, expected",
    [
        (
            "A1_DATABASE=a1suite\nA1_DATABASE=other\nA1_DB_USER=odoo\n"
            "A1_ODOO_ADMIN_PASSWORD_FILE=/a\nA1_POSTGRES_PASSWORD_FILE=/b\n",
            "duplicate",
        ),
        (
            "A1_DATABASE=$DATABASE\nA1_DB_USER=odoo\n"
            "A1_ODOO_ADMIN_PASSWORD_FILE=/a\nA1_POSTGRES_PASSWORD_FILE=/b\n",
            "unsafe",
        ),
    ],
)
def test_environment_parser_rejects_ambiguous_or_expandable_values(tmp_path: Path, contents: str, expected: str) -> None:
    path = tmp_path / "onprem.env"
    path.write_text(contents, encoding="utf-8")
    path.chmod(0o600)

    with pytest.raises(OnPremComposeBackupError, match=expected):
        read_environment(path)


def test_environment_parser_requires_owner_only_file(tmp_path: Path) -> None:
    path = _inputs(tmp_path)["env_file"]
    path.chmod(0o640)

    with pytest.raises(OnPremComposeBackupError, match="mode 0600"):
        read_environment(path)


def test_release_validation_rejects_unknown_candidate_hold(monkeypatch, tmp_path: Path) -> None:
    release = tmp_path / "release.zip"
    release.write_bytes(b"release")
    monkeypatch.setattr(
        "scripts.backup_onprem_compose.validate_distribution_bundle",
        lambda _path: {"holds": [{"code": "working_tree_not_clean", "detail": "dirty"}]},
    )

    with pytest.raises(OnPremComposeBackupError, match="beyond the certified pre-site set"):
        validate_release_artifact(release)


def test_release_validation_accepts_the_exact_pre_site_hold_set(monkeypatch, tmp_path: Path) -> None:
    release = tmp_path / "release.zip"
    release.write_bytes(b"release")
    expected_holds = [
        {"code": "signed_release_tuple_candidate_only", "detail": "status=SIGNED_SUCCESSOR_CANDIDATE"},
        {
            "code": "signed_release_tuple_required_hold",
            "detail": "native_linux_production_site_backup_restore_certification",
        },
        {
            "code": "signed_release_tuple_required_hold",
            "detail": "optional_customer_connector_provider_and_channel_certifications",
        },
    ]
    monkeypatch.setattr(
        "scripts.backup_onprem_compose.validate_distribution_bundle",
        lambda _path: {"holds": expected_holds},
    )

    assert validate_release_artifact(release)["holds"] == expected_holds
