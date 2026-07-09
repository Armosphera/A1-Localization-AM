"""A1 Legacy ERP supervised discovery helpers."""

from .html_probe import discover_html, DiscoveryParser
from .redaction import redact_value, redact_object, stable_hash

__all__ = ["discover_html", "DiscoveryParser", "redact_value", "redact_object", "stable_hash"]
