"""Strict, value-free onboarding contract for a read-only bank API."""

from __future__ import annotations

import datetime as dt
import hashlib
import ipaddress
import json
import os
import re
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from .errors import BankOnboardingError

MAX_RECEIPT_BYTES = 128 * 1024
MAX_VALIDITY = dt.timedelta(days=90)
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
SAFE_REFERENCE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/@-]{0,127}\Z")
SAFE_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{0,63}\Z")
SAFE_PATH_RE = re.compile(r"/[A-Za-z0-9._~!$&'()+,;=:@/-]{0,511}\Z")
AUTHENTICATION_METHODS = frozenset({"mtls", "oauth2_client_credentials", "mtls_oauth2_client_credentials"})
SECRET_BACKENDS = frozenset({"docker_secret", "systemd_credential", "macos_keychain"})
TOP_LEVEL_KEYS = frozenset(
    {
        "allowed_requests",
        "api_schema_evidence_sha256",
        "api_schema_sha256",
        "authentication_method",
        "bank_contract_reference",
        "cursor",
        "customer_profile_id",
        "endpoint_origin",
        "environment",
        "exact_api_version",
        "expires_at",
        "issued_at",
        "launcher_tuple_sha256",
        "limits",
        "network",
        "owner_approval_sha256",
        "product_entitlement_reference",
        "production_enabled",
        "provider",
        "sandbox",
        "schema_version",
        "secret_store",
    }
)


def canonical_json(value: Any) -> str:
    try:
        return json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )
    except (TypeError, ValueError) as exc:
        raise BankOnboardingError("bank onboarding receipt is not canonical JSON data") from exc


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise BankOnboardingError("bank onboarding receipt contains a duplicate object key")
        result[key] = value
    return result


