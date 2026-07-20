"""Deterministic, model-optional A1 Copilot orchestration."""

from __future__ import annotations

import json
import re
from typing import Any

from .audit import AuditEvent, AuditSink, JsonlAuditSink, NullAuditSink
from .canonical import canonical_json, digest
from .errors import AuthorizationError, ContractError
from .policy import RuntimePolicy
from .providers import (
    ArmsoftGatewayProvider,
    ArmsoftProvider,
    LegalProvider,
    SQLiteLegalProvider,
    UnavailableArmsoftProvider,
    UnavailableLegalProvider,
)

MAX_QUESTION_CHARS = 4_000
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
SAFE_KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
SOURCE_ISN = re.compile(r"[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}\Z")
SENSITIVE_EXTERNAL = (
    re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b"),
    re.compile(r"(?<![A-Za-z0-9])(?:\d[ -]?){12,19}(?![A-Za-z0-9])"),
    re.compile(r"(?i)\b(?:password|passwd|secret|token|private[_ -]?key)\b"),
)
READ_CAPABILITIES = frozenset(
    {
        "copilot.status",
        "legal.answer",
        "armsoft.sync_status",
        "armsoft.supplier_balances",
        "armsoft.trace_supplier",
        "armsoft.trace_document",
        "armsoft.reconcile",
        "armsoft.unmapped_records",
    }
)
OWNER_CAPABILITIES = frozenset(
    {
        "armsoft.sync_status",
        "armsoft.supplier_balances",
        "armsoft.trace_supplier",
        "armsoft.trace_document",
        "armsoft.reconcile",
        "armsoft.unmapped_records",
        "task.armsoft_sync",
    }
)


def _strict_limit(value: Any, maximum: int = 200) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= maximum:
        raise ContractError("copilot result limit is invalid")
    return value


def _safe_key(value: Any, label: str) -> str:
    if not isinstance(value, str) or not SAFE_KEY.fullmatch(value.strip()):
        raise ContractError(f"copilot {label} is invalid")
    return value.strip()


def _semantic_retriever(policy: RuntimePolicy) -> Any | None:
    if policy.legal_semantic_index is None:
        return None
    if policy.legal_semantic_model_dir is None or policy.legal_semantic_model_lock is None:
        raise ContractError("semantic retrieval artifacts are incomplete")
    from rag.engine.ate2_semantic_retrieval import SQLiteATE2SemanticRetriever

    return SQLiteATE2SemanticRetriever(
        policy.legal_semantic_index,
        expected_index_sha256=policy.legal_semantic_expected_index_sha256,
        model_dir=policy.legal_semantic_model_dir,
        model_lock_path=policy.legal_semantic_model_lock,
        expected_model_lock_sha256=policy.legal_semantic_expected_model_lock_sha256,
    )


