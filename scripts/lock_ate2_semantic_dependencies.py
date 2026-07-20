#!/usr/bin/env python3
"""Regenerate the exact CPU-only ATE-2 Linux dependency locks."""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "packaging/copilot_semantic_linux/requirements.direct.txt"
UV_IDENTITY_RE = re.compile(
    r"uv 0\.11\.29 \(901092ee1 2026-07-15 (?:aarch64|x86_64)-(?:apple-darwin|unknown-linux-gnu)\)\Z"
)
PYTHON_VERSION = "3.12.11"
EXCLUDE_NEWER = "2026-07-20T05:00:00Z"
PACKAGE_RE = re.compile(r"^([A-Za-z0-9_.-]+)(?:==|\s+@\s+)")
TORCH_PREFIX = "torch==2.7.1+cpu"
FORBIDDEN_TOKENS = ("nvidia", "cuda", "triton", "rocm")
EXPECTED_DIRECT = {
    "huggingface-hub": "0.34.4",
    "safetensors": "0.6.2",
    "tokenizers": "0.21.4",
    "transformers": "4.55.3",
    "transliterate": "1.10.2",
}
PLATFORMS = {
    "linux/amd64": {
        "output": ROOT / "packaging/copilot_semantic_linux/requirements.linux-amd64.lock.txt",
        "uv_platform": "x86_64-unknown-linux-gnu",
        "torch_sha256": "8f8b3cfc53010a4b4a3c7ecb88c212e9decc4f5eeb6af75c3c803937d2d60947",
        "torch_url": (
            "https://download-r2.pytorch.org/whl/cpu/"
            "torch-2.7.1%2Bcpu-cp312-cp312-manylinux_2_28_x86_64.whl"
        ),
    },
    "linux/arm64": {
        "output": ROOT / "packaging/copilot_semantic_linux/requirements.linux-arm64.lock.txt",
        "uv_platform": "aarch64-unknown-linux-gnu",
        "torch_sha256": "3bf2db5adf77b433844f080887ade049c4705ddf9fe1a32023ff84ff735aa5ad",
        "torch_url": (
            "https://download-r2.pytorch.org/whl/cpu/"
            "torch-2.7.1%2Bcpu-cp312-cp312-manylinux_2_28_aarch64.whl"
        ),
    },
}


def _run(command: list[str], *, timeout: int = 10 * 60) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if result.returncode:
        detail = "\n".join((result.stderr or result.stdout).splitlines()[-30:])
        raise RuntimeError(f"ATE-2 dependency command failed: {detail}")
    return result


def _uv_binary() -> str:
    candidate = os.environ.get("UV") or shutil.which("uv")
    if not candidate:
        raise RuntimeError("uv 0.11.29 is required to regenerate the ATE-2 locks")
    observed = _run([candidate, "--version"], timeout=30).stdout.strip()
    if UV_IDENTITY_RE.fullmatch(observed) is None:
        raise RuntimeError(f"unexpected uv identity: {observed}")
    return candidate


def _bind_architecture_wheel(payload: str, *, torch_url: str, torch_sha256: str) -> str:
    lines = payload.splitlines()
    output: list[str] = []
    matches = 0
    index = 0
    while index < len(lines):
        line = lines[index]
        if line.startswith("torch=="):
            matches += 1
            if line != f"{TORCH_PREFIX} \\":
                raise RuntimeError("compiled ATE-2 PyTorch identity differs")
            hashes: list[str] = []
            index += 1
            while index < len(lines) and lines[index].startswith("    --hash=sha256:"):
                hashes.append(lines[index].removeprefix("    --hash=sha256:").rstrip(" \\"))
                index += 1
            if torch_sha256 not in hashes:
                raise RuntimeError("compiled ATE-2 lock does not contain the approved CPU wheel")
            output.append(f"torch @ {torch_url}#sha256={torch_sha256}")
            continue
        output.append(line)
        index += 1
    if matches != 1:
        raise RuntimeError("compiled ATE-2 lock has an ambiguous PyTorch requirement")
    return "\n".join(output) + "\n"


