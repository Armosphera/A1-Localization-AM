"""Connector-specific fail-closed errors."""


class BankOnboardingError(ValueError):
    """The bank onboarding evidence is unsafe, incomplete, or inconsistent."""


class BankContractError(ValueError):
    """The exact bank API mapping contract is unsafe or inconsistent."""


class BankActivationError(ValueError):
    """The signed customer/provider activation evidence is incomplete or inconsistent."""


class BankTransportError(RuntimeError):
    """A bounded read-only bank request failed."""

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


class BankSyncError(RuntimeError):
    """A bank synchronization run failed before publication."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
