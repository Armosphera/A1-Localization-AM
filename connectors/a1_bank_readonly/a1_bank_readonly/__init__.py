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
from .projection import BankProjectionReceipt, export_projection
from .projection_contract import (
    ProjectionContractError,
    VerifiedProjectionBundle,
    build_projection_bundle,
    verify_projection_bundle,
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
    "BankProjectionReceipt",
    "BankReconciliation",
    "BankSyncError",
    "BankSyncEngine",
    "BankSyncRepository",
    "BankSyncResult",
    "BankTransportError",
    "ImmutableBankInbox",
    "OnboardingReceipt",
    "ProjectionContractError",
    "RawApiPage",
    "RunLease",
    "RuntimeOnboardingProfile",
    "UrllibGetTransport",
    "VerifiedProjectionBundle",
    "build_projection_bundle",
    "canonical_json",
    "load_onboarding_receipt",
    "load_runtime_profile",
    "reconcile",
    "export_projection",
    "validate_onboarding_payload",
    "verify_projection_bundle",
]
