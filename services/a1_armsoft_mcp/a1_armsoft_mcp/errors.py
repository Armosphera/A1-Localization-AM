"""Armsoft MCP policy errors."""

from a1_armsoft_mirror.errors import AuthorizationError, ContractError


class RequestDenied(AuthorizationError):
    """An owner tool request is outside the bounded contract."""


__all__ = ["AuthorizationError", "ContractError", "RequestDenied"]
