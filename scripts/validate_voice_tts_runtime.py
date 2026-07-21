#!/usr/bin/env python3
"""Validate the fail-closed Armenian TTS runtime and packaging contract."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services/a1_voice_tts"))

from a1_voice_tts import (  # noqa: E402
    VoiceTTSError,
    load_benchmark,
    load_runtime_manifest,
    load_selection,
)
from a1_voice_tts.linux_certification import load_lock  # noqa: E402

EXPECTED_REQUIREMENTS = {
    "flatbuffers": "25.12.19",
    "numpy": "2.5.1",
    "onnxruntime": "1.27.0",
    "packaging": "26.2",
    "pathvalidate": "3.3.1",
    "piper-tts": "1.5.0",
    "protobuf": "7.35.1",
}
PACKAGE_RE = re.compile(r"^([a-zA-Z0-9_.-]+)==([^\\\s]+) \\\s*$", re.MULTILINE)


def _regular_text(path: Path, *, encoding: str = "utf-8", maximum_bytes: int = 2 * 1024 * 1024) -> str:
    try:
        info = os.lstat(path)
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= maximum_bytes:
            raise OSError("unsafe file")
        return path.read_text(encoding=encoding)
    except (OSError, UnicodeError) as exc:
        raise ValueError(f"unsafe or unreadable TTS asset: {path.name}") from exc


def _validate_requirements(root: Path, problems: list[str]) -> None:
    requirements_input = root / "services/a1_tts/requirements.in"
    requirements_lock = root / "services/a1_tts/requirements.lock"
    try:
        direct = _regular_text(requirements_input, encoding="ascii")
        locked = _regular_text(requirements_lock, encoding="ascii")
    except ValueError as exc:
        problems.append(str(exc))
        return
    if direct != "piper-tts==1.5.0\n":
        problems.append("TTS direct dependency input is not exact")
    observed = {name.casefold().replace("_", "-"): version for name, version in PACKAGE_RE.findall(locked)}
    if observed != EXPECTED_REQUIREMENTS:
        problems.append("TTS transitive dependency set is not exact")
    blocks = re.split(r"(?=^[a-zA-Z0-9_.-]+==)", locked, flags=re.MULTILINE)[1:]
    if len(blocks) != len(EXPECTED_REQUIREMENTS) or any("--hash=sha256:" not in block for block in blocks):
        problems.append("TTS dependency lock is not hash-complete")
    active = "\n".join(line for line in locked.splitlines() if not line.lstrip().startswith("#")).casefold()
    if any(token in active for token in ("http://", "https://", "--index", " -e ", " @ ")):
        problems.append("TTS dependency lock contains an unbounded source")

    try:
        licenses = json.loads(_regular_text(root / "data/governance/python_dependency_license_lock.json"))
    except (ValueError, json.JSONDecodeError) as exc:
        problems.append(f"TTS dependency license inventory cannot be loaded: {exc}")
        return
    packages = licenses.get("packages") if isinstance(licenses, dict) else None
    if not isinstance(packages, dict) or any(
        f"{name}=={version}" not in packages for name, version in EXPECTED_REQUIREMENTS.items()
    ):
        problems.append("TTS dependency licenses are incomplete")


def validate(root: Path = ROOT) -> list[str]:
    problems: list[str] = []
    selection_path = root / "packaging/voice_tts_linux/selection.json"
    selection_checksum = root / "packaging/voice_tts_linux/selection.sha256"
    manifest_path = root / "packaging/voice_tts_linux/voice-manifest.example.json"
    manifest_checksum = root / "packaging/voice_tts_linux/voice-manifest.example.sha256"
    benchmark_path = root / "data/governance/armenian_voice_tts_benchmark_v1.json"
    try:
        selection, selection_sha256 = load_selection(selection_path, selection_checksum)
        manifest = load_runtime_manifest(
            manifest_path,
            manifest_checksum,
            selection=selection,
            selection_sha256=selection_sha256,
        )
        benchmark, _ = load_benchmark(benchmark_path)
        linux_lock, _ = load_lock(
            root,
            root / "packaging/voice_tts_linux/runtime-lock.json",
            root / "packaging/voice_tts_linux/runtime-lock.sha256",
        )
        development = yaml.safe_load(_regular_text(root / "release/voice_tts_development.yml"))
    except (VoiceTTSError, ValueError, yaml.YAMLError) as exc:
        code = exc.code if isinstance(exc, VoiceTTSError) else type(exc).__name__
        return [f"TTS checksummed contract is invalid: {code}"]
    if (
        manifest.scope != "local_evaluation"
        or sorted(manifest.routes) != ["hy"]
        or manifest.routes["hy"].candidate_id != "piper-gor-v3-evaluation"
        or len(benchmark["utterances"]) != 12
        or benchmark["latency_measurement"] != "full_response_ms_not_streaming_first_audio"
        or selection["runtime_controls"]["allow_cross_language_fallback"] is not False
        or selection["customer_production_enabled"] is not False
        or linux_lock["quality_certified"] is not False
        or linux_lock["production_enabled"] is not False
        or not isinstance(development, dict)
        or development.get("status") != "pass_dual_arch_linux_runtime_candidate_quality_hold"
        or development.get("runtime_lock", {}).get("sha256")
        != hashlib.sha256((root / "packaging/voice_tts_linux/runtime-lock.json").read_bytes()).hexdigest()
        or development.get("runtime_lock", {}).get("runtime_tree_sha256") != linux_lock["runtime_tree_sha256"]
        or development.get("linux_certification", {}).get("platforms") != ["linux/amd64", "linux/arm64"]
        or development.get("linux_certification", {}).get("runtime_network") != "none"
        or development.get("linux_certification", {}).get("quality_certified") is not False
        or development.get("linux_certification", {}).get("production_enabled") is not False
        or development.get("listening_packet", {}).get("status") != "NATIVE_REVIEW_REQUIRED"
        or development.get("listening_packet", {}).get("item_count") != 12
        or development.get("activation_gates", {}).get("all_currently_satisfied") is not False
        or development.get("quality_certified") is not False
        or development.get("production_enabled") is not False
    ):
        problems.append("TTS runtime route or quality boundary is incomplete")

    _validate_requirements(root, problems)
    try:
        dockerfile = _regular_text(root / "services/a1_tts/Dockerfile")
        dockerignore = _regular_text(root / ".dockerignore")
        compose = _regular_text(root / "docker-compose.voice.yml")
        seed = _regular_text(root / "services/a1_tts/seed_voices.sh")
        notices = _regular_text(root / "packaging/voice_tts_linux/THIRD_PARTY_NOTICES.md")
    except ValueError as exc:
        problems.append(str(exc))
        return problems

    docker_controls = (
        r"FROM python:3\.12-slim@sha256:[0-9a-f]{64}",
        r"--require-hashes",
        r"COPY services/a1_voice_tts/a1_voice_tts",
        r"A1_TTS_MANIFEST_PATH=/app/voice-manifest\.example\.json",
        r"A1_TTS_MANIFEST_CHECKSUM_PATH=/app/voice-manifest\.example\.sha256",
        r"USER nobody",
    )
    if any(re.search(control, dockerfile) is None for control in docker_controls):
        problems.append("TTS container is missing an exact dependency or least-privilege control")
    for required_path in (
        "!services/a1_tts/requirements.lock",
        "!services/a1_tts/server.py",
        "!services/a1_voice_tts/a1_voice_tts/**",
        "!packaging/voice_tts_linux/selection.json",
        "!packaging/voice_tts_linux/selection.sha256",
        "!packaging/voice_tts_linux/voice-manifest.example.json",
        "!packaging/voice_tts_linux/voice-manifest.example.sha256",
        "!packaging/voice_tts_linux/runtime-lock.json",
        "!packaging/voice_tts_linux/runtime-lock.sha256",
    ):
        if required_path not in dockerignore:
            problems.append(f"TTS Docker build context excludes a required path: {required_path}")
    forbidden = ("pip install piper-tts", "find /voices", "VOICE_NAME", "en_US", "fallback_voice")
    combined = "\n".join((dockerfile, compose, seed))
    if any(token in combined for token in forbidden):
        problems.append("TTS packaging contains a discovery or cross-language fallback shortcut")
    for control in ("read_only: true", ":/voices:ro", "cap_drop:", "- ALL", "no-new-privileges:true", '"127.0.0.1:'):
        if control not in compose:
            problems.append(f"TTS compose hardening control is missing: {control}")
    route = manifest.routes["hy"]
    for digest in (route.settings["model_sha256"], route.settings["config_sha256"]):
        if digest not in seed:
            problems.append("TTS offline installer does not bind the approved artifacts")
    for evidence in ("piper-tts", "GPL-3.0-or-later", route.settings["model_sha256"]):
        if evidence not in notices:
            problems.append("TTS third-party notice is incomplete")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    problems = validate(args.root.resolve())
    if problems:
        for problem in problems:
            print(f"FAIL: {problem}", file=sys.stderr)
        return 1
    print("PASS: Armenian TTS runtime is exact, fail-closed, hash-only, and production-disabled")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
