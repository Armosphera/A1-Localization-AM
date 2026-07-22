"""Connector and evidence-format version identities."""

__version__ = "0.11.0"
LINUX_CERTIFICATION_VERSION = "0.6.0"
SUPPORTED_INBOX_CONNECTOR_VERSIONS = frozenset({"0.1.0", "0.2.0", "0.3.0", "0.5.0", "0.6.0", "0.8.0", __version__})

__all__ = [
    "LINUX_CERTIFICATION_VERSION",
    "SUPPORTED_INBOX_CONNECTOR_VERSIONS",
    "__version__",
]
