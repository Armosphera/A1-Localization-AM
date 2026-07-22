"""Persistent, non-publishing application-plane staging for Armsoft online evidence."""

from __future__ import annotations

import datetime as dt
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
from typing import Any

from .canonical import canonical_json, date_text, digest, timestamp_text
from .errors import ContractError
from .online_api import AccountantApiProfile
from .online_inbox import ImmutableApiInbox
from .online_staging import VerifiedApiInboxStager, VerifiedApiStagingBundle

ONLINE_APPLICATION_SCHEMA_VERSION = 1
SAFE_CYCLE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
SAFE_ACTOR_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
CYCLE_STATES = frozenset({"quarantined", "validated_nonpublishing"})
INVENTORY_DISPOSITIONS = frozenset({"analytics-only", "excluded", "rejected", "requires-review", "staged"})


def _now_text(value: dt.datetime | str | None = None) -> str:
    if value is None:
        value = dt.datetime.now(dt.timezone.utc)
    return timestamp_text(value, field="online_application_time") or ""


def _safe_text(value: str, *, field: str, pattern: re.Pattern[str]) -> str:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ContractError(f"Armsoft online application {field} is invalid")
    return value


@dataclass(frozen=True)
class OnlineApplicationCycleReceipt:
    cycle_id: str
    profile_id: str
    through_date: str
    state: str
    source_set_sha256: str
    cycle_content_sha256: str
    dataset_count: int
    present_dataset_count: int
    target_table_count: int
    record_count: int
    issue_count: int
    reference_controls_passed: bool
    financial_reconciliation_eligible: bool
    publication_eligible: bool
    production_cursor_advanced: bool
    created: bool

    def __post_init__(self) -> None:
        if (
            not SAFE_CYCLE_ID_RE.fullmatch(self.cycle_id)
            or not SAFE_CYCLE_ID_RE.fullmatch(self.profile_id)
            or self.state not in CYCLE_STATES
            or any(
                not re.fullmatch(r"[0-9a-f]{64}", value)
                for value in (self.source_set_sha256, self.cycle_content_sha256)
            )
            or any(
                isinstance(value, bool) or not isinstance(value, int) or value < 0
                for value in (
                    self.dataset_count,
                    self.present_dataset_count,
                    self.target_table_count,
                    self.record_count,
                    self.issue_count,
                )
            )
            or self.present_dataset_count > self.dataset_count
            or self.financial_reconciliation_eligible is not False
            or self.publication_eligible is not False
            or self.production_cursor_advanced is not False
        ):
            raise ContractError("Armsoft online application cycle receipt is invalid")

    def as_dict(self) -> dict[str, Any]:
        return {
            "cycle_id": self.cycle_id,
            "profile_id": self.profile_id,
            "through_date": self.through_date,
            "state": self.state,
            "source_set_sha256": self.source_set_sha256,
            "cycle_content_sha256": self.cycle_content_sha256,
            "dataset_count": self.dataset_count,
            "present_dataset_count": self.present_dataset_count,
            "target_table_count": self.target_table_count,
            "record_count": self.record_count,
            "issue_count": self.issue_count,
            "reference_controls_passed": self.reference_controls_passed,
            "financial_reconciliation_eligible": self.financial_reconciliation_eligible,
            "publication_eligible": self.publication_eligible,
            "production_cursor_advanced": self.production_cursor_advanced,
            "created": self.created,
        }


