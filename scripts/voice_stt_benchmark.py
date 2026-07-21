#!/usr/bin/env python3
"""Validate and run the A1 Armenian STT benchmark contract."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVICE = ROOT / "services/a1_voice_stt"
if str(SERVICE) not in sys.path:
    sys.path.insert(0, str(SERVICE))

from a1_voice_stt.benchmark import (  # noqa: E402
    compare_receipts,
    load_benchmark_contract,
    load_receipt,
    run_public_benchmark,
)
from a1_voice_stt.contract import load_lock, write_private_json  # noqa: E402
from a1_voice_stt.errors import VoiceSTTError  # noqa: E402

DEFAULT_CONTRACT = ROOT / "data/governance/armenian_voice_stt_benchmark_v1.json"
DEFAULT_CHECKSUM = ROOT / "data/governance/armenian_voice_stt_benchmark_v1.sha256"
DEFAULT_LOCK = ROOT / "packaging/voice_stt_linux/lock.json"
DEFAULT_LOCK_CHECKSUM = ROOT / "packaging/voice_stt_linux/lock.sha256"


def _absolute(path: Path, *, code: str) -> Path:
    if not path.is_absolute():
        raise VoiceSTTError(code)
    return path


def command_validate(args: argparse.Namespace) -> int:
    contract, checksum = load_benchmark_contract(args.contract, args.checksum)
    print(
        json.dumps(
            {
                "business_gate": contract["business_corpus_gate"]["status"],
                "contract_sha256": checksum,
                "public_corpus": contract["public_corpus"]["corpus_id"],
                "status": "PASS_ARMENIAN_STT_BENCHMARK_CONTRACT",
            },
            sort_keys=True,
        )
    )
    return 0


def command_run(args: argparse.Namespace) -> int:
    contract, contract_sha256 = load_benchmark_contract(args.contract, args.checksum)
    lock, lock_sha256 = load_lock(args.lock, args.lock_checksum)
    receipt = run_public_benchmark(
        contract=contract,
        contract_sha256=contract_sha256,
        lock=lock,
        lock_sha256=lock_sha256,
        profile_id=args.profile_id,
        binary=_absolute(args.binary, code="benchmark_binary_not_absolute"),
        model=_absolute(args.model, code="benchmark_model_not_absolute"),
        tsv_path=_absolute(args.tsv, code="benchmark_tsv_not_absolute"),
        audio_archive=_absolute(args.audio_archive, code="benchmark_audio_archive_not_absolute"),
        audio_root=_absolute(args.audio_root, code="benchmark_audio_root_not_absolute"),
        sample_limit=args.sample_limit,
        threads=args.threads,
        timeout_seconds=args.timeout_seconds,
        details_output=_absolute(args.details_output, code="benchmark_output_not_absolute"),
        receipt_output=_absolute(args.output, code="benchmark_output_not_absolute"),
    )
    print(json.dumps({"output": str(args.output), "status": receipt["status"]}, sort_keys=True))
    return 0 if receipt["status"].startswith("PASS_") else 1


def command_compare(args: argparse.Namespace) -> int:
    output = _absolute(args.output, code="benchmark_output_not_absolute")
    comparison = compare_receipts(load_receipt(args.primary), load_receipt(args.fallback))
    write_private_json(output, comparison)
    print(json.dumps({"output": str(output), "status": comparison["status"]}, sort_keys=True))
    return 0 if comparison["status"].startswith("PASS_") else 1


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser()
    value.set_defaults(function=None)
    subparsers = value.add_subparsers(dest="command")
    validate = subparsers.add_parser("validate")
    validate.add_argument("--contract", type=Path, default=DEFAULT_CONTRACT)
    validate.add_argument("--checksum", type=Path, default=DEFAULT_CHECKSUM)
    validate.set_defaults(function=command_validate)

    run = subparsers.add_parser("run")
    run.add_argument("--contract", type=Path, default=DEFAULT_CONTRACT)
    run.add_argument("--checksum", type=Path, default=DEFAULT_CHECKSUM)
    run.add_argument("--lock", type=Path, default=DEFAULT_LOCK)
    run.add_argument("--lock-checksum", type=Path, default=DEFAULT_LOCK_CHECKSUM)
    run.add_argument("--profile-id", choices=(
        "armenian-whisper-large-v3-turbo-44df5fa4-f16",
        "whisper-large-v3-5359861c-f16",
    ), required=True)
    run.add_argument("--binary", type=Path, required=True)
    run.add_argument("--model", type=Path, required=True)
    run.add_argument("--tsv", type=Path, required=True)
    run.add_argument("--audio-archive", type=Path, required=True)
    run.add_argument("--audio-root", type=Path, required=True)
    run.add_argument("--sample-limit", type=int, default=0)
    run.add_argument("--threads", type=int, default=8)
    run.add_argument("--timeout-seconds", type=int, default=300)
    run.add_argument("--details-output", type=Path, required=True)
    run.add_argument("--output", type=Path, required=True)
    run.set_defaults(function=command_run)

    compare = subparsers.add_parser("compare")
    compare.add_argument("--primary", type=Path, required=True)
    compare.add_argument("--fallback", type=Path, required=True)
    compare.add_argument("--output", type=Path, required=True)
    compare.set_defaults(function=command_compare)
    return value


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.function is None:
        return 2
    try:
        return args.function(args)
    except VoiceSTTError as exc:
        print(f"a1_voice_stt_benchmark:{exc.code}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
