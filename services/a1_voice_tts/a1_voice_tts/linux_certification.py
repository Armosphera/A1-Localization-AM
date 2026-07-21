"""Exact development lock and receipt checks for the Armenian TTS Linux runtime."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from pathlib import Path
from typing import Any

from .contract import VoiceTTSError

BASE_IMAGE = (
    "python:3.12-slim@sha256:57cd7c3a7a273101a6485ba99423ee568157882804b1124b4dd04266317710de"
)
EXPECTED_ARCHITECTURES = {"linux/amd64": "x86_64", "linux/arm64": "aarch64"}
DEPENDENCY_LICENSES = {
    "flatbuffers": {"license": "Apache-2.0", "version": "25.12.19"},
    "numpy": {"license": "BSD-3-Clause", "version": "2.5.1"},
    "onnxruntime": {"license": "MIT", "version": "1.27.0"},
    "packaging": {"license": "Apache-2.0 OR BSD-2-Clause", "version": "26.2"},
    "pathvalidate": {"license": "MIT", "version": "3.3.1"},
    "piper-tts": {"license": "GPL-3.0-or-later", "version": "1.5.0"},
    "protobuf": {"license": "BSD-3-Clause", "version": "7.35.1"},
}
HEX64_RE = re.compile(r"[0-9a-f]{64}\Z")
MAX_LOCK_BYTES = 256 * 1024


def canonical_json(payload: Any) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def digest(payload: Any) -> str:
    return hashlib.sha256(canonical_json(payload)).hexdigest()


def _regular_bytes(path: Path, *, maximum_bytes: int) -> bytes:
    try:
        info = os.lstat(path)
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= maximum_bytes:
            raise OSError("unsafe file")
        return path.read_bytes()
    except OSError as exc:
        raise VoiceTTSError("tts_linux_file_unreadable") from exc


def runtime_tree_manifest(root: Path) -> list[dict[str, Any]]:
    fixed = [
        ".dockerignore",
        "services/a1_tts/Dockerfile",
        "services/a1_tts/VERSION",
        "services/a1_tts/requirements.in",
        "services/a1_tts/requirements.lock",
        "services/a1_tts/server.py",
        "packaging/voice_tts_linux/selection.json",
        "packaging/voice_tts_linux/selection.sha256",
        "packaging/voice_tts_linux/voice-manifest.example.json",
        "packaging/voice_tts_linux/voice-manifest.example.sha256",
    ]
    package = sorted(
        path.relative_to(root).as_posix()
        for path in (root / "services/a1_voice_tts/a1_voice_tts").glob("*.py")
        if path.is_file() and not path.is_symlink()
    )
    entries = []
    for relative in fixed + package:
        raw = _regular_bytes(root / relative, maximum_bytes=2 * 1024 * 1024)
        entries.append({"bytes": len(raw), "path": relative, "sha256": hashlib.sha256(raw).hexdigest()})
    return entries


def runtime_tree_sha256(root: Path) -> str:
    return digest(runtime_tree_manifest(root))


def expected_lock(root: Path) -> dict[str, Any]:
    selection = _regular_bytes(root / "packaging/voice_tts_linux/selection.json", maximum_bytes=256 * 1024)
    manifest = _regular_bytes(
        root / "packaging/voice_tts_linux/voice-manifest.example.json",
        maximum_bytes=256 * 1024,
    )
    requirements = _regular_bytes(root / "services/a1_tts/requirements.lock", maximum_bytes=2 * 1024 * 1024)
    return {
        "base_image": BASE_IMAGE,
        "candidate_id": "piper-gor-v3-evaluation",
        "config_sha256": "955e32363a4636fa13ca6b0cf70d12ac2f2745470b026e0919cd33d5f82cb19c",
        "dependency_licenses": DEPENDENCY_LICENSES,
        "expected_architectures": EXPECTED_ARCHITECTURES,
        "manifest_sha256": hashlib.sha256(manifest).hexdigest(),
        "model_sha256": "1c91fc33fecbbfc6b7921f9d11fd7487a859053a3a1987147f5c361155b89e7c",
        "production_enabled": False,
        "quality_certified": False,
        "requirements_sha256": hashlib.sha256(requirements).hexdigest(),
        "runtime_controls": {
            "cap_drop": ["ALL"],
            "network": "none",
            "no_new_privileges": True,
            "read_only_root": True,
            "run_as_uid": 65534,
            "voice_mount_read_only": True,
        },
        "runtime_tree_sha256": runtime_tree_sha256(root),
        "schema_version": 1,
        "selection_sha256": hashlib.sha256(selection).hexdigest(),
        "service": "a1_voice_tts_linux",
        "status": "development_candidate_quality_hold",
    }


def write_lock(root: Path, lock_path: Path, checksum_path: Path) -> str:
    raw = canonical_json(expected_lock(root))
    lock_path.write_bytes(raw)
    checksum = hashlib.sha256(raw).hexdigest()
    checksum_path.write_text(f"{checksum}  {lock_path.name}\n", encoding="ascii")
    return checksum


def load_lock(root: Path, lock_path: Path, checksum_path: Path) -> tuple[dict[str, Any], str]:
    raw = _regular_bytes(lock_path, maximum_bytes=MAX_LOCK_BYTES)
    actual = hashlib.sha256(raw).hexdigest()
    try:
        expected_checksum = checksum_path.read_text(encoding="ascii")
        payload = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise VoiceTTSError("tts_linux_lock_invalid") from exc
    if expected_checksum != f"{actual}  {lock_path.name}\n" or payload != expected_lock(root):
        raise VoiceTTSError("tts_linux_lock_mismatch")
    return payload, actual


def validate_probe_receipt(receipt: Any, *, lock: dict[str, Any], lock_sha256: str, platform_name: str) -> None:
    architecture = lock["expected_architectures"].get(platform_name)
    if (
        not isinstance(receipt, dict)
        or receipt.get("schema_version") != 1
        or receipt.get("status") != "PASS_TTS_LINUX_RUNTIME_CANDIDATE"
        or receipt.get("platform") != "linux"
        or receipt.get("architecture") != architecture
        or receipt.get("uid") != 65534
        or receipt.get("gid") != 65534
        or receipt.get("candidate_id") != lock["candidate_id"]
        or receipt.get("provider") != "piper_local"
        or receipt.get("selection_sha256") != lock["selection_sha256"]
        or receipt.get("manifest_sha256") != lock["manifest_sha256"]
        or receipt.get("lock_sha256") != lock_sha256
        or HEX64_RE.fullmatch(str(receipt.get("output_sha256"))) is None
        or not isinstance(receipt.get("audio_bytes"), int)
        or receipt["audio_bytes"] <= 44
        or not isinstance(receipt.get("latency_ms"), int)
        or receipt["latency_ms"] < 0
        or receipt.get("synthetic_input") is not True
        or receipt.get("customer_data_used") is not False
        or receipt.get("network_operation_attempted") is not False
        or receipt.get("quality_certified") is not False
        or receipt.get("production_enabled") is not False
    ):
        raise VoiceTTSError("tts_linux_probe_receipt_invalid")


def validate_matrix_receipt(receipt: Any, *, lock: dict[str, Any], lock_sha256: str) -> None:
    platforms = receipt.get("platforms") if isinstance(receipt, dict) else None
    if (
        not isinstance(receipt, dict)
        or receipt.get("schema_version") != 1
        or receipt.get("status") != "PASS_TTS_DUAL_ARCH_LINUX_RUNTIME_CANDIDATE"
        or receipt.get("lock_sha256") != lock_sha256
        or receipt.get("runtime_tree_sha256") != lock["runtime_tree_sha256"]
        or receipt.get("runtime_network") != "none"
        or receipt.get("build_network_used_for_hash_pinned_dependencies") is not True
        or receipt.get("customer_data_used") is not False
        or receipt.get("quality_certified") is not False
        or receipt.get("production_enabled") is not False
        or not isinstance(platforms, list)
        or [item.get("platform") for item in platforms if isinstance(item, dict)]
        != list(lock["expected_architectures"])
    ):
        raise VoiceTTSError("tts_linux_matrix_receipt_invalid")
    for item in platforms:
        if (
            set(item) != {"image_id", "platform", "probe", "probe_sha256"}
            or not isinstance(item["image_id"], str)
            or not item["image_id"].startswith("sha256:")
            or item["probe_sha256"] != digest(item["probe"])
        ):
            raise VoiceTTSError("tts_linux_matrix_receipt_invalid")
        validate_probe_receipt(
            item["probe"],
            lock=lock,
            lock_sha256=lock_sha256,
            platform_name=item["platform"],
        )
