#!/usr/bin/env python3
"""Issue or validate a customer-bound signed Armsoft connector release tuple."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import os
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = ROOT / "connectors/a1_armsoft_mirror"
sys.path.insert(0, str(PACKAGE_ROOT))

from a1_armsoft_mirror import MirrorContract, SqlSourceProfile  # noqa: E402
from a1_armsoft_mirror.canonical import canonical_json  # noqa: E402
from a1_armsoft_mirror.errors import ContractError  # noqa: E402
from a1_armsoft_mirror.release_tuple import (  # noqa: E402
    build_release_body,
    generate_release_keypair,
    issue_release_tuple,
    load_release_tuple_bytes,
    tuple_sha256,
)


def _timestamp(value: str) -> dt.datetime:
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("timestamp must be ISO-8601 with a timezone") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise argparse.ArgumentTypeError("timestamp must include a timezone")
    return parsed


def _read_owner(path: Path, *, label: str, maximum: int = 1024 * 1024) -> bytes:
    candidate = path.expanduser().absolute()
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags)
    except OSError as exc:
        raise ContractError(f"{label} cannot be opened") from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != os.getuid()
            or stat.S_IMODE(before.st_mode) != 0o600
            or not 0 < before.st_size <= maximum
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
        if len(payload) > maximum or (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_dev,
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
        ):
            raise ContractError(f"{label} changed while it was read")
        return payload
    finally:
        os.close(descriptor)


def _write_new_owner(path: Path, payload: bytes, *, label: str) -> Path:
    candidate = path.expanduser().absolute()
    try:
        parent = os.lstat(candidate.parent)
    except OSError as exc:
        raise ContractError(f"{label} parent cannot be inspected") from exc
    if (
        candidate.exists()
        or candidate.is_symlink()
        or not stat.S_ISDIR(parent.st_mode)
        or stat.S_ISLNK(parent.st_mode)
        or parent.st_uid != os.getuid()
        or stat.S_IMODE(parent.st_mode) & 0o077
    ):
        raise ContractError(f"{label} requires a new file in an owner-only directory")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(candidate, 0o600)
    except OSError as exc:
        raise ContractError(f"{label} cannot be written") from exc
    return candidate


def _revision(root: Path) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
            timeout=10,
            env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LC_ALL": "C"},
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ContractError("Armsoft release source revision cannot be resolved") from exc
    return result.stdout.strip()


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(description=__doc__)
    commands = value.add_subparsers(dest="command", required=True)
    keygen = commands.add_parser("keygen")
    keygen.add_argument("--private-key", required=True, type=Path)
    keygen.add_argument("--public-key", required=True, type=Path)
    issue = commands.add_parser("issue")
    issue.add_argument("--profile", required=True, type=Path)
    issue.add_argument("--private-key", required=True, type=Path)
    issue.add_argument("--output", required=True, type=Path)
    issue.add_argument("--distribution-root", type=Path, default=ROOT)
    issue.add_argument("--source-revision")
    issue.add_argument("--odbc-driver-name", required=True)
    issue.add_argument("--odbc-driver-version", required=True)
    issue.add_argument("--odbc-driver-package-sha256", required=True)
    issue.add_argument("--odbc-driver-license-evidence", required=True, type=Path)
    issue.add_argument("--issued-at", required=True, type=_timestamp)
    issue.add_argument("--expires-at", required=True, type=_timestamp)
    issue.add_argument("--approve-production-release", action="store_true")
    validate = commands.add_parser("validate")
    validate.add_argument("--profile", required=True, type=Path)
    validate.add_argument("--tuple", required=True, type=Path)
    validate.add_argument("--public-key", required=True, type=Path)
    validate.add_argument("--distribution-root", type=Path, default=ROOT)
    return value


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        if arguments.command == "keygen":
            private_payload, public_payload = generate_release_keypair()
            private_path = _write_new_owner(arguments.private_key, private_payload, label="Armsoft release private key")
            try:
                public_path = _write_new_owner(arguments.public_key, public_payload, label="Armsoft release public key")
            except Exception:
                private_path.unlink(missing_ok=True)
                raise
            print(f"[armsoft-release] PASS public_file_sha256={hashlib.sha256(public_path.read_bytes()).hexdigest()}")
            return 0
        profile = SqlSourceProfile.load(arguments.profile)
        root = arguments.distribution_root.expanduser().absolute()
        if arguments.command == "validate":
            receipt = load_release_tuple_bytes(
                _read_owner(arguments.tuple, label="Armsoft signed release tuple"),
                public_key_payload=_read_owner(arguments.public_key, label="Armsoft release public key", maximum=16 * 1024),
                profile=profile,
                distribution_root=root,
            )
            print(f"[armsoft-release] PASS tuple_sha256={tuple_sha256(receipt)}")
            return 0
        if arguments.approve_production_release is not True:
            raise ContractError("--approve-production-release is required")
        body = build_release_body(
            profile=profile,
            distribution_root=root,
            source_revision=arguments.source_revision or _revision(root),
            odbc_driver_name=arguments.odbc_driver_name,
            odbc_driver_version=arguments.odbc_driver_version,
            odbc_driver_package_sha256=arguments.odbc_driver_package_sha256,
            odbc_driver_license_evidence_sha256=hashlib.sha256(
                _read_owner(
                    arguments.odbc_driver_license_evidence,
                    label="Armsoft ODBC driver license evidence",
                )
            ).hexdigest(),
            issued_at=arguments.issued_at,
            expires_at=arguments.expires_at,
            contract=MirrorContract.load(),
        )
        receipt = issue_release_tuple(
            body,
            _read_owner(arguments.private_key, label="Armsoft release private key", maximum=16 * 1024),
            profile=profile,
            distribution_root=root,
            now=arguments.issued_at,
        )
        output = _write_new_owner(
            arguments.output,
            (canonical_json(receipt) + "\n").encode("utf-8"),
            label="Armsoft signed release tuple",
        )
        print(f"[armsoft-release] PASS tuple_sha256={hashlib.sha256(output.read_bytes()).hexdigest()}")
        return 0
    except (ContractError, OSError) as exc:
        print(f"[armsoft-release] FAIL {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
