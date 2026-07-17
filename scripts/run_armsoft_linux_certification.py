#!/usr/bin/env python3
"""Build and verify the value-free Armsoft connector Linux matrix."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Mapping, Sequence


ROOT = Path(__file__).resolve().parents[1]
CONNECTOR_ROOT = ROOT / "connectors/a1_armsoft_mirror"
CERT_ROOT = ROOT / "packaging/armsoft_linux_cert"
sys.path.insert(0, str(CONNECTOR_ROOT))

from a1_armsoft_mirror.canonical import canonical_json, digest  # noqa: E402
from a1_armsoft_mirror.errors import ContractError  # noqa: E402
from a1_armsoft_mirror.linux_certification import (  # noqa: E402
    connector_tree_manifest,
    connector_tree_sha256,
    load_linux_certification_lock,
    parse_canonical_linux_json,
    validate_linux_matrix_receipt,
    validate_linux_runtime_receipt,
    write_linux_matrix_receipt,
)


HEX64_RE = re.compile(r"(?:sha256:)?([0-9a-f]{64})\Z")
MAX_COMMAND_OUTPUT = 4 * 1024 * 1024
BUILD_TIMEOUT_SECONDS = 30 * 60
RUNTIME_TIMEOUT_SECONDS = 2 * 60
EXPECTED_ENTRYPOINT = ["python", "-m", "a1_armsoft_mirror.linux_certification", "--emit-runtime-receipt"]
HARNESS_PATHS = {
    "dockerfile_sha256": CERT_ROOT / "Dockerfile",
    "dockerignore_sha256": CERT_ROOT / "Dockerfile.dockerignore",
    "requirements_sha256": CERT_ROOT / "requirements.lock",
    "runner_sha256": Path(__file__).resolve(),
}


def _tail(value: str, *, lines: int = 30) -> str:
    return "\n".join(value.splitlines()[-lines:])[:8192]


def _run(
    command: Sequence[str],
    *,
    timeout: int,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(
            list(command),
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            env=os.environ.copy(),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ContractError(f"Armsoft Linux certification command could not run: {command[0]}") from exc
    if len(result.stdout.encode("utf-8")) > MAX_COMMAND_OUTPUT or len(result.stderr.encode("utf-8")) > MAX_COMMAND_OUTPUT:
        raise ContractError(f"Armsoft Linux certification command output exceeded its bound: {command[0]}")
    if check and result.returncode:
        detail = _tail(result.stderr or result.stdout)
        raise ContractError(
            f"Armsoft Linux certification command failed ({command[0]}, exit {result.returncode}): {detail}"
        )
    return result


def _strict_json(value: str, *, label: str) -> Any:
    try:
        return json.loads(value)
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ContractError(f"Armsoft Linux {label} is not valid JSON") from exc


def validate_base_image_index(raw: str, *, lock: Mapping[str, Any]) -> None:
    if not 0 < len(raw.encode("utf-8")) <= MAX_COMMAND_OUTPUT:
        raise ContractError("Armsoft Linux base image index size is invalid")
    payload = _strict_json(raw, label="base image index")
    if not isinstance(payload, dict) or not isinstance(payload.get("manifests"), list):
        raise ContractError("Armsoft Linux base image is not a multi-platform index")
    observed: dict[str, str] = {}
    for item in payload["manifests"]:
        if not isinstance(item, dict) or not isinstance(item.get("platform"), dict):
            continue
        platform = item["platform"]
        name = f"{platform.get('os', '')}/{platform.get('architecture', '')}"
        if name not in lock["expected_platforms"]:
            continue
        if str(platform.get("variant", "")) != lock["platform_variants"][name]:
            continue
        match = HEX64_RE.fullmatch(str(item.get("digest", "")))
        if match is None or name in observed:
            raise ContractError("Armsoft Linux base image platform manifest is ambiguous")
        observed[name] = match.group(1)
    if observed != lock["platform_manifests"]:
        raise ContractError("Armsoft Linux base image platform manifests differ from the lock")


def validate_harness_files(*, lock: Mapping[str, Any]) -> None:
    expected = lock.get("harness")
    if not isinstance(expected, dict) or set(expected) != set(HARNESS_PATHS):
        raise ContractError("Armsoft Linux certification harness lock is incomplete")
    for field, path in HARNESS_PATHS.items():
        try:
            info = os.lstat(path)
            actual = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError as exc:
            raise ContractError(f"Armsoft Linux certification harness cannot be inspected: {path.name}") from exc
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or actual != expected[field]:
            raise ContractError(f"Armsoft Linux certification harness differs: {path.name}")


def _copy_regular(source: Path, target: Path) -> None:
    try:
        info = os.lstat(source)
    except OSError as exc:
        raise ContractError(f"Armsoft Linux build input cannot be inspected: {source.name}") from exc
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise ContractError(f"Armsoft Linux build input is not a regular file: {source.name}")
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    target.write_bytes(source.read_bytes())
    target.chmod(0o600)


def prepare_minimal_build_context(destination: Path) -> None:
    destination.mkdir(mode=0o700)
    manifest = connector_tree_manifest(CONNECTOR_ROOT)
    for item in manifest:
        source = CONNECTOR_ROOT / item["path"]
        target = destination / "connectors/a1_armsoft_mirror" / item["path"]
        _copy_regular(source, target)
        copied = target.read_bytes()
        if len(copied) != item["size"] or hashlib.sha256(copied).hexdigest() != item["sha256"]:
            raise ContractError("Armsoft Linux minimal build context changed while it was copied")
    for filename in ("Dockerfile", "lock.json", "lock.sha256", "requirements.lock"):
        _copy_regular(
            CERT_ROOT / filename,
            destination / "packaging/armsoft_linux_cert" / filename,
        )


def _docker_server_check(docker: str) -> None:
    server = _run(
        [docker, "version", "--format", "{{json .Server}}"],
        timeout=30,
    )
    payload = _strict_json(server.stdout, label="Docker server response")
    if not isinstance(payload, dict) or payload.get("Os") != "linux":
        raise ContractError("Armsoft Linux certification requires a Linux Docker engine")
    _run([docker, "buildx", "version"], timeout=30)


def _inspect_one(docker: str, kind: str, identity: str) -> dict[str, Any]:
    result = _run([docker, kind, "inspect", identity], timeout=30)
    payload = _strict_json(result.stdout, label=f"Docker {kind} inspection")
    if not isinstance(payload, list) or len(payload) != 1 or not isinstance(payload[0], dict):
        raise ContractError(f"Armsoft Linux Docker {kind} inspection is ambiguous")
    return payload[0]


def _normalize_tmpfs(value: Any) -> set[str]:
    if not isinstance(value, str):
        return set()
    return {item.strip() for item in value.split(",") if item.strip()}


def validate_container_inspection(
    container: Mapping[str, Any],
    image: Mapping[str, Any],
    *,
    platform_name: str,
    lock: Mapping[str, Any],
    lock_sha256: str,
    tree_sha256: str,
) -> str:
    architecture = platform_name.split("/", 1)[1]
    controls = lock["runtime_controls"]
    image_config = image.get("Config")
    container_config = container.get("Config")
    host = container.get("HostConfig")
    state = container.get("State")
    if not all(isinstance(value, dict) for value in (image_config, container_config, host, state)):
        raise ContractError("Armsoft Linux Docker inspection shape is invalid")
    labels = image_config.get("Labels") or {}
    if (
        image.get("Os") != "linux"
        or image.get("Architecture") != architecture
        or image_config.get("User") != controls["user"]
        or labels.get("org.a1-suite.armsoft.certification-lock-sha256") != lock_sha256
        or labels.get("org.a1-suite.armsoft.connector-tree-sha256") != tree_sha256
        or labels.get("org.a1-suite.armsoft.value-free") != "true"
    ):
        raise ContractError("Armsoft Linux built image identity is invalid")
    image_id = str(image.get("Id", ""))
    if HEX64_RE.fullmatch(image_id) is None or container.get("Image") != image_id:
        raise ContractError("Armsoft Linux container is not bound to the inspected image")
    tmpfs = host.get("Tmpfs") or {}
    expected_tmpfs = controls["tmpfs"].split(":", 1)[1]
    security_options = host.get("SecurityOpt") or []
    cap_drop = host.get("CapDrop") or []
    restart = host.get("RestartPolicy") or {}
    if (
        state.get("ExitCode") != 0
        or container_config.get("User") != controls["user"]
        or container_config.get("Entrypoint") != EXPECTED_ENTRYPOINT
        or host.get("NetworkMode") != controls["network_mode"]
        or host.get("ReadonlyRootfs") is not controls["read_only_rootfs"]
        or cap_drop != [controls["cap_drop"]]
        or not any(str(item).startswith("no-new-privileges") for item in security_options)
        or host.get("PidsLimit") != controls["pids_limit"]
        or host.get("Memory") != controls["memory_bytes"]
        or host.get("NanoCpus") != controls["nano_cpus"]
        or host.get("Privileged") is not False
        or host.get("Binds") not in (None, [])
        or host.get("Mounts") not in (None, [])
        or host.get("PortBindings") not in (None, {})
        or restart.get("Name", "no") != "no"
        or set(tmpfs) != {"/tmp"}
        or _normalize_tmpfs(tmpfs.get("/tmp")) != _normalize_tmpfs(expected_tmpfs)
        or container.get("Mounts") not in (None, [])
    ):
        raise ContractError("Armsoft Linux container controls differ from the certification lock")
    if (container.get("NetworkSettings") or {}).get("Ports") not in (None, {}):
        raise ContractError("Armsoft Linux certification container exposes a port")
    environment = container_config.get("Env") or []
    if any(str(item).startswith(("A1_ARMSOFT_", "ODBC_", "MSSQL_", "SQLSERVER_")) for item in environment):
        raise ContractError("Armsoft Linux certification container received a source environment")
    return image_id


def _build_platform(
    *,
    docker: str,
    context: Path,
    platform_name: str,
    lock: Mapping[str, Any],
    lock_sha256: str,
    tree_sha256: str,
    keep_images: bool,
) -> dict[str, Any]:
    architecture = platform_name.split("/", 1)[1]
    tag = f"a1-armsoft-linux-cert:{lock_sha256[:12]}-{architecture}"
    container_name = f"a1-armsoft-linux-cert-{os.getpid()}-{architecture}"
    dockerfile = context / "packaging/armsoft_linux_cert/Dockerfile"
    build = [
        docker,
        "buildx",
        "build",
        "--platform",
        platform_name,
        "--load",
        "--pull",
        "--provenance=false",
        "--sbom=false",
        "--file",
        str(dockerfile),
        "--tag",
        tag,
    ]
    build_arguments = {
        "BASE_IMAGE": lock["base_image"],
        "CERTIFICATION_LOCK_SHA256": lock_sha256,
        "CONNECTOR_TREE_SHA256": tree_sha256,
        "TDSODBC_VERSION": lock["linux_packages"]["tdsodbc"],
        "UNIXODBC_VERSION": lock["linux_packages"]["unixodbc"],
    }
    for key, value in sorted(build_arguments.items()):
        build.extend(["--build-arg", f"{key}={value}"])
    build.append(str(context))
    _run(build, timeout=BUILD_TIMEOUT_SECONDS)
    created = False
    try:
        create = _run(
            [
                docker,
                "create",
                "--name",
                container_name,
                "--platform",
                platform_name,
                "--network",
                controls_value(lock, "network_mode"),
                "--read-only",
                "--cap-drop",
                controls_value(lock, "cap_drop"),
                "--security-opt",
                "no-new-privileges:true",
                "--pids-limit",
                str(lock["runtime_controls"]["pids_limit"]),
                "--memory",
                str(lock["runtime_controls"]["memory_bytes"]),
                "--cpus",
                "1.0",
                "--tmpfs",
                controls_value(lock, "tmpfs"),
                "--user",
                controls_value(lock, "user"),
                tag,
            ],
            timeout=30,
        )
        if not re.fullmatch(r"[0-9a-f]{64}\n?", create.stdout):
            raise ContractError("Armsoft Linux Docker create returned an invalid identity")
        created = True
        started = _run([docker, "start", "--attach", container_name], timeout=RUNTIME_TIMEOUT_SECONDS, check=False)
        container = _inspect_one(docker, "container", container_name)
        image = _inspect_one(docker, "image", tag)
        image_id = validate_container_inspection(
            container,
            image,
            platform_name=platform_name,
            lock=lock,
            lock_sha256=lock_sha256,
            tree_sha256=tree_sha256,
        )
        if started.returncode:
            raise ContractError(
                f"Armsoft Linux runtime failed ({platform_name}, exit {started.returncode}): {_tail(started.stderr)}"
            )
        runtime_receipt = parse_canonical_linux_json(started.stdout, label="runtime receipt")
        validate_linux_runtime_receipt(runtime_receipt, lock=lock)
        return {
            "base_manifest_sha256": lock["platform_manifests"][platform_name],
            "built_image_id": image_id,
            "container_controls": dict(lock["runtime_controls"]),
            "platform": platform_name,
            "runtime_receipt": runtime_receipt,
            "runtime_receipt_sha256": digest(runtime_receipt),
        }
    finally:
        if created:
            _run([docker, "container", "rm", "--force", container_name], timeout=30, check=False)
        if not keep_images:
            _run([docker, "image", "rm", "--force", tag], timeout=60, check=False)


def controls_value(lock: Mapping[str, Any], name: str) -> str:
    value = lock["runtime_controls"].get(name)
    if not isinstance(value, str) or not value:
        raise ContractError(f"Armsoft Linux runtime control is invalid: {name}")
    return value


def certify(*, output: Path, docker: str = "docker", keep_images: bool = False) -> dict[str, Any]:
    lock, lock_sha256 = load_linux_certification_lock(CERT_ROOT / "lock.json", CERT_ROOT / "lock.sha256")
    validate_harness_files(lock=lock)
    _docker_server_check(docker)
    index = _run(
        [docker, "buildx", "imagetools", "inspect", "--raw", lock["base_image"]],
        timeout=120,
    )
    validate_base_image_index(index.stdout, lock=lock)
    tree_sha256 = connector_tree_sha256(CONNECTOR_ROOT)
    with tempfile.TemporaryDirectory(prefix="a1-armsoft-linux-context-") as temporary:
        context = Path(temporary) / "context"
        prepare_minimal_build_context(context)
        platforms = [
            _build_platform(
                docker=docker,
                context=context,
                platform_name=platform_name,
                lock=lock,
                lock_sha256=lock_sha256,
                tree_sha256=tree_sha256,
                keep_images=keep_images,
            )
            for platform_name in lock["expected_platforms"]
        ]
    certified_at = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    receipt = {
        "base_image": lock["base_image"],
        "base_image_index_sha256": lock["base_image_index_sha256"],
        "certification_version": lock["certification_version"],
        "certified_at": certified_at,
        "connector_tree_sha256": tree_sha256,
        "live_sql_connection_tested": False,
        "lock_sha256": lock_sha256,
        "microsoft_odbc_driver_certified": False,
        "platforms": platforms,
        "private_data_emitted": False,
        "production_customer_certified": False,
        "schema_version": 1,
        "source_connection_attempted": False,
        "status": "PASS_NATIVE_LINUX_MATRIX",
    }
    validate_linux_matrix_receipt(receipt, lock=lock, lock_sha256=lock_sha256)
    written = write_linux_matrix_receipt(output, receipt, lock=lock, lock_sha256=lock_sha256)
    return {
        "connector_tree_sha256": tree_sha256,
        "lock_sha256": lock_sha256,
        "matrix_receipt_sha256": hashlib.sha256(written.read_bytes()).hexdigest(),
        "platforms": lock["expected_platforms"],
        "production_customer_certified": False,
        "receipt": str(written),
        "status": "PASS_NATIVE_LINUX_MATRIX",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="New receipt in an existing owner-only directory")
    parser.add_argument("--docker", default="docker")
    parser.add_argument("--keep-images", action="store_true")
    arguments = parser.parse_args(argv)
    try:
        summary = certify(output=arguments.output, docker=arguments.docker, keep_images=arguments.keep_images)
    except ContractError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    print(canonical_json(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
