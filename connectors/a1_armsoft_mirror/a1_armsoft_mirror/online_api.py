"""Contract-locked, read-only Armsoft Accountant 9 API candidate.

This module deliberately stops at immutable page evidence and minimized rows.
It cannot publish into the SQL mirror or any Odoo model until an exact customer
mapping and source-to-A1 reconciliation profile is separately certified.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import os
import re
import ssl
import stat
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from functools import cached_property
from pathlib import Path
from types import MappingProxyType
from typing import Any, Protocol

from .canonical import canonical_json, date_text, digest, timestamp_text
from .errors import AuthorizationError, ContractError, ReconciliationError, SourceError

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ONLINE_LOCK = PACKAGE_ROOT / "online_contract_lock.json"
DEFAULT_ONLINE_DIGEST = PACKAGE_ROOT / "online_contract_lock.sha256"
SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
SAFE_VERSION = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+() /:-]{0,127}\Z")
SAFE_FIELD = re.compile(r"[A-Za-z][A-Za-z0-9]{0,95}\Z")
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
DOCUMENT_DETAIL_GET_PATH_RE = re.compile(
    r"/v1/documents/(?:invoice|materialskitting|materialsmovement|memorialorder|paymentorder|retailsale|"
    r"storageinputorder|transferinvoice)/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z"
)
MAX_PROFILE_BYTES = 128 * 1024
MAX_SECRET_BYTES = 16 * 1024
RETRYABLE_STATUSES = frozenset({429, 502, 503, 504})
ALLOWED_LANGUAGES = frozenset({"hy-AM", "en-US", "ru-RU"})
WINDOW_MODES = frozenset({"as_of", "date_range", "full_snapshot", "modified_since"})
IDENTITY_POLICIES = frozenset({"strict", "control_multiset"})

EXPECTED_OPERATIONS = MappingProxyType(
    {
        "accounts_balances": ("POST", "/v1/reports/accountsbalances", "/v1/reports/accountsbalances/nextpage"),
        "accounts_turnover": ("POST", "/v1/reports/accountsturnover", "/v1/reports/accountsturnover/nextpage"),
        "documents": ("POST", "/v1/journals/alldocuments", "/v1/journals/alldocuments/nextpage"),
        "material_balances": ("POST", "/v1/reports/materialsbalances", "/v1/reports/materialsbalances/nextpage"),
        "material_operations": (
            "POST",
            "/v1/reports/materialsoperationsjournal",
            "/v1/reports/materialsoperationsjournal/nextpage",
        ),
        "materials": ("POST", "/v1/directories/materials/list", "/v1/directories/materials/list/nextpage"),
        "partner_balances": ("POST", "/v1/reports/partnersbalances", "/v1/reports/partnersbalances/nextpage"),
        "partner_transactions": (
            "POST",
            "/v1/reports/partnerstransactions",
            "/v1/reports/partnerstransactions/nextpage",
        ),
        "partners": ("POST", "/v1/directories/partners/list", "/v1/directories/partners/list/nextpage"),
        "received_items_services": (
            "POST",
            "/v1/reports/storageinputordersandreceivedservices",
            "/v1/reports/storageinputordersandreceivedservices/nextpage",
        ),
        "services": ("POST", "/v1/directories/services/list", "/v1/directories/services/list/nextpage"),
        "storages": ("GET", "/v1/directories/storages", None),
        "transactions": ("POST", "/v1/reports/transactions", "/v1/reports/transactions/nextpage"),
    }
)


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _owner_file_bytes(path: Path, *, label: str, maximum: int) -> bytes:
    expanded = Path(path).expanduser()
    if not expanded.is_absolute():
        raise ContractError(f"{label} must use an absolute path")
    candidate = Path(os.path.abspath(str(expanded)))
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(candidate, flags)
    except OSError as exc:
        raise ContractError(f"{label} cannot be opened") from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != os.getuid()
            or stat.S_IMODE(before.st_mode) != 0o600
            or not 0 < before.st_size <= maximum
        ):
            raise ContractError(f"{label} must be an owner-only mode 0600 regular file")
        payload = b""
        while len(payload) <= maximum:
            chunk = os.read(descriptor, min(64 * 1024, maximum + 1 - len(payload)))
            if not chunk:
                break
            payload += chunk
        after = os.fstat(descriptor)

        def identity(value: os.stat_result) -> tuple[int, int, int, int]:
            return value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns

        if len(payload) > maximum or identity(before) != identity(after):
            raise ContractError(f"{label} changed while it was read")
        return payload
    finally:
        os.close(descriptor)


def _string_tuple(value: Any, *, field_name: str, allow_empty: bool = True) -> tuple[str, ...]:
    if not isinstance(value, list) or (not allow_empty and not value):
        raise ContractError(f"Armsoft API {field_name} is invalid")
    if any(not isinstance(item, str) or not SAFE_FIELD.fullmatch(item) for item in value):
        raise ContractError(f"Armsoft API {field_name} is invalid")
    if len(set(value)) != len(value):
        raise ContractError(f"Armsoft API {field_name} contains duplicates")
    return tuple(value)


@dataclass(frozen=True)
class ApiOperationContract:
    dataset: str
    method: str
    path: str
    next_path: str | None
    pagination: bool
    window_mode: str
    allowed_parameters: tuple[str, ...]
    required_parameters: tuple[str, ...]
    required_row_fields: tuple[str, ...]
    projection_fields: tuple[str, ...]
    identity_policy: str
    identity_fields: tuple[str, ...]
    cursor_field: str | None


@dataclass(frozen=True)
class AccountantApiContract:
    version: str
    digest: str
    source_family: str
    base_url: str
    version_method: str
    version_path: str
    api_key_header: str
    openapi_url: str
    openapi_sha256: str
    official_documentation: str
    requests_per_window: int
    window_seconds: int
    maximum_requested_page_size: int
    maximum_response_page_rows: int
    maximum_request_bytes: int
    maximum_response_bytes: int
    maximum_pages: int
    maximum_rows_per_dataset: int
    maximum_retries: int
    maximum_timeout_seconds: int
    forbidden_projection_fields: frozenset[str]
    operations: Mapping[str, ApiOperationContract]

    @classmethod
    def load(
        cls,
        lock_path: Path = DEFAULT_ONLINE_LOCK,
        digest_path: Path = DEFAULT_ONLINE_DIGEST,
    ) -> AccountantApiContract:
        try:
            raw = lock_path.read_bytes()
            expected, filename = digest_path.read_text(encoding="ascii").strip().split("  ", 1)
            payload = json.loads(raw, object_pairs_hook=_strict_object)
        except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
            raise ContractError("Armsoft API contract cannot be loaded") from exc
        actual = hashlib.sha256(raw).hexdigest()
        if filename != lock_path.name or not SHA256_RE.fullmatch(expected) or expected != actual:
            raise ContractError("Armsoft API contract digest does not match")
        expected_top = {
            "api_key_header",
            "base_url",
            "contract_version",
            "forbidden_projection_fields",
            "limits",
            "official_documentation",
            "openapi_sha256",
            "openapi_url",
            "operations",
            "schema_version",
            "source_family",
            "version_method",
            "version_path",
        }
        if not isinstance(payload, dict) or set(payload) != expected_top or payload.get("schema_version") != 1:
            raise ContractError("Armsoft API contract shape is invalid")
        if (
            payload.get("contract_version") != "0.1.0"
            or payload.get("source_family") != "armsoft-accountant9-public-rest"
            or payload.get("base_url") != "https://api.armsoft.am/accountant"
            or payload.get("version_method") != "GET"
            or payload.get("version_path") != "/api/Version"
            or payload.get("api_key_header") != "apiKey"
            or payload.get("openapi_url") != "https://api.armsoft.am/accountant/swagger/v1/swagger.json"
            or payload.get("official_documentation") != "https://online.armsoft.am/acc7/rest_api_general_info.htm"
            or not isinstance(payload.get("openapi_sha256"), str)
            or not SHA256_RE.fullmatch(payload["openapi_sha256"])
        ):
            raise ContractError("Armsoft API identity or safety boundary drifted")
        limits = payload.get("limits")
        expected_limits = {
            "maximum_requested_page_size",
            "maximum_response_page_rows",
            "maximum_pages",
            "maximum_request_bytes",
            "maximum_response_bytes",
            "maximum_retries",
            "maximum_rows_per_dataset",
            "maximum_timeout_seconds",
            "requests_per_window",
            "window_seconds",
        }
        if not isinstance(limits, dict) or set(limits) != expected_limits:
            raise ContractError("Armsoft API limits are invalid")
        numeric_limits = {
            "requests_per_window": (1, 45),
            "window_seconds": (1, 3),
            "maximum_requested_page_size": (1, 1000),
            "maximum_response_page_rows": (1, 5000),
            "maximum_request_bytes": (1024, 20 * 1024 * 1024),
            "maximum_response_bytes": (1024, 20 * 1024 * 1024),
            "maximum_pages": (1, 10_000),
            "maximum_rows_per_dataset": (1, 5_000_000),
            "maximum_retries": (0, 5),
            "maximum_timeout_seconds": (1, 120),
        }
        for name, (minimum, maximum) in numeric_limits.items():
            value = limits.get(name)
            if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
                raise ContractError(f"Armsoft API limit {name} is invalid")
        forbidden = _string_tuple(payload.get("forbidden_projection_fields"), field_name="forbidden fields")
        raw_operations = payload.get("operations")
        if not isinstance(raw_operations, dict) or set(raw_operations) != set(EXPECTED_OPERATIONS):
            raise ContractError("Armsoft API read-operation inventory is incomplete")
        operations: dict[str, ApiOperationContract] = {}
        expected_operation_fields = {
            "allowed_parameters",
            "cursor_field",
            "identity_fields",
            "identity_policy",
            "method",
            "next_path",
            "pagination",
            "path",
            "projection_fields",
            "required_parameters",
            "required_row_fields",
            "window_mode",
        }
        for dataset, raw_operation in raw_operations.items():
            if not isinstance(raw_operation, dict) or set(raw_operation) != expected_operation_fields:
                raise ContractError(f"Armsoft API operation {dataset} is invalid")
            method, path, next_path = EXPECTED_OPERATIONS[dataset]
            pagination = next_path is not None
            if (
                raw_operation.get("method") != method
                or raw_operation.get("path") != path
                or raw_operation.get("next_path") != next_path
                or raw_operation.get("pagination") is not pagination
                or raw_operation.get("window_mode") not in WINDOW_MODES
                or raw_operation.get("identity_policy") not in IDENTITY_POLICIES
            ):
                raise ContractError(f"Armsoft API allowlist operation {dataset} drifted")
            allowed = _string_tuple(raw_operation.get("allowed_parameters"), field_name="allowed parameters")
            required_parameters = _string_tuple(
                raw_operation.get("required_parameters"), field_name="required parameters"
            )
            required_fields = _string_tuple(
                raw_operation.get("required_row_fields"), field_name="required row fields", allow_empty=False
            )
            projection = _string_tuple(
                raw_operation.get("projection_fields"), field_name="projection fields", allow_empty=False
            )
            identity = _string_tuple(raw_operation.get("identity_fields"), field_name="identity fields")
            cursor_field = raw_operation.get("cursor_field")
            if cursor_field is not None and (
                not isinstance(cursor_field, str) or not SAFE_FIELD.fullmatch(cursor_field)
            ):
                raise ContractError(f"Armsoft API cursor field for {dataset} is invalid")
            if (
                not set(required_parameters) <= set(allowed)
                or not set(required_fields) <= set(projection)
                or not set(identity) <= set(required_fields)
                or (cursor_field is not None and cursor_field not in projection)
                or set(projection) & set(forbidden)
            ):
                raise ContractError(f"Armsoft API minimized projection for {dataset} is unsafe")
            identity_policy = raw_operation["identity_policy"]
            if (identity_policy == "strict") is not bool(identity):
                raise ContractError(f"Armsoft API identity policy for {dataset} is invalid")
            operations[dataset] = ApiOperationContract(
                dataset=dataset,
                method=method,
                path=path,
                next_path=next_path,
                pagination=pagination,
                window_mode=raw_operation["window_mode"],
                allowed_parameters=allowed,
                required_parameters=required_parameters,
                required_row_fields=required_fields,
                projection_fields=projection,
                identity_policy=identity_policy,
                identity_fields=identity,
                cursor_field=cursor_field,
            )
        return cls(
            version=payload["contract_version"],
            digest=actual,
            source_family=payload["source_family"],
            base_url=payload["base_url"],
            version_method=payload["version_method"],
            version_path=payload["version_path"],
            api_key_header=payload["api_key_header"],
            openapi_url=payload["openapi_url"],
            openapi_sha256=payload["openapi_sha256"],
            official_documentation=payload["official_documentation"],
            requests_per_window=limits["requests_per_window"],
            window_seconds=limits["window_seconds"],
            maximum_requested_page_size=limits["maximum_requested_page_size"],
            maximum_response_page_rows=limits["maximum_response_page_rows"],
            maximum_request_bytes=limits["maximum_request_bytes"],
            maximum_response_bytes=limits["maximum_response_bytes"],
            maximum_pages=limits["maximum_pages"],
            maximum_rows_per_dataset=limits["maximum_rows_per_dataset"],
            maximum_retries=limits["maximum_retries"],
            maximum_timeout_seconds=limits["maximum_timeout_seconds"],
            forbidden_projection_fields=frozenset(forbidden),
            operations=MappingProxyType(operations),
        )


@dataclass(frozen=True)
class AccountantApiProfile:
    profile_id: str
    profile_generation: int
    source_company_code: str
    source_product: str
    source_edition: str
    source_version: str
    source_build: str
    expected_version_response: str
    api_base_url: str
    openapi_sha256: str
    online_contract_sha256: str
    credential_id: str
    language: str
    enabled_datasets: tuple[str, ...]
    page_size: int = 1000
    maximum_pages: int = 1000
    maximum_rows_per_dataset: int = 1_000_000
    maximum_response_bytes: int = 20 * 1024 * 1024
    timeout_seconds: int = 30
    maximum_retries: int = 3
    overlap_seconds: int = 86_400
    maximum_window_days: int = 366
    full_baseline_interval_days: int = 7
    naive_timestamp_utc_offset_minutes: int = 240

    def __post_init__(self) -> None:
        for value in (self.profile_id, self.source_company_code, self.credential_id):
            if not isinstance(value, str) or not SAFE_ID.fullmatch(value):
                raise ContractError("Armsoft API profile identity is invalid")
        for value in (
            self.source_product,
            self.source_edition,
            self.source_version,
            self.source_build,
            self.expected_version_response,
        ):
            if not isinstance(value, str) or not SAFE_VERSION.fullmatch(value):
                raise ContractError("Armsoft API product/version identity is invalid")
        if (
            isinstance(self.profile_generation, bool)
            or not isinstance(self.profile_generation, int)
            or not 1 <= self.profile_generation <= 1_000_000
        ):
            raise ContractError("Armsoft API profile generation is invalid")
        if self.language not in ALLOWED_LANGUAGES:
            raise ContractError("Armsoft API profile language is invalid")
        if not isinstance(self.enabled_datasets, tuple) or not self.enabled_datasets:
            raise ContractError("Armsoft API profile dataset selection is invalid")
        if len(set(self.enabled_datasets)) != len(self.enabled_datasets):
            raise ContractError("Armsoft API profile dataset selection contains duplicates")
        for value in (self.openapi_sha256, self.online_contract_sha256):
            if not SHA256_RE.fullmatch(value):
                raise ContractError("Armsoft API profile contract digest is invalid")

    @property
    def digest(self) -> str:
        return digest(
            {
                "profile_id": self.profile_id,
                "profile_generation": self.profile_generation,
                "source_company_code": self.source_company_code,
                "source_product": self.source_product,
                "source_edition": self.source_edition,
                "source_version": self.source_version,
                "source_build": self.source_build,
                "expected_version_response": self.expected_version_response,
                "api_base_url": self.api_base_url,
                "openapi_sha256": self.openapi_sha256,
                "online_contract_sha256": self.online_contract_sha256,
                "credential_id": self.credential_id,
                "language": self.language,
                "enabled_datasets": list(self.enabled_datasets),
                "page_size": self.page_size,
                "maximum_pages": self.maximum_pages,
                "maximum_rows_per_dataset": self.maximum_rows_per_dataset,
                "maximum_response_bytes": self.maximum_response_bytes,
                "timeout_seconds": self.timeout_seconds,
                "maximum_retries": self.maximum_retries,
                "overlap_seconds": self.overlap_seconds,
                "maximum_window_days": self.maximum_window_days,
                "full_baseline_interval_days": self.full_baseline_interval_days,
                "naive_timestamp_utc_offset_minutes": self.naive_timestamp_utc_offset_minutes,
            }
        )

    def validate(self, contract: AccountantApiContract) -> None:
        if (
            self.api_base_url != contract.base_url
            or self.openapi_sha256 != contract.openapi_sha256
            or self.online_contract_sha256 != contract.digest
            or not set(self.enabled_datasets) <= set(contract.operations)
        ):
            raise ContractError("Armsoft API profile is not bound to the exact API contract")
        numeric_bounds = {
            "page_size": (1, contract.maximum_requested_page_size),
            "maximum_pages": (1, contract.maximum_pages),
            "maximum_rows_per_dataset": (1, contract.maximum_rows_per_dataset),
            "maximum_response_bytes": (1024, contract.maximum_response_bytes),
            "timeout_seconds": (1, contract.maximum_timeout_seconds),
            "maximum_retries": (0, contract.maximum_retries),
            "overlap_seconds": (60, 604_800),
            "maximum_window_days": (1, 3660),
            "full_baseline_interval_days": (1, 31),
            "naive_timestamp_utc_offset_minutes": (-720, 840),
        }
        for name, (minimum, maximum) in numeric_bounds.items():
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
                raise ContractError(f"Armsoft API profile value {name} is invalid")

    @classmethod
    def load(cls, path: Path, *, contract: AccountantApiContract) -> AccountantApiProfile:
        try:
            payload = json.loads(
                _owner_file_bytes(path, label="Armsoft API profile", maximum=MAX_PROFILE_BYTES).decode("utf-8"),
                object_pairs_hook=_strict_object,
            )
        except ContractError:
            raise
        except (UnicodeError, ValueError, json.JSONDecodeError) as exc:
            raise ContractError("Armsoft API profile cannot be loaded") from exc
        expected = {
            "api_base_url",
            "approved_read_only",
            "automatic_failover",
            "credential_id",
            "enabled_datasets",
            "expected_version_response",
            "full_baseline_interval_days",
            "language",
            "maximum_pages",
            "maximum_response_bytes",
            "maximum_retries",
            "maximum_rows_per_dataset",
            "maximum_window_days",
            "native_odoo_accounting_writes",
            "naive_timestamp_utc_offset_minutes",
            "network_exposed",
            "online_contract_sha256",
            "openapi_sha256",
            "overlap_seconds",
            "page_size",
            "profile_generation",
            "profile_id",
            "schema_version",
            "source_build",
            "source_company_code",
            "source_edition",
            "source_product",
            "source_version",
            "source_writes",
            "timeout_seconds",
        }
        if not isinstance(payload, dict) or set(payload) != expected or payload.get("schema_version") != 1:
            raise ContractError("Armsoft API profile shape is invalid")
        required_controls = {
            "approved_read_only": True,
            "automatic_failover": False,
            "native_odoo_accounting_writes": False,
            "network_exposed": False,
            "source_writes": False,
        }
        if any(payload.get(name) is not value for name, value in required_controls.items()):
            raise ContractError("Armsoft API profile safety controls drifted")
        enabled = payload.get("enabled_datasets")
        if not isinstance(enabled, list) or any(not isinstance(item, str) for item in enabled):
            raise ContractError("Armsoft API profile dataset selection is invalid")
        profile = cls(
            profile_id=payload["profile_id"],
            profile_generation=payload["profile_generation"],
            source_company_code=payload["source_company_code"],
            source_product=payload["source_product"],
            source_edition=payload["source_edition"],
            source_version=payload["source_version"],
            source_build=payload["source_build"],
            expected_version_response=payload["expected_version_response"],
            api_base_url=payload["api_base_url"],
            openapi_sha256=payload["openapi_sha256"],
            online_contract_sha256=payload["online_contract_sha256"],
            credential_id=payload["credential_id"],
            language=payload["language"],
            enabled_datasets=tuple(enabled),
            page_size=payload["page_size"],
            maximum_pages=payload["maximum_pages"],
            maximum_rows_per_dataset=payload["maximum_rows_per_dataset"],
            maximum_response_bytes=payload["maximum_response_bytes"],
            timeout_seconds=payload["timeout_seconds"],
            maximum_retries=payload["maximum_retries"],
            overlap_seconds=payload["overlap_seconds"],
            maximum_window_days=payload["maximum_window_days"],
            full_baseline_interval_days=payload["full_baseline_interval_days"],
            naive_timestamp_utc_offset_minutes=payload["naive_timestamp_utc_offset_minutes"],
        )
        profile.validate(contract)
        return profile


@dataclass(frozen=True, repr=False)
class ApiKeySecret:
    credential_id: str
    api_key: str = field(repr=False)

    def __post_init__(self) -> None:
        if not SAFE_ID.fullmatch(self.credential_id):
            raise ContractError("Armsoft API credential identity is invalid")
        if not isinstance(self.api_key, str) or not 16 <= len(self.api_key) <= 4096:
            raise ContractError("Armsoft API credential value is invalid")
        if any(character in self.api_key for character in "\r\n\x00"):
            raise ContractError("Armsoft API credential value is invalid")

    def __repr__(self) -> str:
        return f"ApiKeySecret(credential_id={self.credential_id!r}, api_key=<redacted>)"

    @classmethod
    def load(cls, path: Path) -> ApiKeySecret:
        try:
            payload = json.loads(
                _owner_file_bytes(path, label="Armsoft API secret", maximum=MAX_SECRET_BYTES).decode("utf-8"),
                object_pairs_hook=_strict_object,
            )
        except ContractError:
            raise
        except (UnicodeError, ValueError, json.JSONDecodeError) as exc:
            raise ContractError("Armsoft API secret cannot be loaded") from exc
        if not isinstance(payload, dict) or set(payload) != {"api_key", "credential_id"}:
            raise ContractError("Armsoft API secret shape is invalid")
        return cls(credential_id=payload["credential_id"], api_key=payload["api_key"])


@dataclass(frozen=True)
class HttpResponse:
    status: int
    headers: Mapping[str, str]
    body: bytes = field(repr=False)


class HttpTransport(Protocol):
    def request(
        self,
        *,
        method: str,
        url: str,
        headers: Mapping[str, str],
        body: bytes | None,
        timeout_seconds: int,
        maximum_response_bytes: int,
    ) -> HttpResponse: ...


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001, ANN201
        return None


class UrllibHttpsTransport:
    """HTTPS-only transport with no redirects and no environment proxy."""

    def __init__(self) -> None:
        context = ssl.create_default_context()
        self._opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPSHandler(context=context),
            _NoRedirect(),
        )

    @staticmethod
    def _read_bounded(response: Any, maximum: int) -> bytes:
        payload = response.read(maximum + 1)
        if len(payload) > maximum:
            raise SourceError("Armsoft API response exceeds the configured size limit")
        return payload

    def request(
        self,
        *,
        method: str,
        url: str,
        headers: Mapping[str, str],
        body: bytes | None,
        timeout_seconds: int,
        maximum_response_bytes: int,
    ) -> HttpResponse:
        if not url.startswith("https://"):
            raise SourceError("Armsoft API transport requires HTTPS")
        request = urllib.request.Request(url, data=body, headers=dict(headers), method=method)
        try:
            with self._opener.open(request, timeout=timeout_seconds) as response:
                raw_headers = {str(key): str(value) for key, value in response.headers.items()}
                if sum(len(key) + len(value) for key, value in raw_headers.items()) > 8192:
                    raise SourceError("Armsoft API response headers exceed the configured size limit")
                return HttpResponse(
                    status=int(response.status),
                    headers=MappingProxyType(raw_headers),
                    body=self._read_bounded(response, maximum_response_bytes),
                )
        except urllib.error.HTTPError as exc:
            raw_headers = {str(key): str(value) for key, value in exc.headers.items()}
            return HttpResponse(
                status=int(exc.code),
                headers=MappingProxyType(raw_headers),
                body=self._read_bounded(exc, maximum_response_bytes),
            )
        except SourceError:
            raise
        except (OSError, urllib.error.URLError):
            raise SourceError("Armsoft API transport failed") from None


@dataclass(frozen=True)
class ApiPageEvidence:
    page_index: int
    path: str
    request_sha256: str
    response_sha256: str
    response_bytes: int
    raw_body: bytes = field(repr=False)


@dataclass(frozen=True)
class ApiProjectedRow:
    source_position: str
    business_identity_sha256: str | None
    content_sha256: str
    values: Mapping[str, Any]


@dataclass(frozen=True)
class ApiDatasetBundle:
    extraction_id: str
    profile_id: str
    profile_sha256: str
    source_company_code: str
    source_product: str
    source_edition: str
    source_version: str
    source_build: str
    contract_sha256: str
    openapi_sha256: str
    source_version_response: str
    dataset: str
    fetched_at: str
    request_parameters: Mapping[str, Any]
    pages: tuple[ApiPageEvidence, ...]
    rows: tuple[ApiProjectedRow, ...]
    proposed_cursor: str | None
    session_closed: bool
    publication_eligible: bool = False

    @cached_property
    def content_sha256(self) -> str:
        return digest(
            {
                "extraction_id": self.extraction_id,
                "profile_id": self.profile_id,
                "profile_sha256": self.profile_sha256,
                "source_company_code": self.source_company_code,
                "source_product": self.source_product,
                "source_edition": self.source_edition,
                "source_version": self.source_version,
                "source_build": self.source_build,
                "contract_sha256": self.contract_sha256,
                "openapi_sha256": self.openapi_sha256,
                "source_version_response": self.source_version_response,
                "dataset": self.dataset,
                "fetched_at": self.fetched_at,
                "request_parameters": dict(self.request_parameters),
                "pages": [
                    {
                        "page_index": page.page_index,
                        "path": page.path,
                        "request_sha256": page.request_sha256,
                        "response_sha256": page.response_sha256,
                        "response_bytes": page.response_bytes,
                    }
                    for page in self.pages
                ],
                "rows": [
                    {
                        "source_position": row.source_position,
                        "business_identity_sha256": row.business_identity_sha256,
                        "content_sha256": row.content_sha256,
                        "values": dict(row.values),
                    }
                    for row in self.rows
                ],
                "proposed_cursor": self.proposed_cursor,
                "session_closed": self.session_closed,
                "publication_eligible": self.publication_eligible,
            }
        )


def canonical_api_request_body(value: Mapping[str, Any]) -> bytes:
    """Serialize an allowlisted API request exactly as the signed evidence path does."""

    try:
        return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()
    except (TypeError, ValueError) as exc:
        raise ContractError("Armsoft API request cannot be serialized") from exc


def _reject_json_constant(value: str) -> Any:
    raise ValueError(f"non-finite JSON constant: {value}")


def load_strict_api_json(payload: bytes) -> Any:
    """Parse vendor JSON without duplicate keys or non-finite numeric values."""

    try:
        return json.loads(
            payload.decode("utf-8"),
            object_pairs_hook=_strict_object,
            parse_constant=_reject_json_constant,
            parse_float=Decimal,
        )
    except (UnicodeError, ValueError, json.JSONDecodeError, InvalidOperation) as exc:
        raise SourceError("Armsoft API response is not valid strict JSON") from exc


def parse_paginated_api_page(
    payload: bytes,
    *,
    maximum_rows: int,
    expected_session_id: str | None,
) -> tuple[str, bool, list[Mapping[str, Any]]]:
    """Validate one Accountant 9 paginated response and its stable session ID."""

    value = load_strict_api_json(payload)
    if not isinstance(value, dict) or not {"id", "hasMore", "data"} <= set(value):
        raise SourceError("Armsoft API paginated response shape drifted")
    session_id = value.get("id")
    try:
        canonical_id = str(uuid.UUID(session_id))
    except (TypeError, ValueError, AttributeError) as exc:
        raise SourceError("Armsoft API pagination identity is invalid") from exc
    if session_id.lower() != canonical_id or (expected_session_id is not None and session_id != expected_session_id):
        raise SourceError("Armsoft API pagination identity changed during the request")
    has_more = value.get("hasMore")
    data = value.get("data")
    if not isinstance(has_more, bool) or (data is not None and not isinstance(data, list)):
        raise SourceError("Armsoft API paginated response shape drifted")
    rows = [] if data is None else data
    if (
        isinstance(maximum_rows, bool)
        or not isinstance(maximum_rows, int)
        or maximum_rows < 1
        or len(rows) > maximum_rows
        or any(not isinstance(row, dict) for row in rows)
    ):
        raise SourceError("Armsoft API page exceeds its row or object contract")
    return session_id, has_more, rows


def parse_nonpaginated_api_page(payload: bytes, *, maximum_rows: int) -> list[Mapping[str, Any]]:
    """Validate one Accountant 9 non-paginated response."""

    value = load_strict_api_json(payload)
    if (
        not isinstance(value, list)
        or isinstance(maximum_rows, bool)
        or not isinstance(maximum_rows, int)
        or maximum_rows < 1
        or len(value) > maximum_rows
        or any(not isinstance(row, dict) for row in value)
    ):
        raise SourceError("Armsoft API non-paginated response shape drifted")
    return value


def project_api_rows(
    *,
    operation: ApiOperationContract,
    response_sha256: str,
    raw_rows: Sequence[Mapping[str, Any]],
    strict_identities: set[str],
) -> list[ApiProjectedRow]:
    """Create the minimized deterministic row projection used on both sides of the inbox."""

    projected: list[ApiProjectedRow] = []
    for row_index, row in enumerate(raw_rows):
        if not set(operation.required_row_fields) <= set(row):
            raise SourceError(f"Armsoft API row schema drifted for dataset {operation.dataset}")
        values: dict[str, Any] = {}
        for field_name in operation.projection_fields:
            if field_name not in row:
                continue
            value = row[field_name]
            if isinstance(value, (dict, list)):
                raise SourceError(f"Armsoft API scalar row field drifted for dataset {operation.dataset}")
            values[field_name] = value
        canonical_json(values)
        business_identity = None
        if operation.identity_policy == "strict":
            identity_values = [row.get(name) for name in operation.identity_fields]
            if any(value in (None, "") for value in identity_values):
                raise SourceError(f"Armsoft API exact identity is missing for dataset {operation.dataset}")
            business_identity = digest(
                {
                    "dataset": operation.dataset,
                    "identity": dict(zip(operation.identity_fields, identity_values, strict=True)),
                }
            )
            if business_identity in strict_identities:
                raise SourceError(f"Armsoft API duplicate exact identity detected for dataset {operation.dataset}")
            strict_identities.add(business_identity)
        content_sha256 = digest(values)
        projected.append(
            ApiProjectedRow(
                source_position=digest(
                    {
                        "dataset": operation.dataset,
                        "page_response_sha256": response_sha256,
                        "row_index": row_index,
                    }
                ),
                business_identity_sha256=business_identity,
                content_sha256=content_sha256,
                values=MappingProxyType(values),
            )
        )
    return projected


def normalize_api_cursor_timestamp(
    value: Any,
    *,
    field_name: str,
    naive_timestamp_utc_offset_minutes: int,
) -> str:
    """Normalize documented naive vendor timestamps using the customer profile offset."""

    if not isinstance(value, str):
        raise SourceError(f"Armsoft API {field_name} cursor is not a timestamp")
    try:
        return timestamp_text(value, field=field_name) or ""
    except SourceError:
        try:
            parsed = dt.datetime.fromisoformat(value)
        except ValueError as exc:
            raise SourceError(f"Armsoft API {field_name} cursor is not a timestamp") from exc
        if parsed.tzinfo is not None or parsed.utcoffset() is not None:
            raise
        offset = dt.timezone(dt.timedelta(minutes=naive_timestamp_utc_offset_minutes))
        localized = parsed.replace(tzinfo=offset)
        return localized.astimezone(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def proposed_api_cursor(
    operation: ApiOperationContract,
    rows: Sequence[ApiProjectedRow],
    *,
    naive_timestamp_utc_offset_minutes: int,
) -> str | None:
    """Recompute the candidate cursor from minimized rows without trusting a manifest value."""

    if operation.cursor_field is None:
        return None
    candidates: list[str] = []
    for row in rows:
        value = row.values.get(operation.cursor_field)
        if value in (None, ""):
            continue
        if operation.cursor_field in {"lastChange", "lastModifyDate"}:
            candidate = normalize_api_cursor_timestamp(
                value,
                field_name=operation.cursor_field,
                naive_timestamp_utc_offset_minutes=naive_timestamp_utc_offset_minutes,
            )
        else:
            candidate = date_text(value, field=operation.cursor_field)
        if candidate is not None:
            candidates.append(candidate)
    return max(candidates, default=None)


class AccountantApiClient:
    """Read-only API fetcher; no write operation can be expressed by this API."""

    def __init__(
        self,
        *,
        contract: AccountantApiContract,
        profile: AccountantApiProfile,
        secret: ApiKeySecret,
        transport: HttpTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        profile.validate(contract)
        if secret.credential_id != profile.credential_id:
            raise ContractError("Armsoft API secret does not match the selected profile")
        self.contract = contract
        self.profile = profile
        self._secret = secret
        self._transport = transport or UrllibHttpsTransport()
        self._sleep = sleep
        self._monotonic = monotonic
        self._last_request_at: float | None = None
        self._verified_version: str | None = None

    def __repr__(self) -> str:
        return (
            f"AccountantApiClient(profile_id={self.profile.profile_id!r}, "
            f"credential_id={self.profile.credential_id!r}, api_key=<redacted>)"
        )

    def _rate_limit(self) -> None:
        minimum_interval = self.contract.window_seconds / self.contract.requests_per_window
        now = self._monotonic()
        if self._last_request_at is not None:
            remaining = minimum_interval - (now - self._last_request_at)
            if remaining > 0:
                self._sleep(remaining)
                now = self._monotonic()
        self._last_request_at = now

    def _request(
        self,
        *,
        method: str,
        path: str,
        request_payload: Mapping[str, Any] | None,
        authenticated: bool,
        contract_locked_additional_operation: tuple[str, str] | None = None,
    ) -> HttpResponse:
        allowed_operations = {(self.contract.version_method, self.contract.version_path)}
        for operation in self.contract.operations.values():
            allowed_operations.add((operation.method, operation.path))
            if operation.next_path is not None:
                allowed_operations.add(("POST", operation.next_path))
        if contract_locked_additional_operation is not None:
            if (
                not isinstance(contract_locked_additional_operation, tuple)
                or len(contract_locked_additional_operation) != 2
                or contract_locked_additional_operation != (method, path)
                or method != "GET"
                or request_payload is not None
                or authenticated is not True
                or not DOCUMENT_DETAIL_GET_PATH_RE.fullmatch(path)
            ):
                raise ContractError("Armsoft API additional read operation is not contract-locked")
            allowed_operations.add(contract_locked_additional_operation)
        if (
            (method, path) not in allowed_operations
            or (path == self.contract.version_path) is authenticated
            or not path.startswith("/")
            or "?" in path
            or "#" in path
        ):
            raise ContractError("Armsoft API request is outside the operation allowlist")
        url = self.contract.base_url + path
        if url != self.profile.api_base_url + path:
            raise ContractError("Armsoft API request base URL drifted")
        body = None if request_payload is None else canonical_api_request_body(request_payload)
        if body is not None and len(body) > self.contract.maximum_request_bytes:
            raise ContractError("Armsoft API request exceeds the configured size limit")
        headers = {
            "Accept": "application/json",
            "Accept-Language": self.profile.language,
            "User-Agent": "A1-Suite-Armsoft-Connector/0.1",
        }
        if body is not None:
            headers["Content-Type"] = "application/json"
        if authenticated:
            headers[self.contract.api_key_header] = self._secret.api_key
        for attempt in range(self.profile.maximum_retries + 1):
            self._rate_limit()
            try:
                response = self._transport.request(
                    method=method,
                    url=url,
                    headers=MappingProxyType(headers),
                    body=body,
                    timeout_seconds=self.profile.timeout_seconds,
                    maximum_response_bytes=self.profile.maximum_response_bytes,
                )
            except Exception:
                if attempt >= self.profile.maximum_retries:
                    raise SourceError("Armsoft API transport failed after bounded retries") from None
                self._sleep(min(0.25 * (2**attempt), 2.0))
                continue
            if (
                not isinstance(response, HttpResponse)
                or isinstance(response.status, bool)
                or not isinstance(response.status, int)
                or not isinstance(response.headers, Mapping)
            ):
                raise SourceError("Armsoft API transport returned an invalid response envelope")
            if not isinstance(response.body, bytes) or len(response.body) > self.profile.maximum_response_bytes:
                raise SourceError("Armsoft API response exceeds the configured size limit")
            if response.status == 200:
                return response
            if response.status == 401:
                raise AuthorizationError("Armsoft API authentication was rejected")
            if response.status == 403:
                raise AuthorizationError("Armsoft API read scope was rejected")
            if response.status in RETRYABLE_STATUSES and attempt < self.profile.maximum_retries:
                self._sleep(min(0.25 * (2**attempt), 2.0))
                continue
            if response.status in RETRYABLE_STATUSES:
                raise SourceError("Armsoft API retry budget was exhausted")
            raise SourceError(f"Armsoft API returned unexpected HTTP status {response.status}")
        raise SourceError("Armsoft API retry loop terminated unexpectedly")

    def verify_version(self) -> str:
        response = self._request(
            method=self.contract.version_method,
            path=self.contract.version_path,
            request_payload=None,
            authenticated=False,
        )
        value = load_strict_api_json(response.body)
        if not isinstance(value, str) or value != self.profile.expected_version_response:
            raise ContractError("Armsoft API version response does not match the certified customer profile")
        self._verified_version = value
        return value

    @staticmethod
    def _validate_scalar(value: Any, *, field_name: str) -> Any:
        if value is None or isinstance(value, bool):
            return value
        if isinstance(value, int) and not isinstance(value, bool):
            if not -(2**31) <= value < 2**31:
                raise ContractError(f"Armsoft API parameter {field_name} is outside the integer contract")
            return value
        if isinstance(value, str):
            if len(value) > 512 or any(character in value for character in "\r\n\x00"):
                raise ContractError(f"Armsoft API parameter {field_name} is outside the text contract")
            if field_name in {"startDate", "endDate", "date"}:
                return date_text(value, field=field_name)
            if field_name == "lastModifiedDate":
                return timestamp_text(value, field=field_name)
            return value
        if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
            if len(value) > 100:
                raise ContractError(f"Armsoft API parameter {field_name} contains too many values")
            return [AccountantApiClient._validate_scalar(item, field_name=field_name) for item in value]
        raise ContractError(f"Armsoft API parameter {field_name} has an unsupported type")

    def _validated_parameters(
        self, operation: ApiOperationContract, parameters: Mapping[str, Any] | None
    ) -> dict[str, Any]:
        if parameters is None:
            parameters = {}
        if not isinstance(parameters, Mapping):
            raise ContractError("Armsoft API parameters must be an object")
        if "pageSize" in parameters or not set(parameters) <= set(operation.allowed_parameters):
            raise ContractError("Armsoft API parameter is outside the operation allowlist")
        if not set(operation.required_parameters) <= set(parameters):
            raise ContractError("Armsoft API required parameters are missing")
        result = {str(key): self._validate_scalar(value, field_name=str(key)) for key, value in parameters.items()}
        if {"startDate", "endDate"} <= set(result):
            start = dt.date.fromisoformat(result["startDate"])
            end = dt.date.fromisoformat(result["endDate"])
            if start > end or (end - start).days > self.profile.maximum_window_days:
                raise ContractError("Armsoft API date window is invalid or exceeds the certified limit")
        if operation.pagination:
            result["pageSize"] = self.profile.page_size
        return result

    def plan_incremental_parameters(
        self,
        dataset: str,
        *,
        cursor: str | None,
        through_date: str,
        initial_start_date: str | None = None,
    ) -> Mapping[str, Any]:
        operation = self.contract.operations.get(dataset)
        if operation is None or dataset not in self.profile.enabled_datasets:
            raise ContractError("Armsoft API dataset is unavailable in the selected profile")
        through = dt.date.fromisoformat(date_text(through_date, field="through_date") or "")
        if operation.window_mode == "full_snapshot":
            return MappingProxyType({})
        if operation.window_mode == "as_of":
            return MappingProxyType({"date": through.isoformat()})
        if operation.window_mode == "modified_since":
            if cursor is None:
                return MappingProxyType({"showAlsoClosed": True})
            canonical = timestamp_text(cursor, field="cursor")
            parsed = dt.datetime.fromisoformat((canonical or "").replace("Z", "+00:00"))
            overlap = parsed - dt.timedelta(seconds=self.profile.overlap_seconds)
            return MappingProxyType(
                {
                    "lastModifiedDate": overlap.isoformat(timespec="seconds").replace("+00:00", "Z"),
                    "showAlsoClosed": True,
                }
            )
        if cursor is None:
            if initial_start_date is None:
                raise ContractError("Armsoft API initial date-range sync requires an explicit start date")
            start = dt.date.fromisoformat(date_text(initial_start_date, field="initial_start_date") or "")
        else:
            cursor_date = dt.date.fromisoformat(date_text(cursor, field="cursor") or "")
            overlap_days = max(1, math.ceil(self.profile.overlap_seconds / 86_400))
            start = cursor_date - dt.timedelta(days=overlap_days)
        if start > through or (through - start).days > self.profile.maximum_window_days:
            raise ContractError("Armsoft API incremental date window requires bounded orchestration chunks")
        return MappingProxyType({"startDate": start.isoformat(), "endDate": through.isoformat()})

    def _parse_page(
        self,
        response: HttpResponse,
        *,
        expected_session_id: str | None,
    ) -> tuple[str, bool, list[Mapping[str, Any]]]:
        return parse_paginated_api_page(
            response.body,
            maximum_rows=self.contract.maximum_response_page_rows,
            expected_session_id=expected_session_id,
        )

    def _project_rows(
        self,
        *,
        operation: ApiOperationContract,
        page_index: int,
        response_sha256: str,
        raw_rows: list[Mapping[str, Any]],
        strict_identities: set[str],
    ) -> list[ApiProjectedRow]:
        del page_index  # source position is intentionally bound to raw-page digest plus row offset
        return project_api_rows(
            operation=operation,
            response_sha256=response_sha256,
            raw_rows=raw_rows,
            strict_identities=strict_identities,
        )

    def _response_timestamp(self, value: Any, *, field_name: str) -> str:
        return normalize_api_cursor_timestamp(
            value,
            field_name=field_name,
            naive_timestamp_utc_offset_minutes=self.profile.naive_timestamp_utc_offset_minutes,
        )

    def _close_session(self, operation: ApiOperationContract, session_id: str) -> None:
        if operation.next_path is None:
            return
        self._request(
            method="POST",
            path=operation.next_path,
            request_payload={"id": session_id, "close": True},
            authenticated=True,
        )

    def fetch_dataset(
        self,
        dataset: str,
        parameters: Mapping[str, Any] | None = None,
        *,
        extraction_id: str | None = None,
        fetched_at: str | None = None,
    ) -> ApiDatasetBundle:
        operation = self.contract.operations.get(dataset)
        if operation is None or dataset not in self.profile.enabled_datasets:
            raise ContractError("Armsoft API dataset is unavailable in the selected profile")
        request_parameters = self._validated_parameters(operation, parameters)
        if self._verified_version is None:
            self.verify_version()
        extraction_id = extraction_id or f"api-{uuid.uuid4().hex}"
        if not SAFE_ID.fullmatch(extraction_id):
            raise ContractError("Armsoft API extraction identity is invalid")
        fetched_at = timestamp_text(
            fetched_at or dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            field="fetched_at",
        )
        pages: list[ApiPageEvidence] = []
        rows: list[ApiProjectedRow] = []
        strict_identities: set[str] = set()
        session_id: str | None = None
        session_closed = not operation.pagination
        primary_error: BaseException | None = None
        try:
            response = self._request(
                method=operation.method,
                path=operation.path,
                request_payload=request_parameters if operation.method == "POST" else None,
                authenticated=True,
            )
            if operation.pagination:
                page_index = 0
                while True:
                    if page_index >= self.profile.maximum_pages:
                        raise SourceError("Armsoft API page limit was reached before completion")
                    session_id, has_more, raw_rows = self._parse_page(response, expected_session_id=session_id)
                    request_body = request_parameters if page_index == 0 else {"id": session_id, "close": False}
                    response_sha = hashlib.sha256(response.body).hexdigest()
                    pages.append(
                        ApiPageEvidence(
                            page_index=page_index,
                            path=operation.path if page_index == 0 else operation.next_path or "",
                            request_sha256=hashlib.sha256(canonical_api_request_body(request_body)).hexdigest(),
                            response_sha256=response_sha,
                            response_bytes=len(response.body),
                            raw_body=response.body,
                        )
                    )
                    rows.extend(
                        self._project_rows(
                            operation=operation,
                            page_index=page_index,
                            response_sha256=response_sha,
                            raw_rows=raw_rows,
                            strict_identities=strict_identities,
                        )
                    )
                    if len(rows) > self.profile.maximum_rows_per_dataset:
                        raise SourceError("Armsoft API dataset row limit was reached before completion")
                    if not has_more:
                        break
                    response = self._request(
                        method="POST",
                        path=operation.next_path or "",
                        request_payload={"id": session_id, "close": False},
                        authenticated=True,
                    )
                    page_index += 1
            else:
                payload = parse_nonpaginated_api_page(
                    response.body,
                    maximum_rows=self.profile.maximum_rows_per_dataset,
                )
                response_sha = hashlib.sha256(response.body).hexdigest()
                pages.append(
                    ApiPageEvidence(
                        page_index=0,
                        path=operation.path,
                        request_sha256=hashlib.sha256(b"").hexdigest(),
                        response_sha256=response_sha,
                        response_bytes=len(response.body),
                        raw_body=response.body,
                    )
                )
                rows.extend(
                    self._project_rows(
                        operation=operation,
                        page_index=0,
                        response_sha256=response_sha,
                        raw_rows=payload,
                        strict_identities=strict_identities,
                    )
                )
        except BaseException as exc:  # close the server-side pagination session before re-raising
            primary_error = exc
        close_error: BaseException | None = None
        if session_id is not None:
            try:
                self._close_session(operation, session_id)
                session_closed = True
            except BaseException as exc:
                close_error = exc
        if primary_error is not None:
            raise primary_error
        if close_error is not None:
            raise close_error
        proposed_cursor = proposed_api_cursor(
            operation,
            rows,
            naive_timestamp_utc_offset_minutes=self.profile.naive_timestamp_utc_offset_minutes,
        )
        return ApiDatasetBundle(
            extraction_id=extraction_id,
            profile_id=self.profile.profile_id,
            profile_sha256=self.profile.digest,
            source_company_code=self.profile.source_company_code,
            source_product=self.profile.source_product,
            source_edition=self.profile.source_edition,
            source_version=self.profile.source_version,
            source_build=self.profile.source_build,
            contract_sha256=self.contract.digest,
            openapi_sha256=self.contract.openapi_sha256,
            source_version_response=self._verified_version or "",
            dataset=dataset,
            fetched_at=fetched_at or "",
            request_parameters=MappingProxyType(request_parameters),
            pages=tuple(pages),
            rows=tuple(rows),
            proposed_cursor=proposed_cursor,
            session_closed=session_closed,
            publication_eligible=False,
        )


@dataclass(frozen=True)
class HybridControlComparison:
    control: str
    candidate_value: str | None
    reference_value: str | None
    tolerance: str
    delta: str | None
    passed: bool


@dataclass(frozen=True)
class HybridControlResult:
    comparisons: tuple[HybridControlComparison, ...]
    missing_from_candidate: tuple[str, ...]
    missing_from_reference: tuple[str, ...]
    passed: bool

    @property
    def content_sha256(self) -> str:
        return digest(
            {
                "comparisons": [comparison.__dict__ for comparison in self.comparisons],
                "missing_from_candidate": list(self.missing_from_candidate),
                "missing_from_reference": list(self.missing_from_reference),
                "passed": self.passed,
            }
        )


def _decimal_control(value: Any, *, control: str) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, Decimal)):
        result = Decimal(value)
    elif isinstance(value, str):
        try:
            result = Decimal(value)
        except InvalidOperation:
            return None
    else:
        return None
    if not result.is_finite():
        raise ContractError(f"Hybrid Armsoft control {control} is non-finite")
    return result


def compare_hybrid_controls(
    candidate: Mapping[str, Any],
    reference: Mapping[str, Any],
    *,
    tolerances: Mapping[str, Decimal] | None = None,
) -> HybridControlResult:
    """Compare exact named controls; never coalesce or infer source rows."""

    if not isinstance(candidate, Mapping) or not isinstance(reference, Mapping):
        raise ContractError("Hybrid Armsoft controls must be objects")
    if any(not isinstance(key, str) or not SAFE_ID.fullmatch(key) for key in {*candidate, *reference}):
        raise ContractError("Hybrid Armsoft control identity is invalid")
    tolerances = {} if tolerances is None else tolerances
    if not isinstance(tolerances, Mapping) or not set(tolerances) <= (set(candidate) & set(reference)):
        raise ContractError("Hybrid Armsoft tolerance keys are invalid")
    normalized_tolerances: dict[str, Decimal] = {}
    for key, value in tolerances.items():
        if not isinstance(value, Decimal) or not value.is_finite() or value < 0:
            raise ContractError("Hybrid Armsoft tolerance is invalid")
        normalized_tolerances[key] = value
    missing_candidate = tuple(sorted(set(reference) - set(candidate)))
    missing_reference = tuple(sorted(set(candidate) - set(reference)))
    comparisons: list[HybridControlComparison] = []
    for key in sorted(set(candidate) & set(reference)):
        left = candidate[key]
        right = reference[key]
        left_decimal = _decimal_control(left, control=key)
        right_decimal = _decimal_control(right, control=key)
        tolerance = normalized_tolerances.get(key, Decimal("0"))
        if (left_decimal is None) != (right_decimal is None):
            passed = False
            delta = None
        elif left_decimal is not None and right_decimal is not None:
            delta_value = abs(left_decimal - right_decimal)
            passed = delta_value <= tolerance
            delta = format(delta_value, "f")
        else:
            if not isinstance(left, str) or not isinstance(right, str):
                raise ContractError(f"Hybrid Armsoft control {key} has an unsupported value type")
            passed = left == right and tolerance == 0
            delta = None
        comparisons.append(
            HybridControlComparison(
                control=key,
                candidate_value=None if left is None else str(left),
                reference_value=None if right is None else str(right),
                tolerance=format(tolerance, "f"),
                delta=delta,
                passed=passed,
            )
        )
    passed = not missing_candidate and not missing_reference and all(item.passed for item in comparisons)
    return HybridControlResult(
        comparisons=tuple(comparisons),
        missing_from_candidate=missing_candidate,
        missing_from_reference=missing_reference,
        passed=passed,
    )


def require_hybrid_reconciliation(result: HybridControlResult) -> None:
    if not result.passed:
        raise ReconciliationError("Hybrid Armsoft controls do not reconcile; publication remains blocked")
