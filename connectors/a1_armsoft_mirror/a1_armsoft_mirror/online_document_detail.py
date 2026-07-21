"""Contract-locked Armsoft Accountant 9 document-detail hydration.

The document endpoints are a read-only evidence source. Exact source line IDs are
retained where the public API exposes them; lines without such an ID are
deterministically quarantined and can never become mirror or reporting rows.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from .canonical import digest, integer, json_value, timestamp_text
from .errors import ContractError, SourceError
from .online_api import (
    SAFE_ID,
    SHA256_RE,
    AccountantApiClient,
    AccountantApiProfile,
    ApiDatasetBundle,
    ApiPageEvidence,
    ApiProjectedRow,
    _owner_file_bytes,
    load_strict_api_json,
)
from .online_inbox import VerifiedApiInboxBundle

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DOCUMENT_DETAIL_LOCK = PACKAGE_ROOT / "online_document_detail_lock.json"
DEFAULT_DOCUMENT_DETAIL_DIGEST = PACKAGE_ROOT / "online_document_detail_lock.sha256"
MAX_DOCUMENT_PROFILE_BYTES = 128 * 1024
DOCUMENT_DATASET_PREFIX = "document_detail_"
DOCUMENT_TYPE_RE = re.compile(r"[0-9]{1,10}\Z")
DOCUMENT_ROUTE_RE = re.compile(r"[a-z][a-z0-9_]{1,63}\Z")
DOCUMENT_DISPOSITIONS = frozenset({"exact-lines", "header-only", "requires-review"})
ISSUE_CODE_RE = re.compile(r"[A-Z][A-Z0-9_]{2,95}\Z")

EXPECTED_DOCUMENT_OPERATIONS = MappingProxyType(
    {
        "invoice": ("/v1/documents/invoice/{isn}", "Invoice", "itemList", "exact-lines"),
        "materials_kitting": (
            "/v1/documents/materialskitting/{isn}",
            "MaterialsKitting",
            "kitComponents",
            "exact-lines",
        ),
        "materials_movement": (
            "/v1/documents/materialsmovement/{isn}",
            "MaterialsMovement",
            "materialsList",
            "exact-lines",
        ),
        "memorial_order": (
            "/v1/documents/memorialorder/{isn}",
            "MemorialOrder",
            "transactionsList",
            "requires-review",
        ),
        "payment_order": (
            "/v1/documents/paymentorder/{isn}",
            "PaymentOrder",
            None,
            "header-only",
        ),
        "retail_sale": (
            "/v1/documents/retailsale/{isn}",
            "RetailSale",
            "itemList",
            "exact-lines",
        ),
        "storage_input_order": (
            "/v1/documents/storageinputorder/{isn}",
            "StorageInputOrder",
            "materialsList",
            "exact-lines",
        ),
        "transfer_invoice": (
            "/v1/documents/transferinvoice/{isn}",
            "TransferInvoice",
            "itemList",
            "exact-lines",
        ),
    }
)

NORMALIZED_HEADER_FIELDS = frozenset(
    {
        "analytic1",
        "analytic2",
        "cashDesk",
        "contractDate",
        "contractNumber",
        "currency",
        "documentAmount",
        "documentDate",
        "documentNumber",
        "documentState",
        "documentTotalAmount",
        "itemCode",
        "partnerAccount",
        "partnerCode",
        "partnerName",
        "quantity",
        "sourceComment",
        "storageInput",
        "storageOutput",
        "warehouseCode",
    }
)
NORMALIZED_LINE_FIELDS = frozenset(
    {
        "account",
        "creditAccount",
        "creditAnalytic1",
        "creditAnalytic2",
        "creditCurrency",
        "creditPartner",
        "currencyAmount",
        "dealType",
        "debitAccount",
        "debitAnalytic1",
        "debitAnalytic2",
        "debitCurrency",
        "debitPartner",
        "discountPercent",
        "discountedPrice",
        "expenseAccount",
        "incomeAccount",
        "itemCode",
        "itemId",
        "itemName",
        "itemType",
        "lineAmount",
        "quantity",
        "sourceComment",
        "sourceRowId",
        "sourceRowNumber",
        "unit",
        "unitPrice",
        "vatIncluded",
        "warehouseCode",
    }
)


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("Armsoft document-detail contract contains a duplicate object key")
        result[key] = value
    return result


def _string_map(value: Any, *, label: str, allowed_targets: frozenset[str]) -> Mapping[str, str]:
    if not isinstance(value, dict):
        raise ContractError(f"Armsoft document-detail {label} is invalid")
    result: dict[str, str] = {}
    for source, target in value.items():
        if (
            not isinstance(source, str)
            or not source
            or not isinstance(target, str)
            or target not in allowed_targets
            or target in result.values()
        ):
            raise ContractError(f"Armsoft document-detail {label} is invalid")
        result[source] = target
    return MappingProxyType(result)


def _canonical_document_isn(value: Any) -> str:
    if not isinstance(value, str):
        raise ContractError("Armsoft document ISN must be a UUID")
    try:
        return str(uuid.UUID(value))
    except ValueError as exc:
        raise ContractError("Armsoft document ISN must be a UUID") from exc


def _canonical_document_type(value: Any) -> str:
    if isinstance(value, bool):
        raise ContractError("Armsoft document type is invalid")
    result = str(value)
    if not DOCUMENT_TYPE_RE.fullmatch(result):
        raise ContractError("Armsoft document type is invalid")
    return result


@dataclass(frozen=True)
class DocumentDetailOperation:
    route: str
    path_template: str
    response_schema: str
    line_collection: str | None
    disposition: str
    reason: str
    header_field_map: Mapping[str, str]
    line_field_map: Mapping[str, str]
    line_identity_fields: tuple[str, ...]

    def path(self, document_isn: str) -> str:
        canonical = _canonical_document_isn(document_isn)
        return self.path_template.replace("{isn}", canonical)


@dataclass(frozen=True)
class AccountantDocumentDetailContract:
    version: str
    digest: str
    source_family: str
    base_online_contract_sha256: str
    openapi_sha256: str
    operations: Mapping[str, DocumentDetailOperation]

    @classmethod
    def load(
        cls,
        lock_path: Path = DEFAULT_DOCUMENT_DETAIL_LOCK,
        digest_path: Path = DEFAULT_DOCUMENT_DETAIL_DIGEST,
        *,
        base_profile: AccountantApiProfile | None = None,
    ) -> AccountantDocumentDetailContract:
        try:
            raw = lock_path.read_bytes()
            expected, filename = digest_path.read_text(encoding="ascii").strip().split("  ", 1)
            payload = json.loads(raw, object_pairs_hook=_strict_object)
        except ContractError:
            raise
        except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
            raise ContractError("Armsoft document-detail contract cannot be loaded") from exc
        actual = hashlib.sha256(raw).hexdigest()
        if filename != lock_path.name or not SHA256_RE.fullmatch(expected) or actual != expected:
            raise ContractError("Armsoft document-detail contract digest does not match")
        expected_top = {
            "base_online_contract_sha256",
            "contract_version",
            "controls",
            "openapi_sha256",
            "operations",
            "schema_version",
            "source_family",
        }
        expected_controls = {
            "amount_only_line_identity_permitted": False,
            "native_odoo_accounting_writes": False,
            "production_publication_permitted": False,
            "raw_evidence_required": True,
            "read_only": True,
            "source_writes": False,
            "unmapped_document_types_rejected": True,
        }
        if (
            not isinstance(payload, dict)
            or set(payload) != expected_top
            or payload.get("schema_version") != 1
            or payload.get("contract_version") != "0.1.0"
            or payload.get("source_family") != "armsoft-accountant9-document-detail-rest"
            or payload.get("controls") != expected_controls
            or not isinstance(payload.get("base_online_contract_sha256"), str)
            or not SHA256_RE.fullmatch(payload["base_online_contract_sha256"])
            or not isinstance(payload.get("openapi_sha256"), str)
            or not SHA256_RE.fullmatch(payload["openapi_sha256"])
        ):
            raise ContractError("Armsoft document-detail identity or safety boundary drifted")
        if base_profile is not None and (
            payload["base_online_contract_sha256"] != base_profile.online_contract_sha256
            or payload["openapi_sha256"] != base_profile.openapi_sha256
        ):
            raise ContractError("Armsoft document-detail contract differs from the base customer profile")
        raw_operations = payload.get("operations")
        if not isinstance(raw_operations, dict) or set(raw_operations) != set(EXPECTED_DOCUMENT_OPERATIONS):
            raise ContractError("Armsoft document-detail operation inventory is incomplete")
        expected_fields = {
            "disposition",
            "header_field_map",
            "line_collection",
            "line_field_map",
            "line_identity_fields",
            "path_template",
            "reason",
            "response_schema",
        }
        operations: dict[str, DocumentDetailOperation] = {}
        for route, raw_operation in raw_operations.items():
            if not isinstance(raw_operation, dict) or set(raw_operation) != expected_fields:
                raise ContractError(f"Armsoft document-detail operation {route} is invalid")
            path, schema, collection, disposition = EXPECTED_DOCUMENT_OPERATIONS[route]
            reason = raw_operation.get("reason")
            identity_fields = raw_operation.get("line_identity_fields")
            if (
                raw_operation.get("path_template") != path
                or raw_operation.get("response_schema") != schema
                or raw_operation.get("line_collection") != collection
                or raw_operation.get("disposition") != disposition
                or disposition not in DOCUMENT_DISPOSITIONS
                or not isinstance(reason, str)
                or not reason.strip()
                or not isinstance(identity_fields, list)
                or any(not isinstance(item, str) or not item for item in identity_fields)
                or len(set(identity_fields)) != len(identity_fields)
            ):
                raise ContractError(f"Armsoft document-detail operation {route} drifted")
            expected_identity = ["rowId"] if disposition == "exact-lines" else []
            if identity_fields != expected_identity:
                raise ContractError(f"Armsoft document-detail line identity for {route} drifted")
            header_map = _string_map(
                raw_operation.get("header_field_map"),
                label=f"header field map for {route}",
                allowed_targets=NORMALIZED_HEADER_FIELDS,
            )
            line_map = _string_map(
                raw_operation.get("line_field_map"),
                label=f"line field map for {route}",
                allowed_targets=NORMALIZED_LINE_FIELDS,
            )
            if "isn" in header_map or (disposition == "exact-lines" and line_map.get("rowId") != "sourceRowId"):
                raise ContractError(f"Armsoft document-detail source identity mapping for {route} drifted")
            if collection is None and line_map:
                raise ContractError(f"Armsoft header-only document {route} claims line fields")
            operations[route] = DocumentDetailOperation(
                route=route,
                path_template=path,
                response_schema=schema,
                line_collection=collection,
                disposition=disposition,
                reason=reason.strip(),
                header_field_map=header_map,
                line_field_map=line_map,
                line_identity_fields=tuple(identity_fields),
            )
        return cls(
            version=payload["contract_version"],
            digest=actual,
            source_family=payload["source_family"],
            base_online_contract_sha256=payload["base_online_contract_sha256"],
            openapi_sha256=payload["openapi_sha256"],
            operations=MappingProxyType(operations),
        )


@dataclass(frozen=True)
class AccountantDocumentDetailProfile:
    profile_id: str
    profile_generation: int
    base_profile_sha256: str
    document_contract_sha256: str
    document_type_routes: Mapping[str, str]
    maximum_lines_per_document: int = 10_000

    def __post_init__(self) -> None:
        if not isinstance(self.profile_id, str) or not SAFE_ID.fullmatch(self.profile_id):
            raise ContractError("Armsoft document-detail profile identity is invalid")
        if (
            isinstance(self.profile_generation, bool)
            or not isinstance(self.profile_generation, int)
            or not 1 <= self.profile_generation <= 1_000_000
            or not SHA256_RE.fullmatch(self.base_profile_sha256)
            or not SHA256_RE.fullmatch(self.document_contract_sha256)
            or isinstance(self.maximum_lines_per_document, bool)
            or not isinstance(self.maximum_lines_per_document, int)
            or not 1 <= self.maximum_lines_per_document <= 100_000
            or not isinstance(self.document_type_routes, Mapping)
            or not self.document_type_routes
        ):
            raise ContractError("Armsoft document-detail profile is invalid")
        routes: dict[str, str] = {}
        for raw_type, route in self.document_type_routes.items():
            document_type = _canonical_document_type(raw_type)
            if document_type in routes or not isinstance(route, str) or not DOCUMENT_ROUTE_RE.fullmatch(route):
                raise ContractError("Armsoft document-detail type route is invalid")
            routes[document_type] = route
        object.__setattr__(self, "document_type_routes", MappingProxyType(dict(sorted(routes.items()))))

    @property
    def digest(self) -> str:
        return digest(
            {
                "profile_id": self.profile_id,
                "profile_generation": self.profile_generation,
                "base_profile_sha256": self.base_profile_sha256,
                "document_contract_sha256": self.document_contract_sha256,
                "document_type_routes": dict(self.document_type_routes),
                "maximum_lines_per_document": self.maximum_lines_per_document,
            }
        )

    def validate(
        self,
        *,
        base_profile: AccountantApiProfile,
        contract: AccountantDocumentDetailContract,
    ) -> None:
        if (
            self.profile_id != base_profile.profile_id
            or self.base_profile_sha256 != base_profile.digest
            or self.document_contract_sha256 != contract.digest
            or contract.base_online_contract_sha256 != base_profile.online_contract_sha256
            or contract.openapi_sha256 != base_profile.openapi_sha256
            or not set(self.document_type_routes.values()) <= set(contract.operations)
        ):
            raise ContractError("Armsoft document-detail profile is not bound to the exact customer contract")

    @classmethod
    def load(
        cls,
        path: Path,
        *,
        base_profile: AccountantApiProfile,
        contract: AccountantDocumentDetailContract,
    ) -> AccountantDocumentDetailProfile:
        try:
            payload = json.loads(
                _owner_file_bytes(
                    path,
                    label="Armsoft document-detail profile",
                    maximum=MAX_DOCUMENT_PROFILE_BYTES,
                ).decode("utf-8"),
                object_pairs_hook=_strict_object,
            )
        except ContractError:
            raise
        except (UnicodeError, ValueError, json.JSONDecodeError) as exc:
            raise ContractError("Armsoft document-detail profile cannot be loaded") from exc
        expected = {
            "approved_read_only",
            "base_profile_sha256",
            "document_contract_sha256",
            "document_type_routes",
            "maximum_lines_per_document",
            "native_odoo_accounting_writes",
            "production_publication_permitted",
            "profile_generation",
            "profile_id",
            "schema_version",
            "source_writes",
        }
        controls = {
            "approved_read_only": True,
            "native_odoo_accounting_writes": False,
            "production_publication_permitted": False,
            "source_writes": False,
        }
        if (
            not isinstance(payload, dict)
            or set(payload) != expected
            or payload.get("schema_version") != 1
            or any(payload.get(name) is not value for name, value in controls.items())
        ):
            raise ContractError("Armsoft document-detail profile shape or safety controls drifted")
        profile = cls(
            profile_id=payload["profile_id"],
            profile_generation=payload["profile_generation"],
            base_profile_sha256=payload["base_profile_sha256"],
            document_contract_sha256=payload["document_contract_sha256"],
            document_type_routes=payload["document_type_routes"],
            maximum_lines_per_document=payload["maximum_lines_per_document"],
        )
        profile.validate(base_profile=base_profile, contract=contract)
        return profile


@dataclass(frozen=True)
class DocumentDetailIssue:
    document_isn: str
    document_type: str
    route: str
    source_position: str
    source_identity: str
    rule_code: str
    message: str
    document_contract_sha256: str

    def __post_init__(self) -> None:
        if (
            _canonical_document_isn(self.document_isn) != self.document_isn
            or _canonical_document_type(self.document_type) != self.document_type
            or not DOCUMENT_ROUTE_RE.fullmatch(self.route)
            or not SHA256_RE.fullmatch(self.source_position)
            or not SHA256_RE.fullmatch(self.source_identity)
            or not ISSUE_CODE_RE.fullmatch(self.rule_code)
            or not self.message
            or not SHA256_RE.fullmatch(self.document_contract_sha256)
        ):
            raise ContractError("Armsoft document-detail issue is invalid")

    @property
    def fingerprint(self) -> str:
        return digest(
            {
                "document_isn": self.document_isn,
                "document_type": self.document_type,
                "route": self.route,
                "source_position": self.source_position,
                "source_identity": self.source_identity,
                "rule_code": self.rule_code,
                "document_contract_sha256": self.document_contract_sha256,
            }
        )


@dataclass(frozen=True)
class DocumentDetailHydration:
    source_bundle: ApiDatasetBundle
    document_isn: str
    document_type: str
    route: str
    disposition: str
    line_count: int
    issues: tuple[DocumentDetailIssue, ...]
    publication_eligible: bool = False
    mirror_projection_eligible: bool = False

    def __post_init__(self) -> None:
        line_rows = [row for row in self.source_bundle.rows if row.values.get("recordKind") == "line"]
        if (
            self.source_bundle.dataset != f"{DOCUMENT_DATASET_PREFIX}{self.route}"
            or self.source_bundle.publication_eligible is not False
            or _canonical_document_isn(self.document_isn) != self.document_isn
            or _canonical_document_type(self.document_type) != self.document_type
            or self.disposition not in DOCUMENT_DISPOSITIONS
            or self.line_count != len(line_rows)
            or self.publication_eligible is not False
            or self.mirror_projection_eligible is not False
            or any(issue.document_isn != self.document_isn for issue in self.issues)
            or (self.disposition != "requires-review" and self.issues)
            or (self.disposition == "requires-review" and len(self.issues) != self.line_count)
        ):
            raise ContractError("Armsoft document-detail hydration is invalid")

    @property
    def content_sha256(self) -> str:
        return digest(
            {
                "source_bundle_sha256": self.source_bundle.content_sha256,
                "document_isn": self.document_isn,
                "document_type": self.document_type,
                "route": self.route,
                "disposition": self.disposition,
                "line_count": self.line_count,
                "issues": [issue.fingerprint for issue in self.issues],
                "publication_eligible": self.publication_eligible,
                "mirror_projection_eligible": self.mirror_projection_eligible,
            }
        )


def _mapped_scalars(
    source: Mapping[str, Any],
    field_map: Mapping[str, str],
    *,
    route: str,
) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for source_field, target_field in field_map.items():
        if source_field not in source:
            continue
        value = source[source_field]
        if isinstance(value, (dict, list)):
            raise SourceError(f"Armsoft document-detail scalar field drifted for route {route}")
        result[target_field] = json_value(value)
    return result


def project_document_detail_response(
    *,
    operation: DocumentDetailOperation,
    document_isn: str,
    document_type: str,
    response_sha256: str,
    raw_body: bytes,
    maximum_lines: int,
    contract_sha256: str,
) -> tuple[tuple[ApiProjectedRow, ...], tuple[DocumentDetailIssue, ...], int]:
    """Normalize one exact document response while retaining raw evidence separately."""

    value = load_strict_api_json(raw_body)
    if not isinstance(value, dict) or "isn" not in value:
        raise SourceError("Armsoft document-detail response shape drifted")
    returned_isn = _canonical_document_isn(value.get("isn"))
    if returned_isn != document_isn:
        raise SourceError("Armsoft document-detail response ISN differs from the requested document")
    dataset = f"{DOCUMENT_DATASET_PREFIX}{operation.route}"
    base_values = {
        "documentIsn": document_isn,
        "documentRoute": operation.route,
        "documentType": document_type,
        "lineCollection": operation.line_collection,
        **_mapped_scalars(value, operation.header_field_map, route=operation.route),
    }
    header_values = {
        **base_values,
        "recordKind": "header",
    }
    header_identity = digest(
        {
            "dataset": dataset,
            "identity": {"documentIsn": document_isn, "recordKind": "header"},
        }
    )
    rows = [
        ApiProjectedRow(
            source_position=digest({"dataset": dataset, "response_sha256": response_sha256, "record": "header"}),
            business_identity_sha256=header_identity,
            content_sha256=digest(header_values),
            values=MappingProxyType(header_values),
        )
    ]
    if operation.line_collection is None:
        return tuple(rows), (), 0
    raw_lines = value.get(operation.line_collection)
    if raw_lines is None:
        raw_lines = []
    if (
        not isinstance(raw_lines, list)
        or len(raw_lines) > maximum_lines
        or any(not isinstance(line, dict) for line in raw_lines)
    ):
        raise SourceError("Armsoft document-detail line collection drifted or exceeds its limit")
    issues: list[DocumentDetailIssue] = []
    exact_identities: set[str] = set()
    for index, line in enumerate(raw_lines):
        line_values = {
            **base_values,
            "recordKind": "line",
            **_mapped_scalars(line, operation.line_field_map, route=operation.route),
        }
        if "sourceRowId" in line_values:
            line_values["sourceRowId"] = integer(line_values["sourceRowId"], field="rowId", signed=False)
        if "sourceRowNumber" in line_values:
            line_values["sourceRowNumber"] = integer(line_values["sourceRowNumber"], field="rowNumber", signed=False)
        content_sha256 = digest(line_values)
        source_position = digest(
            {
                "dataset": dataset,
                "response_sha256": response_sha256,
                "line_collection": operation.line_collection,
                "line_index": index,
            }
        )
        business_identity: str | None = None
        if operation.disposition == "exact-lines":
            row_id = line_values.get("sourceRowId")
            if row_id is None:
                raise SourceError("Armsoft document-detail exact line identity is missing")
            business_identity = digest(
                {
                    "dataset": dataset,
                    "identity": {
                        "documentIsn": document_isn,
                        "lineCollection": operation.line_collection,
                        "rowId": row_id,
                    },
                }
            )
            if business_identity in exact_identities:
                raise SourceError("Armsoft document-detail duplicate exact line identity detected")
            exact_identities.add(business_identity)
        else:
            issues.append(
                DocumentDetailIssue(
                    document_isn=document_isn,
                    document_type=document_type,
                    route=operation.route,
                    source_position=source_position,
                    source_identity=content_sha256,
                    rule_code="ONLINE_DOCUMENT_LINE_IDENTITY_MISSING",
                    message=operation.reason,
                    document_contract_sha256=contract_sha256,
                )
            )
        rows.append(
            ApiProjectedRow(
                source_position=source_position,
                business_identity_sha256=business_identity,
                content_sha256=content_sha256,
                values=MappingProxyType(line_values),
            )
        )
    return tuple(rows), tuple(issues), len(raw_lines)


def _build_hydration(
    *,
    base_profile: AccountantApiProfile,
    detail_profile: AccountantDocumentDetailProfile,
    contract: AccountantDocumentDetailContract,
    operation: DocumentDetailOperation,
    document_isn: str,
    document_type: str,
    extraction_id: str,
    fetched_at: str,
    source_version_response: str,
    raw_body: bytes,
) -> DocumentDetailHydration:
    response_sha256 = hashlib.sha256(raw_body).hexdigest()
    rows, issues, line_count = project_document_detail_response(
        operation=operation,
        document_isn=document_isn,
        document_type=document_type,
        response_sha256=response_sha256,
        raw_body=raw_body,
        maximum_lines=detail_profile.maximum_lines_per_document,
        contract_sha256=contract.digest,
    )
    request_parameters = MappingProxyType(
        {
            "documentDetailProfileSha256": detail_profile.digest,
            "documentIsn": document_isn,
            "documentType": document_type,
            "route": operation.route,
        }
    )
    source_bundle = ApiDatasetBundle(
        extraction_id=extraction_id,
        profile_id=base_profile.profile_id,
        profile_sha256=detail_profile.digest,
        source_company_code=base_profile.source_company_code,
        source_product=base_profile.source_product,
        source_edition=base_profile.source_edition,
        source_version=base_profile.source_version,
        source_build=base_profile.source_build,
        contract_sha256=contract.digest,
        openapi_sha256=contract.openapi_sha256,
        source_version_response=source_version_response,
        dataset=f"{DOCUMENT_DATASET_PREFIX}{operation.route}",
        fetched_at=fetched_at,
        request_parameters=request_parameters,
        pages=(
            ApiPageEvidence(
                page_index=0,
                path=operation.path(document_isn),
                request_sha256=hashlib.sha256(b"").hexdigest(),
                response_sha256=response_sha256,
                response_bytes=len(raw_body),
                raw_body=raw_body,
            ),
        ),
        rows=rows,
        proposed_cursor=None,
        session_closed=True,
        publication_eligible=False,
    )
    return DocumentDetailHydration(
        source_bundle=source_bundle,
        document_isn=document_isn,
        document_type=document_type,
        route=operation.route,
        disposition=operation.disposition,
        line_count=line_count,
        issues=issues,
        publication_eligible=False,
        mirror_projection_eligible=False,
    )


class AccountantDocumentDetailClient:
    """Customer-bound read-only hydrator for exact document GET operations."""

    def __init__(
        self,
        *,
        api_client: AccountantApiClient,
        contract: AccountantDocumentDetailContract,
        profile: AccountantDocumentDetailProfile,
    ) -> None:
        profile.validate(base_profile=api_client.profile, contract=contract)
        self.api_client = api_client
        self.contract = contract
        self.profile = profile

    def fetch(
        self,
        document_type: str | int,
        document_isn: str,
        *,
        extraction_id: str | None = None,
        fetched_at: str | None = None,
    ) -> DocumentDetailHydration:
        canonical_type = _canonical_document_type(document_type)
        canonical_isn = _canonical_document_isn(document_isn)
        if extraction_id is not None and not SAFE_ID.fullmatch(extraction_id):
            raise ContractError("Armsoft document-detail extraction identity is invalid")
        try:
            canonical_fetched_at = (
                timestamp_text(fetched_at, field="fetched_at") if fetched_at is not None else None
            )
        except SourceError as exc:
            raise ContractError("Armsoft document-detail fetched_at is invalid") from exc
        route = self.profile.document_type_routes.get(canonical_type)
        if route is None:
            raise ContractError("Armsoft document type is not mapped in the exact customer profile")
        operation = self.contract.operations[route]
        if self.api_client._verified_version is None:
            self.api_client.verify_version()
        path = operation.path(canonical_isn)
        response = self.api_client._request(
            method="GET",
            path=path,
            request_payload=None,
            authenticated=True,
            contract_locked_additional_operation=("GET", path),
        )
        extraction_id = extraction_id or f"api-document-{uuid.uuid4().hex}"
        canonical_fetched_at = canonical_fetched_at or timestamp_text(
            dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), field="fetched_at"
        )
        return _build_hydration(
            base_profile=self.api_client.profile,
            detail_profile=self.profile,
            contract=self.contract,
            operation=operation,
            document_isn=canonical_isn,
            document_type=canonical_type,
            extraction_id=extraction_id,
            fetched_at=canonical_fetched_at or "",
            source_version_response=self.api_client._verified_version or "",
            raw_body=response.body,
        )


class VerifiedDocumentDetailStager:
    """Reconstruct normalized document rows only from a verified signed inbox bundle."""

    def __init__(
        self,
        *,
        base_profile: AccountantApiProfile,
        contract: AccountantDocumentDetailContract,
        profile: AccountantDocumentDetailProfile,
    ) -> None:
        profile.validate(base_profile=base_profile, contract=contract)
        self.base_profile = base_profile
        self.contract = contract
        self.profile = profile

    @staticmethod
    def _projection_sha256(rows: tuple[ApiProjectedRow, ...]) -> str:
        return digest(
            [
                {
                    "business_identity_sha256": row.business_identity_sha256,
                    "content_sha256": row.content_sha256,
                    "source_position": row.source_position,
                    "values": dict(row.values),
                }
                for row in rows
            ]
        )

    def reconstruct(self, verified: VerifiedApiInboxBundle) -> DocumentDetailHydration:
        manifest = verified.manifest
        dataset = manifest.get("dataset")
        if not isinstance(dataset, str) or not dataset.startswith(DOCUMENT_DATASET_PREFIX):
            raise ContractError("Armsoft signed inbox bundle is not a document-detail dataset")
        route = dataset.removeprefix(DOCUMENT_DATASET_PREFIX)
        operation = self.contract.operations.get(route)
        if operation is None or route not in self.profile.document_type_routes.values():
            raise ContractError("Armsoft signed document-detail route is not enabled")
        if manifest.get("contract") != {
            "online_contract_sha256": self.contract.digest,
            "openapi_sha256": self.contract.openapi_sha256,
        }:
            raise ContractError("Armsoft signed document-detail contract identity drifted")
        expected_source = {
            "company_code": self.base_profile.source_company_code,
            "edition": self.base_profile.source_edition,
            "product": self.base_profile.source_product,
            "profile_id": self.base_profile.profile_id,
            "profile_sha256": self.profile.digest,
            "source_build": self.base_profile.source_build,
            "source_version": self.base_profile.source_version,
            "version_response": self.base_profile.expected_version_response,
        }
        if manifest.get("source") != expected_source:
            raise ContractError("Armsoft signed document-detail source identity drifted")
        extraction = manifest.get("extraction")
        if not isinstance(extraction, Mapping):
            raise ContractError("Armsoft signed document-detail extraction is invalid")
        parameters = extraction.get("request_parameters")
        if not isinstance(parameters, Mapping):
            raise ContractError("Armsoft signed document-detail parameters are invalid")
        document_isn = _canonical_document_isn(parameters.get("documentIsn"))
        document_type = _canonical_document_type(parameters.get("documentType"))
        expected_parameters = {
            "documentDetailProfileSha256": self.profile.digest,
            "documentIsn": document_isn,
            "documentType": document_type,
            "route": route,
        }
        if dict(parameters) != expected_parameters or self.profile.document_type_routes.get(document_type) != route:
            raise ContractError("Armsoft signed document-detail profile routing drifted")
        if len(verified.raw_pages) != 1 or manifest.get("page_count") != 1:
            raise ContractError("Armsoft document-detail reconstruction requires one raw page")
        raw_body = verified.raw_pages[0]
        if not raw_body or len(raw_body) > self.base_profile.maximum_response_bytes:
            raise ContractError("Armsoft signed document-detail response exceeds its bound")
        pages = manifest.get("pages")
        if not isinstance(pages, list) or len(pages) != 1:
            raise ContractError("Armsoft signed document-detail page evidence is invalid")
        page = pages[0]
        if (
            not isinstance(page, Mapping)
            or page.get("source_path") != operation.path(document_isn)
            or page.get("request_sha256") != hashlib.sha256(b"").hexdigest()
            or page.get("raw_sha256") != hashlib.sha256(raw_body).hexdigest()
        ):
            raise ContractError("Armsoft signed document-detail request evidence drifted")
        extraction_id = extraction.get("extraction_id")
        if not isinstance(extraction_id, str) or not SAFE_ID.fullmatch(extraction_id):
            raise ContractError("Armsoft signed document-detail extraction identity is invalid")
        fetched_at = timestamp_text(extraction.get("fetched_at"), field="fetched_at") or ""
        hydration = _build_hydration(
            base_profile=self.base_profile,
            detail_profile=self.profile,
            contract=self.contract,
            operation=operation,
            document_isn=document_isn,
            document_type=document_type,
            extraction_id=extraction_id,
            fetched_at=fetched_at,
            source_version_response=self.base_profile.expected_version_response,
            raw_body=raw_body,
        )
        if (
            len(hydration.source_bundle.rows) != manifest.get("row_count")
            or self._projection_sha256(hydration.source_bundle.rows) != manifest.get("normalized_projection_sha256")
            or hydration.source_bundle.content_sha256 != manifest.get("api_bundle_content_sha256")
        ):
            raise ContractError("Armsoft signed document-detail normalized evidence drifted")
        return hydration
