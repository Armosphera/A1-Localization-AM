"""Fail-closed runtime identity and channel policy."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from .errors import AuthorizationError, ContractError

CHANNELS = frozenset({"odoo", "telegram", "whatsapp"})
ROLES = frozenset({"viewer", "owner"})
LEGAL_RAG_MODES = frozenset({"disabled", "evaluation", "production"})
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")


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


def _boolean(value: str, label: str) -> bool:
    normalized = value.strip().lower()
    if normalized not in {"true", "false"}:
        raise ContractError(f"{label} must be true or false")
    return normalized == "true"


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
    legal_rag_mode: str = "disabled"
    legal_rag_expected_corpus_sha256: str = ""
    legal_rag_expected_index_sha256: str = ""
    legal_rag_production_approved: bool = False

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
        legal_mode = source.get("A1_LEGAL_RAG_MODE", "disabled").strip().lower()
        legal_hash = source.get("A1_LEGAL_RAG_EXPECTED_CORPUS_SHA256", "").strip().lower()
        legal_index_hash = source.get("A1_LEGAL_RAG_EXPECTED_INDEX_SHA256", "").strip().lower()
        legal_approved = _boolean(
            source.get("A1_LEGAL_RAG_PRODUCTION_APPROVED", "false"),
            "A1_LEGAL_RAG_PRODUCTION_APPROVED",
        )
        if legal_mode not in LEGAL_RAG_MODES:
            raise ContractError("A1_LEGAL_RAG_MODE is unsupported")
        if legal:
            if legal_mode == "disabled":
                raise ContractError("A1_LEGAL_RAG_MODE must be explicit when a legal index is configured")
            if not SHA256_RE.fullmatch(legal_hash):
                raise ContractError("A1_LEGAL_RAG_EXPECTED_CORPUS_SHA256 is invalid")
            if not SHA256_RE.fullmatch(legal_index_hash):
                raise ContractError("A1_LEGAL_RAG_EXPECTED_INDEX_SHA256 is invalid")
            if legal_mode == "production" and not legal_approved:
                raise ContractError("production legal RAG requires explicit release approval")
            if legal_mode == "evaluation" and legal_approved:
                raise ContractError("evaluation legal RAG cannot carry production approval")
        elif legal_mode != "disabled" or legal_hash or legal_index_hash or legal_approved:
            raise ContractError("legal RAG activation metadata requires A1_LEGAL_RAG_DB")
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
            legal_rag_mode=legal_mode,
            legal_rag_expected_corpus_sha256=legal_hash,
            legal_rag_expected_index_sha256=legal_index_hash,
            legal_rag_production_approved=legal_approved,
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
