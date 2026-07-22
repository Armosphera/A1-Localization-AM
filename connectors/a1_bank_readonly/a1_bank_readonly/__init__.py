"""Fail-closed contracts for read-only bank connector onboarding."""

from .activation import (
    ActivationEvidencePaths,
    BankActivationReceipt,
    ConnectorBinding,
    ReleaseBinding,
    generate_activation_keypair,
    issue_activation_receipt,
    load_activation_receipt,
    prepare_activation_body,
    validate_activation_body,
    validate_activation_evidence,
    write_activation_receipt,
)
from .client import BankApiClient, BankFetchResult, RawApiPage, UrllibGetTransport
from .contract import BankApiContract, BankApiOperation
from .errors import BankActivationError, BankContractError, BankOnboardingError, BankSyncError, BankTransportError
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
from .runtime import (
    BankRuntimeCredential,
    RuntimeAuditLog,
    SandboxLaunchResult,
    load_runtime_credential,
    run_certified_sandbox_sync,
)
from .sync import BankSyncEngine, BankSyncResult

__all__ = [
    "ActivationEvidencePaths",
    "BankActivationError",
    "BankActivationReceipt",
    "BankApiClient",
    "BankApiContract",
    "BankApiOperation",
    "BankContractError",
    "BankFetchResult",
    "BankInboxReceipt",
    "BankOnboardingError",
    "BankProjectionReceipt",
    "BankReconciliation",
    "BankRuntimeCredential",
    "BankSyncError",
    "BankSyncEngine",
    "BankSyncRepository",
    "BankSyncResult",
    "BankTransportError",
    "ConnectorBinding",
    "ImmutableBankInbox",
    "OnboardingReceipt",
    "ProjectionContractError",
    "RawApiPage",
    "ReleaseBinding",
    "RunLease",
    "RuntimeOnboardingProfile",
    "RuntimeAuditLog",
    "SandboxLaunchResult",
    "UrllibGetTransport",
    "VerifiedProjectionBundle",
    "build_projection_bundle",
    "canonical_json",
    "load_onboarding_receipt",
    "load_runtime_profile",
    "load_runtime_credential",
    "reconcile",
    "run_certified_sandbox_sync",
    "export_projection",
    "generate_activation_keypair",
    "issue_activation_receipt",
    "load_activation_receipt",
    "prepare_activation_body",
    "validate_onboarding_payload",
    "validate_activation_body",
    "validate_activation_evidence",
    "verify_projection_bundle",
    "write_activation_receipt",
]
