#!/usr/bin/env python3
"""Render the private Odoo configuration from Docker secret files."""

from __future__ import annotations

import os
import re
import stat
from pathlib import Path

DATABASE_RE = re.compile(r"[a-z][a-z0-9_]{2,62}\Z")
IDENTIFIER_RE = re.compile(r"[a-z_][a-z0-9_]{1,62}\Z")
SECRET_RE = re.compile(r"[A-Za-z0-9_-]{32,128}\Z")
INTEGER_FIELDS = {
    "A1_ODOO_MAX_CRON_THREADS": (0, 8, 2),
    "A1_ODOO_MEMORY_HARD": (1_073_741_824, 68_719_476_736, 4_294_967_296),
    "A1_ODOO_MEMORY_SOFT": (536_870_912, 64_424_509_440, 3_435_973_836),
    "A1_ODOO_WORKERS": (2, 64, 4),
}
OUTPUT = Path("/run/a1/odoo.conf")


class OnPremConfigError(ValueError):
    """Raised when private runtime configuration is unsafe or incomplete."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise OnPremConfigError(message)


def read_secret(path: Path, *, label: str) -> str:
    candidate = path.expanduser().absolute()
    before = candidate.lstat()
    _require(stat.S_ISREG(before.st_mode) and not stat.S_ISLNK(before.st_mode), f"{label} must be a regular file")
    _require(32 <= before.st_size <= 129, f"{label} size is outside the supported bound")
    payload = candidate.read_bytes()
    after = candidate.lstat()
    _require(
        (before.st_dev, before.st_ino, before.st_mode, before.st_size, before.st_mtime_ns)
        == (after.st_dev, after.st_ino, after.st_mode, after.st_size, after.st_mtime_ns),
        f"{label} changed while being read",
    )
    if payload.endswith(b"\n"):
        payload = payload[:-1]
    _require(b"\n" not in payload and b"\r" not in payload, f"{label} contains an embedded line break")
    try:
        value = payload.decode("ascii")
    except UnicodeError as exc:
        raise OnPremConfigError(f"{label} must be ASCII base64url or hexadecimal text") from exc
    _require(SECRET_RE.fullmatch(value) is not None, f"{label} must be 32-128 base64url or hexadecimal characters")
    return value


def _integer(name: str) -> int:
    minimum, maximum, default = INTEGER_FIELDS[name]
    raw = os.environ.get(name, str(default))
    _require(raw.isascii() and raw.isdigit(), f"{name} must be an integer")
    value = int(raw)
    _require(minimum <= value <= maximum, f"{name} is outside the supported bound")
    return value


def render(*, output: Path = OUTPUT) -> bytes:
    database = os.environ.get("A1_DATABASE", "")
    db_user = os.environ.get("A1_DB_USER", "odoo")
    mode = os.environ.get("A1_ODOO_MODE", "serve")
    _require(DATABASE_RE.fullmatch(database) is not None, "A1_DATABASE is invalid")
    _require(IDENTIFIER_RE.fullmatch(db_user) is not None, "A1_DB_USER is invalid")
    _require(mode in {"initialize", "serve"}, "A1_ODOO_MODE is invalid")

    db_secret = read_secret(Path(os.environ["A1_POSTGRES_PASSWORD_FILE"]), label="PostgreSQL secret")
    master_secret = read_secret(Path(os.environ["A1_ODOO_ADMIN_PASSWORD_FILE"]), label="Odoo master secret")
    workers = 0 if mode == "initialize" else _integer("A1_ODOO_WORKERS")
    max_cron_threads = 0 if mode == "initialize" else _integer("A1_ODOO_MAX_CRON_THREADS")
    memory_hard = _integer("A1_ODOO_MEMORY_HARD")
    memory_soft = _integer("A1_ODOO_MEMORY_SOFT")
    _require(memory_soft < memory_hard, "Odoo soft memory limit must be lower than the hard limit")

    def option(name: str, value: object) -> str:
        return f"{name} = {value}"

    content = "\n".join(
        [
            "[options]",
            option("admin_passwd", master_secret),
            option("addons_path", "/usr/lib/python3/dist-packages/odoo/addons,/mnt/extra-addons/a1,/mnt/extra-addons/oca"),
            option("csv_internal_sep", ","),
            option("data_dir", "/var/lib/odoo"),
            option("db_host", "db"),
            option("db_maxconn", 64),
            option("db_name", database),
            option("db_password", db_secret),
            option("db_port", 5432),
            option("db_user", db_user),
            option("dbfilter", f"^{re.escape(database)}$"),
            option("http_interface", "0.0.0.0"),
            option("http_port", 8069),
            option("limit_memory_hard", memory_hard),
            option("limit_memory_soft", memory_soft),
            option("limit_request", 8192),
            option("limit_time_cpu", 600),
            option("limit_time_real", 1200),
            option("limit_time_real_cron", 1800),
            option("list_db", "False"),
            option("log_level", "info"),
            option("max_cron_threads", max_cron_threads),
            option("proxy_mode", "True"),
            option("server_wide_modules", "base,web"),
            option("without_demo", "True"),
            option("workers", workers),
            "",
        ]
    ).encode("utf-8")

    parent = output.parent
    parent_info = parent.lstat()
    _require(stat.S_ISDIR(parent_info.st_mode) and not stat.S_ISLNK(parent_info.st_mode), "config parent is unsafe")
    _require(not output.is_symlink(), "config output cannot be a symbolic link")
    temporary = parent / f".{output.name}.tmp-{os.getpid()}"
    _require(not temporary.exists() and not temporary.is_symlink(), "config staging path already exists")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0), 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, output)
        os.chmod(output, 0o600)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return content


def main() -> int:
    try:
        render()
    except (KeyError, OSError, OnPremConfigError) as exc:
        print(f"[a1-onprem-config] FAIL: {exc}", file=os.sys.stderr)
        return 1
    print("[a1-onprem-config] PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
