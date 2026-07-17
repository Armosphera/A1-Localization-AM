"""Fail-closed runtime identity and channel policy."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from .errors import AuthorizationError, ContractError

CHANNELS = frozenset({"odoo", "telegram", "whatsapp"})
ROLES = frozenset({"viewer", "owner"})


def _positive_ids(value: str, label: str) -> frozenset[int]:
    values: set[int] = set()
    for raw in value.split(","):
        item = raw.strip()
        if not item:
            continue
        if not item.isdecimal() or int(item) <= 0:
            raise ContractError(f"{label} contains an invalid identity")
        values.add(int(item))
    if not values:
        raise ContractError(f"{label} must not be empty")
    return frozenset(values)


@dataclass(frozen=True)
class RuntimePolicy:
    allowed_company_ids: frozenset[int]
    allowed_user_ids: frozenset[int]
    owner_user_ids: frozenset[int]
    peer_uids: frozenset[int]
    enabled_channels: frozenset[str] = frozenset({"odoo"})
    audit_log: Path | None = None
    armsoft_socket: Path | None = None
    legal_rag_db: Path | None = None

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> RuntimePolicy:
        source = env or os.environ
        channels = frozenset(
            item.strip().lower()
            for item in source.get("A1_COPILOT_ENABLED_CHANNELS", "odoo").split(",")
            if item.strip()
        )
        if not channels or not channels <= CHANNELS:
            raise ContractError("A1_COPILOT_ENABLED_CHANNELS contains an unsupported channel")
        audit = source.get("A1_COPILOT_AUDIT_LOG", "").strip()
        armsoft = source.get("A1_ARMSOFT_GATEWAY_SOCKET", "").strip()
        legal = source.get("A1_LEGAL_RAG_DB", "").strip()
        return cls(
            allowed_company_ids=_positive_ids(
                source.get("A1_COPILOT_ALLOWED_COMPANY_IDS", ""),
                "A1_COPILOT_ALLOWED_COMPANY_IDS",
            ),
            allowed_user_ids=_positive_ids(
                source.get("A1_COPILOT_ALLOWED_USER_IDS", ""),
                "A1_COPILOT_ALLOWED_USER_IDS",
            ),
            owner_user_ids=_positive_ids(
                source.get("A1_COPILOT_OWNER_USER_IDS", ""),
                "A1_COPILOT_OWNER_USER_IDS",
            ),
            peer_uids=_positive_ids(
                source.get("A1_COPILOT_PEER_UIDS", ""),
                "A1_COPILOT_PEER_UIDS",
            ),
            enabled_channels=channels,
            audit_log=Path(audit) if audit else None,
            armsoft_socket=Path(armsoft) if armsoft else None,
            legal_rag_db=Path(legal) if legal else None,
        )

    def authorize(
        self,
        *,
        actor_id: int,
        company_id: int,
        role: str,
        channel: str,
        peer_uid: int | None,
    ) -> None:
        if peer_uid is None or peer_uid not in self.peer_uids:
            raise AuthorizationError("copilot Unix peer is not authorized")
        if company_id not in self.allowed_company_ids:
            raise AuthorizationError("copilot company is not authorized")
        if actor_id not in self.allowed_user_ids:
            raise AuthorizationError("copilot user is not authorized")
        if role not in ROLES:
            raise AuthorizationError("copilot role is not authorized")
        if role == "owner" and actor_id not in self.owner_user_ids:
            raise AuthorizationError("copilot owner role is not authorized")
        if channel not in self.enabled_channels:
            raise AuthorizationError("copilot channel is disabled")
