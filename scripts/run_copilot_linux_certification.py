#!/usr/bin/env python3
"""Build and verify the value-free A1 Copilot native-Linux matrix."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SERVICE_ROOT = ROOT / "services/a1_copilot_gateway"
CERT_ROOT = ROOT / "packaging/copilot_linux_cert"
sys.path.insert(0, str(SERVICE_ROOT))

from a1_copilot_gateway.canonical import canonical_json, digest  # noqa: E402
from a1_copilot_gateway.errors import ContractError  # noqa: E402
from a1_copilot_gateway.linux_certification import (  # noqa: E402
    load_linux_certification_lock,
    parse_canonical_linux_json,
    service_tree_manifest,
    validate_linux_matrix_receipt,
    validate_linux_runtime_receipt,
    write_linux_matrix_receipt,
)

HEX64_RE = re.compile(r"(?:sha256:)?([0-9a-f]{64})\Z")
MAX_COMMAND_OUTPUT = 4 * 1024 * 1024
BUILD_TIMEOUT_SECONDS = 30 * 60
RUNTIME_TIMEOUT_SECONDS = 2 * 60
EXPECTED_ENTRYPOINT = [
    "/opt/a1/gateway/bin/a1-copilot-gateway",
    "--emit-linux-runtime-receipt",
    "--service-root",
    "/opt/a1/gateway",
    "--lock",
    "/opt/a1/linux-cert/lock.json",
    "--lock-digest",
    "/opt/a1/linux-cert/lock.sha256",
]
HARNESS_PATHS = {
    "dockerfile_sha256": CERT_ROOT / "Dockerfile",
    "dockerignore_sha256": CERT_ROOT / "Dockerfile.dockerignore",
    "runner_sha256": Path(__file__).resolve(),
}
DEPLOYMENT_PATHS = {
    "environment_sha256": ROOT / "packaging/systemd/a1-suite-copilot-gateway.env.example",
    "systemd_unit_sha256": ROOT / "packaging/systemd/a1-suite-copilot-gateway.service",
}


def _tail(value: str, *, lines: int = 30) -> str:
    return "\n".join(value.splitlines()[-lines:])[:8192]


def _run(command: Sequence[str], *, timeout: int, check: bool = True) -> subprocess.CompletedProcess[str]:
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
        raise ContractError(f"Copilot Linux command could not run: {command[0]}") from exc
    if len(result.stdout.encode()) > MAX_COMMAND_OUTPUT or len(result.stderr.encode()) > MAX_COMMAND_OUTPUT:
        raise ContractError(f"Copilot Linux command output exceeded its bound: {command[0]}")
    if check and result.returncode:
        raise ContractError(
            f"Copilot Linux command failed ({command[0]}, exit {result.returncode}): "
            f"{_tail(result.stderr or result.stdout)}"
        )
    return result


def _strict_json(value: str, *, label: str) -> Any:
    try:
        return json.loads(value)
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ContractError(f"Copilot Linux {label} is not valid JSON") from exc


def validate_base_image_index(raw: str, *, lock: Mapping[str, Any]) -> None:
    if not 0 < len(raw.encode()) <= MAX_COMMAND_OUTPUT:
        raise ContractError("Copilot Linux base image index size is invalid")
    payload = _strict_json(raw, label="base image index")
    if not isinstance(payload, dict) or not isinstance(payload.get("manifests"), list):
        raise ContractError("Copilot Linux base image is not a multi-platform index")
    observed: dict[str, str] = {}
    for item in payload["manifests"]:
        if not isinstance(item, dict) or not isinstance(item.get("platform"), dict):
            continue
        platform = item["platform"]
        name = f"{platform.get('os', '')}/{platform.get('architecture', '')}"
        if name not in lock["expected_platforms"] or str(platform.get("variant", "")) != lock["platform_variants"][name]:
            continue
        match = HEX64_RE.fullmatch(str(item.get("digest", "")))
        if match is None or name in observed:
            raise ContractError("Copilot Linux base platform manifest is ambiguous")
        observed[name] = match.group(1)
    if observed != lock["platform_manifests"]:
        raise ContractError("Copilot Linux base image platform manifests differ from the lock")


def validate_support_files(*, lock: Mapping[str, Any]) -> None:
    for field, path in {**HARNESS_PATHS, **DEPLOYMENT_PATHS}.items():
        group = "harness" if field in HARNESS_PATHS else "deployment"
        try:
            info = os.lstat(path)
            actual = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError as exc:
            raise ContractError(f"Copilot Linux support file cannot be inspected: {path.name}") from exc
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or actual != lock[group][field]:
            raise ContractError(f"Copilot Linux support file differs: {path.name}")


def _copy_regular(source: Path, target: Path, *, mode: int) -> None:
    try:
        info = os.lstat(source)
        payload = source.read_bytes()
    except OSError as exc:
        raise ContractError(f"Copilot Linux build input cannot be inspected: {source.name}") from exc
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise ContractError(f"Copilot Linux build input is not a regular file: {source.name}")
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    target.write_bytes(payload)
    target.chmod(mode)


def prepare_minimal_build_context(destination: Path) -> None:
    destination.mkdir(mode=0o700)
    for item in service_tree_manifest(SERVICE_ROOT):
        source = SERVICE_ROOT / item["path"]
        target = destination / "services/a1_copilot_gateway" / item["path"]
        _copy_regular(source, target, mode=int(item["mode"], 8))
        if target.stat().st_size != item["size"] or hashlib.sha256(target.read_bytes()).hexdigest() != item["sha256"]:
            raise ContractError("Copilot Linux build context changed while copied")
    for filename in ("Dockerfile", "lock.json", "lock.sha256"):
        _copy_regular(CERT_ROOT / filename, destination / "packaging/copilot_linux_cert" / filename, mode=0o600)


def _docker_server_check(docker: str) -> None:
    payload = _strict_json(
        _run([docker, "version", "--format", "{{json .Server}}"], timeout=30).stdout,
        label="Docker server response",
    )
    if not isinstance(payload, dict) or payload.get("Os") != "linux":
        raise ContractError("Copilot Linux certification requires a Linux Docker engine")
    _run([docker, "buildx", "version"], timeout=30)


def _inspect_one(docker: str, kind: str, identity: str) -> dict[str, Any]:
    payload = _strict_json(_run([docker, kind, "inspect", identity], timeout=30).stdout, label=f"Docker {kind}")
    if not isinstance(payload, list) or len(payload) != 1 or not isinstance(payload[0], dict):
        raise ContractError(f"Copilot Linux Docker {kind} inspection is ambiguous")
    return payload[0]


def _normalized_options(value: Any) -> set[str]:
    return {item.strip() for item in value.split(",") if item.strip()} if isinstance(value, str) else set()


def validate_container_inspection(
    container: Mapping[str, Any],
    image: Mapping[str, Any],
    *,
    platform_name: str,
    lock: Mapping[str, Any],
    lock_sha256: str,
) -> str:
    architecture = platform_name.split("/", 1)[1]
    controls = lock["runtime_controls"]
    image_config = image.get("Config")
    container_config = container.get("Config")
    host = container.get("HostConfig")
    state = container.get("State")
    if not all(isinstance(value, dict) for value in (image_config, container_config, host, state)):
        raise ContractError("Copilot Linux Docker inspection shape is invalid")
    labels = image_config.get("Labels") or {}
    if (
        image.get("Os") != "linux"
        or image.get("Architecture") != architecture
        or image_config.get("User") != controls["user"]
        or labels.get("org.a1-suite.copilot.certification-lock-sha256") != lock_sha256
        or labels.get("org.a1-suite.copilot.service-tree-sha256") != lock["service_tree_sha256"]
        or labels.get("org.a1-suite.copilot.value-free") != "true"
    ):
        raise ContractError("Copilot Linux built image identity is invalid")
    image_id = str(image.get("Id", ""))
    if HEX64_RE.fullmatch(image_id) is None or container.get("Image") != image_id:
        raise ContractError("Copilot Linux container is not bound to its image")
    if state.get("ExitCode") != 0:
        raise ContractError("Copilot Linux certification runtime did not exit successfully")
    tmpfs = host.get("Tmpfs") or {}
    security = host.get("SecurityOpt") or []
    restart = host.get("RestartPolicy") or {}
    if (
        container_config.get("User") != controls["user"]
        or container_config.get("Entrypoint") != EXPECTED_ENTRYPOINT
        or host.get("NetworkMode") != controls["network_mode"]
        or host.get("ReadonlyRootfs") is not controls["read_only_rootfs"]
        or host.get("CapDrop") != [controls["cap_drop"]]
        or not any(str(item).startswith("no-new-privileges") for item in security)
        or host.get("PidsLimit") != controls["pids_limit"]
        or host.get("Memory") != controls["memory_bytes"]
        or host.get("NanoCpus") != controls["nano_cpus"]
        or host.get("Privileged") is not False
        or host.get("Binds") not in (None, [])
        or host.get("Mounts") not in (None, [])
        or host.get("PortBindings") not in (None, {})
        or restart.get("Name", "no") != "no"
        or set(tmpfs) != {"/tmp"}
        or _normalized_options(tmpfs.get("/tmp"))
        != _normalized_options(controls["tmpfs"].split(":", 1)[1])
        or container.get("Mounts") not in (None, [])
    ):
        raise ContractError("Copilot Linux container controls differ from the lock")
    if (container.get("NetworkSettings") or {}).get("Ports") not in (None, {}):
        raise ContractError("Copilot Linux certification container exposes a port")
    environment = container_config.get("Env") or []
    if any(str(item).startswith(("A1_COPILOT_", "A1_ARMSOFT_", "A1_LEGAL_")) for item in environment):
        raise ContractError("Copilot Linux certification container received provider configuration")
    return image_id


def _build_platform(
    *,
    docker: str,
    context: Path,
    platform_name: str,
    lock: Mapping[str, Any],
    lock_sha256: str,
    keep_images: bool,
) -> dict[str, Any]:
    architecture = platform_name.split("/", 1)[1]
    tag = f"a1-copilot-linux-cert:{lock_sha256[:12]}-{architecture}"
    container_name = f"a1-copilot-linux-cert-{os.getpid()}-{architecture}"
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
        str(context / "packaging/copilot_linux_cert/Dockerfile"),
        "--tag",
        tag,
        "--build-arg",
        f"BASE_IMAGE={lock['base_image']}",
        "--build-arg",
        f"CERTIFICATION_LOCK_SHA256={lock_sha256}",
        "--build-arg",
        f"SERVICE_TREE_SHA256={lock['service_tree_sha256']}",
        str(context),
    ]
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
            raise ContractError("Copilot Linux Docker create returned an invalid identity")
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
        )
        if started.returncode:
            raise ContractError(
                f"Copilot Linux runtime failed ({platform_name}, exit {started.returncode}): {_tail(started.stderr)}"
            )
        runtime = parse_canonical_linux_json(started.stdout, label="runtime receipt")
        validate_linux_runtime_receipt(runtime, lock=lock)
        return {
            "base_manifest_sha256": lock["platform_manifests"][platform_name],
            "built_image_id": image_id,
            "container_controls": dict(lock["runtime_controls"]),
            "platform": platform_name,
            "runtime_receipt": runtime,
            "runtime_receipt_sha256": digest(runtime),
        }
    finally:
        if created:
            _run([docker, "container", "rm", "--force", container_name], timeout=30, check=False)
        if not keep_images:
            _run([docker, "image", "rm", "--force", tag], timeout=60, check=False)


def controls_value(lock: Mapping[str, Any], name: str) -> str:
    value = lock["runtime_controls"].get(name)
    if not isinstance(value, str) or not value:
        raise ContractError(f"Copilot Linux runtime control is invalid: {name}")
    return value


def certify(*, output: Path, docker: str = "docker", keep_images: bool = False) -> dict[str, Any]:
    lock, lock_sha256 = load_linux_certification_lock(
        CERT_ROOT / "lock.json",
        CERT_ROOT / "lock.sha256",
        service_root=SERVICE_ROOT,
    )
    validate_support_files(lock=lock)
    _docker_server_check(docker)
    index = _run([docker, "buildx", "imagetools", "inspect", "--raw", lock["base_image"]], timeout=120)
    validate_base_image_index(index.stdout, lock=lock)
    with tempfile.TemporaryDirectory(prefix="a1-copilot-linux-context-") as temporary:
        context = Path(temporary) / "context"
        prepare_minimal_build_context(context)
        platforms = [
            _build_platform(
                docker=docker,
                context=context,
                platform_name=platform_name,
                lock=lock,
                lock_sha256=lock_sha256,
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
        "lock_sha256": lock_sha256,
        "model_operation_attempted": False,
        "network_operation_attempted": False,
        "platforms": platforms,
        "private_data_emitted": False,
        "production_enabled": False,
        "provider_operation_attempted": False,
        "provider_tuple_signed": False,
        "schema_version": 1,
        "service_tree_sha256": lock["service_tree_sha256"],
        "status": "PASS_MODEL_OFF_NATIVE_LINUX_MATRIX",
    }
    validate_linux_matrix_receipt(receipt, lock=lock, lock_sha256=lock_sha256)
    written = write_linux_matrix_receipt(output, receipt, lock=lock, lock_sha256=lock_sha256)
    return {
        "lock_sha256": lock_sha256,
        "matrix_receipt_sha256": hashlib.sha256(written.read_bytes()).hexdigest(),
        "platforms": lock["expected_platforms"],
        "production_enabled": False,
        "provider_tuple_signed": False,
        "receipt": str(written),
        "service_tree_sha256": lock["service_tree_sha256"],
        "status": receipt["status"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--docker", default="docker")
    parser.add_argument("--keep-images", action="store_true")
    arguments = parser.parse_args(argv)
    try:
        summary = certify(output=arguments.output, docker=arguments.docker, keep_images=arguments.keep_images)
    except ContractError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    print(canonical_json(summary).decode(), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
