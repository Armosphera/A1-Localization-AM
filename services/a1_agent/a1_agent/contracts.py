"""Stable public contracts for the A1 operational agent."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class AgentContext:
    """Identity supplied by the trusted channel bridge, never by the model."""

    actor_id: int
    company_id: int
    role: str = "viewer"
    channel: str = "odoo"

    def __post_init__(self) -> None:
        if (
            isinstance(self.actor_id, bool)
            or not isinstance(self.actor_id, int)
            or self.actor_id <= 0
            or isinstance(self.company_id, bool)
            or not isinstance(self.company_id, int)
            or self.company_id <= 0
        ):
            raise ValueError("A1 Agent actor and company identities must be positive integers")
        if self.role not in {"viewer", "owner"}:
            raise ValueError("A1 Agent role must be viewer or owner")
        if self.channel not in {"odoo", "telegram", "whatsapp"}:
            raise ValueError("A1 Agent channel is unsupported")


@dataclass(frozen=True)
class AgentResponse:
    """Deterministic observation shape returned to people and channel bridges."""

    status: str
    summary: str
    next_actions: tuple[str, ...] = ()
    artifacts: tuple[str, ...] = ()
    plan: dict[str, Any] = field(default_factory=dict)
    display_text: str = ""
    citations: tuple[dict[str, Any], ...] = ()
    data: dict[str, Any] = field(default_factory=dict)
    model_used: bool = False
    error: dict[str, str] | None = None

    def __post_init__(self) -> None:
        if self.status not in {"success", "warning", "error"}:
            raise ValueError("A1 Agent response status is invalid")

    def materialize(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "schema_version": 1,
            "status": self.status,
            "summary": self.summary,
            "next_actions": list(self.next_actions),
            "artifacts": list(self.artifacts),
            "plan": self.plan,
            "display_text": self.display_text or self.summary,
            "citations": list(self.citations),
            "data": self.data,
            "model_used": self.model_used,
        }
        if self.error is not None:
            result["error"] = self.error
        return result
