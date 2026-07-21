"""Deterministic session, action, interruption, and handoff orchestration."""

from __future__ import annotations

import re
import threading
from dataclasses import asdict, dataclass, field
from typing import Any

from .audit import AuditEvent, AuditSink, MemoryAuditSink
from .canonical import canonical_bytes, digest
from .errors import AuthorizationError, ContractError, StateError

MAX_TRANSCRIPT_CHARS = 8_000
MAX_ACTION_BYTES = 16 * 1024
MAX_SESSIONS = 1_000
SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
SUPPORTED_LANGUAGES = frozenset({"hy", "ru", "en", "ar"})
CHANNELS = frozenset({"web", "sip", "telegram", "whatsapp", "odoo"})
ROLES = frozenset({"caller", "operator", "owner", "executor"})
AUDIENCES = frozenset({"external_receptionist", "internal_assistant"})

EXTERNAL_CAPABILITIES = frozenset(
    {
        "calendar.availability",
        "crm.lead_intake",
        "human.transfer",
        "support.ticket_intake",
    }
)
INTERNAL_READ_CAPABILITIES = frozenset(
    {
        "armsoft.reconcile",
        "armsoft.supplier_balances",
        "armsoft.sync_status",
        "armsoft.trace_document",
        "armsoft.trace_supplier",
        "armsoft.unmapped_records",
        "copilot.status",
        "legal.answer",
    }
)
OWNER_TASK_CAPABILITIES = frozenset({"task.armsoft_sync", "task.assign"})
FORBIDDEN_PREFIXES = (
    "account.",
    "bank.write",
    "finance.post",
    "payment.",
    "armsoft.write",
    "raw.",
)


@dataclass
class Action:
    action_id: str
    capability: str
    idempotency_key: str
    payload_sha256: str
    state: str
    result_sha256: str = ""
    denial_code: str = ""


@dataclass
class Session:
    session_id: str
    company_id: int
    profile_id: str
    audience: str
    channel: str
    actor_role: str
    language: str
    state: str = "listening"
    sequence: int = 0
    candidate_language: str = ""
    candidate_count: int = 0
    active_playback_id: str = ""
    handoff_reason: str = ""
    actions: dict[str, Action] = field(default_factory=dict)
    idempotency: dict[str, str] = field(default_factory=dict)


def _safe_id(value: Any, code: str) -> str:
    if not isinstance(value, str) or SAFE_ID.fullmatch(value.strip()) is None:
        raise ContractError(code)
    return value.strip()


