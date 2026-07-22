"""Value-free command-line validation for private bank onboarding receipts."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from .contract import BankApiContract
from .errors import BankContractError, BankOnboardingError, BankSyncError
from .onboarding import load_onboarding_receipt, load_runtime_profile
from .projection import export_projection
from .repository import BankSyncRepository
from .runtime import run_certified_sandbox_sync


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
    sandbox = subparsers.add_parser("sync-sandbox")
    sandbox.add_argument("--onboarding", type=Path, required=True)
    sandbox.add_argument("--contract", type=Path, required=True)
    sandbox.add_argument("--state", type=Path, required=True)
    sandbox.add_argument("--inbox", type=Path, required=True)
    sandbox.add_argument("--signing-key", type=Path)
    sandbox.add_argument("--credential-file", type=Path)
    sandbox.add_argument("--audit-log", type=Path, required=True)
    sandbox.add_argument("--client-certificate", type=Path)
    sandbox.add_argument("--client-private-key", type=Path)
    sandbox.add_argument("--through-date", required=True)
    sandbox.add_argument("--initial-start-date", required=True)
    sandbox.add_argument("--approve-networked-sandbox-sync", action="store_true")
    sandbox.add_argument("--systemd-credentials", action="store_true")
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
        elif args.command == "export-projection":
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
        else:
            if args.approve_networked_sandbox_sync is not True:
                raise BankSyncError(
                    "explicit_sandbox_approval_required",
                    "--approve-networked-sandbox-sync is required",
                )
            if args.systemd_credentials:
                credentials_directory = os.environ.get("CREDENTIALS_DIRECTORY", "")
                root = Path(credentials_directory)
                if not root.is_absolute() or root.is_symlink() or not root.is_dir():
                    raise BankSyncError(
                        "systemd_credentials_unavailable",
                        "systemd credential directory is unavailable",
                    )
                credential_path = root / "bank-runtime"
                signing_key_path = root / "inbox-signing-key"
                certificate_path = root / "client-certificate"
                private_key_path = root / "client-private-key"
                certificate_present = os.path.lexists(certificate_path)
                private_key_present = os.path.lexists(private_key_path)
                client_certificate = certificate_path if certificate_present else None
                client_private_key = private_key_path if private_key_present else None
            else:
                if args.credential_file is None or args.signing_key is None:
                    raise BankSyncError(
                        "runtime_credentials_unavailable",
                        "bank runtime credential and signing-key paths are required",
                    )
                credential_path = args.credential_file
                signing_key_path = args.signing_key
                client_certificate = args.client_certificate
                client_private_key = args.client_private_key
            result = run_certified_sandbox_sync(
                onboarding_path=args.onboarding,
                contract_path=args.contract,
                state_path=args.state,
                inbox_path=args.inbox,
                signing_key_path=signing_key_path,
                credential_path=credential_path,
                audit_log_path=args.audit_log,
                client_certificate_path=client_certificate,
                client_private_key_path=client_private_key,
                through_date=args.through_date,
                initial_start_date=args.initial_start_date,
            ).value_free_summary()
    except (BankContractError, BankOnboardingError, BankSyncError) as exc:
        print(json.dumps({"status": "FAIL_CLOSED", "reason": str(exc)}, sort_keys=True))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
