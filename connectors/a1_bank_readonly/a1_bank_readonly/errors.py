"""Connector-specific fail-closed errors."""


class BankOnboardingError(ValueError):
    """The bank onboarding evidence is unsafe, incomplete, or inconsistent."""
