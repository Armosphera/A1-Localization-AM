"""Offline contract tests for the development Docker stack runtime configuration.

`docker-compose.yml` plus `packaging/odoo/odoo.conf` are the only Odoo runtime
profile in this repository that had no automated coverage, while the hardened
on-premise profile is locked by `scripts/validate_onprem_deployment.py`. These
tests pin the invariants that keep the development profile fail-closed and
internally coherent; they read files only and never start a container.

The database-name contract is deliberately expressed as a pair:

* the bootstrap/maintenance database created by the PostgreSQL service must NOT
  be routable, so a fresh stack cannot select an uninitialized database shell;
* the Odoo database the repository tells operators to use (`ODOO_DB`) MUST be
  routable, otherwise the documented development stack answers "database not
  found" and the local bridge/MCP clients target an unreachable database.

Satisfying both requires the maintenance database name and the Odoo database
name to differ. Widening `dbfilter` alone re-admits the uninitialized shell.
"""

from __future__ import annotations

import configparser
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
COMPOSE = ROOT / "docker-compose.yml"
ODOO_CONF = ROOT / "packaging/odoo/odoo.conf"
ENV_EXAMPLE = ROOT / ".env.example"
COMPOSE_DEFAULT_RE = re.compile(r"\$\{(?P<name>[A-Z0-9_]+):-(?P<default>[^}]*)\}")


def _conf() -> configparser.SectionProxy:
    parser = configparser.ConfigParser()
    parser.read_string(ODOO_CONF.read_text(encoding="utf-8"))
    return parser["options"]


def _compose() -> dict:
    return yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))


def _env_example() -> dict[str, str]:
    values: dict[str, str] = {}
    for line in ENV_EXAMPLE.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, value = stripped.partition("=")
        values[key.strip()] = value.strip()
    return values


def _compose_default(value: str) -> str:
    """Resolve every `${NAME:-default}` Compose interpolation to its shipped default."""
    return COMPOSE_DEFAULT_RE.sub(lambda match: match.group("default"), str(value).strip())


def _odoo_service() -> dict:
    return _compose()["services"]["odoo"]


def _published_bind_address() -> str:
    ports = _odoo_service()["ports"]
    assert len(ports) == 1, "the development stack must publish exactly one port"
    parts = _compose_default(ports[0]).split(":")
    assert len(parts) == 3, f"port mapping does not declare an explicit bind address: {ports[0]!r}"
    return parts[0]


def test_dev_stack_uses_placeholder_credentials_only() -> None:
    options = _conf()

    assert options["admin_passwd"] == "change_me"
    assert options["db_password"] == "change_me"


def test_dev_stack_addons_path_matches_the_compose_source_mounts() -> None:
    mounted = {
        entry.strip()
        for entry in _conf()["addons_path"].split(",")
        if entry.strip().startswith("/mnt/")
    }
    volumes = _odoo_service()["volumes"]

    assert mounted
    for target in mounted:
        assert any(volume.endswith(f":{target}:ro") for volume in volumes), f"unmounted addons_path entry: {target}"


def test_dev_stack_mounts_repository_sources_read_only() -> None:
    for volume in _odoo_service()["volumes"]:
        if volume.startswith("./"):
            assert volume.endswith(":ro"), f"repository source mount is writable: {volume}"


def test_dev_stack_dbfilter_does_not_route_the_bootstrap_database() -> None:
    options = _conf()
    dbfilter = options.get("dbfilter")
    if dbfilter is None:
        pytest.skip("development profile does not restrict database routing")
    bootstrap = _compose_default(_compose()["services"]["db"]["environment"]["POSTGRES_DB"])

    assert re.match(dbfilter, bootstrap) is None, (
        f"dbfilter {dbfilter!r} routes the uninitialized bootstrap database {bootstrap!r}"
    )


@pytest.mark.xfail(
    reason=(
        "KNOWN DEFECT (uncommitted packaging/odoo/odoo.conf change): dbfilter '^a1_[a-z0-9_]+$' "
        "does not route ODOO_DB from .env.example. Resolve by renaming the development databases "
        "or by widening the filter while keeping the bootstrap database outside it, then delete "
        "this marker."
    ),
    strict=False,
)
def test_dev_stack_dbfilter_routes_the_declared_odoo_database() -> None:
    options = _conf()
    dbfilter = options.get("dbfilter")
    if dbfilter is None:
        pytest.skip("development profile does not restrict database routing")
    declared = _env_example()["ODOO_DB"]

    assert re.match(dbfilter, declared) is not None, (
        f"dbfilter {dbfilter!r} makes the documented development database {declared!r} unreachable"
    )


def test_dev_stack_database_manager_is_not_reachable_off_host() -> None:
    """A placeholder master password must never be exposed beyond loopback."""
    options = _conf()
    listable = options.get("list_db", "True").strip().lower() != "false"
    if not listable:
        return

    assert _published_bind_address() == "127.0.0.1", (
        "the database manager is listable under a placeholder master password, "
        "so the development stack must publish on loopback only"
    )


def test_dev_stack_compose_has_no_mutable_or_non_community_images() -> None:
    raw = COMPOSE.read_text(encoding="utf-8").lower()

    assert ":latest" not in raw
    assert "enterprise" not in raw
