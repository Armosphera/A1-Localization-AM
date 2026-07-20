"""Fail-closed WhatsApp sender-to-A1 identity registry."""

from __future__ import annotations

import hashlib
import os
import stat
from dataclasses import dataclass
from pathlib import Path

from .contracts import PROVIDER_ID, Identity
from .strict import StrictJSONError, exact_keys, strict_json_loads

MAX_REGISTRY_BYTES = 256 * 1024


class RegistryError(ValueError):
    """The customer identity registry is absent, unsafe, or ambiguous."""


@dataclass(frozen=True)
class IdentityRegistry:
    business_account_id: str
    phone_number_id: str
    retention_days: int
    identities: dict[str, Identity]
    sha256: str

    def identity_for(self, wa_id: str) -> Identity | None:
        return self.identities.get(wa_id)


def read_private_file(path: Path, *, label: str, maximum_bytes: int = MAX_REGISTRY_BYTES) -> bytes:
    path = Path(path).expanduser()
    if not path.is_absolute() or path.is_symlink():
        raise RegistryError(f"{label} path is unsafe")
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise RegistryError(f"{label} is unavailable") from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid not in {0, os.geteuid()}
            or stat.S_IMODE(before.st_mode) not in {0o600, 0o640}
            or before.st_size <= 0
            or before.st_size > maximum_bytes
        ):
            raise RegistryError(f"{label} permissions or size are unsafe")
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
        identity_before = (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
        identity_after = (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
        if len(payload) > maximum_bytes or identity_before != identity_after:
            raise RegistryError(f"{label} changed while it was read")
        return payload
    except OSError as exc:
        raise RegistryError(f"{label} cannot be read") from exc
    finally:
        os.close(descriptor)


def load_registry(path: Path) -> IdentityRegistry:
    payload = read_private_file(path, label="WhatsApp identity registry")
    try:
        value = strict_json_loads(payload)
        if not isinstance(value, dict):
            raise StrictJSONError("registry root must be an object")
        exact_keys(
            value,
            {"schema_version", "channel", "business_account_id", "phone_number_id", "retention_days", "identities"},
            label="WhatsApp identity registry",
        )
        if value.get("schema_version") != 1 or value.get("channel") != "whatsapp":
            raise StrictJSONError("registry schema or channel is invalid")
        business_account_id = value.get("business_account_id")
        phone_number_id = value.get("phone_number_id")
        if not isinstance(business_account_id, str) or PROVIDER_ID.fullmatch(business_account_id) is None:
            raise StrictJSONError("business_account_id is invalid")
        if not isinstance(phone_number_id, str) or PROVIDER_ID.fullmatch(phone_number_id) is None:
            raise StrictJSONError("phone_number_id is invalid")
        retention_days = value.get("retention_days")
        if isinstance(retention_days, bool) or not isinstance(retention_days, int) or not 1 <= retention_days <= 30:
            raise StrictJSONError("retention_days must be between 1 and 30")
        entries = value.get("identities")
        if not isinstance(entries, list) or not 1 <= len(entries) <= 10_000:
            raise StrictJSONError("identities must be a bounded non-empty list")

        identities: dict[str, Identity] = {}
        for index, entry in enumerate(entries):
            if not isinstance(entry, dict):
                raise StrictJSONError(f"identity {index} must be an object")
            exact_keys(
                entry,
                {"wa_id", "actor_id", "company_id", "role", "locale", "enabled"},
                label=f"identity {index}",
            )
            if not isinstance(entry.get("enabled"), bool):
                raise StrictJSONError(f"identity {index} enabled must be boolean")
            identity = Identity(
                wa_id=entry.get("wa_id"),
                actor_id=entry.get("actor_id"),
                company_id=entry.get("company_id"),
                role=entry.get("role", "viewer"),
                locale=entry.get("locale", "auto"),
            )
            if identity.wa_id in identities:
                raise StrictJSONError(f"duplicate WhatsApp sender identity: {identity.wa_id}")
            if entry["enabled"]:
                identities[identity.wa_id] = identity
        if not identities:
            raise StrictJSONError("registry has no enabled identities")
    except (StrictJSONError, ValueError, TypeError) as exc:
        raise RegistryError(str(exc)) from exc

    return IdentityRegistry(
        business_account_id=business_account_id,
        phone_number_id=phone_number_id,
        retention_days=retention_days,
        identities=identities,
        sha256=hashlib.sha256(payload).hexdigest(),
    )
