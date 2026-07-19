"""Print the value-free WAV.am adapter preflight."""

from __future__ import annotations

import json

from .contract import WavAmError, WavAmSettings, preflight


def main() -> int:
    try:
        result = preflight(WavAmSettings.from_env())
    except WavAmError as exc:
        result = {
            "status": "blocked",
            "summary": "WAV.am configuration is invalid.",
            "next_actions": [str(exc)],
            "artifacts": {"provider": "wav.am"},
        }
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] in {"disabled", "ready_for_synthetic_evaluation"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
