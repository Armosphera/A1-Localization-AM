"""Value-free admission of exact customer Armsoft product/version/mode profiles."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from .canonical import canonical_json, digest
from .errors import ContractError
from .source_modes import CAPABILITY_BY_MODE

if TYPE_CHECKING:
    from .source_modes import ResolvedSourceSelection

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_POLICY = PACKAGE_ROOT / "profile_admission_policy.json"
DEFAULT_POLICY_DIGEST = PACKAGE_ROOT / "profile_admission_policy.sha256"
MAX_REQUEST_BYTES = 128 * 1024
MAX_RECEIPT_BYTES = 128 * 1024
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
SAFE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
PLACEHOLDER_VALUES = frozenset(
    {
        "n/a",
        "na",
        "not available",
        "not known",
        "pending",
        "tbd",
        "unknown",
    }
)
REQUEST_KEYS = frozenset(
    {
        "adapter_contract_sha256",
        "adapter_id",
        "approved_read_only",
        "automatic_failover",
        "capability_probe_sha256",
        "interface_entitlement_evidence_sha256",
        "legacy_exception_evidence_sha256",
        "mode",
        "native_odoo_accounting_writes",
        "network_exposed",
        "product_family",
        "product_identity_evidence_sha256",
        "profile_generation",
        "profile_id",
        "request_id",
        "requested_at",
        "schema_version",
        "source_build",
        "source_edition",
        "source_product",
        "source_profile_sha256",
        "source_release_date",
        "source_rights_evidence_sha256",
        "source_support_status",
        "source_version",
        "source_writes",
        "support_evidence_sha256",
    }
)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ContractError(message)


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        _require(key not in result, "Armsoft profile admission JSON contains a duplicate key")
        result[key] = value
    return result


def _sha256_file(path: Path) -> str:
    digest_value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest_value.update(chunk)
    return digest_value.hexdigest()


def _safe_repo_file(root: Path, relative_value: Any) -> Path:
    _require(isinstance(relative_value, str), "Armsoft admission contract path is invalid")
    relative = PurePosixPath(relative_value)
    _require(
        relative_value == relative.as_posix()
        and not relative.is_absolute()
        and all(part not in {"", ".", ".."} for part in relative.parts),
        "Armsoft admission contract path is unsafe",
    )
    candidate = root / Path(*relative.parts)
    current = root
    for part in relative.parts:
        current /= part
        _require(not current.is_symlink(), "Armsoft admission contract path is unsafe")
    try:
        root_resolved = root.resolve(strict=True)
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise ContractError("Armsoft admission contract file is missing") from exc
    _require(
        resolved.is_relative_to(root_resolved) and resolved.is_file(),
        "Armsoft admission contract file is missing",
    )
    return candidate


def _canonical_timestamp(value: Any, *, field: str) -> dt.datetime:
    _require(isinstance(value, str), f"Armsoft profile admission {field} is invalid")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractError(f"Armsoft profile admission {field} is invalid") from exc
    _require(parsed.tzinfo is not None and parsed.utcoffset() is not None, f"Armsoft profile admission {field} lacks timezone")
    normalized = parsed.astimezone(dt.timezone.utc).replace(microsecond=0)
    _require(
        value == normalized.isoformat().replace("+00:00", "Z"),
        f"Armsoft profile admission {field} is not canonical UTC",
    )
    return normalized


def _exact_text(value: Any, *, field: str) -> str:
    _require(isinstance(value, str) and value == value.strip(), f"Armsoft profile admission {field} is invalid")
    _require(1 <= len(value) <= 128, f"Armsoft profile admission {field} is invalid")
    _require(not any(ord(character) < 32 or ord(character) == 127 for character in value), f"Armsoft profile admission {field} is invalid")
    _require(value.casefold() not in PLACEHOLDER_VALUES, f"Armsoft profile admission {field} must be exact")
    return value


def _sha256(value: Any, *, field: str) -> str:
    _require(isinstance(value, str) and SHA256_RE.fullmatch(value) is not None, f"Armsoft profile admission {field} is invalid")
    return value


def _date(value: Any, *, field: str, nullable: bool = False) -> dt.date | None:
    if value is None and nullable:
        return None
    _require(isinstance(value, str), f"Armsoft profile admission {field} is invalid")
    try:
        parsed = dt.date.fromisoformat(value)
    except ValueError as exc:
        raise ContractError(f"Armsoft profile admission {field} is invalid") from exc
    _require(value == parsed.isoformat(), f"Armsoft profile admission {field} is not canonical")
    return parsed


def _years_before(value: dt.date, years: int) -> dt.date:
    try:
        return value.replace(year=value.year - years)
    except ValueError:
        return value.replace(year=value.year - years, day=28)


def _owner_file_bytes(path: Path, *, label: str, maximum: int) -> bytes:
    expanded = Path(path).expanduser()
    _require(expanded.is_absolute(), f"{label} must use an absolute path")
    candidate = Path(os.path.abspath(str(expanded)))
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags)
    except OSError as exc:
        raise ContractError(f"{label} cannot be opened") from exc
    try:
        before = os.fstat(descriptor)
        _require(
            stat.S_ISREG(before.st_mode)
            and before.st_uid == os.getuid()
            and stat.S_IMODE(before.st_mode) == 0o600
            and 0 < before.st_size <= maximum,
            f"{label} must be an owner-only mode 0600 regular file",
        )
        chunks: list[bytes] = []
        remaining = maximum + 1
        while remaining:
            chunk = os.read(descriptor, min(64 * 1024, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        payload = b"".join(chunks)
        after = os.fstat(descriptor)
        _require(
            len(payload) <= maximum
            and (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
            == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns),
            f"{label} changed while it was read",
        )
        return payload
    finally:
        os.close(descriptor)


def _write_new_owner_file(path: Path, payload: bytes, *, label: str) -> Path:
    expanded = Path(path).expanduser()
    _require(expanded.is_absolute(), f"{label} must use an absolute path")
    candidate = Path(os.path.abspath(str(expanded)))
    try:
        parent = os.lstat(candidate.parent)
    except OSError as exc:
        raise ContractError(f"{label} parent cannot be inspected") from exc
    _require(
        not candidate.exists()
        and not candidate.is_symlink()
        and stat.S_ISDIR(parent.st_mode)
        and not stat.S_ISLNK(parent.st_mode)
        and parent.st_uid == os.getuid()
        and stat.S_IMODE(parent.st_mode) & 0o077 == 0,
        f"{label} must be a new file in an owner-only directory",
    )
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(candidate, 0o600)
    except OSError as exc:
        raise ContractError(f"{label} cannot be written") from exc
    return candidate


@dataclass(frozen=True)
class ProfileAdmissionPolicy:
    policy_id: str
    digest: str
    rolling_recent_window_years: int
    request_maximum_age_days: int
    receipt_validity_days: int
    support_statuses: frozenset[str]
    product_families: Mapping[str, Mapping[str, tuple[str, ...]]]
    mode_contracts: Mapping[str, Mapping[str, str]]
    common_next_gates: tuple[str, ...]
    mode_next_gates: Mapping[str, tuple[str, ...]]

    @classmethod
    def load(
        cls,
        policy_path: Path = DEFAULT_POLICY,
        digest_path: Path = DEFAULT_POLICY_DIGEST,
        *,
        repo_root: Path = REPO_ROOT,
    ) -> ProfileAdmissionPolicy:
        try:
            raw = policy_path.read_bytes()
            expected_digest, filename = digest_path.read_text(encoding="ascii").strip().split("  ", 1)
            payload = json.loads(raw, object_pairs_hook=_strict_object)
        except ContractError:
            raise
        except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
            raise ContractError("Armsoft profile admission policy cannot be loaded") from exc
        actual_digest = hashlib.sha256(raw).hexdigest()
        _require(
            filename == policy_path.name
            and SHA256_RE.fullmatch(expected_digest) is not None
            and expected_digest == actual_digest,
            "Armsoft profile admission policy digest does not match",
        )
        required = {
            "common_next_gates",
            "invariants",
            "mode_contracts",
            "mode_next_gates",
            "official_references",
            "policy_id",
            "product_families",
            "purpose",
            "receipt_validity_days",
            "request_maximum_age_days",
            "rolling_recent_window_years",
            "schema_version",
            "source_support_statuses",
        }
        _require(isinstance(payload, dict) and set(payload) == required, "Armsoft profile admission policy shape is invalid")
        _require(payload["schema_version"] == 1, "Armsoft profile admission policy schema is invalid")
        _require(
            payload["purpose"]
            == "Capability-driven admission of exact customer Armsoft product/version/mode profiles without guessing compatibility or enabling production.",
            "Armsoft profile admission purpose drifted",
        )
        _require(
            payload["official_references"]
            == [
                "https://online.armsoft.am/acc7/rest_api.htm",
                "https://online.armsoft.am/acc7/rest_api_getting_key.htm",
                "https://online.armsoft.am/acc7/web-service.htm",
            ],
            "Armsoft profile admission official references drifted",
        )
        _require(payload["rolling_recent_window_years"] == 2, "Armsoft profile admission recent-version window drifted")
        for field, minimum, maximum in (
            ("request_maximum_age_days", 1, 31),
            ("receipt_validity_days", 1, 31),
        ):
            value = payload[field]
            _require(type(value) is int and minimum <= value <= maximum, f"Armsoft profile admission {field} is invalid")
        expected_invariants = {
            "automatic_failover": False,
            "native_odoo_accounting_writes": False,
            "network_exposed": False,
            "production_enabled": False,
            "publication_enabled": False,
            "scheduling_enabled": False,
            "source_writes": False,
        }
        _require(payload["invariants"] == expected_invariants, "Armsoft profile admission safety invariants drifted")
        statuses = payload["source_support_statuses"]
        _require(
            statuses == ["vendor_supported", "legacy_customer_exception"],
            "Armsoft profile admission support statuses drifted",
        )
        mode_contracts = payload["mode_contracts"]
        _require(isinstance(mode_contracts, dict) and set(mode_contracts) == set(CAPABILITY_BY_MODE), "Armsoft profile admission mode contract set is invalid")
        expected_contract_paths = {
            "database_mirror": "connectors/a1_armsoft_mirror/contract_lock.json",
            "file_import": "data/governance/armsoft_source_modes_v1.json",
            "hybrid": "connectors/a1_armsoft_mirror/online_hybrid_reconciliation_lock.json",
            "online_api": "connectors/a1_armsoft_mirror/online_contract_lock.json",
        }
        normalized_contracts: dict[str, Mapping[str, str]] = {}
        for mode, definition in mode_contracts.items():
            _require(
                isinstance(definition, dict)
                and set(definition) == {"adapter_id", "contract_path", "contract_sha256"},
                f"Armsoft profile admission contract for {mode} is invalid",
            )
            capability = CAPABILITY_BY_MODE[mode]
            _require(definition["adapter_id"] == capability.adapter_id, f"Armsoft profile admission adapter for {mode} drifted")
            _require(
                definition["contract_path"] == expected_contract_paths[mode],
                f"Armsoft profile admission contract path for {mode} drifted",
            )
            contract_file = _safe_repo_file(repo_root, definition["contract_path"])
            _require(
                _sha256(definition["contract_sha256"], field=f"{mode}.contract_sha256")
                == _sha256_file(contract_file),
                f"Armsoft profile admission contract hash for {mode} drifted",
            )
            normalized_contracts[mode] = MappingProxyType(dict(definition))
        product_families = payload["product_families"]
        expected_families = {
            "accountant": {
                "recent_modes": ["file_import", "database_mirror", "online_api", "hybrid"],
                "legacy_modes": ["file_import", "database_mirror"],
            },
            "enterprise": {"recent_modes": ["file_import"], "legacy_modes": ["file_import"]},
            "other_armsoft": {"recent_modes": ["file_import"], "legacy_modes": ["file_import"]},
            "trade": {"recent_modes": ["file_import"], "legacy_modes": ["file_import"]},
        }
        _require(
            product_families == expected_families,
            "Armsoft profile admission product family matrix drifted",
        )
        normalized_families: dict[str, Mapping[str, tuple[str, ...]]] = {}
        for family, definition in product_families.items():
            _require(SAFE_ID_RE.fullmatch(family) is not None, "Armsoft profile admission product family is invalid")
            _require(
                isinstance(definition, dict) and set(definition) == {"recent_modes", "legacy_modes"},
                f"Armsoft profile admission product family {family} is invalid",
            )
            normalized: dict[str, tuple[str, ...]] = {}
            for field in ("recent_modes", "legacy_modes"):
                modes = definition[field]
                _require(
                    isinstance(modes, list)
                    and modes
                    and len(modes) == len(set(modes))
                    and set(modes) <= set(mode_contracts),
                    f"Armsoft profile admission {family}.{field} is invalid",
                )
                normalized[field] = tuple(modes)
            normalized_families[family] = MappingProxyType(normalized)
        common_gates = payload["common_next_gates"]
        mode_gates = payload["mode_next_gates"]
        expected_common_gates = [
            "customer_h5_and_source_rights",
            "full_customer_source_to_a1_reconciliation",
            "customer_native_linux_certification",
            "signed_customer_activation_tuple",
        ]
        expected_mode_gates = {
            "database_mirror": ["dedicated_read_only_principal_and_exact_schema_receipt"],
            "file_import": ["certified_export_format_and_encoding_fixture"],
            "hybrid": [
                "independent_dual_source_entitlement",
                "exact_cross_source_identity_and_control_reconciliation",
                "production_projection_and_cursor_certification",
            ],
            "online_api": [
                "live_version_probe_and_interface_entitlement",
                "production_projection_and_cursor_certification",
            ],
        }
        _require(
            common_gates == expected_common_gates,
            "Armsoft profile admission common gate set is invalid",
        )
        _require(mode_gates == expected_mode_gates, "Armsoft profile admission mode gate set is invalid")
        normalized_mode_gates: dict[str, tuple[str, ...]] = {}
        for mode, gates in mode_gates.items():
            _require(
                isinstance(gates, list) and gates and len(gates) == len(set(gates)),
                f"Armsoft profile admission next gates for {mode} are invalid",
            )
            normalized_mode_gates[mode] = tuple(gates)
        return cls(
            policy_id=_exact_text(payload["policy_id"], field="policy_id"),
            digest=actual_digest,
            rolling_recent_window_years=payload["rolling_recent_window_years"],
            request_maximum_age_days=payload["request_maximum_age_days"],
            receipt_validity_days=payload["receipt_validity_days"],
            support_statuses=frozenset(statuses),
            product_families=MappingProxyType(normalized_families),
            mode_contracts=MappingProxyType(normalized_contracts),
            common_next_gates=tuple(common_gates),
            mode_next_gates=MappingProxyType(normalized_mode_gates),
        )


@dataclass(frozen=True)
class ProfileAdmissionRequest:
    request_id: str
    profile_id: str
    profile_generation: int
    product_family: str
    source_product: str
    source_edition: str
    source_version: str
    source_build: str
    source_release_date: str | None
    source_support_status: str
    mode: str
    adapter_id: str
    source_profile_sha256: str
    adapter_contract_sha256: str
    capability_probe_sha256: str
    product_identity_evidence_sha256: str
    support_evidence_sha256: str
    source_rights_evidence_sha256: str
    interface_entitlement_evidence_sha256: str
    legacy_exception_evidence_sha256: str | None
    requested_at: str

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any]) -> ProfileAdmissionRequest:
        _require(isinstance(payload, Mapping) and set(payload) == REQUEST_KEYS, "Armsoft profile admission request shape is invalid")
        _require(payload.get("schema_version") == 1, "Armsoft profile admission request schema is invalid")
        required_controls = {
            "approved_read_only": True,
            "automatic_failover": False,
            "native_odoo_accounting_writes": False,
            "network_exposed": False,
            "source_writes": False,
        }
        _require(
            all(payload.get(field) is expected for field, expected in required_controls.items()),
            "Armsoft profile admission request safety controls drifted",
        )
        for field in ("request_id", "profile_id"):
            _require(
                isinstance(payload.get(field), str) and SAFE_ID_RE.fullmatch(payload[field]) is not None,
                f"Armsoft profile admission {field} is invalid",
            )
        generation = payload.get("profile_generation")
        _require(type(generation) is int and 1 <= generation <= 1_000_000, "Armsoft profile admission profile generation is invalid")
        mode = payload.get("mode")
        _require(isinstance(mode, str) and mode in CAPABILITY_BY_MODE, "Armsoft profile admission mode is invalid")
        release_date = _date(payload.get("source_release_date"), field="source_release_date", nullable=True)
        legacy = payload.get("legacy_exception_evidence_sha256")
        if legacy is not None:
            legacy = _sha256(legacy, field="legacy_exception_evidence_sha256")
        request = cls(
            request_id=payload["request_id"],
            profile_id=payload["profile_id"],
            profile_generation=generation,
            product_family=_exact_text(payload.get("product_family"), field="product_family"),
            source_product=_exact_text(payload.get("source_product"), field="source_product"),
            source_edition=_exact_text(payload.get("source_edition"), field="source_edition"),
            source_version=_exact_text(payload.get("source_version"), field="source_version"),
            source_build=_exact_text(payload.get("source_build"), field="source_build"),
            source_release_date=release_date.isoformat() if release_date else None,
            source_support_status=_exact_text(payload.get("source_support_status"), field="source_support_status"),
            mode=mode,
            adapter_id=_exact_text(payload.get("adapter_id"), field="adapter_id"),
            source_profile_sha256=_sha256(payload.get("source_profile_sha256"), field="source_profile_sha256"),
            adapter_contract_sha256=_sha256(payload.get("adapter_contract_sha256"), field="adapter_contract_sha256"),
            capability_probe_sha256=_sha256(payload.get("capability_probe_sha256"), field="capability_probe_sha256"),
            product_identity_evidence_sha256=_sha256(payload.get("product_identity_evidence_sha256"), field="product_identity_evidence_sha256"),
            support_evidence_sha256=_sha256(payload.get("support_evidence_sha256"), field="support_evidence_sha256"),
            source_rights_evidence_sha256=_sha256(payload.get("source_rights_evidence_sha256"), field="source_rights_evidence_sha256"),
            interface_entitlement_evidence_sha256=_sha256(payload.get("interface_entitlement_evidence_sha256"), field="interface_entitlement_evidence_sha256"),
            legacy_exception_evidence_sha256=legacy,
            requested_at=_canonical_timestamp(payload.get("requested_at"), field="requested_at").isoformat().replace("+00:00", "Z"),
        )
        evidence = {
            request.capability_probe_sha256,
            request.product_identity_evidence_sha256,
            request.support_evidence_sha256,
            request.source_rights_evidence_sha256,
            request.interface_entitlement_evidence_sha256,
        }
        if request.legacy_exception_evidence_sha256:
            evidence.add(request.legacy_exception_evidence_sha256)
        expected_evidence_count = 6 if request.legacy_exception_evidence_sha256 else 5
        _require(len(evidence) == expected_evidence_count, "Armsoft profile admission requires distinct gate evidence")
        return request

    @property
    def canonical_payload(self) -> dict[str, Any]:
        return {
            "adapter_contract_sha256": self.adapter_contract_sha256,
            "adapter_id": self.adapter_id,
            "approved_read_only": True,
            "automatic_failover": False,
            "capability_probe_sha256": self.capability_probe_sha256,
            "interface_entitlement_evidence_sha256": self.interface_entitlement_evidence_sha256,
            "legacy_exception_evidence_sha256": self.legacy_exception_evidence_sha256,
            "mode": self.mode,
            "native_odoo_accounting_writes": False,
            "network_exposed": False,
            "product_family": self.product_family,
            "product_identity_evidence_sha256": self.product_identity_evidence_sha256,
            "profile_generation": self.profile_generation,
            "profile_id": self.profile_id,
            "request_id": self.request_id,
            "requested_at": self.requested_at,
            "schema_version": 1,
            "source_build": self.source_build,
            "source_edition": self.source_edition,
            "source_product": self.source_product,
            "source_profile_sha256": self.source_profile_sha256,
            "source_release_date": self.source_release_date,
            "source_rights_evidence_sha256": self.source_rights_evidence_sha256,
            "source_support_status": self.source_support_status,
            "source_version": self.source_version,
            "source_writes": False,
            "support_evidence_sha256": self.support_evidence_sha256,
        }

    @property
    def request_sha256(self) -> str:
        return digest(self.canonical_payload)


@dataclass(frozen=True)
class ProfileAdmissionEvidence:
    request: ProfileAdmissionRequest
    receipt: Mapping[str, Any]
    policy_sha256: str
    request_sha256: str
    request_file_sha256: str
    receipt_sha256: str
    source_identity_sha256: str
    valid_until: dt.datetime


def _profile_admission_request_from_raw(raw: bytes) -> ProfileAdmissionRequest:
    try:
        payload = json.loads(raw, object_pairs_hook=_strict_object)
    except ContractError:
        raise
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ContractError("Armsoft profile admission request cannot be parsed") from exc
    _require(
        raw == (json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode(),
        "Armsoft profile admission request is not canonical JSON",
    )
    return ProfileAdmissionRequest.from_mapping(payload)


def load_profile_admission_request(path: Path) -> ProfileAdmissionRequest:
    raw = _owner_file_bytes(path, label="Armsoft profile admission request", maximum=MAX_REQUEST_BYTES)
    return _profile_admission_request_from_raw(raw)


def load_profile_admission_evidence(
    request_path: Path,
    receipt_path: Path,
    *,
    selection: ResolvedSourceSelection,
    policy: ProfileAdmissionPolicy | None = None,
    now: dt.datetime | None = None,
) -> ProfileAdmissionEvidence:
    """Load and verify the exact admission pair bound into an owner selection."""

    from .source_modes import require_admitted_source_selection

    require_admitted_source_selection(selection)
    active_policy = policy or ProfileAdmissionPolicy.load()
    request_raw = _owner_file_bytes(
        request_path,
        label="Armsoft profile admission request",
        maximum=MAX_REQUEST_BYTES,
    )
    request = _profile_admission_request_from_raw(request_raw)
    raw = _owner_file_bytes(
        receipt_path,
        label="Armsoft profile admission receipt",
        maximum=MAX_RECEIPT_BYTES,
    )
    try:
        receipt = json.loads(raw, object_pairs_hook=_strict_object)
    except ContractError:
        raise
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ContractError("Armsoft profile admission receipt cannot be parsed") from exc
    _require(isinstance(receipt, dict), "Armsoft profile admission receipt must contain an object")
    _require(
        raw == (json.dumps(receipt, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode(),
        "Armsoft profile admission receipt is not canonical JSON",
    )
    validate_profile_admission_receipt(receipt, request=request, policy=active_policy, now=now)
    selected = _canonical_timestamp(selection.selected_at, field="source selection selected_at")
    evaluated = _canonical_timestamp(receipt["evaluated_at"], field="receipt evaluated_at")
    expires = _canonical_timestamp(receipt["expires_at"], field="receipt expires_at")
    _require(
        evaluated <= selected < expires,
        "Armsoft source selection was not made during the admission validity window",
    )
    receipt_sha256 = hashlib.sha256(raw).hexdigest()
    expected_binding = {
        "adapter_id": request.adapter_id,
        "mode": request.mode,
        "profile_generation": request.profile_generation,
        "profile_id": request.profile_id,
        "source_profile_sha256": request.source_profile_sha256,
    }
    actual_binding = {field: getattr(selection, field) for field in expected_binding}
    _require(
        actual_binding == expected_binding,
        "Armsoft profile admission evidence is bound to another source selection",
    )
    _require(
        selection.profile_admission_policy_sha256 == active_policy.digest
        and selection.profile_admission_policy_sha256 == receipt.get("policy_sha256")
        and selection.profile_admission_request_sha256 == request.request_sha256
        and selection.profile_admission_request_sha256 == receipt.get("request_sha256")
        and selection.profile_admission_receipt_sha256 == receipt_sha256
        and selection.profile_admission_source_identity_sha256 == receipt.get("source_identity_sha256"),
        "Armsoft source selection admission digest binding differs",
    )
    return ProfileAdmissionEvidence(
        request=request,
        receipt=MappingProxyType(receipt),
        policy_sha256=active_policy.digest,
        request_sha256=request.request_sha256,
        request_file_sha256=hashlib.sha256(request_raw).hexdigest(),
        receipt_sha256=receipt_sha256,
        source_identity_sha256=receipt["source_identity_sha256"],
        valid_until=expires,
    )


def evaluate_profile_admission(
    request: ProfileAdmissionRequest,
    *,
    policy: ProfileAdmissionPolicy | None = None,
    evaluated_at: dt.datetime | None = None,
) -> dict[str, Any]:
    active_policy = policy or ProfileAdmissionPolicy.load()
    current = evaluated_at or dt.datetime.now(dt.timezone.utc)
    _require(current.tzinfo is not None and current.utcoffset() is not None, "Armsoft profile admission evaluation lacks timezone")
    current = current.astimezone(dt.timezone.utc).replace(microsecond=0)
    requested = _canonical_timestamp(request.requested_at, field="requested_at")
    _require(
        requested <= current <= requested + dt.timedelta(days=active_policy.request_maximum_age_days),
        "Armsoft profile admission request is outside its validity window",
    )
    family = active_policy.product_families.get(request.product_family)
    _require(family is not None, "Armsoft profile admission product family is unsupported")
    _require(request.source_support_status in active_policy.support_statuses, "Armsoft profile admission support status is unsupported")
    contract = active_policy.mode_contracts[request.mode]
    _require(request.adapter_id == contract["adapter_id"], "Armsoft profile admission adapter does not match the selected mode")
    _require(request.adapter_contract_sha256 == contract["contract_sha256"], "Armsoft profile admission is not bound to the exact adapter contract")
    release_date = _date(request.source_release_date, field="source_release_date", nullable=True)
    if release_date is not None:
        _require(release_date <= current.date(), "Armsoft profile admission source release date is in the future")
    if request.source_support_status == "vendor_supported":
        _require(release_date is not None, "Vendor-supported Armsoft profiles require a source release date")
        cutoff = _years_before(current.date(), active_policy.rolling_recent_window_years)
        _require(release_date >= cutoff, "Armsoft profile falls outside the rolling recent-version window")
        _require(request.mode in family["recent_modes"], "Armsoft product family has no certified recent adapter for this mode")
        _require(request.legacy_exception_evidence_sha256 is None, "Recent Armsoft profiles cannot carry a legacy exception")
        admission_class = "recent_vendor_supported_candidate"
    else:
        _require(
            request.legacy_exception_evidence_sha256 is not None,
            "Legacy Armsoft profiles require explicit exception evidence",
        )
        _require(request.mode in family["legacy_modes"], "Legacy Armsoft profile mode is not admitted")
        admission_class = "legacy_customer_exact_profile_candidate"
    evidence_hashes = [
        request.capability_probe_sha256,
        request.product_identity_evidence_sha256,
        request.support_evidence_sha256,
        request.source_rights_evidence_sha256,
        request.interface_entitlement_evidence_sha256,
    ]
    if request.legacy_exception_evidence_sha256:
        evidence_hashes.append(request.legacy_exception_evidence_sha256)
    evaluated_text = current.isoformat().replace("+00:00", "Z")
    expires_text = (current + dt.timedelta(days=active_policy.receipt_validity_days)).isoformat().replace("+00:00", "Z")
    next_gates = sorted(set(active_policy.common_next_gates) | set(active_policy.mode_next_gates[request.mode]))
    receipt = {
        "schema_version": 1,
        "status": "PASS_PROFILE_ADMISSION_CANDIDATE",
        "admission_scope": "exact_customer_profile_candidate_only",
        "admission_class": admission_class,
        "available_for_customer_certification": True,
        "production_enabled": False,
        "publication_enabled": False,
        "scheduling_enabled": False,
        "source_writes": False,
        "native_odoo_accounting_writes": False,
        "automatic_failover": False,
        "network_exposed": False,
        "policy_id": active_policy.policy_id,
        "policy_sha256": active_policy.digest,
        "request_sha256": request.request_sha256,
        "profile_identity_sha256": digest(
            {"profile_generation": request.profile_generation, "profile_id": request.profile_id}
        ),
        "profile_generation": request.profile_generation,
        "product_family": request.product_family,
        "source_product": request.source_product,
        "source_edition": request.source_edition,
        "source_version": request.source_version,
        "source_build": request.source_build,
        "source_release_date": request.source_release_date,
        "source_support_status": request.source_support_status,
        "source_identity_sha256": digest(
            {
                "product_family": request.product_family,
                "source_build": request.source_build,
                "source_edition": request.source_edition,
                "source_product": request.source_product,
                "source_release_date": request.source_release_date,
                "source_version": request.source_version,
            }
        ),
        "mode": request.mode,
        "adapter_id": request.adapter_id,
        "source_profile_sha256": request.source_profile_sha256,
        "adapter_contract_sha256": request.adapter_contract_sha256,
        "evidence_set_sha256": digest(sorted(evidence_hashes)),
        "evaluated_at": evaluated_text,
        "expires_at": expires_text,
        "required_next_gates": next_gates,
    }
    _require(len(canonical_json(receipt).encode()) <= MAX_RECEIPT_BYTES, "Armsoft profile admission receipt is too large")
    return receipt


def validate_profile_admission_receipt(
    receipt: Mapping[str, Any],
    *,
    request: ProfileAdmissionRequest,
    policy: ProfileAdmissionPolicy | None = None,
    now: dt.datetime | None = None,
) -> None:
    _require(isinstance(receipt, Mapping), "Armsoft profile admission receipt is invalid")
    issued = _canonical_timestamp(receipt.get("evaluated_at"), field="receipt evaluated_at")
    expected = evaluate_profile_admission(request, policy=policy, evaluated_at=issued)
    _require(dict(receipt) == expected, "Armsoft profile admission receipt does not match the exact request and policy")
    expires = _canonical_timestamp(receipt.get("expires_at"), field="receipt expires_at")
    current = now or dt.datetime.now(dt.timezone.utc)
    _require(current.tzinfo is not None and current.utcoffset() is not None, "Armsoft profile admission validation lacks timezone")
    current = current.astimezone(dt.timezone.utc)
    _require(issued <= current < expires, "Armsoft profile admission receipt is outside its validity window")


def write_profile_admission_receipt(path: Path, receipt: Mapping[str, Any]) -> Path:
    payload = (json.dumps(dict(receipt), ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()
    _require(len(payload) <= MAX_RECEIPT_BYTES, "Armsoft profile admission receipt is too large")
    return _write_new_owner_file(path, payload, label="Armsoft profile admission receipt")


def admit_profile_request(
    request_path: Path,
    output_path: Path,
    *,
    evaluated_at: dt.datetime | None = None,
) -> dict[str, Any]:
    request = load_profile_admission_request(request_path)
    receipt = evaluate_profile_admission(request, evaluated_at=evaluated_at)
    write_profile_admission_receipt(output_path, receipt)
    return receipt
