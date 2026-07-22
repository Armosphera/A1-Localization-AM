"""Governed WhatsApp Cloud API bridge for A1 Suite."""

__version__ = "0.3.0"

from .contracts import DeliveryStatus, Identity, InboundMessage, UnsupportedMessage, WebhookBatch
from .registry import IdentityRegistry, RegistryError, load_registry
from .webhook import WebhookError, parse_webhook, verify_challenge, verify_signature

__all__ = [
    "DeliveryStatus",
    "Identity",
    "IdentityRegistry",
    "InboundMessage",
    "RegistryError",
    "UnsupportedMessage",
    "WebhookBatch",
    "WebhookError",
    "load_registry",
    "parse_webhook",
    "verify_challenge",
    "verify_signature",
    "__version__",
]
