#!/usr/bin/env python3
"""Certify an exact A1 backup restore on a native Linux deployment host."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.a1_release_tuple import validate_tuple  # noqa: E402
from scripts.backup_restore import (  # noqa: E402
    PRODUCT,
    canonical_json,
    component_path,
    safe_database_name,
    sha256_file,
    verify_backup,
)
from scripts.run_odoo_install_harness import run_site_restore  # noqa: E402
from scripts.validate_distribution_bundle import (  # noqa: E402
    DistributionValidationError,
)
from scripts.validate_distribution_bundle import validate as validate_distribution_bundle  # noqa: E402

MAX_JSON_BYTES = 2 * 1024 * 1024
MAX_COMMAND_OUTPUT = 2 * 1024 * 1024
MAX_PROC_BYTES = 512 * 1024
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
SAFE_VERSION_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+~-]{0,127}\Z")
CONTAINER_MARKERS = (Path("/.dockerenv"), Path("/run/.containerenv"))
CONTAINER_CGROUP_TOKENS = (
    "/docker/",
    "/kubepods",
    "/lxc/",
    "/lxc.payload.",
    "cri-containerd-",
    "docker-",
    "libpod-",
)
ARCHITECTURES = {
    "aarch64": "linux/arm64",
    "amd64": "linux/amd64",
    "arm64": "linux/arm64",
    "x86_64": "linux/amd64",
}
SUPPORT_PATHS = {
    "backup_restore_sha256": Path("scripts/backup_restore.py"),
    "compose_sha256": Path("packaging/odoo_install_test/docker-compose.install-test.yml"),
    "distribution_validator_sha256": Path("scripts/validate_distribution_bundle.py"),
    "install_config_sha256": Path("packaging/odoo_install_test/odoo-install-test.conf"),
    "install_script_sha256": Path("packaging/odoo_install_test/install-full-suite.sh"),
    "onprem_backup_sha256": Path("scripts/backup_onprem_compose.py"),
    "recovery_harness_sha256": Path("scripts/run_odoo_install_harness.py"),
    "release_tuple_validator_sha256": Path("scripts/a1_release_tuple.py"),
    "runner_sha256": Path("scripts/run_a1_linux_release_certification.py"),
}
LOCK_KEYS = {
    "certification_version",
    "expected_host_os",
    "images",
    "product",
    "receipt_policy",
    "schema_version",
    "support_files",
    "supported_platforms",
}
HOST_KEYS = {
    "cgroup_version",
    "docker_api_version",
    "docker_compose_version",
    "docker_rootless",
    "docker_server_version",
    "execution_environment",
    "kernel_release",
    "os_id",
    "os_version_id",
    "platform",
}
IDENTITY_KEYS = {
    "archive_sha256",
    "installed_module_count",
    "source_file_count",
    "source_manifest_sha256",
    "source_revision",
    "tuple_sha256",
    "version",
}
RESTORE_KEYS = {
    "backup_manifest_sha256",
    "evidence_sha256",
    "filestore_file_count",
    "installed_modules",
}
RESTORE_EVIDENCE_KEYS = {
    "backup",
    "checks",
    "generated_at",
    "product",
    "release_artifact_sha256",
    "release_identity",
    "schema_version",
    "source_database",
    "status",
    "target_database",
    "tuple_sha256",
}
RESTORE_CHECK_KEYS = {
    "accounting_and_valuation_invariants",
    "exact_installed_module_count",
    "external_integrations_enabled",
    "filestore_inventory_restored",
    "fresh_target_volumes",
    "post_restore_upgrade",
    "restored_filestore_file_count",
    "validation_volumes_destroyed",
}
RESTORE_RELEASE_IDENTITY_KEYS = {
    "archive_top",
    "candidate_holds",
    "source_file_count",
    "source_manifest_sha256",
    "status",
    "tuple_sha256",
}
RECEIPT_KEYS = {
    "acknowledgements",
    "artifact",
    "generated_at",
    "host",
    "lock_sha256",
    "operator_binding_sha256",
    "product",
    "production_go_live_approved",
    "release_effect",
    "remaining_holds",
    "restore",
    "schema_version",
    "site_binding_sha256",
    "site_class",
    "status",
}
REMAINING_HOLDS = [
    "optional_customer_connector_provider_and_channel_certifications",
    "owner_h4_go_live_approval",
]


class LinuxReleaseCertificationError(ValueError):
    """Raised when native-Linux release evidence is unsafe or ambiguous."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise LinuxReleaseCertificationError(message)


def _strict_json_bytes(payload: bytes, *, label: str, require_canonical: bool = True) -> dict[str, Any]:
    _require(0 < len(payload) <= MAX_JSON_BYTES, f"{label} size is invalid")

    def no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        value: dict[str, Any] = {}
        for key, item in pairs:
            _require(key not in value, f"{label} contains duplicate key {key}")
            value[key] = item
        return value

    try:
        value = json.loads(payload, object_pairs_hook=no_duplicates)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise LinuxReleaseCertificationError(f"{label} is not valid JSON") from exc
    _require(isinstance(value, dict), f"{label} must be a JSON object")
    if require_canonical:
        _require(payload == canonical_json(value), f"{label} is not canonical JSON")
    return value