def _exact_keys(value: Any, expected: frozenset[str], *, field: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != expected:
        raise BankOnboardingError(f"{field} has an invalid shape")
    return value


def _reference(value: Any, *, field: str) -> str:
    if not isinstance(value, str) or not SAFE_REFERENCE_RE.fullmatch(value):
        raise BankOnboardingError(f"{field} must be a bounded non-secret reference")
    lowered = value.lower()
    if any(marker in lowered for marker in ("password", "secret=", "token=", "bearer", "private_key")):
        raise BankOnboardingError(f"{field} appears to contain a credential value")
    return value


def _sha256(value: Any, *, field: str) -> str:
    if not isinstance(value, str) or not SHA256_RE.fullmatch(value):
        raise BankOnboardingError(f"{field} must be an exact lowercase SHA-256")
    return value


def _integer(value: Any, *, field: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise BankOnboardingError(f"{field} is outside its allowed range")
    return value


def _timestamp(value: Any, *, field: str) -> dt.datetime:
    if not isinstance(value, str):
        raise BankOnboardingError(f"{field} must be a canonical UTC timestamp")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise BankOnboardingError(f"{field} must be a canonical UTC timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise BankOnboardingError(f"{field} must include a timezone")
    normalized = parsed.astimezone(dt.timezone.utc).replace(microsecond=0)
    if value != normalized.isoformat().replace("+00:00", "Z"):
        raise BankOnboardingError(f"{field} must be canonical UTC")
    return normalized


def _endpoint_origin(value: Any) -> str:
    if not isinstance(value, str) or len(value) > 512:
        raise BankOnboardingError("endpoint_origin is invalid")
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as exc:
        raise BankOnboardingError("endpoint_origin is invalid") from exc
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or parsed.path not in {"", "/"}
        or port not in (None, 443)
    ):
        raise BankOnboardingError("endpoint_origin must be a credential-free HTTPS origin on port 443")
    return value.rstrip("/")


def _allowed_requests(value: Any) -> tuple[dict[str, Any], ...]:
    if not isinstance(value, list) or not 1 <= len(value) <= 16:
        raise BankOnboardingError("allowed_requests must contain 1 to 16 exact GET requests")
    normalized: list[dict[str, Any]] = []
    seen: set[tuple[str, tuple[str, ...]]] = set()
    for index, request in enumerate(value):
        item = _exact_keys(
            request,
            frozenset({"method", "path", "query_keys"}),
            field=f"allowed_requests[{index}]",
        )
        if item["method"] != "GET":
            raise BankOnboardingError("bank API requests must be GET-only")
        path = item["path"]
        decoded = unquote(path) if isinstance(path, str) else ""
        if (
            not isinstance(path, str)
            or not SAFE_PATH_RE.fullmatch(path)
            or ".." in decoded.split("/")
            or "\\" in decoded
            or "//" in decoded
            or any(character in path for character in "*{}?#")
        ):
            raise BankOnboardingError("bank API request path is not exact and safe")
        query_keys = item["query_keys"]
        if (
            not isinstance(query_keys, list)
            or len(query_keys) > 16
            or any(not isinstance(key, str) or not SAFE_NAME_RE.fullmatch(key) for key in query_keys)
            or len(set(query_keys)) != len(query_keys)
        ):
            raise BankOnboardingError("bank API query keys are invalid")
        identity = (path, tuple(query_keys))
        if identity in seen:
            raise BankOnboardingError("bank API request allowlist contains a duplicate")
        seen.add(identity)
        normalized.append({"method": "GET", "path": path, "query_keys": tuple(query_keys)})
    return tuple(normalized)


def validate_onboarding_payload(
    payload: Any,
    *,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    body = _exact_keys(payload, TOP_LEVEL_KEYS, field="bank onboarding receipt")
    if body["schema_version"] != 1:
        raise BankOnboardingError("unsupported bank onboarding schema version")
    if body["provider"] != "ameriabank_business_api":
        raise BankOnboardingError("bank onboarding provider is not Ameriabank Business API")
    if body["environment"] != "sandbox" or body["production_enabled"] is not False:
        raise BankOnboardingError("bank onboarding is sandbox-only and must keep production disabled")

    references = {
        field: _reference(body[field], field=field)
        for field in (
            "bank_contract_reference",
            "customer_profile_id",
            "exact_api_version",
            "product_entitlement_reference",
        )
    }
    hashes = {
        field: _sha256(body[field], field=field)
        for field in (
            "api_schema_evidence_sha256",
            "api_schema_sha256",
            "launcher_tuple_sha256",
            "owner_approval_sha256",
        )
    }
    if body["authentication_method"] not in AUTHENTICATION_METHODS:
        raise BankOnboardingError("bank authentication method is not supported by this connector version")

    secret_store = _exact_keys(
        body["secret_store"],
        frozenset({"backend", "receipt_sha256", "reference"}),
        field="secret_store",
    )
    if secret_store["backend"] not in SECRET_BACKENDS:
        raise BankOnboardingError("secret_store backend is unsupported")
    secret_reference = _reference(secret_store["reference"], field="secret_store.reference")
    secret_receipt_sha256 = _sha256(secret_store["receipt_sha256"], field="secret_store.receipt_sha256")

    network = _exact_keys(
        body["network"],
        frozenset(
            {
                "approved_egress_ips",
                "ip_allowlist_evidence_sha256",
                "mtls_client_certificate_sha256",
                "tls_minimum",
            }
        ),
        field="network",
    )
    egress_ips = network["approved_egress_ips"]
    if not isinstance(egress_ips, list) or not 1 <= len(egress_ips) <= 16:
        raise BankOnboardingError("network.approved_egress_ips must contain 1 to 16 addresses")
    normalized_ips = []
    for value in egress_ips:
        if not isinstance(value, str):
            raise BankOnboardingError("network.approved_egress_ips contains an invalid address")
        try:
            address = ipaddress.ip_address(value)
        except ValueError as exc:
            raise BankOnboardingError("network.approved_egress_ips contains an invalid address") from exc
        if not address.is_global:
            raise BankOnboardingError("network.approved_egress_ips must be globally routable")
        normalized_ips.append(str(address))
    if len(set(normalized_ips)) != len(normalized_ips):
        raise BankOnboardingError("network.approved_egress_ips contains a duplicate")
    if network["tls_minimum"] not in {"TLSv1.2", "TLSv1.3"}:
        raise BankOnboardingError("network.tls_minimum is unsupported")
    ip_allowlist_evidence_sha256 = _sha256(
        network["ip_allowlist_evidence_sha256"],
        field="network.ip_allowlist_evidence_sha256",
    )
    certificate_sha256 = network["mtls_client_certificate_sha256"]
    requires_mtls = "mtls" in body["authentication_method"]
    if requires_mtls:
        certificate_sha256 = _sha256(
            certificate_sha256,
            field="network.mtls_client_certificate_sha256",
        )
    elif certificate_sha256 is not None:
        raise BankOnboardingError("network.mtls_client_certificate_sha256 must be null when mTLS is not configured")

    sandbox = _exact_keys(
        body["sandbox"],
        frozenset(
            {
                "evidence_sha256",
                "read_operations_verified",
                "reconciliation_sha256",
                "tenant_reference",
                "tested_at",
                "write_operations_absent",
            }
        ),
        field="sandbox",
    )
    if sandbox["read_operations_verified"] is not True or sandbox["write_operations_absent"] is not True:
        raise BankOnboardingError("sandbox evidence must prove reads and the absence of write operations")
    sandbox_tested_at = _timestamp(sandbox["tested_at"], field="sandbox.tested_at")
    sandbox_values = {
        "evidence_sha256": _sha256(sandbox["evidence_sha256"], field="sandbox.evidence_sha256"),
        "reconciliation_sha256": _sha256(sandbox["reconciliation_sha256"], field="sandbox.reconciliation_sha256"),
        "tenant_reference": _reference(sandbox["tenant_reference"], field="sandbox.tenant_reference"),
    }

    limits = _exact_keys(
        body["limits"],
        frozenset({"max_response_bytes", "requests_per_minute", "timeout_seconds"}),
        field="limits",
    )
    normalized_limits = {
        "max_response_bytes": _integer(
            limits["max_response_bytes"],
            field="limits.max_response_bytes",
            minimum=1024,
            maximum=20 * 1024 * 1024,
        ),
        "requests_per_minute": _integer(
            limits["requests_per_minute"],
            field="limits.requests_per_minute",
            minimum=1,
            maximum=120,
        ),
        "timeout_seconds": _integer(
            limits["timeout_seconds"],
            field="limits.timeout_seconds",
            minimum=1,
            maximum=60,
        ),
    }

    cursor = _exact_keys(
        body["cursor"],
        frozenset({"field", "overlap_days", "page_size"}),
        field="cursor",
    )
    if not isinstance(cursor["field"], str) or not SAFE_NAME_RE.fullmatch(cursor["field"]):
        raise BankOnboardingError("cursor.field is invalid")
    normalized_cursor = {
        "field": cursor["field"],
        "overlap_days": _integer(cursor["overlap_days"], field="cursor.overlap_days", minimum=1, maximum=31),
        "page_size": _integer(cursor["page_size"], field="cursor.page_size", minimum=1, maximum=1000),
    }

    issued_at = _timestamp(body["issued_at"], field="issued_at")
    expires_at = _timestamp(body["expires_at"], field="expires_at")
    if not issued_at < expires_at <= issued_at + MAX_VALIDITY:
        raise BankOnboardingError("bank onboarding receipt validity is outside the 90-day limit")
    current = now or dt.datetime.now(dt.timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise BankOnboardingError("bank onboarding validation time must include a timezone")
    current = current.astimezone(dt.timezone.utc)
    if current < issued_at - dt.timedelta(minutes=5) or current >= expires_at:
        raise BankOnboardingError("bank onboarding receipt is not currently valid")
    if sandbox_tested_at > issued_at or issued_at - sandbox_tested_at > dt.timedelta(days=30):
        raise BankOnboardingError("sandbox evidence is not current for this onboarding receipt")

    allowed_requests = _allowed_requests(body["allowed_requests"])
    return {
        "schema_version": 1,
        "status": "PASS_SANDBOX_ONBOARDING_METADATA",
        "provider": body["provider"],
        "environment": "sandbox",
        "production_enabled": False,
        "credential_values_loaded": False,
        "profile_binding_sha256": hashlib.sha256(
            canonical_json(
                {
                    **references,
                    **hashes,
                    "allowed_requests": allowed_requests,
                    "authentication_method": body["authentication_method"],
                    "cursor": normalized_cursor,
                    "endpoint_origin": _endpoint_origin(body["endpoint_origin"]),
                    "limits": normalized_limits,
                    "network": {
                        "approved_egress_ips": normalized_ips,
                        "ip_allowlist_evidence_sha256": ip_allowlist_evidence_sha256,
                        "mtls_client_certificate_sha256": certificate_sha256,
                        "tls_minimum": network["tls_minimum"],
                    },
                    "sandbox": {
                        **sandbox_values,
                        "tested_at": sandbox_tested_at.isoformat().replace("+00:00", "Z"),
                    },
                    "secret_store": {
                        "backend": secret_store["backend"],
                        "receipt_sha256": secret_receipt_sha256,
                        "reference": secret_reference,
                    },
                }
            ).encode("utf-8")
        ).hexdigest(),
        "issued_at": issued_at.isoformat().replace("+00:00", "Z"),
        "expires_at": expires_at.isoformat().replace("+00:00", "Z"),
    }


def _read_owner_file(path: Path) -> bytes:
    expanded = Path(path).expanduser()
    if not expanded.is_absolute():
        raise BankOnboardingError("bank onboarding receipt path must be absolute")
    candidate = Path(os.path.abspath(str(expanded)))
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(candidate, flags)
    except OSError as exc:
        raise BankOnboardingError("bank onboarding receipt cannot be opened") from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != os.getuid()
            or stat.S_IMODE(before.st_mode) != 0o600
            or not 0 < before.st_size <= MAX_RECEIPT_BYTES
        ):
            raise BankOnboardingError("bank onboarding receipt must be an owner-only mode 0600 regular file")
        chunks: list[bytes] = []
        remaining = MAX_RECEIPT_BYTES + 1
        while remaining:
            chunk = os.read(descriptor, min(64 * 1024, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        payload = b"".join(chunks)
        after = os.fstat(descriptor)
        if len(payload) > MAX_RECEIPT_BYTES or (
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
            raise BankOnboardingError("bank onboarding receipt changed while it was read")
        return payload
    finally:
        os.close(descriptor)


@dataclass(frozen=True)
class OnboardingReceipt:
    receipt_sha256: str
    status: str
    provider: str
    profile_binding_sha256: str
    issued_at: str
    expires_at: str
    production_enabled: bool = False
    credential_values_loaded: bool = False

    def value_free_summary(self) -> dict[str, Any]:
        return {
            "credential_values_loaded": self.credential_values_loaded,
            "expires_at": self.expires_at,
            "issued_at": self.issued_at,
            "production_enabled": self.production_enabled,
            "profile_binding_sha256": self.profile_binding_sha256,
            "provider": self.provider,
            "receipt_sha256": self.receipt_sha256,
            "status": self.status,
        }


@dataclass(frozen=True)
class RuntimeOnboardingProfile:
    """Validated non-secret controls consumed by the sandbox data plane."""

    receipt_sha256: str
    profile_binding_sha256: str
    customer_profile_id: str
    provider: str
    environment: str
    endpoint_origin: str
    exact_api_version: str
    api_schema_sha256: str
    authentication_method: str
    allowed_requests: tuple[dict[str, Any], ...]
    cursor_field: str
    overlap_days: int
    page_size: int
    max_response_bytes: int
    requests_per_minute: int
    timeout_seconds: int
    secret_backend: str
    secret_reference: str
    tls_minimum: str
    approved_egress_ips: tuple[str, ...]
    mtls_client_certificate_sha256: str | None
    production_enabled: bool = False

    def permits(self, *, path: str, query_keys: set[str]) -> bool:
        return any(
            item["method"] == "GET" and item["path"] == path and query_keys <= set(item["query_keys"])
            for item in self.allowed_requests
        )


def _load_onboarding_payload(
    path: Path,
    *,
    now: dt.datetime | None,
) -> tuple[bytes, dict[str, Any], dict[str, Any]]:
    raw = _read_owner_file(path)
    try:
        payload = json.loads(raw, object_pairs_hook=_strict_object)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise BankOnboardingError("bank onboarding receipt is not valid UTF-8 JSON") from exc
    expected = (canonical_json(payload) + "\n").encode("utf-8")
    if raw != expected:
        raise BankOnboardingError("bank onboarding receipt is not canonical JSON")
    validated = validate_onboarding_payload(payload, now=now)
    return raw, payload, validated


def load_onboarding_receipt(
    path: Path,
    *,
    now: dt.datetime | None = None,
) -> OnboardingReceipt:
    raw, _payload, validated = _load_onboarding_payload(path, now=now)
    return OnboardingReceipt(
        receipt_sha256=hashlib.sha256(raw).hexdigest(),
        status=validated["status"],
        provider=validated["provider"],
        profile_binding_sha256=validated["profile_binding_sha256"],
        issued_at=validated["issued_at"],
        expires_at=validated["expires_at"],
    )


def load_runtime_profile(
    path: Path,
    *,
    now: dt.datetime | None = None,
) -> RuntimeOnboardingProfile:
    """Load the validated non-secret controls needed by a sandbox worker."""

    raw, payload, validated = _load_onboarding_payload(path, now=now)
    allowed_requests = _allowed_requests(payload["allowed_requests"])
    cursor = payload["cursor"]
    limits = payload["limits"]
    secret_store = payload["secret_store"]
    return RuntimeOnboardingProfile(
        receipt_sha256=hashlib.sha256(raw).hexdigest(),
        profile_binding_sha256=validated["profile_binding_sha256"],
        customer_profile_id=_reference(payload["customer_profile_id"], field="customer_profile_id"),
        provider=validated["provider"],
        environment=validated["environment"],
        endpoint_origin=_endpoint_origin(payload["endpoint_origin"]),
        exact_api_version=_reference(payload["exact_api_version"], field="exact_api_version"),
        api_schema_sha256=_sha256(payload["api_schema_sha256"], field="api_schema_sha256"),
        authentication_method=payload["authentication_method"],
        allowed_requests=allowed_requests,
        cursor_field=cursor["field"],
        overlap_days=cursor["overlap_days"],
        page_size=cursor["page_size"],
        max_response_bytes=limits["max_response_bytes"],
        requests_per_minute=limits["requests_per_minute"],
        timeout_seconds=limits["timeout_seconds"],
        secret_backend=secret_store["backend"],
        secret_reference=_reference(secret_store["reference"], field="secret_store.reference"),
        tls_minimum=payload["network"]["tls_minimum"],
        approved_egress_ips=tuple(str(value) for value in payload["network"]["approved_egress_ips"]),
        mtls_client_certificate_sha256=payload["network"]["mtls_client_certificate_sha256"],
    )
