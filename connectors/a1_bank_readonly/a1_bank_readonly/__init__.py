"""Fail-closed contracts for read-only bank connector onboarding."""

from .client import BankApiClient, BankFetchResult, RawApiPage, UrllibGetTransport
from .contract import BankApiContract, BankApiOperation
from .errors import BankContractError, BankOnboardingError, BankSyncError, BankTransportError
from .inbox import BankInboxReceipt, ImmutableBankInbox
from .onboarding import (
    OnboardingReceipt,
    RuntimeOnboardingProfile,
    canonical_json,
    load_onboarding_receipt,
    load_runtime_profile,
    validate_onboarding_payload,
)
from .reconciliation import BankReconciliation, reconcile
from .repository import BankSyncRepository, RunLease
from .sync import BankSyncEngine, BankSyncResult

__all__ = [
    "BankApiClient",
    "BankApiContract",
    "BankApiOperation",
    "BankContractError",
    "BankFetchResult",
    "BankInboxReceipt",
    "BankOnboardingError",
    "BankReconciliation",
    "BankSyncError",
    "BankSyncEngine",
    "BankSyncRepository",
    "BankSyncResult",
    "BankTransportError",
    "ImmutableBankInbox",
    "OnboardingReceipt",
    "RawApiPage",
    "RunLease",
    "RuntimeOnboardingProfile",
    "UrllibGetTransport",
    "canonical_json",
    "load_onboarding_receipt",
    "load_runtime_profile",
    "reconcile",
    "validate_onboarding_payload",
]
