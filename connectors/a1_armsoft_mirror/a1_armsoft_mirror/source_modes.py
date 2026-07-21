"""Secret-free selection contract for customer-chosen Armsoft source modes."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import stat
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from .errors import ContractError

SOURCE_SELECTION_ENV = "A1_ARMSOFT_SOURCE_SELECTION_FILE"
DATABASE_MIRROR = "database_mirror"
FILE_IMPORT = "file_import"
ONLINE_API = "online_api"
HYBRID = "hybrid"
SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
MAX_SELECTION_BYTES = 64 * 1024


@dataclass(frozen=True)
class SourceModeCapability:
    mode: str
    label: str
    adapter_id: str
    runtime: str
    implementation_status: str
    mirror_worker_supported: bool
    production_enabled_by_default: bool
    customer_certification_required: bool
    unavailable_reason: str | None


SOURCE_MODE_CAPABILITIES = (
    SourceModeCapability(
        mode=FILE_IMPORT,
        label="Certified export or file-drop import",
        adapter_id="a1_armsoft_file_intake_v1",
        runtime="a1_armsoft_import",
        implementation_status="implemented",
        mirror_worker_supported=False,
        production_enabled_by_default=False,
        customer_certification_required=True,
        unavailable_reason="SEPARATE_FILE_INTAKE_RUNTIME",
    ),
    SourceModeCapability(
        mode=DATABASE_MIRROR,
        label="Private read-only database mirror",
        adapter_id="armsoft_sql_odbc_v1",
        runtime="a1_armsoft_mirror.ReadOnlySqlExtractor",
        implementation_status="implemented_development_candidate",
        mirror_worker_supported=True,
        production_enabled_by_default=False,
        customer_certification_required=True,
        unavailable_reason=None,
    ),
    SourceModeCapability(
        mode=ONLINE_API,
        label="Armsoft online read-only API pull",
        adapter_id="armsoft_accountant9_rest_v1",
        runtime="a1_armsoft_mirror.AccountantApiClient",
        implementation_status="implemented_signed_acquisition_candidate",
        mirror_worker_supported=False,
        production_enabled_by_default=False,
        customer_certification_required=True,
        unavailable_reason="CUSTOMER_SIGNED_ACQUISITION_AND_PRODUCTION_PROJECTION_REQUIRED",
    ),
    SourceModeCapability(
        mode=HYBRID,
        label="Online API plus database or export control snapshot",
        adapter_id="armsoft_hybrid_control_v1",
        runtime="a1_armsoft_mirror.reconcile_hybrid_document",
        implementation_status="implemented_exact_hybrid_linkage_candidate",
        mirror_worker_supported=False,
        production_enabled_by_default=False,
        customer_certification_required=True,
        unavailable_reason="CUSTOMER_SIGNED_HYBRID_ACQUISITION_AND_PROJECTION_REQUIRED",
    ),
)
CAPABILITY_BY_MODE = MappingProxyType({item.mode: item for item in SOURCE_MODE_CAPABILITIES})
CREDENTIAL_REFERENCE_BY_MODE = MappingProxyType(
    {
        FILE_IMPORT: "none",
        DATABASE_MIRROR: "A1_ARMSOFT_ODBC_SECRET",
        ONLINE_API: "A1_ARMSOFT_API_KEY_SECRET",
        HYBRID: "A1_ARMSOFT_HYBRID_SECRET_SET",
    }
)


@dataclass(frozen=True)
class ResolvedSourceSelection:
    schema_version: int
    selection_id: str
    profile_id: str
    profile_generation: int
    mode: str
    adapter_id: str
    source_profile_sha256: str
    selected_at: str | None
    selected_by: str
    credential_reference: str
    configuration_origin: str
    selection_sha256: str | None
    profile_admission_policy_sha256: str | None
    profile_admission_request_sha256: str | None
    profile_admission_receipt_sha256: str | None
    profile_admission_source_identity_sha256: str | None


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError(f"duplicate JSON key: {key}")
        value[key] = item
    return value


def _owner_file_bytes(path: Path, *, label: str) -> bytes:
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
            or not 0 < before.st_size <= MAX_SELECTION_BYTES
        ):
            raise ContractError(f"{label} must be an owner-only mode 0600 regular file")
        chunks: list[bytes] = []
        remaining = MAX_SELECTION_BYTES + 1
        while remaining:
            chunk = os.read(descriptor, min(64 * 1024, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        payload = b"".join(chunks)
        after = os.fstat(descriptor)
        if len(payload) > MAX_SELECTION_BYTES or (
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
            raise ContractError(f"{label} changed while it was read")
        return payload
    finally:
        os.close(descriptor)


def _canonical_utc(value: Any) -> str:
    if not isinstance(value, str):
        raise ContractError("Armsoft source selection timestamp is invalid")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractError("Armsoft source selection timestamp is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ContractError("Armsoft source selection timestamp lacks a timezone")
    canonical = parsed.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    if value != canonical:
        raise ContractError("Armsoft source selection timestamp is not canonical UTC")
    return canonical


def _source_profile_sha256(path: Path) -> str:
    return hashlib.sha256(_owner_file_bytes(path, label="Armsoft adapter profile")).hexdigest()


def load_source_selection(path: Path, *, adapter_profile_path: Path) -> ResolvedSourceSelection:
    raw = _owner_file_bytes(path, label="Armsoft source selection")
    try:
        payload = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_strict_object,
        )
    except ContractError:
        raise
    except (UnicodeError, json.JSONDecodeError, ValueError) as exc:
        raise ContractError("Armsoft source selection cannot be loaded") from exc
    base_fields = {
        "adapter_id",
        "approved_read_only",
        "automatic_failover",
        "credential_reference",
        "mode",
        "native_odoo_accounting_writes",
        "network_exposed",
        "profile_generation",
        "profile_id",
        "schema_version",
        "selected_at",
        "selected_by",
        "selection_id",
        "source_profile_sha256",
        "source_writes",
    }
    admission_fields = {
        "profile_admission_policy_sha256",
        "profile_admission_receipt_sha256",
        "profile_admission_request_sha256",
        "profile_admission_source_identity_sha256",
    }
    if not isinstance(payload, dict) or payload.get("schema_version") not in {1, 2}:
        raise ContractError("Armsoft source selection shape is invalid")
    schema_version = payload["schema_version"]
    expected = base_fields | (admission_fields if schema_version == 2 else set())
    if set(payload) != expected:
        raise ContractError("Armsoft source selection shape is invalid")
    for field in ("selection_id", "profile_id"):
        if not isinstance(payload.get(field), str) or not SAFE_ID.fullmatch(payload[field]):
            raise ContractError(f"Armsoft source selection {field} is invalid")
    generation = payload.get("profile_generation")
    if isinstance(generation, bool) or not isinstance(generation, int) or not 1 <= generation <= 1_000_000:
        raise ContractError("Armsoft source selection profile generation is invalid")
    mode = payload.get("mode")
    capability = CAPABILITY_BY_MODE.get(mode) if isinstance(mode, str) else None
    if capability is None:
        raise ContractError("Armsoft source selection mode is invalid")
    if payload.get("adapter_id") != capability.adapter_id:
        raise ContractError("Armsoft source selection adapter does not match its mode")
    if payload.get("credential_reference") != CREDENTIAL_REFERENCE_BY_MODE[capability.mode]:
        raise ContractError("Armsoft source selection credential reference does not match its mode")
    actual_profile_sha256 = _source_profile_sha256(adapter_profile_path)
    if (
        not isinstance(payload.get("source_profile_sha256"), str)
        or not SHA256_RE.fullmatch(payload["source_profile_sha256"])
        or payload["source_profile_sha256"] != actual_profile_sha256
    ):
        raise ContractError("Armsoft source selection is not bound to the exact adapter profile")
    selected_at = _canonical_utc(payload.get("selected_at"))
    if payload.get("selected_by") != "customer_owner":
        raise ContractError("Armsoft source selection must be made by the customer owner")
    required_controls = {
        "approved_read_only": True,
        "automatic_failover": False,
        "native_odoo_accounting_writes": False,
        "network_exposed": False,
        "source_writes": False,
    }
    for key, expected_value in required_controls.items():
        if payload.get(key) is not expected_value:
            raise ContractError(f"Armsoft source selection safety control drifted: {key}")
    admission: dict[str, str | None] = {field: None for field in admission_fields}
    if schema_version == 2:
        for field in admission_fields:
            value = payload.get(field)
            if not isinstance(value, str) or not SHA256_RE.fullmatch(value):
                raise ContractError(f"Armsoft source selection {field} is invalid")
            admission[field] = value
        if len(set(admission.values())) != len(admission):
            raise ContractError("Armsoft source selection admission bindings must be distinct")
    return ResolvedSourceSelection(
        schema_version=schema_version,
        selection_id=payload["selection_id"],
        profile_id=payload["profile_id"],
        profile_generation=generation,
        mode=capability.mode,
        adapter_id=capability.adapter_id,
        source_profile_sha256=actual_profile_sha256,
        selected_at=selected_at,
        selected_by="customer_owner",
        credential_reference=CREDENTIAL_REFERENCE_BY_MODE[capability.mode],
        configuration_origin="explicit_owner_selection",
        selection_sha256=hashlib.sha256(raw).hexdigest(),
        **admission,
    )


def resolve_source_selection(
    environment: Mapping[str, str],
    *,
    profile_id: str,
    adapter_profile_path: Path,
) -> ResolvedSourceSelection:
    selection_path = environment.get(SOURCE_SELECTION_ENV, "").strip()
    if not selection_path:
        return ResolvedSourceSelection(
            schema_version=0,
            selection_id=profile_id,
            profile_id=profile_id,
            profile_generation=1,
            mode=DATABASE_MIRROR,
            adapter_id=CAPABILITY_BY_MODE[DATABASE_MIRROR].adapter_id,
            source_profile_sha256=_source_profile_sha256(adapter_profile_path),
            selected_at=None,
            selected_by="legacy_compatible_inference",
            credential_reference=CREDENTIAL_REFERENCE_BY_MODE[DATABASE_MIRROR],
            configuration_origin="legacy_inferred_database_mirror",
            selection_sha256=None,
            profile_admission_policy_sha256=None,
            profile_admission_request_sha256=None,
            profile_admission_receipt_sha256=None,
            profile_admission_source_identity_sha256=None,
        )
    selection = load_source_selection(Path(selection_path), adapter_profile_path=adapter_profile_path)
    if selection.profile_id != profile_id:
        raise ContractError("Armsoft source selection does not match the loaded adapter profile")
    return selection


def require_mirror_worker_selection(selection: ResolvedSourceSelection) -> None:
    capability = CAPABILITY_BY_MODE[selection.mode]
    if not capability.mirror_worker_supported:
        reason = capability.unavailable_reason or "SOURCE_MODE_NOT_SUPPORTED_BY_MIRROR_WORKER"
        raise ContractError(f"Armsoft source mode {selection.mode} is unavailable in this worker: {reason}")
    if selection.mode != DATABASE_MIRROR or selection.adapter_id != CAPABILITY_BY_MODE[DATABASE_MIRROR].adapter_id:
        raise ContractError("Armsoft mirror worker requires the certified database-mirror adapter")


def require_admitted_source_selection(selection: ResolvedSourceSelection) -> None:
    """Reject migration-era selections at any signed activation boundary."""

    if (
        selection.schema_version != 2
        or selection.configuration_origin != "explicit_owner_selection"
        or selection.selected_at is None
        or selection.selection_sha256 is None
    ):
        raise ContractError("Armsoft production activation requires an explicit admission-bound source selection")
    digests = (
        selection.selection_sha256,
        selection.source_profile_sha256,
        selection.profile_admission_policy_sha256,
        selection.profile_admission_request_sha256,
        selection.profile_admission_receipt_sha256,
        selection.profile_admission_source_identity_sha256,
    )
    if any(not isinstance(value, str) or not SHA256_RE.fullmatch(value) for value in digests):
        raise ContractError("Armsoft production source selection admission binding is incomplete")
    if len(set(digests)) != len(digests):
        raise ContractError("Armsoft production source selection bindings must be distinct")


def source_selection_binding(selection: ResolvedSourceSelection) -> dict[str, Any]:
    require_admitted_source_selection(selection)
    return {
        "adapter_id": selection.adapter_id,
        "mode": selection.mode,
        "profile_admission_policy_sha256": selection.profile_admission_policy_sha256,
        "profile_admission_receipt_sha256": selection.profile_admission_receipt_sha256,
        "profile_admission_request_sha256": selection.profile_admission_request_sha256,
        "profile_admission_source_identity_sha256": selection.profile_admission_source_identity_sha256,
        "profile_generation": selection.profile_generation,
        "profile_id": selection.profile_id,
        "schema_version": selection.schema_version,
        "selection_id": selection.selection_id,
        "selection_sha256": selection.selection_sha256,
        "source_profile_sha256": selection.source_profile_sha256,
    }


def source_mode_status() -> dict[str, Any]:
    return {
        "schema_version": 2,
        "selected_by": "customer_owner",
        "automatic_mode_switch": False,
        "mode_change_requires_new_profile": True,
        "mode_change_requires_full_reconciliation": True,
        "profile_admission_required_for_new_profiles": True,
        "signed_activation_requires_admission_bound_selection": True,
        "legacy_selection_activation_allowed": False,
        "rolling_recent_version_window_years": 2,
        "legacy_online_and_hybrid_admission": False,
        "profile_admission_enables_production": False,
        "modes": [asdict(item) for item in SOURCE_MODE_CAPABILITIES],
    }
