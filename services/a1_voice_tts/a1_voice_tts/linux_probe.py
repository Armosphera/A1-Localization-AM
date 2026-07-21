"""Emit a value-free model-load and synthesis receipt inside the Linux image."""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
from pathlib import Path

from .runtime import TTSRuntime

HEX64_RE = re.compile(r"[0-9a-f]{64}\Z")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--lock-sha256", required=True)
    parser.add_argument("--selection", type=Path, default=Path("/app/selection.json"))
    parser.add_argument("--selection-checksum", type=Path, default=Path("/app/selection.sha256"))
    parser.add_argument("--manifest", type=Path, default=Path("/app/voice-manifest.example.json"))
    parser.add_argument(
        "--manifest-checksum",
        type=Path,
        default=Path("/app/voice-manifest.example.sha256"),
    )
    args = parser.parse_args()
    if HEX64_RE.fullmatch(args.lock_sha256) is None:
        raise ValueError("lock digest invalid")
    runtime = TTSRuntime.load(
        selection_path=args.selection,
        selection_checksum_path=args.selection_checksum,
        manifest_path=args.manifest,
        manifest_checksum_path=args.manifest_checksum,
    )
    result = runtime.synthesize(
        "Հաշիվ 714-ի մնացորդը 192 000 դրամ է։",
        language="hy",
        classification="synthetic",
    )
    receipt = {
        "architecture": platform.machine(),
        "audio_bytes": result.receipt.audio_bytes,
        "candidate_id": result.receipt.candidate_id,
        "customer_data_used": False,
        "gid": os.getgid(),
        "latency_ms": result.receipt.latency_ms,
        "lock_sha256": args.lock_sha256,
        "manifest_sha256": result.receipt.manifest_sha256,
        "network_operation_attempted": False,
        "output_sha256": result.receipt.output_sha256,
        "platform": "linux",
        "production_enabled": False,
        "provider": result.receipt.provider,
        "quality_certified": False,
        "schema_version": 1,
        "selection_sha256": result.receipt.selection_sha256,
        "status": "PASS_TTS_LINUX_RUNTIME_CANDIDATE",
        "synthetic_input": True,
        "uid": os.getuid(),
    }
    print(json.dumps(receipt, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