def _regular_bytes(path: Path, *, label: str, owner_only: bool = False) -> bytes:
    candidate = path.expanduser().absolute()
    try:
        before = candidate.lstat()
        payload = candidate.read_bytes()
        after = candidate.lstat()
    except OSError as exc:
        raise LinuxReleaseCertificationError(f"{label} cannot be read") from exc
    _require(
        stat.S_ISREG(after.st_mode)
        and not stat.S_ISLNK(after.st_mode)
        and before.st_dev == after.st_dev
        and before.st_ino == after.st_ino
        and before.st_size == after.st_size
        and before.st_mtime_ns == after.st_mtime_ns
        and len(payload) == after.st_size
        and 0 < len(payload) <= MAX_JSON_BYTES,
        f"{label} is not a stable bounded regular file",
    )
    if owner_only:
        _require(
            after.st_uid == os.getuid() and stat.S_IMODE(after.st_mode) == 0o600,
            f"{label} must be owner-only mode 0600",
        )
    return payload


def _write_private(path: Path, payload: bytes, *, label: str) -> Path:
    candidate = path.expanduser().absolute()
    parent = candidate.parent
    parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    info = parent.lstat()
    _require(
        stat.S_ISDIR(info.st_mode)
        and not stat.S_ISLNK(info.st_mode)
        and info.st_uid == os.getuid()
        and not stat.S_IMODE(info.st_mode) & 0o077
        and not candidate.exists()
        and not candidate.is_symlink(),
        f"{label} requires a new owner-only output path",
    )
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(candidate, 0o600)
    except OSError as exc:
        raise LinuxReleaseCertificationError(f"{label} cannot be written") from exc
    return candidate


def production_certification_defaults(
    backup_dir: Path,
    *,
    evidence_dir: Path | None = None,
    target_database: str | None = None,
) -> dict[str, Any]:
    """Derive value-free production certification inputs from an actual backup."""
    backup_candidate = backup_dir.expanduser().absolute()
    verified = verify_backup(backup_candidate)
    backup = backup_candidate.resolve(strict=True)
    manifest_sha256 = verified.get("manifest_sha256")
    manifest = verified.get("manifest")
    _require(
        isinstance(manifest_sha256, str)
        and SHA256_RE.fullmatch(manifest_sha256) is not None
        and isinstance(manifest, dict),
        "production certification backup identity is invalid",
    )
    source_database = safe_database_name(str(manifest.get("source_database", "")), field="source database")
    token = manifest_sha256[:16]
    evidence_root = (
        evidence_dir.expanduser().absolute().resolve(strict=False)
        if evidence_dir is not None
        else backup.parent / f"a1-production-site-cert-{token[:12]}"
    )
    target = safe_database_name(target_database or f"a1_cert_{token}", field="target database")
    _require(target != source_database, "production certification target must differ from the source database")
    return {
        "backup_dir": backup,
        "evidence_dir": evidence_root,
        "receipt": evidence_root / "native-linux-site-receipt.json",
        "restore_evidence": evidence_root / "deployed-site-restore.json",
        "site_class": "production",
        "target_database": target,
    }


def preflight_certification_outputs(
    *, backup_dir: Path, restore_evidence: Path, receipt: Path
) -> tuple[Path, Path]:
    """Create and validate private output directories before an expensive restore."""
    backup_candidate = backup_dir.expanduser().absolute()
    backup = backup_candidate.resolve(strict=True)
    raw_outputs = tuple(path.expanduser().absolute() for path in (restore_evidence, receipt))
    outputs = tuple(path.resolve(strict=False) for path in raw_outputs)
    _require(
        raw_outputs[0] != raw_outputs[1] and outputs[0] != outputs[1],
        "restore evidence and site receipt paths must differ",
    )
    for raw_output, output in zip(raw_outputs, outputs, strict=True):
        _require(
            raw_output != backup_candidate
            and backup_candidate not in raw_output.parents
            and output != backup
            and backup not in output.parents,
            "certification evidence cannot be written inside the immutable backup directory",
        )
        _require(
            not raw_output.exists()
            and not raw_output.is_symlink()
            and not output.exists()
            and not output.is_symlink(),
            "certification output path already exists",
        )
    for parent in {output.parent for output in outputs}:
        parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        info = parent.lstat()
        _require(
            stat.S_ISDIR(info.st_mode)
            and not stat.S_ISLNK(info.st_mode)
            and info.st_uid == os.getuid()
            and not stat.S_IMODE(info.st_mode) & 0o077,
            "certification output directory must be owner-only",
        )
    return outputs


