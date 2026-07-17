"""Value-safe A1 Copilot error types."""


class CopilotError(RuntimeError):
    """Base class for bounded copilot failures."""


class ContractError(CopilotError):
    """A request or provider response violates the public contract."""


class AuthorizationError(CopilotError):
    """The caller is outside the configured identity boundary."""


class ProviderUnavailable(CopilotError):
    """A local read-only provider is unavailable."""
