"""Loopback-local runtime policy for the voice control gateway."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .errors import AuthorizationError, ContractError


def _ids(value: str, *, code: str, allow_empty: bool) -> frozenset[int]:
    result: set[int] = set()
    for part in value.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            uid = int(part)
        except ValueError as exc:
            raise ContractError(code) from exc
        if uid < 0:
            raise ContractError(code)
        result.add(uid)
    if not result and not allow_empty:
        raise ContractError(code)
    return frozenset(result)


@dataclass(frozen=True)
class RuntimePolicy:
    socket_path: Path
    audit_path: Path
    allowed_company_ids: frozenset[int]
    caller_peer_uids: frozenset[int]
    operator_peer_uids: frozenset[int]
    owner_peer_uids: frozenset[int]
    executor_peer_uids: frozenset[int]

    @classmethod
    def from_env(cls) -> RuntimePolicy:
        socket_path = Path(os.environ.get("A1_VOICE_RECEPTIONIST_SOCKET", "/run/a1/voice-receptionist.sock"))
        audit_path = Path(os.environ.get("A1_VOICE_RECEPTIONIST_AUDIT", "/var/lib/a1/voice-receptionist-audit.jsonl"))
        companies = _ids(
            os.environ.get("A1_VOICE_RECEPTIONIST_ALLOWED_COMPANY_IDS", ""),
            code="company_policy_invalid",
            allow_empty=False,
        )
        role_uids = {
            "caller": _ids(
                os.environ.get("A1_VOICE_RECEPTIONIST_CALLER_UIDS", ""),
                code="caller_uid_policy_invalid",
                allow_empty=True,
            ),
            "operator": _ids(
                os.environ.get("A1_VOICE_RECEPTIONIST_OPERATOR_UIDS", ""),
                code="operator_uid_policy_invalid",
                allow_empty=True,
            ),
            "owner": _ids(
                os.environ.get("A1_VOICE_RECEPTIONIST_OWNER_UIDS", ""),
                code="owner_uid_policy_invalid",
                allow_empty=True,
            ),
            "executor": _ids(
                os.environ.get("A1_VOICE_RECEPTIONIST_EXECUTOR_UIDS", ""),
                code="executor_uid_policy_invalid",
                allow_empty=True,
            ),
        }
        if not any(role_uids.values()):
            raise ContractError("peer_role_policy_empty")
        if not socket_path.is_absolute() or not audit_path.is_absolute():
            raise ContractError("runtime_path_invalid")
        return cls(
            socket_path=socket_path,
            audit_path=audit_path,
            allowed_company_ids=companies,
            caller_peer_uids=role_uids["caller"],
            operator_peer_uids=role_uids["operator"],
            owner_peer_uids=role_uids["owner"],
            executor_peer_uids=role_uids["executor"],
        )

    def authorize(self, peer_uid: int | None, *, company_id: int, role: str) -> None:
        if company_id not in self.allowed_company_ids:
            raise AuthorizationError("company_not_allowed")
        role_uids = {
            "caller": self.caller_peer_uids,
            "operator": self.operator_peer_uids,
            "owner": self.owner_peer_uids,
            "executor": self.executor_peer_uids,
        }
        if role not in role_uids or peer_uid is None or peer_uid not in role_uids[role]:
            raise AuthorizationError("peer_role_not_allowed")