def _load_public_json(path: Path, *, label: str) -> dict[str, Any]:
    return _strict_json_bytes(_regular_bytes(path, label=label), label=label, require_canonical=False)


def validate_compose(path: Path, *, images: Mapping[str, str]) -> None:
    try:
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise LinuxReleaseCertificationError("Linux certification compose file is invalid") from exc
    services = value.get("services") if isinstance(value, dict) else None
    _require(isinstance(services, dict) and set(services) == {"db", "odoo-install"}, "Linux compose services drifted")
    _require(
        services["db"].get("image") == images["postgres"]
        and services["odoo-install"].get("image") == images["odoo"],
        "Linux compose image identities differ",
    )
    networks = value.get("networks")
    _require(
        isinstance(networks, dict)
        and networks.get("a1_odoo_install_net") == {"driver": "bridge", "internal": True},
        "Linux certification network is not internal-only",
    )
    for name, service in services.items():
        _require(
            isinstance(service, dict)
            and "ports" not in service
            and service.get("network_mode") != "host"
            and service.get("privileged") is not True,
            f"Linux certification service {name} exposes an unsafe runtime control",
        )


def build_lock(root: Path = ROOT) -> dict[str, Any]:
    matrix = _load_public_json(root / "data/governance/odoo_install_matrix_v0.8.json", label="Odoo install matrix")
    runtime = matrix.get("optional_docker_runtime", {})
    images = {"odoo": runtime.get("odoo_image"), "postgres": runtime.get("postgres_image")}
    _require(
        all(isinstance(value, str) and re.fullmatch(r"[^@\s]+@sha256:[0-9a-f]{64}", value) for value in images.values()),
        "Odoo install matrix images are not digest-pinned",
    )
    return {
        "certification_version": "0.2.0",
        "expected_host_os": "linux",
        "images": images,
        "product": PRODUCT,
        "receipt_policy": {
            "actual_backup_required": True,
            "containerized_runner_permitted": False,
            "customer_values_in_public_evidence": False,
            "native_linux_required": True,
            "production_go_live_approved": False,
            "public_ports_permitted": False,
            "receipt_mode": "0600",
            "synthetic_dr_satisfies_production_site_gate": False,
        },
        "schema_version": 1,
        "support_files": {
            field: hashlib.sha256(_regular_bytes(root / relative, label=f"Linux support file {relative.name}")).hexdigest()
            for field, relative in sorted(SUPPORT_PATHS.items())
        },
        "supported_platforms": ["linux/amd64", "linux/arm64"],
    }


def write_lock(root: Path = ROOT) -> str:
    cert_root = root / "packaging/a1_linux_release_cert"
    lock_path = cert_root / "lock.json"
    digest_path = cert_root / "lock.sha256"
    _require(cert_root.is_dir() and not cert_root.is_symlink(), "Linux certification directory is unsafe")
    _require(not lock_path.is_symlink() and not digest_path.is_symlink(), "Linux certification output is unsafe")
    payload = canonical_json(build_lock(root))
    digest = hashlib.sha256(payload).hexdigest()
    outputs = ((lock_path, payload), (digest_path, f"{digest}  lock.json\n".encode("ascii")))
    staged: list[tuple[Path, Path]] = []
    try:
        for destination, content in outputs:
            temporary = destination.with_name(f".{destination.name}.tmp-{os.getpid()}")
            descriptor = os.open(
                temporary,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0),
                0o644,
            )
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            staged.append((temporary, destination))
        for temporary, destination in staged:
            os.replace(temporary, destination)
            os.chmod(destination, 0o644)
    except OSError as exc:
        for temporary, _destination in staged:
            temporary.unlink(missing_ok=True)
        raise LinuxReleaseCertificationError("Linux certification lock cannot be written") from exc
    return digest


