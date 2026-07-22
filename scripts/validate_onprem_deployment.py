#!/usr/bin/env python3
"""Build and validate the fail-closed A1 on-premise deployment lock."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
PRODUCT = "A1 Suite, built on Odoo Community 19"
LOCK = Path("packaging/onprem/lock.json")
MATRIX = Path("data/governance/odoo_install_matrix_v0.8.json")
COMPOSE = Path("packaging/onprem/docker-compose.onprem.yml")
HEX64_RE = re.compile(r"[0-9a-f]{64}\Z")
IMAGE_RE = re.compile(r"[^:@\s]+(?::[^@\s]+)?@sha256:[0-9a-f]{64}\Z")
LOOPBACK_PORT = "${A1_ODOO_BIND_ADDRESS:-127.0.0.1}:${A1_ODOO_BIND_PORT:-8069}:8069"
SUPPORT_FILES = {
    "backup_acquisition_sha256": Path("scripts/backup_onprem_compose.py"),
    "backup_core_sha256": Path("scripts/backup_restore.py"),
    "egress_firewall_sha256": Path("packaging/onprem/apply-egress-firewall.sh"),
    "compose_sha256": COMPOSE,
    "config_renderer_sha256": Path("packaging/onprem/render_odoo_config.py"),
    "environment_example_sha256": Path("packaging/onprem/.env.example"),
    "install_script_sha256": Path("packaging/odoo_install_test/install-full-suite.sh"),
    "nginx_site_sha256": Path("packaging/onprem/nginx-site.conf"),
    "runtime_mount_preflight_sha256": Path("packaging/onprem/preflight_runtime_mounts.py"),
    "readme_sha256": Path("packaging/onprem/README.md"),
    "startup_sha256": Path("packaging/onprem/start-odoo.sh"),
    "validator_sha256": Path("scripts/validate_onprem_deployment.py"),
}


class OnPremValidationError(ValueError):
    """Raised when the on-premise deployment contract is unsafe or stale."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise OnPremValidationError(message)


