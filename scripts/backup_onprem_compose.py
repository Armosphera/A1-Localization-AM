#!/usr/bin/env python3
"""Create an immutable backup from the hardened on-prem Compose profile."""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.backup_restore import create_filestore_archive, seal_backup  # noqa: E402
from scripts.run_a1_linux_release_certification import inspect_native_linux_host  # noqa: E402
from scripts.validate_distribution_bundle import (  # noqa: E402
    DistributionValidationError,
)
from scripts.validate_distribution_bundle import (  # noqa: E402
    validate as validate_distribution_bundle,
)
from scripts.validate_onprem_deployment import validate as validate_onprem_deployment  # noqa: E402

PRODUCT = "A1 Suite, built on Odoo Community 19"
DEFAULT_COMPOSE = Path("packaging/onprem/docker-compose.onprem.yml")
MAX_ENV_BYTES = 1024 * 1024
MAX_COMMAND_OUTPUT = 1024 * 1024
MAX_ERROR_OUTPUT = 2 * 1024 * 1024
CONTAINER_ID_RE = re.compile(r"[0-9a-f]{12,64}\Z")
DATABASE_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,62}\Z")
PROJECT_RE = re.compile(r"[a-z0-9][a-z0-9_-]{0,62}\Z")
ENV_KEY_RE = re.compile(r"[A-Z][A-Z0-9_]{0,127}\Z")
REQUIRED_ENV_KEYS = {
    "A1_DATABASE",
    "A1_DB_USER",
    "A1_ODOO_ADMIN_PASSWORD_FILE",
    "A1_POSTGRES_PASSWORD_FILE",
}
ALLOWED_CANDIDATE_HOLDS = {
    ("signed_release_tuple_candidate_only", "status=SIGNED_SUCCESSOR_CANDIDATE"),
    (
        "signed_release_tuple_required_hold",
        "native_linux_production_site_backup_restore_certification",
    ),
    (
        "signed_release_tuple_required_hold",
        "optional_customer_connector_provider_and_channel_certifications",
    ),
}


