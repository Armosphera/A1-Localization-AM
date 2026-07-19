#!/usr/bin/env python3
"""Regenerate the universal hash-locked voice receptionist media dependencies."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "packaging/voice_receptionist_linux/requirements.in"
OUTPUT = ROOT / "packaging/voice_receptionist_linux/requirements.lock"
UV_VERSION = "uv 0.11.29 (901092ee1 2026-07-15 aarch64-apple-darwin)"
EXCLUDE_NEWER = "2026-07-19T05:45:00Z"


def _uv_binary() -> str:
    candidate = os.environ.get("UV") or shutil.which("uv")
    if not candidate:
        raise RuntimeError("uv 0.11.29 is required to regenerate the media lock")
    observed = subprocess.run(
        [candidate, "--version"],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    ).stdout.strip()
    if observed != UV_VERSION:
        raise RuntimeError(f"unexpected uv identity: {observed}")
    return candidate


def compile_lock(destination: Path) -> None:
    uv = _uv_binary()
    command = [
        uv,
        "pip",
        "compile",
        str(INPUT),
        "--universal",
        "--python-version",
        "3.12.11",
        "--generate-hashes",
        "--no-annotate",
        "--custom-compile-command",
        "python3 scripts/lock_voice_receptionist_dependencies.py",
        "--exclude-newer",
        EXCLUDE_NEWER,
        "--output-file",
        str(destination),
    ]
    subprocess.run(command, cwd=ROOT, check=True, timeout=10 * 60)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    arguments = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="a1-voice-media-lock-") as temporary:
        candidate = Path(temporary) / "requirements.lock"
        compile_lock(candidate)
        if arguments.check:
            if not OUTPUT.is_file() or OUTPUT.read_bytes() != candidate.read_bytes():
                raise SystemExit("voice receptionist dependency lock differs")
            print("[a1-voice-media] PASS dependency lock is reproducible")
            return 0
        os.replace(candidate, OUTPUT)
    print(f"[a1-voice-media] wrote {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
