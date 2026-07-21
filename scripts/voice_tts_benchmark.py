#!/usr/bin/env python3
"""Build or evaluate an exact Armenian TTS native-listening packet."""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

from a1_voice_tts import TTSRuntime, VoiceTTSError, build_listening_packet, evaluate_review

ROOT = Path(__file__).resolve().parents[1]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    build = subparsers.add_parser("build", help="synthesize the exact corpus into a private review directory")
    build.add_argument("--selection", type=Path, default=ROOT / "packaging/voice_tts_linux/selection.json")
    build.add_argument(
        "--selection-checksum",
        type=Path,
        default=ROOT / "packaging/voice_tts_linux/selection.sha256",
    )
    build.add_argument("--manifest", type=Path, required=True)
    build.add_argument("--manifest-checksum", type=Path, required=True)
    build.add_argument(
        "--benchmark",
        type=Path,
        default=ROOT / "data/governance/armenian_voice_tts_benchmark_v1.json",
    )
    build.add_argument("--output", type=Path, required=True)

    evaluate = subparsers.add_parser("evaluate", help="validate completed native-listening decisions")
    evaluate.add_argument("--packet", type=Path, required=True)
    evaluate.add_argument("--review", type=Path, required=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "build":
            runtime = TTSRuntime.load(
                selection_path=args.selection,
                selection_checksum_path=args.selection_checksum,
                manifest_path=args.manifest,
                manifest_checksum_path=args.manifest_checksum,
            )
            result = build_listening_packet(
                runtime=runtime,
                benchmark_path=args.benchmark,
                output_dir=args.output,
            )
        else:
            result = evaluate_review(packet_path=args.packet, review_path=args.review)
    except VoiceTTSError as exc:
        print(json.dumps({"error": exc.code, "status": "HOLD"}, sort_keys=True))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] not in {"HOLD_NATIVE_QUALITY", "HOLD"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