class OnPremComposeBackupError(ValueError):
    """Raised when the live Compose backup cannot be proven safe and complete."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise OnPremComposeBackupError(message)


def _canonical_timestamp() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _safe_metadata(value: str, *, label: str) -> str:
    _require(
        isinstance(value, str)
        and value.strip() == value
        and 0 < len(value) <= 256
        and not any(ord(character) < 32 or ord(character) == 127 for character in value),
        f"{label} is invalid",
    )
    return value


def _private_directory(path: Path, *, create: bool = False) -> Path:
    candidate = path.expanduser().absolute()
    if create:
        candidate.mkdir(parents=True, mode=0o700, exist_ok=True)
    try:
        info = candidate.lstat()
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise OnPremComposeBackupError(f"private directory cannot be inspected: {candidate}") from exc
    _require(
        stat.S_ISDIR(info.st_mode)
        and not stat.S_ISLNK(info.st_mode)
        and resolved.is_dir()
        and info.st_uid == os.getuid()
        and not stat.S_IMODE(info.st_mode) & 0o077,
        f"private directory must be owner-only mode 0700: {candidate}",
    )
    return resolved


def _stable_regular(path: Path, *, label: str, owner_only: bool = False, maximum: int | None = None) -> Path:
    candidate = path.expanduser().absolute()
    try:
        before = candidate.lstat()
        with candidate.open("rb") as stream:
            while stream.read(1024 * 1024):
                pass
        after = candidate.lstat()
    except OSError as exc:
        raise OnPremComposeBackupError(f"{label} cannot be read") from exc
    _require(
        stat.S_ISREG(after.st_mode)
        and not stat.S_ISLNK(after.st_mode)
        and (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
        == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
        and after.st_size > 0,
        f"{label} is not a stable non-empty regular file",
    )
    if maximum is not None:
        _require(after.st_size <= maximum, f"{label} exceeds its size bound")
    if owner_only:
        _require(
            after.st_uid == os.getuid() and stat.S_IMODE(after.st_mode) == 0o600,
            f"{label} must be owner-only mode 0600",
        )
    return candidate.resolve(strict=True)


def read_environment(path: Path) -> dict[str, str]:
    """Read the non-secret Compose environment without shell expansion."""
    environment_path = _stable_regular(path, label="on-prem environment", owner_only=True, maximum=MAX_ENV_BYTES)
    try:
        text = environment_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise OnPremComposeBackupError("on-prem environment is not valid UTF-8") from exc
    values: dict[str, str] = {}
    for number, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        _require(separator == "=" and ENV_KEY_RE.fullmatch(key) is not None, f"invalid environment line {number}")
        _require(key not in values, f"duplicate environment key: {key}")
        _require(
            value == value.strip()
            and 0 < len(value) <= 512
            and not any(character in value for character in ("\x00", "\r", "\n", "`", "$")),
            f"unsafe environment value for {key}",
        )
        values[key] = value
    _require(REQUIRED_ENV_KEYS.issubset(values), "on-prem environment is missing required keys")
    _require(DATABASE_RE.fullmatch(values["A1_DATABASE"]) is not None, "A1_DATABASE is invalid")
    _require(DATABASE_RE.fullmatch(values["A1_DB_USER"]) is not None, "A1_DB_USER is invalid")
    return values


def _json_object(payload: str, *, label: str) -> dict[str, Any]:
    _require(len(payload.encode()) <= MAX_COMMAND_OUTPUT, f"{label} output exceeds its bound")
    try:
        value = json.loads(payload)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise OnPremComposeBackupError(f"{label} did not return valid JSON") from exc
    _require(isinstance(value, dict), f"{label} did not return a JSON object")
    return value


class ComposeClient:
    """Bounded Docker/Compose interface for one exact deployment project."""

    def __init__(self, *, docker: str, compose_file: Path, env_file: Path, project: str) -> None:
        _require(PROJECT_RE.fullmatch(project) is not None, "Compose project name is invalid")
        self.docker = docker
        self.compose_file = compose_file
        self.env_file = env_file
        self.project = project

    @property
    def compose(self) -> list[str]:
        return [
            self.docker,
            "compose",
            "--env-file",
            str(self.env_file),
            "--file",
            str(self.compose_file),
            "--project-name",
            self.project,
        ]

    def _run(self, command: Sequence[str], *, label: str, timeout: int = 300) -> str:
        try:
            result = subprocess.run(
                list(command), capture_output=True, text=True, check=False, timeout=timeout, env=os.environ.copy()
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise OnPremComposeBackupError(f"{label} could not run") from exc
        output_size = len(result.stdout.encode()) + len(result.stderr.encode())
        _require(output_size <= MAX_COMMAND_OUTPUT, f"{label} output exceeds its bound")
        if result.returncode:
            detail = result.stderr.strip()[-4000:]
            raise OnPremComposeBackupError(f"{label} failed with exit code {result.returncode}: {detail}")
        return result.stdout.strip()

    def service_container(self, service: str) -> str:
        _require(service in {"db", "odoo"}, "unsupported Compose service")
        output = self._run(
            [*self.compose, "ps", "--all", "--quiet", service], label=f"locate {service} container"
        )
        values = [line.strip() for line in output.splitlines() if line.strip()]
        _require(len(values) == 1 and CONTAINER_ID_RE.fullmatch(values[0]) is not None, f"{service} container is ambiguous")
        return values[0]

    def inspect_service(self, container: str, *, service: str) -> dict[str, Any]:
        labels = _json_object(
            self._run(
                [self.docker, "inspect", "--format", "{{json .Config.Labels}}", container],
                label=f"inspect {service} labels",
            ),
            label=f"{service} labels",
        )
        state = _json_object(
            self._run(
                [self.docker, "inspect", "--format", "{{json .State}}", container],
                label=f"inspect {service} state",
            ),
            label=f"{service} state",
        )
        _require(
            labels.get("com.docker.compose.project") == self.project
            and labels.get("com.docker.compose.service") == service,
            f"{service} container identity differs from the requested Compose project",
        )
        return state

    def stop_odoo(self) -> None:
        self._run([*self.compose, "stop", "--timeout", "120", "odoo"], label="quiesce Odoo", timeout=180)

    def start_odoo(self) -> None:
        self._run([*self.compose, "start", "odoo"], label="restore Odoo service state", timeout=180)

    def wait_odoo_healthy(self, container: str, *, timeout: int = 240) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            state = self.inspect_service(container, service="odoo")
            health = state.get("Health")
            if state.get("Running") is True and isinstance(health, dict) and health.get("Status") == "healthy":
                return
            if state.get("Status") in {"dead", "removing"}:
                break
            time.sleep(2)
        raise OnPremComposeBackupError("Odoo did not return to a healthy state after backup")

    def dump_database(self, container: str, *, database: str, user: str, output: Path) -> None:
        command = [
            self.docker,
            "exec",
            "--user",
            "postgres",
            container,
            "pg_dump",
            "--username",
            user,
            "--dbname",
            database,
            "--format=custom",
            "--no-owner",
            "--no-privileges",
        ]
        stderr_path = output.with_suffix(".stderr")
        try:
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0)
            descriptor = os.open(output, flags, 0o600)
            with os.fdopen(descriptor, "wb") as stdout, stderr_path.open("x+b") as stderr:
                result = subprocess.run(command, stdout=stdout, stderr=stderr, check=False, timeout=4 * 60 * 60)
                stdout.flush()
                os.fsync(stdout.fileno())
                stderr.flush()
                _require(stderr.tell() <= MAX_ERROR_OUTPUT, "PostgreSQL dump diagnostics exceed their bound")
                stderr.seek(0)
                detail = stderr.read().decode(errors="replace")[-4000:].strip()
            _require(result.returncode == 0, f"PostgreSQL dump failed with exit code {result.returncode}: {detail}")
            _require(output.stat().st_size > 0, "PostgreSQL dump is empty")
            output.chmod(0o600)
        except OnPremComposeBackupError:
            output.unlink(missing_ok=True)
            raise
        except (OSError, subprocess.SubprocessError) as exc:
            output.unlink(missing_ok=True)
            raise OnPremComposeBackupError("PostgreSQL dump could not run") from exc
        finally:
            stderr_path.unlink(missing_ok=True)

    def copy_filestore(self, container: str, *, database: str, output: Path) -> None:
        _require(not output.exists() and not output.is_symlink(), "filestore staging path already exists")
        output.mkdir(mode=0o700)
        try:
            self._run(
                [
                    self.docker,
                    "cp",
                    f"{container}:/var/lib/odoo/filestore/{database}/.",
                    str(output),
                ],
                label="copy Odoo filestore",
                timeout=4 * 60 * 60,
            )
        except Exception:
            shutil.rmtree(output, ignore_errors=True)
            raise


def validate_release_artifact(path: Path) -> dict[str, Any]:
    release = _stable_regular(path, label="release artifact")
    try:
        result = validate_distribution_bundle(release)
    except (DistributionValidationError, OSError) as exc:
        raise OnPremComposeBackupError(f"release artifact validation failed: {exc}") from exc
    holds = result.get("holds")
    _require(isinstance(holds, list), "release artifact hold inventory is invalid")
    hold_pairs = {
        (item.get("code"), item.get("detail"))
        for item in holds
        if isinstance(item, dict) and set(item) == {"code", "detail"}
    }
    _require(len(hold_pairs) == len(holds), "release artifact contains malformed or duplicate holds")
    _require(hold_pairs <= ALLOWED_CANDIDATE_HOLDS, "release artifact has holds beyond the certified pre-site set")
    return result


def create_compose_backup(
    *,
    root: Path,
    compose_file: Path,
    env_file: Path,
    project: str,
    output_root: Path,
    release_artifact: Path,
    configuration_snapshot: Path,
    site: str,
    operator: str,
    docker: str,
    acknowledge_native_linux: bool,
    acknowledge_encrypted_storage: bool,
    client: ComposeClient | None = None,
) -> dict[str, Any]:
    _require(acknowledge_native_linux, "native-Linux acknowledgement is required")
    _require(acknowledge_encrypted_storage, "encrypted-at-rest backup storage acknowledgement is required")
    _require(platform.system() == "Linux", "hardened on-prem Compose backup requires a native Linux host")
    site = _safe_metadata(site, label="site identity")
    operator = _safe_metadata(operator, label="operator identity")
    root = root.resolve(strict=True)
    compose_path = _stable_regular(compose_file, label="on-prem Compose file")
    _require(
        compose_path == (root / DEFAULT_COMPOSE).resolve(strict=True),
        "backup must use the exact hardened on-prem Compose profile from the release",
    )
    validate_onprem_deployment(root)
    environment_path = _stable_regular(env_file, label="on-prem environment", owner_only=True, maximum=MAX_ENV_BYTES)
    configuration_path = _stable_regular(
        configuration_snapshot, label="secret-free configuration snapshot", owner_only=True
    )
    release_path = _stable_regular(release_artifact, label="release artifact")
    environment = read_environment(environment_path)
    release = validate_release_artifact(release_path)
    host = inspect_native_linux_host(docker=docker)
    backup_root = _private_directory(output_root, create=True)
    compose_client = client or ComposeClient(
        docker=docker, compose_file=compose_path, env_file=environment_path, project=project
    )
    db_container = compose_client.service_container("db")
    odoo_container = compose_client.service_container("odoo")
    db_state = compose_client.inspect_service(db_container, service="db")
    db_health = db_state.get("Health")
    _require(
        db_state.get("Running") is True and isinstance(db_health, dict) and db_health.get("Status") == "healthy",
        "PostgreSQL must be running and healthy before backup",
    )
    odoo_state = compose_client.inspect_service(odoo_container, service="odoo")
    source_was_running = odoo_state.get("Running") is True
    if not source_was_running:
        _require(odoo_state.get("Status") in {"created", "exited"}, "Odoo service state is not safe for backup")

    timestamp = _canonical_timestamp()
    output_name = "a1-backup-" + timestamp.replace("-", "").replace(":", "")
    backup_output = backup_root / output_name
    primary_error: Exception | None = None
    result: dict[str, Any] | None = None
    try:
        if source_was_running:
            compose_client.stop_odoo()
            stopped = compose_client.inspect_service(odoo_container, service="odoo")
            _require(stopped.get("Running") is False, "Odoo remained writable after the quiesce request")
        with tempfile.TemporaryDirectory(prefix=".a1-compose-backup-", dir=backup_root) as temporary:
            staging = Path(temporary)
            database_dump = staging / "database.dump"
            filestore_tree = staging / "filestore"
            filestore_archive = staging / "filestore.tar"
            compose_client.dump_database(
                db_container,
                database=environment["A1_DATABASE"],
                user=environment["A1_DB_USER"],
                output=database_dump,
            )
            compose_client.copy_filestore(
                odoo_container, database=environment["A1_DATABASE"], output=filestore_tree
            )
            create_filestore_archive(filestore_tree, filestore_archive)
            sealed = seal_backup(
                database_dump=database_dump,
                filestore_archive=filestore_archive,
                release_artifact=release_path,
                output_dir=backup_output,
                source_database=environment["A1_DATABASE"],
                site=site,
                operator=operator,
                generated_at=timestamp,
                additional_components=[("site_configuration", configuration_path)],
            )
            result = {
                "backup_dir": sealed["backup_dir"],
                "component_count": sealed["component_count"],
                "filestore_file_count": sealed["filestore_file_count"],
                "host_platform": host["platform"],
                "manifest_sha256": sealed["manifest_sha256"],
                "product": PRODUCT,
                "release_artifact_sha256": next(
                    item["sha256"]
                    for item in sealed["manifest"]["components"]
                    if item["kind"] == "release_artifact"
                ),
                "release_candidate_hold_codes": sorted({item["code"] for item in release["holds"]}),
                "schema_version": 1,
                "source_service_restored": not source_was_running,
                "source_was_running": source_was_running,
                "status": "PASS_ONPREM_COMPOSE_BACKUP",
            }
    except Exception as exc:
        primary_error = exc
    restart_error: Exception | None = None
    if source_was_running:
        try:
            compose_client.start_odoo()
            compose_client.wait_odoo_healthy(odoo_container)
            if result is not None:
                result["source_service_restored"] = True
        except Exception as exc:
            restart_error = exc
    if primary_error is not None:
        if restart_error is not None:
            raise OnPremComposeBackupError(
                f"backup failed ({primary_error}); Odoo service restoration also failed ({restart_error})"
            ) from primary_error
        raise primary_error
    if restart_error is not None:
        raise OnPremComposeBackupError(f"backup sealed but Odoo service restoration failed: {restart_error}") from restart_error
    _require(result is not None and result["source_service_restored"] is True, "backup result is incomplete")
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--compose-file", type=Path, default=DEFAULT_COMPOSE)
    parser.add_argument("--env-file", type=Path, required=True)
    parser.add_argument("--project", default="a1-suite-onprem")
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--release-artifact", type=Path, required=True)
    parser.add_argument("--configuration-snapshot", type=Path, required=True)
    parser.add_argument("--site", required=True)
    parser.add_argument("--operator", required=True)
    parser.add_argument("--docker", default=shutil.which("docker") or "docker")
    parser.add_argument("--acknowledge-native-linux", action="store_true")
    parser.add_argument("--acknowledge-encrypted-storage", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    compose_file = arguments.compose_file
    if not compose_file.is_absolute():
        compose_file = arguments.root / compose_file
    try:
        result = create_compose_backup(
            root=arguments.root,
            compose_file=compose_file,
            env_file=arguments.env_file,
            project=arguments.project,
            output_root=arguments.output_root,
            release_artifact=arguments.release_artifact,
            configuration_snapshot=arguments.configuration_snapshot,
            site=arguments.site,
            operator=arguments.operator,
            docker=arguments.docker,
            acknowledge_native_linux=arguments.acknowledge_native_linux,
            acknowledge_encrypted_storage=arguments.acknowledge_encrypted_storage,
        )
    except (DistributionValidationError, OnPremComposeBackupError, OSError, ValueError) as exc:
        print(f"[a1-onprem-backup] FAIL {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