def load_lock(root: Path = ROOT) -> tuple[dict[str, Any], str]:
    cert_root = root / "packaging/a1_linux_release_cert"
    lock_path = cert_root / "lock.json"
    digest_path = cert_root / "lock.sha256"
    lock_payload = _regular_bytes(lock_path, label="Linux certification lock")
    lock = _strict_json_bytes(lock_payload, label="Linux certification lock")
    actual_digest = hashlib.sha256(lock_payload).hexdigest()
    digest_payload = _regular_bytes(digest_path, label="Linux certification lock digest").decode("ascii")
    _require(digest_payload == f"{actual_digest}  lock.json\n", "Linux certification lock digest differs")
    _require(
        set(lock) == LOCK_KEYS
        and lock.get("schema_version") == 1
        and lock.get("certification_version") == "0.2.0"
        and lock.get("product") == PRODUCT
        and lock.get("expected_host_os") == "linux"
        and lock.get("supported_platforms") == ["linux/amd64", "linux/arm64"],
        "Linux certification lock shape is invalid",
    )
    images = lock.get("images")
    policy = lock.get("receipt_policy")
    support = lock.get("support_files")
    _require(
        isinstance(images, dict)
        and set(images) == {"odoo", "postgres"}
        and all(isinstance(value, str) and "@sha256:" in value for value in images.values()),
        "Linux certification image lock is invalid",
    )
    _require(
        policy
        == {
            "actual_backup_required": True,
            "containerized_runner_permitted": False,
            "customer_values_in_public_evidence": False,
            "native_linux_required": True,
            "production_go_live_approved": False,
            "public_ports_permitted": False,
            "receipt_mode": "0600",
            "synthetic_dr_satisfies_production_site_gate": False,
        },
        "Linux certification receipt policy is invalid",
    )
    _require(isinstance(support, dict) and set(support) == set(SUPPORT_PATHS), "Linux support-file lock is incomplete")
    matrix = _load_public_json(root / "data/governance/odoo_install_matrix_v0.8.json", label="Odoo install matrix")
    runtime = matrix.get("optional_docker_runtime", {})
    _require(
        images["odoo"] == runtime.get("odoo_image") and images["postgres"] == runtime.get("postgres_image"),
        "Linux certification images differ from the install matrix",
    )
    for field, relative in SUPPORT_PATHS.items():
        path = root / relative
        payload = _regular_bytes(path, label=f"Linux support file {path.name}")
        _require(
            hashlib.sha256(payload).hexdigest() == support[field],
            f"Linux certification support file differs: {path.name}",
        )
    validate_compose(root / SUPPORT_PATHS["compose_sha256"], images=images)
    return lock, actual_digest


