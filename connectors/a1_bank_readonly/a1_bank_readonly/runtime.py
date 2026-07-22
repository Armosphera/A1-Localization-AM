"""Explicit, sandbox-only network launcher for a certified bank profile."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from .client import BankApiClient, GetTransport, UrllibGetTransport
from .contract import BankApiContract
from .errors import BankContractError, BankOnboardingError, BankSyncError
from .inbox import ImmutableBankInbox
from .onboarding import RuntimeOnboardingProfile, canonical_json, load_runtime_profile
from .repository import BankSyncRepository
from .sync import BankSyncEngine

MAX_CREDENTIAL_BYTES = 64 * 1024
MAX_AUDIT_BYTES = 4 * 1024
CREDENTIAL_KEYS = frozenset(
    {
        "authentication_method",
        "credential_reference",
        "headers",
        "profile_binding_sha256",
        "schema_version",
    }
)


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise BankSyncError("runtime_credential_invalid", "bank runtime credential contains a duplicate key")
        result[key] = value
    return result


def _secure_file(path: Path, *, label: str, maximum_bytes: int) -> bytes:
    expanded = Path(path).expanduser()
    if not expanded.is_absolute():
        raise BankSyncError("runtime_path_invalid", f"bank {label} path must be absolute")
    candidate = Path(os.path.abspath(str(expanded)))
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags)
    except OSError as exc:
        raise BankSyncError("runtime_file_unavailable", f"bank {label} cannot be opened") from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != os.geteuid()
            or stat.S_IMODE(before.st_mode) not in {0o400, 0o600}
            or not 0 < before.st_size <= maximum_bytes
        ):
            raise BankSyncError(
                "runtime_file_permissions",
                f"bank {label} must be an owner-only mode 0400 or 0600 regular file",
            )
        chunks: list[bytes] = []
        remaining = maximum_bytes + 1
        while remaining:
            chunk = os.read(descriptor, min(64 * 1024, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        payload = b"".join(chunks)
        after = os.fstat(descriptor)
        if len(payload) > maximum_bytes or (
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
            raise BankSyncError("runtime_file_changed", f"bank {label} changed while read")
        return payload
    finally:
        os.close(descriptor)


@dataclass(frozen=True, repr=False)
class BankRuntimeCredential:
    """A redacted in-memory credential resolved from an approved secret store."""

    profile_binding_sha256: str
    credential_reference: str
    authentication_method: str
    headers: Mapping[str, str]
    client_certificate_path: Path | None
    client_private_key_path: Path | None

    def __repr__(self) -> str:
        return "BankRuntimeCredential(<redacted>)"


def load_runtime_credential(
    path: Path,
    *,
    profile: RuntimeOnboardingProfile,
    client_certificate_path: Path | None = None,
    client_private_key_path: Path | None = None,
) -> BankRuntimeCredential:
    raw = _secure_file(path, label="runtime credential", maximum_bytes=MAX_CREDENTIAL_BYTES)
    try:
        payload = json.loads(raw, object_pairs_hook=_strict_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise BankSyncError("runtime_credential_invalid", "bank runtime credential is not valid UTF-8 JSON") from exc
    if (
        not isinstance(payload, dict)
        or set(payload) != CREDENTIAL_KEYS
        or raw != (canonical_json(payload) + "\n").encode("utf-8")
        or payload["schema_version"] != 1
        or payload["profile_binding_sha256"] != profile.profile_binding_sha256
        or payload["credential_reference"] != profile.secret_reference
        or payload["authentication_method"] != profile.authentication_method
    ):
        raise BankSyncError("runtime_credential_invalid", "bank runtime credential identity is invalid")
    headers = payload["headers"]
    if not isinstance(headers, dict) or len(headers) > 4:
        raise BankSyncError("runtime_credential_invalid", "bank runtime credential headers are invalid")
    normalized: dict[str, str] = {}
    for name, value in headers.items():
        if (
            not isinstance(name, str)
            or name.lower() != "authorization"
            or any(existing.lower() == name.lower() for existing in normalized)
            or not isinstance(value, str)
            or not value.startswith("Bearer ")
            or not len("Bearer ") < len(value) <= 8192
            or "\r" in value
            or "\n" in value
        ):
            raise BankSyncError("runtime_credential_invalid", "bank runtime credential headers are invalid")
        normalized[name] = value
    requires_oauth = "oauth2" in profile.authentication_method
    if requires_oauth != bool(normalized):
        raise BankSyncError("runtime_credential_invalid", "bank runtime credential differs from the auth method")
    requires_mtls = "mtls" in profile.authentication_method
    if requires_mtls != (client_certificate_path is not None and client_private_key_path is not None):
        raise BankSyncError("runtime_credential_invalid", "bank runtime mTLS material differs from the auth method")
    if not requires_mtls and (client_certificate_path is not None or client_private_key_path is not None):
        raise BankSyncError("runtime_credential_invalid", "bank runtime includes unexpected mTLS material")
    if requires_mtls:
        certificate = _secure_file(
            client_certificate_path,  # type: ignore[arg-type]
            label="mTLS certificate",
            maximum_bytes=256 * 1024,
        )
        _secure_file(
            client_private_key_path,  # type: ignore[arg-type]
            label="mTLS private key",
            maximum_bytes=256 * 1024,
        )
        if hashlib.sha256(certificate).hexdigest() != profile.mtls_client_certificate_sha256:
            raise BankSyncError("mtls_certificate_mismatch", "bank mTLS certificate differs from the profile")
    return BankRuntimeCredential(
        profile_binding_sha256=profile.profile_binding_sha256,
        credential_reference=profile.secret_reference,
        authentication_method=profile.authentication_method,
        headers=MappingProxyType(normalized),
        client_certificate_path=client_certificate_path,
        client_private_key_path=client_private_key_path,
    )


@dataclass(frozen=True)
class SandboxLaunchResult:
    run_id: str
    status: str
    profile_binding_sha256: str
    account_versions_inserted: int
    transaction_versions_inserted: int
    cursor_after: str | None
    reconciliation_sha256: str | None
    credential_values_emitted: bool = False
    production_enabled: bool = False
    source_write_capability: bool = False

    def value_free_summary(self) -> dict[str, Any]:
        return {
            "account_versions_inserted": self.account_versions_inserted,
            "credential_values_emitted": self.credential_values_emitted,
            "cursor_after": self.cursor_after,
            "production_enabled": self.production_enabled,
            "profile_binding_sha256": self.profile_binding_sha256,
            "reconciliation_sha256": self.reconciliation_sha256,
            "run_id": self.run_id,
            "source_write_capability": self.source_write_capability,
            "status": self.status,
            "transaction_versions_inserted": self.transaction_versions_inserted,
        }


class RuntimeAuditLog:
    """Append value-free launcher events to an owner-only JSONL file."""

    def __init__(self, path: Path) -> None:
        expanded = Path(path).expanduser()
        if not expanded.is_absolute() or expanded.is_symlink() or expanded.parent.is_symlink():
            raise BankSyncError("runtime_audit_path_invalid", "bank runtime audit path is unsafe")
        self.path = Path(os.path.abspath(str(expanded)))
        parent = os.lstat(self.path.parent)
        if (
            not stat.S_ISDIR(parent.st_mode)
            or stat.S_ISLNK(parent.st_mode)
            or parent.st_uid != os.geteuid()
            or stat.S_IMODE(parent.st_mode) & 0o077
        ):
            raise BankSyncError("runtime_audit_parent_unsafe", "bank runtime audit parent must be owner-only")

    def append(self, *, at: str, action: str, outcome: str, profile_binding_sha256: str) -> str:
        event = {
            "action": action,
            "at": at,
            "outcome": outcome,
            "profile_binding_sha256": profile_binding_sha256,
        }
        fingerprint = hashlib.sha256(canonical_json(event).encode("utf-8")).hexdigest()
        raw = (canonical_json(event | {"fingerprint": fingerprint}) + "\n").encode("ascii")
        if len(raw) > MAX_AUDIT_BYTES:
            raise BankSyncError("runtime_audit_event_invalid", "bank runtime audit event exceeds its bound")
        flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        try:
            descriptor = os.open(self.path, flags, 0o600)
            before = os.fstat(descriptor)
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_uid != os.geteuid()
                or stat.S_IMODE(before.st_mode) != 0o600
            ):
                raise BankSyncError("runtime_audit_permissions", "bank runtime audit log must be mode 0600")
            if os.write(descriptor, raw) != len(raw):
                raise BankSyncError("runtime_audit_write_failed", "bank runtime audit event was not fully written")
            os.fsync(descriptor)
        except OSError as exc:
            raise BankSyncError("runtime_audit_write_failed", "bank runtime audit event cannot be written") from exc
        finally:
            if "descriptor" in locals():
                os.close(descriptor)
        return fingerprint


def _utc(value: dt.datetime | None) -> tuple[dt.datetime, str]:
    current = value or dt.datetime.now(dt.timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise BankSyncError("runtime_time_invalid", "bank runtime time must include a timezone")
    normalized = current.astimezone(dt.timezone.utc).replace(microsecond=0)
    return normalized, normalized.isoformat().replace("+00:00", "Z")


def run_certified_sandbox_sync(
    *,
    onboarding_path: Path,
    contract_path: Path,
    state_path: Path,
    inbox_path: Path,
    signing_key_path: Path,
    credential_path: Path,
    audit_log_path: Path,
    through_date: str,
    initial_start_date: str,
    client_certificate_path: Path | None = None,
    client_private_key_path: Path | None = None,
    transport: GetTransport | None = None,
    now: dt.datetime | None = None,
) -> SandboxLaunchResult:
    current, current_text = _utc(now)
    try:
        profile = load_runtime_profile(onboarding_path, now=current)
        contract = BankApiContract.load(contract_path, profile=profile)
    except (BankOnboardingError, BankContractError) as exc:
        raise BankSyncError("runtime_preflight_failed", "bank sandbox runtime preflight failed") from exc
    audit = RuntimeAuditLog(audit_log_path)
    audit.append(
        at=current_text,
        action="explicit_sandbox_sync",
        outcome="started",
        profile_binding_sha256=profile.profile_binding_sha256,
    )
    try:
        credential = load_runtime_credential(
            credential_path,
            profile=profile,
            client_certificate_path=client_certificate_path,
            client_private_key_path=client_private_key_path,
        )
        selected_transport = transport or UrllibGetTransport(
            tls_minimum=profile.tls_minimum,
            client_certificate_path=credential.client_certificate_path,
            client_private_key_path=credential.client_private_key_path,
            expected_certificate_sha256=profile.mtls_client_certificate_sha256,
        )
        repository = BankSyncRepository(state_path)
        engine = BankSyncEngine(
            profile=profile,
            contract=contract,
            client=BankApiClient(
                profile=profile,
                contract=contract,
                transport=selected_transport,
                header_provider=lambda: credential.headers,
            ),
            inbox=ImmutableBankInbox(inbox_path, signing_key_path=signing_key_path),
            repository=repository,
        )
        result = engine.run(
            through_date=through_date,
            initial_start_date=initial_start_date,
            now=current,
        )
    except BankSyncError as exc:
        audit.append(
            at=current_text,
            action="explicit_sandbox_sync",
            outcome=f"failed:{exc.code}",
            profile_binding_sha256=profile.profile_binding_sha256,
        )
        raise
    audit.append(
        at=current_text,
        action="explicit_sandbox_sync",
        outcome="complete",
        profile_binding_sha256=profile.profile_binding_sha256,
    )
    return SandboxLaunchResult(
        run_id=result.run_id,
        status=(
            "PASS_BANK_SANDBOX_SYNC_ALREADY_COMPLETE"
            if result.already_complete
            else "PASS_BANK_SANDBOX_SYNC_COMPLETE"
        ),
        profile_binding_sha256=profile.profile_binding_sha256,
        account_versions_inserted=result.account_versions_inserted,
        transaction_versions_inserted=result.transaction_versions_inserted,
        cursor_after=result.cursor_after,
        reconciliation_sha256=result.reconciliation_sha256,
    )


__all__ = [
    "BankRuntimeCredential",
    "RuntimeAuditLog",
    "SandboxLaunchResult",
    "load_runtime_credential",
    "run_certified_sandbox_sync",
]
