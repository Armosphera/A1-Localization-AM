"""Typed failures for the Armsoft source mirror."""


class ArmsoftMirrorError(RuntimeError):
    """Base class for fail-closed mirror failures."""


class ContractError(ArmsoftMirrorError):
    """The checksummed source contract or runtime request is invalid."""


class SourceError(ArmsoftMirrorError):
    """The approved read-only source did not satisfy the extraction contract."""


class ValidationError(ArmsoftMirrorError):
    """Staged evidence could not form an unambiguous normalized graph."""


class AmbiguousSourceIdentityError(ValidationError):
    """A human-facing lookup matched more than one disconnected source identity."""


class ReconciliationError(ArmsoftMirrorError):
    """Source and mirror controls did not reconcile."""


class AuthorizationError(ArmsoftMirrorError):
    """The caller is outside the owner-only control boundary."""
