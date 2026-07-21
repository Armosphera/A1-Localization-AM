#!/usr/bin/env python3
"""Issue and validate a signed, value-free Ameriabank customer activation receipt."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONNECTOR_ROOT = ROOT / "connectors/a1_bank_readonly"
sys.path.insert(0, str(CONNECTOR_ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from a1_bank_readonly import (  # noqa: E402
    ActivationEvidencePaths,
    BankActivationError,
    BankSyncRepository,
    ConnectorBinding,
    ReleaseBinding,
    generate_activation_keypair,
    issue_activation_receipt,
    load_activation_receipt,
    prepare_activation_body,
    write_activation_receipt,
)
from a1_bank_readonly.errors import BankContractError, BankSyncError  # noqa: E402
from a1_bank_readonly.linux_certification import (  # noqa: E402
    connector_tree_sha256,
    load_linux_certification_lock,
)
from a1_release_tuple import A1ReleaseTupleError, validate_tuple  # noqa: E402

PRIVATE_KEY = "activation-private.pem"
PUBLIC_KEY = "activation-public.pem"
RECEIPT = "provider-activation.json"


def _time(value: str) -> dt.datetime:
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("timestamp must be ISO-8601 with a timezone") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise argparse.ArgumentTypeError("timestamp must include a timezone")
    return parsed


def _release_binding() -> ReleaseBinding:
    payload = validate_tuple(root=ROOT)
    body = payload["body"]
    tuple_path = ROOT / "release/a1-suite-release-tuple.json"
    return ReleaseBinding(
        tuple_sha256=hashlib.sha256(tuple_path.read_bytes()).hexdigest(),
        version=body["version"],
        source_manifest_sha256=body["source_manifest_sha256"],
        source_revision=body["source_revision"],
    )


def _connector_binding() -> ConnectorBinding:
    lock_path = ROOT / "packaging/bank_linux_cert/lock.json"
    digest_path = ROOT / "packaging/bank_linux_cert/lock.sha256"
    lock, lock_sha256 = load_linux_certification_lock(
        lock_path,
        digest_path,
        connector_root=CONNECTOR_ROOT,
    )
    version = (CONNECTOR_ROOT / "VERSION").read_text(encoding="ascii").strip()
    return ConnectorBinding(
        version=version,
        tree_sha256=connector_tree_sha256(CONNECTOR_ROOT),
        linux_lock_sha256=lock_sha256,
    )


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(description=__doc__)
    commands = value.add_subparsers(dest="command", required=True)
    keygen = commands.add_parser("keygen", help="create owner-only Ed25519 activation keys")
    keygen.add_argument("--cert-dir", type=Path, required=True)
    issue = commands.add_parser("issue", help="issue a receipt after every external gate passes")
    issue.add_argument("--cert-dir", type=Path, required=True)
    issue.add_argument("--state", type=Path, required=True)
    issue.add_argument("--issued-at", type=_time, required=True)
    issue.add_argument("--expires-at", type=_time, required=True)
    issue.add_argument("--approve-production-activation", action="store_true")
    validate = commands.add_parser("validate", help="revalidate the signed receipt and live baseline")
    validate.add_argument("--cert-dir", type=Path, required=True)
    validate.add_argument("--state", type=Path, required=True)
    return value


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        evidence = ActivationEvidencePaths.from_directory(arguments.cert_dir)
        if arguments.command == "keygen":
            private, public = generate_activation_keypair(
                evidence.root / PRIVATE_KEY,
                evidence.root / PUBLIC_KEY,
            )
            result = {
                "credential_values_loaded": False,
                "private_key_created": private.name,
                "production_enabled": False,
                "public_key_sha256": hashlib.sha256(public.read_bytes()).hexdigest(),
                "status": "PASS_BANK_ACTIVATION_KEYGEN",
            }
        else:
            release = _release_binding()
            connector = _connector_binding()
            repository = BankSyncRepository(arguments.state, create=False)
            if arguments.command == "issue":
                if arguments.approve_production_activation is not True:
                    raise BankActivationError("--approve-production-activation is required")
                body = prepare_activation_body(
                    evidence=evidence,
                    repository=repository,
                    release=release,
                    connector=connector,
                    issued_at=arguments.issued_at,
                    expires_at=arguments.expires_at,
                )
                receipt = issue_activation_receipt(
                    body,
                    private_key_path=evidence.root / PRIVATE_KEY,
                )
                output = write_activation_receipt(evidence.root / RECEIPT, receipt)
                result = {
                    "credential_values_loaded": False,
                    "production_enabled": True,
                    "receipt_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
                    "release_tuple_sha256": release.tuple_sha256,
                    "source_write_capability": False,
                    "status": "PASS_BANK_PROVIDER_ACTIVATION_ISSUED",
                }
            else:
                result = load_activation_receipt(
                    evidence.root / RECEIPT,
                    public_key_path=evidence.root / PUBLIC_KEY,
                    evidence=evidence,
                    repository=repository,
                    release=release,
                    connector=connector,
                ).value_free_summary()
        print(json.dumps(result, ensure_ascii=True, sort_keys=True))
        return 0
    except (A1ReleaseTupleError, BankActivationError, BankContractError, BankSyncError, OSError) as exc:
        print(json.dumps({"reason": str(exc), "status": "FAIL_CLOSED"}, ensure_ascii=True, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
