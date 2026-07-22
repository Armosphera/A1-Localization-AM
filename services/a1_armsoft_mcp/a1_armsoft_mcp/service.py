"""Bounded owner API over curated mirror projections and enqueue-only sync requests."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from a1_armsoft_mirror import (
    HybridTraceProjectionRepository,
    HybridTracePublicationRepository,
    MirrorRepository,
    OnlineApplicationQueueRepository,
    OnlineApplicationRepository,
)
from a1_armsoft_mirror.canonical import digest
from a1_armsoft_mirror.source_modes import (
    CAPABILITY_BY_MODE,
    DATABASE_MIRROR,
)
from a1_armsoft_mirror.source_modes import (
    source_mode_status as source_mode_capability_status,
)

from .errors import RequestDenied
from .labels import DisplayLabelCatalog
from .policy import RuntimePolicy

SAFE_REQUEST = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")


class ArmsoftMirrorService:
    def __init__(
        self,
        *,
        policy: RuntimePolicy,
        repository: MirrorRepository | None = None,
        online_application_repository: OnlineApplicationRepository | None = None,
        online_application_queue_repository: OnlineApplicationQueueRepository | None = None,
        hybrid_trace_repository: HybridTraceProjectionRepository | None = None,
        hybrid_publication_repository: HybridTracePublicationRepository | None = None,
        labels: DisplayLabelCatalog | None = None,
    ) -> None:
        self.policy = policy
        self.repository = repository or MirrorRepository(policy.mirror_database, create=False)
        self.online_application_repository = (
            online_application_repository
            if online_application_repository is not None
            else (
                OnlineApplicationRepository(policy.online_application_database, create=False)
                if policy.online_application_database is not None
                else None
            )
        )
        self.online_application_queue_repository = (
            online_application_queue_repository
            if online_application_queue_repository is not None
            else (
                OnlineApplicationQueueRepository(policy.online_application_queue_database, create=False)
                if policy.online_application_queue_database is not None
                else None
            )
        )
        self.hybrid_trace_repository = (
            hybrid_trace_repository
            if hybrid_trace_repository is not None
            else (
                HybridTraceProjectionRepository(policy.hybrid_trace_database, create=False)
                if policy.hybrid_trace_database is not None
                else None
            )
        )
        self.hybrid_publication_repository = (
            hybrid_publication_repository
            if hybrid_publication_repository is not None
            else (
                HybridTracePublicationRepository(policy.hybrid_publication_database, create=False)
                if policy.hybrid_publication_database is not None
                else None
            )
        )
        self.labels = labels or (
            DisplayLabelCatalog.load(policy.display_labels_file, profile_id=policy.profile_id)
            if policy.display_labels_file is not None
            else DisplayLabelCatalog.empty(policy.profile_id)
        )

    def _call(self, tool: str, request: dict[str, Any], callback: Callable[[], dict[str, Any]]) -> dict[str, Any]:
        request_hash = digest(request)
        try:
            self.policy.authorize(tool)
            result = callback()
            result_ids = self._result_ids(result)
            self.repository.audit(
                profile_id=self.policy.profile_id,
                actor=self.policy.actor,
                action=tool,
                outcome="allowed",
                request_sha256=request_hash,
                result_ids=result_ids,
            )
            return {"schema_version": 1, "tool": tool, "profile_id": self.policy.profile_id, **result}
        except Exception as exc:
            self.repository.audit(
                profile_id=self.policy.profile_id,
                actor=self.policy.actor,
                action=tool,
                outcome="denied",
                request_sha256=request_hash,
                reason_code=type(exc).__name__,
            )
            raise

    def sync_status(self) -> dict[str, Any]:
        tool = "a1.armsoft.sync_status"

        def execute() -> dict[str, Any]:
            result = self.repository.status(self.policy.profile_id)
            result["online_application_staging"] = (
                self.online_application_repository.latest_cycle(self.policy.profile_id)
                if self.online_application_repository is not None
                else None
            )
            result["online_application_queue"] = (
                dict(self.online_application_queue_repository.status(profile_id=self.policy.profile_id))
                if self.online_application_queue_repository is not None
                else None
            )
            result["hybrid_trace_projection"] = (
                self.hybrid_trace_repository.status(self.policy.profile_id)
                if self.hybrid_trace_repository is not None
                else None
            )
            result["hybrid_trace_publication"] = (
                self.hybrid_publication_repository.status(self.policy.profile_id)
                if self.hybrid_publication_repository is not None
                else None
            )
            return result

        return self._call(tool, {}, execute)

    def source_mode_status(self) -> dict[str, Any]:
        tool = "a1.armsoft.source_mode_status"

        def execute() -> dict[str, Any]:
            mirror_status = self.repository.status(self.policy.profile_id)
            status = source_mode_capability_status()
            modes = []
            for item in status["modes"]:
                mode = str(item["mode"])
                modes.append(
                    {
                        **item,
                        "configured": mode == DATABASE_MIRROR,
                        "requestable": mode != DATABASE_MIRROR,
                    }
                )
            return {
                **status,
                "available": True,
                "modes": modes,
                "configured_mode": DATABASE_MIRROR,
                "configured_mode_evidence": "local_mirror_gateway",
                "configured_mode_has_publication": mirror_status["latest_publication"] is not None,
                "latest_request": self.repository.source_mode_request(self.policy.profile_id),
                "request_available": True,
                "request_changes_configuration": False,
                "request_stores_credentials": False,
                "request_activates_connector": False,
            }

        return self._call(tool, {}, execute)

    def request_source_mode(
        self,
        *,
        confirm: bool,
        mode: str,
        idempotency_key: str,
    ) -> dict[str, Any]:
        tool = "a1.armsoft.request_source_mode"
        request = {
            "confirm": confirm,
            "mode": mode,
            "idempotency_key": idempotency_key,
        }
        request_hash = digest(request)
        try:
            self.policy.authorize(tool)
            if confirm is not True:
                raise RequestDenied("Armsoft source-mode request requires explicit confirmation")
            if mode not in CAPABILITY_BY_MODE:
                raise RequestDenied("Armsoft source mode is outside the product allowlist")
            if mode == DATABASE_MIRROR:
                raise RequestDenied("Armsoft source mode is already configured for this gateway")
            if not isinstance(idempotency_key, str) or not SAFE_REQUEST.fullmatch(idempotency_key):
                raise RequestDenied("Armsoft source-mode idempotency key is invalid")
            request_id = f"mode-request-{digest({'profile_id': self.policy.profile_id, 'idempotency_key': idempotency_key})[:48]}"
            existing = self.repository.source_mode_request(
                self.policy.profile_id,
                request_id=request_id,
            )
            if existing is not None:
                if existing["requested_mode"] != mode:
                    raise RequestDenied("Armsoft source-mode idempotency key was reused for another mode")
                self.repository.audit(
                    profile_id=self.policy.profile_id,
                    actor=self.policy.actor,
                    action="a1.armsoft.request_source_mode.replay",
                    outcome="allowed",
                    request_sha256=request_hash,
                    result_ids=(request_id,),
                )
                return {
                    "schema_version": 1,
                    "tool": tool,
                    "profile_id": self.policy.profile_id,
                    **existing,
                    "created": False,
                    "configuration_changed": False,
                    "credential_stored": False,
                    "automatic_switch": False,
                    "next_gate": "OWNER_OPERATOR_PROFILE_AND_CERTIFICATION",
                }
            self.repository.audit(
                profile_id=self.policy.profile_id,
                actor=self.policy.actor,
                action=tool,
                outcome="allowed",
                request_sha256=request_hash,
                result_ids=(request_id, f"mode:{mode}"),
            )
            stored = self.repository.source_mode_request(
                self.policy.profile_id,
                request_id=request_id,
            )
            if stored is None:
                raise RequestDenied("Armsoft source-mode request was not persisted")
            return {
                "schema_version": 1,
                "tool": tool,
                "profile_id": self.policy.profile_id,
                **stored,
                "created": True,
                "configuration_changed": False,
                "credential_stored": False,
                "automatic_switch": False,
                "next_gate": "OWNER_OPERATOR_PROFILE_AND_CERTIFICATION",
            }
        except Exception as exc:
            self.repository.audit(
                profile_id=self.policy.profile_id,
                actor=self.policy.actor,
                action=tool,
                outcome="denied",
                request_sha256=request_hash,
                reason_code=type(exc).__name__,
            )
            raise

    def sync_now(self, *, confirm: bool, idempotency_key: str) -> dict[str, Any]:
        tool = "a1.armsoft.sync_now"
        request = {"confirm": confirm, "idempotency_key": idempotency_key}
        request_hash = digest(request)
        try:
            self.policy.authorize(tool)
            if confirm is not True:
                raise RequestDenied("Armsoft sync_now requires explicit confirmation")
            if not isinstance(idempotency_key, str) or not SAFE_REQUEST.fullmatch(idempotency_key):
                raise RequestDenied("Armsoft sync_now idempotency key is invalid")
            request_id, created = self.repository.enqueue_sync_audited(
                profile_id=self.policy.profile_id,
                actor=self.policy.actor,
                idempotency_key=idempotency_key,
                action=tool,
                request_sha256=request_hash,
            )
            return {
                "schema_version": 1,
                "tool": tool,
                "profile_id": self.policy.profile_id,
                "request_id": request_id,
                "queued": True,
                "created": created,
                "bulk_fetch_started_inline": False,
                "approval_performed": False,
            }
        except Exception as exc:
            self.repository.audit(
                profile_id=self.policy.profile_id,
                actor=self.policy.actor,
                action=tool,
                outcome="denied",
                request_sha256=request_hash,
                reason_code=type(exc).__name__,
            )
            raise

    def trace_document(
        self,
        *,
        document_number: str | None = None,
        source_isn: str | None = None,
        limit: int = 200,
        locale: str | None = None,
    ) -> dict[str, Any]:
        tool = "a1.armsoft.trace_document"
        def execute() -> dict[str, Any]:
            result = self.repository.trace_document(
                self.policy.profile_id,
                document_number,
                source_isn=source_isn,
                limit=limit,
            )
            selected_isn = source_isn
            if selected_isn is None:
                document_isns = {
                    item["payload"].get("source_isn")
                    for item in result["records"]
                    if item.get("entity_type") == "document"
                    and isinstance(item.get("payload", {}).get("source_isn"), str)
                }
                if len(document_isns) == 1:
                    selected_isn = document_isns.pop()
            result["hybrid_trace"] = (
                self.hybrid_trace_repository.trace_document(
                    self.policy.profile_id,
                    document_isn=selected_isn,
                )
                if self.hybrid_trace_repository is not None and selected_isn is not None
                else None
            )
            result["hybrid_trace_publication"] = (
                self.hybrid_publication_repository.trace_document(
                    self.policy.profile_id,
                    document_isn=selected_isn,
                )
                if self.hybrid_publication_repository is not None and selected_isn is not None
                else None
            )
            return self.labels.enrich(result, locale=locale)

        return self._call(
            tool,
            {
                "document_number": document_number,
                "source_isn": source_isn,
                "limit": limit,
                "locale": locale,
            },
            execute,
        )

    def reconcile(self, *, run_id: str | None = None) -> dict[str, Any]:
        tool = "a1.armsoft.reconcile"

        def execute() -> dict[str, Any]:
            selected = run_id
            if selected is None:
                status = self.repository.status(self.policy.profile_id)
                latest = status.get("latest_run")
                selected = str(latest["run_id"]) if latest else None
            if selected is None or not isinstance(selected, str) or not SAFE_REQUEST.fullmatch(selected):
                raise RequestDenied("Armsoft reconciliation requires a valid run identity")
            run = self.repository.run(selected, profile_id=self.policy.profile_id)
            if run is None:
                raise RequestDenied("Armsoft reconciliation run is outside the authorized profile")
            results = self.repository.reconciliations(selected)
            if not results:
                raise RequestDenied("Armsoft run has no reconciliation evidence")
            return {
                "run_id": selected,
                "passed": all(item["passed"] for item in results),
                "results": results,
            }

        return self._call(tool, {"run_id": run_id}, execute)

    def unmapped_records(self, *, limit: int = 200) -> dict[str, Any]:
        tool = "a1.armsoft.unmapped_records"

        def execute() -> dict[str, Any]:
            result = self.repository.unmapped_records(self.policy.profile_id, limit=limit)
            result["online_application_staging"] = (
                self.online_application_repository.unmapped_records(
                    self.policy.profile_id,
                    limit=limit,
                )
                if self.online_application_repository is not None
                else None
            )
            result["hybrid_trace_projection"] = (
                self.hybrid_trace_repository.unmapped_records(self.policy.profile_id, limit=limit)
                if self.hybrid_trace_repository is not None
                else None
            )
            return result

        return self._call(
            tool,
            {"limit": limit},
            execute,
        )

    def supplier_balances(
        self,
        *,
        partner_key: str | None = None,
        limit: int = 200,
        locale: str | None = None,
    ) -> dict[str, Any]:
        tool = "a1.armsoft.supplier_balances"
        return self._call(
            tool,
            {"partner_key": partner_key, "limit": limit, "locale": locale},
            lambda: self.labels.enrich(
                {
                    "records": self.repository.supplier_balances(
                    self.policy.profile_id, partner_key=partner_key, limit=limit
                    )
                },
                locale=locale,
            ),
        )

    def trace_supplier(
        self,
        *,
        partner_key: str,
        balance_key: str | None = None,
        limit: int = 200,
        locale: str | None = None,
    ) -> dict[str, Any]:
        tool = "a1.armsoft.trace_supplier"
        return self._call(
            tool,
            {
                "partner_key": partner_key,
                "balance_key": balance_key,
                "limit": limit,
                "locale": locale,
            },
            lambda: self.labels.enrich(
                self.repository.trace_supplier(
                    self.policy.profile_id,
                    partner_key,
                    balance_key=balance_key,
                    limit=limit,
                ),
                locale=locale,
            ),
        )

    @staticmethod
    def _result_ids(result: dict[str, Any]) -> tuple[str, ...]:
        values = []
        for key in ("request_id", "run_id"):
            value = result.get(key)
            if isinstance(value, str):
                values.append(value)
        publication = result.get("latest_publication")
        if isinstance(publication, dict) and isinstance(publication.get("run_id"), str):
            values.append(publication["run_id"])
        online_staging = result.get("online_application_staging")
        if isinstance(online_staging, dict) and isinstance(online_staging.get("cycle_id"), str):
            values.append(online_staging["cycle_id"])
        hybrid_trace = result.get("hybrid_trace_projection") or result.get("hybrid_trace")
        if isinstance(hybrid_trace, dict):
            candidate_id = hybrid_trace.get("candidate_id")
            latest_candidate = hybrid_trace.get("latest_candidate")
            if not isinstance(candidate_id, str) and isinstance(latest_candidate, dict):
                candidate_id = latest_candidate.get("candidate_id")
            if isinstance(candidate_id, str):
                values.append(candidate_id)
        hybrid_publication = result.get("hybrid_trace_publication")
        if isinstance(hybrid_publication, dict):
            publication_id = hybrid_publication.get("publication_id")
            latest_publication = hybrid_publication.get("latest_publication")
            if not isinstance(publication_id, str) and isinstance(latest_publication, dict):
                publication_id = latest_publication.get("publication_id")
            if isinstance(publication_id, str):
                values.append(publication_id)
        return tuple(values[:20])
