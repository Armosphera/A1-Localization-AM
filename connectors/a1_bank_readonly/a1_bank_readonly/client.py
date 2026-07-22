"""Bounded GET-only client for an exact bank-supplied sandbox contract."""

from __future__ import annotations

import hashlib
import os
import ssl
import stat
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Protocol

from .contract import BankApiContract, BankApiOperation
from .errors import BankSyncError, BankTransportError
from .models import (
    AccountRecord,
    StatementControls,
    TransactionRecord,
    decode_page,
    optional_pointer,
    parse_account_page,
    parse_transaction_page,
)
from .onboarding import RuntimeOnboardingProfile, canonical_json

MAX_PAGES_PER_OPERATION = 1_000
MAX_RAW_BYTES_PER_OPERATION = 512 * 1024 * 1024
MAX_ACCOUNTS = 10_000
MAX_TRANSACTIONS = 1_000_000
MAX_QUERY_VALUE = 512
SAFE_HEADER_NAMES = frozenset({"accept", "authorization", "x-api-key", "x-client-id"})


class GetTransport(Protocol):
    def get(
        self,
        *,
        origin: str,
        path: str,
        query: Mapping[str, str],
        headers: Mapping[str, str],
        timeout_seconds: int,
        maximum_bytes: int,
        tls_minimum: str,
    ) -> bytes: ...


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001, ANN201
        return None


