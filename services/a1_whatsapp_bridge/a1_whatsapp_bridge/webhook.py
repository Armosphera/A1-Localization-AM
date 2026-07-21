"""Raw-signature verification and strict WhatsApp webhook normalization."""

from __future__ import annotations

import hashlib
import hmac
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .contracts import DeliveryStatus, InboundMessage, UnsupportedMessage, WebhookBatch
from .strict import StrictJSONError, strict_json_loads

MAX_WEBHOOK_BYTES = 256 * 1024
MAX_ENTRIES = 20
MAX_CHANGES = 40
MAX_MESSAGES = 100
MAX_STATUSES = 200
SIGNATURE = re.compile(r"sha256=([0-9a-f]{64})\Z")


class WebhookError(ValueError):
    """A webhook is unsigned, malformed, ambiguous, or outside this profile."""


@dataclass(frozen=True)
class ChallengeResponse:
    accepted: bool
    body: str


def verify_challenge(query: Mapping[str, str], verify_token: str) -> ChallengeResponse:
    if not isinstance(verify_token, str) or not verify_token or len(verify_token) > 512:
        raise WebhookError("WhatsApp verify token is invalid")
    mode = query.get("hub.mode")
    supplied = query.get("hub.verify_token")
    challenge = query.get("hub.challenge")
    if mode != "subscribe" or not isinstance(challenge, str) or not 1 <= len(challenge) <= 512:
        return ChallengeResponse(False, "verification request is invalid")
    if not isinstance(supplied, str) or not hmac.compare_digest(supplied, verify_token):
        return ChallengeResponse(False, "verification token mismatch")
    return ChallengeResponse(True, challenge)


