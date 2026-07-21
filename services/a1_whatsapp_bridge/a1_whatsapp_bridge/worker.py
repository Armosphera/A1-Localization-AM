"""Model-off worker joining the verified inbox to the governed A1 Agent."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Protocol

from a1_agent import A1Agent, AgentContext

from .activation import Activation
from .registry import IdentityRegistry
from .sender import CloudAPISender, DeliveryUnknownError, PermanentSendError, RetryableSendError
from .store import ClaimedMessage, InboxStore, StoreError

MAX_PROCESSING_ATTEMPTS = 3
MAX_SEND_ATTEMPTS = 5


class AgentLike(Protocol):
    def handle(self, message: str, *, context: AgentContext, locale: str | None = None): ...  # noqa: ANN201


class SenderLike(Protocol):
    def send_text(self, recipient_wa_id: str, text: str): ...  # noqa: ANN201


@dataclass(frozen=True)
class WorkerResult:
    action: str
    message_id: str | None = None


def _identity_is_current(message: ClaimedMessage, registry: IdentityRegistry, activation: Activation) -> bool:
    identity = registry.identity_for(message.sender_wa_id)
    return bool(
        identity
        and registry.sha256 == message.registry_sha256 == activation.identity_registry_sha256
        and registry.phone_number_id == message.phone_number_id == activation.phone_number_id
        and identity.actor_id == message.actor_id
        and identity.company_id == message.company_id
        and identity.role == message.role
        and identity.locale == message.locale
    )


class BridgeWorker:
    def __init__(
        self,
        *,
        store: InboxStore,
        registry: IdentityRegistry,
        activation: Activation,
        agent: AgentLike,
        sender: SenderLike,
    ) -> None:
        if not activation.production_enabled:
            raise StoreError("WhatsApp worker requires production activation")
        self.store = store
        self.registry = registry
        self.activation = activation
        self.agent = agent
        self.sender = sender

    @staticmethod
    def _processing_backoff(attempt: int) -> int:
        return min(900, 30 * (2 ** max(0, attempt - 1)))

    def _prepare_one(self, now: int) -> WorkerResult | None:
        claimed = self.store.claim_message(now=now)
        if claimed is None:
            return None
        if not _identity_is_current(claimed, self.registry, self.activation):
            self.store.mark_failed(
                claimed.message_id,
                claimed.lease_token,
                error_code="identity_revoked_or_changed",
                now=now,
            )
            return WorkerResult("failed_identity", claimed.message_id)

        try:
            response = self.agent.handle(
                claimed.body,
                context=AgentContext(
                    actor_id=claimed.actor_id,
                    company_id=claimed.company_id,
                    role=claimed.role,
                    channel="whatsapp",
                ),
                locale=None if claimed.locale == "auto" else claimed.locale,
            )
        except Exception:
            if claimed.attempt_count < MAX_PROCESSING_ATTEMPTS:
                self.store.schedule_retry(
                    claimed.message_id,
                    claimed.lease_token,
                    error_code="agent_unclassified_failure",
                    retry_at=now + self._processing_backoff(claimed.attempt_count),
                    now=now,
                )
                return WorkerResult("processing_retry", claimed.message_id)
            self.store.mark_failed(
                claimed.message_id,
                claimed.lease_token,
                error_code="agent_failure_exhausted",
                now=now,
            )
            return WorkerResult("failed_agent", claimed.message_id)
        if response.model_used:
            self.store.mark_failed(
                claimed.message_id,
                claimed.lease_token,
                error_code="model_use_forbidden",
                now=now,
            )
            return WorkerResult("failed_model_use", claimed.message_id)
        error_code = response.error.get("code") if isinstance(response.error, dict) else None
        if error_code == "GatewayUnavailable" and claimed.attempt_count < MAX_PROCESSING_ATTEMPTS:
            self.store.schedule_retry(
                claimed.message_id,
                claimed.lease_token,
                error_code="gateway_unavailable",
                retry_at=now + self._processing_backoff(claimed.attempt_count),
                now=now,
            )
            return WorkerResult("processing_retry", claimed.message_id)

        display_text = (response.display_text or response.summary).strip()
        if not display_text or len(display_text) > 4_096:
            self.store.mark_failed(
                claimed.message_id,
                claimed.lease_token,
                error_code="agent_response_invalid",
                now=now,
            )
            return WorkerResult("failed_response", claimed.message_id)
        self.store.save_response(
            claimed,
            display_text,
            expires_at=claimed.payload_expires_at,
            now=now,
        )
        return WorkerResult("response_ready", claimed.message_id)

    def _send_one(self, now: int) -> WorkerResult | None:
        response = self.store.claim_response(now=now)
        if response is None:
            return None
        try:
            result = self.sender.send_text(response.sender_wa_id, response.response_body)
        except RetryableSendError as exc:
            if response.send_attempt_count >= MAX_SEND_ATTEMPTS:
                self.store.mark_failed(
                    response.message_id,
                    response.lease_token,
                    error_code="provider_retry_exhausted",
                    now=now,
                )
                return WorkerResult("failed_send_retries", response.message_id)
            self.store.schedule_retry(
                response.message_id,
                response.lease_token,
                error_code=exc.code,
                retry_at=now + exc.retry_after,
                now=now,
            )
            return WorkerResult("send_retry", response.message_id)
        except PermanentSendError as exc:
            self.store.mark_failed(
                response.message_id,
                response.lease_token,
                error_code=exc.code,
                now=now,
            )
            return WorkerResult("failed_send", response.message_id)
        except DeliveryUnknownError as exc:
            self.store.mark_delivery_unknown(response, error_code=exc.code, now=now)
            return WorkerResult("delivery_unknown", response.message_id)
        except Exception:
            self.store.mark_delivery_unknown(
                response,
                error_code="provider_unclassified_uncertain",
                now=now,
            )
            return WorkerResult("delivery_unknown", response.message_id)
        self.store.mark_sent(response, result.provider_message_id, now=now)
        return WorkerResult("sent", response.message_id)

    def run_once(self, *, now: int | None = None) -> tuple[WorkerResult, ...]:
        timestamp = int(now if now is not None else time.time())
        self.store.purge_expired(now=timestamp)
        results: list[WorkerResult] = []
        prepared = self._prepare_one(timestamp)
        if prepared is not None:
            results.append(prepared)
        sent = self._send_one(timestamp)
        if sent is not None:
            results.append(sent)
        if not results:
            results.append(WorkerResult("idle"))
        return tuple(results)


def build_worker(
    *,
    store: InboxStore,
    registry: IdentityRegistry,
    activation: Activation,
    gateway_socket,
    access_token: str,
) -> BridgeWorker:
    from a1_agent.gateway_client import GatewayClient

    return BridgeWorker(
        store=store,
        registry=registry,
        activation=activation,
        agent=A1Agent(GatewayClient(socket_path=gateway_socket)),
        sender=CloudAPISender(
            phone_number_id=registry.phone_number_id,
            access_token=access_token,
        ),
    )
