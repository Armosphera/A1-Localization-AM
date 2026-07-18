"""Transcript-only CLI entrypoint used by OpenClaw."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .errors import VoiceSTTError
from .runner import VoiceRunner


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(prog="a1-voice-transcribe")
    value.add_argument("--lock", type=Path, required=True)
    value.add_argument("--lock-checksum", type=Path, required=True)
    value.add_argument("--approval", type=Path, required=True)
    value.add_argument(
        "--required-scope",
        choices=("customer-production", "local-evaluation"),
        default="customer-production",
    )
    value.add_argument("--language-hint", choices=("auto", "hy", "ru", "ar", "en"), default="auto")
    value.add_argument("media", type=Path)
    return value


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        result = VoiceRunner(
            lock_path=args.lock,
            checksum_path=args.lock_checksum,
            approval_path=args.approval,
            required_scope=args.required_scope,
        ).transcribe(args.media, language_hint=args.language_hint)
    except VoiceSTTError as exc:
        print(f"a1_voice_stt:{exc.code}", file=sys.stderr)
        return 2
    try:
        sys.stdout.buffer.write(result.text.encode("utf-8") + b"\n")
        sys.stdout.buffer.flush()
    except (OSError, UnicodeError):
        print("a1_voice_stt:transcript_output_failed", file=sys.stderr)
        return 2
    return 0
