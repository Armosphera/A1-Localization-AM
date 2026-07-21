from __future__ import annotations

import configparser
import re
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]


def _env_example() -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key] = value
    return values


def test_development_stack_does_not_bootstrap_a_routable_odoo_shell() -> None:
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    database = compose["services"]["db"]

    assert database["environment"]["POSTGRES_DB"] == "${POSTGRES_DB:-postgres}"
    assert "${POSTGRES_DB:-postgres}" in database["healthcheck"]["test"][-1]

    environment = _env_example()
    assert environment["POSTGRES_DB"] == "postgres"
    assert environment["ODOO_DB"] == "a1_dev"


def test_development_dbfilter_enforces_the_documented_a1_namespace() -> None:
    parser = configparser.ConfigParser()
    parser.read(ROOT / "packaging/odoo/odoo.conf", encoding="utf-8")
    pattern = parser["options"]["dbfilter"]

    assert re.fullmatch(pattern, "a1_dev")
    assert re.fullmatch(pattern, "a1_customer_01")
    # Owner decision 2026-07-21: the documented "a1suite" database name is
    # routable alongside the a1_* namespace (dbfilter ^a1[a-z0-9_]+$, with
    # list_db disabled). The bootstrap protection lives one level up: the
    # compose stack only ever creates PostgreSQL's non-routable maintenance
    # database, so a fresh stack still cannot select an uninitialized shell.
    assert re.fullmatch(pattern, "a1suite")
    assert not re.fullmatch(pattern, "postgres")
    assert not re.fullmatch(pattern, "customer_01")
