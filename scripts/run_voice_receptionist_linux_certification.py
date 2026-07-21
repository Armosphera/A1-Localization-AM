#!/usr/bin/env python3
"""Build and verify the value-free A1 voice media native-Linux matrix."""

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
SERVICE_ROOT = ROOT / "services/a1_voice_receptionist"
CERT_ROOT = ROOT / "packaging/voice_receptionist_linux"
sys.path.insert(0, str(SERVICE_ROOT))

from a1_voice_receptionist.canonical import canonical_bytes, digest  # noqa: E402
from a1_voice_receptionist.errors import ContractError  # noqa: E402
from a1_voice_receptionist.linux_certification import (  # noqa: E402
    load_linux_certification_lock,
    parse_canonical_linux_json,
    service_tree_manifest,
    validate_linux_matrix_receipt,
    validate_linux_runtime_receipt,
    write_linux_matrix_receipt,
)

HEX64_RE = re.compile(r"(?:sha256:)?([0-9a-f]{64})\Z")
MAX_COMMAND_OUTPUT = 4 * 1024 * 1024
BUILD_TIMEOUT_SECONDS = 45 * 60
RUNTIME_TIMEOUT_SECONDS = 3 * 60
EXPECTED_ENTRYPOINT = [
    "/opt/a1/voice-receptionist/bin/a1-voice-receptionist",
    "--emit-linux-runtime-receipt",
    "--service-root",
    "/opt/a1/voice-receptionist",
    "--lock",
    "/opt/a1/linux-cert/lock.json",
    "--lock-digest",
    "/opt/a1/linux-cert/lock.sha256",
    "--selection",
    "/opt/a1/selection/selection.json",
    "--selection-digest",
    "/opt/a1/selection/selection.sha256",
]
HARNESS_PATHS = {
    "dependency_locker_sha256": ROOT / "scripts/lock_voice_receptionist_dependencies.py",
    "dockerfile_sha256": CERT_ROOT / "Dockerfile",
    "dockerignore_sha256": CERT_ROOT / "Dockerfile.dockerignore",
    "requirements_input_sha256": CERT_ROOT / "requirements.in",
    "runner_sha256": Path(__file__).resolve(),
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
        raise ContractError(f"Voice Linux command could not run: {command[0]}") from exc
    if len(result.stdout.encode()) > MAX_COMMAND_OUTPUT or len(result.stderr.encode()) > MAX_COMMAND_OUTPUT:
        raise ContractError(f"Voice Linux command output exceeded its bound: {command[0]}")
    if check and result.returncode:
        raise ContractError(
            f"Voice Linux command failed ({command[0]}, exit {result.returncode}): "
            f"{_tail(result.stderr or result.stdout)}"
        )
    return result


def _strict_json(value: str, *, label: str) -> Any:
    try:
        return json.loads(value)
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ContractError(f"Voice Linux {label} is not valid JSON") from exc


def validate_registry_image_index(
    raw: str,
    *,
    expected_platforms: list[str],
    platform_manifests: Mapping[str, str],
    platform_variants: Mapping[str, str],
    label: str,
) -> None:
    if not 0 < len(raw.encode()) <= MAX_COMMAND_OUTPUT:
        raise ContractError(f"Voice Linux {label} image index size is invalid")
    payload = _strict_json(raw, label=f"{label} image index")
    if not isinstance(payload, dict) or not isinstance(payload.get("manifests"), list):
        raise ContractError(f"Voice Linux {label} image is not a multi-platform index")
    observed: dict[str, str] = {}
    for item in payload["manifests"]:
        if not isinstance(item, dict) or not isinstance(item.get("platform"), dict):
            continue
        platform = item["platform"]
        name = f"{platform.get('os', '')}/{platform.get('architecture', '')}"
        if name not in expected_platforms or str(platform.get("variant", "")) != platform_variants[name]:
            continue
        match = HEX64_RE.fullmatch(str(item.get("digest", "")))
        if match is None or name in observed:
            raise ContractError(f"Voice Linux {label} platform manifest is ambiguous")
        observed[name] = match.group(1)
    if observed != dict(platform_manifests):
        raise ContractError(f"Voice Linux {label} platform manifests differ from the lock")


def validate_support_files(*, lock: Mapping[str, Any]) -> None:
    for field, path in HARNESS_PATHS.items():
        try:
            info = os.lstat(path)
            actual = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError as exc:
            raise ContractError(f"Voice Linux support file cannot be inspected: {path.name}") from exc
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or actual != lock["harness"][field]:
            raise ContractError(f"Voice Linux support file differs: {path.name}")
    if hashlib.sha256((CERT_ROOT / "requirements.lock").read_bytes()).hexdigest() != lock["requirements_sha256"]:
        raise ContractError("Voice Linux dependency lock differs")
    if hashlib.sha256((CERT_ROOT / "selection.json").read_bytes()).hexdigest() != lock["selection_sha256"]:
        raise ContractError("Voice Linux selection differs")


def _copy_regular(source: Path, target: Path, *, mode: int) -> None:
    try:
        info = os.lstat(source)
        payload = source.read_bytes()
    except OSError as exc:
        raise ContractError(f"Voice Linux build input cannot be inspected: {source.name}") from exc
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise ContractError(f"Voice Linux build input is not a regular file: {source.name}")
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    target.write_bytes(payload)
    target.chmod(mode)


def prepare_minimal_build_context(destination: Path) -> None:
    destination.mkdir(mode=0o700)
    for item in service_tree_manifest(SERVICE_ROOT):
        source = SERVICE_ROOT / item["path"]
        target = destination / "services/a1_voice_receptionist" / item["path"]
        _copy_regular(source, target, mode=int(item["mode"], 8))
        if target.stat().st_size != item["size"] or hashlib.sha256(target.read_bytes()).hexdigest() != item["sha256"]:
            raise ContractError("Voice Linux build context changed while copied")
    for filename in (
        "Dockerfile",
        "Dockerfile.dockerignore",
        "lock.json",
        "lock.sha256",
        "requirements.lock",
        "selection.json",
        "selection.sha256",
    ):
        _copy_regular(CERT_ROOT / filename, destination / "packaging/voice_receptionist_linux" / filename, mode=0o600)


def _docker_server_check(docker: str) -> None:
    payload = _strict_json(
        _run([docker, "version", "--format", "{{json .Server}}"], timeout=30).stdout,
        label="Docker server response",
    )
    if not isinstance(payload, dict) or payload.get("Os") != "linux":
        raise ContractError("Voice Linux certification requires a Linux Docker engine")
    _run([docker, "buildx", "version"], timeout=30)


def _inspect_one(docker: str, kind: str, identity: str) -> dict[str, Any]:
    payload = _strict_json(_run([docker, kind, "inspect", identity], timeout=30).stdout, label=f"Docker {kind}")
    if not isinstance(payload, list) or len(payload) != 1 or not isinstance(payload[0], dict):
        raise ContractError(f"Voice Linux Docker {kind} inspection is ambiguous")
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
        raise ContractError("Voice Linux Docker inspection shape is invalid")
    labels = image_config.get("Labels") or {}
    if (
        image.get("Os") != "linux"
        or image.get("Architecture") != architecture
        or image_config.get("User") != controls["user"]
        or labels.get("org.a1-suite.voice-receptionist.certification-lock-sha256") != lock_sha256
        or labels.get("org.a1-suite.voice-receptionist.requirements-sha256") != lock["requirements_sha256"]
        or labels.get("org.a1-suite.voice-receptionist.selection-sha256") != lock["selection_sha256"]
        or labels.get("org.a1-suite.voice-receptionist.service-tree-sha256") != lock["service_tree_sha256"]
        or labels.get("org.a1-suite.voice-receptionist.value-free") != "true"
    ):
        raise ContractError("Voice Linux built image identity is invalid")
    image_id = str(image.get("Id", ""))
    if HEX64_RE.fullmatch(image_id) is None or container.get("Image") != image_id:
        raise ContractError("Voice Linux container is not bound to its image")
    if state.get("ExitCode") != 0:
        raise ContractError("Voice Linux certification runtime did not exit successfully")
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
        or _normalized_options(tmpfs.get("/tmp")) != _normalized_options(controls["tmpfs"].split(":", 1)[1])
        or container.get("Mounts") not in (None, [])
    ):
        raise ContractError("Voice Linux container controls differ from the lock")
    if (container.get("NetworkSettings") or {}).get("Ports") not in (None, {}):
        raise ContractError("Voice Linux certification container exposes a port")
    environment = container_config.get("Env") or []
    forbidden = ("A1_VOICE_", "LIVEKIT_", "OPENAI_", "AZURE_", "ELEVENLABS_", "GOOGLE_")
    if any(str(item).startswith(forbidden) for item in environment):
        raise ContractError("Voice Linux certification container received provider configuration")
    return image_id