def canonical_json(value: dict[str, Any]) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        _require(key not in result, f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _stable_regular_bytes(path: Path, *, maximum: int = 4 * 1024 * 1024) -> bytes:
    candidate = path.absolute()
    try:
        before = candidate.lstat()
        payload = candidate.read_bytes()
        after = candidate.lstat()
    except OSError as exc:
        raise OnPremValidationError(f"required file cannot be read: {candidate}") from exc
    _require(
        stat.S_ISREG(after.st_mode)
        and not stat.S_ISLNK(after.st_mode)
        and (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
        == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
        and len(payload) == after.st_size
        and 0 < len(payload) <= maximum,
        f"required file is not a stable bounded regular file: {candidate}",
    )
    return payload


def _json(path: Path) -> dict[str, Any]:
    payload = _stable_regular_bytes(path)
    try:
        value = json.loads(payload, object_pairs_hook=_strict_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise OnPremValidationError(f"invalid JSON file: {path}") from exc
    _require(isinstance(value, dict), f"JSON file must contain an object: {path}")
    return value


def _yaml(path: Path) -> dict[str, Any]:
    payload = _stable_regular_bytes(path)
    try:
        value = yaml.safe_load(payload)
    except yaml.YAMLError as exc:
        raise OnPremValidationError(f"invalid YAML file: {path}") from exc
    _require(isinstance(value, dict), f"YAML file must contain a mapping: {path}")
    return value


def sha256_file(path: Path) -> str:
    return hashlib.sha256(_stable_regular_bytes(path)).hexdigest()


def _images(root: Path) -> dict[str, str]:
    matrix = _json(root / MATRIX)
    runtime = matrix.get("optional_docker_runtime")
    _require(isinstance(runtime, dict), "Odoo install matrix runtime lock is missing")
    images = {"odoo": runtime.get("odoo_image"), "postgres": runtime.get("postgres_image")}
    _require(all(isinstance(value, str) and IMAGE_RE.fullmatch(value) for value in images.values()), "runtime images are not digest-pinned")
    return images  # type: ignore[return-value]


def build_lock(root: Path = ROOT) -> dict[str, Any]:
    root = root.resolve()
    return {
        "deployment_profile_version": "1.2",
        "expected_host_os": "linux",
        "images": _images(root),
        "product": PRODUCT,
        "schema_version": 1,
        "security_boundary": {
            "backup_requires_native_linux": True,
            "container_roots_read_only": True,
            "credential_config_tmpfs_mode": "0600",
            "database_host_port_published": False,
            "docker_secret_reader_group_required": True,
            "docker_secret_files_required": True,
            "external_integrations_enabled": False,
            "host_tls_proxy_required": True,
            "named_volume_backup_supported": True,
            "odoo_bind_default": "127.0.0.1:8069",
            "odoo_outbound_egress_firewall_required": True,
            "private_backend_network": True,
        },
        "support_files": {field: sha256_file(root / path) for field, path in sorted(SUPPORT_FILES.items())},
        "supported_platforms": ["linux/amd64", "linux/arm64"],
    }


def _service(document: dict[str, Any], name: str) -> dict[str, Any]:
    services = document.get("services")
    _require(isinstance(services, dict), "Compose services mapping is missing")
    service = services.get(name)
    _require(isinstance(service, dict), f"Compose service is missing: {name}")
    return service


def _environment(service: dict[str, Any], *, name: str) -> dict[str, Any]:
    value = service.get("environment")
    _require(isinstance(value, dict), f"{name} environment must be a mapping")
    return value


def validate_compose(path: Path, *, images: dict[str, str]) -> None:
    document = _yaml(path)
    _require(document.get("name") == "a1-suite-onprem", "Compose project identity is invalid")
    services = document.get("services")
    _require(isinstance(services, dict) and set(services) == {"db", "odoo", "odoo-init"}, "Compose service set is not exact")
    database = _service(document, "db")
    odoo = _service(document, "odoo")
    initializer = _service(document, "odoo-init")
    _require(database.get("image") == images["postgres"], "PostgreSQL image differs from the release lock")
    _require(odoo.get("image") == images["odoo"] and initializer.get("image") == images["odoo"], "Odoo image differs from the release lock")
    _require("ports" not in database and "expose" not in database, "PostgreSQL must not publish or expose a host port")
    _require(odoo.get("ports") == [LOOPBACK_PORT], "Odoo must use the exact loopback-only port contract")
    _require("ports" not in initializer and "expose" not in initializer, "initializer must not publish a port")
    networks = document.get("networks")
    _require(isinstance(networks, dict) and set(networks) == {"backend", "frontend"}, "Compose network set is not exact")
    _require(networks.get("backend") == {"driver": "bridge", "internal": True}, "backend network must be internal")
    _require(
        networks.get("frontend")
        == {
            "driver": "bridge",
            "driver_opts": {
                "com.docker.network.bridge.host_binding_ipv4": "127.0.0.1",
                "com.docker.network.bridge.name": "a1s-front0",
            },
        },
        "frontend network is not loopback-bound and firewall-addressable",
    )
    _require(database.get("networks") == ["backend"], "PostgreSQL must use only the private backend network")
    _require(initializer.get("networks") == ["backend"], "initializer must use only the private backend network")
    _require(odoo.get("networks") == ["backend", "frontend"], "Odoo network boundary is invalid")
    for name, service in services.items():
        _require(service.get("read_only") is True, f"{name} root filesystem must be read-only")
        _require(service.get("privileged") is not True and "network_mode" not in service, f"{name} has an unsafe runtime mode")
        security = service.get("security_opt")
        _require(isinstance(security, list) and "no-new-privileges:true" in security, f"{name} must deny privilege escalation")
        serialized = json.dumps(service, sort_keys=True)
        _require("docker.sock" not in serialized and "/dev/" not in serialized, f"{name} mounts a forbidden host capability")
    for name in ("odoo", "odoo-init"):
        service = _service(document, name)
        _require(service.get("cap_drop") == ["ALL"], f"{name} must drop all Linux capabilities")
        _require(
            service.get("group_add") == ["${A1_SECRET_GID:?Set A1_SECRET_GID}"],
            f"{name} must use the dedicated secret-reader group",
        )
        _require(service.get("secrets") == ["postgres_password", "odoo_admin_password"], f"{name} secret set is invalid")
        volumes = service.get("volumes")
        _require(isinstance(volumes, list), f"{name} volume contract is missing")
        for source in ("../../addons_a1", "../../addons_oca", "../../vendor/python"):
            _require(any(isinstance(item, str) and item.startswith(f"{source}:") and item.endswith(":ro") for item in volumes), f"{name} source mount is not read-only: {source}")
        _require(
            "./preflight_runtime_mounts.py:/opt/a1/preflight-runtime-mounts.py:ro" in volumes,
            f"{name} runtime mount preflight is missing",
        )
        environment = _environment(service, name=name)
        _require(environment.get("PASSWORD_FILE") == "/run/secrets/postgres_password", f"{name} must use the PostgreSQL secret file")
        _require("PASSWORD" not in environment and "ADMIN_PASSWD" not in environment, f"{name} contains a literal credential environment variable")
    _require(initializer.get("profiles") == ["initialize"] and initializer.get("restart") == "no", "initializer profile is not one-shot")
    _require(_environment(initializer, name="odoo-init").get("A1_ODOO_MODE") == "initialize", "initializer mode is invalid")
    _require(_environment(odoo, name="odoo").get("A1_ODOO_MODE") == "serve", "Odoo service mode is invalid")
    _require(isinstance(database.get("healthcheck"), dict) and isinstance(odoo.get("healthcheck"), dict), "service healthchecks are required")
    secrets = document.get("secrets")
    _require(isinstance(secrets, dict) and set(secrets) == {"postgres_password", "odoo_admin_password"}, "Compose secret set is invalid")
    raw = _stable_regular_bytes(path).decode("utf-8")
    lowered = raw.lower()
    _require("change_me" not in lowered and ":latest" not in lowered and "enterprise" not in lowered, "Compose contains a forbidden mutable or non-Community value")


def validate(root: Path = ROOT) -> dict[str, Any]:
    root = root.resolve()
    lock_path = root / LOCK
    payload = _stable_regular_bytes(lock_path)
    lock = _json(lock_path)
    _require(payload == canonical_json(lock), "on-premise lock is not canonical JSON")
    expected = build_lock(root)
    _require(lock == expected, "on-premise lock is stale or support files drifted")
    validate_compose(root / COMPOSE, images=lock["images"])
    nginx = _stable_regular_bytes(root / "packaging/onprem/nginx-site.conf").decode("utf-8")
    _require("server 127.0.0.1:8069;" in nginx, "Nginx upstream is not loopback-only")
    _require("ssl_protocols TLSv1.2 TLSv1.3;" in nginx, "Nginx TLS protocol floor is invalid")
    _require("^/web/database" in nginx and "return 404;" in nginx, "Odoo database manager is not blocked")
    startup = _stable_regular_bytes(root / "packaging/onprem/start-odoo.sh").decode("utf-8")
    _require(
        "python3 /opt/a1/preflight-runtime-mounts.py" in startup
        and "export ODOO_RC=/run/a1/odoo.conf" in startup
        and "exec /entrypoint.sh odoo" in startup,
        "Odoo startup contract does not preserve the rendered ODOO_RC",
    )
    installer = _stable_regular_bytes(root / "packaging/odoo_install_test/install-full-suite.sh").decode("utf-8")
    _require("${A1_ODOO_CONFIG:-/etc/odoo/odoo.conf}" in installer and "${A1_DATABASE:-a1_install_test}" in installer, "installer does not honor the on-premise target")
    firewall = _stable_regular_bytes(root / "packaging/onprem/apply-egress-firewall.sh").decode("utf-8")
    _require(
        "DOCKER-USER" in firewall
        and "--ctstate ESTABLISHED,RELATED -j ACCEPT" in firewall
        and '-i "$bridge" -j REJECT' in firewall,
        "host egress firewall contract is incomplete",
    )
    readme = _stable_regular_bytes(root / "packaging/onprem/README.md").decode("utf-8")
    create_position = readme.find("  create odoo")
    firewall_position = readme.find("sudo packaging/onprem/apply-egress-firewall.sh")
    start_position = readme.find("  start odoo")
    _require(
        -1 < create_position < firewall_position < start_position and "  up -d odoo" not in readme,
        "on-premise startup must create the frontend bridge, install the firewall, and only then start Odoo",
    )
    return {
        "lock_sha256": hashlib.sha256(payload).hexdigest(),
        "profile": lock["deployment_profile_version"],
        "status": "PASS_ONPREM_DEPLOYMENT",
    }


def write_lock(path: Path, *, root: Path = ROOT) -> None:
    destination = path.absolute()
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.tmp-{os.getpid()}")
    _require(not destination.is_symlink() and not temporary.exists(), "unsafe lock output path")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0), 0o644)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(canonical_json(build_lock(root)))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
        os.chmod(destination, 0o644)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    build = subparsers.add_parser("build-lock")
    build.add_argument("--output", type=Path, default=ROOT / LOCK)
    subparsers.add_parser("validate")
    arguments = parser.parse_args(argv)
    try:
        if arguments.command == "build-lock":
            write_lock(arguments.output)
            print(f"PASS: wrote on-premise lock to {arguments.output}")
        else:
            print(json.dumps(validate(), indent=2, sort_keys=True))
    except (OnPremValidationError, OSError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