def _run(command: Sequence[str], *, timeout: int = 30) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(
            list(command),
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LC_ALL": "C"},
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise LinuxReleaseCertificationError(f"Linux certification command failed to run: {command[0]}") from exc
    _require(
        len(result.stdout.encode()) <= MAX_COMMAND_OUTPUT and len(result.stderr.encode()) <= MAX_COMMAND_OUTPUT,
        f"Linux certification command output exceeded its bound: {command[0]}",
    )
    if result.returncode:
        detail = (result.stderr or result.stdout).splitlines()[-1:] or ["no diagnostic"]
        raise LinuxReleaseCertificationError(
            f"Linux certification command failed ({command[0]}, exit {result.returncode}): {detail[0][:512]}"
        )
    return result


def _normalize_architecture(value: str) -> str:
    platform_name = ARCHITECTURES.get(value.lower())
    _require(platform_name is not None, f"unsupported Linux architecture: {value}")
    return platform_name


def _os_release(path: Path = Path("/etc/os-release")) -> tuple[str, str]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        raise LinuxReleaseCertificationError("native Linux os-release cannot be read") from exc
    values: dict[str, str] = {}
    for line in lines:
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, raw = line.split("=", 1)
        if key not in {"ID", "VERSION_ID"}:
            continue
        value = raw.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        _require(SAFE_VERSION_RE.fullmatch(value) is not None, f"unsafe Linux os-release field: {key}")
        values[key] = value
    _require(set(values) == {"ID", "VERSION_ID"}, "native Linux os-release identity is incomplete")
    return values["ID"], values["VERSION_ID"]


def _bounded_proc_text(path: Path, *, label: str) -> str:
    try:
        with path.open("rb") as stream:
            payload = stream.read(MAX_PROC_BYTES + 1)
    except OSError as exc:
        raise LinuxReleaseCertificationError(f"{label} cannot be read") from exc
    _require(0 < len(payload) <= MAX_PROC_BYTES, f"{label} size is invalid")
    try:
        return payload.decode("utf-8")
    except UnicodeError as exc:
        raise LinuxReleaseCertificationError(f"{label} is not UTF-8") from exc


def container_execution_evidence(
    *,
    marker_paths: Sequence[Path] = CONTAINER_MARKERS,
    cgroup_path: Path = Path("/proc/1/cgroup"),
    mountinfo_path: Path = Path("/proc/self/mountinfo"),
) -> str | None:
    for marker in marker_paths:
        if marker.exists() or marker.is_symlink():
            return f"container marker exists: {marker}"
    cgroup = _bounded_proc_text(cgroup_path, label="native Linux PID 1 cgroup").lower()
    for token in CONTAINER_CGROUP_TOKENS:
        if token in cgroup:
            return f"container cgroup token detected: {token}"
    mountinfo = _bounded_proc_text(mountinfo_path, label="native Linux mount inventory")
    for line in mountinfo.splitlines():
        fields = line.split()
        if len(fields) < 10 or fields[4] != "/" or "-" not in fields:
            continue
        separator = fields.index("-")
        if separator + 2 >= len(fields):
            raise LinuxReleaseCertificationError("native Linux root mount identity is malformed")
        filesystem = fields[separator + 1].lower()
        if filesystem in {"aufs", "overlay"}:
            return f"container-style root filesystem detected: {filesystem}"
        return None
    raise LinuxReleaseCertificationError("native Linux root mount identity is missing")


def _assert_native_execution_context(*, kernel_release: str) -> None:
    lowered_kernel = kernel_release.lower()
    _require("microsoft" not in lowered_kernel and "wsl" not in lowered_kernel, "WSL is not a native Linux target")
    evidence = container_execution_evidence()
    _require(evidence is None, f"containerized certification runner is forbidden ({evidence})")
    detector = shutil.which("systemd-detect-virt")
    if detector is None:
        return
    try:
        result = subprocess.run(
            [detector, "--container", "--quiet"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
            env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LC_ALL": "C"},
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise LinuxReleaseCertificationError("systemd container probe failed to run") from exc
    _require(
        len(result.stdout.encode()) <= 4096 and len(result.stderr.encode()) <= 4096,
        "systemd container probe output exceeded its bound",
    )
    _require(result.returncode in {0, 1}, "systemd container probe returned an invalid result")
    _require(result.returncode == 1, "systemd reports a containerized certification runner")


def inspect_native_linux_host(*, docker: str | None = None) -> dict[str, Any]:
    _require(platform.system() == "Linux", "production-site certification requires a native Linux host")
    kernel = platform.release()
    _assert_native_execution_context(kernel_release=kernel)
    platform_name = _normalize_architecture(platform.machine())
    os_id, os_version = _os_release()
    docker_binary = docker or shutil.which("docker")
    _require(isinstance(docker_binary, str) and docker_binary, "Docker is unavailable on the native Linux host")
    try:
        server = json.loads(_run([docker_binary, "version", "--format", "{{json .Server}}"], timeout=30).stdout)
    except json.JSONDecodeError as exc:
        raise LinuxReleaseCertificationError("Docker server response is invalid JSON") from exc
    _require(isinstance(server, dict) and server.get("Os") == "linux", "Docker server is not Linux")
    _require(_normalize_architecture(str(server.get("Arch", ""))) == platform_name, "Docker and host architectures differ")
    version = str(server.get("Version", ""))
    api_version = str(server.get("ApiVersion", ""))
    _require(
        SAFE_VERSION_RE.fullmatch(version) is not None
        and SAFE_VERSION_RE.fullmatch(api_version) is not None
        and SAFE_VERSION_RE.fullmatch(kernel) is not None,
        "native Linux runtime version identity is invalid",
    )
    compose_version = _run([docker_binary, "compose", "version", "--short"], timeout=30).stdout.strip()
    _require(SAFE_VERSION_RE.fullmatch(compose_version) is not None, "Docker Compose version identity is invalid")
    try:
        security_options = json.loads(
            _run([docker_binary, "info", "--format", "{{json .SecurityOptions}}"], timeout=30).stdout
        )
        cgroup_version = json.loads(
            _run([docker_binary, "info", "--format", "{{json .CgroupVersion}}"], timeout=30).stdout
        )
    except json.JSONDecodeError as exc:
        raise LinuxReleaseCertificationError("Docker security response is invalid JSON") from exc
    _require(
        isinstance(security_options, list)
        and all(isinstance(item, str) and len(item) <= 256 for item in security_options)
        and str(cgroup_version) in {"1", "2"},
        "Docker security identity is invalid",
    )
    return {
        "cgroup_version": str(cgroup_version),
        "docker_api_version": api_version,
        "docker_compose_version": compose_version,
        "docker_rootless": any("rootless" in item.lower() for item in security_options),
        "docker_server_version": version,
        "execution_environment": "native_linux_host",
        "kernel_release": kernel,
        "os_id": os_id,
        "os_version_id": os_version,
        "platform": platform_name,
    }


def release_identity(root: Path, backup_dir: Path, *, lock: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    verified = verify_backup(backup_dir)
    release_artifact = component_path(backup_dir, verified["manifest"], "release_artifact")
    try:
        distribution = validate_distribution_bundle(release_artifact)
    except DistributionValidationError as exc:
        raise LinuxReleaseCertificationError(f"backup release artifact is invalid: {exc}") from exc
    signed = validate_tuple(root=root, extracted_source=True)["body"]
    embedded = distribution.get("signed_successor_tuple")
    coverage = _load_public_json(root / "i18n/coverage.json", label="exact translation graph")
    installed_module_count = coverage.get("totals", {}).get("modules")
    _require(
        isinstance(embedded, dict)
        and embedded.get("tuple_sha256") == sha256_file(root / "release/a1-suite-release-tuple.json")
        and embedded.get("source_manifest_sha256") == signed["source_manifest_sha256"]
        and embedded.get("source_file_count") == signed["source_file_count"]
        and signed["odoo_image_digest"] == lock["images"]["odoo"]
        and signed["postgres_image_digest"] == lock["images"]["postgres"],
        "backup release artifact differs from the exact signed source or Linux lock",
    )
    _require(
        isinstance(installed_module_count, int) and installed_module_count > 0,
        "exact installed-module count is invalid",
    )
    identity = {
        "archive_sha256": sha256_file(release_artifact),
        "installed_module_count": installed_module_count,
        "source_file_count": signed["source_file_count"],
        "source_manifest_sha256": signed["source_manifest_sha256"],
        "source_revision": signed["source_revision"],
        "tuple_sha256": embedded["tuple_sha256"],
        "version": signed["version"],
    }
    return identity, verified


def validate_restore_evidence(path: Path, *, identity: Mapping[str, Any], verified: Mapping[str, Any]) -> dict[str, Any]:
    payload = _regular_bytes(path, label="Linux site restore evidence", owner_only=True)
    value = _strict_json_bytes(payload, label="Linux site restore evidence")
    checks = value.get("checks")
    backup = value.get("backup")
    release = value.get("release_identity")
    source_database = value.get("source_database")
    target_database = value.get("target_database")
    _require(
        set(value) == RESTORE_EVIDENCE_KEYS
        and value.get("schema_version") == 1
        and value.get("status") == "PASS_DEPLOYED_SITE_BACKUP_RESTORE"
        and value.get("product") == PRODUCT
        and value.get("release_artifact_sha256") == identity["archive_sha256"]
        and value.get("tuple_sha256") == identity["tuple_sha256"]
        and isinstance(checks, dict)
        and set(checks) == RESTORE_CHECK_KEYS
        and checks.get("accounting_and_valuation_invariants") == "PASS"
        and checks.get("exact_installed_module_count") == identity["installed_module_count"]
        and checks.get("filestore_inventory_restored") == "PASS"
        and checks.get("post_restore_upgrade") == "PASS"
        and checks.get("fresh_target_volumes") is True
        and checks.get("external_integrations_enabled") is False
        and checks.get("restored_filestore_file_count") == verified["filestore_file_count"]
        and checks.get("validation_volumes_destroyed") is True
        and isinstance(backup, dict)
        and set(backup) == {"filestore_file_count", "manifest_sha256"}
        and backup.get("manifest_sha256") == verified["manifest_sha256"]
        and backup.get("filestore_file_count") == verified["filestore_file_count"]
        and isinstance(release, dict)
        and set(release) == RESTORE_RELEASE_IDENTITY_KEYS
        and release.get("status") == "PASS_DISTRIBUTION_BUNDLE"
        and isinstance(release.get("archive_top"), str)
        and SAFE_VERSION_RE.fullmatch(release["archive_top"]) is not None
        and isinstance(release.get("candidate_holds"), list)
        and release.get("source_file_count") == identity["source_file_count"]
        and release.get("source_manifest_sha256") == identity["source_manifest_sha256"]
        and release.get("tuple_sha256") == identity["tuple_sha256"]
        and isinstance(source_database, str)
        and isinstance(target_database, str)
        and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,62}", source_database) is not None
        and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,62}", target_database) is not None
        and source_database != target_database,
        "Linux site restore evidence is not a passing exact backup restore",
    )
    _require_canonical_utc_timestamp(value["generated_at"], label="Linux site restore evidence")
    return value


def _binding(value: str) -> str:
    return hashlib.sha256(f"a1-linux-site-binding:{value}".encode()).hexdigest()


def _require_canonical_utc_timestamp(value: Any, *, label: str) -> None:
    _require(isinstance(value, str), f"{label} timestamp is invalid")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise LinuxReleaseCertificationError(f"{label} timestamp is invalid") from exc
    _require(
        parsed.tzinfo is not None
        and value == parsed.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        f"{label} timestamp is not canonical UTC",
    )


def build_receipt(
    *,
    host: Mapping[str, Any],
    identity: Mapping[str, Any],
    lock_sha256: str,
    restore_evidence: Mapping[str, Any],
    restore_evidence_sha256: str,
    verified: Mapping[str, Any],
    site_class: str,
    generated_at: str | None = None,
) -> dict[str, Any]:
    _require(set(host) == HOST_KEYS, "native Linux host receipt fields drifted")
    _require(site_class in {"production", "uat"}, "Linux site class is invalid")
    manifest = verified["manifest"]
    timestamp = generated_at or datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    receipt = {
        "acknowledgements": {
            "actual_backup_used": True,
            "external_integrations_disabled": True,
            "isolated_target": True,
            "native_linux_host": True,
        },
        "artifact": dict(identity),
        "generated_at": timestamp,
        "host": dict(host),
        "lock_sha256": lock_sha256,
        "operator_binding_sha256": _binding(manifest["operator"]),
        "product": PRODUCT,
        "production_go_live_approved": False,
        "release_effect": "SATISFIES_NATIVE_LINUX_SITE_DR_EVIDENCE_ONLY",
        "remaining_holds": list(REMAINING_HOLDS),
        "restore": {
            "backup_manifest_sha256": verified["manifest_sha256"],
            "evidence_sha256": restore_evidence_sha256,
            "filestore_file_count": verified["filestore_file_count"],
            "installed_modules": restore_evidence["checks"]["exact_installed_module_count"],
        },
        "schema_version": 1,
        "site_binding_sha256": _binding(manifest["site"]),
        "site_class": site_class,
        "status": "PASS_NATIVE_LINUX_SITE_DR",
    }
    validate_receipt_payload(receipt, identity=identity, lock_sha256=lock_sha256, restore=receipt["restore"])
    return receipt


def validate_receipt_payload(
    value: Mapping[str, Any],
    *,
    identity: Mapping[str, Any],
    lock_sha256: str,
    restore: Mapping[str, Any],
) -> None:
    host = value.get("host")
    identity_value = value.get("artifact")
    restore_value = value.get("restore")
    _require(
        set(value) == RECEIPT_KEYS
        and value.get("schema_version") == 1
        and value.get("status") == "PASS_NATIVE_LINUX_SITE_DR"
        and value.get("release_effect") == "SATISFIES_NATIVE_LINUX_SITE_DR_EVIDENCE_ONLY"
        and value.get("product") == PRODUCT
        and value.get("production_go_live_approved") is False
        and value.get("site_class") in {"production", "uat"}
        and value.get("lock_sha256") == lock_sha256
        and identity_value == identity
        and restore_value == restore
        and value.get("remaining_holds") == REMAINING_HOLDS
        and value.get("acknowledgements")
        == {
            "actual_backup_used": True,
            "external_integrations_disabled": True,
            "isolated_target": True,
            "native_linux_host": True,
        }
        and isinstance(host, dict)
        and set(host) == HOST_KEYS
        and host.get("platform") in {"linux/amd64", "linux/arm64"}
        and host.get("execution_environment") == "native_linux_host"
        and host.get("cgroup_version") in {"1", "2"}
        and type(host.get("docker_rootless")) is bool
        and all(
            SAFE_VERSION_RE.fullmatch(str(host.get(field, ""))) is not None
            for field in (
                "docker_api_version",
                "docker_compose_version",
                "docker_server_version",
                "kernel_release",
                "os_id",
                "os_version_id",
            )
        )
        and isinstance(identity_value, dict)
        and set(identity_value) == IDENTITY_KEYS
        and isinstance(identity_value.get("source_file_count"), int)
        and identity_value["source_file_count"] > 0
        and isinstance(identity_value.get("installed_module_count"), int)
        and identity_value["installed_module_count"] > 0
        and re.fullmatch(r"[0-9a-f]{40}", str(identity_value.get("source_revision", ""))) is not None
        and all(
            SHA256_RE.fullmatch(str(identity_value.get(field, ""))) is not None
            for field in ("archive_sha256", "source_manifest_sha256", "tuple_sha256")
        )
        and SAFE_VERSION_RE.fullmatch(str(identity_value.get("version", ""))) is not None
        and isinstance(restore_value, dict)
        and set(restore_value) == RESTORE_KEYS
        and all(
            SHA256_RE.fullmatch(str(restore_value.get(field, ""))) is not None
            for field in ("backup_manifest_sha256", "evidence_sha256")
        )
        and isinstance(restore_value.get("filestore_file_count"), int)
        and restore_value["filestore_file_count"] >= 0
        and restore_value.get("installed_modules") == identity_value["installed_module_count"]
        and SHA256_RE.fullmatch(str(value.get("operator_binding_sha256", ""))) is not None
        and SHA256_RE.fullmatch(str(value.get("site_binding_sha256", ""))) is not None,
        "native Linux site receipt is invalid or over-claims its gate",
    )
    _require_canonical_utc_timestamp(value["generated_at"], label="native Linux site receipt")


def certify(arguments: argparse.Namespace) -> dict[str, Any]:
    _require(
        arguments.acknowledge_native_linux
        and arguments.acknowledge_isolated_target
        and arguments.acknowledge_integrations_disabled,
        "all native-Linux, isolated-target, and integration-disable acknowledgements are required",
    )
    lock, lock_sha256 = load_lock(arguments.root)
    host = inspect_native_linux_host(docker=arguments.docker)
    _require(host["platform"] in lock["supported_platforms"], "native Linux host platform is not in the release lock")
    identity, verified = release_identity(arguments.root, arguments.backup_dir, lock=lock)
    arguments.restore_evidence, arguments.receipt = preflight_certification_outputs(
        backup_dir=arguments.backup_dir,
        restore_evidence=arguments.restore_evidence,
        receipt=arguments.receipt,
    )
    docker = arguments.docker or shutil.which("docker")
    _require(isinstance(docker, str) and docker, "Docker is unavailable")
    code = run_site_restore(
        docker,
        arguments.root / "packaging/odoo_install_test/docker-compose.install-test.yml",
        arguments.root,
        backup_dir=arguments.backup_dir,
        evidence_output=arguments.restore_evidence,
        target_database=arguments.target_database,
    )
    _require(code == 0, "native Linux deployed-site restore failed")
    restore = validate_restore_evidence(arguments.restore_evidence, identity=identity, verified=verified)
    receipt = build_receipt(
        host=host,
        identity=identity,
        lock_sha256=lock_sha256,
        restore_evidence=restore,
        restore_evidence_sha256=sha256_file(arguments.restore_evidence),
        verified=verified,
        site_class=arguments.site_class,
    )
    _write_private(arguments.receipt, canonical_json(receipt), label="native Linux site receipt")
    return receipt


def validate_receipt(arguments: argparse.Namespace) -> dict[str, Any]:
    lock, lock_sha256 = load_lock(arguments.root)
    identity, verified = release_identity(arguments.root, arguments.backup_dir, lock=lock)
    restore_evidence = validate_restore_evidence(arguments.restore_evidence, identity=identity, verified=verified)
    receipt = _strict_json_bytes(
        _regular_bytes(arguments.receipt, label="native Linux site receipt", owner_only=True),
        label="native Linux site receipt",
    )
    expected_restore = {
        "backup_manifest_sha256": verified["manifest_sha256"],
        "evidence_sha256": sha256_file(arguments.restore_evidence),
        "filestore_file_count": verified["filestore_file_count"],
        "installed_modules": restore_evidence["checks"]["exact_installed_module_count"],
    }
    validate_receipt_payload(receipt, identity=identity, lock_sha256=lock_sha256, restore=expected_restore)
    if arguments.require_production:
        _require(receipt["site_class"] == "production", "native Linux receipt is not production-site evidence")
    return receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Certify A1 Suite backup restore on a native Linux site")
    parser.add_argument("--root", type=Path, default=ROOT)
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("build-lock")
    subparsers.add_parser("validate-lock")

    certify_parser = subparsers.add_parser("certify")
    certify_parser.add_argument("--backup-dir", type=Path, required=True)
    certify_parser.add_argument("--restore-evidence", type=Path, required=True)
    certify_parser.add_argument("--receipt", type=Path, required=True)
    certify_parser.add_argument("--target-database", required=True)
    certify_parser.add_argument("--site-class", choices=["production", "uat"], required=True)
    certify_parser.add_argument("--docker")
    certify_parser.add_argument("--acknowledge-native-linux", action="store_true")
    certify_parser.add_argument("--acknowledge-isolated-target", action="store_true")
    certify_parser.add_argument("--acknowledge-integrations-disabled", action="store_true")

    production_parser = subparsers.add_parser(
        "certify-production",
        help="Certify an actual production backup with one required operator input",
    )
    production_parser.add_argument("--backup-dir", type=Path, required=True)
    production_parser.add_argument("--evidence-dir", type=Path)
    production_parser.add_argument("--target-database")
    production_parser.add_argument("--docker")
    production_parser.add_argument("--acknowledge-native-linux", action="store_true")
    production_parser.add_argument("--acknowledge-isolated-target", action="store_true")
    production_parser.add_argument("--acknowledge-integrations-disabled", action="store_true")

    validate_parser = subparsers.add_parser("validate-receipt")
    validate_parser.add_argument("--backup-dir", type=Path, required=True)
    validate_parser.add_argument("--restore-evidence", type=Path, required=True)
    validate_parser.add_argument("--receipt", type=Path, required=True)
    validate_parser.add_argument("--require-production", action="store_true")

    production_validate_parser = subparsers.add_parser(
        "validate-production-receipt",
        help="Revalidate the deterministic receipt paths for an actual production backup",
    )
    production_validate_parser.add_argument("--backup-dir", type=Path, required=True)
    production_validate_parser.add_argument("--evidence-dir", type=Path)

    arguments = parser.parse_args(argv)
    arguments.root = arguments.root.resolve()
    try:
        if arguments.command == "build-lock":
            digest = write_lock(arguments.root)
            print(f"[a1-linux-release] PASS wrote lock_sha256={digest}")
            return 0
        if arguments.command == "validate-lock":
            _lock, digest = load_lock(arguments.root)
            print(f"[a1-linux-release] PASS lock_sha256={digest}")
            return 0
        if arguments.command in {"certify-production", "validate-production-receipt"}:
            defaults = production_certification_defaults(
                arguments.backup_dir,
                evidence_dir=arguments.evidence_dir,
                target_database=getattr(arguments, "target_database", None),
            )
            arguments.backup_dir = defaults["backup_dir"]
            arguments.restore_evidence = defaults["restore_evidence"]
            arguments.receipt = defaults["receipt"]
            if arguments.command == "certify-production":
                arguments.site_class = defaults["site_class"]
                arguments.target_database = defaults["target_database"]
            else:
                arguments.require_production = True
        receipt = (
            certify(arguments)
            if arguments.command in {"certify", "certify-production"}
            else validate_receipt(arguments)
        )
        print(
            f"[a1-linux-release] PASS status={receipt['status']} "
            f"platform={receipt['host']['platform']} receipt_sha256={sha256_file(arguments.receipt)}"
        )
        return 0
    except (LinuxReleaseCertificationError, OSError, ValueError) as exc:
        print(f"[a1-linux-release] FAIL {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
