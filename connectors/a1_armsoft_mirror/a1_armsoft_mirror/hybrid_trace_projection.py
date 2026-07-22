"""Immutable, reconciliation-gated Armsoft hybrid trace projection.

The SQL mirror remains the only financial projection. This module records
REST-to-SQL document and line trace evidence without duplicating journals,
balances, or P&L rows and without advancing a production cursor.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import sqlite3
import stat
import threading
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from .canonical import canonical_json, date_text, digest, timestamp_text
from .contract import MirrorContract
from .errors import ContractError
from .models import Entity
from .online_api import AccountantApiProfile, ApiDatasetBundle
from .online_application import OnlineApplicationRepository
from .online_hybrid_reconciliation import (
    HybridDocumentReconciliation,
    HybridReconciliationContract,
    HybridTransactionReconciliation,
)
from .online_staging import OnlineMirrorMappingContract
from .repository import MirrorRepository

HYBRID_TRACE_SCHEMA_VERSION = 1
MAX_POLICY_BYTES = 1024 * 1024
MAX_DOCUMENTS = 250_000
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
SAFE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
SAFE_VERSION_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+() /:-]{0,127}\Z")
DOCUMENT_TYPE_RE = re.compile(r"(?:0|[1-9][0-9]{0,9})\Z")
DISPOSITIONS = frozenset({"exact-trace-required", "sql-journal-only"})
EXPECTED_TRANSACTION_LINKAGE_FIELDS = frozenset({"fBASE", "fDBCR", "fTRANS"})


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("Armsoft hybrid trace JSON contains a duplicate object key")
        result[key] = value
    return result


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ContractError(message)


def _sha256(value: Any, *, field: str) -> str:
    _require(isinstance(value, str) and SHA256_RE.fullmatch(value) is not None, f"{field} is invalid")
    return value


def _safe_id(value: Any, *, field: str) -> str:
    _require(isinstance(value, str) and SAFE_ID_RE.fullmatch(value) is not None, f"{field} is invalid")
    return value


def _source_isn(value: Any, *, field: str) -> str:
    _require(isinstance(value, str), f"{field} must be a UUID")
    try:
        return str(uuid.UUID(value)).upper()
    except ValueError as exc:
        raise ContractError(f"{field} must be a UUID") from exc


def _now_text(value: dt.datetime | str | None = None) -> str:
    if value is None:
        value = dt.datetime.now(dt.timezone.utc)
    return timestamp_text(value, field="hybrid_trace_time") or ""


def _owner_file_bytes(path: Path, *, label: str, maximum: int = MAX_POLICY_BYTES) -> bytes:
    expanded = Path(path).expanduser()
    _require(expanded.is_absolute(), f"{label} path must be absolute")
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


@dataclass(frozen=True)
class HybridTraceProjectionContract:
    version: str
    digest: str
    online_contract_sha256: str
    online_mapping_contract_sha256: str
    hybrid_reconciliation_contract_sha256: str
    sql_mirror_contract_sha256: str

    @classmethod
    def load(
        cls,
        path: Path | None = None,
        digest_path: Path | None = None,
        *,
        hybrid_contract: HybridReconciliationContract | None = None,
        mapping_contract: OnlineMirrorMappingContract | None = None,
        mirror_contract: MirrorContract | None = None,
    ) -> HybridTraceProjectionContract:
        contract_path = path or Path(__file__).resolve().parents[1] / "hybrid_trace_projection_lock.json"
        try:
            raw = contract_path.read_bytes()
            checksum_path = digest_path or contract_path.with_suffix(".sha256")
            expected, filename = checksum_path.read_text(encoding="ascii").strip().split("  ", 1)
            payload = json.loads(raw, object_pairs_hook=_strict_object)
        except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
            raise ContractError("Armsoft hybrid trace projection contract cannot be parsed") from exc
        actual = hashlib.sha256(raw).hexdigest()
        _require(
            filename == contract_path.name and SHA256_RE.fullmatch(expected) is not None and expected == actual,
            "Armsoft hybrid trace projection contract digest does not match",
        )
        active_hybrid = hybrid_contract or HybridReconciliationContract.load()
        active_mapping = mapping_contract or OnlineMirrorMappingContract.load()
        active_mirror = mirror_contract or MirrorContract.load()
        expected_keys = {
            "contract_version",
            "controls",
            "hybrid_reconciliation_contract_sha256",
            "online_contract_sha256",
            "online_mapping_contract_sha256",
            "schema_version",
            "source_family",
            "sql_mirror_contract_sha256",
            "target_family",
        }
        expected_controls = {
            "amount_only_links_permitted": False,
            "application_cycle_integrity_required": True,
            "complete_transaction_window_required": True,
            "duplicate_financial_projection_permitted": False,
            "every_document_type_disposition_required": True,
            "financial_source": "authoritative_sql_mirror",
            "journal_only_types_require_customer_evidence": True,
            "native_odoo_accounting_writes": False,
            "online_projection": "trace_only",
            "production_cursor_permitted": False,
            "production_publication_permitted": False,
            "sql_publication_must_be_latest": True,
            "sql_reconciliation_must_pass": True,
            "unsupported_document_types_silently_omitted": False,
        }
        _require(
            isinstance(payload, dict)
            and set(payload) == expected_keys
            and payload["schema_version"] == 1
            and payload["contract_version"] == "0.1.0"
            and payload["source_family"] == "armsoft-accountant9-rest-over-authoritative-sql-mirror"
            and payload["target_family"] == "a1-armsoft-hybrid-trace-projection"
            and payload["online_contract_sha256"] == active_hybrid.online_contract_sha256
            and payload["online_mapping_contract_sha256"] == active_mapping.digest
            and payload["hybrid_reconciliation_contract_sha256"] == active_hybrid.digest
            and payload["sql_mirror_contract_sha256"] == active_mirror.digest
            and payload["controls"] == expected_controls,
            "Armsoft hybrid trace projection contract is stale or unsafe",
        )
        return cls(
            version=payload["contract_version"],
            digest=actual,
            online_contract_sha256=payload["online_contract_sha256"],
            online_mapping_contract_sha256=payload["online_mapping_contract_sha256"],
            hybrid_reconciliation_contract_sha256=payload["hybrid_reconciliation_contract_sha256"],
            sql_mirror_contract_sha256=payload["sql_mirror_contract_sha256"],
        )


@dataclass(frozen=True)
class HybridDocumentTypeControl:
    document_type: str
    disposition: str
    route: str | None
    reason: str
    evidence_sha256: str
    route_authority_sha256: str | None

    def __post_init__(self) -> None:
        _require(DOCUMENT_TYPE_RE.fullmatch(self.document_type) is not None, "hybrid document type is invalid")
        _require(self.disposition in DISPOSITIONS, "hybrid document disposition is invalid")
        _require(isinstance(self.reason, str) and 1 <= len(self.reason.strip()) <= 1024, "hybrid reason is invalid")
        _sha256(self.evidence_sha256, field="hybrid document evidence_sha256")
        if self.route_authority_sha256 is not None:
            _sha256(self.route_authority_sha256, field="hybrid route_authority_sha256")
        if self.disposition == "exact-trace-required":
            _require(
                isinstance(self.route, str) and SAFE_ID_RE.fullmatch(self.route) is not None, "hybrid route is invalid"
            )
        else:
            _require(self.route is None and self.route_authority_sha256 is None, "journal-only type claims a route")

    def value(self) -> dict[str, Any]:
        return {
            "disposition": self.disposition,
            "evidence_sha256": self.evidence_sha256,
            "reason": self.reason,
            "route": self.route,
            "route_authority_sha256": self.route_authority_sha256,
        }


@dataclass(frozen=True)
class HybridTraceCoveragePolicy:
    policy_id: str
    policy_generation: int
    profile_id: str
    profile_generation: int
    profile_sha256: str
    source_company_code: str
    source_product: str
    source_edition: str
    source_version: str
    source_build: str
    sql_source_product: str
    sql_source_version: str
    source_database_identity_sha256: str
    projection_contract_sha256: str
    document_types: Mapping[str, HybridDocumentTypeControl]

    @property
    def digest(self) -> str:
        return digest(self.value())

    def value(self) -> dict[str, Any]:
        return {
            "controls": {
                "amount_only_links_permitted": False,
                "duplicate_financial_projection_permitted": False,
                "every_document_type_disposition_required": True,
                "financial_source": "authoritative_sql_mirror",
                "native_odoo_accounting_writes": False,
                "online_projection": "trace_only",
                "production_cursor_permitted": False,
                "production_publication_permitted": False,
                "silent_document_omission_permitted": False,
            },
            "document_types": {key: value.value() for key, value in sorted(self.document_types.items())},
            "policy_generation": self.policy_generation,
            "policy_id": self.policy_id,
            "profile_generation": self.profile_generation,
            "profile_id": self.profile_id,
            "profile_sha256": self.profile_sha256,
            "projection_contract_sha256": self.projection_contract_sha256,
            "schema_version": 1,
            "source_build": self.source_build,
            "source_company_code": self.source_company_code,
            "source_database_identity_sha256": self.source_database_identity_sha256,
            "source_edition": self.source_edition,
            "source_product": self.source_product,
            "source_version": self.source_version,
            "sql_source_product": self.sql_source_product,
            "sql_source_version": self.sql_source_version,
        }

    def validate(
        self,
        *,
        profile: AccountantApiProfile,
        projection_contract: HybridTraceProjectionContract,
        hybrid_contract: HybridReconciliationContract,
    ) -> None:
        _safe_id(self.policy_id, field="hybrid policy_id")
        _safe_id(self.profile_id, field="hybrid profile_id")
        _safe_id(self.source_company_code, field="hybrid source_company_code")
        _require(
            type(self.policy_generation) is int
            and 1 <= self.policy_generation <= 1_000_000
            and type(self.profile_generation) is int
            and 1 <= self.profile_generation <= 1_000_000,
            "hybrid policy generation is invalid",
        )
        for field in (
            "source_product",
            "source_edition",
            "source_version",
            "source_build",
            "sql_source_product",
            "sql_source_version",
        ):
            value = getattr(self, field)
            _require(
                isinstance(value, str) and SAFE_VERSION_RE.fullmatch(value) is not None,
                f"hybrid {field} is invalid",
            )
        _sha256(self.profile_sha256, field="hybrid profile_sha256")
        _sha256(self.source_database_identity_sha256, field="hybrid source database identity")
        _sha256(self.projection_contract_sha256, field="hybrid projection contract")
        _require(bool(self.document_types), "hybrid document policy is empty")
        _require(
            self.profile_id == profile.profile_id
            and self.profile_generation == profile.profile_generation
            and self.profile_sha256 == profile.digest
            and self.source_company_code == profile.source_company_code
            and self.source_product == profile.source_product
            and self.source_edition == profile.source_edition
            and self.source_version == profile.source_version
            and self.source_build == profile.source_build
            and self.projection_contract_sha256 == projection_contract.digest,
            "hybrid policy differs from the exact customer profile or contract",
        )
        _require(
            set(self.document_types) == {item.document_type for item in self.document_types.values()},
            "hybrid document policy keys drifted",
        )
        for control in self.document_types.values():
            if control.disposition != "exact-trace-required":
                continue
            route = hybrid_contract.routes.get(control.route or "")
            _require(route is not None, "hybrid document policy route is not contract-locked")
            _require(
                route.disposition in {"exact-hybrid-candidate", "profile-certification-required"},
                "hybrid document policy route is not trace eligible",
            )
            _require(
                (route.disposition == "profile-certification-required") == (control.route_authority_sha256 is not None),
                "hybrid document policy route authority requirement differs",
            )

    @classmethod
    def load(
        cls,
        path: Path,
        *,
        profile: AccountantApiProfile,
        projection_contract: HybridTraceProjectionContract | None = None,
        hybrid_contract: HybridReconciliationContract | None = None,
    ) -> HybridTraceCoveragePolicy:
        active_projection = projection_contract or HybridTraceProjectionContract.load()
        active_hybrid = hybrid_contract or HybridReconciliationContract.load()
        raw = _owner_file_bytes(path, label="Armsoft hybrid trace coverage policy")
        try:
            payload = json.loads(raw, object_pairs_hook=_strict_object)
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise ContractError("Armsoft hybrid trace coverage policy cannot be parsed") from exc
        expected_keys = {
            "controls",
            "document_types",
            "policy_generation",
            "policy_id",
            "profile_generation",
            "profile_id",
            "profile_sha256",
            "projection_contract_sha256",
            "schema_version",
            "source_build",
            "source_company_code",
            "source_database_identity_sha256",
            "source_edition",
            "source_product",
            "source_version",
            "sql_source_product",
            "sql_source_version",
        }
        expected_controls = {
            "amount_only_links_permitted": False,
            "duplicate_financial_projection_permitted": False,
            "every_document_type_disposition_required": True,
            "financial_source": "authoritative_sql_mirror",
            "native_odoo_accounting_writes": False,
            "online_projection": "trace_only",
            "production_cursor_permitted": False,
            "production_publication_permitted": False,
            "silent_document_omission_permitted": False,
        }
        _require(
            isinstance(payload, dict)
            and set(payload) == expected_keys
            and payload["schema_version"] == 1
            and payload["controls"] == expected_controls
            and raw == (canonical_json(payload) + "\n").encode(),
            "Armsoft hybrid trace coverage policy shape is invalid",
        )
        raw_types = payload["document_types"]
        _require(isinstance(raw_types, dict) and raw_types, "Armsoft hybrid document policy is empty")
        controls: dict[str, HybridDocumentTypeControl] = {}
        control_keys = {"disposition", "evidence_sha256", "reason", "route", "route_authority_sha256"}
        for document_type, value in raw_types.items():
            _require(
                isinstance(value, dict) and set(value) == control_keys, "Armsoft hybrid document control is invalid"
            )
            controls[document_type] = HybridDocumentTypeControl(document_type=document_type, **value)
        policy = cls(
            policy_id=payload["policy_id"],
            policy_generation=payload["policy_generation"],
            profile_id=payload["profile_id"],
            profile_generation=payload["profile_generation"],
            profile_sha256=payload["profile_sha256"],
            source_company_code=payload["source_company_code"],
            source_product=payload["source_product"],
            source_edition=payload["source_edition"],
            source_version=payload["source_version"],
            source_build=payload["source_build"],
            sql_source_product=payload["sql_source_product"],
            sql_source_version=payload["sql_source_version"],
            source_database_identity_sha256=payload["source_database_identity_sha256"],
            projection_contract_sha256=payload["projection_contract_sha256"],
            document_types=MappingProxyType(controls),
        )
        policy.validate(profile=profile, projection_contract=active_projection, hybrid_contract=active_hybrid)
        _require(raw == (canonical_json(policy.value()) + "\n").encode(), "Armsoft hybrid policy is not canonical")
        return policy


@dataclass(frozen=True)
class HybridApplicationEvidence:
    cycle_id: str
    profile_id: str
    profile_sha256: str
    source_company_code: str
    through_date: str
    cycle_content_sha256: str
    source_set_sha256: str
    state: str
    reference_controls_passed: bool
    issue_count: int
    issue_groups: tuple[Mapping[str, Any], ...]
    datasets: tuple[Mapping[str, Any], ...]
    online_contract_sha256: str
    mapping_contract_sha256: str
    sql_mirror_contract_sha256: str


def load_hybrid_application_evidence(
    repository: OnlineApplicationRepository,
    *,
    profile_id: str,
    cycle_id: str,
) -> HybridApplicationEvidence:
    value = repository.hybrid_candidate_evidence(profile_id, cycle_id=cycle_id)
    _require(
        value.get("integrity_verified") is True
        and value.get("financial_reconciliation_eligible") is False
        and value.get("publication_eligible") is False
        and value.get("production_cursor_advanced") is False,
        "Armsoft hybrid application evidence weakens the staging boundary",
    )
    return HybridApplicationEvidence(
        cycle_id=value["cycle_id"],
        profile_id=value["profile_id"],
        profile_sha256=value["profile_sha256"],
        source_company_code=value["source_company_code"],
        through_date=value["through_date"],
        cycle_content_sha256=value["cycle_content_sha256"],
        source_set_sha256=value["source_set_sha256"],
        state=value["state"],
        reference_controls_passed=value["reference_controls_passed"],
        issue_count=value["issue_count"],
        issue_groups=tuple(MappingProxyType(dict(item)) for item in value["issue_groups"]),
        datasets=tuple(MappingProxyType(dict(item)) for item in value["datasets"]),
        online_contract_sha256=value["online_contract_sha256"],
        mapping_contract_sha256=value["mapping_contract_sha256"],
        sql_mirror_contract_sha256=value["sql_mirror_contract_sha256"],
    )


@dataclass(frozen=True)
class SqlMirrorPublicationEvidence:
    profile_id: str
    run_id: str
    snapshot_sha256: str
    contract_sha256: str
    source_product: str
    source_version: str
    source_database_identity_sha256: str
    reconciliation_sha256: str
    reconciliation_gate_count: int
    entities: tuple[Entity, ...]
    entity_set_sha256: str


def hybrid_entity_set_sha256(entities: Sequence[Entity]) -> str:
    return digest(
        [
            {
                "content_sha256": entity.content_sha256,
                "entity_key": entity.entity_key,
                "entity_type": entity.entity_type,
            }
            for entity in sorted(entities, key=lambda item: (item.entity_type, item.entity_key, item.content_sha256))
        ]
    )


def load_sql_publication_evidence(
    repository: MirrorRepository,
    *,
    profile_id: str,
    run_id: str,
) -> SqlMirrorPublicationEvidence:
    status = repository.status(profile_id)
    latest = status.get("latest_run")
    publication = status.get("latest_publication")
    reconciliation = status.get("latest_reconciliation")
    _require(
        isinstance(latest, dict)
        and isinstance(publication, dict)
        and latest.get("run_id") == run_id
        and publication.get("run_id") == run_id
        and latest.get("state") == "published",
        "Armsoft hybrid trace requires the latest SQL mirror publication",
    )
    _require(
        isinstance(reconciliation, dict)
        and reconciliation.get("run_id") == run_id
        and reconciliation.get("passed") is True
        and type(reconciliation.get("gate_count")) is int
        and reconciliation["gate_count"] > 0
        and reconciliation.get("failed_gate_count") == 0,
        "Armsoft hybrid trace requires passing SQL mirror reconciliation",
    )
    controls = repository.reconciliations(run_id)
    _require(
        len(controls) == reconciliation["gate_count"] and all(item["passed"] is True for item in controls),
        "Armsoft hybrid trace SQL reconciliation detail differs",
    )
    entity_values = repository.current_entities(profile_id)
    entities = tuple(
        Entity(
            entity_type=item["entity_type"],
            entity_key=item["entity_key"],
            payload=MappingProxyType(dict(item["payload"])),
            lineage=tuple(MappingProxyType(dict(lineage)) for lineage in item["lineage"]),
        )
        for item in entity_values
    )
    return SqlMirrorPublicationEvidence(
        profile_id=profile_id,
        run_id=run_id,
        snapshot_sha256=_sha256(publication.get("snapshot_sha256"), field="SQL snapshot_sha256"),
        contract_sha256=_sha256(publication.get("contract_sha256"), field="SQL contract_sha256"),
        source_product=publication.get("source_product"),
        source_version=publication.get("source_version"),
        source_database_identity_sha256=_sha256(
            publication.get("source_database_identity_sha256"), field="SQL source database identity"
        ),
        reconciliation_sha256=digest(controls),
        reconciliation_gate_count=len(controls),
        entities=entities,
        entity_set_sha256=hybrid_entity_set_sha256(entities),
    )


@dataclass(frozen=True)
class HybridProjectedDocument:
    document_isn: str
    document_type: str
    disposition: str
    route: str | None
    evidence_sha256: str
    reconciliation_sha256: str | None
    document_entity_key: str | None
    journal_entity_keys: tuple[str, ...]
    line_entity_keys: tuple[str, ...]
    route_authority_sha256: str | None

    @property
    def content_sha256(self) -> str:
        return digest(self.value())

    def value(self) -> dict[str, Any]:
        return {
            "disposition": self.disposition,
            "document_entity_key": self.document_entity_key,
            "document_isn": self.document_isn,
            "document_type": self.document_type,
            "evidence_sha256": self.evidence_sha256,
            "journal_entity_keys": list(self.journal_entity_keys),
            "line_entity_keys": list(self.line_entity_keys),
            "reconciliation_sha256": self.reconciliation_sha256,
            "route": self.route,
            "route_authority_sha256": self.route_authority_sha256,
        }


@dataclass(frozen=True)
class HybridTraceProjection:
    profile_id: str
    source_company_code: str
    window_start: str
    window_end: str
    application_cycle_id: str
    application_cycle_sha256: str
    sql_run_id: str
    sql_snapshot_sha256: str
    sql_reconciliation_sha256: str
    transaction_reconciliation_sha256: str
    policy_sha256: str
    projection_contract_sha256: str
    document_count: int
    exact_trace_count: int
    journal_only_count: int
    line_link_count: int
    documents: tuple[HybridProjectedDocument, ...]
    financial_source: str = "authoritative_sql_mirror"
    online_projection: str = "trace_only"
    candidate_projection_eligible: bool = True
    production_publication_eligible: bool = False
    production_cursor_advanced: bool = False
    duplicate_financial_projection: bool = False
    native_odoo_accounting_writes: bool = False

    def __post_init__(self) -> None:
        _safe_id(self.profile_id, field="hybrid projection profile_id")
        _safe_id(self.source_company_code, field="hybrid projection source_company_code")
        _safe_id(self.application_cycle_id, field="hybrid projection application_cycle_id")
        _safe_id(self.sql_run_id, field="hybrid projection sql_run_id")
        for field in (
            "application_cycle_sha256",
            "sql_snapshot_sha256",
            "sql_reconciliation_sha256",
            "transaction_reconciliation_sha256",
            "policy_sha256",
            "projection_contract_sha256",
        ):
            _sha256(getattr(self, field), field=f"hybrid projection {field}")
        _require(date_text(self.window_start, field="window_start") == self.window_start, "window_start is invalid")
        _require(date_text(self.window_end, field="window_end") == self.window_end, "window_end is invalid")
        _require(self.window_start <= self.window_end, "hybrid projection window is invalid")
        _require(
            self.documents == tuple(sorted(self.documents, key=lambda item: (item.document_isn, item.document_type)))
            and len({(item.document_isn, item.document_type) for item in self.documents}) == len(self.documents),
            "hybrid projected document inventory is invalid",
        )
        _require(
            self.document_count == len(self.documents)
            and self.exact_trace_count == sum(item.disposition == "exact-trace-required" for item in self.documents)
            and self.journal_only_count == sum(item.disposition == "sql-journal-only" for item in self.documents)
            and self.line_link_count == sum(len(item.line_entity_keys) for item in self.documents),
            "hybrid projection counts differ",
        )
        _require(
            self.financial_source == "authoritative_sql_mirror"
            and self.online_projection == "trace_only"
            and self.candidate_projection_eligible is True
            and self.production_publication_eligible is False
            and self.production_cursor_advanced is False
            and self.duplicate_financial_projection is False
            and self.native_odoo_accounting_writes is False,
            "hybrid projection safety boundary is invalid",
        )

    @property
    def content_sha256(self) -> str:
        return digest(self.value())

    def value(self) -> dict[str, Any]:
        return {
            "application_cycle_id": self.application_cycle_id,
            "application_cycle_sha256": self.application_cycle_sha256,
            "candidate_projection_eligible": self.candidate_projection_eligible,
            "document_count": self.document_count,
            "documents_sha256": digest(tuple(item.content_sha256 for item in self.documents)),
            "duplicate_financial_projection": self.duplicate_financial_projection,
            "exact_trace_count": self.exact_trace_count,
            "financial_source": self.financial_source,
            "journal_only_count": self.journal_only_count,
            "line_link_count": self.line_link_count,
            "native_odoo_accounting_writes": self.native_odoo_accounting_writes,
            "online_projection": self.online_projection,
            "policy_sha256": self.policy_sha256,
            "production_cursor_advanced": self.production_cursor_advanced,
            "production_publication_eligible": self.production_publication_eligible,
            "profile_id": self.profile_id,
            "projection_contract_sha256": self.projection_contract_sha256,
            "source_company_code": self.source_company_code,
            "sql_reconciliation_sha256": self.sql_reconciliation_sha256,
            "sql_run_id": self.sql_run_id,
            "sql_snapshot_sha256": self.sql_snapshot_sha256,
            "transaction_reconciliation_sha256": self.transaction_reconciliation_sha256,
            "window_end": self.window_end,
            "window_start": self.window_start,
        }


def _transaction_documents(bundle: ApiDatasetBundle) -> tuple[tuple[str, str], ...]:
    documents: set[tuple[str, str]] = set()
    for row in bundle.rows:
        _require(row.content_sha256 == digest(dict(row.values)), "Armsoft hybrid transaction row hash is invalid")
        isn = _source_isn(row.values.get("isn"), field="transactions.isn")
        raw_type = row.values.get("type")
        _require(
            type(raw_type) in {int, str} and DOCUMENT_TYPE_RE.fullmatch(str(raw_type)) is not None,
            "transactions.type is invalid",
        )
        documents.add((isn, str(raw_type)))
    _require(len(documents) <= MAX_DOCUMENTS, "Armsoft hybrid transaction document count exceeds its bound")
    return tuple(sorted(documents))


def _validate_application_evidence(
    evidence: HybridApplicationEvidence,
    *,
    bundle: ApiDatasetBundle,
    profile: AccountantApiProfile,
    projection_contract: HybridTraceProjectionContract,
) -> None:
    _require(
        evidence.profile_id == profile.profile_id
        and evidence.profile_sha256 == profile.digest
        and evidence.source_company_code == profile.source_company_code
        and evidence.through_date == date_text(bundle.request_parameters.get("endDate"), field="endDate")
        and evidence.online_contract_sha256 == projection_contract.online_contract_sha256
        and evidence.mapping_contract_sha256 == projection_contract.online_mapping_contract_sha256
        and evidence.sql_mirror_contract_sha256 == projection_contract.sql_mirror_contract_sha256
        and evidence.reference_controls_passed is True,
        "Armsoft hybrid application cycle differs from the exact source window",
    )
    transaction_datasets = [item for item in evidence.datasets if item.get("dataset") == "transactions"]
    _require(len(transaction_datasets) == 1, "Armsoft hybrid application cycle lacks one transaction dataset")
    transaction_dataset = transaction_datasets[0]
    _require(
        transaction_dataset.get("enabled") is True
        and transaction_dataset.get("present") is True
        and transaction_dataset.get("inventory_disposition") == "requires-review"
        and transaction_dataset.get("api_bundle_content_sha256") == bundle.content_sha256
        and transaction_dataset.get("row_count") == len(bundle.rows),
        "Armsoft hybrid application transaction evidence differs",
    )
    expected_issue_count = len(bundle.rows) * len(EXPECTED_TRANSACTION_LINKAGE_FIELDS)
    _require(
        evidence.issue_count == expected_issue_count
        and transaction_dataset.get("issue_count") == expected_issue_count
        and evidence.state == ("quarantined" if expected_issue_count else "validated_nonpublishing"),
        "Armsoft hybrid application issue cardinality differs",
    )
    expected_groups = {
        ("transactions", "ONLINE_EXACT_LINKAGE_MISSING", field): len(bundle.rows)
        for field in EXPECTED_TRANSACTION_LINKAGE_FIELDS
    }
    observed_groups = {
        (item.get("dataset"), item.get("rule_code"), item.get("field")): item.get("count")
        for item in evidence.issue_groups
    }
    _require(observed_groups == expected_groups, "Armsoft hybrid application has unresolved non-transaction issues")
    _require(
        all(item.get("issue_count") == 0 or item.get("dataset") == "transactions" for item in evidence.datasets),
        "Armsoft hybrid application has another unresolved dataset",
    )


def build_hybrid_trace_projection(
    *,
    profile: AccountantApiProfile,
    policy: HybridTraceCoveragePolicy,
    application: HybridApplicationEvidence,
    sql_publication: SqlMirrorPublicationEvidence,
    transactions_bundle: ApiDatasetBundle,
    transaction_reconciliation: HybridTransactionReconciliation,
    document_reconciliations: Sequence[HybridDocumentReconciliation],
    projection_contract: HybridTraceProjectionContract | None = None,
    hybrid_contract: HybridReconciliationContract | None = None,
) -> HybridTraceProjection:
    active_hybrid = hybrid_contract or HybridReconciliationContract.load()
    active_projection = projection_contract or HybridTraceProjectionContract.load(hybrid_contract=active_hybrid)
    policy.validate(profile=profile, projection_contract=active_projection, hybrid_contract=active_hybrid)
    _validate_application_evidence(
        application,
        bundle=transactions_bundle,
        profile=profile,
        projection_contract=active_projection,
    )
    _require(
        transactions_bundle.dataset == "transactions"
        and transactions_bundle.profile_id == profile.profile_id
        and transactions_bundle.profile_sha256 == profile.digest
        and transactions_bundle.source_company_code == profile.source_company_code
        and transactions_bundle.source_product == profile.source_product
        and transactions_bundle.source_edition == profile.source_edition
        and transactions_bundle.source_version == profile.source_version
        and transactions_bundle.source_build == profile.source_build
        and transactions_bundle.contract_sha256 == active_projection.online_contract_sha256
        and transactions_bundle.session_closed is True
        and transactions_bundle.publication_eligible is False,
        "Armsoft hybrid transaction bundle differs from the exact profile",
    )
    _require(
        transaction_reconciliation.profile_id == profile.profile_id
        and transaction_reconciliation.source_company_code == profile.source_company_code
        and transaction_reconciliation.source_bundle_sha256 == transactions_bundle.content_sha256
        and transaction_reconciliation.sql_entity_set_sha256 == sql_publication.entity_set_sha256
        and transaction_reconciliation.contract_sha256 == active_hybrid.digest
        and transaction_reconciliation.controls_passed is True
        and transaction_reconciliation.production_publication_eligible is False,
        "Armsoft hybrid transaction reconciliation is not publishable trace evidence",
    )
    _require(
        sql_publication.profile_id == profile.profile_id
        and sql_publication.contract_sha256 == active_projection.sql_mirror_contract_sha256
        and sql_publication.source_product == policy.sql_source_product
        and sql_publication.source_version == policy.sql_source_version
        and sql_publication.source_database_identity_sha256 == policy.source_database_identity_sha256
        and sql_publication.reconciliation_gate_count > 0,
        "Armsoft hybrid SQL publication differs from the exact customer source",
    )
    expected_documents = _transaction_documents(transactions_bundle)
    reconciliations: dict[tuple[str, str], HybridDocumentReconciliation] = {}
    for item in document_reconciliations:
        key = (item.document_isn, item.document_type)
        _require(key not in reconciliations, "Armsoft hybrid document reconciliation is duplicated")
        reconciliations[key] = item
    _require(
        set(reconciliations) <= set(expected_documents),
        "Armsoft hybrid trace includes a document outside the transaction window",
    )

    entity_index = {(item.entity_type, item.entity_key): item for item in sql_publication.entities}
    projected: list[HybridProjectedDocument] = []
    for document_isn, document_type in expected_documents:
        control = policy.document_types.get(document_type)
        _require(control is not None, f"Armsoft hybrid document type {document_type} has no explicit disposition")
        result = reconciliations.get((document_isn, document_type))
        if control.disposition == "sql-journal-only":
            _require(result is None, "Armsoft journal-only document unexpectedly claims a REST trace")
            document_key = f"document:{document_isn}"
            document_entity = entity_index.get(("document", document_key))
            journal_entities = tuple(
                item
                for item in sql_publication.entities
                if item.entity_type == "journal" and item.payload.get("document_key") == document_key
            )
            _require(
                document_entity is not None
                and str(document_entity.payload.get("document_type")) == document_type
                and document_entity.payload.get("source_isn") == document_isn
                and journal_entities
                and all(
                    item.payload.get("source_isn") == document_isn
                    and item.payload.get("amount_only_link_used") is False
                    for item in journal_entities
                ),
                "Armsoft journal-only disposition lacks exact SQL document and journal evidence",
            )
            matching_journals = tuple(sorted(item.entity_key for item in journal_entities))
            projected.append(
                HybridProjectedDocument(
                    document_isn=document_isn,
                    document_type=document_type,
                    disposition=control.disposition,
                    route=None,
                    evidence_sha256=control.evidence_sha256,
                    reconciliation_sha256=None,
                    document_entity_key=document_key,
                    journal_entity_keys=matching_journals,
                    line_entity_keys=(),
                    route_authority_sha256=None,
                )
            )
            continue
        _require(result is not None, "Armsoft exact-trace document reconciliation is missing")
        _require(
            result.profile_id == profile.profile_id
            and result.source_company_code == profile.source_company_code
            and result.route == control.route
            and result.route_authority_sha256 == control.route_authority_sha256
            and result.sql_entity_set_sha256 == sql_publication.entity_set_sha256
            and result.contract_sha256 == active_hybrid.digest
            and result.candidate_projection_eligible is True
            and result.production_publication_eligible is False
            and result.native_odoo_accounting_writes is False
            and not result.issues,
            "Armsoft exact document trace is incomplete or bound to another source",
        )
        _require(
            result.document_entity_key is not None
            and ("document", result.document_entity_key) in entity_index
            and all(("journal", key) in entity_index for key in result.journal_entity_keys),
            "Armsoft exact document trace target disappeared from the SQL publication",
        )
        for link in result.line_links:
            target = entity_index.get((link.target_entity_type, link.target_entity_key))
            _require(
                target is not None
                and target.content_sha256 == link.target_content_sha256
                and link.amount_only_link_used is False,
                "Armsoft exact line trace target changed after reconciliation",
            )
        projected.append(
            HybridProjectedDocument(
                document_isn=document_isn,
                document_type=document_type,
                disposition=control.disposition,
                route=result.route,
                evidence_sha256=control.evidence_sha256,
                reconciliation_sha256=result.content_sha256,
                document_entity_key=result.document_entity_key,
                journal_entity_keys=result.journal_entity_keys,
                line_entity_keys=tuple(link.target_entity_key for link in result.line_links),
                route_authority_sha256=result.route_authority_sha256,
            )
        )
    _require(
        set(reconciliations)
        == {
            item for item in expected_documents if policy.document_types[item[1]].disposition == "exact-trace-required"
        },
        "Armsoft hybrid exact trace coverage is incomplete",
    )
    documents = tuple(sorted(projected, key=lambda item: (item.document_isn, item.document_type)))
    return HybridTraceProjection(
        profile_id=profile.profile_id,
        source_company_code=profile.source_company_code,
        window_start=transaction_reconciliation.window_start,
        window_end=transaction_reconciliation.window_end,
        application_cycle_id=application.cycle_id,
        application_cycle_sha256=application.cycle_content_sha256,
        sql_run_id=sql_publication.run_id,
        sql_snapshot_sha256=sql_publication.snapshot_sha256,
        sql_reconciliation_sha256=sql_publication.reconciliation_sha256,
        transaction_reconciliation_sha256=transaction_reconciliation.content_sha256,
        policy_sha256=policy.digest,
        projection_contract_sha256=active_projection.digest,
        document_count=len(documents),
        exact_trace_count=sum(item.disposition == "exact-trace-required" for item in documents),
        journal_only_count=sum(item.disposition == "sql-journal-only" for item in documents),
        line_link_count=sum(len(item.line_entity_keys) for item in documents),
        documents=documents,
    )


@dataclass(frozen=True)
class HybridTraceCandidateReceipt:
    candidate_id: str
    profile_id: str
    window_end: str
    projection_sha256: str
    supersedes_candidate_id: str | None
    created: bool
    production_publication_eligible: bool = False
    production_cursor_advanced: bool = False

    def __post_init__(self) -> None:
        _safe_id(self.candidate_id, field="hybrid candidate_id")
        _safe_id(self.profile_id, field="hybrid candidate profile_id")
        _require(date_text(self.window_end, field="window_end") == self.window_end, "window_end is invalid")
        _sha256(self.projection_sha256, field="hybrid candidate projection_sha256")
        if self.supersedes_candidate_id is not None:
            _safe_id(self.supersedes_candidate_id, field="hybrid superseded candidate_id")
        _require(type(self.created) is bool, "hybrid candidate created flag is invalid")
        _require(
            self.production_publication_eligible is False and self.production_cursor_advanced is False,
            "hybrid candidate receipt weakens the nonpublishing boundary",
        )


class HybridTraceProjectionRepository:
    """Owner-only append-only candidate trace ledger; no production cursor."""

    def __init__(self, path: Path, *, create: bool = True) -> None:
        expanded = Path(path).expanduser()
        _require(expanded.is_absolute(), "Armsoft hybrid trace database path must be absolute")
        _require(
            not expanded.is_symlink() and not expanded.parent.is_symlink(),
            "Armsoft hybrid trace path may not use symlinks",
        )
        self.path = expanded.resolve(strict=False)
        self._lock = threading.RLock()
        self._prepare_path(create=create)
        if create:
            self._initialize()
        else:
            self._verify_schema()

    def _prepare_path(self, *, create: bool) -> None:
        parent = self.path.parent
        if parent.exists():
            metadata = os.lstat(parent)
            _require(
                stat.S_ISDIR(metadata.st_mode)
                and not stat.S_ISLNK(metadata.st_mode)
                and metadata.st_uid == os.getuid()
                and stat.S_IMODE(metadata.st_mode) & 0o077 == 0,
                "Armsoft hybrid trace database parent must be owner-only",
            )
        elif create:
            parent.mkdir(mode=0o700, parents=True)
            parent.chmod(0o700)
        else:
            raise ContractError("Armsoft hybrid trace database parent does not exist")
        if not self.path.exists() and create:
            flags = os.O_CREAT | os.O_EXCL | os.O_RDWR | getattr(os, "O_CLOEXEC", 0)
            flags |= getattr(os, "O_NOFOLLOW", 0)
            try:
                descriptor = os.open(self.path, flags, 0o600)
            except FileExistsError:
                pass
            else:
                os.close(descriptor)
        _require(self.path.exists(), "Armsoft hybrid trace database does not exist")
        metadata = os.lstat(self.path)
        _require(
            stat.S_ISREG(metadata.st_mode)
            and not stat.S_ISLNK(metadata.st_mode)
            and metadata.st_uid == os.getuid()
            and stat.S_IMODE(metadata.st_mode) == 0o600,
            "Armsoft hybrid trace database must be owner-only mode 0600",
        )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=5.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA trusted_schema=OFF")
        connection.execute("PRAGMA busy_timeout=5000")
        connection.execute("PRAGMA synchronous=FULL")
        return connection

    def _initialize(self) -> None:
        with self._lock, self._connect() as connection:
            connection.executescript(
                """
                PRAGMA journal_mode=DELETE;
                CREATE TABLE IF NOT EXISTS schema_metadata (
                    schema_version INTEGER PRIMARY KEY,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS hybrid_trace_candidates (
                    candidate_id TEXT PRIMARY KEY,
                    profile_id TEXT NOT NULL,
                    source_company_code TEXT NOT NULL,
                    window_start TEXT NOT NULL,
                    window_end TEXT NOT NULL,
                    application_cycle_id TEXT NOT NULL,
                    application_cycle_sha256 TEXT NOT NULL,
                    sql_run_id TEXT NOT NULL,
                    sql_snapshot_sha256 TEXT NOT NULL,
                    sql_reconciliation_sha256 TEXT NOT NULL,
                    transaction_reconciliation_sha256 TEXT NOT NULL,
                    policy_sha256 TEXT NOT NULL,
                    projection_contract_sha256 TEXT NOT NULL,
                    document_count INTEGER NOT NULL CHECK(document_count >= 0),
                    exact_trace_count INTEGER NOT NULL CHECK(exact_trace_count >= 0),
                    journal_only_count INTEGER NOT NULL CHECK(journal_only_count >= 0),
                    line_link_count INTEGER NOT NULL CHECK(line_link_count >= 0),
                    documents_sha256 TEXT NOT NULL,
                    supersedes_candidate_id TEXT REFERENCES hybrid_trace_candidates(candidate_id),
                    state TEXT NOT NULL CHECK(state = 'reconciled_nonpublishing'),
                    production_publication_eligible INTEGER NOT NULL CHECK(production_publication_eligible = 0),
                    production_cursor_advanced INTEGER NOT NULL CHECK(production_cursor_advanced = 0),
                    duplicate_financial_projection INTEGER NOT NULL CHECK(duplicate_financial_projection = 0),
                    native_odoo_accounting_writes INTEGER NOT NULL CHECK(native_odoo_accounting_writes = 0),
                    created_at TEXT NOT NULL,
                    projection_payload_json TEXT NOT NULL,
                    projection_sha256 TEXT NOT NULL UNIQUE
                );
                CREATE TABLE IF NOT EXISTS hybrid_trace_documents (
                    candidate_id TEXT NOT NULL REFERENCES hybrid_trace_candidates(candidate_id),
                    document_isn TEXT NOT NULL,
                    document_type TEXT NOT NULL,
                    disposition TEXT NOT NULL CHECK(disposition IN ('exact-trace-required', 'sql-journal-only')),
                    route TEXT,
                    evidence_sha256 TEXT NOT NULL,
                    reconciliation_sha256 TEXT,
                    document_entity_key TEXT NOT NULL,
                    journal_entity_keys_json TEXT NOT NULL,
                    line_entity_keys_json TEXT NOT NULL,
                    route_authority_sha256 TEXT,
                    payload_json TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL,
                    PRIMARY KEY(candidate_id, document_isn, document_type)
                );
                CREATE INDEX IF NOT EXISTS hybrid_trace_documents_lookup
                    ON hybrid_trace_documents(document_isn, document_type, candidate_id);
                CREATE TABLE IF NOT EXISTS hybrid_trace_audit_events (
                    event_id TEXT PRIMARY KEY,
                    occurred_at TEXT NOT NULL,
                    profile_id TEXT NOT NULL,
                    candidate_id TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    request_sha256 TEXT NOT NULL,
                    result_sha256 TEXT NOT NULL
                );
                """
            )
            for table in ("hybrid_trace_candidates", "hybrid_trace_documents", "hybrid_trace_audit_events"):
                connection.executescript(
                    f"""
                    CREATE TRIGGER IF NOT EXISTS {table}_immutable_update
                    BEFORE UPDATE ON {table} BEGIN
                        SELECT RAISE(ABORT, '{table} is append-only');
                    END;
                    CREATE TRIGGER IF NOT EXISTS {table}_immutable_delete
                    BEFORE DELETE ON {table} BEGIN
                        SELECT RAISE(ABORT, '{table} is append-only');
                    END;
                    """
                )
            connection.execute(
                "INSERT OR IGNORE INTO schema_metadata(schema_version, created_at) VALUES (?, ?)",
                (HYBRID_TRACE_SCHEMA_VERSION, _now_text()),
            )
        os.chmod(self.path, 0o600)
        self._verify_schema()

    def _verify_schema(self) -> None:
        required = {
            "hybrid_trace_audit_events",
            "hybrid_trace_candidates",
            "hybrid_trace_documents",
            "schema_metadata",
        }
        with self._lock, self._connect() as connection:
            metadata = connection.execute("SELECT schema_version FROM schema_metadata").fetchone()
            tables = {row["name"] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        _require(
            metadata is not None and metadata["schema_version"] == HYBRID_TRACE_SCHEMA_VERSION and required <= tables,
            "Armsoft hybrid trace database schema is not supported",
        )

    @staticmethod
    def _verified_candidate(connection: sqlite3.Connection, candidate_id: str) -> sqlite3.Row | None:
        row = connection.execute(
            "SELECT * FROM hybrid_trace_candidates WHERE candidate_id=?", (candidate_id,)
        ).fetchone()
        if row is None:
            return None
        documents = connection.execute(
            "SELECT payload_json, payload_sha256 FROM hybrid_trace_documents WHERE candidate_id=? ORDER BY document_isn, document_type",
            (candidate_id,),
        ).fetchall()
        hashes: list[str] = []
        for item in documents:
            try:
                payload = json.loads(item["payload_json"])
            except (TypeError, json.JSONDecodeError) as exc:
                raise ContractError("Armsoft hybrid trace stored document is invalid") from exc
            _require(digest(payload) == item["payload_sha256"], "Armsoft hybrid trace document integrity failed")
            hashes.append(item["payload_sha256"])
        _require(
            len(documents) == row["document_count"] and digest(tuple(hashes)) == row["documents_sha256"],
            "Armsoft hybrid trace document collection integrity failed",
        )
        try:
            projection = json.loads(row["projection_payload_json"])
        except (TypeError, json.JSONDecodeError) as exc:
            raise ContractError("Armsoft hybrid trace stored projection is invalid") from exc
        _require(
            digest(projection) == row["projection_sha256"]
            and projection["documents_sha256"] == row["documents_sha256"]
            and projection["document_count"] == row["document_count"]
            and row["state"] == "reconciled_nonpublishing"
            and row["production_publication_eligible"] == 0
            and row["production_cursor_advanced"] == 0
            and row["duplicate_financial_projection"] == 0
            and row["native_odoo_accounting_writes"] == 0,
            "Armsoft hybrid trace projection integrity failed",
        )
        return row

    def record_candidate(
        self,
        projection: HybridTraceProjection,
        *,
        actor: str = "hybrid-trace-certifier",
        created_at: dt.datetime | str | None = None,
    ) -> HybridTraceCandidateReceipt:
        normalized_actor = _safe_id(actor, field="hybrid trace actor")
        normalized_time = _now_text(created_at)
        projection_sha256 = projection.content_sha256
        candidate_id = (
            f"hybrid-trace-{digest({'profile_id': projection.profile_id, 'projection_sha256': projection_sha256})[:48]}"
        )
        request_sha256 = digest(
            {
                "actor": normalized_actor,
                "candidate_id": candidate_id,
                "profile_id": projection.profile_id,
                "projection_sha256": projection_sha256,
            }
        )
        document_hashes = tuple(item.content_sha256 for item in projection.documents)
        documents_sha256 = digest(document_hashes)
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = self._verified_candidate(connection, candidate_id)
            if existing is not None:
                _require(
                    existing["projection_sha256"] == projection_sha256,
                    "Armsoft hybrid trace candidate identity was reused",
                )
                outcome = "idempotent_replay"
                created = False
                supersedes = existing["supersedes_candidate_id"]
            else:
                previous = connection.execute(
                    """
                    SELECT candidate_id FROM hybrid_trace_candidates
                    WHERE profile_id=? AND window_end=?
                    ORDER BY created_at DESC, rowid DESC LIMIT 1
                    """,
                    (projection.profile_id, projection.window_end),
                ).fetchone()
                supersedes = previous["candidate_id"] if previous is not None else None
                values = projection.value()
                connection.execute(
                    """
                    INSERT INTO hybrid_trace_candidates(
                        candidate_id, profile_id, source_company_code, window_start, window_end,
                        application_cycle_id, application_cycle_sha256, sql_run_id, sql_snapshot_sha256,
                        sql_reconciliation_sha256, transaction_reconciliation_sha256, policy_sha256,
                        projection_contract_sha256, document_count, exact_trace_count, journal_only_count,
                        line_link_count, documents_sha256, supersedes_candidate_id, state,
                        production_publication_eligible, production_cursor_advanced,
                        duplicate_financial_projection, native_odoo_accounting_writes, created_at,
                        projection_payload_json, projection_sha256
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                              'reconciled_nonpublishing', 0, 0, 0, 0, ?, ?, ?)
                    """,
                    (
                        candidate_id,
                        projection.profile_id,
                        projection.source_company_code,
                        projection.window_start,
                        projection.window_end,
                        projection.application_cycle_id,
                        projection.application_cycle_sha256,
                        projection.sql_run_id,
                        projection.sql_snapshot_sha256,
                        projection.sql_reconciliation_sha256,
                        projection.transaction_reconciliation_sha256,
                        projection.policy_sha256,
                        projection.projection_contract_sha256,
                        projection.document_count,
                        projection.exact_trace_count,
                        projection.journal_only_count,
                        projection.line_link_count,
                        documents_sha256,
                        supersedes,
                        normalized_time,
                        canonical_json(values),
                        projection_sha256,
                    ),
                )
                for document in projection.documents:
                    payload = document.value()
                    connection.execute(
                        """
                        INSERT INTO hybrid_trace_documents(
                            candidate_id, document_isn, document_type, disposition, route,
                            evidence_sha256, reconciliation_sha256, document_entity_key,
                            journal_entity_keys_json, line_entity_keys_json, route_authority_sha256,
                            payload_json, payload_sha256
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            candidate_id,
                            document.document_isn,
                            document.document_type,
                            document.disposition,
                            document.route,
                            document.evidence_sha256,
                            document.reconciliation_sha256,
                            document.document_entity_key,
                            canonical_json(list(document.journal_entity_keys)),
                            canonical_json(list(document.line_entity_keys)),
                            document.route_authority_sha256,
                            canonical_json(payload),
                            document.content_sha256,
                        ),
                    )
                outcome = "reconciled_nonpublishing"
                created = True
            connection.execute(
                """
                INSERT INTO hybrid_trace_audit_events(
                    event_id, occurred_at, profile_id, candidate_id, actor,
                    action, outcome, request_sha256, result_sha256
                ) VALUES (?, ?, ?, ?, ?, 'record_candidate', ?, ?, ?)
                """,
                (
                    f"event-{uuid.uuid4().hex}",
                    normalized_time,
                    projection.profile_id,
                    candidate_id,
                    normalized_actor,
                    outcome,
                    request_sha256,
                    projection_sha256,
                ),
            )
            connection.commit()
            _require(
                self._verified_candidate(connection, candidate_id) is not None,
                "Armsoft hybrid trace candidate disappeared",
            )
        return HybridTraceCandidateReceipt(
            candidate_id=candidate_id,
            profile_id=projection.profile_id,
            window_end=projection.window_end,
            projection_sha256=projection_sha256,
            supersedes_candidate_id=supersedes,
            created=created,
        )

    def status(self, profile_id: str) -> dict[str, Any]:
        normalized_profile = _safe_id(profile_id, field="hybrid trace profile_id")
        with self._lock, self._connect() as connection:
            count = connection.execute(
                "SELECT COUNT(*) AS c FROM hybrid_trace_candidates WHERE profile_id=?", (normalized_profile,)
            ).fetchone()["c"]
            latest = connection.execute(
                """
                SELECT candidate_id FROM hybrid_trace_candidates WHERE profile_id=?
                ORDER BY window_end DESC, created_at DESC, rowid DESC LIMIT 1
                """,
                (normalized_profile,),
            ).fetchone()
            row = self._verified_candidate(connection, latest["candidate_id"]) if latest is not None else None
        return {
            "profile_id": normalized_profile,
            "candidate_count": int(count),
            "latest_candidate": dict(row) if row is not None else None,
            "candidate_trace_cursor": row["window_end"] if row is not None else None,
            "production_publication_eligible": False,
            "production_cursor_present": False,
        }

    def candidate(self, profile_id: str, candidate_id: str) -> dict[str, Any] | None:
        """Return one integrity-checked candidate and its bounded trace documents."""

        normalized_profile = _safe_id(profile_id, field="hybrid trace profile_id")
        normalized_candidate = _safe_id(candidate_id, field="hybrid trace candidate_id")
        with self._lock, self._connect() as connection:
            row = self._verified_candidate(connection, normalized_candidate)
            if row is None or row["profile_id"] != normalized_profile:
                return None
            latest_for_window = connection.execute(
                """
                SELECT candidate_id FROM hybrid_trace_candidates
                WHERE profile_id=? AND window_end=?
                ORDER BY created_at DESC, rowid DESC LIMIT 1
                """,
                (normalized_profile, row["window_end"]),
            ).fetchone()
            documents = connection.execute(
                """
                SELECT payload_json, payload_sha256 FROM hybrid_trace_documents
                WHERE candidate_id=? ORDER BY document_isn, document_type
                """,
                (normalized_candidate,),
            ).fetchall()
        return {
            **dict(row),
            "current_for_window": latest_for_window["candidate_id"] == normalized_candidate,
            "documents": [json.loads(item["payload_json"]) for item in documents],
            "document_payload_sha256s": [item["payload_sha256"] for item in documents],
        }

    def trace_document(
        self,
        profile_id: str,
        *,
        document_isn: str,
        document_type: str | None = None,
    ) -> dict[str, Any] | None:
        normalized_profile = _safe_id(profile_id, field="hybrid trace profile_id")
        normalized_isn = _source_isn(document_isn, field="hybrid trace document_isn")
        if document_type is not None:
            _require(DOCUMENT_TYPE_RE.fullmatch(document_type) is not None, "hybrid trace document_type is invalid")
        with self._lock, self._connect() as connection:
            query = """
                SELECT d.*, c.window_start, c.window_end, c.sql_run_id, c.sql_snapshot_sha256,
                       c.projection_sha256, c.created_at
                FROM hybrid_trace_documents d
                JOIN hybrid_trace_candidates c ON c.candidate_id=d.candidate_id
                WHERE c.profile_id=? AND d.document_isn=?
            """
            parameters: list[Any] = [normalized_profile, normalized_isn]
            if document_type is not None:
                query += " AND d.document_type=?"
                parameters.append(document_type)
            # A later-certified backdated correction must become the active trace for
            # this document without moving the profile's date cursor backwards.
            query += " ORDER BY c.created_at DESC, c.rowid DESC LIMIT 1"
            row = connection.execute(query, parameters).fetchone()
            if row is None:
                return None
            self._verified_candidate(connection, row["candidate_id"])
            payload = json.loads(row["payload_json"])
        return {
            **payload,
            "candidate_id": row["candidate_id"],
            "created_at": row["created_at"],
            "projection_sha256": row["projection_sha256"],
            "sql_run_id": row["sql_run_id"],
            "sql_snapshot_sha256": row["sql_snapshot_sha256"],
            "window_end": row["window_end"],
            "window_start": row["window_start"],
            "production_publication_eligible": False,
        }

    def unmapped_records(self, profile_id: str, *, limit: int = 200) -> dict[str, Any]:
        normalized_profile = _safe_id(profile_id, field="hybrid trace profile_id")
        _require(type(limit) is int and 1 <= limit <= 500, "hybrid trace unmapped limit is invalid")
        with self._lock, self._connect() as connection:
            latest = connection.execute(
                """
                SELECT candidate_id FROM hybrid_trace_candidates WHERE profile_id=?
                ORDER BY window_end DESC, created_at DESC, rowid DESC LIMIT 1
                """,
                (normalized_profile,),
            ).fetchone()
            if latest is None:
                return {"candidate_id": None, "records": [], "total": 0, "truncated": False}
            candidate_id = latest["candidate_id"]
            self._verified_candidate(connection, candidate_id)
            rows = connection.execute(
                """
                SELECT payload_json FROM hybrid_trace_documents
                WHERE candidate_id=? AND disposition='sql-journal-only'
                ORDER BY document_isn, document_type
                """,
                (candidate_id,),
            ).fetchall()
        records = [json.loads(row["payload_json"]) for row in rows]
        return {
            "candidate_id": candidate_id,
            "records": records[:limit],
            "total": len(records),
            "truncated": len(records) > limit,
            "production_publication_eligible": False,
        }


__all__ = [
    "HybridApplicationEvidence",
    "HybridDocumentTypeControl",
    "HybridProjectedDocument",
    "HybridTraceCandidateReceipt",
    "HybridTraceCoveragePolicy",
    "HybridTraceProjection",
    "HybridTraceProjectionContract",
    "HybridTraceProjectionRepository",
    "SqlMirrorPublicationEvidence",
    "build_hybrid_trace_projection",
    "hybrid_entity_set_sha256",
    "load_sql_publication_evidence",
    "load_hybrid_application_evidence",
]
