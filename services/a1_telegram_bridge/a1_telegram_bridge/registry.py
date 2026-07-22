"""Identity allowlist for the Telegram bridge.

The bridge never derives identity from the message. A Telegram chat is only
served if it is registered here with an explicit Odoo actor/company and role,
so the model-off agent always receives a trusted AgentContext rather than one
a sender could influence.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .secure_state import SecureStateError, read_owner_file, strict_json_loads

MAX_REGISTRY_BYTES = 1024 * 1024
ALLOWED_ENTRY_KEYS = frozenset(
    {"actor_id", "channel", "chat_id", "company_id", "locale", "role", "roles"}
)
LOCALES = frozenset({"auto", "hy_AM", "ru_RU", "en_US", "ar"})
ENGINE_ROLES = frozenset({"reporting", "tasks"})


class RegistryError(ValueError):
    """The identity registry is missing, malformed, or unsafe."""


@dataclass(frozen=True)
class Identity:
    chat_id: int
    actor_id: int
    company_id: int
    role: str = "viewer"
    locale: str = "auto"
    # Engine command roles: "reporting" unlocks /report /partner /ask,
    # "tasks" unlocks the staged /task -> /confirm flow.
    roles: tuple[str, ...] = ("reporting",)

    def __post_init__(self) -> None:
        for label, value in (("chat_id", self.chat_id), ("actor_id", self.actor_id),
                             ("company_id", self.company_id)):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise RegistryError(f"registry {label} must be a positive integer")
        if self.role not in {"viewer", "owner"}:
            raise RegistryError("registry role must be viewer or owner")
        if self.locale not in LOCALES:
            raise RegistryError("registry locale must be auto, hy_AM, ru_RU, en_US, or ar")
        if (
            not isinstance(self.roles, tuple)
            or len(self.roles) != len(set(self.roles))
            or not set(self.roles) <= ENGINE_ROLES
        ):
            raise RegistryError("registry engine roles are invalid")


def load_registry(path: Path) -> dict[int, Identity]:
    """Read one owner-only allowlist; any defect fails closed."""
    try:
        payload = read_owner_file(
            Path(path),
            label="Telegram identity registry",
            maximum=MAX_REGISTRY_BYTES,
        )
        raw = strict_json_loads(payload, label="Telegram identity registry")
    except SecureStateError as exc:
        raise RegistryError("identity registry is missing, malformed, or unsafe") from exc
    if not isinstance(raw, list):
        raise RegistryError("identity registry must be a JSON list")
    if not 1 <= len(raw) <= 10_000:
        raise RegistryError("identity registry size is invalid")
    identities: dict[int, Identity] = {}
    for entry in raw:
        if not isinstance(entry, dict):
            raise RegistryError("identity registry entries must be objects")
        if entry.get("channel") != "telegram":
            continue
        if not set(entry) <= ALLOWED_ENTRY_KEYS:
            raise RegistryError("telegram identity registry entry contains unsupported fields")
        roles = entry.get("roles", ["reporting"])
        if not isinstance(roles, list) or any(not isinstance(value, str) for value in roles):
            raise RegistryError("registry engine roles must be a list of strings")
        identity = Identity(
            chat_id=entry.get("chat_id"),
            actor_id=entry.get("actor_id"),
            company_id=entry.get("company_id"),
            role=entry.get("role", "viewer"),
            locale=entry.get("locale", "auto"),
            # an explicit empty list means "no engine roles" — do not
            # swallow it with `or`
            roles=tuple(roles),
        )
        if identity.chat_id in identities:
            raise RegistryError(f"duplicate registry chat_id {identity.chat_id}")
        identities[identity.chat_id] = identity
    return identities
