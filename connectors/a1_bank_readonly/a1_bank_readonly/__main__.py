"""Value-free command-line validation for private bank onboarding receipts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .contract import BankApiContract
from .errors import BankContractError, BankOnboardingError, BankSyncError
from .onboarding import load_onboarding_receipt, load_runtime_profile
from .projection import export_projection
from .repository import BankSyncRepository


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    validate = subparsers.add_parser("validate-onboarding")
    validate.add_argument("--receipt", type=Path, required=True)
    contract = subparsers.add_parser("validate-contract")
    contract.add_argument("--onboarding", type=Path, required=True)
    contract.add_argument("--contract", type=Path, required=True)
    status = subparsers.add_parser("sync-status")
    status.add_argument("--state", type=Path, required=True)
    status.add_argument("--profile-binding-sha256", required=True)
    projection = subparsers.add_parser("export-projection")
    projection.add_argument("--state", type=Path, required=True)
    projection.add_argument("--run-id", required=True)
    projection.add_argument("--signing-key", type=Path, required=True)
    projection.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "validate-onboarding":
            result = load_onboarding_receipt(args.receipt).value_free_summary()
        elif args.command == "validate-contract":
            profile = load_runtime_profile(args.onboarding)
            value = BankApiContract.load(args.contract, profile=profile)
            result = {
                "contract_sha256": value.digest,
                "credential_values_loaded": False,
                "environment": value.environment,
                "operation_count": len(value.operations),
                "production_enabled": False,
                "profile_binding_sha256": value.profile_binding_sha256,
                "provider": value.provider,
                "status": "PASS_BANK_API_CONTRACT",
            }
        elif args.command == "sync-status":
            result = BankSyncRepository(args.state, create=False).summary(
                profile_binding_sha256=args.profile_binding_sha256
            )
        else:
            receipt = export_projection(
                repository=BankSyncRepository(args.state, create=False),
                run_id=args.run_id,
                signing_key_path=args.signing_key,
                output_path=args.output,
            )
            result = {
                "account_count": receipt.account_count,
                "credential_values_loaded": False,
                "output": str(receipt.path),
                "production_enabled": False,
                "projection_sha256": receipt.projection_sha256,
                "public_key_sha256": receipt.public_key_sha256,
                "run_id": receipt.run_id,
                "source_write_capability": False,
                "status": "PASS_BANK_PROJECTION_EXPORT",
                "transaction_count": receipt.transaction_count,
            }
    except (BankContractError, BankOnboardingError, BankSyncError) as exc:
        print(json.dumps({"status": "FAIL_CLOSED", "reason": str(exc)}, sort_keys=True))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