def controls_value(lock: Mapping[str, Any], name: str) -> str:
    value = lock["runtime_controls"].get(name)
    if not isinstance(value, str) or not value:
        raise ContractError(f"Voice Linux runtime control is invalid: {name}")
    return value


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
    tag = f"a1-voice-linux-cert:{lock_sha256[:12]}-{architecture}"
    container_name = f"a1-voice-linux-cert-{os.getpid()}-{architecture}"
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
        str(context / "packaging/voice_receptionist_linux/Dockerfile"),
        "--tag",
        tag,
        "--build-arg",
        f"BASE_IMAGE={lock['base_image']}",
        "--build-arg",
        f"CERTIFICATION_LOCK_SHA256={lock_sha256}",
        "--build-arg",
        f"SERVICE_TREE_SHA256={lock['service_tree_sha256']}",
        "--build-arg",
        f"SELECTION_SHA256={lock['selection_sha256']}",
        "--build-arg",
        f"REQUIREMENTS_SHA256={lock['requirements_sha256']}",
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
                "1.5",
                "--tmpfs",
                controls_value(lock, "tmpfs"),
                "--user",
                controls_value(lock, "user"),
                tag,
            ],
            timeout=30,
        )
        if not re.fullmatch(r"[0-9a-f]{64}\n?", create.stdout):
            raise ContractError("Voice Linux Docker create returned an invalid identity")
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
                f"Voice Linux runtime failed ({platform_name}, exit {started.returncode}): "
                f"{_tail(started.stderr or started.stdout)}"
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


