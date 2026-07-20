"""Identity allowlist for the Telegram bridge.

The bridge never derives identity from the message. A Telegram chat is only
served if it is registered here with an explicit Odoo actor/company and role,
so the model-off agent always receives a trusted AgentContext rather than one
a sender could influence.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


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
    roles: tuple = ("reporting",)

    def __post_init__(self) -> None:
        for label, value in (("chat_id", self.chat_id), ("actor_id", self.actor_id),
                             ("company_id", self.company_id)):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise RegistryError(f"registry {label} must be a positive integer")
        if self.role not in {"viewer", "owner"}:
            raise RegistryError("registry role must be viewer or owner")


def load_registry(path: Path) -> dict[int, Identity]:
    """Read the allowlist. Any defect fails closed with an empty result."""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise RegistryError(f"identity registry cannot be read: {exc}") from exc
    if not isinstance(raw, list):
        raise RegistryError("identity registry must be a JSON list")
    identities: dict[int, Identity] = {}
    for entry in raw:
        if not isinstance(entry, dict):
            raise RegistryError("identity registry entries must be objects")
        if entry.get("channel") != "telegram":
            continue
        identity = Identity(
            chat_id=entry.get("chat_id"),
            actor_id=entry.get("actor_id"),
            company_id=entry.get("company_id"),
            role=entry.get("role", "viewer"),
            locale=entry.get("locale", "auto"),
            # an explicit empty list means "no engine roles" — do not
            # swallow it with `or`
            roles=(tuple(entry["roles"]) if "roles" in entry
                   else ("reporting",)),
        )
        if identity.chat_id in identities:
            raise RegistryError(f"duplicate registry chat_id {identity.chat_id}")
        identities[identity.chat_id] = identity
    return identities
