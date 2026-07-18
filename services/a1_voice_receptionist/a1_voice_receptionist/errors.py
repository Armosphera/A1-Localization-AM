"""Stable failures for the A1 voice receptionist."""


class ReceptionistError(ValueError):
    """Base error with a stable, non-sensitive code."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class ContractError(ReceptionistError):
    """The request or release selection violates the public contract."""


class AuthorizationError(ReceptionistError):
    """The caller is outside the deterministic policy boundary."""


class StateError(ReceptionistError):
    """The requested session transition is invalid."""
