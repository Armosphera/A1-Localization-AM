"""Incremental, idempotent, reconciliation-gated Armsoft mirror engine."""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from typing import Any, Mapping

from .canonical import canonical_json, sha256_text, timestamp_text
from .contract import MirrorContract, TableContract
from .errors import ArmsoftMirrorError, ContractError
from .models import ExtractionBundle, Issue, SyncResult
from .normalization import TraceNormalizer
from .reconciliation import Reconciler
from .repository import MirrorRepository, RawVersion


PARENT_FIELDS = {
    "ENTRIES": "fBASE",
    "MTHI": "fBASE",
    "MTINCOMELIST": "fISN",
    "MTMOVELIST": "fISN",
    "PARTIES": "fPARTYBASE",
    "RECEIVEDSERVICELIST": "fISN",
    "RECEIVEDTAXINVOICELIST": "fISN",
}


class SyncEngine:
    def __init__(self, repository: MirrorRepository, contract: MirrorContract | None = None) -> None:
        self.repository = repository
        self.contract = contract or MirrorContract.load()
        self.reconciler = Reconciler(self.contract)

    def sync(
        self,
        bundle: ExtractionBundle,
        *,
        request_id: str | None = None,
        request_attempt: int | None = None,
    ) -> SyncResult:
        if (request_id is None) != (request_attempt is None):
            raise ContractError("Armsoft synchronization lease identity is incomplete")
        if bundle.contract_sha256 != self.contract.digest:
            raise ContractError("Armsoft extraction is bound to a different source-mirror contract")
        self._validate_bundle_metadata(bundle)
        self._validate_published_source_binding(bundle)
        existing = self.repository.find_run(bundle.profile_id, bundle.content_sha256)
        if existing is not None:
            return self.repository.result_for_run(str(existing["run_id"]), idempotent=True)
        run_id = self.repository.create_run(bundle)
        try:
            self._validate_retry(bundle)
            inventory_issues = self._inventory(run_id, bundle)
            staged, staged_versions, raw_added, extract_issues = self._stage(run_id, bundle)
            issues = [*inventory_issues, *extract_issues]
            if any(issue.severity == "blocking" for issue in issues):
                self.repository.record_issues(run_id, bundle.profile_id, issues)
                self.repository.finish_failed(
                    run_id,
                    state="quarantined",
                    code="EXTRACTION_CONTRACT_FAILED",
                    message="Source inventory or table extraction violated the checksummed contract.",
                )
                return self.repository.result_for_run(run_id)

            self.repository.set_run_state(run_id, "validating")
            snapshot = self._overlay(bundle, staged_versions)
            entities, graph_issues = TraceNormalizer(snapshot).build()
            issues.extend(graph_issues)
            self.repository.record_issues(run_id, bundle.profile_id, issues)

            self.repository.set_run_state(run_id, "reconciling")
            reconciliations = self.reconciler.reconcile(bundle=bundle, snapshot=snapshot, entities=entities)
            self.repository.record_reconciliations(run_id, reconciliations)
            blocking = [issue for issue in issues if issue.severity == "blocking"]
            failed_gates = [result for result in reconciliations if not result.passed]
            if blocking or failed_gates:
                code = "NORMALIZATION_BLOCKED" if blocking else "RECONCILIATION_FAILED"
                self.repository.finish_failed(
                    run_id,
                    state="quarantined",
                    code=code,
                    message=(
                        f"{len(blocking)} blocking validation issue(s); "
                        f"{len(failed_gates)} reconciliation gate(s) failed."
                    ),
                )
                return self.repository.result_for_run(run_id)
            full_tables = frozenset(item.table for item in bundle.tables if item.mode == "full")
            self.repository.publish(
                run_id=run_id,
                bundle=bundle,
                staged=staged,
                full_tables=full_tables,
                entities=entities,
                request_id=request_id,
                request_attempt=request_attempt,
            )
            return self.repository.result_for_run(run_id)
        except ArmsoftMirrorError as exc:
            self.repository.finish_failed(
                run_id,
                state="failed",
                code=type(exc).__name__.upper(),
                message=str(exc),
            )
            return self.repository.result_for_run(run_id)
        except Exception as exc:
            self.repository.finish_failed(
                run_id,
                state="failed",
                code="UNEXPECTED_ENGINE_FAILURE",
                message=type(exc).__name__,
            )
            return self.repository.result_for_run(run_id)

    @staticmethod
    def _validate_bundle_metadata(bundle: ExtractionBundle) -> None:
        metadata = bundle.metadata
        inventory_count_basis = metadata.get("inventory_count_basis")
        privileged_restore_lab = metadata.get("privileged_restore_lab") is True
        if (
            metadata.get("inventory_complete") is not True
            or inventory_count_basis not in {"exact-imported-metadata-only-nonimported", "synthetic-exact"}
            or (inventory_count_basis == "synthetic-exact" and metadata.get("synthetic_only") is not True)
            or metadata.get("source_access_read_only") is not True
            or metadata.get("snapshot_consistent") is not True
            or metadata.get("network_exposed", False) is not False
            or metadata.get("schema_verified") is not True
            or (metadata.get("least_privilege_select_scope") is not True and not privileged_restore_lab)
            or (privileged_restore_lab and metadata.get("database_read_only") is not True)
            or not isinstance(metadata.get("source_schema_sha256"), str)
            or len(metadata["source_schema_sha256"]) != 64
            or any(character not in "0123456789abcdef" for character in metadata["source_schema_sha256"])
        ):
            raise ContractError(
                "Armsoft extraction must prove complete inventory, exact schema, read-only access, snapshot consistency, and no public exposure"
            )

    def _validate_published_source_binding(self, bundle: ExtractionBundle) -> None:
        binding = self.repository.published_source_binding(bundle.profile_id)
        if binding is None:
            return
        observed = {
            "source_product": bundle.source_product,
            "source_version": bundle.source_version,
            "source_database_identity_sha256": bundle.source_database_identity_sha256,
        }
        if observed != binding:
            raise ContractError(
                "Armsoft profile is already bound to a different published source tuple"
            )

    def _validate_retry(self, bundle: ExtractionBundle) -> None:
        if bundle.retry_of is None:
            return
        if self.repository.status(bundle.profile_id).get("latest_run") is None:
            raise ContractError("Armsoft retry references a profile with no prior run")
        prior = self.repository.run(bundle.retry_of, profile_id=bundle.profile_id)
        if prior is None or prior["state"] not in {"failed", "quarantined"}:
            raise ContractError("Armsoft retry must reference a failed or quarantined run")
        if (
            prior["source_version"] != bundle.source_version
            or prior["source_database_identity_sha256"] != bundle.source_database_identity_sha256
        ):
            raise ContractError("Armsoft retry source identity differs from the prior run")

    def _inventory(self, run_id: str, bundle: ExtractionBundle) -> list[Issue]:
        extracts = {item.table: item for item in bundle.tables}
        inventory = {item.table: item for item in bundle.inventory}
        issues: list[Issue] = []
        observation_rows = []
        for table, item in sorted(inventory.items()):
            policy = self.contract.table(table)
            present = table in extracts
            observation_rows.append((table, item.row_count, policy.disposition, policy.reason, present))
            if item.row_count > 0 and policy.disposition == "requires-review":
                issues.append(
                    Issue(
                        table=table,
                        source_identity="table-inventory",
                        rule_code="POPULATED_TABLE_REQUIRES_REVIEW",
                        severity="blocking",
                        field=None,
                        message="Populated source table has no approved disposition.",
                        expected="Owner-reviewed imported, staged, analytics-only, excluded, or rejected disposition.",
                        evidence={"row_count": item.row_count},
                    )
                )
            if policy.imports_rows and not present:
                issues.append(
                    Issue(
                        table=table,
                        source_identity="table-inventory",
                        rule_code="REQUIRED_TABLE_EXTRACT_MISSING",
                        severity="blocking",
                        field=None,
                        message="Imported source table has no extraction payload in this synchronization.",
                        expected="Every synchronization must carry a complete full or certified incremental extract for every imported table.",
                        evidence={"source_row_count": item.row_count},
                    )
                )
            if not policy.imports_rows and present:
                issues.append(
                    Issue(
                        table=table,
                        source_identity="table-inventory",
                        rule_code="UNAPPROVED_TABLE_PAYLOAD",
                        severity="blocking",
                        field=None,
                        message="Count-only or excluded source table supplied unapproved row payloads.",
                        expected="Only checksummed imported-table columns may enter the raw mirror.",
                        evidence={"disposition": policy.disposition},
                    )
                )
        for table in sorted(self.contract.tables):
            policy = self.contract.tables[table]
            if policy.imports_rows and table not in inventory:
                issues.append(
                    Issue(
                        table=table,
                        source_identity="table-inventory",
                        rule_code="SOURCE_TABLE_INVENTORY_INCOMPLETE",
                        severity="blocking",
                        field=None,
                        message="Required imported table is absent from the complete source-table inventory.",
                        expected="Inventory must explicitly include zero-row tables.",
                    )
                )
        for table in sorted(extracts.keys() - inventory.keys()):
            issues.append(
                Issue(
                    table=table,
                    source_identity="table-inventory",
                    rule_code="EXTRACT_NOT_IN_INVENTORY",
                    severity="blocking",
                    field=None,
                    message="Table extract is absent from the complete source inventory.",
                )
            )
        self.repository.record_inventory(run_id, observation_rows)
        return issues

    def _stage(
        self,
        run_id: str,
        bundle: ExtractionBundle,
    ) -> tuple[dict[str, list[int]], dict[str, dict[str, RawVersion]], int, list[Issue]]:
        staged: dict[str, list[int]] = defaultdict(list)
        staged_versions: dict[str, dict[str, RawVersion]] = defaultdict(dict)
        issues: list[Issue] = []
        raw_added = 0
        inventory = {item.table: item.row_count for item in bundle.inventory}
        for extract in sorted(bundle.tables, key=lambda item: item.table):
            table_contract = self.contract.table(extract.table)
            issues.extend(self._validate_extract(bundle, extract, table_contract, inventory[extract.table]))
            if any(issue.severity == "blocking" and issue.table == extract.table for issue in issues):
                continue
            identities: set[str] = set()
            payload_bytes = 0
            for row in extract.rows:
                payload = dict(row.values)
                identity = {field: payload[field] for field in table_contract.identity}
                identity_json = canonical_json(identity)
                identity_sha256 = sha256_text(identity_json)
                if identity_sha256 in identities:
                    issues.append(
                        Issue(
                            table=extract.table,
                            source_identity=identity_json,
                            rule_code="EXTRACT_IDENTITY_DUPLICATED",
                            severity="blocking",
                            field=None,
                            message="Extraction contains the same exact source identity more than once.",
                        )
                    )
                    continue
                identities.add(identity_sha256)
                payload_bytes += len(canonical_json(payload).encode("utf-8"))
                if payload_bytes > self.contract.maximum_payload_bytes:
                    issues.append(
                        Issue(
                            table=extract.table,
                            source_identity="table-extract",
                            rule_code="TABLE_PAYLOAD_LIMIT_EXCEEDED",
                            severity="blocking",
                            field=None,
                            message="Extracted table payload exceeds the bounded mirror contract.",
                            evidence={"maximum_bytes": self.contract.maximum_payload_bytes},
                        )
                    )
                    break
                raw_id, added = self.repository.stage_raw_version(
                    run_id=run_id,
                    profile_id=bundle.profile_id,
                    table=extract.table,
                    identity=identity,
                    payload=payload,
                    deleted=row.deleted,
                    change_token=row.change_token,
                    changed_at=row.changed_at,
                    observed_at=bundle.extracted_at,
                )
                raw_added += int(added)
                staged[extract.table].append(raw_id)
                staged_versions[extract.table][identity_sha256] = self.repository.raw_version(raw_id)
        return dict(staged), dict(staged_versions), raw_added, issues

    def _validate_extract(
        self,
        bundle: ExtractionBundle,
        extract,
        table_contract: TableContract,
        source_row_count: int,
    ) -> list[Issue]:
        issues: list[Issue] = []

        def issue(rule: str, message: str, *, evidence: Mapping[str, Any] | None = None) -> None:
            issues.append(
                Issue(
                    table=extract.table,
                    source_identity="table-extract",
                    rule_code=rule,
                    severity="blocking",
                    field=None,
                    message=message,
                    evidence=evidence or {},
                )
            )

        if not table_contract.imports_rows:
            issue("TABLE_NOT_IMPORTABLE", "Source table is not approved for row import.")
            return issues
        if extract.schema_columns != table_contract.fields:
            issue(
                "SOURCE_SCHEMA_DRIFT",
                "Extraction columns differ from the exact minimized table contract.",
                evidence={
                    "expected_sha256": sha256_text(canonical_json(table_contract.fields)),
                    "observed_sha256": sha256_text(canonical_json(extract.schema_columns)),
                },
            )
        allowed_modes = {
            "rowversion": {"full", "delta"},
            "parent-document": {"full", "parent-delta"},
            "full-snapshot": {"full"},
        }[table_contract.change_strategy]
        if extract.mode not in allowed_modes:
            issue(
                "INCREMENTAL_MODE_INVALID",
                "Extraction mode does not match the table change strategy.",
                evidence={"mode": extract.mode, "change_strategy": table_contract.change_strategy},
            )
        if len(extract.rows) > self.contract.maximum_rows_per_table:
            issue(
                "TABLE_ROW_LIMIT_EXCEEDED",
                "Extracted table exceeds the bounded row contract.",
                evidence={"maximum_rows": self.contract.maximum_rows_per_table},
            )
        if extract.mode == "full" and sum(not row.deleted for row in extract.rows) != source_row_count:
            issue(
                "FULL_EXTRACT_ROW_COUNT_MISMATCH",
                "Full table extract row count differs from the source inventory.",
                evidence={
                    "inventory_row_count": source_row_count,
                    "extract_row_count": sum(not row.deleted for row in extract.rows),
                },
            )
        previous = self.repository.cursor(bundle.profile_id, extract.table)
        if table_contract.change_strategy in {"rowversion", "parent-document"}:
            if extract.cursor_after is None:
                issue(
                    "CURSOR_AFTER_MISSING",
                    "Incremental source table has no durable source cursor.",
                )
            elif previous is not None and previous.cursor_token is not None:
                if int(extract.cursor_after, 16) < int(previous.cursor_token, 16):
                    issue(
                        "SOURCE_CURSOR_REGRESSION",
                        "Source cursor moved backwards from the last published snapshot.",
                        evidence={
                            "previous_cursor_sha256": sha256_text(previous.cursor_token),
                            "observed_cursor_sha256": sha256_text(extract.cursor_after),
                        },
                    )
        if previous is None and extract.mode != "full":
            issue("INITIAL_SYNC_NOT_FULL", "First synchronization for every imported table must be full.")
        if previous is not None and extract.mode != "full":
            if extract.window_start is None or previous.changed_at is None:
                issue("OVERLAP_WINDOW_MISSING", "Incremental extraction lacks a comparable overlap window.")
            else:
                prior = self._timestamp(previous.changed_at)
                start = self._timestamp(extract.window_start)
                latest_start = prior - dt.timedelta(seconds=self.contract.overlap_seconds)
                if start > latest_start:
                    issue(
                        "OVERLAP_WINDOW_TOO_SHORT",
                        "Incremental extraction does not re-read the required overlap window.",
                        evidence={
                            "required_latest_start": latest_start.isoformat().replace("+00:00", "Z"),
                            "actual_start": extract.window_start,
                        },
                    )
        if extract.mode == "parent-delta":
            parent_field = PARENT_FIELDS.get(extract.table)
            parents = set(extract.parent_document_ids)
            if parent_field is None:
                issue("PARENT_DELTA_UNSUPPORTED", "Table has no exact parent-document field contract.")
            else:
                for row in extract.rows:
                    if not row.deleted and str(row.values.get(parent_field, "")).upper() not in parents:
                        issue(
                            "PARENT_DELTA_SCOPE_MISMATCH",
                            "Child row is outside the exact changed-parent allowlist.",
                            evidence={"parent_field": parent_field},
                        )
                        break
        for row_number, row in enumerate(extract.rows, start=1):
            fields = set(row.values)
            expected = set(table_contract.fields)
            required = set(table_contract.identity) if row.deleted else expected
            if not required <= fields or fields - expected:
                issue(
                    "SOURCE_ROW_SHAPE_INVALID",
                    "Source row fields differ from the minimized schema.",
                    evidence={
                        "row_number": row_number,
                        "missing_field_count": len(required - fields),
                        "extra_field_count": len(fields - expected),
                    },
                )
            if any(row.values.get(field) is None for field in table_contract.identity):
                issue(
                    "SOURCE_IDENTITY_NULL",
                    "Source row contains a null exact-identity component.",
                    evidence={"row_number": row_number},
                )
            if table_contract.change_strategy == "rowversion" and not row.deleted:
                source_token = row.values.get("fTS")
                if row.change_token is None or source_token != row.change_token:
                    issue(
                        "ROWVERSION_CONTROL_MISMATCH",
                        "Row change token does not equal the extracted fTS rowversion.",
                        evidence={"row_number": row_number},
                    )
                if (
                    row.change_token is not None
                    and extract.cursor_after is not None
                    and int(row.change_token, 16) > int(extract.cursor_after, 16)
                ):
                    issue(
                        "ROWVERSION_AFTER_CURSOR",
                        "Extracted rowversion is newer than the persisted source cursor.",
                        evidence={"row_number": row_number},
                    )
        return issues

    def _overlay(
        self,
        bundle: ExtractionBundle,
        staged: Mapping[str, Mapping[str, RawVersion]],
    ) -> dict[str, dict[str, RawVersion]]:
        snapshot = self.repository.current_rows(bundle.profile_id)
        for extract in bundle.tables:
            if extract.mode == "full":
                snapshot[extract.table] = {}
            target = snapshot.setdefault(extract.table, {})
            for identity, version in staged.get(extract.table, {}).items():
                if version.deleted:
                    target.pop(identity, None)
                else:
                    target[identity] = version
        return snapshot

    @staticmethod
    def _timestamp(value: str) -> dt.datetime:
        normalized = timestamp_text(value, field="cursor timestamp")
        assert normalized is not None
        return dt.datetime.fromisoformat(normalized.replace("Z", "+00:00"))
