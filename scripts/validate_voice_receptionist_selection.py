#!/usr/bin/env python3
"""Validate the fail-closed multilingual receptionist release selection."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from a1_voice_receptionist.contract import load_selection


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    root = args.root.resolve()
    selection = load_selection(
        root / "packaging/voice_receptionist_linux/selection.json",
        root / "packaging/voice_receptionist_linux/selection.sha256",
    )
    print(
        json.dumps(
            {
                "check": "PASS_VOICE_RECEPTIONIST_SELECTION",
                "production_enabled": selection.production_enabled,
                "providers": len(selection.payload["providers"]),
                "sha256": selection.sha256,
                "transports": len(selection.payload["transports"]),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