def certify(*, output: Path, docker: str = "docker", keep_images: bool = False) -> dict[str, Any]:
    lock, lock_sha256 = load_linux_certification_lock(
        CERT_ROOT / "lock.json",
        CERT_ROOT / "lock.sha256",
        service_root=SERVICE_ROOT,
    )
    validate_support_files(lock=lock)
    _docker_server_check(docker)
    base_index = _run([docker, "buildx", "imagetools", "inspect", "--raw", lock["base_image"]], timeout=120)
    validate_registry_image_index(
        base_index.stdout,
        expected_platforms=lock["expected_platforms"],
        platform_manifests=lock["platform_manifests"],
        platform_variants=lock["platform_variants"],
        label="base",
    )
    livekit = lock["artifacts"]["livekit_server"]
    livekit_index = _run([docker, "buildx", "imagetools", "inspect", "--raw", livekit["image"]], timeout=120)
    validate_registry_image_index(
        livekit_index.stdout,
        expected_platforms=lock["expected_platforms"],
        platform_manifests=livekit["platform_manifests"],
        platform_variants=livekit["platform_variants"],
        label="LiveKit Server",
    )
    with tempfile.TemporaryDirectory(prefix="a1-voice-linux-context-") as temporary:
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
        "build_registry_accessed": True,
        "certification_version": lock["certification_version"],
        "certified_at": certified_at,
        "livekit_server_registry_metadata_verified": True,
        "lock_sha256": lock_sha256,
        "model_operation_attempted": False,
        "platforms": platforms,
        "private_data_emitted": False,
        "production_enabled": False,
        "provider_operation_attempted": False,
        "provider_tuple_signed": False,
        "runtime_network_operation_attempted": False,
        "schema_version": 1,
        "selection_sha256": lock["selection_sha256"],
        "service_tree_sha256": lock["service_tree_sha256"],
        "status": "PASS_MODEL_OFF_VOICE_MEDIA_NATIVE_LINUX_MATRIX",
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
        "selection_sha256": lock["selection_sha256"],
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
    print(canonical_bytes(summary).decode(), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
