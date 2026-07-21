"""Export completed normalized bank runs as immutable signed projection bundles."""

from __future__ import annotations

import hashlib
import os
import stat
from dataclasses import dataclass
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .errors import BankSyncError
from .projection_contract import ProjectionContractError, build_projection_bundle, verify_projection_bundle
from .repository import BankSyncRepository

MAX_KEY_BYTES = 16 * 1024


@dataclass(frozen=True)
class BankProjectionReceipt:
    run_id: str
    path: Path
    projection_sha256: str
    public_key_sha256: str
    account_count: int
    transaction_count: int


def _owner_file(path: Path, *, maximum: int) -> bytes:
    candidate = Path(path).expanduser()
    if not candidate.is_absolute() or candidate.is_symlink():
        raise BankSyncError("projection_path_invalid", "projection key path must be absolute and non-symbolic")
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags)
    except OSError as exc:
        raise BankSyncError("projection_key_unavailable", "projection signing key cannot be opened") from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != os.getuid()
            or stat.S_IMODE(before.st_mode) != 0o600
            or not 0 < before.st_size <= maximum
        ):
            raise BankSyncError("projection_key_permissions", "projection signing key must be owner-only mode 0600")
        chunks = []
        remaining = maximum + 1
        while remaining:
            chunk = os.read(descriptor, remaining)
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        payload = b"".join(chunks)
        after = os.fstat(descriptor)
        if len(payload) > maximum or (
            before.st_dev,
            before.st_ino,
            before.st_size,
            before.st_mtime_ns,
        ) != (
            after.st_dev,
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
        ):
            raise BankSyncError("projection_key_changed", "projection signing key changed while read")
        return payload
    finally:
        os.close(descriptor)


def _owner_output(path: Path, payload: bytes) -> Path:
    candidate = Path(path).expanduser()
    if not candidate.is_absolute() or candidate.is_symlink() or candidate.parent.is_symlink():
        raise BankSyncError("projection_path_invalid", "projection output path must be absolute and non-symbolic")
    parent = candidate.parent
    if not parent.exists():
        grandparent = os.lstat(parent.parent)
        if (
            not stat.S_ISDIR(grandparent.st_mode)
            or stat.S_ISLNK(grandparent.st_mode)
            or grandparent.st_uid != os.getuid()
            or stat.S_IMODE(grandparent.st_mode) & 0o077
        ):
            raise BankSyncError("projection_parent_unsafe", "projection output parent must be owner-only")
        parent.mkdir(mode=0o700)
    metadata = os.lstat(parent)
    if (
        not stat.S_ISDIR(metadata.st_mode)
        or stat.S_ISLNK(metadata.st_mode)
        or metadata.st_uid != os.getuid()
        or stat.S_IMODE(metadata.st_mode) != 0o700
    ):
        raise BankSyncError("projection_parent_unsafe", "projection output parent must be mode 0700")
    digest = hashlib.sha256(payload).hexdigest()
    if candidate.exists():
        existing = os.lstat(candidate)
        if (
            not stat.S_ISREG(existing.st_mode)
            or stat.S_ISLNK(existing.st_mode)
            or existing.st_uid != os.getuid()
            or stat.S_IMODE(existing.st_mode) != 0o600
            or hashlib.sha256(candidate.read_bytes()).hexdigest() != digest
        ):
            raise BankSyncError("projection_output_conflict", "projection output already differs")
        return candidate
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(candidate, 0o600)
        directory = os.open(parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_CLOEXEC", 0))
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    except OSError as exc:
        raise BankSyncError("projection_output_failed", "projection output cannot be written atomically") from exc
    return candidate


def export_projection(
    *,
    repository: BankSyncRepository,
    run_id: str,
    signing_key_path: Path,
    output_path: Path,
) -> BankProjectionReceipt:
    """Export one completed run, self-verify it, and bind its hash in the mirror."""

    snapshot = repository.projection_snapshot(run_id=run_id)
    key_payload = _owner_file(signing_key_path, maximum=MAX_KEY_BYTES)
    try:
        private_key = serialization.load_pem_private_key(key_payload, password=None)
    except (TypeError, ValueError) as exc:
        raise BankSyncError("projection_key_invalid", "projection signing key is invalid") from exc
    if not isinstance(private_key, Ed25519PrivateKey):
        raise BankSyncError("projection_key_invalid", "projection signing key must be Ed25519")
    try:
        bundle = build_projection_bundle(
            run=snapshot["run"],
            accounts=snapshot["accounts"],
            transactions=snapshot["transactions"],
            private_key_pem=key_payload,
        )
        public_key_pem = private_key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        verified = verify_projection_bundle(
            bundle,
            expected_public_key_pem=public_key_pem,
            expected_profile_binding_sha256=snapshot["run"]["profile_binding_sha256"],
            expected_contract_sha256=snapshot["run"]["contract_sha256"],
        )
    except ProjectionContractError as exc:
        raise BankSyncError(exc.code, str(exc)) from exc
    output = _owner_output(output_path, bundle)
    repository.record_projection_export(
        run_id=run_id,
        projection_sha256=verified.bundle_sha256,
        public_key_sha256=verified.public_key_sha256,
        exported_at=snapshot["run"]["completed_at"],
    )
    return BankProjectionReceipt(
        run_id=run_id,
        path=output,
        projection_sha256=verified.bundle_sha256,
        public_key_sha256=verified.public_key_sha256,
        account_count=len(verified.accounts),
        transaction_count=len(verified.transactions),
    )
