"""A1 Armsoft immutable incremental mirror."""

from .activation import (
    ActivationEvidencePaths,
    activation_receipt_sha256,
    generate_activation_keypair,
    issue_activation_receipt,
    load_activation_receipt,
    prepare_activation_body,
    validate_activation_evidence,
    validate_activation_body,
    write_activation_receipt,
)
from .contract import MirrorContract, TableContract
from .engine import SyncEngine
from .errors import (
    AmbiguousSourceIdentityError,
    ArmsoftMirrorError,
    AuthorizationError,
    ContractError,
    ReconciliationError,
    SourceError,
    ValidationError,
)
from .models import (
    CursorState,
    Entity,
    ExtractedRow,
    ExtractionBundle,
    InventoryRecord,
    Issue,
    ReconciliationResult,
    SourceControls,
    SyncResult,
    TableExtract,
)
from .principal import (
    certify_principal,
    load_principal_receipt,
    render_provisioning_sql,
    validate_principal_receipt,
    validate_provisioning_sql,
    write_principal_receipt,
    write_provisioning_sql,
)
from .repository import MirrorRepository
from .source import ReadOnlySqlExtractor, SqlSourceProfile, database_identity_sha256
from .worker import OdbcSecret, SyncWorker


__version__ = "0.1.0"

__all__ = [
    "ActivationEvidencePaths",
    "AmbiguousSourceIdentityError",
    "ArmsoftMirrorError",
    "AuthorizationError",
    "ContractError",
    "CursorState",
    "Entity",
    "ExtractedRow",
    "ExtractionBundle",
    "InventoryRecord",
    "Issue",
    "MirrorContract",
    "MirrorRepository",
    "OdbcSecret",
    "ReconciliationError",
    "ReconciliationResult",
    "ReadOnlySqlExtractor",
    "SourceControls",
    "SourceError",
    "SqlSourceProfile",
    "SyncEngine",
    "SyncResult",
    "SyncWorker",
    "TableContract",
    "TableExtract",
    "ValidationError",
    "activation_receipt_sha256",
    "certify_principal",
    "database_identity_sha256",
    "generate_activation_keypair",
    "issue_activation_receipt",
    "load_activation_receipt",
    "load_principal_receipt",
    "prepare_activation_body",
    "render_provisioning_sql",
    "validate_activation_evidence",
    "validate_activation_body",
    "validate_principal_receipt",
    "validate_provisioning_sql",
    "write_activation_receipt",
    "write_principal_receipt",
    "write_provisioning_sql",
    "__version__",
]
