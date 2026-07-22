"""Exact-key reconciliation between signed Armsoft REST evidence and the SQL mirror.

The SQL mirror remains authoritative for journal identities. REST rows add an
independent document/detail control plane; they never create accounting rows or
substitute amounts for source keys.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import stat
import uuid
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from .canonical import date_text, decimal, digest, integer, text
from .contract import MirrorContract
from .errors import ContractError, SourceError
from .models import Entity
from .online_api import (
    DEFAULT_ONLINE_DIGEST,
    DEFAULT_ONLINE_LOCK,
    SAFE_ID,
    SHA256_RE,
    AccountantApiContract,
    ApiDatasetBundle,
)
from .online_document_detail import (
    DEFAULT_DOCUMENT_DETAIL_DIGEST,
    DEFAULT_DOCUMENT_DETAIL_LOCK,
    AccountantDocumentDetailContract,
    AccountantDocumentDetailProfile,
    DocumentDetailHydration,
)

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_HYBRID_RECONCILIATION_LOCK = PACKAGE_ROOT / "online_hybrid_reconciliation_lock.json"
DEFAULT_HYBRID_RECONCILIATION_DIGEST = PACKAGE_ROOT / "online_hybrid_reconciliation_lock.sha256"
ROUTE_DISPOSITIONS = frozenset({"exact-hybrid-candidate", "profile-certification-required", "requires-review"})
RESULT_DISPOSITIONS = ROUTE_DISPOSITIONS | {"profile-certified-hybrid-candidate"}
VALUE_KINDS = frozenset({"date", "decimal", "integer", "material_key", "text"})
ISSUE_CODE_RE = re.compile(r"[A-Z][A-Z0-9_]{2,95}\Z")
FIELD_RE = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}\Z")
MAX_ENTITIES = 5_000_000
MAX_API_PAGES = 10_000
MAX_API_PAGE_BYTES = 20 * 1024 * 1024
MAX_ROUTE_AUTHORITY_BYTES = 128 * 1024
GLOBALLY_EXACT_ROUTES = frozenset({"invoice", "materials_movement", "storage_input_order"})
PROFILE_CERTIFIABLE_ROUTES = frozenset({"retail_sale", "transfer_invoice"})

EXPECTED_ROUTE_IDENTITIES = MappingProxyType(
    {
        "invoice": ("outbound_invoice_line", "sourceRowId", "source_row_id"),
        "materials_movement": ("material_movement", "sourceRowId", "source_row_id"),
        "retail_sale": ("outbound_invoice_line", "sourceRowId", "source_row_id"),
        "storage_input_order": ("material_receipt", "sourceRowId", "source_row_id"),
        "transfer_invoice": ("outbound_invoice_line", "sourceRowId", "source_row_id"),
    }
)
EXPECTED_TRANSACTION_FIELDS = (
    "isn",
    "date",
    "documentNumber",
    "type",
    "debitAccount",
    "creditAccount",
    "amount",
    "currencyAmount",
)
EXPECTED_ROUTE_CONTROLS = MappingProxyType(
    {
        "invoice": {
            "header": {
                "documentDate": ("date", "date"),
                "documentNumber": ("document_number", "text"),
                "documentState": ("document_state", "integer"),
                "documentTotalAmount": ("amount", "decimal"),
            },
            "line": {
                "discountPercent": ("discount", "decimal"),
                "expenseAccount": ("expense_account", "text"),
                "incomeAccount": ("income_account", "text"),
                "itemId": ("source_item_id", "integer"),
                "itemName": ("item_name", "text"),
                "itemType": ("source_item_type", "integer"),
                "lineAmount": ("amount", "decimal"),
                "quantity": ("quantity", "decimal"),
                "sourceRowId": ("source_row_id", "integer"),
                "sourceRowNumber": ("source_row_number", "integer"),
                "unit": ("unit_brief", "text"),
                "unitPrice": ("unit_price", "decimal"),
                "warehouseCode": ("storage_code", "text"),
            },
        },
        "materials_movement": {
            "header": {
                "documentDate": ("date", "date"),
                "documentNumber": ("document_number", "text"),
                "documentState": ("document_state", "integer"),
            },
            "line": {
                "itemId": ("item_key", "material_key"),
                "lineAmount": ("amount", "decimal"),
                "quantity": ("quantity", "decimal"),
                "sourceRowId": ("source_row_id", "integer"),
            },
        },
        "retail_sale": {
            "header": {
                "documentDate": ("date", "date"),
                "documentNumber": ("document_number", "text"),
                "documentState": ("document_state", "integer"),
                "documentTotalAmount": ("amount", "decimal"),
            },
            "line": {
                "discountPercent": ("discount", "decimal"),
                "expenseAccount": ("expense_account", "text"),
                "incomeAccount": ("income_account", "text"),
                "itemId": ("source_item_id", "integer"),
                "itemName": ("item_name", "text"),
                "itemType": ("source_item_type", "integer"),
                "lineAmount": ("amount", "decimal"),
                "quantity": ("quantity", "decimal"),
                "sourceRowId": ("source_row_id", "integer"),
                "sourceRowNumber": ("source_row_number", "integer"),
                "unit": ("unit_brief", "text"),
                "unitPrice": ("unit_price", "decimal"),
                "warehouseCode": ("storage_code", "text"),
            },
        },
        "storage_input_order": {
            "header": {
                "documentDate": ("date", "date"),
                "documentNumber": ("document_number", "text"),
                "documentState": ("document_state", "integer"),
                "documentTotalAmount": ("amount", "decimal"),
            },
            "line": {
                "itemId": ("item_key", "material_key"),
                "lineAmount": ("amount", "decimal"),
                "quantity": ("quantity", "decimal"),
                "sourceRowId": ("source_row_id", "integer"),
                "sourceRowNumber": ("source_row_number", "integer"),
                "unitPrice": ("unit_cost", "decimal"),
            },
        },
        "transfer_invoice": {
            "header": {
                "documentDate": ("date", "date"),
                "documentNumber": ("document_number", "text"),
                "documentState": ("document_state", "integer"),
                "documentTotalAmount": ("amount", "decimal"),
            },
            "line": {
                "discountPercent": ("discount", "decimal"),
                "itemId": ("source_item_id", "integer"),
                "itemName": ("item_name", "text"),
                "itemType": ("source_item_type", "integer"),
                "lineAmount": ("amount", "decimal"),
                "quantity": ("quantity", "decimal"),
                "sourceRowId": ("source_row_id", "integer"),
                "sourceRowNumber": ("source_row_number", "integer"),
                "unit": ("unit_brief", "text"),
                "unitPrice": ("unit_price", "decimal"),
                "warehouseCode": ("storage_code", "text"),
            },
        },
    }
)
EXPECTED_LINEAGE_TABLES = MappingProxyType(
    {
        "document": ("DOCUMENTS",),
        "journal": ("ENTRIES", "ENTRIES"),
        "material_movement": ("MTMOVELIST",),
        "material_receipt": ("MTINCOMELIST",),
        "outbound_invoice_line": ("MTINVOICELIST",),
    }
)


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("Armsoft hybrid reconciliation contract contains a duplicate object key")
        result[key] = value
    return result


def _canonical_isn(value: Any, *, field: str) -> str:
    if not isinstance(value, str):
        raise SourceError(f"{field} must be a UUID")
    try:
        return str(uuid.UUID(value)).upper()
    except ValueError as exc:
        raise SourceError(f"{field} must be a UUID") from exc


def _entity_set_sha256(entities: Sequence[Entity]) -> str:
    return digest(
        [
            {
                "entity_type": entity.entity_type,
                "entity_key": entity.entity_key,
                "content_sha256": entity.content_sha256,
            }
            for entity in sorted(entities, key=lambda item: (item.entity_type, item.entity_key, item.content_sha256))
        ]
    )


@dataclass(frozen=True)
class HybridControlBinding:
    source_field: str
    target_field: str
    value_kind: str


@dataclass(frozen=True)
class HybridRouteBinding:
    route: str
    disposition: str
    reason: str
    target_entity_type: str | None
    api_identity_field: str | None
    target_identity_field: str | None
    api_line_collection: str | None
    header_controls: Mapping[str, HybridControlBinding]
    line_controls: Mapping[str, HybridControlBinding]


@dataclass(frozen=True)
class HybridReconciliationContract:
    version: str
    digest: str
    online_contract_sha256: str
    document_detail_contract_sha256: str
    sql_mirror_contract_sha256: str
    routes: Mapping[str, HybridRouteBinding]
    transaction_control_fields: tuple[str, ...]

    @classmethod
    def load(
        cls,
        lock_path: Path = DEFAULT_HYBRID_RECONCILIATION_LOCK,
        digest_path: Path = DEFAULT_HYBRID_RECONCILIATION_DIGEST,
        *,
        online_contract: AccountantApiContract | None = None,
        document_contract: AccountantDocumentDetailContract | None = None,
        mirror_contract: MirrorContract | None = None,
    ) -> HybridReconciliationContract:
        online_contract = online_contract or AccountantApiContract.load(DEFAULT_ONLINE_LOCK, DEFAULT_ONLINE_DIGEST)
        document_contract = document_contract or AccountantDocumentDetailContract.load(
            DEFAULT_DOCUMENT_DETAIL_LOCK, DEFAULT_DOCUMENT_DETAIL_DIGEST
        )
        mirror_contract = mirror_contract or MirrorContract.load()
        try:
            raw = lock_path.read_bytes()
            expected, filename = digest_path.read_text(encoding="ascii").strip().split("  ", 1)
            payload = json.loads(raw, object_pairs_hook=_strict_object)
        except ContractError:
            raise
        except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
            raise ContractError("Armsoft hybrid reconciliation contract cannot be loaded") from exc
        actual = hashlib.sha256(raw).hexdigest()
        if filename != lock_path.name or not SHA256_RE.fullmatch(expected) or actual != expected:
            raise ContractError("Armsoft hybrid reconciliation contract digest does not match")
        expected_top = {
            "contract_version",
            "controls",
            "document_detail_contract_sha256",
            "online_contract_sha256",
            "routes",
            "schema_version",
            "source_family",
            "sql_mirror_contract_sha256",
            "transaction_control",
        }
        expected_controls = {
            "amount_only_links_permitted": False,
            "api_only_finance_publication_permitted": False,
            "closed_source_session_required": True,
            "exact_customer_identity_required": True,
            "exact_document_type_required": True,
            "exact_row_business_identity_required": True,
            "native_odoo_accounting_writes": False,
            "production_publication_permitted": False,
            "raw_page_hashes_required": True,
            "sql_journal_identity_authoritative": True,
            "unsupported_routes_quarantined": True,
        }
        if (
            not isinstance(payload, dict)
            or set(payload) != expected_top
            or payload.get("schema_version") != 1
            or payload.get("contract_version") != "0.4.0"
            or payload.get("source_family") != "armsoft-accountant9-rest-over-authoritative-sql-mirror"
            or payload.get("online_contract_sha256") != online_contract.digest
            or payload.get("document_detail_contract_sha256") != document_contract.digest
            or payload.get("sql_mirror_contract_sha256") != mirror_contract.digest
            or payload.get("controls") != expected_controls
        ):
            raise ContractError("Armsoft hybrid reconciliation contract identity or safety boundary drifted")

        transaction = payload.get("transaction_control")
        if (
            not isinstance(transaction, dict)
            or set(transaction) != {"control_fields", "dataset", "identity_claim", "request_policy", "row_coalescing"}
            or transaction.get("dataset") != "transactions"
            or transaction.get("request_policy") != "unfiltered_bounded_date_window"
            or transaction.get("identity_claim") != "control_multiset_only"
            or transaction.get("row_coalescing") is not False
            or tuple(transaction.get("control_fields", ())) != EXPECTED_TRANSACTION_FIELDS
        ):
            raise ContractError("Armsoft hybrid transaction-control contract drifted")
        operation = online_contract.operations["transactions"]
        if not set(EXPECTED_TRANSACTION_FIELDS) <= set(operation.required_row_fields):
            raise ContractError("Armsoft online transaction operation lacks required hybrid controls")

        raw_routes = payload.get("routes")
        if not isinstance(raw_routes, dict) or set(raw_routes) != set(document_contract.operations):
            raise ContractError("Armsoft hybrid route inventory is incomplete")
        routes: dict[str, HybridRouteBinding] = {}
        route_keys = {
            "api_identity_field",
            "disposition",
            "header_controls",
            "line_controls",
            "reason",
            "target_entity_type",
            "target_identity_field",
        }
        for route, value in raw_routes.items():
            if not isinstance(value, dict) or set(value) != route_keys:
                raise ContractError(f"Armsoft hybrid route {route} is invalid")
            disposition = value.get("disposition")
            reason = value.get("reason")
            target_entity_type = value.get("target_entity_type")
            api_identity_field = value.get("api_identity_field")
            target_identity_field = value.get("target_identity_field")
            if disposition not in ROUTE_DISPOSITIONS or not isinstance(reason, str) or not reason.strip():
                raise ContractError(f"Armsoft hybrid route {route} is invalid")
            header_controls = cls._controls(value.get("header_controls"), label=f"{route} header")
            line_controls = cls._controls(value.get("line_controls"), label=f"{route} line")
            expected_identity = EXPECTED_ROUTE_IDENTITIES.get(route)
            if expected_identity is None:
                if (
                    disposition != "requires-review"
                    or target_entity_type is not None
                    or api_identity_field is not None
                    or target_identity_field is not None
                    or header_controls
                    or line_controls
                ):
                    raise ContractError(f"Armsoft unsupported hybrid route {route} claims a projection")
            else:
                expected_disposition = (
                    "exact-hybrid-candidate" if route in GLOBALLY_EXACT_ROUTES else "profile-certification-required"
                )
                if route not in GLOBALLY_EXACT_ROUTES | PROFILE_CERTIFIABLE_ROUTES:
                    raise ContractError(f"Armsoft hybrid route {route} has no authority policy")
                if (
                    disposition != expected_disposition
                    or (target_entity_type, api_identity_field, target_identity_field) != expected_identity
                    or api_identity_field not in document_contract.operations[route].line_field_map.values()
                    or target_entity_type not in {"material_receipt", "material_movement", "outbound_invoice_line"}
                    or not header_controls
                    or not line_controls
                    or api_identity_field not in line_controls
                    or line_controls[api_identity_field].target_field != target_identity_field
                    or {
                        source: (binding.target_field, binding.value_kind)
                        for source, binding in header_controls.items()
                    }
                    != EXPECTED_ROUTE_CONTROLS[route]["header"]
                    or {source: (binding.target_field, binding.value_kind) for source, binding in line_controls.items()}
                    != EXPECTED_ROUTE_CONTROLS[route]["line"]
                ):
                    raise ContractError(f"Armsoft exact hybrid route {route} identity drifted")
            routes[route] = HybridRouteBinding(
                route=route,
                disposition=disposition,
                reason=reason.strip(),
                target_entity_type=target_entity_type,
                api_identity_field=api_identity_field,
                target_identity_field=target_identity_field,
                api_line_collection=document_contract.operations[route].line_collection,
                header_controls=MappingProxyType(header_controls),
                line_controls=MappingProxyType(line_controls),
            )
        return cls(
            version=payload["contract_version"],
            digest=actual,
            online_contract_sha256=online_contract.digest,
            document_detail_contract_sha256=document_contract.digest,
            sql_mirror_contract_sha256=mirror_contract.digest,
            routes=MappingProxyType(routes),
            transaction_control_fields=EXPECTED_TRANSACTION_FIELDS,
        )

    @staticmethod
    def _controls(value: Any, *, label: str) -> dict[str, HybridControlBinding]:
        if not isinstance(value, dict):
            raise ContractError(f"Armsoft hybrid {label} controls are invalid")
        result: dict[str, HybridControlBinding] = {}
        target_fields: set[str] = set()
        for source_field, spec in value.items():
            if (
                not isinstance(source_field, str)
                or not FIELD_RE.fullmatch(source_field)
                or not isinstance(spec, dict)
                or set(spec) != {"target_field", "value_kind"}
                or not isinstance(spec.get("target_field"), str)
                or not FIELD_RE.fullmatch(spec["target_field"])
                or spec.get("value_kind") not in VALUE_KINDS
                or spec["target_field"] in target_fields
            ):
                raise ContractError(f"Armsoft hybrid {label} controls are invalid")
            target_fields.add(spec["target_field"])
            result[source_field] = HybridControlBinding(
                source_field=source_field,
                target_field=spec["target_field"],
                value_kind=spec["value_kind"],
            )
        return result


@dataclass(frozen=True)
class HybridRouteAuthorityBinding:
    route: str
    document_types: tuple[str, ...]
    target_entity_type: str
    source_table: str
    evidence_sha256: str

    def __post_init__(self) -> None:
        canonical_types: list[str] = []
        for value in self.document_types:
            if not isinstance(value, str):
                raise ContractError("Armsoft hybrid route authority document type is invalid")
            try:
                canonical = str(integer(value, field="route authority document type", signed=False))
            except SourceError as exc:
                raise ContractError("Armsoft hybrid route authority document type is invalid") from exc
            canonical_types.append(canonical)
        if (
            not self.route
            or self.route not in PROFILE_CERTIFIABLE_ROUTES
            or not canonical_types
            or tuple(sorted(set(canonical_types), key=int)) != tuple(canonical_types)
            or not FIELD_RE.fullmatch(self.target_entity_type)
            or re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", self.source_table) is None
            or SHA256_RE.fullmatch(self.evidence_sha256) is None
        ):
            raise ContractError("Armsoft hybrid route authority binding is invalid")


@dataclass(frozen=True)
class HybridRouteAuthority:
    authority_id: str
    authority_generation: int
    profile_id: str
    profile_generation: int
    source_company_code: str
    source_product: str
    source_edition: str
    source_version: str
    source_build: str
    base_profile_sha256: str
    document_profile_sha256: str
    hybrid_contract_sha256: str
    sql_mirror_contract_sha256: str
    profile_admission_receipt_sha256: str
    route_bindings: Mapping[str, HybridRouteAuthorityBinding]

    def __post_init__(self) -> None:
        if (
            not SAFE_ID.fullmatch(self.authority_id)
            or not SAFE_ID.fullmatch(self.profile_id)
            or not SAFE_ID.fullmatch(self.source_company_code)
            or isinstance(self.authority_generation, bool)
            or not isinstance(self.authority_generation, int)
            or not 1 <= self.authority_generation <= 1_000_000
            or isinstance(self.profile_generation, bool)
            or not isinstance(self.profile_generation, int)
            or not 1 <= self.profile_generation <= 1_000_000
            or not isinstance(self.route_bindings, Mapping)
            or not self.route_bindings
        ):
            raise ContractError("Armsoft hybrid route authority identity is invalid")
        for value in (self.source_product, self.source_edition, self.source_version, self.source_build):
            if (
                not isinstance(value, str)
                or not value
                or value != value.strip()
                or len(value) > 128
                or any(ord(character) < 32 or ord(character) == 127 for character in value)
            ):
                raise ContractError("Armsoft hybrid route authority source identity is invalid")
        for value in (
            self.base_profile_sha256,
            self.document_profile_sha256,
            self.hybrid_contract_sha256,
            self.sql_mirror_contract_sha256,
            self.profile_admission_receipt_sha256,
        ):
            if SHA256_RE.fullmatch(value) is None:
                raise ContractError("Armsoft hybrid route authority digest is invalid")
        normalized: dict[str, HybridRouteAuthorityBinding] = {}
        for route, binding in self.route_bindings.items():
            if route != binding.route or route in normalized:
                raise ContractError("Armsoft hybrid route authority inventory is invalid")
            normalized[route] = binding
        object.__setattr__(self, "route_bindings", MappingProxyType(dict(sorted(normalized.items()))))

    @property
    def digest(self) -> str:
        return digest(self.as_dict())

    def as_dict(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "authority_id": self.authority_id,
            "authority_generation": self.authority_generation,
            "profile_id": self.profile_id,
            "profile_generation": self.profile_generation,
            "source_company_code": self.source_company_code,
            "source_product": self.source_product,
            "source_edition": self.source_edition,
            "source_version": self.source_version,
            "source_build": self.source_build,
            "base_profile_sha256": self.base_profile_sha256,
            "document_profile_sha256": self.document_profile_sha256,
            "hybrid_contract_sha256": self.hybrid_contract_sha256,
            "sql_mirror_contract_sha256": self.sql_mirror_contract_sha256,
            "profile_admission_receipt_sha256": self.profile_admission_receipt_sha256,
            "route_bindings": {
                route: {
                    "document_types": list(binding.document_types),
                    "target_entity_type": binding.target_entity_type,
                    "source_table": binding.source_table,
                    "evidence_sha256": binding.evidence_sha256,
                }
                for route, binding in self.route_bindings.items()
            },
            "amount_only_links_permitted": False,
            "approved_read_only": True,
            "native_odoo_accounting_writes": False,
            "production_publication_permitted": False,
            "source_writes": False,
        }

    def validate(
        self,
        *,
        document_profile: AccountantDocumentDetailProfile,
        contract: HybridReconciliationContract,
    ) -> None:
        if (
            self.profile_id != document_profile.profile_id
            or self.profile_generation != document_profile.profile_generation
            or self.base_profile_sha256 != document_profile.base_profile_sha256
            or self.document_profile_sha256 != document_profile.digest
            or self.hybrid_contract_sha256 != contract.digest
            or self.sql_mirror_contract_sha256 != contract.sql_mirror_contract_sha256
        ):
            raise ContractError("Armsoft hybrid route authority is not bound to the exact customer contracts")
        for route, binding in self.route_bindings.items():
            route_contract = contract.routes.get(route)
            if (
                route_contract is None
                or route_contract.disposition != "profile-certification-required"
                or route_contract.target_entity_type != binding.target_entity_type
                or route_contract.target_entity_type not in EXPECTED_LINEAGE_TABLES
                or EXPECTED_LINEAGE_TABLES[route_contract.target_entity_type] != (binding.source_table,)
                or any(document_profile.document_type_routes.get(value) != route for value in binding.document_types)
            ):
                raise ContractError("Armsoft hybrid route authority claims an uncertified route mapping")

    def validate_source(self, hydration: DocumentDetailHydration) -> None:
        source = hydration.source_bundle
        if (
            source.profile_id != self.profile_id
            or source.source_company_code != self.source_company_code
            or source.source_product != self.source_product
            or source.source_edition != self.source_edition
            or source.source_version != self.source_version
            or source.source_build != self.source_build
        ):
            raise ContractError("Armsoft hybrid route authority source identity drifted")

    def authorizes(self, *, route: str, document_type: str) -> bool:
        binding = self.route_bindings.get(route)
        return binding is not None and document_type in binding.document_types

    @classmethod
    def load(
        cls,
        path: Path,
        *,
        document_profile: AccountantDocumentDetailProfile,
        contract: HybridReconciliationContract,
    ) -> HybridRouteAuthority:
        expanded = Path(path).expanduser()
        if not expanded.is_absolute():
            raise ContractError("Armsoft hybrid route authority must use an absolute path")
        candidate = Path(os.path.abspath(str(expanded)))
        flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        try:
            descriptor = os.open(candidate, flags)
        except OSError as exc:
            raise ContractError("Armsoft hybrid route authority cannot be opened") from exc
        try:
            before = os.fstat(descriptor)
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_uid != os.getuid()
                or stat.S_IMODE(before.st_mode) != 0o600
                or not 0 < before.st_size <= MAX_ROUTE_AUTHORITY_BYTES
            ):
                raise ContractError("Armsoft hybrid route authority must be an owner-only mode 0600 file")
            raw = b""
            while len(raw) <= MAX_ROUTE_AUTHORITY_BYTES:
                chunk = os.read(descriptor, min(64 * 1024, MAX_ROUTE_AUTHORITY_BYTES + 1 - len(raw)))
                if not chunk:
                    break
                raw += chunk
            after = os.fstat(descriptor)
            if (
                before.st_dev != after.st_dev
                or before.st_ino != after.st_ino
                or before.st_size != after.st_size
                or before.st_mtime_ns != after.st_mtime_ns
                or len(raw) != after.st_size
            ):
                raise ContractError("Armsoft hybrid route authority changed while it was read")
        finally:
            os.close(descriptor)
        if len(raw) > MAX_ROUTE_AUTHORITY_BYTES:
            raise ContractError("Armsoft hybrid route authority exceeds its size bound")
        try:
            payload = json.loads(raw.decode("utf-8"), object_pairs_hook=_strict_object)
        except ContractError:
            raise
        except (UnicodeError, ValueError, json.JSONDecodeError) as exc:
            raise ContractError("Armsoft hybrid route authority cannot be parsed") from exc
        expected = {
            "approved_read_only",
            "authority_generation",
            "authority_id",
            "base_profile_sha256",
            "document_profile_sha256",
            "hybrid_contract_sha256",
            "native_odoo_accounting_writes",
            "profile_admission_receipt_sha256",
            "profile_generation",
            "profile_id",
            "production_publication_permitted",
            "route_bindings",
            "schema_version",
            "source_build",
            "source_company_code",
            "source_edition",
            "source_product",
            "source_version",
            "source_writes",
            "sql_mirror_contract_sha256",
            "amount_only_links_permitted",
        }
        controls = {
            "amount_only_links_permitted": False,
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
            or not isinstance(payload.get("route_bindings"), dict)
        ):
            raise ContractError("Armsoft hybrid route authority shape or safety controls drifted")
        bindings: dict[str, HybridRouteAuthorityBinding] = {}
        for route, value in payload["route_bindings"].items():
            if (
                not isinstance(value, dict)
                or set(value) != {"document_types", "evidence_sha256", "source_table", "target_entity_type"}
                or not isinstance(value.get("document_types"), list)
            ):
                raise ContractError("Armsoft hybrid route authority binding shape is invalid")
            bindings[route] = HybridRouteAuthorityBinding(
                route=route,
                document_types=tuple(value["document_types"]),
                target_entity_type=value["target_entity_type"],
                source_table=value["source_table"],
                evidence_sha256=value["evidence_sha256"],
            )
        authority = cls(
            authority_id=payload["authority_id"],
            authority_generation=payload["authority_generation"],
            profile_id=payload["profile_id"],
            profile_generation=payload["profile_generation"],
            source_company_code=payload["source_company_code"],
            source_product=payload["source_product"],
            source_edition=payload["source_edition"],
            source_version=payload["source_version"],
            source_build=payload["source_build"],
            base_profile_sha256=payload["base_profile_sha256"],
            document_profile_sha256=payload["document_profile_sha256"],
            hybrid_contract_sha256=payload["hybrid_contract_sha256"],
            sql_mirror_contract_sha256=payload["sql_mirror_contract_sha256"],
            profile_admission_receipt_sha256=payload["profile_admission_receipt_sha256"],
            route_bindings=MappingProxyType(bindings),
        )
        authority.validate(document_profile=document_profile, contract=contract)
        return authority


@dataclass(frozen=True)
class HybridReconciliationIssue:
    route: str
    document_isn: str
    source_identity: str
    target_identity: str | None
    rule_code: str
    field: str | None
    expected: str | None
    observed: str | None
    contract_sha256: str

    def __post_init__(self) -> None:
        if (
            not self.route
            or _canonical_isn(self.document_isn, field="hybrid issue document ISN") != self.document_isn
            or not SHA256_RE.fullmatch(self.source_identity)
            or (self.target_identity is not None and not 0 < len(self.target_identity) <= 512)
            or not ISSUE_CODE_RE.fullmatch(self.rule_code)
            or (self.field is not None and not FIELD_RE.fullmatch(self.field))
            or not SHA256_RE.fullmatch(self.contract_sha256)
        ):
            raise ContractError("Armsoft hybrid reconciliation issue is invalid")

    @property
    def fingerprint(self) -> str:
        return digest(
            {
                "route": self.route,
                "document_isn": self.document_isn,
                "source_identity": self.source_identity,
                "target_identity": self.target_identity,
                "rule_code": self.rule_code,
                "field": self.field,
                "expected": self.expected,
                "observed": self.observed,
                "contract_sha256": self.contract_sha256,
            }
        )


@dataclass(frozen=True)
class HybridTraceLink:
    source_identity_sha256: str
    target_entity_type: str
    target_entity_key: str
    target_content_sha256: str
    exact_key_sha256: str
    control_set_sha256: str
    amount_only_link_used: bool = False

    def __post_init__(self) -> None:
        if (
            not SHA256_RE.fullmatch(self.source_identity_sha256)
            or not FIELD_RE.fullmatch(self.target_entity_type)
            or not self.target_entity_key
            or not SHA256_RE.fullmatch(self.target_content_sha256)
            or not SHA256_RE.fullmatch(self.exact_key_sha256)
            or not SHA256_RE.fullmatch(self.control_set_sha256)
            or self.amount_only_link_used is not False
        ):
            raise ContractError("Armsoft hybrid trace link is invalid")


@dataclass(frozen=True)
class HybridDocumentReconciliation:
    profile_id: str
    source_company_code: str
    document_isn: str
    document_type: str
    route: str
    source_bundle_sha256: str
    sql_entity_set_sha256: str
    contract_sha256: str
    route_authority_sha256: str | None
    disposition: str
    document_entity_key: str | None
    journal_entity_keys: tuple[str, ...]
    line_links: tuple[HybridTraceLink, ...]
    issues: tuple[HybridReconciliationIssue, ...]
    candidate_projection_eligible: bool
    production_publication_eligible: bool = False
    native_odoo_accounting_writes: bool = False

    def __post_init__(self) -> None:
        expected_eligible = (
            self.disposition in {"exact-hybrid-candidate", "profile-certified-hybrid-candidate"}
            and self.document_entity_key is not None
            and bool(self.journal_entity_keys)
            and bool(self.line_links)
            and not self.issues
        )
        if (
            not SAFE_ID.fullmatch(self.profile_id)
            or not SAFE_ID.fullmatch(self.source_company_code)
            or not self.route
            or _canonical_isn(self.document_isn, field="hybrid report document ISN") != self.document_isn
            or self.disposition not in RESULT_DISPOSITIONS
            or not SHA256_RE.fullmatch(self.source_bundle_sha256)
            or not SHA256_RE.fullmatch(self.sql_entity_set_sha256)
            or not SHA256_RE.fullmatch(self.contract_sha256)
            or (self.route_authority_sha256 is not None and SHA256_RE.fullmatch(self.route_authority_sha256) is None)
            or ((self.disposition == "profile-certified-hybrid-candidate") != (self.route_authority_sha256 is not None))
            or tuple(sorted(self.journal_entity_keys)) != self.journal_entity_keys
            or tuple(sorted(self.line_links, key=lambda item: item.target_entity_key)) != self.line_links
            or len({item.target_entity_key for item in self.line_links}) != len(self.line_links)
            or tuple(sorted(self.issues, key=lambda item: item.fingerprint)) != self.issues
            or self.candidate_projection_eligible is not expected_eligible
            or self.production_publication_eligible is not False
            or self.native_odoo_accounting_writes is not False
        ):
            raise ContractError("Armsoft hybrid document reconciliation is invalid")

    @property
    def content_sha256(self) -> str:
        return digest(self.as_dict(include_content_sha256=False))

    def as_dict(self, *, include_content_sha256: bool = True) -> dict[str, Any]:
        value = {
            "schema_version": 2,
            "profile_id": self.profile_id,
            "source_company_code": self.source_company_code,
            "document_isn": self.document_isn,
            "document_type": self.document_type,
            "route": self.route,
            "source_bundle_sha256": self.source_bundle_sha256,
            "sql_entity_set_sha256": self.sql_entity_set_sha256,
            "contract_sha256": self.contract_sha256,
            "route_authority_sha256": self.route_authority_sha256,
            "disposition": self.disposition,
            "document_entity_key": self.document_entity_key,
            "journal_entity_keys": list(self.journal_entity_keys),
            "line_links": [
                {
                    "source_identity_sha256": item.source_identity_sha256,
                    "target_entity_type": item.target_entity_type,
                    "target_entity_key": item.target_entity_key,
                    "target_content_sha256": item.target_content_sha256,
                    "exact_key_sha256": item.exact_key_sha256,
                    "control_set_sha256": item.control_set_sha256,
                    "amount_only_link_used": item.amount_only_link_used,
                }
                for item in self.line_links
            ],
            "issue_fingerprints": [item.fingerprint for item in self.issues],
            "candidate_projection_eligible": self.candidate_projection_eligible,
            "production_publication_eligible": self.production_publication_eligible,
            "native_odoo_accounting_writes": self.native_odoo_accounting_writes,
        }
        if include_content_sha256:
            value["content_sha256"] = digest(value)
        return value


def _canonical_control(value: Any, *, kind: str, field: str) -> Any:
    if kind == "date":
        return date_text(value, field=field)
    if kind == "decimal":
        return decimal(value, field=field)
    if kind == "integer":
        return integer(value, field=field)
    if kind == "material_key":
        if isinstance(value, str) and re.fullmatch(r"material:[0-9]+", value):
            return value
        return f"material:{integer(value, field=field)}"
    if kind == "text":
        return text(value, field=field, maximum=4096)
    raise ContractError("Armsoft hybrid control kind is not supported")


def _display_control(value: Any) -> str:
    if value is None:
        return "<missing>"
    return format(value, "f") if hasattr(value, "is_finite") else str(value)


def _validate_api_source_evidence(bundle: ApiDatasetBundle) -> None:
    """Reject incomplete or detached raw API evidence before reconciliation."""

    if bundle.session_closed is not True:
        raise ContractError("Armsoft hybrid reconciliation requires a closed API source session")
    if not bundle.pages or len(bundle.pages) > MAX_API_PAGES:
        raise ContractError("Armsoft hybrid reconciliation API page count is outside its bound")
    for expected_index, page in enumerate(bundle.pages):
        if page.page_index != expected_index:
            raise ContractError("Armsoft hybrid reconciliation API pages are not contiguous")
        if (
            not isinstance(page.raw_body, bytes)
            or not 0 < len(page.raw_body) <= MAX_API_PAGE_BYTES
            or page.response_bytes != len(page.raw_body)
            or page.response_sha256 != hashlib.sha256(page.raw_body).hexdigest()
            or not SHA256_RE.fullmatch(page.request_sha256)
        ):
            raise ContractError("Armsoft hybrid reconciliation raw API page evidence is invalid")
    for row in bundle.rows:
        if (
            not SHA256_RE.fullmatch(row.source_position)
            or not SHA256_RE.fullmatch(row.content_sha256)
            or (row.business_identity_sha256 is not None and not SHA256_RE.fullmatch(row.business_identity_sha256))
        ):
            raise ContractError("Armsoft hybrid reconciliation projected row identity is invalid")


def _lineage_is_exact(entity: Entity) -> bool:
    expected_tables = EXPECTED_LINEAGE_TABLES.get(entity.entity_type)
    if expected_tables is None or len(entity.lineage) != len(expected_tables):
        return False
    observed_tables: list[str] = []
    for item in entity.lineage:
        if (
            not isinstance(item, Mapping)
            or set(item) != {"table", "identity_sha256", "content_sha256"}
            or not isinstance(item["table"], str)
            or not SHA256_RE.fullmatch(str(item["identity_sha256"]))
            or not SHA256_RE.fullmatch(str(item["content_sha256"]))
        ):
            return False
        observed_tables.append(item["table"])
    return tuple(sorted(observed_tables)) == tuple(sorted(expected_tables))


def reconcile_hybrid_document(
    hydration: DocumentDetailHydration,
    entities: Sequence[Entity],
    *,
    document_profile: AccountantDocumentDetailProfile,
    sql_profile_id: str,
    sql_source_company_code: str,
    contract: HybridReconciliationContract | None = None,
    route_authority: HybridRouteAuthority | None = None,
) -> HybridDocumentReconciliation:
    """Bind one signed REST document to exact SQL-normalized identities.

    A passing result is a non-publishing candidate trace certificate. It does
    not authorize a cursor advance or financial-reporting activation.
    """

    active = contract or HybridReconciliationContract.load()
    _validate_api_source_evidence(hydration.source_bundle)
    if len(entities) > MAX_ENTITIES:
        raise ContractError("Armsoft hybrid SQL entity set exceeds its bounded contract")
    if hydration.source_bundle.contract_sha256 != active.document_detail_contract_sha256:
        raise ContractError("Armsoft hybrid document evidence is bound to a different detail contract")
    if hydration.source_bundle.publication_eligible is not False:
        raise ContractError("Armsoft hybrid document evidence unexpectedly claims publication eligibility")
    if (
        hydration.source_bundle.profile_id != sql_profile_id
        or hydration.source_bundle.source_company_code != sql_source_company_code
    ):
        raise ContractError("Armsoft hybrid document sources do not share the exact customer identity")
    if (
        not isinstance(document_profile, AccountantDocumentDetailProfile)
        or document_profile.profile_id != sql_profile_id
        or document_profile.base_profile_sha256 != hydration.source_bundle.profile_sha256
        or document_profile.document_contract_sha256 != active.document_detail_contract_sha256
        or hydration.source_bundle.request_parameters.get("documentDetailProfileSha256") != document_profile.digest
    ):
        raise ContractError("Armsoft hybrid document evidence is not bound to the exact customer profile")
    if hydration.line_count > document_profile.maximum_lines_per_document:
        raise ContractError("Armsoft hybrid document line count exceeds the exact customer profile limit")
    route = active.routes.get(hydration.route)
    if route is None:
        raise ContractError("Armsoft hybrid document route is not contract-locked")
    document_isn = _canonical_isn(hydration.document_isn, field="documentIsn")
    document_type = str(integer(hydration.document_type, field="documentType", signed=False))
    if document_profile.document_type_routes.get(document_type) != hydration.route:
        raise ContractError("Armsoft hybrid document type is not bound to the requested route by the customer profile")
    if (
        hydration.source_bundle.request_parameters.get("documentIsn") != hydration.document_isn
        or str(hydration.source_bundle.request_parameters.get("documentType")) != document_type
        or hydration.source_bundle.request_parameters.get("route") != hydration.route
    ):
        raise ContractError("Armsoft hybrid document request identity drifted")
    if route.disposition == "profile-certification-required" and route_authority is not None:
        route_authority.validate(document_profile=document_profile, contract=active)
        route_authority.validate_source(hydration)
    source_rows = tuple(hydration.source_bundle.rows)
    header_rows = [row for row in source_rows if row.values.get("recordKind") == "header"]
    line_rows = [row for row in source_rows if row.values.get("recordKind") == "line"]
    source_header_identity = (
        header_rows[0].business_identity_sha256
        if len(header_rows) == 1 and header_rows[0].business_identity_sha256 is not None
        else digest({"document_isn": document_isn, "route": hydration.route, "record_kind": "header"})
    )
    issues: list[HybridReconciliationIssue] = []

    def issue(
        rule_code: str,
        *,
        source_identity: str = source_header_identity,
        target_identity: str | None = None,
        field: str | None = None,
        expected: Any = None,
        observed: Any = None,
    ) -> None:
        issues.append(
            HybridReconciliationIssue(
                route=hydration.route,
                document_isn=document_isn,
                source_identity=source_identity,
                target_identity=target_identity,
                rule_code=rule_code,
                field=field,
                expected=None if expected is None else _display_control(expected),
                observed=None if observed is None else _display_control(observed),
                contract_sha256=active.digest,
            )
        )

    for row in source_rows:
        if row.content_sha256 != digest(dict(row.values)):
            issue(
                "HYBRID_API_ROW_CONTENT_HASH_INVALID",
                source_identity=row.business_identity_sha256 or row.content_sha256,
                expected=digest(dict(row.values)),
                observed=row.content_sha256,
            )
        record_kind = row.values.get("recordKind")
        if record_kind not in {"header", "line"}:
            issue(
                "HYBRID_API_RECORD_KIND_INVALID",
                source_identity=row.business_identity_sha256 or row.content_sha256,
                field="recordKind",
                expected="header or line",
                observed=record_kind,
            )
        try:
            row_document_isn = _canonical_isn(row.values.get("documentIsn"), field="row.documentIsn")
        except SourceError as exc:
            issue(
                "HYBRID_API_DOCUMENT_IDENTITY_INVALID",
                source_identity=row.business_identity_sha256 or row.content_sha256,
                field="documentIsn",
                observed=str(exc),
            )
        else:
            if row_document_isn != document_isn:
                issue(
                    "HYBRID_API_DOCUMENT_IDENTITY_MISMATCH",
                    source_identity=row.business_identity_sha256 or row.content_sha256,
                    field="documentIsn",
                    expected=document_isn,
                    observed=row_document_isn,
                )
        if row.values.get("documentRoute") != hydration.route:
            issue(
                "HYBRID_API_DOCUMENT_ROUTE_MISMATCH",
                source_identity=row.business_identity_sha256 or row.content_sha256,
                field="documentRoute",
                expected=hydration.route,
                observed=row.values.get("documentRoute"),
            )
        try:
            row_document_type = str(integer(row.values.get("documentType"), field="row.documentType", signed=False))
        except SourceError as exc:
            issue(
                "HYBRID_API_DOCUMENT_TYPE_INVALID",
                source_identity=row.business_identity_sha256 or row.content_sha256,
                field="documentType",
                observed=str(exc),
            )
        else:
            if row_document_type != document_type:
                issue(
                    "HYBRID_API_DOCUMENT_TYPE_MISMATCH",
                    source_identity=row.business_identity_sha256 or row.content_sha256,
                    field="documentType",
                    expected=document_type,
                    observed=row_document_type,
                )
    if len(header_rows) != 1:
        issue("HYBRID_DOCUMENT_HEADER_CARDINALITY_INVALID", expected=1, observed=len(header_rows))
    elif header_rows[0].business_identity_sha256 != digest(
        {
            "dataset": hydration.source_bundle.dataset,
            "identity": {"documentIsn": document_isn, "recordKind": "header"},
        }
    ):
        issue(
            "HYBRID_API_HEADER_BUSINESS_IDENTITY_INVALID",
            source_identity=header_rows[0].business_identity_sha256 or header_rows[0].content_sha256,
            expected="exact document ISN header identity",
            observed=header_rows[0].business_identity_sha256,
        )
    if hydration.line_count != len(line_rows):
        issue("HYBRID_DOCUMENT_LINE_CARDINALITY_INVALID", expected=hydration.line_count, observed=len(line_rows))
    resolved_disposition = route.disposition
    route_authority_sha256: str | None = None
    if route.disposition == "profile-certification-required":
        if route_authority is None or not route_authority.authorizes(
            route=hydration.route,
            document_type=document_type,
        ):
            issue(
                "HYBRID_DOCUMENT_ROUTE_AUTHORITY_REQUIRED",
                expected=route.reason,
                observed=f"{hydration.route}:{document_type}",
            )
        else:
            resolved_disposition = "profile-certified-hybrid-candidate"
            route_authority_sha256 = route_authority.digest
    elif route.disposition != "exact-hybrid-candidate":
        issue("HYBRID_DOCUMENT_ROUTE_REQUIRES_REVIEW", expected=route.reason, observed=hydration.route)
    if resolved_disposition not in {"exact-hybrid-candidate", "profile-certified-hybrid-candidate"}:
        return HybridDocumentReconciliation(
            profile_id=hydration.source_bundle.profile_id,
            source_company_code=hydration.source_bundle.source_company_code,
            document_isn=document_isn,
            document_type=hydration.document_type,
            route=hydration.route,
            source_bundle_sha256=hydration.source_bundle.content_sha256,
            sql_entity_set_sha256=_entity_set_sha256(entities),
            contract_sha256=active.digest,
            route_authority_sha256=None,
            disposition=resolved_disposition,
            document_entity_key=None,
            journal_entity_keys=(),
            line_links=(),
            issues=tuple(sorted(issues, key=lambda item: item.fingerprint)),
            candidate_projection_eligible=False,
        )

    expected_document_key = f"document:{document_isn}"
    by_identity: defaultdict[tuple[str, str], list[Entity]] = defaultdict(list)
    for entity in entities:
        by_identity[(entity.entity_type, entity.entity_key)].append(entity)
    for (entity_type, entity_key), duplicates in sorted(by_identity.items()):
        if len(duplicates) > 1:
            issue(
                "HYBRID_SQL_ENTITY_IDENTITY_AMBIGUOUS",
                target_identity=f"{entity_type}:{entity_key}",
                expected=1,
                observed=len(duplicates),
            )

    document_matches: list[Entity] = []
    for entity in entities:
        if entity.entity_type != "document":
            continue
        try:
            source_isn = _canonical_isn(entity.payload.get("source_isn"), field="document.source_isn")
        except SourceError:
            continue
        if source_isn == document_isn:
            document_matches.append(entity)
    document_entity = document_matches[0] if len(document_matches) == 1 else None
    if not document_matches:
        issue("HYBRID_SQL_DOCUMENT_MISSING", target_identity=expected_document_key)
    elif len(document_matches) > 1:
        issue(
            "HYBRID_SQL_DOCUMENT_AMBIGUOUS",
            target_identity=expected_document_key,
            expected=1,
            observed=len(document_matches),
        )
    elif document_entity is not None and document_entity.entity_key != expected_document_key:
        issue(
            "HYBRID_SQL_DOCUMENT_KEY_INVALID",
            target_identity=document_entity.entity_key,
            expected=expected_document_key,
            observed=document_entity.entity_key,
        )
    if document_entity is not None and not _lineage_is_exact(document_entity):
        issue(
            "HYBRID_SQL_LINEAGE_INVALID",
            target_identity=document_entity.entity_key,
            expected="DOCUMENTS immutable raw lineage",
            observed="invalid",
        )
    if document_entity is not None:
        try:
            sql_document_type = str(
                integer(
                    document_entity.payload.get("document_type"),
                    field="document.document_type",
                    signed=False,
                )
            )
        except SourceError as exc:
            issue(
                "HYBRID_SQL_DOCUMENT_TYPE_INVALID",
                target_identity=document_entity.entity_key,
                field="document_type",
                observed=str(exc),
            )
        else:
            if sql_document_type != document_type:
                issue(
                    "HYBRID_SQL_DOCUMENT_TYPE_MISMATCH",
                    target_identity=document_entity.entity_key,
                    field="document_type",
                    expected=document_type,
                    observed=sql_document_type,
                )

    if document_entity is not None and len(header_rows) == 1:
        for binding in route.header_controls.values():
            _compare_control(
                source=header_rows[0].values,
                target=document_entity.payload,
                binding=binding,
                issue=issue,
                source_identity=source_header_identity,
                target_identity=document_entity.entity_key,
                scope="HEADER",
            )

    journal_keys: list[str] = []
    journal_trans: set[int] = set()
    for entity in entities:
        if entity.entity_type != "journal":
            continue
        raw_base = entity.payload.get("source_base")
        belongs_by_base = isinstance(raw_base, str) and raw_base.upper() == document_isn
        if entity.payload.get("document_key") != expected_document_key and not belongs_by_base:
            continue
        journal_keys.append(entity.entity_key)
        if not _lineage_is_exact(entity):
            issue(
                "HYBRID_SQL_LINEAGE_INVALID",
                target_identity=entity.entity_key,
                expected="two exact ENTRIES raw sides",
                observed="invalid",
            )
        try:
            source_isn = _canonical_isn(entity.payload.get("source_isn"), field="journal.source_isn")
            source_base = _canonical_isn(entity.payload.get("source_base"), field="journal.source_base")
            source_trans = integer(entity.payload.get("source_trans"), field="journal.source_trans", signed=False)
        except SourceError as exc:
            issue(
                "HYBRID_SQL_JOURNAL_IDENTITY_INVALID",
                target_identity=entity.entity_key,
                observed=str(exc),
            )
            continue
        expected_key = f"journal:{document_isn}:{source_trans}"
        if (
            source_base != document_isn
            or source_isn != document_isn
            or entity.payload.get("document_key") != expected_document_key
            or entity.entity_key != expected_key
            or entity.payload.get("source_sides") != [0, 1]
            or entity.payload.get("amount_only_link_used") is not False
        ):
            issue(
                "HYBRID_SQL_JOURNAL_IDENTITY_INVALID",
                target_identity=entity.entity_key,
                expected=expected_key,
                observed=entity.entity_key,
            )
        if source_trans in journal_trans:
            issue(
                "HYBRID_SQL_JOURNAL_TRANS_AMBIGUOUS",
                target_identity=entity.entity_key,
                expected="unique fTRANS within fBASE",
                observed=source_trans,
            )
        journal_trans.add(source_trans)
        if entity.payload.get("financial_reporting_eligible") is not True:
            issue(
                "HYBRID_SQL_JOURNAL_NOT_REPORTING_ELIGIBLE",
                target_identity=entity.entity_key,
                expected=True,
                observed=entity.payload.get("financial_reporting_eligible"),
            )
    if not journal_keys:
        issue(
            "HYBRID_SQL_JOURNAL_LINK_MISSING",
            target_identity=expected_document_key,
            expected="at least one exact (fBASE, fTRANS, fDBCR) pair",
            observed=0,
        )

    assert route.target_entity_type is not None
    assert route.api_identity_field is not None
    assert route.target_identity_field is not None
    assert route.api_line_collection is not None
    target_lines: defaultdict[int, list[Entity]] = defaultdict(list)
    for entity in entities:
        if entity.entity_type != route.target_entity_type:
            continue
        if entity.payload.get("document_key") != expected_document_key:
            continue
        try:
            target_id = integer(
                entity.payload.get(route.target_identity_field),
                field=f"{route.target_entity_type}.{route.target_identity_field}",
                signed=False,
            )
        except SourceError as exc:
            issue(
                "HYBRID_SQL_LINE_IDENTITY_INVALID",
                target_identity=entity.entity_key,
                field=route.target_identity_field,
                observed=str(exc),
            )
            continue
        target_lines[target_id].append(entity)

    source_line_ids: set[int] = set()
    links: list[HybridTraceLink] = []
    if not line_rows:
        issue("HYBRID_DOCUMENT_LINES_EMPTY", expected="at least one exact source line", observed=0)
    for row in line_rows:
        row_issue_start = len(issues)
        source_identity = row.business_identity_sha256 or row.content_sha256
        if row.business_identity_sha256 is None:
            issue(
                "HYBRID_API_LINE_BUSINESS_IDENTITY_MISSING",
                source_identity=source_identity,
                expected="document ISN plus system rowId identity hash",
                observed="missing",
            )
        try:
            source_id = integer(
                row.values.get(route.api_identity_field),
                field=f"REST.{route.api_identity_field}",
                signed=False,
            )
        except SourceError as exc:
            issue(
                "HYBRID_API_LINE_IDENTITY_INVALID",
                source_identity=source_identity,
                field=route.api_identity_field,
                observed=str(exc),
            )
            continue
        if source_id in source_line_ids:
            issue(
                "HYBRID_API_LINE_IDENTITY_AMBIGUOUS",
                source_identity=source_identity,
                field=route.api_identity_field,
                expected="unique within document",
                observed=source_id,
            )
        source_line_ids.add(source_id)
        if row.values.get("lineCollection") != route.api_line_collection:
            issue(
                "HYBRID_API_LINE_COLLECTION_MISMATCH",
                source_identity=source_identity,
                field="lineCollection",
                expected=route.api_line_collection,
                observed=row.values.get("lineCollection"),
            )
        expected_source_identity = digest(
            {
                "dataset": hydration.source_bundle.dataset,
                "identity": {
                    "documentIsn": document_isn,
                    "lineCollection": route.api_line_collection,
                    "rowId": source_id,
                },
            }
        )
        if row.business_identity_sha256 != expected_source_identity:
            issue(
                "HYBRID_API_LINE_BUSINESS_IDENTITY_INVALID",
                source_identity=source_identity,
                field=route.api_identity_field,
                expected=expected_source_identity,
                observed=row.business_identity_sha256,
            )
        matches = target_lines.get(source_id, [])
        expected_target_key = f"{route.target_entity_type}:{document_isn}:{source_id}"
        if not matches:
            issue(
                "HYBRID_SQL_LINE_MISSING",
                source_identity=source_identity,
                target_identity=expected_target_key,
                field=route.api_identity_field,
                expected=source_id,
                observed="missing",
            )
            continue
        if len(matches) > 1:
            issue(
                "HYBRID_SQL_LINE_IDENTITY_AMBIGUOUS",
                source_identity=source_identity,
                target_identity=expected_target_key,
                expected=1,
                observed=len(matches),
            )
            continue
        target = matches[0]
        if not _lineage_is_exact(target):
            issue(
                "HYBRID_SQL_LINEAGE_INVALID",
                source_identity=source_identity,
                target_identity=target.entity_key,
                expected=f"{EXPECTED_LINEAGE_TABLES[route.target_entity_type][0]} immutable raw lineage",
                observed="invalid",
            )
        if target.entity_key != expected_target_key or target.payload.get("amount_only_link_used") is not False:
            issue(
                "HYBRID_SQL_LINE_KEY_INVALID",
                source_identity=source_identity,
                target_identity=target.entity_key,
                expected=expected_target_key,
                observed=target.entity_key,
            )
        compared_controls: dict[str, Any] = {}
        for binding in route.line_controls.values():
            result = _compare_control(
                source=row.values,
                target=target.payload,
                binding=binding,
                issue=issue,
                source_identity=source_identity,
                target_identity=target.entity_key,
                scope="LINE",
            )
            if result is not None:
                compared_controls[binding.source_field] = result
        if len(issues) == row_issue_start:
            links.append(
                HybridTraceLink(
                    source_identity_sha256=source_identity,
                    target_entity_type=route.target_entity_type,
                    target_entity_key=target.entity_key,
                    target_content_sha256=target.content_sha256,
                    exact_key_sha256=digest({"document_isn": document_isn, route.api_identity_field: source_id}),
                    control_set_sha256=digest(compared_controls),
                    amount_only_link_used=False,
                )
            )
    for target_id, matches in sorted(target_lines.items()):
        if target_id not in source_line_ids:
            for target in matches:
                issue(
                    "HYBRID_API_LINE_MISSING",
                    target_identity=target.entity_key,
                    field=route.target_identity_field,
                    expected=target_id,
                    observed="missing",
                )

    sorted_issues = tuple(sorted(issues, key=lambda item: item.fingerprint))
    sorted_links = tuple(sorted(links, key=lambda item: item.target_entity_key))
    eligible = (
        not sorted_issues
        and document_entity is not None
        and bool(journal_keys)
        and len(sorted_links) == len(line_rows) == len(target_lines)
    )
    return HybridDocumentReconciliation(
        profile_id=hydration.source_bundle.profile_id,
        source_company_code=hydration.source_bundle.source_company_code,
        document_isn=document_isn,
        document_type=hydration.document_type,
        route=hydration.route,
        source_bundle_sha256=hydration.source_bundle.content_sha256,
        sql_entity_set_sha256=_entity_set_sha256(entities),
        contract_sha256=active.digest,
        route_authority_sha256=route_authority_sha256,
        disposition=resolved_disposition,
        document_entity_key=document_entity.entity_key if document_entity is not None else None,
        journal_entity_keys=tuple(sorted(journal_keys)),
        line_links=sorted_links,
        issues=sorted_issues,
        candidate_projection_eligible=eligible,
    )


def _compare_control(
    *,
    source: Mapping[str, Any],
    target: Mapping[str, Any],
    binding: HybridControlBinding,
    issue,
    source_identity: str,
    target_identity: str,
    scope: str,
) -> Any | None:
    source_present = binding.source_field in source and source[binding.source_field] is not None
    target_present = binding.target_field in target and target[binding.target_field] is not None
    if not source_present:
        issue(
            f"HYBRID_{scope}_SOURCE_CONTROL_MISSING",
            source_identity=source_identity,
            target_identity=target_identity,
            field=binding.source_field,
            expected="present",
            observed="missing",
        )
        return None
    if not target_present:
        issue(
            f"HYBRID_{scope}_TARGET_CONTROL_MISSING",
            source_identity=source_identity,
            target_identity=target_identity,
            field=binding.target_field,
            expected="present",
            observed="missing",
        )
        return None
    try:
        source_value = _canonical_control(
            source[binding.source_field], kind=binding.value_kind, field=f"REST.{binding.source_field}"
        )
    except SourceError as exc:
        issue(
            f"HYBRID_{scope}_SOURCE_CONTROL_INVALID",
            source_identity=source_identity,
            target_identity=target_identity,
            field=binding.source_field,
            observed=str(exc),
        )
        return None
    try:
        target_value = _canonical_control(
            target[binding.target_field], kind=binding.value_kind, field=f"SQL.{binding.target_field}"
        )
    except SourceError as exc:
        issue(
            f"HYBRID_{scope}_TARGET_CONTROL_INVALID",
            source_identity=source_identity,
            target_identity=target_identity,
            field=binding.target_field,
            observed=str(exc),
        )
        return None
    if source_value != target_value:
        issue(
            f"HYBRID_{scope}_CONTROL_MISMATCH",
            source_identity=source_identity,
            target_identity=target_identity,
            field=binding.source_field,
            expected=target_value,
            observed=source_value,
        )
        return None
    return source_value


@dataclass(frozen=True)
class HybridControlDelta:
    control_sha256: str
    api_count: int
    sql_count: int

    def __post_init__(self) -> None:
        if (
            not SHA256_RE.fullmatch(self.control_sha256)
            or isinstance(self.api_count, bool)
            or not isinstance(self.api_count, int)
            or self.api_count < 0
            or isinstance(self.sql_count, bool)
            or not isinstance(self.sql_count, int)
            or self.sql_count < 0
            or self.api_count == self.sql_count
        ):
            raise ContractError("Armsoft hybrid transaction delta is invalid")


@dataclass(frozen=True)
class HybridTransactionReconciliation:
    profile_id: str
    source_company_code: str
    source_bundle_sha256: str
    sql_entity_set_sha256: str
    contract_sha256: str
    window_start: str
    window_end: str
    api_row_count: int
    sql_row_count: int
    invalid_api_rows: tuple[str, ...]
    invalid_sql_rows: tuple[str, ...]
    deltas: tuple[HybridControlDelta, ...]
    controls_passed: bool
    production_publication_eligible: bool = False

    def __post_init__(self) -> None:
        expected_passed = not self.invalid_api_rows and not self.invalid_sql_rows and not self.deltas
        if (
            not SAFE_ID.fullmatch(self.profile_id)
            or not SAFE_ID.fullmatch(self.source_company_code)
            or not SHA256_RE.fullmatch(self.source_bundle_sha256)
            or not SHA256_RE.fullmatch(self.sql_entity_set_sha256)
            or not SHA256_RE.fullmatch(self.contract_sha256)
            or date_text(self.window_start, field="hybrid transaction window start") != self.window_start
            or date_text(self.window_end, field="hybrid transaction window end") != self.window_end
            or self.window_start > self.window_end
            or isinstance(self.api_row_count, bool)
            or not isinstance(self.api_row_count, int)
            or self.api_row_count < 0
            or isinstance(self.sql_row_count, bool)
            or not isinstance(self.sql_row_count, int)
            or self.sql_row_count < 0
            or tuple(sorted(self.invalid_api_rows)) != self.invalid_api_rows
            or tuple(sorted(self.invalid_sql_rows)) != self.invalid_sql_rows
            or any(not SHA256_RE.fullmatch(item) for item in self.invalid_api_rows)
            or any(not SHA256_RE.fullmatch(item) for item in self.invalid_sql_rows)
            or tuple(sorted(self.deltas, key=lambda item: item.control_sha256)) != self.deltas
            or self.controls_passed is not expected_passed
            or self.production_publication_eligible is not False
        ):
            raise ContractError("Armsoft hybrid transaction reconciliation is invalid")

    @property
    def content_sha256(self) -> str:
        return digest(
            {
                "profile_id": self.profile_id,
                "source_company_code": self.source_company_code,
                "source_bundle_sha256": self.source_bundle_sha256,
                "sql_entity_set_sha256": self.sql_entity_set_sha256,
                "contract_sha256": self.contract_sha256,
                "window_start": self.window_start,
                "window_end": self.window_end,
                "api_row_count": self.api_row_count,
                "sql_row_count": self.sql_row_count,
                "invalid_api_rows": list(self.invalid_api_rows),
                "invalid_sql_rows": list(self.invalid_sql_rows),
                "deltas": [
                    {
                        "control_sha256": item.control_sha256,
                        "api_count": item.api_count,
                        "sql_count": item.sql_count,
                    }
                    for item in self.deltas
                ],
                "controls_passed": self.controls_passed,
                "production_publication_eligible": self.production_publication_eligible,
            }
        )


def reconcile_hybrid_transaction_controls(
    bundle: ApiDatasetBundle,
    entities: Sequence[Entity],
    *,
    sql_profile_id: str,
    sql_source_company_code: str,
    contract: HybridReconciliationContract | None = None,
) -> HybridTransactionReconciliation:
    """Compare an unfiltered REST transaction window with SQL journals as a multiset.

    The result is an independent control only. It never claims REST row identity.
    """

    active = contract or HybridReconciliationContract.load()
    _validate_api_source_evidence(bundle)
    if len(entities) > MAX_ENTITIES:
        raise ContractError("Armsoft hybrid SQL entity set exceeds its bounded contract")
    if bundle.dataset != "transactions" or bundle.contract_sha256 != active.online_contract_sha256:
        raise ContractError("Armsoft hybrid transaction evidence is not bound to the exact online contract")
    if bundle.profile_id != sql_profile_id or bundle.source_company_code != sql_source_company_code:
        raise ContractError("Armsoft hybrid transaction sources do not share the exact customer identity")
    if bundle.publication_eligible is not False:
        raise ContractError("Armsoft hybrid transaction evidence unexpectedly claims publication eligibility")
    allowed_parameters = {"startDate", "endDate", "pageSize"}
    if (
        not {"startDate", "endDate"} <= set(bundle.request_parameters)
        or not set(bundle.request_parameters) <= allowed_parameters
    ):
        raise ContractError("Armsoft hybrid transaction control requires an unfiltered bounded date window")
    start = dt.date.fromisoformat(date_text(bundle.request_parameters["startDate"], field="startDate"))
    end = dt.date.fromisoformat(date_text(bundle.request_parameters["endDate"], field="endDate"))
    if start > end:
        raise ContractError("Armsoft hybrid transaction control date window is invalid")

    api_counter: Counter[str] = Counter()
    invalid_rows: list[str] = []
    for row in bundle.rows:
        if row.content_sha256 != digest(dict(row.values)):
            invalid_rows.append(row.business_identity_sha256 or row.content_sha256)
            continue
        try:
            control = _api_transaction_control(row.values)
        except SourceError:
            invalid_rows.append(row.business_identity_sha256 or row.content_sha256)
            continue
        api_counter[digest(control)] += 1

    document_candidates: defaultdict[str, list[Entity]] = defaultdict(list)
    for entity in entities:
        if entity.entity_type == "document":
            document_candidates[entity.entity_key].append(entity)
    sql_counter: Counter[str] = Counter()
    sql_count = 0
    invalid_sql_rows: list[str] = []
    for entity in entities:
        if entity.entity_type != "journal":
            continue
        try:
            journal_date = dt.date.fromisoformat(date_text(entity.payload.get("date"), field="journal.date"))
        except SourceError:
            invalid_sql_rows.append(digest({"entity_key": entity.entity_key, "reason": "date"}))
            continue
        if not start <= journal_date <= end:
            continue
        candidates = document_candidates.get(str(entity.payload.get("document_key")), [])
        if len(candidates) != 1 or not _lineage_is_exact(entity) or not _lineage_is_exact(candidates[0]):
            invalid_sql_rows.append(digest({"entity_key": entity.entity_key, "reason": "identity_or_lineage"}))
            sql_count += 1
            continue
        try:
            sql_control = _sql_transaction_control(entity, candidates[0])
        except SourceError:
            invalid_sql_rows.append(digest({"entity_key": entity.entity_key, "reason": "control"}))
            sql_count += 1
            continue
        sql_counter[digest(sql_control)] += 1
        sql_count += 1
    deltas = tuple(
        HybridControlDelta(
            control_sha256=key,
            api_count=api_counter.get(key, 0),
            sql_count=sql_counter.get(key, 0),
        )
        for key in sorted(set(api_counter) | set(sql_counter))
        if api_counter.get(key, 0) != sql_counter.get(key, 0)
    )
    invalid = tuple(sorted(invalid_rows))
    invalid_sql = tuple(sorted(invalid_sql_rows))
    return HybridTransactionReconciliation(
        profile_id=bundle.profile_id,
        source_company_code=bundle.source_company_code,
        source_bundle_sha256=bundle.content_sha256,
        sql_entity_set_sha256=_entity_set_sha256(entities),
        contract_sha256=active.digest,
        window_start=start.isoformat(),
        window_end=end.isoformat(),
        api_row_count=len(bundle.rows),
        sql_row_count=sql_count,
        invalid_api_rows=invalid,
        invalid_sql_rows=invalid_sql,
        deltas=deltas,
        controls_passed=not invalid and not invalid_sql and not deltas,
        production_publication_eligible=False,
    )


def _api_transaction_control(values: Mapping[str, Any]) -> dict[str, Any]:
    for field in EXPECTED_TRANSACTION_FIELDS:
        if field not in values or values[field] is None:
            raise SourceError(f"transactions.{field} is required")
    return {
        "source_isn": _canonical_isn(values["isn"], field="transactions.isn"),
        "date": date_text(values["date"], field="transactions.date"),
        "document_number": text(values["documentNumber"], field="transactions.documentNumber", maximum=12),
        "document_type": integer(values["type"], field="transactions.type", signed=False),
        "debit_account": text(values["debitAccount"], field="transactions.debitAccount", required=True, maximum=12),
        "credit_account": text(values["creditAccount"], field="transactions.creditAccount", required=True, maximum=12),
        "amount": format(decimal(values["amount"], field="transactions.amount"), "f"),
        "currency_amount": format(decimal(values["currencyAmount"], field="transactions.currencyAmount"), "f"),
    }


def _sql_transaction_control(journal: Entity, document: Entity) -> dict[str, Any]:
    return {
        "source_isn": _canonical_isn(journal.payload.get("source_isn"), field="journal.source_isn"),
        "date": date_text(journal.payload.get("date"), field="journal.date"),
        "document_number": text(journal.payload.get("document_number"), field="journal.document_number", maximum=12),
        "document_type": integer(document.payload.get("document_type"), field="document.document_type", signed=False),
        "debit_account": text(
            journal.payload.get("debit_account"), field="journal.debit_account", required=True, maximum=12
        ),
        "credit_account": text(
            journal.payload.get("credit_account"), field="journal.credit_account", required=True, maximum=12
        ),
        "amount": format(decimal(journal.payload.get("amount"), field="journal.amount"), "f"),
        "currency_amount": format(
            decimal(journal.payload.get("currency_amount"), field="journal.currency_amount"), "f"
        ),
    }


__all__ = [
    "DEFAULT_HYBRID_RECONCILIATION_DIGEST",
    "DEFAULT_HYBRID_RECONCILIATION_LOCK",
    "HybridControlBinding",
    "HybridControlDelta",
    "HybridDocumentReconciliation",
    "HybridReconciliationContract",
    "HybridReconciliationIssue",
    "HybridRouteBinding",
    "HybridRouteAuthority",
    "HybridRouteAuthorityBinding",
    "HybridTraceLink",
    "HybridTransactionReconciliation",
    "reconcile_hybrid_document",
    "reconcile_hybrid_transaction_controls",
]