def verify_signature(body: bytes, signature_header: str, app_secret: bytes) -> None:
    if not isinstance(body, bytes) or not body or len(body) > MAX_WEBHOOK_BYTES:
        raise WebhookError("WhatsApp webhook body is empty or too large")
    if not isinstance(app_secret, bytes) or not 16 <= len(app_secret) <= 16_384:
        raise WebhookError("WhatsApp app secret is invalid")
    if not isinstance(signature_header, str):
        raise WebhookError("WhatsApp webhook signature is missing")
    match = SIGNATURE.fullmatch(signature_header.strip())
    if match is None:
        raise WebhookError("WhatsApp webhook signature format is invalid")
    expected = hmac.new(app_secret, body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(match.group(1), expected):
        raise WebhookError("WhatsApp webhook signature does not match")


def _bounded_list(value: Any, *, label: str, maximum: int) -> list[Any]:
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > maximum:
        raise WebhookError(f"{label} must be a bounded list")
    return value


def _provider_string(value: Any, *, label: str, maximum: int = 256) -> str:
    if not isinstance(value, str) or not value or "\x00" in value or len(value) > maximum:
        raise WebhookError(f"{label} is invalid")
    return value


def _timestamp(value: Any, *, label: str) -> int:
    text = _provider_string(value, label=label, maximum=10)
    if not text.isdigit() or not 1 <= int(text) <= 9_999_999_999:
        raise WebhookError(f"{label} is invalid")
    return int(text)


def _unsupported(message: dict[str, Any], reason: str) -> UnsupportedMessage:
    message_id = _provider_string(message.get("id"), label="message.id")
    sender = _provider_string(message.get("from"), label="message.from", maximum=20)
    message_type = message.get("type")
    if not isinstance(message_type, str) or re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", message_type) is None:
        message_type = "unknown"
    try:
        return UnsupportedMessage(message_id, sender, message_type, reason)
    except ValueError as exc:
        raise WebhookError(str(exc)) from exc


def parse_webhook(body: bytes, *, business_account_id: str, phone_number_id: str) -> WebhookBatch:
    if not isinstance(body, bytes) or not body or len(body) > MAX_WEBHOOK_BYTES:
        raise WebhookError("WhatsApp webhook body is empty or too large")
    try:
        root = strict_json_loads(body)
    except StrictJSONError as exc:
        raise WebhookError(str(exc)) from exc
    if not isinstance(root, dict) or root.get("object") != "whatsapp_business_account":
        raise WebhookError("WhatsApp webhook object is invalid")

    messages: dict[str, InboundMessage] = {}
    statuses: dict[tuple[str, str, int], DeliveryStatus] = {}
    unsupported: dict[tuple[str, str], UnsupportedMessage] = {}
    entries = _bounded_list(root.get("entry"), label="entry", maximum=MAX_ENTRIES)
    for entry in entries:
        if not isinstance(entry, dict):
            raise WebhookError("WhatsApp entry is invalid")
        entry_id = _provider_string(entry.get("id"), label="entry.id", maximum=32)
        changes = _bounded_list(entry.get("changes"), label="entry.changes", maximum=MAX_CHANGES)
        for change in changes:
            if not isinstance(change, dict) or change.get("field") != "messages":
                continue
            value = change.get("value")
            if not isinstance(value, dict):
                raise WebhookError("WhatsApp messages value is invalid")
            metadata = value.get("metadata")
            if not isinstance(metadata, dict):
                raise WebhookError("WhatsApp messages metadata is invalid")
            change_phone = _provider_string(metadata.get("phone_number_id"), label="metadata.phone_number_id")
            admitted_scope = entry_id == business_account_id and change_phone == phone_number_id

            contacts = _bounded_list(value.get("contacts"), label="contacts", maximum=MAX_MESSAGES)
            contact_ids: set[str] = set()
            for contact in contacts:
                if not isinstance(contact, dict):
                    raise WebhookError("WhatsApp contact is invalid")
                contact_ids.add(_provider_string(contact.get("wa_id"), label="contact.wa_id", maximum=20))

            for raw_message in _bounded_list(value.get("messages"), label="messages", maximum=MAX_MESSAGES):
                if not isinstance(raw_message, dict):
                    raise WebhookError("WhatsApp message is invalid")
                message_id = _provider_string(raw_message.get("id"), label="message.id")
                sender = _provider_string(raw_message.get("from"), label="message.from", maximum=20)
                if not admitted_scope:
                    item = _unsupported(raw_message, "provider_scope_mismatch")
                    unsupported[(item.message_id, item.reason)] = item
                    continue
                if sender not in contact_ids:
                    item = _unsupported(raw_message, "contact_identity_mismatch")
                    unsupported[(item.message_id, item.reason)] = item
                    continue
                if raw_message.get("type") != "text":
                    item = _unsupported(raw_message, "unsupported_message_type")
                    unsupported[(item.message_id, item.reason)] = item
                    continue
                text = raw_message.get("text")
                if not isinstance(text, dict):
                    raise WebhookError("WhatsApp text message is invalid")
                try:
                    item = InboundMessage(
                        message_id=message_id,
                        sender_wa_id=sender,
                        phone_number_id=change_phone,
                        source_timestamp=_timestamp(raw_message.get("timestamp"), label="message.timestamp"),
                        body=text.get("body"),
                    )
                except ValueError as exc:
                    raise WebhookError(str(exc)) from exc
                previous = messages.get(item.message_id)
                if previous is not None and previous != item:
                    raise WebhookError("WhatsApp message identity has conflicting content")
                messages[item.message_id] = item

            if admitted_scope:
                for raw_status in _bounded_list(value.get("statuses"), label="statuses", maximum=MAX_STATUSES):
                    if not isinstance(raw_status, dict):
                        raise WebhookError("WhatsApp delivery status is invalid")
                    try:
                        status = DeliveryStatus(
                            provider_message_id=_provider_string(raw_status.get("id"), label="status.id"),
                            recipient_wa_id=_provider_string(
                                raw_status.get("recipient_id"), label="status.recipient_id", maximum=20
                            ),
                            status=_provider_string(raw_status.get("status"), label="status.status", maximum=64),
                            source_timestamp=_timestamp(raw_status.get("timestamp"), label="status.timestamp"),
                        )
                    except ValueError as exc:
                        raise WebhookError(str(exc)) from exc
                    statuses[(status.provider_message_id, status.status, status.source_timestamp)] = status

    return WebhookBatch(
        payload_sha256=hashlib.sha256(body).hexdigest(),
        byte_count=len(body),
        messages=tuple(messages.values()),
        statuses=tuple(statuses.values()),
        unsupported=tuple(unsupported.values()),
    )
