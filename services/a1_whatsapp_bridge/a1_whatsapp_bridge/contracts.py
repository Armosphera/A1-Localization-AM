"""Typed, bounded contracts for verified WhatsApp webhook data."""

from __future__ import annotations

import re
from dataclasses import dataclass

WA_ID = re.compile(r"[0-9]{5,20}\Z")
PROVIDER_ID = re.compile(r"[0-9]{5,32}\Z")
MESSAGE_ID = re.compile(r"[A-Za-z0-9._:=+/-]{1,256}\Z")
STATUS_TOKEN = re.compile(r"[a-z][a-z0-9_-]{0,63}\Z")
LOCALES = frozenset({"auto", "hy_AM", "ru_RU", "en_US", "ar"})
ROLES = frozenset({"viewer", "owner"})
MAX_TEXT_CHARS = 4_096


def _positive_int(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{label} must be a positive integer")
    return value


@dataclass(frozen=True)
class Identity:
    """A verified WhatsApp sender mapped to an existing A1 identity."""

    wa_id: str
    actor_id: int
    company_id: int
    role: str = "viewer"
    locale: str = "auto"

    def __post_init__(self) -> None:
        if not isinstance(self.wa_id, str) or WA_ID.fullmatch(self.wa_id) is None:
            raise ValueError("WhatsApp sender identity is invalid")
        _positive_int(self.actor_id, "actor_id")
        _positive_int(self.company_id, "company_id")
        if self.role not in ROLES:
            raise ValueError("WhatsApp role must be viewer or owner")
        if self.locale not in LOCALES:
            raise ValueError("WhatsApp locale is unsupported")


@dataclass(frozen=True)
class InboundMessage:
    """One exact text message extracted from a signed webhook."""

    message_id: str
    sender_wa_id: str
    phone_number_id: str
    source_timestamp: int
    body: str

    def __post_init__(self) -> None:
        if not isinstance(self.message_id, str) or MESSAGE_ID.fullmatch(self.message_id) is None:
            raise ValueError("WhatsApp message identity is invalid")
        if not isinstance(self.sender_wa_id, str) or WA_ID.fullmatch(self.sender_wa_id) is None:
            raise ValueError("WhatsApp message sender is invalid")
        if not isinstance(self.phone_number_id, str) or PROVIDER_ID.fullmatch(self.phone_number_id) is None:
            raise ValueError("WhatsApp phone number identity is invalid")
        _positive_int(self.source_timestamp, "source_timestamp")
        if (
            not isinstance(self.body, str)
            or not self.body.strip()
            or "\x00" in self.body
            or len(self.body) > MAX_TEXT_CHARS
        ):
            raise ValueError("WhatsApp text body is empty, invalid, or too large")


@dataclass(frozen=True)
class DeliveryStatus:
    """A bounded delivery-status event for one provider message."""

    provider_message_id: str
    recipient_wa_id: str
    status: str
    source_timestamp: int

    def __post_init__(self) -> None:
        if not isinstance(self.provider_message_id, str) or MESSAGE_ID.fullmatch(self.provider_message_id) is None:
            raise ValueError("WhatsApp status message identity is invalid")
        if not isinstance(self.recipient_wa_id, str) or WA_ID.fullmatch(self.recipient_wa_id) is None:
            raise ValueError("WhatsApp status recipient is invalid")
        if not isinstance(self.status, str) or STATUS_TOKEN.fullmatch(self.status) is None:
            raise ValueError("WhatsApp delivery status is invalid")
        _positive_int(self.source_timestamp, "source_timestamp")


@dataclass(frozen=True)
class UnsupportedMessage:
    """Value-free evidence that a signed message was not admitted."""

    message_id: str
    sender_wa_id: str
    message_type: str
    reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.message_id, str) or MESSAGE_ID.fullmatch(self.message_id) is None:
            raise ValueError("Unsupported WhatsApp message identity is invalid")
        if not isinstance(self.sender_wa_id, str) or WA_ID.fullmatch(self.sender_wa_id) is None:
            raise ValueError("Unsupported WhatsApp sender is invalid")
        if not isinstance(self.message_type, str) or STATUS_TOKEN.fullmatch(self.message_type) is None:
            raise ValueError("Unsupported WhatsApp message type is invalid")
        if not isinstance(self.reason, str) or STATUS_TOKEN.fullmatch(self.reason) is None:
            raise ValueError("Unsupported WhatsApp reason is invalid")


@dataclass(frozen=True)
class WebhookBatch:
    """Normalized result of one verified, bounded webhook payload."""

    payload_sha256: str
    byte_count: int
    messages: tuple[InboundMessage, ...]
    statuses: tuple[DeliveryStatus, ...]
    unsupported: tuple[UnsupportedMessage, ...]
