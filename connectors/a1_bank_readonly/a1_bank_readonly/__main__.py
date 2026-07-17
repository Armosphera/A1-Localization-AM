"""Value-free command-line validation for private bank onboarding receipts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .errors import BankOnboardingError
from .onboarding import load_onboarding_receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    validate = subparsers.add_parser("validate-onboarding")
    validate.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        receipt = load_onboarding_receipt(args.receipt)
    except BankOnboardingError as exc:
        print(json.dumps({"status": "FAIL_CLOSED", "reason": str(exc)}, sort_keys=True))
        return 1
    print(json.dumps(receipt.value_free_summary(), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