def _positive_int(value: Any, code: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ContractError(code)
    return value


def _meaningful_language_evidence(text: str) -> bool:
    letters = [character for character in text if character.isalpha()]
    words = [word for word in text.split() if any(character.isalpha() for character in word)]
    return len(letters) >= 8 and len(words) >= 2


class ReceptionistOrchestrator:
    """Model-optional control plane. It never executes an Odoo tool directly."""

    def __init__(self, *, audit: AuditSink | None = None) -> None:
        self.audit = audit or MemoryAuditSink()
        self._sessions: dict[str, Session] = {}
        self._lock = threading.RLock()

    def _event(
        self,
        session: Session,
        event_type: str,
        value: Any,
        result: Any | None = None,
        *,
        outcome: str = "allowed",
        reason_code: str = "",
    ) -> None:
        session.sequence += 1
        self.audit.append(
            AuditEvent(
                sequence=session.sequence,
                session_id=session.session_id,
                company_id=session.company_id,
                event_type=event_type,
                outcome=outcome,
                input_sha256=digest(value),
                result_sha256=digest(result) if result is not None else "",
                reason_code=reason_code,
            )
        )

    def open_session(
        self,
        *,
        session_id: str,
        company_id: int,
        profile_id: str,
        audience: str,
        channel: str,
        actor_role: str,
        language: str = "hy",
    ) -> dict[str, Any]:
        session_id = _safe_id(session_id, "session_id_invalid")
        profile_id = _safe_id(profile_id, "profile_id_invalid")
        company_id = _positive_int(company_id, "company_id_invalid")
        if audience not in AUDIENCES or channel not in CHANNELS or actor_role not in ROLES:
            raise ContractError("session_context_invalid")
        if language not in SUPPORTED_LANGUAGES:
            raise ContractError("language_unsupported")
        if audience == "external_receptionist" and actor_role != "caller":
            raise AuthorizationError("external_role_invalid")
        if audience == "internal_assistant" and actor_role not in {"owner", "operator"}:
            raise AuthorizationError("internal_role_invalid")
        with self._lock:
            existing = self._sessions.get(session_id)
            identity = {
                "session_id": session_id,
                "company_id": company_id,
                "profile_id": profile_id,
                "audience": audience,
                "channel": channel,
                "actor_role": actor_role,
                "language": language,
            }
            if existing is not None:
                expected = asdict(existing)
                if any(expected[key] != value for key, value in identity.items()):
                    raise StateError("session_identity_conflict")
                return self.snapshot(session_id)
            if len(self._sessions) >= MAX_SESSIONS:
                raise StateError("session_capacity_reached")
            session = Session(**identity)
            self._sessions[session_id] = session
            self._event(session, "session.opened", identity, {"state": session.state})
            return self.snapshot(session_id)

    def _session(self, session_id: str) -> Session:
        session_id = _safe_id(session_id, "session_id_invalid")
        try:
            return self._sessions[session_id]
        except KeyError as exc:
            raise StateError("session_not_found") from exc

    def observe_transcript(
        self,
        session_id: str,
        *,
        text: str,
        detected_language: str,
        confidence: float,
        final: bool,
    ) -> dict[str, Any]:
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_TRANSCRIPT_CHARS or "\x00" in text:
            raise ContractError("transcript_invalid")
        if detected_language not in SUPPORTED_LANGUAGES:
            raise ContractError("detected_language_unsupported")
        if isinstance(confidence, bool) or not isinstance(confidence, int | float) or not 0 <= confidence <= 1:
            raise ContractError("language_confidence_invalid")
        if not isinstance(final, bool):
            raise ContractError("transcript_final_invalid")
        with self._lock:
            session = self._session(session_id)
            if session.state in {"completed", "failed"}:
                raise StateError("session_closed")
            switched = False
            if final and confidence >= 0.75 and _meaningful_language_evidence(text):
                if detected_language == session.language:
                    session.candidate_language = ""
                    session.candidate_count = 0
                else:
                    if session.candidate_language == detected_language:
                        session.candidate_count += 1
                    else:
                        session.candidate_language = detected_language
                        session.candidate_count = 1
                    if session.candidate_count >= 2:
                        session.language = detected_language
                        session.candidate_language = ""
                        session.candidate_count = 0
                        switched = True
            session.state = "thinking" if final else "listening"
            result = {"language": session.language, "language_switched": switched, "state": session.state}
            self._event(
                session,
                "transcript.observed",
                {
                    "text_sha256": digest(text),
                    "detected_language": detected_language,
                    "confidence": confidence,
                    "final": final,
                },
                result,
            )
            return result

    def set_language(self, session_id: str, *, language: str, actor_role: str) -> dict[str, Any]:
        if language not in SUPPORTED_LANGUAGES or actor_role not in ROLES:
            raise ContractError("language_override_invalid")
        with self._lock:
            session = self._session(session_id)
            if actor_role not in {session.actor_role, "operator", "owner"}:
                raise AuthorizationError("language_override_denied")
            previous = session.language
            session.language = language
            session.candidate_language = ""
            session.candidate_count = 0
            result = {"language": language, "previous_language": previous}
            self._event(session, "language.overridden", {"actor_role": actor_role, "language": language}, result)
            return result

    def start_playback(self, session_id: str, *, playback_id: str, audio_sha256: str) -> dict[str, Any]:
        playback_id = _safe_id(playback_id, "playback_id_invalid")
        if re.fullmatch(r"[0-9a-f]{64}", audio_sha256) is None:
            raise ContractError("audio_digest_invalid")
        with self._lock:
            session = self._session(session_id)
            if session.state in {"completed", "failed", "handoff"}:
                raise StateError("playback_state_invalid")
            session.active_playback_id = playback_id
            session.state = "speaking"
            result = {"playback_id": playback_id, "state": session.state}
            self._event(session, "playback.started", {"playback_id": playback_id, "audio_sha256": audio_sha256}, result)
            return result

    def interrupt(self, session_id: str, *, playback_id: str) -> dict[str, Any]:
        playback_id = _safe_id(playback_id, "playback_id_invalid")
        with self._lock:
            session = self._session(session_id)
            if session.state != "speaking" or session.active_playback_id != playback_id:
                raise StateError("playback_not_active")
            session.active_playback_id = ""
            session.state = "listening"
            result = {"cancelled": True, "state": session.state}
            self._event(session, "playback.interrupted", {"playback_id": playback_id}, result)
            return result

    @staticmethod
    def _allowed_capabilities(session: Session) -> frozenset[str]:
        if session.audience == "external_receptionist":
            return EXTERNAL_CAPABILITIES
        allowed = INTERNAL_READ_CAPABILITIES
        if session.actor_role == "owner":
            allowed |= OWNER_TASK_CAPABILITIES
        return allowed

    def request_action(
        self,
        session_id: str,
        *,
        action_id: str,
        capability: str,
        idempotency_key: str,
        payload: dict[str, Any],
        user_confirmed: bool,
    ) -> dict[str, Any]:
        action_id = _safe_id(action_id, "action_id_invalid")
        capability = _safe_id(capability, "capability_invalid")
        idempotency_key = _safe_id(idempotency_key, "idempotency_key_invalid")
        if not isinstance(payload, dict) or len(canonical_bytes(payload)) > MAX_ACTION_BYTES:
            raise ContractError("action_payload_invalid")
        if user_confirmed is not True:
            raise AuthorizationError("action_confirmation_required")
        if capability.startswith(FORBIDDEN_PREFIXES):
            raise AuthorizationError("accounting_or_raw_action_forbidden")
        with self._lock:
            session = self._session(session_id)
            payload_hash = digest(payload)
            previous_id = session.idempotency.get(idempotency_key)
            if previous_id:
                previous = session.actions[previous_id]
                if previous.capability != capability or previous.payload_sha256 != payload_hash:
                    raise StateError("idempotency_conflict")
                return asdict(previous)

            allowed = self._allowed_capabilities(session)
            if capability not in allowed:
                action = Action(
                    action_id=action_id,
                    capability=capability,
                    idempotency_key=idempotency_key,
                    payload_sha256=payload_hash,
                    state="denied",
                    denial_code="capability_not_allowed",
                )
                outcome = "denied"
            else:
                action = Action(
                    action_id=action_id,
                    capability=capability,
                    idempotency_key=idempotency_key,
                    payload_sha256=payload_hash,
                    state="ready_to_enqueue",
                )
                outcome = "allowed"
            if action_id in session.actions:
                raise StateError("action_identity_conflict")
            session.actions[action_id] = action
            session.idempotency[idempotency_key] = action_id
            result = asdict(action)
            self._event(
                session,
                "action.supervised",
                {
                    "action_id": action_id,
                    "capability": capability,
                    "idempotency_key": idempotency_key,
                    "payload_sha256": payload_hash,
                },
                result,
                outcome=outcome,
                reason_code=action.denial_code,
            )
            return result

    def mark_action_result(
        self,
        session_id: str,
        *,
        action_id: str,
        executor_role: str,
        succeeded: bool,
        result: dict[str, Any],
    ) -> dict[str, Any]:
        action_id = _safe_id(action_id, "action_id_invalid")
        if executor_role != "executor" or not isinstance(succeeded, bool) or not isinstance(result, dict):
            raise AuthorizationError("action_result_denied")
        if len(canonical_bytes(result)) > MAX_ACTION_BYTES:
            raise ContractError("action_result_too_large")
        with self._lock:
            session = self._session(session_id)
            try:
                action = session.actions[action_id]
            except KeyError as exc:
                raise StateError("action_not_found") from exc
            if action.state not in {"ready_to_enqueue", "queued"}:
                raise StateError("action_result_state_invalid")
            action.state = "completed" if succeeded else "failed"
            action.result_sha256 = digest(result)
            response = asdict(action)
            self._event(
                session,
                "action.completed",
                {"action_id": action_id, "succeeded": succeeded, "result_sha256": action.result_sha256},
                response,
                outcome="allowed" if succeeded else "failed",
            )
            return response

    def request_handoff(self, session_id: str, *, reason_code: str, target: str) -> dict[str, Any]:
        reason_code = _safe_id(reason_code, "handoff_reason_invalid")
        target = _safe_id(target, "handoff_target_invalid")
        with self._lock:
            session = self._session(session_id)
            if session.state in {"completed", "failed"}:
                raise StateError("session_closed")
            session.state = "handoff"
            session.handoff_reason = reason_code
            session.active_playback_id = ""
            result = {"requested": True, "reason_code": reason_code, "target": target, "state": session.state}
            self._event(session, "handoff.requested", {"reason_code": reason_code, "target": target}, result)
            return result

    def close_session(self, session_id: str, *, outcome: str) -> dict[str, Any]:
        if outcome not in {"completed", "failed"}:
            raise ContractError("session_outcome_invalid")
        with self._lock:
            session = self._session(session_id)
            if session.state in {"completed", "failed"}:
                if session.state != outcome:
                    raise StateError("session_outcome_conflict")
                return self.snapshot(session_id)
            session.state = outcome
            session.active_playback_id = ""
            result = {"state": outcome}
            self._event(session, "session.closed", {"outcome": outcome}, result, outcome=outcome)
            return self.snapshot(session_id)

    def snapshot(self, session_id: str) -> dict[str, Any]:
        with self._lock:
            session = self._session(session_id)
            return {
                "session_id": session.session_id,
                "company_id": session.company_id,
                "profile_id": session.profile_id,
                "audience": session.audience,
                "channel": session.channel,
                "actor_role": session.actor_role,
                "language": session.language,
                "state": session.state,
                "sequence": session.sequence,
                "active_playback_id": session.active_playback_id,
                "handoff_reason": session.handoff_reason,
                "actions": [asdict(value) for value in session.actions.values()],
            }
