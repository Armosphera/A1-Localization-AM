#!/usr/bin/env python3
"""Issue semantically constrained owner receipts for Armsoft production gates."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import os
import stat
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = ROOT / "connectors/a1_armsoft_mirror"
sys.path.insert(0, str(PACKAGE_ROOT))

from a1_armsoft_mirror import MirrorContract, SqlSourceProfile  # noqa: E402
from a1_armsoft_mirror.canonical import canonical_json  # noqa: E402
from a1_armsoft_mirror.errors import ContractError  # noqa: E402
from a1_armsoft_mirror.gate_evidence import (  # noqa: E402
    PROFILE_GATE_CONTRACTS,
    validate_native_linux_receipt,
    validate_profile_gate_receipt,
)
from a1_armsoft_mirror.linux_certification import connector_tree_sha256  # noqa: E402
from a1_armsoft_mirror.principal import load_principal_receipt, profile_binding_sha256  # noqa: E402
from a1_armsoft_mirror.release_tuple import load_release_tuple_bytes  # noqa: E402


def _timestamp(value: str) -> dt.datetime:
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("timestamp must be ISO-8601 with a timezone") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise argparse.ArgumentTypeError("timestamp must include a timezone")
    return parsed


def _canonical_timestamp(value: dt.datetime) -> str:
    return value.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _read_owner(path: Path, *, label: str, maximum: int = 4 * 1024 * 1024) -> bytes:
    candidate = path.expanduser().absolute()
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags)
    except OSError as exc:
        raise ContractError(f"{label} cannot be opened") from exc
    try:
        info = os.fstat(descriptor)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o600
            or not 0 < info.st_size <= maximum
        ):
            raise ContractError(f"{label} must be an owner-only mode 0600 regular file")
        chunks: list[bytes] = []
        remaining = maximum + 1
        while remaining:
            chunk = os.read(descriptor, min(64 * 1024, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        payload = b"".join(chunks)
        after = os.fstat(descriptor)
        if len(payload) > maximum or (
            info.st_dev,
            info.st_ino,
            info.st_size,
            info.st_mtime_ns,
        ) != (
            after.st_dev,
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
        ):
            raise ContractError(f"{label} changed while it was read")
        return payload
    finally:
        os.close(descriptor)


def _write_owner(path: Path, receipt: dict) -> Path:
    candidate = path.expanduser().absolute()
    parent = os.lstat(candidate.parent)
    if (
        candidate.exists()
        or candidate.is_symlink()
        or not stat.S_ISDIR(parent.st_mode)
        or stat.S_ISLNK(parent.st_mode)
        or parent.st_uid != os.getuid()
        or stat.S_IMODE(parent.st_mode) & 0o077
    ):
        raise ContractError("Armsoft gate receipt requires a new file in an owner-only directory")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    payload = (canonical_json(receipt) + "\n").encode("utf-8")
    descriptor = os.open(candidate, flags, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    os.chmod(candidate, 0o600)
    return candidate


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(description=__doc__)
    commands = value.add_subparsers(dest="command", required=True)
    profile = commands.add_parser("issue-profile-gate")
    profile.add_argument("--gate", choices=tuple(PROFILE_GATE_CONTRACTS), required=True)
    profile.add_argument("--profile", required=True, type=Path)
    profile.add_argument("--decision-evidence", required=True, type=Path)
    profile.add_argument("--authority-basis", required=True)
    profile.add_argument("--approved-at", required=True, type=_timestamp)
    profile.add_argument("--expires-at", required=True, type=_timestamp)
    profile.add_argument("--output", required=True, type=Path)
    profile.add_argument("--approve-production-gate", action="store_true")
    native = commands.add_parser("issue-native-linux")
    native.add_argument("--profile", required=True, type=Path)
    native.add_argument("--principal-receipt", required=True, type=Path)
    native.add_argument("--release-tuple", required=True, type=Path)
    native.add_argument("--release-public-key", required=True, type=Path)
    native.add_argument("--distribution-root", type=Path, default=ROOT)
    native.add_argument("--evidence-bundle", required=True, type=Path)
    native.add_argument("--platform", choices=("linux/amd64", "linux/arm64"), required=True)
    native.add_argument("--certified-at", required=True, type=_timestamp)
    native.add_argument("--expires-at", required=True, type=_timestamp)
    native.add_argument("--output", required=True, type=Path)
    native.add_argument("--approve-production-customer-certification", action="store_true")
    for flag in (
        "source-read-only",
        "full-reconciliation",
        "incremental-correction",
        "retry",
        "restart",
        "backup-restore",
        "endurance",
    ):
        native.add_argument(f"--attest-{flag}", action="store_true")
    return value


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        profile = SqlSourceProfile.load(arguments.profile)
        if arguments.command == "issue-profile-gate":
            if arguments.approve_production_gate is not True:
                raise ContractError("--approve-production-gate is required")
            contract = PROFILE_GATE_CONTRACTS[arguments.gate]
            receipt = {
                "schema_version": 1,
                "gate": arguments.gate,
                "status": contract["status"],
                "production_approved": True,
                "approved_at": _canonical_timestamp(arguments.approved_at),
                "expires_at": _canonical_timestamp(arguments.expires_at),
                "profile_binding_sha256": profile_binding_sha256(profile),
                "source_database_identity_sha256": profile.source_database_identity_sha256,
                "source_schema_sha256": profile.source_schema_sha256,
                "decision_evidence_sha256": hashlib.sha256(
                    _read_owner(arguments.decision_evidence, label="Armsoft gate decision evidence")
                ).hexdigest(),
                "authority_basis": arguments.authority_basis.strip(),
                "permitted_operations": contract["permitted_operations"],
                "prohibited_operations": contract["prohibited_operations"],
            }
            validate_profile_gate_receipt(
                receipt,
                gate=arguments.gate,
                profile=profile,
                now=arguments.approved_at,
            )
        else:
            attestations = (
                arguments.attest_source_read_only,
                arguments.attest_full_reconciliation,
                arguments.attest_incremental_correction,
                arguments.attest_retry,
                arguments.attest_restart,
                arguments.attest_backup_restore,
                arguments.attest_endurance,
            )
            if arguments.approve_production_customer_certification is not True or not all(attestations):
                raise ContractError("all native-Linux production attestations are required")
            principal_payload = _read_owner(arguments.principal_receipt, label="Armsoft principal receipt")
            release_payload = _read_owner(arguments.release_tuple, label="Armsoft release tuple")
            distribution_root = arguments.distribution_root.expanduser().absolute()
            load_principal_receipt(
                arguments.principal_receipt,
                profile=profile,
                contract=MirrorContract.load(),
            )
            release_receipt = load_release_tuple_bytes(
                release_payload,
                public_key_payload=_read_owner(
                    arguments.release_public_key,
                    label="Armsoft connector release public key",
                    maximum=16 * 1024,
                ),
                profile=profile,
                distribution_root=distribution_root,
                contract=MirrorContract.load(),
                now=arguments.certified_at,
            )
            release_body = release_receipt["body"]
            active_connector_root = distribution_root / "connectors/a1_armsoft_mirror"
            receipt = {
                "schema_version": 1,
                "gate": "ARMSOFT_CUSTOMER_NATIVE_LINUX",
                "status": "PASS_CUSTOMER_NATIVE_LINUX",
                "certified_at": _canonical_timestamp(arguments.certified_at),
                "expires_at": _canonical_timestamp(arguments.expires_at),
                "profile_binding_sha256": profile_binding_sha256(profile),
                "source_database_identity_sha256": profile.source_database_identity_sha256,
                "source_schema_sha256": profile.source_schema_sha256,
                "mirror_contract_sha256": MirrorContract.load().digest,
                "connector_tree_sha256": connector_tree_sha256(active_connector_root),
                "connector_release_tuple_sha256": hashlib.sha256(release_payload).hexdigest(),
                "principal_receipt_sha256": hashlib.sha256(principal_payload).hexdigest(),
                "platform": arguments.platform,
                "driver_name": release_body["odbc_driver_name"],
                "driver_version": release_body["odbc_driver_version"],
                "source_read_only_verified": True,
                "full_reconciliation_passed": True,
                "incremental_correction_passed": True,
                "retry_passed": True,
                "restart_passed": True,
                "backup_restore_passed": True,
                "endurance_passed": True,
                "network_publicly_exposed": False,
                "private_data_emitted": False,
                "production_customer_certified": True,
                "evidence_bundle_sha256": hashlib.sha256(
                    _read_owner(arguments.evidence_bundle, label="Armsoft native-Linux evidence bundle")
                ).hexdigest(),
            }
            validate_native_linux_receipt(
                receipt,
                profile=profile,
                contract=MirrorContract.load(),
                connector_tree_sha256=connector_tree_sha256(active_connector_root),
                release_tuple_sha256=hashlib.sha256(release_payload).hexdigest(),
                release_body=release_body,
                principal_receipt_sha256=hashlib.sha256(principal_payload).hexdigest(),
                now=arguments.certified_at,
            )
        output = _write_owner(arguments.output, receipt)
        print(f"[armsoft-gate] PASS receipt_sha256={hashlib.sha256(output.read_bytes()).hexdigest()}")
        return 0
    except (ContractError, OSError) as exc:
        print(f"[armsoft-gate] FAIL {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