class CopilotService:
    def __init__(
        self,
        *,
        policy: RuntimePolicy,
        legal: LegalProvider | None = None,
        armsoft: ArmsoftProvider | None = None,
        audit: AuditSink | None = None,
    ) -> None:
        self.policy = policy
        self.legal = legal or (
            SQLiteLegalProvider(
                policy.legal_rag_db,
                expected_corpus_sha256=policy.legal_rag_expected_corpus_sha256,
                expected_index_sha256=policy.legal_rag_expected_index_sha256,
                mode=policy.legal_rag_mode,
                semantic_retriever=_semantic_retriever(policy),
            )
            if policy.legal_rag_db is not None
            else UnavailableLegalProvider()
        )
        self.armsoft = armsoft or (
            ArmsoftGatewayProvider(policy.armsoft_socket)
            if policy.armsoft_socket is not None
            else UnavailableArmsoftProvider()
        )
        self.audit = audit or (JsonlAuditSink(policy.audit_log) if policy.audit_log is not None else NullAuditSink())

    @staticmethod
    def _external_content_guard(channel: str, payload: dict[str, Any]) -> None:
        if channel == "odoo":
            return
        flattened = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        if any(pattern.search(flattened) for pattern in SENSITIVE_EXTERNAL):
            raise AuthorizationError("sensitive content is blocked on external copilot channels")

    @staticmethod
    def _legal_payload(payload: dict[str, Any]) -> str:
        if set(payload) != {"question"}:
            raise ContractError("legal answer payload is invalid")
        question = payload["question"]
        if not isinstance(question, str) or not 5 <= len(question.strip()) <= MAX_QUESTION_CHARS or "\x00" in question:
            raise ContractError("legal question is invalid")
        return question.strip()

    @staticmethod
    def _armsoft_payload(capability: str, payload: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        action = capability.removeprefix("armsoft.")
        if action == "sync_status" and not payload:
            return action, {}
        if action == "supplier_balances" and set(payload) <= {"limit", "locale"}:
            result = {"limit": _strict_limit(payload.get("limit", 50))}
            if "locale" in payload:
                result["locale"] = _safe_key(payload["locale"], "locale")
            return action, result
        if action == "unmapped_records" and set(payload) <= {"limit"}:
            return action, {"limit": _strict_limit(payload.get("limit", 50))}
        if (
            action == "trace_supplier"
            and set(payload)
            <= {
                "partner_key",
                "balance_key",
                "limit",
                "locale",
            }
            and "partner_key" in payload
        ):
            result = {
                "partner_key": _safe_key(payload["partner_key"], "supplier identity"),
                "limit": _strict_limit(payload.get("limit", 100)),
            }
            if "balance_key" in payload:
                result["balance_key"] = _safe_key(payload["balance_key"], "balance identity")
            if "locale" in payload:
                result["locale"] = _safe_key(payload["locale"], "locale")
            return action, result
        if action == "trace_document" and set(payload) <= {
            "document_number",
            "source_isn",
            "limit",
            "locale",
        }:
            selectors = {"document_number", "source_isn"} & set(payload)
            if len(selectors) != 1:
                raise ContractError("document trace requires exactly one source selector")
            result = {"limit": _strict_limit(payload.get("limit", 100))}
            if "source_isn" in selectors:
                source_isn = str(payload["source_isn"]).upper()
                if not SOURCE_ISN.fullmatch(source_isn):
                    raise ContractError("Armsoft source identity is invalid")
                result["source_isn"] = source_isn
            else:
                result["document_number"] = _safe_key(payload["document_number"], "document number")
            if "locale" in payload:
                result["locale"] = _safe_key(payload["locale"], "locale")
            return action, result
        if action == "reconcile" and set(payload) <= {"run_id"}:
            return action, ({"run_id": _safe_key(payload["run_id"], "run identity")} if "run_id" in payload else {})
        raise ContractError("Armsoft copilot payload is invalid")

    @staticmethod
    def _display(capability: str, result: dict[str, Any]) -> str:
        if capability == "legal.answer":
            return str(result.get("conclusion") or "No grounded answer is available.")
        if capability == "copilot.status":
            return "A1 Copilot is ready." if result.get("ready") else "A1 Copilot is partially available."
        if capability == "armsoft.sync_status":
            publication = result.get("latest_publication")
            return (
                "The latest reconciled Armsoft publication is available."
                if isinstance(publication, dict)
                else "No reconciled Armsoft publication is available."
            )
        if capability == "armsoft.supplier_balances":
            records = result.get("records")
            count = len(records) if isinstance(records, list) else 0
            return f"Loaded {count} supplier payable balance record(s)."
        if capability in {"armsoft.trace_supplier", "armsoft.trace_document"}:
            records = result.get("records")
            count = len(records) if isinstance(records, list) else 0
            return f"Loaded {count} exact Armsoft source record(s)."
        if capability == "armsoft.reconcile":
            return (
                "All Armsoft reconciliation gates passed."
                if result.get("passed") is True
                else "Armsoft reconciliation has blocking differences."
            )
        if capability == "armsoft.unmapped_records":
            issues = result.get("issues")
            count = len(issues) if isinstance(issues, list) else 0
            return f"Loaded {count} unmapped or quarantined record(s)."
        if capability == "task.armsoft_sync":
            return (
                "The read-only Armsoft synchronization was queued."
                if result.get("queued") is True
                else "The Armsoft synchronization request was not queued."
            )
        raise ContractError("copilot display formatter is unavailable")

    def _execute(
        self,
        *,
        capability: str,
        payload: dict[str, Any],
        actor_id: int,
        company_id: int,
        role: str,
    ) -> dict[str, Any]:
        if capability == "copilot.status":
            if payload:
                raise ContractError("copilot status payload must be empty")
            return {
                "ready": bool(self.legal.available or self.armsoft.available),
                "legal_available": bool(self.legal.available),
                "legal_mode": self.policy.legal_rag_mode,
                "armsoft_available": bool(self.armsoft.available),
                "model_required": False,
                "model_used": False,
                "semantic_available": bool(getattr(self.legal, "semantic_available", False)),
                "semantic_mode": self.policy.legal_semantic_mode,
                "semantic_model": getattr(self.legal, "semantic_model_identity", {}),
                "external_channels": sorted(self.policy.enabled_channels - {"odoo"}),
            }
        if capability == "legal.answer":
            result = self.legal.answer(self._legal_payload(payload))
            citations = result.get("citations")
            if not result.get("refusal") and (not isinstance(citations, list) or not citations):
                raise ContractError("legal answer has no citations")
            return result
        if capability.startswith("armsoft."):
            action, armsoft_payload = self._armsoft_payload(capability, payload)
            return self.armsoft.call(
                action,
                armsoft_payload,
                actor_id=actor_id,
                company_id=company_id,
            )
        if capability == "task.armsoft_sync":
            if set(payload) != {"confirm", "idempotency_key"} or payload["confirm"] is not True:
                raise ContractError("Armsoft sync task requires explicit confirmation")
            return self.armsoft.call(
                "sync_now",
                {
                    "confirm": True,
                    "idempotency_key": _safe_key(payload["idempotency_key"], "idempotency key"),
                },
                actor_id=actor_id,
                company_id=company_id,
            )
        raise ContractError("copilot capability is outside the allowlist")

    def handle(
        self,
        *,
        request_id: str,
        actor_id: int,
        company_id: int,
        role: str,
        channel: str,
        capability: str,
        payload: dict[str, Any],
        peer_uid: int | None,
    ) -> dict[str, Any]:
        request = {
            "request_id": request_id,
            "actor_id": actor_id,
            "company_id": company_id,
            "role": role,
            "channel": channel,
            "capability": capability,
            "payload": payload,
        }
        request_hash = digest(request)
        try:
            if not SAFE_KEY.fullmatch(request_id):
                raise ContractError("copilot request identity is invalid")
            if capability not in READ_CAPABILITIES | {"task.armsoft_sync"}:
                raise ContractError("copilot capability is outside the allowlist")
            self.policy.authorize(
                actor_id=actor_id,
                company_id=company_id,
                role=role,
                channel=channel,
                peer_uid=peer_uid,
            )
            if capability in OWNER_CAPABILITIES and role != "owner":
                raise AuthorizationError("copilot capability requires owner access")
            if not isinstance(payload, dict):
                raise ContractError("copilot payload must be an object")
            self._external_content_guard(channel, payload)
            if capability == "legal.answer" and channel != "odoo" and self.policy.legal_rag_mode != "production":
                raise AuthorizationError("evaluation legal RAG is blocked on external channels")
            provider_result = self._execute(
                capability=capability,
                payload=payload,
                actor_id=actor_id,
                company_id=company_id,
                role=role,
            )
            retrieval = provider_result.get("retrieval")
            model_used = bool(isinstance(retrieval, dict) and retrieval.get("semantic_used") is True)
            result = {
                "schema_version": 1,
                "capability": capability,
                "model_used": model_used,
                "display_text": self._display(capability, provider_result),
                "citations": provider_result.get("citations", []),
                "data": provider_result,
            }
            if len(canonical_json(result)) > MAX_RESPONSE_BYTES:
                raise ContractError("copilot result exceeds the response bound")
            self.audit.append(
                AuditEvent(
                    request_id=request_id,
                    actor_id=actor_id,
                    company_id=company_id,
                    channel=channel,
                    capability=capability,
                    outcome="allowed",
                    request_sha256=request_hash,
                    result_sha256=digest(result),
                )
            )
            return result
        except Exception as exc:
            self.audit.append(
                AuditEvent(
                    request_id=request_id if isinstance(request_id, str) else "invalid",
                    actor_id=actor_id if isinstance(actor_id, int) else 0,
                    company_id=company_id if isinstance(company_id, int) else 0,
                    channel=channel if isinstance(channel, str) else "invalid",
                    capability=capability if isinstance(capability, str) else "invalid",
                    outcome="denied",
                    request_sha256=request_hash,
                    reason_code=type(exc).__name__,
                )
            )
            raise
