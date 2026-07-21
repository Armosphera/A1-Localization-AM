from __future__ import annotations

import configparser
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_VALUE_RE = re.compile(r"\$\{POSTGRES_DB:-(?P<default>[a-z0-9_]+)\}\Z")


def test_dev_stack_routes_only_its_a1_database_namespace() -> None:
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    configured_database = compose["services"]["db"]["environment"]["POSTGRES_DB"]
    match = DEFAULT_VALUE_RE.fullmatch(configured_database)
    assert match is not None

    parser = configparser.ConfigParser(interpolation=None, strict=True)
    with (ROOT / "packaging/odoo/odoo.conf").open(encoding="utf-8") as stream:
        parser.read_file(stream)
    options = parser["options"]
    database_filter = re.compile(options["dbfilter"])

    # The compose bootstrap database exists only for PostgreSQL itself and
    # must stay unroutable; the documented development databases (ODOO_DB
    # "a1suite" and a1_* test names) must stay reachable once an operator
    # creates them. Routing the bootstrap default would let a fresh stack
    # select an uninitialized shell.
    assert database_filter.fullmatch(match.group("default")) is None
    assert database_filter.fullmatch("a1suite") is not None
    assert database_filter.fullmatch("a1_test") is not None
    assert database_filter.fullmatch("postgres") is None
    assert options.getboolean("list_db") is False


def test_dev_stack_mounts_the_routed_config_read_only() -> None:
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    odoo = compose["services"]["odoo"]

    assert "./packaging/odoo/odoo.conf:/etc/odoo/odoo.conf:ro" in odoo["volumes"]
    assert odoo["command"] == ["odoo", "-c", "/etc/odoo/odoo.conf"]
