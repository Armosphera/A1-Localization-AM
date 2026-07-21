#!/usr/bin/env python3
"""Create and validate signed production activation receipts for the Armsoft mirror."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = ROOT / "connectors/a1_armsoft_mirror"
sys.path.insert(0, str(PACKAGE_ROOT))

from a1_armsoft_mirror import (  # noqa: E402
    ActivationEvidencePaths,
    MirrorRepository,
    SqlSourceProfile,
    activation_receipt_sha256,
    generate_activation_keypair,
    issue_activation_receipt,
    load_activation_receipt,
    load_source_selection,
    prepare_activation_body,
    write_activation_receipt,
)
from a1_armsoft_mirror.canonical import digest  # noqa: E402
from a1_armsoft_mirror.errors import ArmsoftMirrorError  # noqa: E402

SAFE_ACTOR = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")


def _timestamp(value: str) -> dt.datetime:
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("timestamp must be ISO-8601 with a timezone") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise argparse.ArgumentTypeError("timestamp must include a timezone")
    return parsed


def _evidence(arguments: argparse.Namespace) -> ActivationEvidencePaths:
    return ActivationEvidencePaths(
        approved_source_rights=arguments.source_rights,
        production_h5=arguments.production_h5,
        read_only_principal=arguments.principal_receipt,
        native_linux_runtime=arguments.native_linux,
        signed_connector_tuple=arguments.signed_tuple,
        connector_release_public_key=arguments.release_public_key,
        armenian_russian_h2=arguments.h2,
        profile_admission_request=arguments.profile_admission_request,
        profile_admission_receipt=arguments.profile_admission_receipt,
        distribution_root=arguments.distribution_root,
    )


def _add_runtime_arguments(command: argparse.ArgumentParser) -> None:
    command.add_argument("--profile", required=True, type=Path)
    command.add_argument("--selection", required=True, type=Path)
    command.add_argument("--mirror", required=True, type=Path)
    command.add_argument("--principal-receipt", required=True, type=Path)
    command.add_argument("--source-rights", required=True, type=Path)
    command.add_argument("--production-h5", required=True, type=Path)
    command.add_argument("--native-linux", required=True, type=Path)
    command.add_argument("--signed-tuple", required=True, type=Path)
    command.add_argument("--release-public-key", required=True, type=Path)
    command.add_argument("--h2", required=True, type=Path)
    command.add_argument("--profile-admission-request", required=True, type=Path)
    command.add_argument("--profile-admission-receipt", required=True, type=Path)
    command.add_argument("--distribution-root", type=Path, default=ROOT)


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(description=__doc__)
    commands = value.add_subparsers(dest="command", required=True)
    keygen = commands.add_parser("keygen", help="generate a new owner-only Ed25519 activation keypair")
    keygen.add_argument("--private-key", required=True, type=Path)
    keygen.add_argument("--public-key", required=True, type=Path)
    issue = commands.add_parser("issue", help="validate all gates and issue a signed activation receipt")
    _add_runtime_arguments(issue)
    issue.add_argument("--private-key", required=True, type=Path)
    issue.add_argument("--output", required=True, type=Path)
    issue.add_argument("--actor", required=True)
    issue.add_argument("--issued-at", required=True, type=_timestamp)
    issue.add_argument("--expires-at", required=True, type=_timestamp)
    issue.add_argument(
        "--approve-scheduled-sync",
        action="store_true",
        help="explicitly attest owner approval for this exact evidence-bound tuple",
    )
    validate = commands.add_parser("validate", help="validate a signed receipt and the current mirror offline")
    _add_runtime_arguments(validate)
    validate.add_argument("--receipt", required=True, type=Path)
    validate.add_argument("--public-key", required=True, type=Path)
    return value


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        if arguments.command == "keygen":
            private_key, public_key = generate_activation_keypair(
                arguments.private_key, arguments.public_key
            )
            public_sha256 = hashlib.sha256(public_key.read_bytes()).hexdigest()
            print(f"[armsoft-activation] PASS keypair public_file_sha256={public_sha256}")
            print(f"[armsoft-activation] PRIVATE keep-offline={private_key}")
            return 0
        profile = SqlSourceProfile.load(arguments.profile)
        selection = load_source_selection(arguments.selection, adapter_profile_path=arguments.profile)
        repository = MirrorRepository(arguments.mirror, create=False)
        evidence = _evidence(arguments)
        if arguments.command == "validate":
            load_activation_receipt(
                arguments.receipt,
                public_key_path=arguments.public_key,
                profile=profile,
                selection=selection,
                repository=repository,
                evidence=evidence,
            )
            print(
                "[armsoft-activation] PASS "
                f"receipt_sha256={activation_receipt_sha256(arguments.receipt)}"
            )
            return 0
        if arguments.approve_scheduled_sync is not True:
            print("[armsoft-activation] FAIL --approve-scheduled-sync is required")
            return 2
        if not SAFE_ACTOR.fullmatch(arguments.actor):
            print("[armsoft-activation] FAIL --actor is outside the safe identity contract")
            return 2
        body = prepare_activation_body(
            profile=profile,
            selection=selection,
            repository=repository,
            evidence=evidence,
            issued_at=arguments.issued_at,
            expires_at=arguments.expires_at,
        )
        receipt = issue_activation_receipt(
            body,
            arguments.private_key,
            profile=profile,
            selection=selection,
        )
        output = write_activation_receipt(arguments.output, receipt)
        receipt_sha256 = activation_receipt_sha256(output)
        repository.audit(
            profile_id=profile.profile_id,
            actor=arguments.actor,
            action="a1.armsoft.activation_issue",
            outcome="allowed",
            request_sha256=digest(body),
            result_ids=(receipt_sha256,),
        )
        print(f"[armsoft-activation] PASS receipt_sha256={receipt_sha256}")
        return 0
    except (ArmsoftMirrorError, OSError) as exc:
        print(f"[armsoft-activation] FAIL {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
