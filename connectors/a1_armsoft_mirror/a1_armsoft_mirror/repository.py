"""Owner-local SQLite state for immutable source versions and published read projections."""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import sqlite3
import stat
import threading
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from .canonical import canonical_json, sha256_text
from .errors import AmbiguousSourceIdentityError, ContractError, ReconciliationError, SourceError
from .models import (
    CursorState,
    Entity,
    ExtractionBundle,
    Issue,
    ReconciliationResult,
    SyncResult,
    utc_now,
)

SCHEMA_VERSION = 1
SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
SOURCE_ISN_RE = re.compile(
    r"[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}\Z"
)


@dataclass(frozen=True)
class RawVersion:
    id: int
    profile_id: str
    table: str
    identity_json: str
    identity_sha256: str
    content_sha256: str
    payload_json: str
    deleted: bool
    change_token: str | None
    changed_at: str | None
    observed_at: str

    @property
    def identity(self) -> Mapping[str, Any]:
        return json.loads(self.identity_json)

    @property
    def payload(self) -> Mapping[str, Any]:
        return json.loads(self.payload_json)


class MirrorRepository:
    """Persist mirror control state without storing credentials or changing raw evidence."""

    def __init__(self, path: Path, *, create: bool = True) -> None:
        expanded = Path(path).expanduser()
        if not expanded.is_absolute():
            raise ContractError("Armsoft mirror database path must be absolute")
        if expanded.is_symlink() or expanded.parent.is_symlink():
            raise ContractError("Armsoft mirror database path may not use symbolic links")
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
            info = os.lstat(parent)
            if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
                raise ContractError("Armsoft mirror parent must be a regular directory")
            if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
                raise ContractError("Armsoft mirror parent must be owner-only")
        elif create:
            parent.mkdir(mode=0o700, parents=True)
        else:
            raise ContractError("Armsoft mirror parent does not exist")
        if not self.path.exists() and create:
            flags = os.O_CREAT | os.O_EXCL | os.O_RDWR | getattr(os, "O_CLOEXEC", 0)
            flags |= getattr(os, "O_NOFOLLOW", 0)
            try:
                descriptor = os.open(self.path, flags, 0o600)
            except FileExistsError:
                pass
            else:
                os.close(descriptor)
        if self.path.exists():
            info = os.lstat(self.path)
            if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):
                raise ContractError("Armsoft mirror database must be a regular file")
            if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600:
                raise ContractError("Armsoft mirror database must be owner-only mode 0600")
        elif not create:
            raise ContractError("Armsoft mirror database does not exist")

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
                CREATE TABLE IF NOT EXISTS sync_runs (
                    run_id TEXT PRIMARY KEY,
                    profile_id TEXT NOT NULL,
                    extraction_id TEXT NOT NULL,
                    bundle_sha256 TEXT NOT NULL,
                    contract_sha256 TEXT NOT NULL,
                    source_product TEXT NOT NULL,
                    source_version TEXT NOT NULL,
                    source_database_identity_sha256 TEXT NOT NULL,
                    retry_of TEXT,
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    state TEXT NOT NULL,
                    failure_code TEXT,
                    failure_message TEXT,
                    published_at TEXT,
                    UNIQUE(profile_id, extraction_id),
                    UNIQUE(profile_id, bundle_sha256)
                );
                CREATE TABLE IF NOT EXISTS raw_versions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    profile_id TEXT NOT NULL,
                    source_table TEXT NOT NULL,
                    identity_json TEXT NOT NULL,
                    identity_sha256 TEXT NOT NULL,
                    content_sha256 TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    deleted INTEGER NOT NULL CHECK(deleted IN (0, 1)),
                    change_token TEXT,
                    changed_at TEXT,
                    observed_at TEXT NOT NULL,
                    first_run_id TEXT NOT NULL REFERENCES sync_runs(run_id),
                    UNIQUE(profile_id, source_table, identity_sha256, content_sha256, deleted)
                );
                CREATE TABLE IF NOT EXISTS run_raw_versions (
                    run_id TEXT NOT NULL REFERENCES sync_runs(run_id),
                    raw_version_id INTEGER NOT NULL REFERENCES raw_versions(id),
                    PRIMARY KEY(run_id, raw_version_id)
                );
                CREATE TABLE IF NOT EXISTS current_rows (
                    profile_id TEXT NOT NULL,
                    source_table TEXT NOT NULL,
                    identity_sha256 TEXT NOT NULL,
                    raw_version_id INTEGER NOT NULL REFERENCES raw_versions(id),
                    PRIMARY KEY(profile_id, source_table, identity_sha256)
                );
                CREATE TABLE IF NOT EXISTS entity_versions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    profile_id TEXT NOT NULL,
                    entity_type TEXT NOT NULL,
                    entity_key TEXT NOT NULL,
                    content_sha256 TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    lineage_json TEXT NOT NULL,
                    document_key TEXT,
                    document_number TEXT,
                    partner_key TEXT,
                    item_key TEXT,
                    event_date TEXT,
                    first_run_id TEXT NOT NULL REFERENCES sync_runs(run_id),
                    UNIQUE(profile_id, entity_type, entity_key, content_sha256)
                );
                CREATE TABLE IF NOT EXISTS current_entities (
                    profile_id TEXT NOT NULL,
                    entity_type TEXT NOT NULL,
                    entity_key TEXT NOT NULL,
                    entity_version_id INTEGER NOT NULL REFERENCES entity_versions(id),
                    PRIMARY KEY(profile_id, entity_type, entity_key)
                );
                CREATE INDEX IF NOT EXISTS entity_versions_document_number
                    ON entity_versions(profile_id, document_number, entity_type);
                CREATE INDEX IF NOT EXISTS entity_versions_partner
                    ON entity_versions(profile_id, partner_key, entity_type);
                CREATE TABLE IF NOT EXISTS inventory_observations (
                    run_id TEXT NOT NULL REFERENCES sync_runs(run_id),
                    source_table TEXT NOT NULL,
                    source_row_count INTEGER NOT NULL,
                    disposition TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    row_extract_present INTEGER NOT NULL CHECK(row_extract_present IN (0, 1)),
                    PRIMARY KEY(run_id, source_table)
                );
                CREATE TABLE IF NOT EXISTS issue_definitions (
                    fingerprint TEXT PRIMARY KEY,
                    profile_id TEXT NOT NULL,
                    source_table TEXT NOT NULL,
                    source_identity TEXT NOT NULL,
                    rule_code TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    field_name TEXT,
                    message TEXT NOT NULL,
                    expected TEXT,
                    evidence_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS issue_occurrences (
                    run_id TEXT NOT NULL REFERENCES sync_runs(run_id),
                    fingerprint TEXT NOT NULL REFERENCES issue_definitions(fingerprint),
                    PRIMARY KEY(run_id, fingerprint)
                );
                CREATE TABLE IF NOT EXISTS reconciliations (
                    run_id TEXT NOT NULL REFERENCES sync_runs(run_id),
                    gate TEXT NOT NULL,
                    source_value TEXT NOT NULL,
                    mirror_value TEXT NOT NULL,
                    passed INTEGER NOT NULL CHECK(passed IN (0, 1)),
                    detail_json TEXT NOT NULL,
                    PRIMARY KEY(run_id, gate)
                );
                CREATE TABLE IF NOT EXISTS cursors (
                    profile_id TEXT NOT NULL,
                    source_table TEXT NOT NULL,
                    cursor_token TEXT,
                    changed_at TEXT,
                    last_full_at TEXT,
                    run_id TEXT NOT NULL REFERENCES sync_runs(run_id),
                    PRIMARY KEY(profile_id, source_table)
                );
                CREATE TABLE IF NOT EXISTS publications (
                    run_id TEXT PRIMARY KEY REFERENCES sync_runs(run_id),
                    profile_id TEXT NOT NULL,
                    snapshot_sha256 TEXT NOT NULL,
                    published_at TEXT NOT NULL,
                    entity_count INTEGER NOT NULL,
                    raw_row_count INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sync_requests (
                    request_id TEXT PRIMARY KEY,
                    profile_id TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    requested_at TEXT NOT NULL,
                    state TEXT NOT NULL,
                    run_id TEXT,
                    attempt_count INTEGER NOT NULL DEFAULT 0 CHECK(attempt_count BETWEEN 0 AND 10),
                    max_attempts INTEGER NOT NULL DEFAULT 3 CHECK(max_attempts BETWEEN 1 AND 10),
                    claimed_at TEXT,
                    lease_expires_at TEXT,
                    finished_at TEXT,
                    failure_code TEXT,
                    UNIQUE(profile_id, idempotency_key)
                );
                CREATE TABLE IF NOT EXISTS audit_events (
                    event_id TEXT PRIMARY KEY,
                    occurred_at TEXT NOT NULL,
                    profile_id TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    request_sha256 TEXT NOT NULL,
                    result_ids_json TEXT NOT NULL,
                    reason_code TEXT
                );
                """
            )
            connection.execute(
                "INSERT OR IGNORE INTO schema_metadata(schema_version, created_at) VALUES (?, ?)",
                (SCHEMA_VERSION, utc_now()),
            )
            for table in (
                "raw_versions",
                "run_raw_versions",
                "entity_versions",
                "inventory_observations",
                "issue_definitions",
                "issue_occurrences",
                "reconciliations",
                "publications",
                "audit_events",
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
        os.chmod(self.path, 0o600)
        self._verify_schema()

    def _verify_schema(self) -> None:
        with self._lock, self._connect() as connection:
            row = connection.execute("SELECT schema_version FROM schema_metadata").fetchone()
        if row is None or row["schema_version"] != SCHEMA_VERSION:
            raise ContractError("Armsoft mirror database schema is not supported")

    def find_run(self, profile_id: str, bundle_sha256: str) -> sqlite3.Row | None:
        with self._lock, self._connect() as connection:
            return connection.execute(
                "SELECT * FROM sync_runs WHERE profile_id=? AND bundle_sha256=?",
                (profile_id, bundle_sha256),
            ).fetchone()

    def run(self, run_id: str, *, profile_id: str | None = None) -> dict[str, Any] | None:
        query = "SELECT * FROM sync_runs WHERE run_id=?"
        parameters: tuple[str, ...] = (run_id,)
        if profile_id is not None:
            query += " AND profile_id=?"
            parameters = (run_id, profile_id)
        with self._lock, self._connect() as connection:
            row = connection.execute(query, parameters).fetchone()
        return dict(row) if row is not None else None

    def published_source_binding(self, profile_id: str) -> dict[str, str] | None:
        """Return the immutable source tuple established by the first publication."""

        if not isinstance(profile_id, str) or not SAFE_ID.fullmatch(profile_id):
            raise ContractError("Armsoft source profile identity is invalid")
        with self._lock, self._connect() as connection:
            row = connection.execute(
                """
                SELECT sr.source_product, sr.source_version,
                       sr.source_database_identity_sha256
                FROM publications p
                JOIN sync_runs sr ON sr.run_id=p.run_id
                WHERE p.profile_id=?
                ORDER BY p.published_at, p.rowid
                LIMIT 1
                """,
                (profile_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "source_product": str(row["source_product"]),
            "source_version": str(row["source_version"]),
            "source_database_identity_sha256": str(
                row["source_database_identity_sha256"]
            ),
        }

    def create_run(self, bundle: ExtractionBundle) -> str:
        run_id = f"sync-{uuid.uuid4().hex}"
        with self._lock, self._connect() as connection:
            connection.execute(
                """
                INSERT INTO sync_runs(
                    run_id, profile_id, extraction_id, bundle_sha256, contract_sha256,
                    source_product, source_version, source_database_identity_sha256,
                    retry_of, started_at, state
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'staging')
                """,
                (
                    run_id,
                    bundle.profile_id,
                    bundle.extraction_id,
                    bundle.content_sha256,
                    bundle.contract_sha256,
                    bundle.source_product,
                    bundle.source_version,
                    bundle.source_database_identity_sha256,
                    bundle.retry_of,
                    utc_now(),
                ),
            )
        return run_id

    def stage_raw_version(
        self,
        *,
        run_id: str,
        profile_id: str,
        table: str,
        identity: Mapping[str, Any],
        payload: Mapping[str, Any],
        deleted: bool,
        change_token: str | None,
        changed_at: str | None,
        observed_at: str,
    ) -> tuple[int, bool]:
        identity_json = canonical_json(dict(identity))
        payload_json = canonical_json(dict(payload))
        identity_sha256 = sha256_text(identity_json)
        content_sha256 = sha256_text(payload_json)
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT OR IGNORE INTO raw_versions(
                    profile_id, source_table, identity_json, identity_sha256,
                    content_sha256, payload_json, deleted, change_token,
                    changed_at, observed_at, first_run_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    profile_id,
                    table,
                    identity_json,
                    identity_sha256,
                    content_sha256,
                    payload_json,
                    int(deleted),
                    change_token,
                    changed_at,
                    observed_at,
                    run_id,
                ),
            )
            added = cursor.rowcount == 1
            row = connection.execute(
                """
                SELECT id FROM raw_versions
                WHERE profile_id=? AND source_table=? AND identity_sha256=?
                  AND content_sha256=? AND deleted=?
                """,
                (profile_id, table, identity_sha256, content_sha256, int(deleted)),
            ).fetchone()
            if row is None:
                raise SourceError("Armsoft raw version could not be persisted")
            raw_id = int(row["id"])
            connection.execute(
                "INSERT OR IGNORE INTO run_raw_versions(run_id, raw_version_id) VALUES (?, ?)",
                (run_id, raw_id),
            )
        return raw_id, added

    def raw_version(self, raw_id: int) -> RawVersion:
        with self._lock, self._connect() as connection:
            row = connection.execute("SELECT * FROM raw_versions WHERE id=?", (raw_id,)).fetchone()
        if row is None:
            raise SourceError("Armsoft raw version does not exist")
        return self._raw(row)

    def current_rows(self, profile_id: str) -> dict[str, dict[str, RawVersion]]:
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """
                SELECT rv.* FROM current_rows cr
                JOIN raw_versions rv ON rv.id=cr.raw_version_id
                WHERE cr.profile_id=?
                ORDER BY rv.source_table, rv.identity_sha256
                """,
                (profile_id,),
            ).fetchall()
        result: dict[str, dict[str, RawVersion]] = {}
        for row in rows:
            version = self._raw(row)
            result.setdefault(version.table, {})[version.identity_sha256] = version
        return result

    def current_identity_hashes(self, profile_id: str, table: str) -> frozenset[str]:
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                "SELECT identity_sha256 FROM current_rows WHERE profile_id=? AND source_table=?",
                (profile_id, table),
            ).fetchall()
        return frozenset(str(row["identity_sha256"]) for row in rows)

    @staticmethod
    def _raw(row: sqlite3.Row) -> RawVersion:
        return RawVersion(
            id=int(row["id"]),
            profile_id=str(row["profile_id"]),
            table=str(row["source_table"]),
            identity_json=str(row["identity_json"]),
            identity_sha256=str(row["identity_sha256"]),
            content_sha256=str(row["content_sha256"]),
            payload_json=str(row["payload_json"]),
            deleted=bool(row["deleted"]),
            change_token=row["change_token"],
            changed_at=row["changed_at"],
            observed_at=str(row["observed_at"]),
        )

    def cursor(self, profile_id: str, table: str) -> CursorState | None:
        with self._lock, self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM cursors WHERE profile_id=? AND source_table=?",
                (profile_id, table),
            ).fetchone()
        if row is None:
            return None
        return CursorState(
            table=table,
            cursor_token=row["cursor_token"],
            changed_at=row["changed_at"],
            last_full_at=row["last_full_at"],
            run_id=str(row["run_id"]),
        )

    def record_inventory(
        self,
        run_id: str,
        rows: Iterable[tuple[str, int, str, str, bool]],
    ) -> None:
        with self._lock, self._connect() as connection:
            connection.executemany(
                """
                INSERT INTO inventory_observations(
                    run_id, source_table, source_row_count, disposition, reason, row_extract_present
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                [(run_id, table, count, disposition, reason, int(present)) for table, count, disposition, reason, present in rows],
            )

    def record_issues(self, run_id: str, profile_id: str, issues: Sequence[Issue]) -> None:
        fingerprinted = [
            (
                sha256_text(
                    canonical_json(
                        {
                            "profile_id": profile_id,
                            "issue_fingerprint": issue.fingerprint,
                        }
                    )
                ),
                issue,
            )
            for issue in issues
        ]
        with self._lock, self._connect() as connection:
            for fingerprint, issue in sorted(fingerprinted, key=lambda item: item[0]):
                evidence_json = canonical_json(dict(issue.evidence))
                connection.execute(
                    """
                    INSERT OR IGNORE INTO issue_definitions(
                        fingerprint, profile_id, source_table, source_identity,
                        rule_code, severity, field_name, message, expected, evidence_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        fingerprint,
                        profile_id,
                        issue.table,
                        issue.source_identity,
                        issue.rule_code,
                        issue.severity,
                        issue.field,
                        issue.message,
                        issue.expected,
                        evidence_json,
                    ),
                )
                definition = connection.execute(
                    "SELECT * FROM issue_definitions WHERE fingerprint=?",
                    (fingerprint,),
                ).fetchone()
                if definition is None or (
                    definition["profile_id"] != profile_id
                    or definition["source_table"] != issue.table
                    or definition["source_identity"] != issue.source_identity
                    or definition["rule_code"] != issue.rule_code
                    or definition["severity"] != issue.severity
                    or definition["field_name"] != issue.field
                    or definition["message"] != issue.message
                    or definition["expected"] != issue.expected
                    or definition["evidence_json"] != evidence_json
                ):
                    raise SourceError(
                        "Armsoft issue fingerprint conflicts with immutable audit metadata"
                    )
                connection.execute(
                    "INSERT OR IGNORE INTO issue_occurrences(run_id, fingerprint) VALUES (?, ?)",
                    (run_id, fingerprint),
                )

    def record_reconciliations(self, run_id: str, results: Sequence[ReconciliationResult]) -> None:
        with self._lock, self._connect() as connection:
            connection.executemany(
                """
                INSERT INTO reconciliations(
                    run_id, gate, source_value, mirror_value, passed, detail_json
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        run_id,
                        result.gate,
                        result.source_value,
                        result.mirror_value,
                        int(result.passed),
                        canonical_json(dict(result.detail)),
                    )
                    for result in results
                ],
            )

    def finish_failed(self, run_id: str, *, state: str, code: str, message: str) -> None:
        if state not in {"failed", "quarantined"}:
            raise ContractError("Armsoft failed-run state is invalid")
        with self._lock, self._connect() as connection:
            connection.execute(
                """
                UPDATE sync_runs SET state=?, failure_code=?, failure_message=?, finished_at=?
                WHERE run_id=? AND state IN ('staging', 'validating', 'reconciling')
                """,
                (state, code, message[:1024], utc_now(), run_id),
            )

    def set_run_state(self, run_id: str, state: str) -> None:
        if state not in {"validating", "reconciling"}:
            raise ContractError("Armsoft active-run state is invalid")
        with self._lock, self._connect() as connection:
            updated = connection.execute(
                "UPDATE sync_runs SET state=? WHERE run_id=? AND state IN ('staging', 'validating')",
                (state, run_id),
            )
            if updated.rowcount != 1:
                raise SourceError("Armsoft sync run state transition was not applied")

    def publish(
        self,
        *,
        run_id: str,
        bundle: ExtractionBundle,
        staged: Mapping[str, Sequence[int]],
        full_tables: frozenset[str],
        entities: Sequence[Entity],
        request_id: str | None = None,
        request_attempt: int | None = None,
    ) -> tuple[int, str]:
        if (request_id is None) != (request_attempt is None):
            raise ContractError("Armsoft publication lease identity is incomplete")
        if request_id is not None and (
            not SAFE_ID.fullmatch(request_id)
            or isinstance(request_attempt, bool)
            or not isinstance(request_attempt, int)
            or not 1 <= request_attempt <= 10
        ):
            raise ContractError("Armsoft publication lease identity is invalid")
        now = utc_now()
        entity_added = 0
        snapshot_basis: list[str] = []
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if request_id is not None:
                active_lease = connection.execute(
                    """
                    SELECT 1 FROM sync_requests
                    WHERE request_id=? AND profile_id=? AND state='running'
                      AND attempt_count=? AND lease_expires_at>?
                    """,
                    (request_id, bundle.profile_id, request_attempt, now),
                ).fetchone()
                if active_lease is None:
                    raise SourceError("Armsoft publication lease is no longer active")
            for table in sorted(full_tables):
                connection.execute(
                    "DELETE FROM current_rows WHERE profile_id=? AND source_table=?",
                    (bundle.profile_id, table),
                )
            for table, raw_ids in sorted(staged.items()):
                for raw_id in raw_ids:
                    row = connection.execute(
                        "SELECT identity_sha256, content_sha256, deleted FROM raw_versions WHERE id=?",
                        (raw_id,),
                    ).fetchone()
                    if row is None:
                        raise SourceError("Armsoft staged raw evidence disappeared")
                    if row["deleted"]:
                        connection.execute(
                            "DELETE FROM current_rows WHERE profile_id=? AND source_table=? AND identity_sha256=?",
                            (bundle.profile_id, table, row["identity_sha256"]),
                        )
                    else:
                        connection.execute(
                            """
                            INSERT INTO current_rows(profile_id, source_table, identity_sha256, raw_version_id)
                            VALUES (?, ?, ?, ?)
                            ON CONFLICT(profile_id, source_table, identity_sha256)
                            DO UPDATE SET raw_version_id=excluded.raw_version_id
                            """,
                            (bundle.profile_id, table, row["identity_sha256"], raw_id),
                        )
            current_raw = connection.execute(
                """
                SELECT rv.source_table, rv.identity_sha256, rv.content_sha256
                FROM current_rows cr
                JOIN raw_versions rv ON rv.id=cr.raw_version_id
                WHERE cr.profile_id=?
                ORDER BY rv.source_table, rv.identity_sha256
                """,
                (bundle.profile_id,),
            ).fetchall()
            snapshot_basis.extend(
                f"raw:{row['source_table']}:{row['identity_sha256']}:{row['content_sha256']}"
                for row in current_raw
            )

            connection.execute("DELETE FROM current_entities WHERE profile_id=?", (bundle.profile_id,))
            for entity in sorted(entities, key=lambda item: (item.entity_type, item.entity_key)):
                payload_json = canonical_json(dict(entity.payload))
                lineage_json = canonical_json(list(entity.lineage))
                payload = entity.payload
                cursor = connection.execute(
                    """
                    INSERT OR IGNORE INTO entity_versions(
                        profile_id, entity_type, entity_key, content_sha256,
                        payload_json, lineage_json, document_key, document_number,
                        partner_key, item_key, event_date, first_run_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        bundle.profile_id,
                        entity.entity_type,
                        entity.entity_key,
                        entity.content_sha256,
                        payload_json,
                        lineage_json,
                        payload.get("document_key"),
                        payload.get("document_number"),
                        payload.get("partner_key"),
                        payload.get("item_key"),
                        payload.get("date"),
                        run_id,
                    ),
                )
                entity_added += int(cursor.rowcount == 1)
                version = connection.execute(
                    """
                    SELECT id FROM entity_versions
                    WHERE profile_id=? AND entity_type=? AND entity_key=? AND content_sha256=?
                    """,
                    (bundle.profile_id, entity.entity_type, entity.entity_key, entity.content_sha256),
                ).fetchone()
                if version is None:
                    raise SourceError("Armsoft normalized entity could not be persisted")
                connection.execute(
                    """
                    INSERT INTO current_entities(profile_id, entity_type, entity_key, entity_version_id)
                    VALUES (?, ?, ?, ?)
                    """,
                    (bundle.profile_id, entity.entity_type, entity.entity_key, version["id"]),
                )
                snapshot_basis.append(
                    f"entity:{entity.entity_type}:{entity.entity_key}:{entity.content_sha256}"
                )

            table_extracts = {item.table: item for item in bundle.tables}
            for table, extract in sorted(table_extracts.items()):
                previous = connection.execute(
                    "SELECT last_full_at FROM cursors WHERE profile_id=? AND source_table=?",
                    (bundle.profile_id, table),
                ).fetchone()
                last_full = extract.window_end if extract.mode == "full" else (previous["last_full_at"] if previous else None)
                connection.execute(
                    """
                    INSERT INTO cursors(
                        profile_id, source_table, cursor_token, changed_at, last_full_at, run_id
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(profile_id, source_table) DO UPDATE SET
                        cursor_token=excluded.cursor_token,
                        changed_at=excluded.changed_at,
                        last_full_at=excluded.last_full_at,
                        run_id=excluded.run_id
                    """,
                    (
                        bundle.profile_id,
                        table,
                        extract.cursor_after,
                        extract.cursor_changed_at or extract.window_end,
                        last_full,
                        run_id,
                    ),
                )
            snapshot_sha256 = sha256_text("\n".join(sorted(snapshot_basis)))
            raw_count = connection.execute(
                "SELECT COUNT(*) AS c FROM current_rows WHERE profile_id=?",
                (bundle.profile_id,),
            ).fetchone()["c"]
            completion_time = utc_now()
            connection.execute(
                """
                INSERT INTO publications(run_id, profile_id, snapshot_sha256, published_at, entity_count, raw_row_count)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (run_id, bundle.profile_id, snapshot_sha256, completion_time, len(entities), raw_count),
            )
            updated = connection.execute(
                """
                UPDATE sync_runs SET state='published', finished_at=?, published_at=?
                WHERE run_id=? AND state='reconciling'
                """,
                (completion_time, completion_time, run_id),
            )
            if updated.rowcount != 1:
                raise SourceError("Armsoft publication could not finalize its sync run")
            if request_id is not None:
                request_updated = connection.execute(
                    """
                    UPDATE sync_requests
                    SET state='published', run_id=?, lease_expires_at=NULL,
                        finished_at=?, failure_code=NULL
                    WHERE request_id=? AND profile_id=? AND state='running'
                      AND attempt_count=? AND lease_expires_at>?
                    """,
                    (
                        run_id,
                        completion_time,
                        request_id,
                        bundle.profile_id,
                        request_attempt,
                        completion_time,
                    ),
                )
                if request_updated.rowcount != 1:
                    raise SourceError("Armsoft publication lease expired before commit")
        return entity_added, snapshot_sha256

    def status(self, profile_id: str) -> dict[str, Any]:
        with self._lock, self._connect() as connection:
            latest = connection.execute(
                "SELECT * FROM sync_runs WHERE profile_id=? ORDER BY started_at DESC, rowid DESC LIMIT 1",
                (profile_id,),
            ).fetchone()
            published = connection.execute(
                """
                SELECT sr.*, p.snapshot_sha256, p.entity_count, p.raw_row_count
                FROM sync_runs sr JOIN publications p ON p.run_id=sr.run_id
                WHERE sr.profile_id=? ORDER BY sr.published_at DESC, sr.rowid DESC LIMIT 1
                """,
                (profile_id,),
            ).fetchone()
            unresolved = connection.execute(
                """
                SELECT COUNT(*) AS c FROM issue_occurrences io
                JOIN issue_definitions idf ON idf.fingerprint=io.fingerprint
                WHERE io.run_id=COALESCE((SELECT run_id FROM sync_runs WHERE profile_id=? ORDER BY started_at DESC, rowid DESC LIMIT 1), '')
                """,
                (profile_id,),
            ).fetchone()["c"]
            requests = connection.execute(
                "SELECT state, COUNT(*) AS c FROM sync_requests WHERE profile_id=? GROUP BY state",
                (profile_id,),
            ).fetchall()
            cursors = connection.execute(
                """
                SELECT source_table, cursor_token, changed_at, last_full_at, run_id
                FROM cursors WHERE profile_id=? ORDER BY source_table
                """,
                (profile_id,),
            ).fetchall()
            reconciliation = None
            if published is not None:
                reconciliation = connection.execute(
                    """
                    SELECT COUNT(*) AS gate_count,
                           COALESCE(SUM(CASE WHEN passed=0 THEN 1 ELSE 0 END), 0) AS failed_gate_count
                    FROM reconciliations WHERE run_id=?
                    """,
                    (published["run_id"],),
                ).fetchone()
        return {
            "profile_id": profile_id,
            "latest_run": dict(latest) if latest else None,
            "latest_publication": dict(published) if published else None,
            "latest_issue_count": int(unresolved),
            "sync_request_counts": {str(row["state"]): int(row["c"]) for row in requests},
            "cursor_count": len(cursors),
            "cursors": [
                {
                    "source_table": str(row["source_table"]),
                    "cursor_token_sha256": (
                        sha256_text(str(row["cursor_token"]))
                        if row["cursor_token"] is not None
                        else None
                    ),
                    "changed_at": row["changed_at"],
                    "last_full_at": row["last_full_at"],
                    "run_id": str(row["run_id"]),
                }
                for row in cursors
            ],
            "latest_reconciliation": (
                {
                    "run_id": str(published["run_id"]),
                    "gate_count": int(reconciliation["gate_count"]),
                    "failed_gate_count": int(reconciliation["failed_gate_count"]),
                    "passed": (
                        int(reconciliation["gate_count"]) > 0
                        and int(reconciliation["failed_gate_count"]) == 0
                    ),
                }
                if published is not None and reconciliation is not None
                else None
            ),
        }

    def publication(self, profile_id: str, run_id: str) -> dict[str, Any] | None:
        """Return one immutable publication identity without exposing source rows."""

        for value in (profile_id, run_id):
            if not isinstance(value, str) or not SAFE_ID.fullmatch(value):
                raise ContractError("Armsoft publication identity is invalid")
        with self._lock, self._connect() as connection:
            row = connection.execute(
                """
                SELECT sr.*, p.snapshot_sha256, p.entity_count, p.raw_row_count
                FROM sync_runs sr JOIN publications p ON p.run_id=sr.run_id
                WHERE sr.profile_id=? AND sr.run_id=?
                """,
                (profile_id, run_id),
            ).fetchone()
        return dict(row) if row else None

    def published_snapshot(self, profile_id: str) -> dict[str, Any]:
        """Return one transaction-consistent, fully reconciled current projection."""

        if not isinstance(profile_id, str) or not SAFE_ID.fullmatch(profile_id):
            raise ContractError("Armsoft profile identity is invalid")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN")
            latest = connection.execute(
                "SELECT * FROM sync_runs WHERE profile_id=? ORDER BY started_at DESC, rowid DESC LIMIT 1",
                (profile_id,),
            ).fetchone()
            published = connection.execute(
                """
                SELECT sr.*, p.snapshot_sha256, p.entity_count, p.raw_row_count
                FROM sync_runs sr JOIN publications p ON p.run_id=sr.run_id
                WHERE sr.profile_id=? ORDER BY sr.published_at DESC, sr.rowid DESC LIMIT 1
                """,
                (profile_id,),
            ).fetchone()
            if published is None:
                raise SourceError("Armsoft profile has no published mirror snapshot")
            if latest is None or latest["run_id"] != published["run_id"] or latest["state"] != "published":
                raise SourceError("Armsoft latest synchronization is not the current published snapshot")
            reconciliations = connection.execute(
                "SELECT * FROM reconciliations WHERE run_id=? ORDER BY gate",
                (published["run_id"],),
            ).fetchall()
            if not reconciliations or any(not bool(row["passed"]) for row in reconciliations):
                raise ReconciliationError("Armsoft current publication does not have a complete passing reconciliation")
            rows = connection.execute(
                """
                SELECT ev.* FROM current_entities ce
                JOIN entity_versions ev ON ev.id=ce.entity_version_id
                WHERE ce.profile_id=? ORDER BY ce.entity_type, ce.entity_key
                """,
                (profile_id,),
            ).fetchall()
            if len(rows) != int(published["entity_count"]):
                raise SourceError("Armsoft current entity cardinality differs from its publication receipt")
            raw_rows = connection.execute(
                """
                SELECT rv.source_table, rv.identity_json, rv.identity_sha256,
                       rv.payload_json, rv.content_sha256
                FROM current_rows cr
                JOIN raw_versions rv ON rv.id=cr.raw_version_id
                WHERE cr.profile_id=?
                ORDER BY rv.source_table, rv.identity_sha256
                """,
                (profile_id,),
            ).fetchall()
            if len(raw_rows) != int(published["raw_row_count"]):
                raise SourceError("Armsoft current raw-row cardinality differs from its publication receipt")

            snapshot_basis: list[str] = []
            entity_records: list[dict[str, Any]] = []
            for row in rows:
                payload = json.loads(row["payload_json"])
                lineage = json.loads(row["lineage_json"])
                expected_content_sha256 = sha256_text(canonical_json({"payload": payload, "lineage": lineage}))
                if row["content_sha256"] != expected_content_sha256:
                    raise SourceError("Armsoft current entity content hash does not match its immutable evidence")
                snapshot_basis.append(
                    f"entity:{row['entity_type']}:{row['entity_key']}:{row['content_sha256']}"
                )
                entity_records.append(
                    {
                        "entity_type": row["entity_type"],
                        "entity_key": row["entity_key"],
                        "content_sha256": row["content_sha256"],
                        "payload": payload,
                        "lineage": lineage,
                    }
                )
            for row in raw_rows:
                expected_identity_sha256 = sha256_text(canonical_json(json.loads(row["identity_json"])))
                expected_content_sha256 = sha256_text(canonical_json(json.loads(row["payload_json"])))
                if (
                    row["identity_sha256"] != expected_identity_sha256
                    or row["content_sha256"] != expected_content_sha256
                ):
                    raise SourceError("Armsoft current raw-row hash does not match its immutable evidence")
                snapshot_basis.append(
                    f"raw:{row['source_table']}:{row['identity_sha256']}:{row['content_sha256']}"
                )
            current_snapshot_sha256 = sha256_text("\n".join(sorted(snapshot_basis)))
            if current_snapshot_sha256 != published["snapshot_sha256"]:
                raise SourceError("Armsoft current projection does not match its publication snapshot hash")
        return {
            "run": dict(published),
            "reconciliations": [dict(row) for row in reconciliations],
            "entities": entity_records,
        }

    def current_entities(self, profile_id: str, entity_type: str | None = None) -> list[dict[str, Any]]:
        query = (
            "SELECT ev.* FROM current_entities ce JOIN entity_versions ev ON ev.id=ce.entity_version_id "
            "WHERE ce.profile_id=?"
        )
        parameters: list[Any] = [profile_id]
        if entity_type is not None:
            query += " AND ce.entity_type=?"
            parameters.append(entity_type)
        query += " ORDER BY ce.entity_type, ce.entity_key"
        with self._lock, self._connect() as connection:
            rows = connection.execute(query, parameters).fetchall()
        result = []
        for row in rows:
            result.append(
                {
                    "entity_type": row["entity_type"],
                    "entity_key": row["entity_key"],
                    "content_sha256": row["content_sha256"],
                    "payload": json.loads(row["payload_json"]),
                    "lineage": json.loads(row["lineage_json"]),
                }
            )
        return result

    def trace_document(
        self,
        profile_id: str,
        document_number: str | None = None,
        *,
        source_isn: str | None = None,
        limit: int = 200,
    ) -> dict[str, Any]:
        number = document_number.strip() if isinstance(document_number, str) else None
        if number is not None and not 1 <= len(number) <= 128:
            raise ContractError("Armsoft document number is outside the bounded contract")
        normalized_isn = source_isn.strip().upper() if isinstance(source_isn, str) else None
        if normalized_isn is not None and not SOURCE_ISN_RE.fullmatch(normalized_isn):
            raise ContractError("Armsoft source document identity is outside the bounded contract")
        if number is None and normalized_isn is None:
            raise ContractError("Armsoft document trace requires a document number or exact source fISN")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ContractError("Armsoft trace result limit is outside the bounded contract")
        entities = self.current_entities(profile_id)
        documents = [item for item in entities if item["entity_type"] == "document"]
        if normalized_isn is not None:
            direct_documents = [
                item
                for item in documents
                if item["payload"].get("source_isn") == normalized_isn
            ]
            if number is not None and (
                len(direct_documents) != 1
                or direct_documents[0]["payload"].get("document_number") != number
            ):
                raise ContractError("Armsoft document number and exact source fISN do not identify the same document")
        else:
            direct_documents = [
                item for item in documents if item["payload"].get("document_number") == number
            ]
            if len(direct_documents) > 1:
                raise AmbiguousSourceIdentityError(
                    "Armsoft document number matches more than one exact source document; use exact source fISN"
                )
        document_keys = self._document_closure(
            entities,
            {item["entity_key"] for item in direct_documents},
        )
        selected = self._records_for_document_keys(entities, document_keys)
        selected.sort(key=lambda item: (item["entity_type"], item["entity_key"]))
        truncated = len(selected) > limit
        return {
            "document_number": number,
            "source_isn": normalized_isn,
            "lookup_basis": "source_fISN" if normalized_isn is not None else "document_number",
            "exact_document_keys": sorted(document_keys),
            "amount_only_link_used": False,
            "ambiguous_lookup_rejected": False,
            "records": selected[:limit],
            "truncated": truncated,
        }

    @staticmethod
    def _document_closure(
        entities: Sequence[dict[str, Any]],
        seed_keys: set[str],
    ) -> set[str]:
        document_keys = set(seed_keys)
        changed = True
        while changed:
            changed = False
            for item in entities:
                if item["entity_type"] != "document":
                    continue
                entity_key = item["entity_key"]
                base_key = item["payload"].get("base_document_key")
                if entity_key in document_keys and base_key and base_key not in document_keys:
                    document_keys.add(base_key)
                    changed = True
                if base_key in document_keys and entity_key not in document_keys:
                    document_keys.add(entity_key)
                    changed = True
        return document_keys

    @staticmethod
    def _balance_dimension(payload: Mapping[str, Any]) -> tuple[str, int, str, str, str]:
        return (
            str(payload["source_account"]),
            int(payload["source_partner_id"]),
            str(payload["analytic1"]),
            str(payload["analytic2"]),
            str(payload["currency"]),
        )

    @staticmethod
    def _journal_dimensions_in_order(
        payload: Mapping[str, Any],
    ) -> tuple[
        tuple[str, int, str, str, str],
        tuple[str, int, str, str, str],
    ]:
        return (
            (
                str(payload["debit_account"]),
                int(payload["debit_partner_id"]),
                str(payload["debit_analytic1"]),
                str(payload["debit_analytic2"]),
                str(payload.get("debit_currency", payload["currency"])),
            ),
            (
                str(payload["credit_account"]),
                int(payload["credit_partner_id"]),
                str(payload["credit_analytic1"]),
                str(payload["credit_analytic2"]),
                str(payload.get("credit_currency", payload["currency"])),
            ),
        )

    @staticmethod
    def _journal_dimensions(payload: Mapping[str, Any]) -> frozenset[tuple[str, int, str, str, str]]:
        return frozenset(MirrorRepository._journal_dimensions_in_order(payload))

    @staticmethod
    def _is_positive_payable(payload: Mapping[str, Any]) -> bool:
        try:
            amount_owed = Decimal(str(payload.get("amount_owed", "0")))
        except (InvalidOperation, ValueError):
            return False
        return payload.get("payable_candidate") is True and amount_owed > 0

    @staticmethod
    def _records_for_document_keys(
        entities: Sequence[dict[str, Any]],
        document_keys: set[str],
        *,
        extra_partner_keys: set[str] | None = None,
        extra_entity_keys: set[str] | None = None,
        allowed_journal_dimensions: set[tuple[str, int, str, str, str]] | None = None,
    ) -> list[dict[str, Any]]:
        journals = [
            item
            for item in entities
            if item["entity_type"] == "journal"
            and item["payload"].get("document_key") in document_keys
            and (
                allowed_journal_dimensions is None
                or not MirrorRepository._journal_dimensions(item["payload"]).isdisjoint(
                    allowed_journal_dimensions
                )
            )
        ]
        partner_keys = {
            item["payload"].get("partner_key")
            for item in entities
            if item["entity_type"] == "document" and item["entity_key"] in document_keys
        } - {None}
        partner_keys |= {
            partner_key
            for journal in journals
            for partner_key in journal["payload"].get("partner_keys", [])
            if partner_key is not None
        }
        partner_keys |= extra_partner_keys or set()
        journal_dimensions = {
            dimension
            for journal in journals
            for dimension in MirrorRepository._journal_dimensions(journal["payload"])
        }
        item_keys = {
            item["payload"].get("item_key")
            for item in entities
            if item["payload"].get("document_key") in document_keys
        } - {None}
        unit_keys = {
            item["payload"].get("unit_key")
            for item in entities
            if item["entity_key"] in item_keys and item["entity_type"] in {"material", "service"}
        } - {None}
        warehouse_keys = {
            item["payload"].get("warehouse_key")
            for item in entities
            if item["payload"].get("document_key") in document_keys
        } - {None}
        party_keys = {
            item["payload"].get("party_key")
            for item in entities
            if item["payload"].get("document_key") in document_keys
        } - {None}
        selected = []
        for item in entities:
            payload = item["payload"]
            linked_to_document = payload.get("document_key") in document_keys
            if item["entity_type"] == "journal" and allowed_journal_dimensions is not None:
                linked_to_document = not MirrorRepository._journal_dimensions(payload).isdisjoint(
                    allowed_journal_dimensions
                )
            if (
                item["entity_key"] in document_keys
                or item["entity_key"] in (extra_entity_keys or set())
                or linked_to_document
                or (item["entity_type"] == "partner" and payload.get("partner_key") in partner_keys)
                or (
                    item["entity_type"] == "supplier_balance"
                    and MirrorRepository._is_positive_payable(payload)
                    and MirrorRepository._balance_dimension(payload) in journal_dimensions
                )
                or (item["entity_type"] in {"material", "service"} and item["entity_key"] in item_keys)
                or (item["entity_type"] == "unit" and item["entity_key"] in unit_keys)
                or (item["entity_type"] == "warehouse" and item["entity_key"] in warehouse_keys)
                or (item["entity_type"] == "party" and item["entity_key"] in party_keys)
            ):
                selected.append(item)
        return selected

    def supplier_balances(self, profile_id: str, *, partner_key: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ContractError("Armsoft supplier result limit is outside the bounded contract")
        balances = self.current_entities(profile_id, "supplier_balance")
        partners = {
            item["entity_key"]: item
            for item in self.current_entities(profile_id, "partner")
        }
        payable_balances = []
        for item in balances:
            payload = item["payload"]
            if (
                self._is_positive_payable(payload)
                and payload.get("partner_key") is not None
                and (partner_key is None or payload.get("partner_key") == partner_key)
            ):
                payable_balances.append(item)
        result = []
        for item in payable_balances[:limit]:
            enriched = dict(item)
            partner = partners.get(item["payload"].get("partner_key"))
            enriched["partner"] = partner["payload"] if partner else None
            enriched["partner_content_sha256"] = partner["content_sha256"] if partner else None
            result.append(enriched)
        return result

    def trace_supplier(
        self,
        profile_id: str,
        partner_key: str,
        *,
        balance_key: str | None = None,
        limit: int = 200,
    ) -> dict[str, Any]:
        if not isinstance(partner_key, str) or not SAFE_ID.fullmatch(partner_key):
            raise ContractError("Armsoft supplier identity is invalid")
        if balance_key is not None and (
            not isinstance(balance_key, str) or not SAFE_ID.fullmatch(balance_key)
        ):
            raise ContractError("Armsoft payable balance identity is invalid")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ContractError("Armsoft supplier trace limit is outside the bounded contract")
        entities = self.current_entities(profile_id)
        selected_balance = None
        if balance_key is not None:
            selected_balance = next(
                (
                    item
                    for item in entities
                    if item["entity_type"] == "supplier_balance"
                    and item["entity_key"] == balance_key
                    and item["payload"].get("partner_key") == partner_key
                    and self._is_positive_payable(item["payload"])
                ),
                None,
            )
            if selected_balance is None:
                raise ContractError("Armsoft payable balance is outside the supplier trace")
        balance_dimension = (
            self._balance_dimension(selected_balance["payload"])
            if selected_balance is not None
            else None
        )
        journal_document_keys = {
            item["payload"].get("document_key")
            for item in entities
            if item["entity_type"] == "journal"
            and (
                item["payload"].get("partner_key") == partner_key
                or partner_key in item["payload"].get("partner_keys", [])
            )
            and (
                balance_dimension is None
                or balance_dimension in self._journal_dimensions(item["payload"])
            )
        } - {None}
        partner_document_keys = set()
        if balance_key is None:
            partner_document_keys = {
                item["entity_key"]
                for item in entities
                if item["entity_type"] == "document"
                and item["payload"].get("partner_key") == partner_key
            }
        document_keys = self._document_closure(
            entities,
            journal_document_keys | partner_document_keys,
        )
        selected = self._records_for_document_keys(
            entities,
            document_keys,
            extra_partner_keys={partner_key},
            extra_entity_keys={balance_key} if balance_key is not None else None,
            allowed_journal_dimensions={balance_dimension} if balance_dimension is not None else None,
        )
        selected_journals = [item for item in selected if item["entity_type"] == "journal"]
        dimension_net = None
        dimension_opening_balance = None
        dimension_calculated_amount_owed = None
        dimension_reconciled = None
        if selected_balance is not None and balance_dimension is not None:
            dimension_net = Decimal("0")
            for journal in selected_journals:
                amount = Decimal(str(journal["payload"]["amount"]))
                debit_dimension, credit_dimension = tuple(
                    self._journal_dimensions_in_order(journal["payload"])
                )
                if debit_dimension == balance_dimension:
                    dimension_net -= amount
                if credit_dimension == balance_dimension:
                    dimension_net += amount
            dimension_opening_balance = Decimal(
                str(selected_balance["payload"]["opening_balance"])
            )
            dimension_calculated_amount_owed = dimension_net - dimension_opening_balance
            expected = Decimal(str(selected_balance["payload"]["amount_owed"]))
            dimension_reconciled = dimension_calculated_amount_owed == expected
        selected.sort(key=lambda item: (item["entity_type"], item["entity_key"]))
        return {
            "partner_key": partner_key,
            "balance_key": balance_key,
            "document_keys": sorted(document_keys),
            "records": selected[:limit],
            "truncated": len(selected) > limit,
            "amount_only_link_used": False,
            "trace_basis": (
                "account_partner_analytic_currency_dimension"
                if balance_dimension is not None
                else "supplier_identity"
            ),
            "open_item_allocation_claimed": False,
            "dimension_journal_net": format(dimension_net, "f") if dimension_net is not None else None,
            "dimension_opening_balance": (
                format(dimension_opening_balance, "f")
                if dimension_opening_balance is not None
                else None
            ),
            "dimension_calculated_amount_owed": (
                format(dimension_calculated_amount_owed, "f")
                if dimension_calculated_amount_owed is not None
                else None
            ),
            "dimension_reconciled": dimension_reconciled,
        }

    def reconciliations(self, run_id: str) -> list[dict[str, Any]]:
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM reconciliations WHERE run_id=? ORDER BY gate", (run_id,)
            ).fetchall()
        return [
            {
                "gate": row["gate"],
                "source_value": row["source_value"],
                "mirror_value": row["mirror_value"],
                "passed": bool(row["passed"]),
                "detail": json.loads(row["detail_json"]),
            }
            for row in rows
        ]

    def unmapped_records(self, profile_id: str, *, limit: int = 200) -> dict[str, Any]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ContractError("Armsoft unmapped result limit is outside the bounded contract")
        with self._lock, self._connect() as connection:
            latest = connection.execute(
                "SELECT * FROM sync_runs WHERE profile_id=? ORDER BY started_at DESC, rowid DESC LIMIT 1",
                (profile_id,),
            ).fetchone()
            latest_request = connection.execute(
                """
                SELECT request_id, state, run_id, attempt_count, max_attempts,
                       requested_at, finished_at, failure_code
                FROM sync_requests WHERE profile_id=?
                ORDER BY requested_at DESC, rowid DESC LIMIT 1
                """,
                (profile_id,),
            ).fetchone()
            if latest is None:
                return {
                    "run_id": None,
                    "run_failure": None,
                    "latest_sync_request": dict(latest_request) if latest_request else None,
                    "issues": [],
                    "issue_count": 0,
                    "inventory": [],
                    "inventory_count": 0,
                    "populated_inventory_count": 0,
                    "inventory_truncated": False,
                    "truncated": False,
                }
            issues = connection.execute(
                """
                SELECT idf.* FROM issue_occurrences io
                JOIN issue_definitions idf ON idf.fingerprint=io.fingerprint
                WHERE io.run_id=? ORDER BY idf.severity DESC, idf.source_table, idf.source_identity, idf.rule_code
                LIMIT ?
                """,
                (latest["run_id"], limit + 1),
            ).fetchall()
            issue_count = connection.execute(
                "SELECT COUNT(*) FROM issue_occurrences WHERE run_id=?",
                (latest["run_id"],),
            ).fetchone()[0]
            inventory = connection.execute(
                """
                SELECT * FROM inventory_observations
                WHERE run_id=? ORDER BY source_table LIMIT 501
                """,
                (latest["run_id"],),
            ).fetchall()
            inventory_counts = connection.execute(
                """
                SELECT COUNT(*) AS total,
                       COALESCE(SUM(CASE WHEN source_row_count>0 THEN 1 ELSE 0 END), 0) AS populated
                FROM inventory_observations WHERE run_id=?
                """,
                (latest["run_id"],),
            ).fetchone()
        issue_values = [
            {
                "fingerprint": row["fingerprint"],
                "table": row["source_table"],
                "source_identity": row["source_identity"],
                "rule_code": row["rule_code"],
                "severity": row["severity"],
                "field": row["field_name"],
                "message": row["message"],
                "expected": row["expected"],
                "evidence": json.loads(row["evidence_json"]),
            }
            for row in issues[:limit]
        ]
        inventory_truncated = len(inventory) > 500
        inventory_values = [dict(row) for row in inventory[:500]]
        run_failure = None
        if latest["state"] in {"failed", "quarantined"}:
            run_failure = {
                "run_id": latest["run_id"],
                "state": latest["state"],
                "failure_code": latest["failure_code"],
                "failure_message": latest["failure_message"],
            }
        return {
            "run_id": latest["run_id"],
            "run_failure": run_failure,
            "latest_sync_request": dict(latest_request) if latest_request else None,
            "issues": issue_values,
            "issue_count": int(issue_count),
            "inventory": inventory_values,
            "inventory_count": int(inventory_counts["total"]),
            "populated_inventory_count": int(inventory_counts["populated"]),
            "inventory_truncated": inventory_truncated,
            "truncated": int(issue_count) > limit or inventory_truncated,
        }

    @staticmethod
    def _validate_sync_request_identity(profile_id: str, actor: str, idempotency_key: str) -> None:
        for value in (profile_id, actor, idempotency_key):
            if not isinstance(value, str) or not SAFE_ID.fullmatch(value):
                raise ContractError("Armsoft sync request identity is invalid")

    @staticmethod
    def _enqueue_sync(
        connection: sqlite3.Connection,
        profile_id: str,
        actor: str,
        idempotency_key: str,
    ) -> tuple[str, bool]:
        request_id = f"request-{uuid.uuid4().hex}"
        cursor = connection.execute(
            """
            INSERT OR IGNORE INTO sync_requests(
                request_id, profile_id, actor, idempotency_key, requested_at, state
            ) VALUES (?, ?, ?, ?, ?, 'queued')
            """,
            (request_id, profile_id, actor, idempotency_key, utc_now()),
        )
        created = cursor.rowcount == 1
        row = connection.execute(
            "SELECT request_id FROM sync_requests WHERE profile_id=? AND idempotency_key=?",
            (profile_id, idempotency_key),
        ).fetchone()
        if row is None:
            raise SourceError("Armsoft sync request could not be queued")
        return str(row["request_id"]), created

    def enqueue_sync(self, profile_id: str, actor: str, idempotency_key: str) -> tuple[str, bool]:
        self._validate_sync_request_identity(profile_id, actor, idempotency_key)
        with self._lock, self._connect() as connection:
            return self._enqueue_sync(connection, profile_id, actor, idempotency_key)

    def sync_request(self, request_id: str, *, profile_id: str) -> dict[str, Any] | None:
        if not isinstance(request_id, str) or not SAFE_ID.fullmatch(request_id):
            raise ContractError("Armsoft sync request identity is invalid")
        if not isinstance(profile_id, str) or not SAFE_ID.fullmatch(profile_id):
            raise ContractError("Armsoft sync profile identity is invalid")
        with self._lock, self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM sync_requests WHERE request_id=? AND profile_id=?",
                (request_id, profile_id),
            ).fetchone()
        return dict(row) if row is not None else None

    def enqueue_sync_audited(
        self,
        *,
        profile_id: str,
        actor: str,
        idempotency_key: str,
        action: str,
        request_sha256: str,
    ) -> tuple[str, bool]:
        """Atomically persist an explicit sync request and its value-free audit event."""

        self._validate_sync_request_identity(profile_id, actor, idempotency_key)
        self._validate_audit(
            profile_id=profile_id,
            actor=actor,
            action=action,
            outcome="allowed",
            request_sha256=request_sha256,
            result_ids=(),
            reason_code=None,
        )
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            request_id, created = self._enqueue_sync(
                connection, profile_id, actor, idempotency_key
            )
            self._insert_audit(
                connection,
                profile_id=profile_id,
                actor=actor,
                action=action,
                outcome="allowed",
                request_sha256=request_sha256,
                result_ids=(request_id,),
                reason_code=None if created else "IDEMPOTENT_REPLAY",
            )
        return request_id, created

    def claim_sync_request(
        self,
        profile_id: str,
        *,
        lease_seconds: int = 300,
    ) -> dict[str, Any] | None:
        if not isinstance(profile_id, str) or not SAFE_ID.fullmatch(profile_id):
            raise ContractError("Armsoft sync profile identity is invalid")
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int) or not 30 <= lease_seconds <= 3600:
            raise ContractError("Armsoft sync request lease is invalid")
        now = utc_now()
        expires = (
            dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=lease_seconds)
        ).isoformat(timespec="seconds").replace("+00:00", "Z")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """
                UPDATE sync_requests
                SET state='queued', claimed_at=NULL, lease_expires_at=NULL,
                    failure_code='LEASE_EXPIRED_RETRY'
                WHERE profile_id=? AND state='running' AND lease_expires_at<=?
                  AND attempt_count<max_attempts
                """,
                (profile_id, now),
            )
            connection.execute(
                """
                UPDATE sync_requests
                SET state='failed', finished_at=?, lease_expires_at=NULL,
                    failure_code='LEASE_EXPIRED_ATTEMPTS_EXHAUSTED'
                WHERE profile_id=? AND state='running' AND lease_expires_at<=?
                  AND attempt_count>=max_attempts
                """,
                (now, profile_id, now),
            )
            active = connection.execute(
                """
                SELECT 1 FROM sync_requests
                WHERE profile_id=? AND state='running' AND lease_expires_at>?
                LIMIT 1
                """,
                (profile_id, now),
            ).fetchone()
            if active is not None:
                return None
            row = connection.execute(
                """
                SELECT * FROM sync_requests
                WHERE profile_id=? AND state='queued' AND attempt_count<max_attempts
                ORDER BY requested_at, request_id LIMIT 1
                """,
                (profile_id,),
            ).fetchone()
            if row is None:
                return None
            updated = connection.execute(
                """
                UPDATE sync_requests
                SET state='running', attempt_count=attempt_count+1,
                    claimed_at=?, lease_expires_at=?, failure_code=NULL
                WHERE request_id=? AND state='queued'
                """,
                (now, expires, row["request_id"]),
            )
            if updated.rowcount != 1:
                raise SourceError("Armsoft sync request could not be claimed atomically")
            claimed = connection.execute(
                "SELECT * FROM sync_requests WHERE request_id=?",
                (row["request_id"],),
            ).fetchone()
        return dict(claimed) if claimed is not None else None

    def renew_sync_request_lease(
        self,
        request_id: str,
        *,
        profile_id: str,
        request_attempt: int,
        lease_seconds: int = 300,
    ) -> dict[str, Any]:
        for value in (request_id, profile_id):
            if not isinstance(value, str) or not SAFE_ID.fullmatch(value):
                raise ContractError("Armsoft sync lease identity is invalid")
        if (
            isinstance(request_attempt, bool)
            or not isinstance(request_attempt, int)
            or not 1 <= request_attempt <= 10
            or isinstance(lease_seconds, bool)
            or not isinstance(lease_seconds, int)
            or not 30 <= lease_seconds <= 3600
        ):
            raise ContractError("Armsoft sync lease renewal is invalid")
        now = utc_now()
        expires = (
            dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=lease_seconds)
        ).isoformat(timespec="seconds").replace("+00:00", "Z")
        with self._lock, self._connect() as connection:
            updated = connection.execute(
                """
                UPDATE sync_requests SET lease_expires_at=?
                WHERE request_id=? AND profile_id=? AND state='running'
                  AND attempt_count=? AND lease_expires_at>?
                """,
                (expires, request_id, profile_id, request_attempt, now),
            )
            if updated.rowcount != 1:
                raise SourceError("Armsoft sync request lease is no longer renewable")
            row = connection.execute(
                "SELECT * FROM sync_requests WHERE request_id=? AND profile_id=?",
                (request_id, profile_id),
            ).fetchone()
        if row is None:
            raise SourceError("Armsoft renewed sync request disappeared")
        return dict(row)

    def finish_sync_request(
        self,
        request_id: str,
        *,
        request_attempt: int,
        run_id: str | None,
        state: str,
        failure_code: str | None = None,
        retryable: bool = False,
    ) -> dict[str, Any]:
        if not isinstance(request_id, str) or not SAFE_ID.fullmatch(request_id):
            raise ContractError("Armsoft sync request identity is invalid")
        if (
            isinstance(request_attempt, bool)
            or not isinstance(request_attempt, int)
            or not 1 <= request_attempt <= 10
        ):
            raise ContractError("Armsoft sync request attempt identity is invalid")
        if state not in {"published", "quarantined", "failed"}:
            raise ContractError("Armsoft sync request terminal state is invalid")
        if run_id is not None and (not isinstance(run_id, str) or not SAFE_ID.fullmatch(run_id)):
            raise ContractError("Armsoft sync run identity is invalid")
        if failure_code is not None and not SAFE_ID.fullmatch(failure_code):
            raise ContractError("Armsoft sync request failure code is invalid")
        now = utc_now()
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """
                SELECT * FROM sync_requests
                WHERE request_id=? AND state='running' AND attempt_count=?
                  AND lease_expires_at>?
                """,
                (request_id, request_attempt, now),
            ).fetchone()
            if row is None:
                raise SourceError("Armsoft sync request is not actively leased")
            if run_id is not None:
                run = connection.execute(
                    "SELECT profile_id FROM sync_runs WHERE run_id=?",
                    (run_id,),
                ).fetchone()
                if run is None or run["profile_id"] != row["profile_id"]:
                    raise ContractError("Armsoft sync request cannot bind a run from another profile")
            final_state = state
            finished_at = now
            if state == "failed" and retryable and row["attempt_count"] < row["max_attempts"]:
                final_state = "queued"
                finished_at = None
            completion = connection.execute(
                """
                UPDATE sync_requests
                SET state=?, run_id=COALESCE(?, run_id), lease_expires_at=NULL,
                    finished_at=?, failure_code=?
                WHERE request_id=? AND state='running' AND attempt_count=?
                  AND lease_expires_at>?
                """,
                (
                    final_state,
                    run_id,
                    finished_at,
                    failure_code,
                    request_id,
                    request_attempt,
                    now,
                ),
            )
            if completion.rowcount != 1:
                raise SourceError("Armsoft sync request lease changed before completion")
            updated = connection.execute(
                "SELECT * FROM sync_requests WHERE request_id=?",
                (request_id,),
            ).fetchone()
        if updated is None:
            raise SourceError("Armsoft sync request completion disappeared")
        return dict(updated)

    @staticmethod
    def _validate_audit(
        *,
        profile_id: str,
        actor: str,
        action: str,
        outcome: str,
        request_sha256: str,
        result_ids: Sequence[str] = (),
        reason_code: str | None = None,
    ) -> None:
        for value in (profile_id, actor, action, outcome):
            if not isinstance(value, str) or not SAFE_ID.fullmatch(value):
                raise ContractError("Armsoft audit identity is invalid")
        if not re.fullmatch(r"[0-9a-f]{64}", request_sha256):
            raise ContractError("Armsoft audit request digest is invalid")
        if reason_code is not None and not SAFE_ID.fullmatch(reason_code):
            raise ContractError("Armsoft audit reason is invalid")
        if len(result_ids) > 100 or any(not isinstance(value, str) or not SAFE_ID.fullmatch(value) for value in result_ids):
            raise ContractError("Armsoft audit result identities are invalid")

    @staticmethod
    def _insert_audit(
        connection: sqlite3.Connection,
        *,
        profile_id: str,
        actor: str,
        action: str,
        outcome: str,
        request_sha256: str,
        result_ids: Sequence[str],
        reason_code: str | None,
    ) -> None:
        connection.execute(
            """
            INSERT INTO audit_events(
                event_id, occurred_at, profile_id, actor, action, outcome,
                request_sha256, result_ids_json, reason_code
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"audit-{uuid.uuid4().hex}",
                utc_now(),
                profile_id,
                actor,
                action,
                outcome,
                request_sha256,
                canonical_json(list(result_ids)),
                reason_code,
            ),
        )

    def audit(
        self,
        *,
        profile_id: str,
        actor: str,
        action: str,
        outcome: str,
        request_sha256: str,
        result_ids: Sequence[str] = (),
        reason_code: str | None = None,
    ) -> None:
        self._validate_audit(
            profile_id=profile_id,
            actor=actor,
            action=action,
            outcome=outcome,
            request_sha256=request_sha256,
            result_ids=result_ids,
            reason_code=reason_code,
        )
        with self._lock, self._connect() as connection:
            self._insert_audit(
                connection,
                profile_id=profile_id,
                actor=actor,
                action=action,
                outcome=outcome,
                request_sha256=request_sha256,
                result_ids=result_ids,
                reason_code=reason_code,
            )

    def source_mode_request(
        self,
        profile_id: str,
        *,
        request_id: str | None = None,
    ) -> dict[str, Any] | None:
        """Return one immutable mode-selection request from the value-safe audit ledger."""

        if not isinstance(profile_id, str) or not SAFE_ID.fullmatch(profile_id):
            raise ContractError("Armsoft source-mode profile identity is invalid")
        if request_id is not None and (
            not isinstance(request_id, str) or not SAFE_ID.fullmatch(request_id)
        ):
            raise ContractError("Armsoft source-mode request identity is invalid")
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """
                SELECT occurred_at, request_sha256, result_ids_json
                FROM audit_events
                WHERE profile_id=?
                  AND action='a1.armsoft.request_source_mode'
                  AND outcome='allowed'
                ORDER BY occurred_at DESC, rowid DESC
                LIMIT 1000
                """,
                (profile_id,),
            ).fetchall()
        for row in rows:
            try:
                result_ids = json.loads(str(row["result_ids_json"]))
            except (TypeError, json.JSONDecodeError):
                continue
            if (
                not isinstance(result_ids, list)
                or len(result_ids) != 2
                or not all(isinstance(value, str) for value in result_ids)
                or not result_ids[1].startswith("mode:")
            ):
                continue
            observed_request_id = result_ids[0]
            requested_mode = result_ids[1][len("mode:") :]
            if (
                not SAFE_ID.fullmatch(observed_request_id)
                or not SAFE_ID.fullmatch(requested_mode)
                or (request_id is not None and observed_request_id != request_id)
            ):
                continue
            return {
                "request_id": observed_request_id,
                "requested_mode": requested_mode,
                "requested_at": str(row["occurred_at"]),
                "request_sha256": str(row["request_sha256"]),
                "activation_performed": False,
            }
        return None

    def result_for_run(self, run_id: str, *, idempotent: bool = False) -> SyncResult:
        with self._lock, self._connect() as connection:
            run = connection.execute("SELECT * FROM sync_runs WHERE run_id=?", (run_id,)).fetchone()
            if run is None:
                raise SourceError("Armsoft sync run does not exist")
            raw_added = connection.execute(
                "SELECT COUNT(*) AS c FROM raw_versions WHERE first_run_id=?", (run_id,)
            ).fetchone()["c"]
            entity_added = connection.execute(
                "SELECT COUNT(*) AS c FROM entity_versions WHERE first_run_id=?", (run_id,)
            ).fetchone()["c"]
            issues = connection.execute(
                """
                SELECT COUNT(*) AS c,
                       SUM(CASE WHEN idf.severity='blocking' THEN 1 ELSE 0 END) AS blocking
                FROM issue_occurrences io JOIN issue_definitions idf ON idf.fingerprint=io.fingerprint
                WHERE io.run_id=?
                """,
                (run_id,),
            ).fetchone()
            reconciliation = connection.execute(
                "SELECT COUNT(*) AS c, MIN(passed) AS all_passed FROM reconciliations WHERE run_id=?",
                (run_id,),
            ).fetchone()
        return SyncResult(
            run_id=run_id,
            state=str(run["state"]),
            published=run["state"] == "published",
            idempotent=idempotent,
            raw_versions_added=int(raw_added),
            entity_versions_added=int(entity_added),
            issue_count=int(issues["c"] or 0),
            blocking_issue_count=int(issues["blocking"] or 0),
            reconciliation_passed=bool(reconciliation["c"] and reconciliation["all_passed"]),
        )