class UrllibGetTransport:
    """GET-only transport with no proxy inheritance and no redirects."""

    def __init__(
        self,
        *,
        tls_minimum: str | None = None,
        client_certificate_path: Path | None = None,
        client_private_key_path: Path | None = None,
        expected_certificate_sha256: str | None = None,
    ) -> None:
        supplied = (client_certificate_path, client_private_key_path, expected_certificate_sha256)
        if any(item is not None for item in supplied) and not all(item is not None for item in supplied):
            raise BankSyncError("mtls_material_incomplete", "bank mTLS material is incomplete")
        if tls_minimum not in {None, "TLSv1.2", "TLSv1.3"}:
            raise BankSyncError("tls_minimum_invalid", "bank TLS minimum is invalid")
        self._tls_minimum = tls_minimum
        self._context = self._build_context(
            tls_minimum=tls_minimum or "TLSv1.2",
            client_certificate_path=client_certificate_path,
            client_private_key_path=client_private_key_path,
            expected_certificate_sha256=expected_certificate_sha256,
        )

    @staticmethod
    def _secure_identity(path: Path, *, label: str, maximum_bytes: int) -> tuple[Path, os.stat_result, bytes]:
        expanded = Path(path).expanduser()
        if not expanded.is_absolute():
            raise BankSyncError("mtls_path_invalid", f"bank {label} path must be absolute")
        candidate = Path(os.path.abspath(str(expanded)))
        flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        try:
            descriptor = os.open(candidate, flags)
        except OSError as exc:
            raise BankSyncError("mtls_material_unavailable", f"bank {label} cannot be opened") from exc
        try:
            before = os.fstat(descriptor)
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_uid != os.geteuid()
                or stat.S_IMODE(before.st_mode) not in {0o400, 0o600}
                or not 0 < before.st_size <= maximum_bytes
            ):
                raise BankSyncError(
                    "mtls_material_permissions",
                    f"bank {label} must be an owner-only mode 0400 or 0600 regular file",
                )
            chunks: list[bytes] = []
            remaining = maximum_bytes + 1
            while remaining:
                chunk = os.read(descriptor, min(64 * 1024, remaining))
                if not chunk:
                    break
                chunks.append(chunk)
                remaining -= len(chunk)
            payload = b"".join(chunks)
            after = os.fstat(descriptor)
            if len(payload) > maximum_bytes or (
                before.st_dev,
                before.st_ino,
                before.st_size,
                before.st_mtime_ns,
            ) != (
                after.st_dev,
                after.st_ino,
                after.st_size,
                after.st_mtime_ns,
            ):
                raise BankSyncError("mtls_material_changed", f"bank {label} changed while read")
            return candidate, after, payload
        finally:
            os.close(descriptor)

    @classmethod
    def _build_context(
        cls,
        *,
        tls_minimum: str,
        client_certificate_path: Path | None,
        client_private_key_path: Path | None,
        expected_certificate_sha256: str | None,
    ) -> ssl.SSLContext:
        context = ssl.create_default_context()
        context.minimum_version = (
            ssl.TLSVersion.TLSv1_3 if tls_minimum == "TLSv1.3" else ssl.TLSVersion.TLSv1_2
        )
        if client_certificate_path is None:
            return context
        certificate, certificate_before, certificate_payload = cls._secure_identity(
            client_certificate_path,
            label="mTLS certificate",
            maximum_bytes=256 * 1024,
        )
        private_key, private_key_before, _private_key_payload = cls._secure_identity(
            client_private_key_path,  # type: ignore[arg-type]
            label="mTLS private key",
            maximum_bytes=256 * 1024,
        )
        if hashlib.sha256(certificate_payload).hexdigest() != expected_certificate_sha256:
            raise BankSyncError("mtls_certificate_mismatch", "bank mTLS certificate differs from the profile")
        try:
            context.load_cert_chain(certfile=str(certificate), keyfile=str(private_key))
        except (OSError, ssl.SSLError) as exc:
            raise BankSyncError("mtls_material_invalid", "bank mTLS identity cannot be loaded") from exc
        for path, before, label in (
            (certificate, certificate_before, "mTLS certificate"),
            (private_key, private_key_before, "mTLS private key"),
        ):
            try:
                after = os.lstat(path)
            except OSError as exc:
                raise BankSyncError("mtls_material_changed", f"bank {label} changed while loaded") from exc
            if (
                stat.S_ISLNK(after.st_mode)
                or (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
                != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
            ):
                raise BankSyncError("mtls_material_changed", f"bank {label} changed while loaded")
        return context

    def get(
        self,
        *,
        origin: str,
        path: str,
        query: Mapping[str, str],
        headers: Mapping[str, str],
        timeout_seconds: int,
        maximum_bytes: int,
        tls_minimum: str,
    ) -> bytes:
        encoded = urllib.parse.urlencode(sorted(query.items()), doseq=False, safe="")
        url = f"{origin}{path}" + (f"?{encoded}" if encoded else "")
        if self._tls_minimum is not None and tls_minimum != self._tls_minimum:
            raise BankTransportError("bank TLS policy differs from the certified launcher")
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPSHandler(context=self._context),
            _NoRedirect(),
        )
        request = urllib.request.Request(url, method="GET", headers=dict(headers))
        try:
            with opener.open(request, timeout=timeout_seconds) as response:
                if response.status != 200:
                    raise BankTransportError(
                        "bank API returned a non-success status",
                        retryable=response.status in {429, 502, 503, 504},
                    )
                content_type = response.headers.get_content_type()
                if content_type not in {"application/json", "text/json"}:
                    raise BankTransportError("bank API returned an unsupported content type")
                payload = response.read(maximum_bytes + 1)
        except urllib.error.HTTPError as exc:
            raise BankTransportError(
                "bank API request was rejected",
                retryable=exc.code in {429, 502, 503, 504},
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise BankTransportError("bank API request failed", retryable=True) from exc
        if len(payload) > maximum_bytes:
            raise BankTransportError("bank API response exceeds the certified byte limit")
        return payload


@dataclass(frozen=True)
class RawApiPage:
    operation: str
    page_index: int
    request_sha256: str
    raw_sha256: str
    payload: bytes


@dataclass(frozen=True)
class BankFetchResult:
    accounts: tuple[AccountRecord, ...]
    transactions: tuple[TransactionRecord, ...]
    controls_by_account: MappingProxyType
    pages: tuple[RawApiPage, ...]

    @property
    def content_sha256(self) -> str:
        return hashlib.sha256(
            canonical_json(
                {
                    "accounts": [item.as_payload() | {"content_hash": item.content_hash} for item in self.accounts],
                    "controls_by_account": {
                        key: value.as_payload() for key, value in sorted(self.controls_by_account.items())
                    },
                    "pages": [
                        {
                            "operation": item.operation,
                            "page_index": item.page_index,
                            "raw_sha256": item.raw_sha256,
                            "request_sha256": item.request_sha256,
                        }
                        for item in self.pages
                    ],
                    "transactions": [
                        item.as_payload() | {"content_hash": item.content_hash} for item in self.transactions
                    ],
                }
            ).encode("utf-8")
        ).hexdigest()


class BankApiClient:
    def __init__(
        self,
        *,
        profile: RuntimeOnboardingProfile,
        contract: BankApiContract,
        transport: GetTransport,
        header_provider: Callable[[], Mapping[str, str]],
        maximum_retries: int = 3,
        sleeper: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        if contract.profile_binding_sha256 != profile.profile_binding_sha256:
            raise BankSyncError("contract_profile_mismatch", "bank contract and onboarding profile differ")
        if isinstance(maximum_retries, bool) or not 0 <= maximum_retries <= 5:
            raise BankSyncError("retry_limit_invalid", "bank API retry limit is invalid")
        self.profile = profile
        self.contract = contract
        self.transport = transport
        self.header_provider = header_provider
        self.maximum_retries = maximum_retries
        self.sleeper = sleeper
        self.monotonic = monotonic
        self._last_request_at: float | None = None

    def _headers(self, value: Mapping[str, str]) -> Mapping[str, str]:
        if not isinstance(value, Mapping):
            raise BankSyncError("authentication_headers_missing", "bank authentication headers are unavailable")
        result: dict[str, str] = {"Accept": "application/json"}
        seen = {"accept"}
        for name, item in value.items():
            lowered = name.lower()
            if (
                lowered not in SAFE_HEADER_NAMES
                or lowered in seen
                or not isinstance(item, str)
                or not item
                or len(item) > 8192
                or "\r" in item
                or "\n" in item
            ):
                raise BankSyncError("authentication_headers_invalid", "bank authentication headers are invalid")
            seen.add(lowered)
            result[name] = item
        requires_oauth = "oauth2" in self.profile.authentication_method
        has_authorization = "authorization" in seen
        if requires_oauth != has_authorization:
            raise BankSyncError(
                "authentication_headers_invalid",
                "bank authentication headers differ from the certified method",
            )
        if requires_oauth:
            authorization = next(value for name, value in result.items() if name.lower() == "authorization")
            if not authorization.startswith("Bearer ") or len(authorization) <= len("Bearer "):
                raise BankSyncError("authentication_headers_invalid", "bank bearer authorization is invalid")
        return MappingProxyType(result)

    def _request(self, *, operation: BankApiOperation, query: dict[str, str]) -> bytes:
        if not self.profile.permits(path=operation.path, query_keys=set(query)):
            raise BankSyncError("request_outside_allowlist", "bank request is outside the onboarding allowlist")
        if any(
            not isinstance(value, str) or len(value) > MAX_QUERY_VALUE or "\x00" in value
            for value in query.values()
        ):
            raise BankSyncError("request_query_invalid", "bank request query value is invalid")
        for attempt in range(self.maximum_retries + 1):
            try:
                now = self.monotonic()
                minimum_interval = 60 / self.profile.requests_per_minute
                if self._last_request_at is not None and now - self._last_request_at < minimum_interval:
                    self.sleeper(minimum_interval - (now - self._last_request_at))
                self._last_request_at = self.monotonic()
                payload = self.transport.get(
                    origin=self.profile.endpoint_origin,
                    path=operation.path,
                    query=query,
                    headers=self._headers(self.header_provider()),
                    timeout_seconds=self.profile.timeout_seconds,
                    maximum_bytes=self.profile.max_response_bytes,
                    tls_minimum=self.profile.tls_minimum,
                )
                if not isinstance(payload, bytes) or len(payload) > self.profile.max_response_bytes:
                    raise BankSyncError(
                        "bank_response_bounds",
                        "bank read response is not bytes or exceeds its certified limit",
                    )
                return payload
            except BankTransportError as exc:
                if not exc.retryable or attempt >= self.maximum_retries:
                    raise BankSyncError("bank_transport_failed", "bank read request failed before completion") from exc
                self.sleeper(min(2**attempt, 8))
        raise AssertionError("unreachable")

    def _pages(
        self,
        *,
        operation: BankApiOperation,
        logical_query: dict[str, str],
    ) -> tuple[tuple[RawApiPage, Any], ...]:
        cursor = ""
        seen_cursors: set[str] = set()
        pages: list[tuple[RawApiPage, Any]] = []
        raw_bytes = 0
        for page_index in range(1, MAX_PAGES_PER_OPERATION + 1):
            values = logical_query | {"cursor": cursor, "page_size": str(self.profile.page_size)}
            query = {operation.query_parameters[key]: value for key, value in values.items()}
            request_sha256 = hashlib.sha256(
                canonical_json(
                    {"method": "GET", "operation": operation.name, "path": operation.path, "query": query}
                ).encode("utf-8")
            ).hexdigest()
            payload = self._request(operation=operation, query=query)
            raw_bytes += len(payload)
            if raw_bytes > MAX_RAW_BYTES_PER_OPERATION:
                raise BankSyncError(
                    "operation_byte_limit_exceeded",
                    "bank API operation exceeded its cumulative byte limit",
                )
            document = decode_page(payload)
            pages.append(
                (
                    RawApiPage(
                        operation=operation.name,
                        page_index=page_index,
                        request_sha256=request_sha256,
                        raw_sha256=hashlib.sha256(payload).hexdigest(),
                        payload=payload,
                    ),
                    document,
                )
            )
            next_cursor_value = optional_pointer(document, operation.next_cursor_pointer)
            if next_cursor_value in (None, ""):
                return tuple(pages)
            next_cursor = str(next_cursor_value).strip()
            if not next_cursor or len(next_cursor) > 512 or next_cursor in seen_cursors:
                raise BankSyncError("pagination_cursor_invalid", "bank pagination cursor is invalid or repeated")
            seen_cursors.add(next_cursor)
            cursor = next_cursor
        raise BankSyncError("pagination_limit_exceeded", "bank API exceeded the certified page limit")

    def fetch(self, *, from_date: str, to_date: str) -> BankFetchResult:
        accounts_operation = self.contract.operations["accounts"]
        account_pages = self._pages(operation=accounts_operation, logical_query={"as_of": to_date})
        accounts = tuple(
            account
            for _page, document in account_pages
            for account in parse_account_page(document, accounts_operation)
        )
        account_ids = [item.source_account_id for item in accounts]
        if not account_ids or len(account_ids) > MAX_ACCOUNTS or len(set(account_ids)) != len(account_ids):
            raise BankSyncError("account_identity_ambiguous", "bank account identities are missing or duplicated")

        all_pages = [page for page, _document in account_pages]
        transactions: list[TransactionRecord] = []
        controls: dict[str, StatementControls] = {}
        for account in accounts:
            operation = self.contract.operations["transactions"]
            statement_pages = self._pages(
                operation=operation,
                logical_query={
                    "from_date": from_date,
                    "source_account_id": account.source_account_id,
                    "to_date": to_date,
                },
            )
            page_controls: StatementControls | None = None
            for page, document in statement_pages:
                rows, current_controls = parse_transaction_page(document, operation)
                if len(transactions) + len(rows) > MAX_TRANSACTIONS:
                    raise BankSyncError(
                        "transaction_limit_exceeded",
                        "bank API transaction volume exceeds the certified limit",
                    )
                if page_controls is not None and current_controls != page_controls:
                    raise BankSyncError("statement_controls_drift", "bank statement controls differ between pages")
                page_controls = current_controls
                transactions.extend(rows)
                all_pages.append(page)
            if page_controls is None:
                raise BankSyncError("statement_controls_missing", "bank statement controls are unavailable")
            controls[account.source_account_id] = page_controls

        identities = [item.source_transaction_id for item in transactions]
        if len(set(identities)) != len(identities):
            raise BankSyncError("transaction_identity_ambiguous", "bank transaction identities are duplicated")
        return BankFetchResult(
            accounts=accounts,
            transactions=tuple(transactions),
            controls_by_account=MappingProxyType(controls),
            pages=tuple(all_pages),
        )
