"""Verified, non-publishing staging for signed Armsoft Accountant 9 API bundles."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from .canonical import canonical_json, digest, timestamp_text
from .contract import FIELD_RE, REQUIRED_TRACE_TABLES, MirrorContract
from .errors import ContractError, SourceError
from .online_api import (
    DEFAULT_ONLINE_DIGEST,
    DEFAULT_ONLINE_LOCK,
    SAFE_ID,
    SHA256_RE,
    AccountantApiClient,
    AccountantApiContract,
    AccountantApiProfile,
    ApiDatasetBundle,
    ApiOperationContract,
    ApiPageEvidence,
    ApiProjectedRow,
    canonical_api_request_body,
    parse_nonpaginated_api_page,
    parse_paginated_api_page,
    project_api_rows,
    proposed_api_cursor,
)
from .online_inbox import SAFE_BUNDLE_ID_RE, ImmutableApiInbox, VerifiedApiInboxBundle

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MAPPING_LOCK = PACKAGE_ROOT / "online_mapping_lock.json"
DEFAULT_MAPPING_DIGEST = PACKAGE_ROOT / "online_mapping_lock.sha256"
MAPPING_DISPOSITIONS = frozenset({"staged", "analytics-only", "requires-review"})
TARGET_DISPOSITIONS = frozenset({"staged", "analytics-only", "excluded", "requires-review"})
SAFE_ENTITY_TYPE = re.compile(r"[a-z][a-z0-9_]{1,63}\Z")
ISSUE_CODE_RE = re.compile(r"[A-Z][A-Z0-9_]{2,95}\Z")


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("Armsoft online mapping contract contains a duplicate object key")
        result[key] = value
    return result


def _string_list(value: Any, *, label: str, allow_empty: bool = True) -> tuple[str, ...]:
    if not isinstance(value, list) or (not allow_empty and not value):
        raise ContractError(f"Armsoft online mapping {label} is invalid")
    if any(not isinstance(item, str) or not item for item in value) or len(set(value)) != len(value):
        raise ContractError(f"Armsoft online mapping {label} is invalid")
    return tuple(value)


@dataclass(frozen=True)
class OnlineDatasetMapping:
    dataset: str
    disposition: str
    reason: str
    identity_fields: tuple[str, ...]
    candidate_tables: tuple[str, ...]
    candidate_field_map: Mapping[str, str]
    missing_exact_linkage_keys: tuple[str, ...]
    staged_entity_type: str | None


@dataclass(frozen=True)
class OnlineTargetCoverage:
    table: str
    disposition: str
    reason: str
    datasets: tuple[str, ...]


@dataclass(frozen=True)
class OnlineMirrorMappingContract:
    version: str
    digest: str
    online_contract_sha256: str
    sql_mirror_contract_sha256: str
    datasets: Mapping[str, OnlineDatasetMapping]
    target_tables: Mapping[str, OnlineTargetCoverage]

    @classmethod
    def load(
        cls,
        lock_path: Path = DEFAULT_MAPPING_LOCK,
        digest_path: Path = DEFAULT_MAPPING_DIGEST,
        *,
        online_contract: AccountantApiContract | None = None,
        mirror_contract: MirrorContract | None = None,
    ) -> OnlineMirrorMappingContract:
        online_contract = online_contract or AccountantApiContract.load(
            DEFAULT_ONLINE_LOCK, DEFAULT_ONLINE_DIGEST
        )
        mirror_contract = mirror_contract or MirrorContract.load()
        try:
            raw = lock_path.read_bytes()
            expected, filename = digest_path.read_text(encoding="ascii").strip().split("  ", 1)
            payload = json.loads(raw, object_pairs_hook=_strict_object)
        except ContractError:
            raise
        except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
            raise ContractError("Armsoft online mapping contract cannot be loaded") from exc
        actual = hashlib.sha256(raw).hexdigest()
        if filename != lock_path.name or not SHA256_RE.fullmatch(expected) or actual != expected:
            raise ContractError("Armsoft online mapping contract digest does not match")
        expected_top = {
            "controls",
            "datasets",
            "mapping_version",
            "online_contract_sha256",
            "schema_version",
            "source_family",
            "sql_mirror_contract_sha256",
            "target_family",
            "target_tables",
        }
        if not isinstance(payload, dict) or set(payload) != expected_top or payload.get("schema_version") != 1:
            raise ContractError("Armsoft online mapping contract shape is invalid")
        expected_controls = {
            "amount_only_links_permitted": False,
            "native_odoo_accounting_writes": False,
            "production_publication_permitted": False,
            "signed_inbox_required": True,
            "unsupported_rows_quarantined": True,
        }
        if (
            payload.get("mapping_version") != "0.1.0"
            or payload.get("source_family") != online_contract.source_family
            or payload.get("target_family") != "a1-armsoft-source-neutral-online-staging"
            or payload.get("online_contract_sha256") != online_contract.digest
            or payload.get("sql_mirror_contract_sha256") != mirror_contract.digest
            or payload.get("controls") != expected_controls
        ):
            raise ContractError("Armsoft online mapping safety or contract binding drifted")

        raw_datasets = payload.get("datasets")
        if not isinstance(raw_datasets, dict) or set(raw_datasets) != set(online_contract.operations):
            raise ContractError("Armsoft online mapping dataset inventory is incomplete")
        dataset_keys = {
            "candidate_field_map",
            "candidate_tables",
            "disposition",
            "identity_fields",
            "missing_exact_linkage_keys",
            "reason",
            "staged_entity_type",
        }
        datasets: dict[str, OnlineDatasetMapping] = {}
        for dataset, raw_mapping in raw_datasets.items():
            if not isinstance(raw_mapping, dict) or set(raw_mapping) != dataset_keys:
                raise ContractError(f"Armsoft online mapping for {dataset} is invalid")
            operation = online_contract.operations[dataset]
            disposition = raw_mapping.get("disposition")
            reason = raw_mapping.get("reason")
            identity_fields = _string_list(
                raw_mapping.get("identity_fields"), label=f"identity fields for {dataset}"
            )
            candidate_tables = _string_list(
                raw_mapping.get("candidate_tables"),
                label=f"candidate tables for {dataset}",
                allow_empty=False,
            )
            missing_keys = _string_list(
                raw_mapping.get("missing_exact_linkage_keys"),
                label=f"missing linkage keys for {dataset}",
            )
            field_map = raw_mapping.get("candidate_field_map")
            entity_type = raw_mapping.get("staged_entity_type")
            if (
                disposition not in MAPPING_DISPOSITIONS
                or not isinstance(reason, str)
                or not reason.strip()
                or identity_fields != operation.identity_fields
                or any(table not in REQUIRED_TRACE_TABLES for table in candidate_tables)
                or any(not FIELD_RE.fullmatch(field) for field in missing_keys)
                or not isinstance(field_map, dict)
            ):
                raise ContractError(f"Armsoft online mapping for {dataset} is invalid")
            if any(
                not isinstance(source, str)
                or source not in operation.projection_fields
                or not isinstance(target, str)
                or not FIELD_RE.fullmatch(target)
                for source, target in field_map.items()
            ) or len(set(field_map.values())) != len(field_map):
                raise ContractError(f"Armsoft online field map for {dataset} is invalid")
            available_target_fields = {
                field for table in candidate_tables for field in mirror_contract.table(table).fields
            }
            if not set(field_map.values()) <= available_target_fields:
                raise ContractError(f"Armsoft online field map for {dataset} targets an unavailable field")
            if disposition == "staged":
                if (
                    operation.identity_policy != "strict"
                    or not identity_fields
                    or len(candidate_tables) != 1
                    or not isinstance(entity_type, str)
                    or not SAFE_ENTITY_TYPE.fullmatch(entity_type)
                ):
                    raise ContractError(f"Armsoft staged dataset {dataset} lacks an exact identity")
                target_identity = set(mirror_contract.table(candidate_tables[0]).identity)
                if not target_identity <= set(field_map.values()):
                    raise ContractError(f"Armsoft staged dataset {dataset} lacks the target identity fields")
            elif entity_type is not None or field_map:
                raise ContractError(f"Armsoft non-staged dataset {dataset} may not claim an entity map")
            if (disposition == "requires-review") != bool(missing_keys):
                raise ContractError(f"Armsoft online linkage-gap declaration for {dataset} is invalid")
            datasets[dataset] = OnlineDatasetMapping(
                dataset=dataset,
                disposition=disposition,
                reason=reason.strip(),
                identity_fields=identity_fields,
                candidate_tables=candidate_tables,
                candidate_field_map=MappingProxyType(dict(field_map)),
                missing_exact_linkage_keys=missing_keys,
                staged_entity_type=entity_type,
            )

        raw_targets = payload.get("target_tables")
        if not isinstance(raw_targets, dict) or set(raw_targets) != set(REQUIRED_TRACE_TABLES):
            raise ContractError("Armsoft online target-table inventory is incomplete")
        target_keys = {"datasets", "disposition", "reason"}
        targets: dict[str, OnlineTargetCoverage] = {}
        for table, raw_target in raw_targets.items():
            if not isinstance(raw_target, dict) or set(raw_target) != target_keys:
                raise ContractError(f"Armsoft online target coverage for {table} is invalid")
            disposition = raw_target.get("disposition")
            reason = raw_target.get("reason")
            target_datasets = _string_list(
                raw_target.get("datasets"), label=f"target datasets for {table}"
            )
            expected_target_datasets = {
                dataset for dataset, mapping in datasets.items() if table in mapping.candidate_tables
            }
            linked_dispositions = {
                datasets[dataset].disposition for dataset in target_datasets
            }
            if (
                disposition not in TARGET_DISPOSITIONS
                or not isinstance(reason, str)
                or not reason.strip()
                or not set(target_datasets) <= set(datasets)
                or set(target_datasets) != expected_target_datasets
                or (disposition == "excluded") != (len(target_datasets) == 0)
                or (disposition == "staged" and "staged" not in linked_dispositions)
                or (disposition == "analytics-only" and linked_dispositions != {"analytics-only"})
                or (disposition == "requires-review" and "requires-review" not in linked_dispositions)
            ):
                raise ContractError(f"Armsoft online target coverage for {table} is invalid")
            targets[table] = OnlineTargetCoverage(
                table=table,
                disposition=disposition,
                reason=reason.strip(),
                datasets=target_datasets,
            )
        return cls(
            version=payload["mapping_version"],
            digest=actual,
            online_contract_sha256=online_contract.digest,
            sql_mirror_contract_sha256=mirror_contract.digest,
            datasets=MappingProxyType(datasets),
            target_tables=MappingProxyType(targets),
        )


@dataclass(frozen=True)
class ApiStagingIssue:
    dataset: str
    source_position: str
    source_identity: str
    rule_code: str
    field: str | None
    message: str
    expected: str | None
    mapping_contract_sha256: str

    def __post_init__(self) -> None:
        if (
            not self.dataset
            or not SHA256_RE.fullmatch(self.source_position)
            or not SHA256_RE.fullmatch(self.source_identity)
            or not ISSUE_CODE_RE.fullmatch(self.rule_code)
            or (self.field is not None and not FIELD_RE.fullmatch(self.field))
            or not self.message
            or not SHA256_RE.fullmatch(self.mapping_contract_sha256)
        ):
            raise ContractError("Armsoft online staging issue is invalid")

    @property
    def fingerprint(self) -> str:
        # Source position is evidence, but is deliberately excluded so repagination
        # cannot change the issue identity for an otherwise identical source row.
        return digest(
            {
                "dataset": self.dataset,
                "source_identity": self.source_identity,
                "rule_code": self.rule_code,
                "field": self.field,
                "expected": self.expected,
                "mapping_contract_sha256": self.mapping_contract_sha256,
            }
        )


@dataclass(frozen=True)
class ApiStagedRecord:
    dataset: str
    disposition: str
    source_position: str
    source_identity: str
    business_identity_sha256: str | None
    content_sha256: str
    values: Mapping[str, Any]
    candidate_tables: tuple[str, ...]
    candidate_table: str | None
    staged_entity_type: str | None
    candidate_values: Mapping[str, Any]
    quarantined: bool

    def __post_init__(self) -> None:
        expected_source_identity = self.business_identity_sha256 or self.content_sha256
        if (
            self.disposition not in MAPPING_DISPOSITIONS
            or not SHA256_RE.fullmatch(self.source_position)
            or not SHA256_RE.fullmatch(self.source_identity)
            or not SHA256_RE.fullmatch(self.content_sha256)
            or (
                self.business_identity_sha256 is not None
                and not SHA256_RE.fullmatch(self.business_identity_sha256)
            )
            or self.source_identity != expected_source_identity
            or self.content_sha256 != digest(dict(self.values))
            or not self.candidate_tables
            or any(table not in REQUIRED_TRACE_TABLES for table in self.candidate_tables)
            or self.quarantined != (self.disposition == "requires-review")
        ):
            raise ContractError("Armsoft online staged record is invalid")
        if self.disposition == "staged":
            if (
                self.business_identity_sha256 is None
                or self.candidate_table not in self.candidate_tables
                or self.staged_entity_type is None
                or not SAFE_ENTITY_TYPE.fullmatch(self.staged_entity_type)
                or not self.candidate_values
            ):
                raise ContractError("Armsoft online candidate record lacks an exact identity map")
        elif self.candidate_table is not None or self.staged_entity_type is not None or self.candidate_values:
            raise ContractError("Armsoft online non-staged record claims a candidate projection")

    @property
    def content_identity_sha256(self) -> str:
        return digest(
            {
                "dataset": self.dataset,
                "disposition": self.disposition,
                "source_position": self.source_position,
                "source_identity": self.source_identity,
                "business_identity_sha256": self.business_identity_sha256,
                "content_sha256": self.content_sha256,
                "values": dict(self.values),
                "candidate_tables": list(self.candidate_tables),
                "candidate_table": self.candidate_table,
                "staged_entity_type": self.staged_entity_type,
                "candidate_values": dict(self.candidate_values),
                "quarantined": self.quarantined,
            }
        )


@dataclass(frozen=True)
class VerifiedApiStagingBundle:
    source_bundle: ApiDatasetBundle
    inbox_bundle_id: str
    inbox_manifest_sha256: str
    mapping_contract_sha256: str
    disposition: str
    records: tuple[ApiStagedRecord, ...]
    issues: tuple[ApiStagingIssue, ...]
    publication_eligible: bool = False
    mirror_projection_eligible: bool = False

    def __post_init__(self) -> None:
        record_positions = {record.source_position for record in self.records}
        if (
            self.disposition not in MAPPING_DISPOSITIONS
            or not SAFE_BUNDLE_ID_RE.fullmatch(self.inbox_bundle_id)
            or not SHA256_RE.fullmatch(self.inbox_manifest_sha256)
            or not SHA256_RE.fullmatch(self.mapping_contract_sha256)
            or self.publication_eligible is not False
            or self.mirror_projection_eligible is not False
            or any(
                record.dataset != self.source_bundle.dataset
                or record.disposition != self.disposition
                for record in self.records
            )
            or any(
                issue.dataset != self.source_bundle.dataset
                or issue.source_position not in record_positions
                for issue in self.issues
            )
            or (self.disposition != "requires-review" and self.issues)
        ):
            raise ContractError("Armsoft online staging bundle is invalid")

    @property
    def staged_count(self) -> int:
        return sum(record.disposition == "staged" for record in self.records)

    @property
    def analytics_count(self) -> int:
        return sum(record.disposition == "analytics-only" for record in self.records)

    @property
    def quarantined_count(self) -> int:
        return sum(record.quarantined for record in self.records)

    @property
    def content_sha256(self) -> str:
        return digest(
            {
                "source_bundle_sha256": self.source_bundle.content_sha256,
                "inbox_bundle_id": self.inbox_bundle_id,
                "inbox_manifest_sha256": self.inbox_manifest_sha256,
                "mapping_contract_sha256": self.mapping_contract_sha256,
                "disposition": self.disposition,
                "records": [record.content_identity_sha256 for record in self.records],
                "issues": [issue.fingerprint for issue in self.issues],
                "publication_eligible": self.publication_eligible,
                "mirror_projection_eligible": self.mirror_projection_eligible,
            }
        )


@dataclass(frozen=True)
class OnlineStagingAssessment:
    profile_id: str
    profile_sha256: str
    mapping_contract_sha256: str
    present_datasets: tuple[str, ...]
    missing_datasets: tuple[str, ...]
    row_counts: Mapping[str, int]
    inherited_issues: tuple[ApiStagingIssue, ...]
    reference_issues: tuple[ApiStagingIssue, ...]
    reference_controls_passed: bool
    financial_reconciliation_eligible: bool = False
    publication_eligible: bool = False

    def __post_init__(self) -> None:
        if (
            not SAFE_ID.fullmatch(self.profile_id)
            or not SHA256_RE.fullmatch(self.profile_sha256)
            or not SHA256_RE.fullmatch(self.mapping_contract_sha256)
            or len(set(self.present_datasets)) != len(self.present_datasets)
            or len(set(self.missing_datasets)) != len(self.missing_datasets)
            or set(self.present_datasets) & set(self.missing_datasets)
            or set(self.row_counts) != set(self.present_datasets)
            or any(
                isinstance(count, bool) or not isinstance(count, int) or count < 0
                for count in self.row_counts.values()
            )
            or self.reference_controls_passed
            != (not self.missing_datasets and not self.reference_issues)
            or self.financial_reconciliation_eligible is not False
            or self.publication_eligible is not False
        ):
            raise ContractError("Armsoft online staging assessment is invalid")

    @property
    def blocking_issues(self) -> tuple[ApiStagingIssue, ...]:
        return self.inherited_issues + self.reference_issues

    @property
    def content_sha256(self) -> str:
        return digest(
            {
                "profile_id": self.profile_id,
                "profile_sha256": self.profile_sha256,
                "mapping_contract_sha256": self.mapping_contract_sha256,
                "present_datasets": list(self.present_datasets),
                "missing_datasets": list(self.missing_datasets),
                "row_counts": dict(self.row_counts),
                "inherited_issues": [issue.fingerprint for issue in self.inherited_issues],
                "reference_issues": [issue.fingerprint for issue in self.reference_issues],
                "reference_controls_passed": self.reference_controls_passed,
                "financial_reconciliation_eligible": self.financial_reconciliation_eligible,
                "publication_eligible": self.publication_eligible,
            }
        )


class VerifiedApiInboxStager:
    """Rebuild signed REST evidence and classify it without publishing a mirror row."""

    def __init__(
        self,
        *,
        online_contract: AccountantApiContract,
        mirror_contract: MirrorContract,
        mapping_contract: OnlineMirrorMappingContract,
    ) -> None:
        if (
            mapping_contract.online_contract_sha256 != online_contract.digest
            or mapping_contract.sql_mirror_contract_sha256 != mirror_contract.digest
        ):
            raise ContractError("Armsoft online stager contracts are not exactly bound")
        self.online_contract = online_contract
        self.mirror_contract = mirror_contract
        self.mapping_contract = mapping_contract

    @staticmethod
    def _validated_parameters(
        operation: ApiOperationContract,
        raw_parameters: Any,
        *,
        profile: AccountantApiProfile,
    ) -> Mapping[str, Any]:
        if not isinstance(raw_parameters, dict):
            raise ContractError("Armsoft online inbox request parameters are invalid")
        allowed = set(operation.allowed_parameters)
        if operation.pagination:
            allowed.add("pageSize")
        if not set(raw_parameters) <= allowed or not set(operation.required_parameters) <= set(raw_parameters):
            raise ContractError("Armsoft online inbox request parameters drifted")
        if operation.pagination:
            if raw_parameters.get("pageSize") != profile.page_size:
                raise ContractError("Armsoft online inbox page size differs from the customer profile")
        elif "pageSize" in raw_parameters:
            raise ContractError("Armsoft online inbox non-paginated request contains a page size")
        normalized: dict[str, Any] = {}
        for key, value in raw_parameters.items():
            if key == "pageSize":
                normalized[key] = value
            else:
                normalized[key] = AccountantApiClient._validate_scalar(value, field_name=key)
        if normalized != raw_parameters:
            raise ContractError("Armsoft online inbox request parameters are not canonical")
        if {"startDate", "endDate"} <= set(normalized):
            start = dt.date.fromisoformat(normalized["startDate"])
            end = dt.date.fromisoformat(normalized["endDate"])
            if start > end or (end - start).days > profile.maximum_window_days:
                raise ContractError("Armsoft online inbox date window exceeds the customer profile")
        return MappingProxyType(normalized)

    @staticmethod
    def _profile_binding(manifest: Mapping[str, Any], profile: AccountantApiProfile) -> None:
        source = manifest["source"]
        expected = {
            "company_code": profile.source_company_code,
            "edition": profile.source_edition,
            "product": profile.source_product,
            "profile_id": profile.profile_id,
            "profile_sha256": profile.digest,
            "source_build": profile.source_build,
            "source_version": profile.source_version,
            "version_response": profile.expected_version_response,
        }
        if source != expected:
            raise ContractError("Armsoft online inbox source identity differs from the customer profile")

    def reconstruct(
        self,
        verified: VerifiedApiInboxBundle,
        *,
        profile: AccountantApiProfile,
    ) -> ApiDatasetBundle:
        """Independently reconstruct the acquisition bundle from signed raw pages."""

        profile.validate(self.online_contract)
        manifest = verified.manifest
        dataset = manifest["dataset"]
        if dataset not in profile.enabled_datasets or dataset not in self.mapping_contract.datasets:
            raise ContractError("Armsoft online inbox dataset is not enabled for the customer profile")
        if manifest["contract"] != {
            "online_contract_sha256": self.online_contract.digest,
            "openapi_sha256": self.online_contract.openapi_sha256,
        }:
            raise ContractError("Armsoft online inbox contract identity drifted")
        self._profile_binding(manifest, profile)
        if len(verified.raw_pages) != manifest["page_count"]:
            raise ContractError("Armsoft online staging requires all verified raw pages")
        if len(verified.raw_pages) > profile.maximum_pages:
            raise ContractError("Armsoft online inbox exceeds the customer page limit")
        operation = self.online_contract.operations[dataset]
        parameters = self._validated_parameters(
            operation,
            manifest["extraction"]["request_parameters"],
            profile=profile,
        )
        pages: list[ApiPageEvidence] = []
        rows: list[ApiProjectedRow] = []
        strict_identities: set[str] = set()
        session_id: str | None = None
        for page_index, (raw_page, page_manifest) in enumerate(
            zip(verified.raw_pages, manifest["pages"], strict=True)
        ):
            if len(raw_page) > profile.maximum_response_bytes:
                raise ContractError("Armsoft online inbox page exceeds the customer response limit")
            response_sha256 = hashlib.sha256(raw_page).hexdigest()
            expected_path = operation.path if page_index == 0 else operation.next_path
            if page_manifest["source_path"] != expected_path:
                raise ContractError("Armsoft online inbox source operation path drifted")
            if operation.pagination:
                previous_session = session_id
                session_id, has_more, raw_rows = parse_paginated_api_page(
                    raw_page,
                    maximum_rows=self.online_contract.maximum_response_page_rows,
                    expected_session_id=session_id,
                )
                if has_more is not (page_index < len(verified.raw_pages) - 1):
                    raise SourceError("Armsoft online inbox pagination completion marker drifted")
                request_body = (
                    dict(parameters)
                    if page_index == 0
                    else {"id": previous_session or session_id, "close": False}
                )
                expected_request_sha256 = hashlib.sha256(
                    canonical_api_request_body(request_body)
                ).hexdigest()
            else:
                if len(verified.raw_pages) != 1:
                    raise SourceError("Armsoft online inbox non-paginated dataset contains multiple pages")
                raw_rows = parse_nonpaginated_api_page(
                    raw_page,
                    maximum_rows=profile.maximum_rows_per_dataset,
                )
                expected_request_sha256 = hashlib.sha256(b"").hexdigest()
            if page_manifest["request_sha256"] != expected_request_sha256:
                raise ContractError("Armsoft online inbox source request digest drifted")
            pages.append(
                ApiPageEvidence(
                    page_index=page_index,
                    path=str(expected_path),
                    request_sha256=expected_request_sha256,
                    response_sha256=response_sha256,
                    response_bytes=len(raw_page),
                    raw_body=raw_page,
                )
            )
            rows.extend(
                project_api_rows(
                    operation=operation,
                    response_sha256=response_sha256,
                    raw_rows=raw_rows,
                    strict_identities=strict_identities,
                )
            )
            if len(rows) > profile.maximum_rows_per_dataset:
                raise SourceError("Armsoft online inbox exceeds the customer dataset row limit")
        if len(rows) != manifest["row_count"]:
            raise ContractError("Armsoft online inbox row count differs from reconstructed evidence")
        projection_sha256 = digest(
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
        if projection_sha256 != manifest["normalized_projection_sha256"]:
            raise ContractError("Armsoft online inbox normalized projection digest drifted")
        proposed_cursor_value = proposed_api_cursor(
            operation,
            rows,
            naive_timestamp_utc_offset_minutes=profile.naive_timestamp_utc_offset_minutes,
        )
        if proposed_cursor_value != manifest["extraction"]["proposed_cursor"]:
            raise ContractError("Armsoft online inbox proposed cursor differs from reconstructed evidence")
        extraction_id = manifest["extraction"]["extraction_id"]
        if not isinstance(extraction_id, str) or not SAFE_ID.fullmatch(extraction_id):
            raise ContractError("Armsoft online inbox extraction identity is invalid")
        fetched_at = timestamp_text(manifest["extraction"]["fetched_at"], field="fetched_at") or ""
        bundle = ApiDatasetBundle(
            extraction_id=extraction_id,
            profile_id=profile.profile_id,
            profile_sha256=profile.digest,
            source_company_code=profile.source_company_code,
            source_product=profile.source_product,
            source_edition=profile.source_edition,
            source_version=profile.source_version,
            source_build=profile.source_build,
            contract_sha256=self.online_contract.digest,
            openapi_sha256=self.online_contract.openapi_sha256,
            source_version_response=profile.expected_version_response,
            dataset=dataset,
            fetched_at=fetched_at,
            request_parameters=parameters,
            pages=tuple(pages),
            rows=tuple(rows),
            proposed_cursor=proposed_cursor_value,
            session_closed=True,
            publication_eligible=False,
        )
        if bundle.content_sha256 != manifest["api_bundle_content_sha256"]:
            raise ContractError("Armsoft online inbox API bundle digest differs from raw evidence")
        return bundle

    def stage(
        self,
        verified: VerifiedApiInboxBundle,
        *,
        profile: AccountantApiProfile,
    ) -> VerifiedApiStagingBundle:
        bundle = self.reconstruct(verified, profile=profile)
        mapping = self.mapping_contract.datasets[bundle.dataset]
        records: list[ApiStagedRecord] = []
        issues: list[ApiStagingIssue] = []
        for row in bundle.rows:
            source_identity = row.business_identity_sha256 or row.content_sha256
            candidate_table = mapping.candidate_tables[0] if mapping.disposition == "staged" else None
            candidate_values = {
                target: row.values[source]
                for source, target in mapping.candidate_field_map.items()
                if source in row.values
            }
            if candidate_table is not None:
                required_identity = set(self.mirror_contract.table(candidate_table).identity)
                if not required_identity <= set(candidate_values):
                    raise SourceError("Armsoft online staged row lost an exact candidate identity")
            quarantined = mapping.disposition == "requires-review"
            records.append(
                ApiStagedRecord(
                    dataset=bundle.dataset,
                    disposition=mapping.disposition,
                    source_position=row.source_position,
                    source_identity=source_identity,
                    business_identity_sha256=row.business_identity_sha256,
                    content_sha256=row.content_sha256,
                    values=MappingProxyType(dict(row.values)),
                    candidate_tables=mapping.candidate_tables,
                    candidate_table=candidate_table,
                    staged_entity_type=mapping.staged_entity_type,
                    candidate_values=MappingProxyType(candidate_values),
                    quarantined=quarantined,
                )
            )
            for missing_key in mapping.missing_exact_linkage_keys:
                issues.append(
                    ApiStagingIssue(
                        dataset=bundle.dataset,
                        source_position=row.source_position,
                        source_identity=source_identity,
                        rule_code="ONLINE_EXACT_LINKAGE_MISSING",
                        field=missing_key,
                        message=mapping.reason,
                        expected="Exact source key required before mirror projection",
                        mapping_contract_sha256=self.mapping_contract.digest,
                    )
                )
        return VerifiedApiStagingBundle(
            source_bundle=bundle,
            inbox_bundle_id=verified.receipt.bundle_id,
            inbox_manifest_sha256=verified.receipt.manifest_sha256,
            mapping_contract_sha256=self.mapping_contract.digest,
            disposition=mapping.disposition,
            records=tuple(records),
            issues=tuple(issues),
            publication_eligible=False,
            mirror_projection_eligible=False,
        )

    @staticmethod
    def _record_index(
        bundles: Mapping[str, VerifiedApiStagingBundle],
        dataset: str,
        field: str,
    ) -> Mapping[str, tuple[ApiStagedRecord, ...]]:
        bundle = bundles.get(dataset)
        if bundle is None:
            return MappingProxyType({})
        index: dict[str, list[ApiStagedRecord]] = {}
        for record in bundle.records:
            value = record.values.get(field)
            if value in (None, ""):
                continue
            index.setdefault(canonical_json(value), []).append(record)
        return MappingProxyType({key: tuple(records) for key, records in index.items()})

    def _reference_issue(
        self,
        record: ApiStagedRecord,
        *,
        field: str,
        ambiguous: bool,
        expected: str,
    ) -> ApiStagingIssue:
        return ApiStagingIssue(
            dataset=record.dataset,
            source_position=record.source_position,
            source_identity=record.source_identity,
            rule_code=(
                "ONLINE_REFERENCE_AMBIGUOUS" if ambiguous else "ONLINE_REFERENCE_MISSING"
            ),
            field=field,
            message=(
                "The exact online source reference resolves to more than one directory row."
                if ambiguous
                else "The exact online source reference has no row in the supplied directory bundle."
            ),
            expected=expected,
            mapping_contract_sha256=self.mapping_contract.digest,
        )

    def assess_dataset_set(
        self,
        bundles: Sequence[VerifiedApiStagingBundle],
        *,
        profile: AccountantApiProfile,
    ) -> OnlineStagingAssessment:
        """Run exact reference controls across a set of independently staged datasets."""

        profile.validate(self.online_contract)
        by_dataset: dict[str, VerifiedApiStagingBundle] = {}
        for bundle in bundles:
            if not isinstance(bundle, VerifiedApiStagingBundle):
                raise ContractError("Armsoft online assessment received an invalid staging bundle")
            dataset = bundle.source_bundle.dataset
            if dataset in by_dataset:
                raise ContractError("Armsoft online assessment contains a duplicate dataset")
            if (
                dataset not in profile.enabled_datasets
                or bundle.source_bundle.profile_id != profile.profile_id
                or bundle.source_bundle.profile_sha256 != profile.digest
                or bundle.source_bundle.source_company_code != profile.source_company_code
                or bundle.source_bundle.source_product != profile.source_product
                or bundle.source_bundle.source_edition != profile.source_edition
                or bundle.source_bundle.source_version != profile.source_version
                or bundle.source_bundle.source_build != profile.source_build
                or bundle.source_bundle.contract_sha256 != self.online_contract.digest
                or bundle.mapping_contract_sha256 != self.mapping_contract.digest
            ):
                raise ContractError("Armsoft online assessment bundle differs from the exact customer profile")
            by_dataset[dataset] = bundle

        present = tuple(sorted(by_dataset))
        missing = tuple(sorted(set(profile.enabled_datasets) - set(present)))
        inherited_issues = tuple(
            sorted(
                (issue for bundle in by_dataset.values() for issue in bundle.issues),
                key=lambda issue: (issue.dataset, issue.source_identity, issue.field or "", issue.fingerprint),
            )
        )
        reference_issues: list[ApiStagingIssue] = []

        def check_reference(
            source_dataset: str,
            source_field: str,
            target_dataset: str,
            target_field: str,
            issue_field: str,
        ) -> None:
            source_bundle = by_dataset.get(source_dataset)
            if source_bundle is None or target_dataset not in by_dataset:
                return
            target_index = self._record_index(by_dataset, target_dataset, target_field)
            for record in source_bundle.records:
                value = record.values.get(source_field)
                if value in (None, ""):
                    continue
                matches = target_index.get(canonical_json(value), ())
                if len(matches) != 1:
                    reference_issues.append(
                        self._reference_issue(
                            record,
                            field=issue_field,
                            ambiguous=len(matches) > 1,
                            expected=f"Exactly one {target_dataset}.{target_field} row",
                        )
                    )

        check_reference("documents", "partnerId", "partners", "id", "fPARTID")
        check_reference("material_balances", "id", "materials", "id", "fMTID")
        check_reference("material_balances", "storage", "storages", "code", "fCODE")
        check_reference(
            "material_balances", "partySupplierId", "partners", "id", "fPARTID"
        )
        check_reference("material_operations", "materialId", "materials", "id", "fMTID")
        check_reference("material_operations", "storage", "storages", "code", "fCODE")
        check_reference(
            "received_items_services", "supplierCode", "partners", "code", "fPARTCODE"
        )

        received = by_dataset.get("received_items_services")
        if received is not None and "materials" in by_dataset and "services" in by_dataset:
            material_codes = self._record_index(by_dataset, "materials", "code")
            service_codes = self._record_index(by_dataset, "services", "code")
            for record in received.records:
                value = record.values.get("itemCode")
                if value in (None, ""):
                    continue
                key = canonical_json(value)
                matches = (*material_codes.get(key, ()), *service_codes.get(key, ()))
                if len(matches) != 1:
                    reference_issues.append(
                        self._reference_issue(
                            record,
                            field="fITEMID",
                            ambiguous=len(matches) > 1,
                            expected="Exactly one material or service code row",
                        )
                    )

        ordered_reference_issues = tuple(
            sorted(
                reference_issues,
                key=lambda issue: (issue.dataset, issue.source_identity, issue.field or "", issue.fingerprint),
            )
        )
        return OnlineStagingAssessment(
            profile_id=profile.profile_id,
            profile_sha256=profile.digest,
            mapping_contract_sha256=self.mapping_contract.digest,
            present_datasets=present,
            missing_datasets=missing,
            row_counts=MappingProxyType(
                {dataset: len(by_dataset[dataset].records) for dataset in present}
            ),
            inherited_issues=inherited_issues,
            reference_issues=ordered_reference_issues,
            reference_controls_passed=not missing and not ordered_reference_issues,
            financial_reconciliation_eligible=False,
            publication_eligible=False,
        )

    def stage_from_inbox(
        self,
        inbox: ImmutableApiInbox,
        bundle_id: str,
        *,
        public_key_path: Path,
        profile: AccountantApiProfile,
    ) -> VerifiedApiStagingBundle:
        verified = inbox.verify(
            bundle_id,
            public_key_path=public_key_path,
            include_raw_pages=True,
        )
        return self.stage(verified, profile=profile)