class OnlineApplicationRepository:
    """Owner-only append-only store for normalized online staging cycles."""

    def __init__(self, path: Path, *, create: bool = True) -> None:
        expanded = Path(path).expanduser()
        if not expanded.is_absolute():
            raise ContractError("Armsoft online application database path must be absolute")
        if expanded.is_symlink() or expanded.parent.is_symlink():
            raise ContractError("Armsoft online application database path may not use symbolic links")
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
            if (
                not stat.S_ISDIR(metadata.st_mode)
                or stat.S_ISLNK(metadata.st_mode)
                or metadata.st_uid != os.getuid()
                or stat.S_IMODE(metadata.st_mode) & 0o077
            ):
                raise ContractError("Armsoft online application database parent must be owner-only")
        elif create:
            parent.mkdir(mode=0o700, parents=True)
            parent.chmod(0o700)
        else:
            raise ContractError("Armsoft online application database parent does not exist")
        if not self.path.exists() and create:
            flags = os.O_CREAT | os.O_EXCL | os.O_RDWR | getattr(os, "O_CLOEXEC", 0)
            flags |= getattr(os, "O_NOFOLLOW", 0)
            try:
                descriptor = os.open(self.path, flags, 0o600)
            except FileExistsError:
                pass
            else:
                os.close(descriptor)
        if not self.path.exists():
            raise ContractError("Armsoft online application database does not exist")
        metadata = os.lstat(self.path)
        if (
            not stat.S_ISREG(metadata.st_mode)
            or stat.S_ISLNK(metadata.st_mode)
            or metadata.st_uid != os.getuid()
            or stat.S_IMODE(metadata.st_mode) != 0o600
        ):
            raise ContractError("Armsoft online application database must be owner-only mode 0600")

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
                CREATE TABLE IF NOT EXISTS online_staging_cycles (
                    cycle_id TEXT PRIMARY KEY,
                    profile_id TEXT NOT NULL,
                    profile_sha256 TEXT NOT NULL,
                    source_company_code TEXT NOT NULL,
                    through_date TEXT NOT NULL,
                    mapping_contract_sha256 TEXT NOT NULL,
                    online_contract_sha256 TEXT NOT NULL,
                    sql_mirror_contract_sha256 TEXT NOT NULL,
                    source_set_sha256 TEXT NOT NULL,
                    assessment_sha256 TEXT NOT NULL,
                    state TEXT NOT NULL CHECK(state IN ('quarantined', 'validated_nonpublishing')),
                    reference_controls_passed INTEGER NOT NULL CHECK(reference_controls_passed IN (0, 1)),
                    financial_reconciliation_eligible INTEGER NOT NULL CHECK(financial_reconciliation_eligible = 0),
                    publication_eligible INTEGER NOT NULL CHECK(publication_eligible = 0),
                    production_cursor_advanced INTEGER NOT NULL CHECK(production_cursor_advanced = 0),
                    dataset_count INTEGER NOT NULL CHECK(dataset_count > 0),
                    present_dataset_count INTEGER NOT NULL CHECK(present_dataset_count >= 0),
                    target_table_count INTEGER NOT NULL CHECK(target_table_count > 0),
                    record_count INTEGER NOT NULL CHECK(record_count >= 0),
                    issue_count INTEGER NOT NULL CHECK(issue_count >= 0),
                    dataset_inventory_sha256 TEXT NOT NULL,
                    records_sha256 TEXT NOT NULL,
                    issues_sha256 TEXT NOT NULL,
                    target_coverage_sha256 TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    cycle_payload_json TEXT NOT NULL,
                    cycle_content_sha256 TEXT NOT NULL,
                    UNIQUE(profile_id, through_date, source_set_sha256)
                );
                CREATE TABLE IF NOT EXISTS online_cycle_datasets (
                    cycle_id TEXT NOT NULL REFERENCES online_staging_cycles(cycle_id),
                    dataset TEXT NOT NULL,
                    enabled INTEGER NOT NULL CHECK(enabled IN (0, 1)),
                    present INTEGER NOT NULL CHECK(present IN (0, 1)),
                    inventory_disposition TEXT NOT NULL CHECK(
                        inventory_disposition IN (
                            'analytics-only', 'excluded', 'rejected', 'requires-review', 'staged'
                        )
                    ),
                    row_count INTEGER NOT NULL CHECK(row_count >= 0),
                    issue_count INTEGER NOT NULL CHECK(issue_count >= 0),
                    payload_json TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL,
                    PRIMARY KEY(cycle_id, dataset)
                );
                CREATE TABLE IF NOT EXISTS online_staged_records (
                    cycle_id TEXT NOT NULL REFERENCES online_staging_cycles(cycle_id),
                    dataset TEXT NOT NULL,
                    source_position TEXT NOT NULL,
                    source_identity TEXT NOT NULL,
                    content_sha256 TEXT NOT NULL,
                    quarantined INTEGER NOT NULL CHECK(quarantined IN (0, 1)),
                    payload_json TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL,
                    PRIMARY KEY(cycle_id, dataset, source_position)
                );
                CREATE INDEX IF NOT EXISTS online_staged_records_source_identity
                    ON online_staged_records(cycle_id, dataset, source_identity);
                CREATE TABLE IF NOT EXISTS online_staging_issues (
                    cycle_id TEXT NOT NULL REFERENCES online_staging_cycles(cycle_id),
                    dataset TEXT NOT NULL,
                    source_position TEXT NOT NULL,
                    fingerprint TEXT NOT NULL,
                    rule_code TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL,
                    PRIMARY KEY(cycle_id, dataset, source_position, fingerprint)
                );
                CREATE INDEX IF NOT EXISTS online_staging_issues_fingerprint
                    ON online_staging_issues(cycle_id, fingerprint);
                CREATE TABLE IF NOT EXISTS online_target_coverage (
                    cycle_id TEXT NOT NULL REFERENCES online_staging_cycles(cycle_id),
                    target_table TEXT NOT NULL,
                    disposition TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL,
                    PRIMARY KEY(cycle_id, target_table)
                );
                CREATE TABLE IF NOT EXISTS online_application_audit_events (
                    event_id TEXT PRIMARY KEY,
                    occurred_at TEXT NOT NULL,
                    profile_id TEXT NOT NULL,
                    cycle_id TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    request_sha256 TEXT NOT NULL,
                    result_sha256 TEXT NOT NULL
                );
                """
            )
            for table in (
                "online_staging_cycles",
                "online_cycle_datasets",
                "online_staged_records",
                "online_staging_issues",
                "online_target_coverage",
                "online_application_audit_events",
            ):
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
                (ONLINE_APPLICATION_SCHEMA_VERSION, _now_text()),
            )
        os.chmod(self.path, 0o600)
        self._verify_schema()

    def _verify_schema(self) -> None:
        required = {
            "online_application_audit_events",
            "online_cycle_datasets",
            "online_staged_records",
            "online_staging_cycles",
            "online_staging_issues",
            "online_target_coverage",
            "schema_metadata",
        }
        with self._lock, self._connect() as connection:
            row = connection.execute("SELECT schema_version FROM schema_metadata").fetchone()
            tables = {
                str(item["name"]) for item in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
        if row is None or row["schema_version"] != ONLINE_APPLICATION_SCHEMA_VERSION or not required <= tables:
            raise ContractError("Armsoft online application database schema is not supported")

    @staticmethod
    def _child_payload_hashes(
        connection: sqlite3.Connection,
        table: str,
        cycle_id: str,
        order_by: str,
    ) -> tuple[str, ...]:
        rows = connection.execute(
            f"SELECT payload_json, payload_sha256 FROM {table} WHERE cycle_id=? ORDER BY {order_by}",  # noqa: S608
            (cycle_id,),
        ).fetchall()
        hashes: list[str] = []
        for row in rows:
            try:
                payload = json.loads(row["payload_json"])
            except (TypeError, json.JSONDecodeError) as exc:
                raise ContractError("Armsoft online application stored payload is invalid") from exc
            if digest(payload) != row["payload_sha256"]:
                raise ContractError("Armsoft online application stored payload integrity failed")
            hashes.append(str(row["payload_sha256"]))
        return tuple(hashes)

    @staticmethod
    def _cycle_payload(row: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "assessment_sha256": row["assessment_sha256"],
            "created_at": row["created_at"],
            "cycle_id": row["cycle_id"],
            "dataset_count": int(row["dataset_count"]),
            "dataset_inventory_sha256": row["dataset_inventory_sha256"],
            "financial_reconciliation_eligible": bool(row["financial_reconciliation_eligible"]),
            "issue_count": int(row["issue_count"]),
            "issues_sha256": row["issues_sha256"],
            "mapping_contract_sha256": row["mapping_contract_sha256"],
            "online_contract_sha256": row["online_contract_sha256"],
            "present_dataset_count": int(row["present_dataset_count"]),
            "target_table_count": int(row["target_table_count"]),
            "production_cursor_advanced": bool(row["production_cursor_advanced"]),
            "profile_id": row["profile_id"],
            "profile_sha256": row["profile_sha256"],
            "publication_eligible": bool(row["publication_eligible"]),
            "record_count": int(row["record_count"]),
            "records_sha256": row["records_sha256"],
            "reference_controls_passed": bool(row["reference_controls_passed"]),
            "source_company_code": row["source_company_code"],
            "source_set_sha256": row["source_set_sha256"],
            "sql_mirror_contract_sha256": row["sql_mirror_contract_sha256"],
            "state": row["state"],
            "target_coverage_sha256": row["target_coverage_sha256"],
            "through_date": row["through_date"],
        }

    def _verified_cycle_row(
        self,
        connection: sqlite3.Connection,
        *,
        cycle_id: str,
        profile_id: str | None = None,
    ) -> sqlite3.Row | None:
        parameters: list[Any] = [cycle_id]
        where = "cycle_id=?"
        if profile_id is not None:
            where += " AND profile_id=?"
            parameters.append(profile_id)
        row = connection.execute(
            f"SELECT * FROM online_staging_cycles WHERE {where}",  # noqa: S608
            tuple(parameters),
        ).fetchone()
        if row is None:
            return None
        collections = {
            "dataset_inventory_sha256": digest(
                self._child_payload_hashes(connection, "online_cycle_datasets", cycle_id, "dataset")
            ),
            "records_sha256": digest(
                self._child_payload_hashes(connection, "online_staged_records", cycle_id, "dataset, source_position")
            ),
            "issues_sha256": digest(
                self._child_payload_hashes(
                    connection,
                    "online_staging_issues",
                    cycle_id,
                    "dataset, source_position, fingerprint",
                )
            ),
            "target_coverage_sha256": digest(
                self._child_payload_hashes(connection, "online_target_coverage", cycle_id, "target_table")
            ),
        }
        if any(row[key] != value for key, value in collections.items()):
            raise ContractError("Armsoft online application collection integrity failed")
        payload = self._cycle_payload(row)
        try:
            stored_payload = json.loads(row["cycle_payload_json"])
        except (TypeError, json.JSONDecodeError) as exc:
            raise ContractError("Armsoft online application cycle payload is invalid") from exc
        if payload != stored_payload or digest(payload) != row["cycle_content_sha256"]:
            raise ContractError("Armsoft online application cycle integrity failed")
        counts = connection.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM online_cycle_datasets WHERE cycle_id=?) AS datasets,
                (SELECT COUNT(*) FROM online_staged_records WHERE cycle_id=?) AS records,
                (SELECT COUNT(*) FROM online_staging_issues WHERE cycle_id=?) AS issues,
                (SELECT COUNT(*) FROM online_target_coverage WHERE cycle_id=?) AS targets,
                (SELECT COALESCE(SUM(present), 0) FROM online_cycle_datasets WHERE cycle_id=?) AS present,
                (SELECT COALESCE(SUM(row_count), 0) FROM online_cycle_datasets WHERE cycle_id=?) AS dataset_rows,
                (SELECT COALESCE(SUM(issue_count), 0) FROM online_cycle_datasets WHERE cycle_id=?) AS dataset_issues
            """,
            (cycle_id, cycle_id, cycle_id, cycle_id, cycle_id, cycle_id, cycle_id),
        ).fetchone()
        if (
            int(counts["datasets"]) != int(row["dataset_count"])
            or int(counts["records"]) != int(row["record_count"])
            or int(counts["issues"]) != int(row["issue_count"])
            or int(counts["targets"]) != int(row["target_table_count"])
            or int(counts["present"]) != int(row["present_dataset_count"])
            or int(counts["dataset_rows"]) != int(row["record_count"])
            or int(counts["dataset_issues"]) != int(row["issue_count"])
            or bool(row["financial_reconciliation_eligible"])
            or bool(row["publication_eligible"])
            or bool(row["production_cursor_advanced"])
        ):
            raise ContractError("Armsoft online application cycle controls failed")
        return row

    @staticmethod
    def _receipt(row: Mapping[str, Any], *, created: bool) -> OnlineApplicationCycleReceipt:
        return OnlineApplicationCycleReceipt(
            cycle_id=str(row["cycle_id"]),
            profile_id=str(row["profile_id"]),
            through_date=str(row["through_date"]),
            state=str(row["state"]),
            source_set_sha256=str(row["source_set_sha256"]),
            cycle_content_sha256=str(row["cycle_content_sha256"]),
            dataset_count=int(row["dataset_count"]),
            present_dataset_count=int(row["present_dataset_count"]),
            target_table_count=int(row["target_table_count"]),
            record_count=int(row["record_count"]),
            issue_count=int(row["issue_count"]),
            reference_controls_passed=bool(row["reference_controls_passed"]),
            financial_reconciliation_eligible=bool(row["financial_reconciliation_eligible"]),
            publication_eligible=bool(row["publication_eligible"]),
            production_cursor_advanced=bool(row["production_cursor_advanced"]),
            created=created,
        )

    @staticmethod
    def _insert_payload(
        connection: sqlite3.Connection,
        *,
        table: str,
        columns: Sequence[str],
        values: Sequence[Any],
        payload: Mapping[str, Any],
    ) -> str:
        payload_json = canonical_json(payload)
        payload_sha256 = digest(dict(payload))
        all_columns = (*columns, "payload_json", "payload_sha256")
        placeholders = ", ".join("?" for _ in all_columns)
        connection.execute(
            f"INSERT INTO {table}({', '.join(all_columns)}) VALUES ({placeholders})",  # noqa: S608
            (*values, payload_json, payload_sha256),
        )
        return payload_sha256

    @staticmethod
    def _audit(
        connection: sqlite3.Connection,
        *,
        occurred_at: str,
        profile_id: str,
        cycle_id: str,
        actor: str,
        outcome: str,
        request_sha256: str,
        result_sha256: str,
    ) -> None:
        connection.execute(
            """
            INSERT INTO online_application_audit_events(
                event_id, occurred_at, profile_id, cycle_id, actor,
                action, outcome, request_sha256, result_sha256
            ) VALUES (?, ?, ?, ?, ?, 'stage_cycle', ?, ?, ?)
            """,
            (
                f"event-{uuid.uuid4().hex}",
                occurred_at,
                profile_id,
                cycle_id,
                actor,
                outcome,
                request_sha256,
                result_sha256,
            ),
        )

    def stage_cycle(
        self,
        *,
        stager: VerifiedApiInboxStager,
        profile: AccountantApiProfile,
        bundles: Sequence[VerifiedApiStagingBundle],
        through_date: str,
        cycle_id: str | None = None,
        actor: str = "online-application-stager",
        created_at: dt.datetime | str | None = None,
    ) -> OnlineApplicationCycleReceipt:
        """Persist a complete normalized cycle without advancing a production cursor."""

        profile.validate(stager.online_contract)
        normalized_date = date_text(through_date, field="through_date") or ""
        normalized_actor = _safe_text(actor, field="actor", pattern=SAFE_ACTOR_RE)
        normalized_created_at = _now_text(created_at)
        staged_bundles = tuple(bundles)
        assessment = stager.assess_dataset_set(staged_bundles, profile=profile)
        if len({bundle.inbox_bundle_id for bundle in staged_bundles}) != len(staged_bundles):
            raise ContractError("Armsoft online application reused one inbox bundle across datasets")
        by_dataset = {bundle.source_bundle.dataset: bundle for bundle in staged_bundles}
        source_set_payload = [
            {
                "api_bundle_content_sha256": bundle.source_bundle.content_sha256,
                "dataset": dataset,
                "inbox_bundle_id": bundle.inbox_bundle_id,
                "inbox_manifest_sha256": bundle.inbox_manifest_sha256,
                "staging_bundle_content_sha256": bundle.content_sha256,
            }
            for dataset, bundle in sorted(by_dataset.items())
        ]
        source_set_sha256 = digest(source_set_payload)
        derived_cycle_id = f"online-stage-{digest({'profile_id': profile.profile_id, 'through_date': normalized_date, 'source_set_sha256': source_set_sha256})[:48]}"
        normalized_cycle_id = _safe_text(
            cycle_id or derived_cycle_id,
            field="cycle_id",
            pattern=SAFE_CYCLE_ID_RE,
        )
        issues = tuple(assessment.blocking_issues)
        state = "validated_nonpublishing" if not assessment.missing_datasets and not issues else "quarantined"

        issue_count_by_dataset: dict[str, int] = {}
        for issue in issues:
            issue_count_by_dataset[issue.dataset] = issue_count_by_dataset.get(issue.dataset, 0) + 1

        dataset_payloads: list[dict[str, Any]] = []
        for dataset, mapping in sorted(stager.mapping_contract.datasets.items()):
            enabled = dataset in profile.enabled_datasets
            bundle = by_dataset.get(dataset)
            present = bundle is not None
            if not enabled:
                inventory_disposition = "excluded"
                reason = "Dataset is not enabled by the exact customer profile."
            elif not present:
                inventory_disposition = "rejected"
                reason = "Enabled dataset has no verified immutable inbox bundle in this cycle."
            else:
                inventory_disposition = mapping.disposition
                reason = mapping.reason
            dataset_payloads.append(
                {
                    "api_bundle_content_sha256": (bundle.source_bundle.content_sha256 if bundle is not None else None),
                    "candidate_tables": list(mapping.candidate_tables),
                    "dataset": dataset,
                    "enabled": enabled,
                    "extraction_id": bundle.source_bundle.extraction_id if bundle is not None else None,
                    "fetched_at": bundle.source_bundle.fetched_at if bundle is not None else None,
                    "identity_fields": list(mapping.identity_fields),
                    "inbox_bundle_id": bundle.inbox_bundle_id if bundle is not None else None,
                    "inbox_manifest_sha256": (bundle.inbox_manifest_sha256 if bundle is not None else None),
                    "inventory_disposition": inventory_disposition,
                    "issue_count": issue_count_by_dataset.get(dataset, 0),
                    "mapping_disposition": mapping.disposition,
                    "missing_exact_linkage_keys": list(mapping.missing_exact_linkage_keys),
                    "present": present,
                    "proposed_cursor": bundle.source_bundle.proposed_cursor if bundle is not None else None,
                    "reason": reason,
                    "row_count": len(bundle.records) if bundle is not None else 0,
                    "staged_entity_type": mapping.staged_entity_type,
                    "staging_bundle_content_sha256": bundle.content_sha256 if bundle is not None else None,
                }
            )

        record_payloads = [
            {
                "business_identity_sha256": record.business_identity_sha256,
                "candidate_table": record.candidate_table,
                "candidate_tables": list(record.candidate_tables),
                "candidate_values": dict(record.candidate_values),
                "content_sha256": record.content_sha256,
                "dataset": record.dataset,
                "disposition": record.disposition,
                "quarantined": record.quarantined,
                "source_identity": record.source_identity,
                "source_position": record.source_position,
                "staged_entity_type": record.staged_entity_type,
                "values": dict(record.values),
            }
            for bundle in sorted(staged_bundles, key=lambda item: item.source_bundle.dataset)
            for record in sorted(bundle.records, key=lambda item: item.source_position)
        ]
        issue_payloads = [
            {
                "dataset": issue.dataset,
                "expected": issue.expected,
                "field": issue.field,
                "fingerprint": issue.fingerprint,
                "mapping_contract_sha256": issue.mapping_contract_sha256,
                "message": issue.message,
                "rule_code": issue.rule_code,
                "source_identity": issue.source_identity,
                "source_position": issue.source_position,
            }
            for issue in sorted(
                issues,
                key=lambda item: (
                    item.dataset,
                    item.source_position,
                    item.fingerprint,
                ),
            )
        ]
        target_payloads = [
            {
                "datasets": list(coverage.datasets),
                "disposition": coverage.disposition,
                "reason": coverage.reason,
                "target_table": table,
            }
            for table, coverage in sorted(stager.mapping_contract.target_tables.items())
        ]
        dataset_hashes = tuple(digest(payload) for payload in dataset_payloads)
        record_hashes = tuple(digest(payload) for payload in record_payloads)
        issue_hashes = tuple(digest(payload) for payload in issue_payloads)
        target_hashes = tuple(digest(payload) for payload in target_payloads)
        cycle_values: dict[str, Any] = {
            "assessment_sha256": assessment.content_sha256,
            "created_at": normalized_created_at,
            "cycle_id": normalized_cycle_id,
            "dataset_count": len(dataset_payloads),
            "dataset_inventory_sha256": digest(dataset_hashes),
            "financial_reconciliation_eligible": False,
            "issue_count": len(issue_payloads),
            "issues_sha256": digest(issue_hashes),
            "mapping_contract_sha256": stager.mapping_contract.digest,
            "online_contract_sha256": stager.online_contract.digest,
            "present_dataset_count": len(by_dataset),
            "target_table_count": len(target_payloads),
            "production_cursor_advanced": False,
            "profile_id": profile.profile_id,
            "profile_sha256": profile.digest,
            "publication_eligible": False,
            "record_count": len(record_payloads),
            "records_sha256": digest(record_hashes),
            "reference_controls_passed": assessment.reference_controls_passed,
            "source_company_code": profile.source_company_code,
            "source_set_sha256": source_set_sha256,
            "sql_mirror_contract_sha256": stager.mirror_contract.digest,
            "state": state,
            "target_coverage_sha256": digest(target_hashes),
            "through_date": normalized_date,
        }
        cycle_content_sha256 = digest(cycle_values)
        request_sha256 = digest(
            {
                "actor": normalized_actor,
                "cycle_id": normalized_cycle_id,
                "profile_id": profile.profile_id,
                "profile_sha256": profile.digest,
                "source_set_sha256": source_set_sha256,
                "through_date": normalized_date,
            }
        )

        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = self._verified_cycle_row(connection, cycle_id=normalized_cycle_id)
            if existing is not None:
                replay_values = {**cycle_values, "created_at": existing["created_at"]}
                if (
                    existing["profile_id"] != profile.profile_id
                    or existing["profile_sha256"] != profile.digest
                    or existing["through_date"] != normalized_date
                    or existing["source_set_sha256"] != source_set_sha256
                    or existing["cycle_content_sha256"] != digest(replay_values)
                ):
                    raise ContractError("Armsoft online application cycle identity was reused")
                self._audit(
                    connection,
                    occurred_at=normalized_created_at,
                    profile_id=profile.profile_id,
                    cycle_id=normalized_cycle_id,
                    actor=normalized_actor,
                    outcome="idempotent_replay",
                    request_sha256=request_sha256,
                    result_sha256=str(existing["cycle_content_sha256"]),
                )
                connection.commit()
                return self._receipt(existing, created=False)
            alias = connection.execute(
                """
                SELECT cycle_id FROM online_staging_cycles
                WHERE profile_id=? AND through_date=? AND source_set_sha256=?
                """,
                (profile.profile_id, normalized_date, source_set_sha256),
            ).fetchone()
            if alias is not None:
                raise ContractError("Armsoft online evidence set is already bound to another cycle identity")
            profile_row = connection.execute(
                "SELECT profile_sha256 FROM online_staging_cycles WHERE profile_id=? LIMIT 1",
                (profile.profile_id,),
            ).fetchone()
            if profile_row is not None and profile_row["profile_sha256"] != profile.digest:
                raise ContractError("Armsoft online application profile identity was reused after drift")
            connection.execute(
                """
                INSERT INTO online_staging_cycles(
                    cycle_id, profile_id, profile_sha256, source_company_code,
                    through_date, mapping_contract_sha256, online_contract_sha256,
                    sql_mirror_contract_sha256, source_set_sha256, assessment_sha256,
                    state, reference_controls_passed, financial_reconciliation_eligible,
                    publication_eligible, production_cursor_advanced, dataset_count,
                    present_dataset_count, target_table_count, record_count, issue_count,
                    dataset_inventory_sha256, records_sha256, issues_sha256,
                    target_coverage_sha256, created_at, cycle_payload_json,
                    cycle_content_sha256
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 0, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    normalized_cycle_id,
                    profile.profile_id,
                    profile.digest,
                    profile.source_company_code,
                    normalized_date,
                    stager.mapping_contract.digest,
                    stager.online_contract.digest,
                    stager.mirror_contract.digest,
                    source_set_sha256,
                    assessment.content_sha256,
                    state,
                    int(assessment.reference_controls_passed),
                    len(dataset_payloads),
                    len(by_dataset),
                    len(target_payloads),
                    len(record_payloads),
                    len(issue_payloads),
                    digest(dataset_hashes),
                    digest(record_hashes),
                    digest(issue_hashes),
                    digest(target_hashes),
                    normalized_created_at,
                    canonical_json(cycle_values),
                    cycle_content_sha256,
                ),
            )
            for payload in dataset_payloads:
                self._insert_payload(
                    connection,
                    table="online_cycle_datasets",
                    columns=(
                        "cycle_id",
                        "dataset",
                        "enabled",
                        "present",
                        "inventory_disposition",
                        "row_count",
                        "issue_count",
                    ),
                    values=(
                        normalized_cycle_id,
                        payload["dataset"],
                        int(payload["enabled"]),
                        int(payload["present"]),
                        payload["inventory_disposition"],
                        payload["row_count"],
                        payload["issue_count"],
                    ),
                    payload=payload,
                )
            for payload in record_payloads:
                self._insert_payload(
                    connection,
                    table="online_staged_records",
                    columns=(
                        "cycle_id",
                        "dataset",
                        "source_position",
                        "source_identity",
                        "content_sha256",
                        "quarantined",
                    ),
                    values=(
                        normalized_cycle_id,
                        payload["dataset"],
                        payload["source_position"],
                        payload["source_identity"],
                        payload["content_sha256"],
                        int(payload["quarantined"]),
                    ),
                    payload=payload,
                )
            for payload in issue_payloads:
                self._insert_payload(
                    connection,
                    table="online_staging_issues",
                    columns=(
                        "cycle_id",
                        "dataset",
                        "source_position",
                        "fingerprint",
                        "rule_code",
                    ),
                    values=(
                        normalized_cycle_id,
                        payload["dataset"],
                        payload["source_position"],
                        payload["fingerprint"],
                        payload["rule_code"],
                    ),
                    payload=payload,
                )
            for payload in target_payloads:
                self._insert_payload(
                    connection,
                    table="online_target_coverage",
                    columns=("cycle_id", "target_table", "disposition"),
                    values=(
                        normalized_cycle_id,
                        payload["target_table"],
                        payload["disposition"],
                    ),
                    payload=payload,
                )
            self._audit(
                connection,
                occurred_at=normalized_created_at,
                profile_id=profile.profile_id,
                cycle_id=normalized_cycle_id,
                actor=normalized_actor,
                outcome=state,
                request_sha256=request_sha256,
                result_sha256=cycle_content_sha256,
            )
            connection.commit()
            stored = self._verified_cycle_row(connection, cycle_id=normalized_cycle_id)
            if stored is None:
                raise ContractError("Armsoft online application cycle was not persisted")
            return self._receipt(stored, created=True)

    def stage_inbox_cycle(
        self,
        *,
        stager: VerifiedApiInboxStager,
        inbox: ImmutableApiInbox,
        bundle_ids: Mapping[str, str],
        public_key_path: Path,
        profile: AccountantApiProfile,
        through_date: str,
        cycle_id: str | None = None,
        actor: str = "online-application-stager",
        created_at: dt.datetime | str | None = None,
    ) -> OnlineApplicationCycleReceipt:
        if not isinstance(bundle_ids, Mapping) or any(
            not isinstance(dataset, str) or not isinstance(bundle_id, str) for dataset, bundle_id in bundle_ids.items()
        ):
            raise ContractError("Armsoft online application bundle inventory is invalid")
        if not set(bundle_ids) <= set(profile.enabled_datasets) or len(set(bundle_ids.values())) != len(bundle_ids):
            raise ContractError("Armsoft online application bundle inventory differs from the profile")
        bundles: list[VerifiedApiStagingBundle] = []
        for dataset, bundle_id in sorted(bundle_ids.items()):
            staged = stager.stage_from_inbox(
                inbox,
                bundle_id,
                public_key_path=public_key_path,
                profile=profile,
            )
            if staged.source_bundle.dataset != dataset:
                raise ContractError("Armsoft online application bundle dataset label drifted")
            bundles.append(staged)
        return self.stage_cycle(
            stager=stager,
            profile=profile,
            bundles=bundles,
            through_date=through_date,
            cycle_id=cycle_id,
            actor=actor,
            created_at=created_at,
        )

    def cycle(self, profile_id: str, cycle_id: str) -> dict[str, Any] | None:
        normalized_profile = _safe_text(profile_id, field="profile_id", pattern=SAFE_CYCLE_ID_RE)
        normalized_cycle = _safe_text(cycle_id, field="cycle_id", pattern=SAFE_CYCLE_ID_RE)
        with self._lock, self._connect() as connection:
            row = self._verified_cycle_row(
                connection,
                cycle_id=normalized_cycle,
                profile_id=normalized_profile,
            )
            return None if row is None else self._receipt(row, created=False).as_dict()

    def latest_cycle(self, profile_id: str) -> dict[str, Any] | None:
        normalized_profile = _safe_text(profile_id, field="profile_id", pattern=SAFE_CYCLE_ID_RE)
        with self._lock, self._connect() as connection:
            selected = connection.execute(
                """
                SELECT cycle_id FROM online_staging_cycles
                WHERE profile_id=? ORDER BY created_at DESC, cycle_id DESC LIMIT 1
                """,
                (normalized_profile,),
            ).fetchone()
            if selected is None:
                return None
            row = self._verified_cycle_row(
                connection,
                cycle_id=str(selected["cycle_id"]),
                profile_id=normalized_profile,
            )
            return None if row is None else self._receipt(row, created=False).as_dict()

    @staticmethod
    def _payloads(
        connection: sqlite3.Connection,
        *,
        table: str,
        cycle_id: str,
        order_by: str,
    ) -> list[dict[str, Any]]:
        rows = connection.execute(
            f"SELECT payload_json FROM {table} WHERE cycle_id=? ORDER BY {order_by}",  # noqa: S608
            (cycle_id,),
        ).fetchall()
        return [json.loads(row["payload_json"]) for row in rows]

    def coverage(self, profile_id: str, *, cycle_id: str | None = None) -> dict[str, Any] | None:
        normalized_profile = _safe_text(profile_id, field="profile_id", pattern=SAFE_CYCLE_ID_RE)
        with self._lock, self._connect() as connection:
            selected_cycle = cycle_id
            if selected_cycle is None:
                selected = connection.execute(
                    """
                    SELECT cycle_id FROM online_staging_cycles
                    WHERE profile_id=? ORDER BY created_at DESC, cycle_id DESC LIMIT 1
                    """,
                    (normalized_profile,),
                ).fetchone()
                if selected is None:
                    return None
                selected_cycle = str(selected["cycle_id"])
            normalized_cycle = _safe_text(selected_cycle, field="cycle_id", pattern=SAFE_CYCLE_ID_RE)
            row = self._verified_cycle_row(
                connection,
                cycle_id=normalized_cycle,
                profile_id=normalized_profile,
            )
            if row is None:
                return None
            return {
                **self._receipt(row, created=False).as_dict(),
                "datasets": self._payloads(
                    connection,
                    table="online_cycle_datasets",
                    cycle_id=normalized_cycle,
                    order_by="dataset",
                ),
                "target_tables": self._payloads(
                    connection,
                    table="online_target_coverage",
                    cycle_id=normalized_cycle,
                    order_by="target_table",
                ),
                "integrity_verified": True,
            }

    def hybrid_candidate_evidence(self, profile_id: str, *, cycle_id: str) -> dict[str, Any]:
        """Return integrity-checked hashes and issue aggregates for hybrid certification."""

        normalized_profile = _safe_text(profile_id, field="profile_id", pattern=SAFE_CYCLE_ID_RE)
        normalized_cycle = _safe_text(cycle_id, field="cycle_id", pattern=SAFE_CYCLE_ID_RE)
        with self._lock, self._connect() as connection:
            row = self._verified_cycle_row(
                connection,
                cycle_id=normalized_cycle,
                profile_id=normalized_profile,
            )
            if row is None:
                raise ContractError("Armsoft online application cycle does not exist")
            datasets = self._payloads(
                connection,
                table="online_cycle_datasets",
                cycle_id=normalized_cycle,
                order_by="dataset",
            )
            issues = self._payloads(
                connection,
                table="online_staging_issues",
                cycle_id=normalized_cycle,
                order_by="dataset, source_position, fingerprint",
            )
        groups: dict[tuple[str, str, str | None], int] = {}
        for issue in issues:
            key = (issue["dataset"], issue["rule_code"], issue["field"])
            groups[key] = groups.get(key, 0) + 1
        return {
            "cycle_id": normalized_cycle,
            "profile_id": normalized_profile,
            "profile_sha256": str(row["profile_sha256"]),
            "source_company_code": str(row["source_company_code"]),
            "through_date": str(row["through_date"]),
            "cycle_content_sha256": str(row["cycle_content_sha256"]),
            "source_set_sha256": str(row["source_set_sha256"]),
            "state": str(row["state"]),
            "reference_controls_passed": bool(row["reference_controls_passed"]),
            "issue_count": int(row["issue_count"]),
            "issues_sha256": str(row["issues_sha256"]),
            "issue_groups": [
                {
                    "count": count,
                    "dataset": dataset,
                    "field": field,
                    "rule_code": rule_code,
                }
                for (dataset, rule_code, field), count in sorted(
                    groups.items(), key=lambda item: (item[0][0], item[0][1], item[0][2] or "")
                )
            ],
            "datasets": datasets,
            "online_contract_sha256": str(row["online_contract_sha256"]),
            "mapping_contract_sha256": str(row["mapping_contract_sha256"]),
            "sql_mirror_contract_sha256": str(row["sql_mirror_contract_sha256"]),
            "financial_reconciliation_eligible": False,
            "publication_eligible": False,
            "production_cursor_advanced": False,
            "integrity_verified": True,
        }

    def unmapped_records(
        self,
        profile_id: str,
        *,
        cycle_id: str | None = None,
        limit: int = 200,
    ) -> dict[str, Any]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ContractError("Armsoft online application unmapped limit is outside the bounded contract")
        coverage = self.coverage(profile_id, cycle_id=cycle_id)
        if coverage is None:
            return {
                "cycle_id": None,
                "state": None,
                "records": [],
                "total": 0,
                "truncated": False,
                "publication_eligible": False,
            }
        selected_cycle = str(coverage["cycle_id"])
        items: list[dict[str, Any]] = []
        for dataset in coverage["datasets"]:
            if dataset["inventory_disposition"] != "staged":
                items.append(
                    {
                        "kind": "dataset",
                        "dataset": dataset["dataset"],
                        "disposition": dataset["inventory_disposition"],
                        "present": dataset["present"],
                        "reason": dataset["reason"],
                        "row_count": dataset["row_count"],
                    }
                )
        for target in coverage["target_tables"]:
            if target["disposition"] != "staged":
                items.append(
                    {
                        "kind": "target_table",
                        "target_table": target["target_table"],
                        "disposition": target["disposition"],
                        "datasets": target["datasets"],
                        "reason": target["reason"],
                    }
                )
        with self._lock, self._connect() as connection:
            row = self._verified_cycle_row(
                connection,
                cycle_id=selected_cycle,
                profile_id=str(coverage["profile_id"]),
            )
            if row is None:
                raise ContractError("Armsoft online application cycle disappeared")
            for issue in self._payloads(
                connection,
                table="online_staging_issues",
                cycle_id=selected_cycle,
                order_by="dataset, source_position, fingerprint",
            ):
                items.append(
                    {
                        "kind": "issue",
                        "dataset": issue["dataset"],
                        "source_identity": issue["source_identity"],
                        "fingerprint": issue["fingerprint"],
                        "rule_code": issue["rule_code"],
                        "field": issue["field"],
                        "message": issue["message"],
                    }
                )
        total = len(items)
        return {
            "cycle_id": selected_cycle,
            "state": coverage["state"],
            "records": items[:limit],
            "total": total,
            "truncated": total > limit,
            "publication_eligible": False,
        }

    def audit_events(self, profile_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        normalized_profile = _safe_text(profile_id, field="profile_id", pattern=SAFE_CYCLE_ID_RE)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ContractError("Armsoft online application audit limit is outside the bounded contract")
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """
                SELECT occurred_at, cycle_id, actor, action, outcome,
                       request_sha256, result_sha256
                FROM online_application_audit_events
                WHERE profile_id=? ORDER BY occurred_at DESC, event_id DESC LIMIT ?
                """,
                (normalized_profile, limit),
            ).fetchall()
        return [dict(row) for row in rows]
