#!/usr/bin/env python3
"""Serve a loopback-only, resumable Armenian H2 review assistant."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import json
import os
import secrets
import sqlite3
import stat
import sys
import threading
import urllib.parse
import webbrowser
from http import HTTPStatus, cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import build_translation_h2_packet as packet_builder  # noqa: E402

STATIC_ROOT = ROOT / "tools/translation_h2_reviewer"
DEFAULT_PORT = 8765
MAX_REQUEST_BYTES = 64 * 1024
MAX_RESPONSE_BYTES = 1024 * 1024
MAX_SEARCH_LENGTH = 200
SESSION_COOKIE = "A1H2SESSION"
SCHEMA_VERSION = "1"
APPLICATION_ID = 0x41314832


class ReviewAssistantError(ValueError):
    """Raised when reviewer state or a request violates the review contract."""


class ReviewConflictError(ReviewAssistantError):
    """Raised when optimistic review-state concurrency fails."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ReviewAssistantError(message)


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _canonical_bytes(value: Any) -> bytes:
    return packet_builder.canonical_bytes(value)


def _sha256_json(value: Any) -> str:
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _owner_directory(path: Path) -> Path:
    candidate = path.expanduser().absolute()
    if not candidate.exists():
        candidate.mkdir(parents=True, mode=0o700)
        os.chmod(candidate, 0o700)
    metadata = os.lstat(candidate)
    _require(
        stat.S_ISDIR(metadata.st_mode)
        and not stat.S_ISLNK(metadata.st_mode)
        and metadata.st_uid == os.getuid()
        and not stat.S_IMODE(metadata.st_mode) & 0o077,
        "review assistant directory must be owner-only (0700)",
    )
    return candidate


def _integer(value: Any, *, field: str, minimum: int = 0, maximum: int = 2_147_483_647) -> int:
    _require(isinstance(value, int) and not isinstance(value, bool), f"{field} must be an integer")
    _require(minimum <= value <= maximum, f"{field} is outside the accepted range")
    return value


