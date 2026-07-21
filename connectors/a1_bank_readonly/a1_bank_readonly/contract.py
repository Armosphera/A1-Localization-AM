"""Exact, bank-supplied response mapping contract for the read-only API."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from .errors import BankContractError
from .onboarding import RuntimeOnboardingProfile, canonical_json

MAX_CONTRACT_BYTES = 256 * 1024
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
SAFE_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{0,63}\Z")
JSON_POINTER_RE = re.compile(r"(?:/(?:[^~/]|~[01])*)+\Z")
ACCOUNT_FIELDS = frozenset(
    {
        "account_reference",
        "as_of",
        "available_balance",
        "closing_balance",
        "currency",
        "opening_balance",
        "source_account_id",
    }
)
TRANSACTION_FIELDS = frozenset(
    {
        "booking_date",
        "counterparty",
        "credit",
        "currency",
        "debit",
        "document_reference",
        "purpose",
        "source_account_id",
        "source_transaction_id",
        "updated_at",
        "value_date",
    }
)
CONTROL_FIELDS = frozenset(
    {
        "closing_balance",
        "opening_balance",
        "source_credit_total",
        "source_debit_total",
        "source_row_count",
    }
)
ACCOUNT_QUERY_KEYS = frozenset({"as_of", "cursor", "page_size"})
TRANSACTION_QUERY_KEYS = frozenset(
    {"cursor", "from_date", "page_size", "source_account_id", "to_date"}
)
TOP_LEVEL_KEYS = frozenset(
    {
        "api_schema_sha256",
        "environment",
        "exact_api_version",
        "operations",
        "profile_binding_sha256",
        "provider",
        "schema_version",
    }
)
OPERATION_KEYS = frozenset(
    {
        "control_pointers",
        "field_pointers",
        "method",
        "next_cursor_pointer",
        "path",
        "query_parameters",
        "rows_pointer",
    }
)


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise BankContractError("bank API contract contains a duplicate object key")
        result[key] = value
    return result


def _owner_file(path: Path) -> bytes:
    expanded = Path(path).expanduser()
    if not expanded.is_absolute():
        raise BankContractError("bank API contract path must be absolute")
    candidate = Path(os.path.abspath(str(expanded)))
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags)
    except OSError as exc:
        raise BankContractError("bank API contract cannot be opened") from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != os.getuid()
            or stat.S_IMODE(before.st_mode) != 0o600
            or not 0 < before.st_size <= MAX_CONTRACT_BYTES
        ):
            raise BankContractError("bank API contract must be an owner-only mode 0600 regular file")
        chunks: list[bytes] = []
        remaining = MAX_CONTRACT_BYTES + 1
        while remaining:
            chunk = os.read(descriptor, min(64 * 1024, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        payload = b"".join(chunks)
        after = os.fstat(descriptor)
        if len(payload) > MAX_CONTRACT_BYTES or (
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
            raise BankContractError("bank API contract changed while it was read")
        return payload
    finally:
        os.close(descriptor)


def _sha256(value: Any, *, field: str) -> str:
    if not isinstance(value, str) or not SHA256_RE.fullmatch(value):
        raise BankContractError(f"{field} must be an exact lowercase SHA-256")
    return value


def _pointer(value: Any, *, field: str, nullable: bool = False) -> str | None:
    if value is None and nullable:
        return None
    if not isinstance(value, str) or len(value) > 512 or not JSON_POINTER_RE.fullmatch(value):
        raise BankContractError(f"{field} must be a bounded JSON pointer")
    return value


def _mapping(
    value: Any,
    *,
    field: str,
    expected: frozenset[str],
    pointers: bool,
) -> MappingProxyType:
    if not isinstance(value, dict) or set(value) != expected:
        raise BankContractError(f"{field} has an invalid shape")
    normalized: dict[str, str] = {}
    for key in sorted(expected):
        item = value[key]
        if pointers:
            normalized[key] = _pointer(item, field=f"{field}.{key}") or ""
        elif not isinstance(item, str) or not SAFE_NAME_RE.fullmatch(item):
            raise BankContractError(f"{field}.{key} is not a safe query parameter")
        else:
            normalized[key] = item
    if len(set(normalized.values())) != len(normalized):
        raise BankContractError(f"{field} contains duplicate target names")
    return MappingProxyType(normalized)


@dataclass(frozen=True)
class BankApiOperation:
    name: str
    path: str
    query_parameters: MappingProxyType
    rows_pointer: str
    next_cursor_pointer: str | None
    field_pointers: MappingProxyType
    control_pointers: MappingProxyType | None


@dataclass(frozen=True)
class BankApiContract:
    digest: str
    provider: str
    environment: str
    profile_binding_sha256: str
    api_schema_sha256: str
    exact_api_version: str
    operations: MappingProxyType

    @classmethod
    def load(
        cls,
        path: Path,
        *,
        profile: RuntimeOnboardingProfile,
    ) -> BankApiContract:
        raw = _owner_file(path)
        try:
            payload = json.loads(raw, object_pairs_hook=_strict_object)
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise BankContractError("bank API contract is not valid UTF-8 JSON") from exc
        if raw != (canonical_json(payload) + "\n").encode("utf-8"):
            raise BankContractError("bank API contract is not canonical JSON")
        if not isinstance(payload, dict) or set(payload) != TOP_LEVEL_KEYS:
            raise BankContractError("bank API contract has an invalid shape")
        if (
            payload["schema_version"] != 1
            or payload["provider"] != profile.provider
            or payload["environment"] != "sandbox"
            or payload["environment"] != profile.environment
            or payload["profile_binding_sha256"] != profile.profile_binding_sha256
            or payload["exact_api_version"] != profile.exact_api_version
            or payload["api_schema_sha256"] != profile.api_schema_sha256
        ):
            raise BankContractError("bank API contract identity differs from onboarding")
        _sha256(payload["profile_binding_sha256"], field="profile_binding_sha256")
        api_schema_sha256 = _sha256(payload["api_schema_sha256"], field="api_schema_sha256")
        raw_operations = payload["operations"]
        if not isinstance(raw_operations, dict) or set(raw_operations) != {"accounts", "transactions"}:
            raise BankContractError("bank API contract must define accounts and transactions")
        operations: dict[str, BankApiOperation] = {}
        for name in ("accounts", "transactions"):
            item = raw_operations[name]
            if not isinstance(item, dict) or set(item) != OPERATION_KEYS:
                raise BankContractError(f"bank API operation {name} has an invalid shape")
            if item["method"] != "GET" or not isinstance(item["path"], str):
                raise BankContractError(f"bank API operation {name} must be an exact GET")
            expected_query = ACCOUNT_QUERY_KEYS if name == "accounts" else TRANSACTION_QUERY_KEYS
            query = _mapping(
                item["query_parameters"],
                field=f"operations.{name}.query_parameters",
                expected=expected_query,
                pointers=False,
            )
            if not profile.permits(path=item["path"], query_keys=set(query.values())):
                raise BankContractError(f"bank API operation {name} is outside the onboarding allowlist")
            expected_fields = ACCOUNT_FIELDS if name == "accounts" else TRANSACTION_FIELDS
            fields = _mapping(
                item["field_pointers"],
                field=f"operations.{name}.field_pointers",
                expected=expected_fields,
                pointers=True,
            )
            controls = item["control_pointers"]
            if name == "accounts":
                if controls is not None:
                    raise BankContractError("accounts operation must not claim statement controls")
                normalized_controls = None
            else:
                normalized_controls = _mapping(
                    controls,
                    field="operations.transactions.control_pointers",
                    expected=CONTROL_FIELDS,
                    pointers=True,
                )
            operations[name] = BankApiOperation(
                name=name,
                path=item["path"],
                query_parameters=query,
                rows_pointer=_pointer(item["rows_pointer"], field=f"operations.{name}.rows_pointer") or "",
                next_cursor_pointer=_pointer(
                    item["next_cursor_pointer"],
                    field=f"operations.{name}.next_cursor_pointer",
                    nullable=True,
                ),
                field_pointers=fields,
                control_pointers=normalized_controls,
            )
        return cls(
            digest=hashlib.sha256(raw).hexdigest(),
            provider=profile.provider,
            environment=profile.environment,
            profile_binding_sha256=profile.profile_binding_sha256,
            api_schema_sha256=api_schema_sha256,
            exact_api_version=profile.exact_api_version,
            operations=MappingProxyType(operations),
        )
