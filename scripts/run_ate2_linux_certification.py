#!/usr/bin/env python3
"""Build and run the exact-model ATE-2 Linux certification harness."""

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
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rag.engine.ate2_semantic_retrieval import load_ate2_lock, verify_model_snapshot  # noqa: E402

CERT_ROOT = ROOT / "packaging/copilot_semantic_linux"
LOCK_PATH = CERT_ROOT / "lock.json"
LOCK_DIGEST_PATH = CERT_ROOT / "lock.sha256"
HEX64_RE = re.compile(r"(?:sha256:)?([0-9a-f]{64})\Z")
PLATFORM_ARCHITECTURES = {"linux/amd64": "amd64", "linux/arm64": "arm64"}
MAX_OUTPUT_BYTES = 4 * 1024 * 1024
BUILD_TIMEOUT_SECONDS = 45 * 60
RUNTIME_TIMEOUT_SECONDS = 20 * 60


def _run(command: Sequence[str], *, timeout: int, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        list(command),
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
        env=os.environ.copy(),
    )
    if len(result.stdout.encode()) > MAX_OUTPUT_BYTES or len(result.stderr.encode()) > MAX_OUTPUT_BYTES:
        raise RuntimeError(f"ATE-2 Linux command output exceeded its bound: {command[0]}")
    if check and result.returncode:
        detail = "\n".join((result.stderr or result.stdout).splitlines()[-40:])[:12000]
        raise RuntimeError(f"ATE-2 Linux command failed ({command[0]}): {detail}")
    return result


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise RuntimeError(f"duplicate ATE-2 Linux JSON key: {key}")
        result[key] = value
    return result


def _json(value: str, *, label: str) -> Any:
    try:
        return json.loads(value, object_pairs_hook=_strict_object)
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"ATE-2 Linux {label} is invalid JSON") from exc


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_lock() -> tuple[dict[str, Any], str]:
    raw = LOCK_PATH.read_bytes()
    lock = _json(raw.decode("utf-8"), label="certification lock")
    digest = hashlib.sha256(raw).hexdigest()
    recorded = LOCK_DIGEST_PATH.read_text(encoding="ascii").strip().split()
    if recorded != [digest, "lock.json"]:
        raise RuntimeError("ATE-2 Linux certification digest differs")
    if (
        not isinstance(lock, dict)
        or lock.get("schema_version") != 1
        or lock.get("certification_version") != "0.1.0"
        or lock.get("production_enabled") is not False
        or lock.get("expected_platforms") != ["linux/amd64", "linux/arm64"]
        or lock.get("python_version") != "3.12.11"
    ):
        raise RuntimeError("ATE-2 Linux certification lock contract differs")
    return lock, digest


def _validate_inputs(lock: Mapping[str, Any], model_dir: Path) -> None:
    inputs = lock.get("inputs")
    if not isinstance(inputs, dict) or not inputs:
        raise RuntimeError("ATE-2 Linux input manifest is missing")
    for relative, identity in inputs.items():
        if not isinstance(relative, str) or Path(relative).is_absolute() or ".." in Path(relative).parts:
            raise RuntimeError("ATE-2 Linux input path is unsafe")
        path = ROOT / relative
        info = os.lstat(path)
        if (
            stat.S_ISLNK(info.st_mode)
            or not stat.S_ISREG(info.st_mode)
            or not isinstance(identity, dict)
            or set(identity) != {"sha256", "size"}
            or info.st_size != identity["size"]
            or _sha256(path) != identity["sha256"]
        ):
            raise RuntimeError(f"ATE-2 Linux input differs: {relative}")
    model_lock, model_lock_sha256 = load_ate2_lock(ROOT / "data/governance/ate2_legal_semantic_lock_v1.json")
    if (
        model_lock_sha256 != lock.get("model_lock_sha256")
        or verify_model_snapshot(model_dir, model_lock) != lock.get("model_snapshot_tree_sha256")
    ):
        raise RuntimeError("ATE-2 Linux model identity differs")
    for platform_name, suffix in (("linux/amd64", "amd64"), ("linux/arm64", "arm64")):
        requirements = CERT_ROOT / f"requirements.linux-{suffix}.lock.txt"
        if _sha256(requirements) != lock["requirements_sha256"][platform_name]:
            raise RuntimeError(f"ATE-2 Linux dependency lock differs: {platform_name}")


