#!/usr/bin/env python3
"""Validate A1's checksummed Armenian-first TTS selection contract."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from a1_voice_tts import VoiceTTSError, load_selection

ROOT = Path(__file__).resolve().parents[1]


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser()
    value.add_argument("--selection", type=Path, default=ROOT / "packaging/voice_tts_linux/selection.json")
    value.add_argument("--checksum", type=Path, default=ROOT / "packaging/voice_tts_linux/selection.sha256")
    return value


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        selection, checksum = load_selection(args.selection, args.checksum)
    except VoiceTTSError as exc:
        print(f"a1_voice_tts:{exc.code}", file=sys.stderr)
        return 2
    print(
        "PASS_VOICE_TTS_SELECTION "
        f"sha256={checksum} production={str(selection['customer_production_enabled']).lower()} "
        f"armenian_release_blocking={str(selection['quality_policy']['armenian_release_blocking']).lower()}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
