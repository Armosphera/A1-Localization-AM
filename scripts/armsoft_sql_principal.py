#!/usr/bin/env python3
"""Render, capture, and validate least-privilege Armsoft SQL principal evidence."""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = ROOT / "connectors/a1_armsoft_mirror"
sys.path.insert(0, str(PACKAGE_ROOT))

from a1_armsoft_mirror import (  # noqa: E402
    MirrorContract,
    OdbcSecret,
    ReadOnlySqlExtractor,
    SqlSourceProfile,
    certify_principal,
    load_principal_receipt,
    render_provisioning_sql,
    validate_provisioning_sql,
    write_principal_receipt,
    write_provisioning_sql,
)
from a1_armsoft_mirror.errors import ArmsoftMirrorError  # noqa: E402


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(description=__doc__)
    commands = value.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="verify the tracked provisioning contract without a database connection")
    render = commands.add_parser("render", help="write a new owner-only DBA provisioning script")
    render.add_argument("--principal", required=True)
    render.add_argument("--output", required=True, type=Path)
    certify = commands.add_parser("certify", help="capture a value-free proof using the production reader")
    certify.add_argument("--profile", required=True, type=Path)
    certify.add_argument("--secret", required=True, type=Path)
    certify.add_argument("--output", required=True, type=Path)
    validate = commands.add_parser("validate", help="validate an existing value-free proof offline")
    validate.add_argument("--profile", required=True, type=Path)
    validate.add_argument("--receipt", required=True, type=Path)
    return value


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        contract = MirrorContract.load()
        if arguments.command == "check":
            sql = render_provisioning_sql("a1_armsoft_reader", contract)
            validate_provisioning_sql(sql, "a1_armsoft_reader", contract)
            print(
                "[armsoft-principal] PASS contract-bound provisioning; "
                "live customer proof remains required"
            )
            return 0
        if arguments.command == "render":
            sql = render_provisioning_sql(arguments.principal, contract)
            validate_provisioning_sql(sql, arguments.principal, contract)
            output = write_provisioning_sql(
                arguments.output,
                sql,
                principal=arguments.principal,
                contract=contract,
            )
            print(f"[armsoft-principal] PASS rendered_sha256={_sha256(output)}")
            return 0
        profile = SqlSourceProfile.load(arguments.profile)
        if arguments.command == "validate":
            load_principal_receipt(arguments.receipt, profile=profile, contract=contract)
            print(f"[armsoft-principal] PASS receipt_sha256={_sha256(arguments.receipt)} production=false")
            return 0
        secret = OdbcSecret.load(arguments.secret, restore_lab=False)
        extractor = ReadOnlySqlExtractor(secret.connection_factory(), contract=contract)
        receipt = certify_principal(extractor=extractor, profile=profile)
        output = write_principal_receipt(arguments.output, receipt)
        print(f"[armsoft-principal] PASS receipt_sha256={_sha256(output)} production=false")
        return 0
    except (ArmsoftMirrorError, OSError) as exc:
        print(f"[armsoft-principal] FAIL {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