def _docker_server(docker: str) -> dict[str, Any]:
    server = _json(
        _run([docker, "version", "--format", "{{json .Server}}"], timeout=30).stdout,
        label="Docker server response",
    )
    if not isinstance(server, dict) or server.get("Os") != "linux" or server.get("Arch") not in {"amd64", "arm64"}:
        raise RuntimeError("ATE-2 certification requires a supported Linux Docker engine")
    _run([docker, "buildx", "version"], timeout=30)
    return server


def _validate_base_index(docker: str, lock: Mapping[str, Any]) -> None:
    raw = _run([docker, "buildx", "imagetools", "inspect", "--raw", lock["base_image"]], timeout=120).stdout
    payload = _json(raw, label="base image index")
    if not isinstance(payload, dict) or not isinstance(payload.get("manifests"), list):
        raise RuntimeError("ATE-2 base image is not a multi-platform index")
    observed: dict[str, str] = {}
    for item in payload["manifests"]:
        platform = item.get("platform", {}) if isinstance(item, dict) else {}
        name = f"{platform.get('os', '')}/{platform.get('architecture', '')}"
        if name not in lock["expected_platforms"] or str(platform.get("variant", "")) != lock["platform_variants"][name]:
            continue
        match = HEX64_RE.fullmatch(str(item.get("digest", "")))
        if match is None or name in observed:
            raise RuntimeError("ATE-2 base image platform manifest is ambiguous")
        observed[name] = match.group(1)
    if observed != lock["platform_manifests"]:
        raise RuntimeError("ATE-2 base image platform manifests differ")


def _copy_regular(source: Path, target: Path) -> None:
    info = os.lstat(source)
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise RuntimeError(f"ATE-2 build input is unsafe: {source.name}")
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    shutil.copyfile(source, target)
    target.chmod(0o600)
    if target.stat().st_size != info.st_size or _sha256(target) != _sha256(source):
        raise RuntimeError("ATE-2 build input changed while copied")


def _build_context(destination: Path, lock: Mapping[str, Any]) -> None:
    info = os.lstat(destination)
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode) or any(destination.iterdir()):
        raise RuntimeError("ATE-2 build context is unsafe or not empty")
    destination.chmod(0o700)
    for relative in lock["inputs"]:
        _copy_regular(ROOT / relative, destination / relative)
    _copy_regular(LOCK_PATH, destination / "packaging/copilot_semantic_linux/lock.json")
    _copy_regular(LOCK_DIGEST_PATH, destination / "packaging/copilot_semantic_linux/lock.sha256")


def _inspect_one(docker: str, kind: str, identity: str) -> dict[str, Any]:
    payload = _json(_run([docker, kind, "inspect", identity], timeout=30).stdout, label=f"Docker {kind}")
    if not isinstance(payload, list) or len(payload) != 1 or not isinstance(payload[0], dict):
        raise RuntimeError(f"ATE-2 Docker {kind} inspection is ambiguous")
    return payload[0]


def _validate_runtime_receipt(receipt: Any, *, lock: Mapping[str, Any], lock_sha256: str, platform_name: str) -> None:
    if not isinstance(receipt, dict):
        raise RuntimeError("ATE-2 runtime receipt is not an object")
    required = {
        "authority_refusal",
        "certification_lock_sha256",
        "corpus_sha256",
        "dependencies",
        "document_count",
        "index_sha256",
        "measured",
        "minimum_cosine_score",
        "model_id",
        "model_lock_sha256",
        "model_revision",
        "model_snapshot_tree_sha256",
        "platform",
        "production_approval_effect",
        "python_version",
        "query_normalizer",
        "queries",
        "schema_version",
        "status",
    }
    if set(receipt) != required:
        raise RuntimeError("ATE-2 runtime receipt fields differ")
    if (
        receipt["schema_version"] != 1
        or receipt["status"] != "PASS_EXACT_ATE2_LINUX_RUNTIME_CANDIDATE"
        or receipt["platform"] != platform_name
        or receipt["certification_lock_sha256"] != lock_sha256
        or receipt["model_lock_sha256"] != lock["model_lock_sha256"]
        or receipt["model_snapshot_tree_sha256"] != lock["model_snapshot_tree_sha256"]
        or receipt["minimum_cosine_score"] != 0.6
        or receipt["query_normalizer"] != "a1-eastern-armenian-latin-v2"
        or receipt["production_approval_effect"] != "none"
        or receipt["python_version"] != lock["python_version"]
        or receipt["document_count"] != 4
        or receipt["authority_refusal"] != {"passed": True, "reason_code": "source_authority_is_insufficient"}
        or len(receipt["queries"]) != 3
    ):
        raise RuntimeError("ATE-2 runtime receipt contract differs")


