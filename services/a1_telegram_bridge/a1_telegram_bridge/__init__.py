"""A1 Suite Telegram bridge: model-off, identity-bound, DM-only."""

__version__ = "0.3.0"

from .activation import Activation, ActivationError
from .bridge import Bridge, BridgePaths, render
from .registry import Identity, RegistryError, load_registry
from .secure_state import Pseudonymizer, SecureStateError
from .transport import Incoming, TelegramTransport, TransportError, accept_update

__all__ = [
    "Bridge",
    "BridgePaths",
    "Activation",
    "ActivationError",
    "Identity",
    "Incoming",
    "Pseudonymizer",
    "RegistryError",
    "SecureStateError",
    "TelegramTransport",
    "TransportError",
    "accept_update",
    "load_registry",
    "render",
    "__version__",
]
