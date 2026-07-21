#!/usr/bin/env python3
"""Build and certify the exact Armenian TTS candidate on Linux amd64 and arm64."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services/a1_voice_tts"))

from a1_voice_tts.linux_certification import (  # noqa: E402
    canonical_json,
    digest,
    load_lock,
    validate_matrix_receipt,
    validate_probe_receipt,
    write_lock,
)

LOCK_PATH = ROOT / "packaging/voice_tts_linux/runtime-lock.json"
CHECKSUM_PATH = ROOT / "packaging/voice_tts_linux/runtime-lock.sha256"


def _run(command: list[str], *, capture: bool = False) -> str:
    result = subprocess.run(
        command,
        cwd=ROOT,
        check=True,
        text=True,
        stdout=subprocess.PIPE if capture else None,
    )
    return result.stdout.strip() if capture else ""


def _file_sha256(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def _certify(model_dir: Path, output: Path) -> dict:
    lock, lock_sha256 = load_lock(ROOT, LOCK_PATH, CHECKSUM_PATH)
    model = model_dir / "hy_AM-gor-medium.onnx"
    config = model_dir / "hy_AM-gor-medium.onnx.json"
    if not model.is_file() or not config.is_file() or model.is_symlink() or config.is_symlink():
        raise ValueError("exact Armenian model files are missing or unsafe")
    if _file_sha256(model) != lock["model_sha256"]:
        raise ValueError("Armenian model digest mismatch")
    if _file_sha256(config) != lock["config_sha256"]:
        raise ValueError("Armenian config digest mismatch")
    platforms = []
    for platform_name in lock["expected_architectures"]:
        architecture = platform_name.split("/", 1)[1]
        tag = f"a1-suite-tts:cert-{architecture}-{lock['runtime_tree_sha256'][:12]}"
        _run(
            [
                "docker",
                "buildx",
                "build",
                "--platform",
                platform_name,
                "--load",
                "-t",
                tag,
                "-f",
                "services/a1_tts/Dockerfile",
                ".",
            ]
        )
        image_id = _run(["docker", "image", "inspect", "--format", "{{.Id}}", tag], capture=True)
        raw_probe = _run(
            [
                "docker",
                "run",
                "--rm",
                "--platform",
                platform_name,
                "--network",
                "none",
                "--read-only",
                "--tmpfs",
                "/tmp:size=64m,mode=1777",
                "--cap-drop",
                "ALL",
                "--security-opt",
                "no-new-privileges",
                "-v",
                f"{model_dir.resolve()}:/voices:ro",
                tag,
                "python",
                "-m",
                "a1_voice_tts.linux_probe",
                "--lock-sha256",
                lock_sha256,
            ],
            capture=True,
        )
        probe = json.loads(raw_probe.splitlines()[-1])
        validate_probe_receipt(probe, lock=lock, lock_sha256=lock_sha256, platform_name=platform_name)
        platforms.append(
            {
                "image_id": image_id,
                "platform": platform_name,
                "probe": probe,
                "probe_sha256": digest(probe),
            }
        )
    receipt = {
        "build_network_used_for_hash_pinned_dependencies": True,
        "certified_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "customer_data_used": False,
        "lock_sha256": lock_sha256,
        "platforms": platforms,
        "production_enabled": False,
        "quality_certified": False,
        "runtime_network": "none",
        "runtime_tree_sha256": lock["runtime_tree_sha256"],
        "schema_version": 1,
        "status": "PASS_TTS_DUAL_ARCH_LINUX_RUNTIME_CANDIDATE",
    }
    validate_matrix_receipt(receipt, lock=lock, lock_sha256=lock_sha256)
    raw = canonical_json(receipt)
    descriptor = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())
    return {"receipt_sha256": digest(receipt), "status": receipt["status"]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("write-lock")
    subparsers.add_parser("validate")
    certify = subparsers.add_parser("certify")
    certify.add_argument("--model-dir", type=Path, required=True)
    certify.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "write-lock":
        print(write_lock(ROOT, LOCK_PATH, CHECKSUM_PATH))
        return 0
    if args.command == "validate":
        _, lock_sha256 = load_lock(ROOT, LOCK_PATH, CHECKSUM_PATH)
        print(f"PASS_TTS_LINUX_LOCK sha256={lock_sha256} production=false quality=false")
        return 0
    result = _certify(args.model_dir.resolve(), args.output.resolve())
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