class ReviewStore:
    """Owner-only SQLite state with packet binding and hash-chained audit events."""

    _SCHEMA = """
        CREATE TABLE metadata (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        ) WITHOUT ROWID;
        CREATE TABLE review_decision (
            decision_id TEXT PRIMARY KEY,
            decision TEXT NOT NULL CHECK (decision IN ('APPROVE', 'CORRECT', 'REJECT')),
            corrected_armenian TEXT NOT NULL,
            corrected_plural_0 TEXT NOT NULL,
            corrected_plural_1 TEXT NOT NULL,
            reviewer_note TEXT NOT NULL,
            static_row_sha256 TEXT NOT NULL CHECK (length(static_row_sha256) = 64),
            occurrence_count INTEGER NOT NULL CHECK (occurrence_count > 0),
            reviewed_at TEXT NOT NULL,
            revision INTEGER NOT NULL UNIQUE CHECK (revision > 0)
        );
        CREATE TABLE audit_event (
            revision INTEGER PRIMARY KEY CHECK (revision > 0),
            event_type TEXT NOT NULL CHECK (event_type IN ('DECISION', 'CLEAR', 'EXPORT')),
            decision_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            payload_sha256 TEXT NOT NULL CHECK (length(payload_sha256) = 64),
            previous_event_sha256 TEXT NOT NULL,
            event_sha256 TEXT NOT NULL UNIQUE CHECK (length(event_sha256) = 64)
        ) WITHOUT ROWID;
        CREATE TRIGGER audit_event_no_update
        BEFORE UPDATE ON audit_event BEGIN
            SELECT RAISE(ABORT, 'audit events are immutable');
        END;
        CREATE TRIGGER audit_event_no_delete
        BEFORE DELETE ON audit_event BEGIN
            SELECT RAISE(ABORT, 'audit events are immutable');
        END;
    """

    def __init__(self, path: Path, packet: dict[str, Any]):
        self.path = path.expanduser().absolute()
        self.packet = packet
        self.decisions = {item["decision_id"]: item for item in packet["inventory"]["decisions"]}
        _require(len(self.decisions) == packet["manifest"]["decision_count"], "review packet decisions are duplicated")
        _owner_directory(self.path.parent)
        if not self.path.exists():
            self._initialize()
        self._validate_file_boundary()
        self.validate_integrity()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA trusted_schema = OFF")
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def _initialize(self) -> None:
        old_umask = os.umask(0o077)
        try:
            connection = sqlite3.connect(self.path)
            try:
                connection.execute("PRAGMA journal_mode = DELETE")
                connection.execute("PRAGMA synchronous = FULL")
                connection.execute(f"PRAGMA application_id = {APPLICATION_ID}")
                connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
                connection.executescript(self._SCHEMA)
                metadata = {
                    "schema_version": SCHEMA_VERSION,
                    "graph_sha256": self.packet["manifest"]["graph_sha256"],
                    "packet_set_sha256": self.packet["manifest"]["packet_set_sha256"],
                    "base_workbook_sha256": self.packet["manifest"]["base_workbook_sha256"],
                    "decision_count": str(self.packet["manifest"]["decision_count"]),
                    "occurrence_count": str(self.packet["manifest"]["occurrence_count"]),
                    "revision": "0",
                    "last_decision_id": "",
                    "last_event_sha256": "",
                    "created_at": _utc_now(),
                    "updated_at": _utc_now(),
                }
                connection.executemany("INSERT INTO metadata(key, value) VALUES (?, ?)", metadata.items())
                connection.commit()
            finally:
                connection.close()
            os.chmod(self.path, 0o600)
        finally:
            os.umask(old_umask)

    def _validate_file_boundary(self) -> None:
        metadata = os.lstat(self.path)
        _require(
            stat.S_ISREG(metadata.st_mode)
            and not stat.S_ISLNK(metadata.st_mode)
            and metadata.st_uid == os.getuid()
            and stat.S_IMODE(metadata.st_mode) == 0o600,
            "review assistant database must be an owner-only regular file (0600)",
        )

    @staticmethod
    def _metadata(connection: sqlite3.Connection) -> dict[str, str]:
        return {row["key"]: row["value"] for row in connection.execute("SELECT key, value FROM metadata")}

    def validate_integrity(self) -> dict[str, Any]:
        self._validate_file_boundary()
        connection = self._connect()
        try:
            quick_check = connection.execute("PRAGMA quick_check").fetchone()[0]
            _require(quick_check == "ok", "review assistant SQLite integrity check failed")
            application_id = connection.execute("PRAGMA application_id").fetchone()[0]
            user_version = connection.execute("PRAGMA user_version").fetchone()[0]
            _require(application_id == APPLICATION_ID and str(user_version) == SCHEMA_VERSION, "review database identity drifted")
            objects = {
                (row["type"], row["name"])
                for row in connection.execute(
                    "SELECT type, name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type, name"
                )
            }
            _require(
                objects
                == {
                    ("table", "metadata"),
                    ("table", "review_decision"),
                    ("table", "audit_event"),
                    ("trigger", "audit_event_no_update"),
                    ("trigger", "audit_event_no_delete"),
                },
                "review database schema inventory drifted",
            )
            metadata = self._metadata(connection)
            expected_metadata = {
                "schema_version",
                "graph_sha256",
                "packet_set_sha256",
                "base_workbook_sha256",
                "decision_count",
                "occurrence_count",
                "revision",
                "last_decision_id",
                "last_event_sha256",
                "created_at",
                "updated_at",
            }
            _require(set(metadata) == expected_metadata, "review database metadata fields drifted")
            manifest = self.packet["manifest"]
            _require(
                metadata["schema_version"] == SCHEMA_VERSION
                and metadata["graph_sha256"] == manifest["graph_sha256"]
                and metadata["packet_set_sha256"] == manifest["packet_set_sha256"]
                and metadata["base_workbook_sha256"] == manifest["base_workbook_sha256"]
                and metadata["decision_count"] == str(manifest["decision_count"])
                and metadata["occurrence_count"] == str(manifest["occurrence_count"]),
                "review database is bound to a different H2 packet",
            )
            revision = int(metadata["revision"])
            decision_revisions: set[int] = set()
            decision_payloads: dict[str, str] = {}
            for row in connection.execute("SELECT * FROM review_decision ORDER BY decision_id"):
                expected = self.decisions.get(row["decision_id"])
                _require(expected is not None, "review database contains an unknown decision")
                _require(
                    row["static_row_sha256"] == expected["static_row_sha256"]
                    and row["occurrence_count"] == expected["occurrence_count"],
                    "review database decision binding drifted",
                )
                packet_builder.validate_decision_input(
                    expected,
                    decision=row["decision"],
                    corrected_armenian=row["corrected_armenian"],
                    corrected_plural_0=row["corrected_plural_0"],
                    corrected_plural_1=row["corrected_plural_1"],
                    reviewer_note=row["reviewer_note"],
                    location=f"stored decision {row['decision_id']}",
                )
                decision_revisions.add(row["revision"])
                decision_payloads[row["decision_id"]] = _sha256_json(
                    {
                        "values": {
                            field: row[field]
                            for field in packet_builder.EDITABLE_FIELDS
                        },
                        "static_row_sha256": expected["static_row_sha256"],
                    }
                )

            previous = ""
            event_revisions: set[int] = set()
            latest_decision_events: dict[str, tuple[str, str]] = {}
            for event in connection.execute("SELECT * FROM audit_event ORDER BY revision"):
                identity = {
                    "revision": event["revision"],
                    "event_type": event["event_type"],
                    "decision_id": event["decision_id"],
                    "created_at": event["created_at"],
                    "payload_sha256": event["payload_sha256"],
                    "previous_event_sha256": event["previous_event_sha256"],
                }
                _require(event["previous_event_sha256"] == previous, "review audit hash chain is broken")
                _require(event["event_sha256"] == _sha256_json(identity), "review audit event hash is invalid")
                previous = event["event_sha256"]
                event_revisions.add(event["revision"])
                if event["decision_id"]:
                    latest_decision_events[event["decision_id"]] = (
                        event["event_type"],
                        event["payload_sha256"],
                    )
            _require(previous == metadata["last_event_sha256"], "review audit head differs from metadata")
            _require(event_revisions == set(range(1, revision + 1)), "review audit revisions are not contiguous")
            _require(decision_revisions <= event_revisions, "review decision revision is outside the audit chain")
            for decision_id, (event_type, payload_sha256) in latest_decision_events.items():
                if decision_id in decision_payloads:
                    _require(
                        event_type == "DECISION"
                        and payload_sha256 == decision_payloads[decision_id],
                        "stored review decision differs from its latest audit event",
                    )
                else:
                    _require(event_type == "CLEAR", "review audit and current pending state differ")
            _require(
                set(decision_payloads) <= set(latest_decision_events),
                "stored review decision has no audit event",
            )
            return {"revision": revision, "decisions": len(decision_revisions), "events": len(event_revisions)}
        finally:
            connection.close()

    @staticmethod
    def _append_event(
        connection: sqlite3.Connection,
        *,
        revision: int,
        event_type: str,
        decision_id: str,
        payload: Any,
        previous_event_sha256: str,
    ) -> str:
        created_at = _utc_now()
        identity = {
            "revision": revision,
            "event_type": event_type,
            "decision_id": decision_id,
            "created_at": created_at,
            "payload_sha256": _sha256_json(payload),
            "previous_event_sha256": previous_event_sha256,
        }
        event_sha256 = _sha256_json(identity)
        connection.execute(
            """
            INSERT INTO audit_event(
                revision, event_type, decision_id, created_at, payload_sha256,
                previous_event_sha256, event_sha256
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                revision,
                event_type,
                decision_id,
                created_at,
                identity["payload_sha256"],
                previous_event_sha256,
                event_sha256,
            ),
        )
        return event_sha256

    @staticmethod
    def _update_metadata(
        connection: sqlite3.Connection,
        *,
        revision: int,
        decision_id: str,
        event_sha256: str,
    ) -> None:
        values = {
            "revision": str(revision),
            "last_decision_id": decision_id,
            "last_event_sha256": event_sha256,
            "updated_at": _utc_now(),
        }
        connection.executemany("UPDATE metadata SET value = ? WHERE key = ?", ((value, key) for key, value in values.items()))

    def save_decision(self, *, expected_revision: int, decision_id: str, values: dict[str, Any]) -> int:
        _integer(expected_revision, field="expected_revision")
        expected = self.decisions.get(decision_id)
        _require(expected is not None, "decision_id is outside the exact H2 packet")
        validated = packet_builder.validate_decision_input(expected, location=decision_id, **values)
        stored = {key: validated[key] for key in packet_builder.EDITABLE_FIELDS}
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            metadata = self._metadata(connection)
            current_revision = int(metadata["revision"])
            if current_revision != expected_revision:
                raise ReviewConflictError("review state changed; reload before saving")
            revision = current_revision + 1
            reviewed_at = _utc_now()
            connection.execute(
                """
                INSERT INTO review_decision(
                    decision_id, decision, corrected_armenian, corrected_plural_0,
                    corrected_plural_1, reviewer_note, static_row_sha256,
                    occurrence_count, reviewed_at, revision
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(decision_id) DO UPDATE SET
                    decision = excluded.decision,
                    corrected_armenian = excluded.corrected_armenian,
                    corrected_plural_0 = excluded.corrected_plural_0,
                    corrected_plural_1 = excluded.corrected_plural_1,
                    reviewer_note = excluded.reviewer_note,
                    static_row_sha256 = excluded.static_row_sha256,
                    occurrence_count = excluded.occurrence_count,
                    reviewed_at = excluded.reviewed_at,
                    revision = excluded.revision
                """,
                (
                    decision_id,
                    stored["decision"],
                    stored["corrected_armenian"],
                    stored["corrected_plural_0"],
                    stored["corrected_plural_1"],
                    stored["reviewer_note"],
                    expected["static_row_sha256"],
                    expected["occurrence_count"],
                    reviewed_at,
                    revision,
                ),
            )
            event_hash = self._append_event(
                connection,
                revision=revision,
                event_type="DECISION",
                decision_id=decision_id,
                payload={"values": stored, "static_row_sha256": expected["static_row_sha256"]},
                previous_event_sha256=metadata["last_event_sha256"],
            )
            self._update_metadata(connection, revision=revision, decision_id=decision_id, event_sha256=event_hash)
            connection.commit()
            return revision
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def clear_decision(self, *, expected_revision: int, decision_id: str) -> int:
        _integer(expected_revision, field="expected_revision")
        _require(decision_id in self.decisions, "decision_id is outside the exact H2 packet")
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            metadata = self._metadata(connection)
            current_revision = int(metadata["revision"])
            if current_revision != expected_revision:
                raise ReviewConflictError("review state changed; reload before clearing")
            existing = connection.execute(
                "SELECT decision, revision FROM review_decision WHERE decision_id = ?", (decision_id,)
            ).fetchone()
            _require(existing is not None, "decision is already pending")
            revision = current_revision + 1
            connection.execute("DELETE FROM review_decision WHERE decision_id = ?", (decision_id,))
            event_hash = self._append_event(
                connection,
                revision=revision,
                event_type="CLEAR",
                decision_id=decision_id,
                payload={"cleared_decision": existing["decision"], "cleared_revision": existing["revision"]},
                previous_event_sha256=metadata["last_event_sha256"],
            )
            self._update_metadata(connection, revision=revision, decision_id=decision_id, event_sha256=event_hash)
            connection.commit()
            return revision
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def record_export(self, *, expected_revision: int, path: Path, workbook_sha256: str) -> int:
        _integer(expected_revision, field="expected_revision")
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            metadata = self._metadata(connection)
            current_revision = int(metadata["revision"])
            if current_revision != expected_revision:
                raise ReviewConflictError("review state changed; reload before exporting")
            revision = current_revision + 1
            event_hash = self._append_event(
                connection,
                revision=revision,
                event_type="EXPORT",
                decision_id="",
                payload={"path": str(path), "workbook_sha256": workbook_sha256},
                previous_event_sha256=metadata["last_event_sha256"],
            )
            self._update_metadata(connection, revision=revision, decision_id="", event_sha256=event_hash)
            connection.commit()
            return revision
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def snapshot(self) -> dict[str, Any]:
        connection = self._connect()
        try:
            metadata = self._metadata(connection)
            decisions = {
                row["decision_id"]: {
                    key: row[key]
                    for key in (
                        "decision",
                        "corrected_armenian",
                        "corrected_plural_0",
                        "corrected_plural_1",
                        "reviewer_note",
                        "reviewed_at",
                        "revision",
                    )
                }
                for row in connection.execute("SELECT * FROM review_decision ORDER BY decision_id")
            }
            counts = {row["decision"]: row["count"] for row in connection.execute(
                "SELECT decision, count(*) AS count FROM review_decision GROUP BY decision"
            )}
            total = len(self.decisions)
            return {
                "revision": int(metadata["revision"]),
                "last_decision_id": metadata["last_decision_id"],
                "decisions": decisions,
                "stats": {
                    "total": total,
                    "pending": total - len(decisions),
                    "approved": counts.get("APPROVE", 0),
                    "corrected": counts.get("CORRECT", 0),
                    "rejected": counts.get("REJECT", 0),
                },
            }
        finally:
            connection.close()


class ReviewApplication:
    """Packet-aware filtering, persistence, and reviewed-workbook export."""

    def __init__(self, packet: dict[str, Any], store: ReviewStore, *, export_dir: Path):
        self.packet = packet
        self.store = store
        self.export_dir = _owner_directory(export_dir)
        self.rows = packet["inventory"]["decisions"]
        self.by_id = {row["decision_id"]: row for row in self.rows}
        self.occurrences: dict[str, list[dict[str, Any]]] = {}
        for occurrence in packet["inventory"]["occurrences"]:
            self.occurrences.setdefault(occurrence["decision_id"], []).append(occurrence)
        self.risks = sorted(
            {
                risk
                for row in self.rows
                for risk in row["risk_flags"].split("; ")
                if risk
            }
        )
        self.modules = sorted(
            {module for row in self.rows for module in row["modules"].splitlines() if module}
        )
        self.session_token = secrets.token_urlsafe(32)
        self.csrf_token = secrets.token_urlsafe(32)

    @staticmethod
    def _filters(params: dict[str, str]) -> dict[str, Any]:
        status = params.get("status", "pending")
        priority = params.get("priority", "")
        risk = params.get("risk", "")
        module = params.get("module", "")
        search = params.get("q", "").strip()
        try:
            offset = int(params.get("offset", "0"))
        except ValueError as exc:
            raise ReviewAssistantError("offset must be an integer") from exc
        _require(status in {"pending", "reviewed", "all"}, "status filter is invalid")
        _require(priority in {"", "P0", "P1", "P2", "P3"}, "priority filter is invalid")
        _require(0 <= offset <= 1_000_000, "offset is outside the accepted range")
        _require(len(search) <= MAX_SEARCH_LENGTH, "search query is too long")
        _require(len(risk) <= 80 and len(module) <= 100, "filter value is too long")
        return {"status": status, "priority": priority, "risk": risk, "module": module, "search": search, "offset": offset}

    def review_payload(self, params: dict[str, str]) -> dict[str, Any]:
        filters = self._filters(params)
        snapshot = self.store.snapshot()
        saved = snapshot["decisions"]
        search = filters["search"].casefold()
        filtered: list[dict[str, Any]] = []
        for row in self.rows:
            reviewed = row["decision_id"] in saved
            if filters["status"] == "pending" and reviewed:
                continue
            if filters["status"] == "reviewed" and not reviewed:
                continue
            if filters["priority"] and row["priority"] != filters["priority"]:
                continue
            risks = row["risk_flags"].split("; ") if row["risk_flags"] else []
            if filters["risk"] and filters["risk"] not in risks:
                continue
            modules = row["modules"].splitlines()
            if filters["module"] and filters["module"] not in modules:
                continue
            if search and not any(
                search in value.casefold()
                for value in (row["source"], row["candidate_armenian"], row["context"], row["modules"])
            ):
                continue
            filtered.append(row)
        position = min(filters["offset"], len(filtered) - 1) if filtered else -1
        row = filtered[position] if position >= 0 else None
        item: dict[str, Any] | None = None
        if row is not None:
            item = {
                key: row[key]
                for key in (
                    "decision_id",
                    "priority",
                    "review_states",
                    "source",
                    "candidate_armenian",
                    "context",
                    "source_plural",
                    "candidate_plural_0",
                    "candidate_plural_1",
                    "occurrence_count",
                    "modules",
                    "origins",
                    "source_sha256",
                    "candidate_sha256",
                )
            }
            item["risk_flags"] = row["risk_flags"].split("; ") if row["risk_flags"] else []
            item["saved"] = saved.get(row["decision_id"])
            item["occurrences"] = [
                {
                    "module": occurrence["module"],
                    "references": occurrence["references"],
                    "provenance": occurrence["provenance"],
                }
                for occurrence in self.occurrences[row["decision_id"]]
            ]
        return {
            "schema_version": 1,
            "graph_sha256": self.packet["manifest"]["graph_sha256"],
            "packet_set_sha256": self.packet["manifest"]["packet_set_sha256"],
            "revision": snapshot["revision"],
            "stats": snapshot["stats"],
            "filtered_count": len(filtered),
            "position": position,
            "item": item,
            "filters": {"risks": self.risks, "modules": self.modules},
        }

    def save(self, body: dict[str, Any]) -> dict[str, Any]:
        expected = {
            "expected_revision",
            "decision_id",
            "decision",
            "corrected_armenian",
            "corrected_plural_0",
            "corrected_plural_1",
            "reviewer_note",
        }
        _require(set(body) == expected, "decision request fields drifted")
        decision_id = body["decision_id"]
        _require(isinstance(decision_id, str) and len(decision_id) <= 80, "decision_id is invalid")
        revision = self.store.save_decision(
            expected_revision=_integer(body["expected_revision"], field="expected_revision"),
            decision_id=decision_id,
            values={field: body[field] for field in packet_builder.EDITABLE_FIELDS},
        )
        return {"ok": True, "revision": revision}

    def clear(self, body: dict[str, Any]) -> dict[str, Any]:
        _require(set(body) == {"expected_revision", "decision_id"}, "clear request fields drifted")
        decision_id = body["decision_id"]
        _require(isinstance(decision_id, str) and len(decision_id) <= 80, "decision_id is invalid")
        revision = self.store.clear_decision(
            expected_revision=_integer(body["expected_revision"], field="expected_revision"),
            decision_id=decision_id,
        )
        return {"ok": True, "revision": revision}

    def export(self, body: dict[str, Any]) -> dict[str, Any]:
        _require(set(body) == {"expected_revision"}, "export request fields drifted")
        expected_revision = _integer(body["expected_revision"], field="expected_revision")
        snapshot = self.store.snapshot()
        _require(snapshot["revision"] == expected_revision, "review state changed; reload before exporting")
        _require(snapshot["stats"]["pending"] == 0, "all H2 decisions must be completed before export")
        modules = packet_builder._xlsx_imports()
        workbook = modules["load_workbook"](io.BytesIO(self.packet["workbook_bytes"]))
        sheet = workbook["Review"]
        saved = snapshot["decisions"]
        columns = {field: packet_builder.REVIEW_FIELDS.index(field) + 1 for field in packet_builder.EDITABLE_FIELDS}
        for row_number in range(2, sheet.max_row + 1):
            decision_id = sheet.cell(row_number, 1).value
            record = saved[decision_id]
            for field, column in columns.items():
                sheet.cell(row_number, column).value = record[field]
        buffer = io.BytesIO()
        workbook.save(buffer)
        payload = packet_builder._canonicalize_xlsx(buffer.getvalue())
        filename = f"a1_suite_translation_h2_reviewed-r{expected_revision:08d}.xlsx"
        path = packet_builder._write_owner_file(self.export_dir / filename, payload, allow_exact=True)
        result = packet_builder.inspect_reviewed_workbook(path, self.packet)
        revision = self.store.record_export(
            expected_revision=expected_revision,
            path=path,
            workbook_sha256=result["reviewed_workbook_sha256"],
        )
        return {
            "ok": True,
            "revision": revision,
            "path": str(path),
            "sha256": result["reviewed_workbook_sha256"],
            "expected_signoff_decision": result["expected_signoff_decision"],
        }


class ReviewHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 8

    def __init__(self, server_address: tuple[str, int], app: ReviewApplication):
        self.app = app
        super().__init__(server_address, ReviewRequestHandler)


class ReviewRequestHandler(BaseHTTPRequestHandler):
    server: ReviewHTTPServer
    server_version = "A1H2Review/1"
    sys_version = ""

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _security_headers(self, *, content_type: str) -> None:
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
            "img-src 'self'; font-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        )

    def _host_valid(self) -> bool:
        host = self.headers.get("Host", "")
        port = self.server.server_port
        return host in {f"127.0.0.1:{port}", f"localhost:{port}"}

    def _session_valid(self) -> bool:
        jar = cookies.SimpleCookie()
        try:
            jar.load(self.headers.get("Cookie", ""))
        except cookies.CookieError:
            return False
        value = jar.get(SESSION_COOKIE)
        return bool(value and secrets.compare_digest(value.value, self.server.app.session_token))

    def _origin_valid(self) -> bool:
        origin = self.headers.get("Origin", "")
        port = self.server.server_port
        return origin in {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}

    def _send_bytes(
        self,
        status: int,
        payload: bytes,
        *,
        content_type: str,
        set_session: bool = False,
    ) -> None:
        _require(len(payload) <= MAX_RESPONSE_BYTES, "response exceeds the bounded payload size")
        self.send_response(status)
        self._security_headers(content_type=content_type)
        if set_session:
            self.send_header(
                "Set-Cookie",
                f"{SESSION_COOKIE}={self.server.app.session_token}; Path=/; HttpOnly; SameSite=Strict",
            )
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(payload)

    def _send_json(self, status: int, value: Any) -> None:
        payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        self._send_bytes(status, payload, content_type="application/json; charset=utf-8")

    def _error(self, status: int, message: str) -> None:
        self._send_json(status, {"error": message})

    def _parse_json(self) -> dict[str, Any]:
        _require(not self.headers.get("Transfer-Encoding"), "chunked request bodies are not accepted")
        content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        _require(content_type == "application/json", "request Content-Type must be application/json")
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError as exc:
            raise ReviewAssistantError("request Content-Length is invalid") from exc
        _require(0 < length <= MAX_REQUEST_BYTES, "request body size is invalid")
        raw = self.rfile.read(length)
        _require(len(raw) == length, "request body is incomplete")
        duplicate = False

        def pairs_hook(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
            nonlocal duplicate
            result: dict[str, Any] = {}
            for key, value in pairs:
                if key in result:
                    duplicate = True
                result[key] = value
            return result

        try:
            value = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs_hook)
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise ReviewAssistantError("request JSON is invalid") from exc
        _require(not duplicate and isinstance(value, dict), "request JSON must be an object without duplicate keys")
        return value

    def _authorize_api(self, *, write: bool) -> bool:
        if not self._host_valid():
            self._error(HTTPStatus.MISDIRECTED_REQUEST, "invalid loopback Host header")
            return False
        if not self._session_valid():
            self._error(HTTPStatus.FORBIDDEN, "review session is missing or invalid")
            return False
        if write:
            csrf = self.headers.get("X-A1-CSRF", "")
            if not self._origin_valid() or not secrets.compare_digest(csrf, self.server.app.csrf_token):
                self._error(HTTPStatus.FORBIDDEN, "CSRF or Origin validation failed")
                return False
        return True

    def do_GET(self) -> None:  # noqa: N802
        try:
            parsed = urllib.parse.urlsplit(self.path)
            if parsed.path == "/healthz":
                if not self._host_valid():
                    self._error(HTTPStatus.MISDIRECTED_REQUEST, "invalid loopback Host header")
                    return
                self._send_json(HTTPStatus.OK, {"ok": True, "service": "translation-h2-review"})
                return
            if parsed.path == "/":
                if not self._host_valid():
                    self._error(HTTPStatus.MISDIRECTED_REQUEST, "invalid loopback Host header")
                    return
                html = (STATIC_ROOT / "index.html").read_text(encoding="utf-8")
                html = html.replace("__A1_CSRF_TOKEN__", self.server.app.csrf_token)
                self._send_bytes(
                    HTTPStatus.OK,
                    html.encode("utf-8"),
                    content_type="text/html; charset=utf-8",
                    set_session=True,
                )
                return
            if parsed.path in {"/style.css", "/app.js"}:
                if not self._authorize_api(write=False):
                    return
                path = STATIC_ROOT / parsed.path.removeprefix("/")
                content_type = "text/css; charset=utf-8" if path.suffix == ".css" else "text/javascript; charset=utf-8"
                self._send_bytes(HTTPStatus.OK, path.read_bytes(), content_type=content_type)
                return
            if parsed.path == "/api/review":
                if not self._authorize_api(write=False):
                    return
                query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True, max_num_fields=16)
                _require(all(len(values) == 1 for values in query.values()), "query fields must be singular")
                params = {key: values[0] for key, values in query.items()}
                self._send_json(HTTPStatus.OK, self.server.app.review_payload(params))
                return
            self._error(HTTPStatus.NOT_FOUND, "not found")
        except ReviewAssistantError as exc:
            self._error(HTTPStatus.BAD_REQUEST, str(exc))
        except OSError:
            self._error(HTTPStatus.INTERNAL_SERVER_ERROR, "local reviewer asset cannot be read")

    def do_POST(self) -> None:  # noqa: N802
        if not self._authorize_api(write=True):
            return
        try:
            body = self._parse_json()
            if self.path == "/api/decision":
                response = self.server.app.save(body)
            elif self.path == "/api/clear":
                response = self.server.app.clear(body)
            elif self.path == "/api/export":
                response = self.server.app.export(body)
            else:
                self._error(HTTPStatus.NOT_FOUND, "not found")
                return
            self._send_json(HTTPStatus.OK, response)
        except ReviewConflictError as exc:
            self._error(HTTPStatus.CONFLICT, str(exc))
        except (ReviewAssistantError, packet_builder.TranslationH2PacketError) as exc:
            self._error(HTTPStatus.BAD_REQUEST, str(exc))
        except OSError:
            self._error(HTTPStatus.INTERNAL_SERVER_ERROR, "owner-local review evidence cannot be written")

    def _method_not_allowed(self) -> None:
        if not self._host_valid():
            self._error(HTTPStatus.MISDIRECTED_REQUEST, "invalid loopback Host header")
            return
        self._error(HTTPStatus.METHOD_NOT_ALLOWED, "method not allowed")

    do_DELETE = _method_not_allowed  # noqa: N815
    do_HEAD = _method_not_allowed  # noqa: N815
    do_OPTIONS = _method_not_allowed  # noqa: N815
    do_PATCH = _method_not_allowed  # noqa: N815
    do_PUT = _method_not_allowed  # noqa: N815


def build_application(*, state_dir: Path | None = None) -> ReviewApplication:
    packet = packet_builder.build_packet()
    packet_builder.check_public_files(packet=packet)
    graph = packet["manifest"]["graph_sha256"][:12]
    directory = state_dir or (ROOT / "private/review/translation_h2" / graph / "assistant")
    directory = _owner_directory(directory)
    store = ReviewStore(directory / "review_state.sqlite3", packet)
    return ReviewApplication(packet, store, export_dir=directory / "exports")


def _validate_static_assets() -> None:
    expected = {"index.html", "style.css", "app.js"}
    actual = {path.name for path in STATIC_ROOT.iterdir() if path.is_file()}
    _require(actual == expected, "translation reviewer static asset inventory drifted")
    for name in expected:
        path = STATIC_ROOT / name
        _require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= 128 * 1024, "reviewer asset is invalid")
    combined = "\n".join((STATIC_ROOT / name).read_text(encoding="utf-8") for name in sorted(expected))
    _require("https://" not in combined and "http://" not in combined, "reviewer assets must not load external resources")


def _validate_bind(host: str, port: int) -> None:
    _require(host == "127.0.0.1", "review assistant may bind only to 127.0.0.1")
    _require(1024 <= port <= 65535, "review assistant port must be between 1024 and 65535")


def check_contract() -> dict[str, Any]:
    _validate_static_assets()
    completion_path = ROOT / "data/review/translation_h2_completion.json"
    if completion_path.is_file():
        from scripts import apply_translation_h2_receipt

        completion = apply_translation_h2_receipt.check(root=ROOT)
        return {
            "schema_version": 1,
            "status": "PASS_H2_ALREADY_COMPLETE",
            "release_effect": "PASS",
            "graph_sha256": completion["graph_sha256"],
            "decision_count": completion["total_approved_decisions"],
            "occurrence_count": completion["total_approved_occurrences"],
            "loopback_only": True,
            "automatic_approval": False,
            "assets": {
                name: _sha256_file(STATIC_ROOT / name)
                for name in ("app.js", "index.html", "style.css")
            },
        }
    packet = packet_builder.build_packet()
    manifest = packet_builder.check_public_files(packet=packet)
    return {
        "schema_version": 1,
        "status": "PASS_LOCAL_REVIEW_ASSISTANT",
        "release_effect": "HOLD_HUMAN_H2",
        "graph_sha256": manifest["graph_sha256"],
        "packet_set_sha256": manifest["packet_set_sha256"],
        "decision_count": manifest["decision_count"],
        "occurrence_count": manifest["occurrence_count"],
        "loopback_only": True,
        "automatic_approval": False,
        "assets": {
            name: _sha256_file(STATIC_ROOT / name)
            for name in ("app.js", "index.html", "style.css")
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, help="owner-only assistant state directory")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="serve the loopback-only reviewer")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=DEFAULT_PORT)
    serve.add_argument("--open", action="store_true", help="open the local reviewer in the default browser")
    commands.add_parser("check", help="validate the public packet and local reviewer assets without private writes")
    commands.add_parser("status", help="validate and print current owner-local review state")
    export = commands.add_parser("export", help="export a complete reviewed workbook")
    export.add_argument("--expected-revision", required=True, type=int)
    args = parser.parse_args(argv)
    try:
        _validate_static_assets()
        os.umask(0o077)
        if args.command == "check":
            print(json.dumps(check_contract(), ensure_ascii=False, indent=2, sort_keys=True))
            return 0
        if (ROOT / "data/review/translation_h2_completion.json").is_file():
            raise ReviewAssistantError(
                "exact H2 is already complete; reviewer status, export, and server commands are disabled"
            )
        app = build_application(state_dir=args.state_dir)
        if args.command == "status":
            result = app.store.validate_integrity()
            result.update(app.store.snapshot()["stats"])
            print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
            return 0
        if args.command == "export":
            result = app.export({"expected_revision": args.expected_revision})
            print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
            return 0
        _validate_bind(args.host, args.port)
        server = ReviewHTTPServer((args.host, args.port), app)
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"[translation-h2-review] READY {url}", flush=True)
        print(f"[translation-h2-review] STATE {app.store.path}", flush=True)
        if args.open:
            threading.Timer(0.25, lambda: webbrowser.open(url)).start()
        try:
            server.serve_forever(poll_interval=0.25)
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
        return 0
    except (OSError, ReviewAssistantError, packet_builder.TranslationH2PacketError) as exc:
        print(f"[translation-h2-review] FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