def _validate_inspection(
    container: Mapping[str, Any],
    image: Mapping[str, Any],
    *,
    lock: Mapping[str, Any],
    lock_sha256: str,
    model_dir: Path,
    platform_name: str,
) -> str:
    controls = lock["runtime_controls"]
    architecture = PLATFORM_ARCHITECTURES[platform_name]
    image_config = image.get("Config") or {}
    container_config = container.get("Config") or {}
    host = container.get("HostConfig") or {}
    labels = image_config.get("Labels") or {}
    mounts = host.get("Mounts") or []
    if (
        image.get("Os") != "linux"
        or image.get("Architecture") != architecture
        or image_config.get("User") != controls["user"]
        or labels.get("org.a1-suite.ate2.certification-lock-sha256") != lock_sha256
        or labels.get("org.a1-suite.ate2.model-lock-sha256") != lock["model_lock_sha256"]
        or labels.get("org.a1-suite.ate2.requirements-sha256") != lock["requirements_sha256"][platform_name]
        or labels.get("org.a1-suite.ate2.production-enabled") != "false"
        or container_config.get("User") != controls["user"]
        or host.get("NetworkMode") != controls["network_mode"]
        or host.get("ReadonlyRootfs") is not True
        or host.get("CapDrop") != [controls["cap_drop"]]
        or not any(str(item).startswith("no-new-privileges") for item in (host.get("SecurityOpt") or []))
        or host.get("PidsLimit") != controls["pids_limit"]
        or host.get("Memory") != controls["memory_bytes"]
        or host.get("NanoCpus") != controls["nano_cpus"]
        or host.get("Privileged") is not False
        or len(mounts) != 1
    ):
        raise RuntimeError("ATE-2 certification container controls differ")
    mount = mounts[0]
    if (
        mount.get("Type") != "bind"
        or Path(mount.get("Source", "")) != model_dir
        or mount.get("Target") != controls["model_mount_container_path"]
        or mount.get("ReadOnly") is not True
    ):
        raise RuntimeError("ATE-2 certification model mount differs")
    if (container.get("State") or {}).get("ExitCode") != 0 or (container.get("NetworkSettings") or {}).get("Ports") not in (None, {}):
        raise RuntimeError("ATE-2 certification container result is unsafe")
    environment = container_config.get("Env") or []
    forbidden = ("OPENAI_", "AZURE_", "GOOGLE_", "ANTHROPIC_", "A1_LEGAL_RAG_GENERATOR_")
    if any(str(item).startswith(forbidden) for item in environment):
        raise RuntimeError("ATE-2 certification container received provider configuration")
    image_id = str(image.get("Id", ""))
    if HEX64_RE.fullmatch(image_id) is None or container.get("Image") != image_id:
        raise RuntimeError("ATE-2 certification image identity is invalid")
    return image_id