def _validate_payload(payload: str, *, torch_url: str, torch_sha256: str) -> None:
    lowered = payload.casefold()
    if any(token in lowered for token in FORBIDDEN_TOKENS):
        raise RuntimeError("ATE-2 dependency lock contains a GPU runtime")
    if "--index-url https://pypi.org/simple" not in payload or "--only-binary :all:" not in payload:
        raise RuntimeError("ATE-2 dependency lock lacks its binary-only public index policy")
    expected_torch = f"torch @ {torch_url}#sha256={torch_sha256}"
    if payload.count(expected_torch) != 1 or "torch==" in payload:
        raise RuntimeError("ATE-2 dependency lock is not bound to one architecture CPU wheel")
    packages = [match.group(1).lower().replace("_", "-") for line in payload.splitlines() if (match := PACKAGE_RE.match(line))]
    if len(packages) != len(set(packages)) or len(packages) != 27:
        raise RuntimeError("ATE-2 dependency lock package set is ambiguous")
    for package, version in EXPECTED_DIRECT.items():
        if f"{package}=={version} " not in payload:
            raise RuntimeError(f"ATE-2 direct dependency differs: {package}")


def _compile_one(uv: str, platform: dict[str, object], destination: Path) -> None:
    candidate = destination.with_suffix(".compiled")
    _run(
        [
            uv,
            "pip",
            "compile",
            str(INPUT),
            "--python-version",
            PYTHON_VERSION,
            "--python-platform",
            str(platform["uv_platform"]),
            "--torch-backend",
            "cpu",
            "--generate-hashes",
            "--only-binary",
            ":all:",
            "--emit-index-url",
            "--emit-build-options",
            "--no-annotate",
            "--exclude-newer",
            EXCLUDE_NEWER,
            "--custom-compile-command",
            "python3 scripts/lock_ate2_semantic_dependencies.py",
            "--output-file",
            str(candidate),
        ]
    )
    payload = _bind_architecture_wheel(
        candidate.read_text(encoding="utf-8"),
        torch_url=str(platform["torch_url"]),
        torch_sha256=str(platform["torch_sha256"]),
    )
    candidate.unlink()
    _validate_payload(
        payload,
        torch_url=str(platform["torch_url"]),
        torch_sha256=str(platform["torch_sha256"]),
    )
    destination.write_text(payload, encoding="utf-8")
    _run(
        [
            uv,
            "pip",
            "install",
            "--dry-run",
            "--target",
            str(destination.parent / "dry-run-target"),
            "--python-version",
            PYTHON_VERSION,
            "--python-platform",
            str(platform["uv_platform"]),
            "--require-hashes",
            "--only-binary",
            ":all:",
            "--requirement",
            str(destination),
        ]
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    arguments = parser.parse_args()
    uv = _uv_binary()
    with tempfile.TemporaryDirectory(prefix="a1-ate2-lock-") as temporary:
        temporary_root = Path(temporary)
        candidates: dict[str, Path] = {}
        for name, platform in PLATFORMS.items():
            candidate = temporary_root / Path(platform["output"]).name
            _compile_one(uv, platform, candidate)
            candidates[name] = candidate
        if candidates["linux/amd64"].read_bytes() == candidates["linux/arm64"].read_bytes():
            raise RuntimeError("ATE-2 architecture locks are unexpectedly identical")
        if arguments.check:
            for name, platform in PLATFORMS.items():
                output = Path(platform["output"])
                if not output.is_file() or output.read_bytes() != candidates[name].read_bytes():
                    raise SystemExit(f"ATE-2 dependency lock differs: {name}")
            print("[a1-ate2] PASS dependency locks are reproducible and CPU-only")
            return 0
        for name, platform in PLATFORMS.items():
            output = Path(platform["output"])
            output.parent.mkdir(parents=True, exist_ok=True)
            os.replace(candidates[name], output)
            print(f"[a1-ate2] wrote {output.relative_to(ROOT)} for {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