def _certify_platform(
    docker: str,
    context: Path,
    model_dir: Path,
    platform_name: str,
    lock: Mapping[str, Any],
    lock_sha256: str,
    server_architecture: str,
) -> dict[str, Any]:
    architecture = PLATFORM_ARCHITECTURES[platform_name]
    tag = f"a1-ate2-linux-cert:{lock_sha256[:12]}-{architecture}"
    container_name = f"a1-ate2-linux-cert-{os.getpid()}-{architecture}"
    _run(
        [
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
            str(context / "packaging/copilot_semantic_linux/Dockerfile"),
            "--tag",
            tag,
            "--build-arg",
            f"BASE_IMAGE={lock['base_image']}",
            "--build-arg",
            f"CERTIFICATION_LOCK_SHA256={lock_sha256}",
            "--build-arg",
            f"MODEL_LOCK_SHA256={lock['model_lock_sha256']}",
            "--build-arg",
            f"REQUIREMENTS_SHA256={lock['requirements_sha256'][platform_name]}",
            str(context),
        ],
        timeout=BUILD_TIMEOUT_SECONDS,
    )
    controls = lock["runtime_controls"]
    command = [
        docker,
        "create",
        "--name",
        container_name,
        "--platform",
        platform_name,
        "--network",
        controls["network_mode"],
        "--read-only",
        "--user",
        controls["user"],
        "--cap-drop",
        controls["cap_drop"],
        "--security-opt",
        "no-new-privileges:true",
        "--pids-limit",
        str(controls["pids_limit"]),
        "--memory",
        str(controls["memory_bytes"]),
        "--cpus",
        str(controls["nano_cpus"] / 1_000_000_000),
        "--tmpfs",
        controls["tmpfs"],
        "--mount",
        f"type=bind,src={model_dir},dst={controls['model_mount_container_path']},readonly",
        tag,
        "--certification-lock",
        "/opt/a1/linux-cert/lock.json",
        "--certification-lock-digest",
        "/opt/a1/linux-cert/lock.sha256",
        "--expected-platform",
        platform_name,
        "--manifest",
        "/opt/a1/rag/fixtures/legal_corpus_v1/manifest.json",
        "--model-dir",
        controls["model_mount_container_path"],
        "--model-lock",
        "/opt/a1/data/governance/ate2_legal_semantic_lock_v1.json",
        "--policy",
        "/opt/a1/data/governance/legal_rag_source_policy_v1.json",
        "--work-dir",
        "/tmp/a1-ate2",
    ]
    try:
        _run(command, timeout=60)
        execution = _run([docker, "start", "--attach", container_name], timeout=RUNTIME_TIMEOUT_SECONDS, check=False)
        container = _inspect_one(docker, "container", container_name)
        image = _inspect_one(docker, "image", tag)
        if execution.returncode:
            detail = "\n".join((execution.stderr or execution.stdout).splitlines()[-40:])
            raise RuntimeError(f"ATE-2 runtime probe failed: {detail}")
        receipt = _json(execution.stdout.strip(), label="runtime receipt")
        _validate_runtime_receipt(receipt, lock=lock, lock_sha256=lock_sha256, platform_name=platform_name)
        image_id = _validate_inspection(
            container,
            image,
            lock=lock,
            lock_sha256=lock_sha256,
            model_dir=model_dir,
            platform_name=platform_name,
        )
        return {
            "container_controls_passed": True,
            "image_id": image_id,
            "native_execution": server_architecture == architecture,
            "platform": platform_name,
            "runtime": receipt,
            "status": "PASS_NATIVE" if server_architecture == architecture else "PASS_EMULATED",
        }
    finally:
        _run([docker, "rm", "--force", container_name], timeout=60, check=False)
        _run([docker, "image", "rm", "--force", tag], timeout=120, check=False)


def _write_evidence(path: Path, payload: Mapping[str, Any]) -> None:
    path = path.expanduser()
    if not path.is_absolute() or path.exists() or path.is_symlink():
        raise RuntimeError("ATE-2 certification evidence target must be a new absolute path")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.parent.chmod(0o700)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
    except Exception:
        path.unlink(missing_ok=True)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docker", default="docker")
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--platform", action="append", choices=sorted(PLATFORM_ARCHITECTURES))
    arguments = parser.parse_args()
    model_dir = arguments.model_dir.expanduser().resolve(strict=True)
    lock, lock_sha256 = _load_lock()
    _validate_inputs(lock, model_dir)
    server = _docker_server(arguments.docker)
    _validate_base_index(arguments.docker, lock)
    platforms = arguments.platform or [f"linux/{server['Arch']}"]
    if len(platforms) != len(set(platforms)):
        raise SystemExit("ATE-2 certification platforms are duplicated")
    with tempfile.TemporaryDirectory(prefix="a1-ate2-linux-context-") as temporary:
        context = Path(temporary)
        _build_context(context, lock)
        results = [
            _certify_platform(
                arguments.docker,
                context,
                model_dir,
                platform_name,
                lock,
                lock_sha256,
                server["Arch"],
            )
            for platform_name in platforms
        ]
    payload = {
        "certification_lock_sha256": lock_sha256,
        "generated_at": dt.datetime.now(dt.UTC).replace(microsecond=0).isoformat(),
        "host_paths_recorded": False,
        "model_snapshot_tree_sha256": lock["model_snapshot_tree_sha256"],
        "production_approval_effect": "none",
        "results": results,
        "schema_version": 1,
        "status": "PASS_ATE2_LINUX_RUNTIME_CANDIDATE",
    }
    _write_evidence(arguments.evidence, payload)
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
