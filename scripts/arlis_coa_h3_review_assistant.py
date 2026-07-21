#!/usr/bin/env python3
"""Serve a loopback-only, resumable ARLIS COA H3 review assistant."""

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
from collections import Counter, defaultdict
from http import HTTPStatus, cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import arlis_coa_h3_review_workbook as workbook  # noqa: E402

STATIC_ROOT = ROOT / "tools/arlis_coa_h3_reviewer"
DEFAULT_EVIDENCE_ROOT = ROOT / "private/release_evidence"
DEFAULT_PRE_REVIEW_CSV = DEFAULT_EVIDENCE_ROOT / "arlis_39n_coa_h3_pre_review_v2_2026-07-18.csv"
DEFAULT_PRE_REVIEW_RECEIPT = DEFAULT_EVIDENCE_ROOT / "arlis_39n_coa_h3_pre_review_receipt_v2_2026-07-18.json"
DEFAULT_MANIFEST = DEFAULT_EVIDENCE_ROOT / "arlis_39n_coa_h3_accountant_review_manifest_v4_2026-07-18.json"
DEFAULT_STATE_DIR = DEFAULT_EVIDENCE_ROOT / "arlis-coa-h3-review-assistant"
DEFAULT_PORT = 8766
MAX_REQUEST_BYTES = 64 * 1024
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_SEARCH_LENGTH = 200
MAX_SCOPE_MEMBERS = 256
SESSION_COOKIE = "A1H3SESSION"
SCHEMA_VERSION = 1
APPLICATION_ID = 0x41314833
CURRENT_ROW_COUNT = 961
CURRENT_INDIVIDUAL_REQUIRED_COUNT = 21
CURRENT_SAFE_BATCH_COUNT = 71
SAFE_BATCH_FIELDS = (
    "review_tier",
    "class_code",
    "h3_suggestion_basis",
    "proposed_account_kind",
    "proposed_normal_balance",
    "proposed_statement_section",
)


class H3ReviewAssistantError(ValueError):
    """Raised when local review state or a request violates the H3 contract."""


class H3ReviewConflictError(H3ReviewAssistantError):
    """Raised when optimistic review-state concurrency fails."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise H3ReviewAssistantError(message)


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _canonical_bytes(value: Any) -> bytes:
    return workbook.canonical_bytes(value)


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
        "H3 assistant directory must be owner-only (0700)",
    )
    return candidate


def _integer(value: Any, *, field: str, minimum: int = 0, maximum: int = 2_147_483_647) -> int:
    _require(isinstance(value, int) and not isinstance(value, bool), f"{field} must be an integer")
    _require(minimum <= value <= maximum, f"{field} is outside the accepted range")
    return value


def _text(value: Any, *, field: str, maximum: int, allow_empty: bool = True) -> str:
    _require(isinstance(value, str), f"{field} must be text")
    _require(len(value) <= maximum, f"{field} is too long")
    _require(not any(ord(char) < 32 and char not in "\n\t\r" for char in value), f"{field} has control characters")
    _require(not value.lstrip().startswith(("=", "+", "@")), f"formula-like input rejected in {field}")
    result = value.strip()
    _require(allow_empty or bool(result), f"{field} is required")
    return result


def _safe_batch(row: dict[str, Any]) -> bool:
    return (
        row["review_tier"] != "P0"
        and row["h3_source_correction"] != "yes"
        and not row["extraction_issues"]
    )


def _group_identity(row: dict[str, Any]) -> dict[str, str]:
    return {field: str(row[field]) for field in SAFE_BATCH_FIELDS}


def build_review_inventory(packet: dict[str, Any]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    groups: dict[str, dict[str, Any]] = {}
    grouped: defaultdict[str, list[str]] = defaultdict(list)
    for source, static in zip(packet["rows"], packet["static_rows"], strict=True):
        row = {**static, "source": source}
        row["safe_batch"] = _safe_batch(row)
        if row["safe_batch"]:
            identity = _group_identity(row)
            group_id = "H3G-" + _sha256_json(identity)
            grouped[group_id].append(row["candidate_row_id"])
            groups[group_id] = {"group_id": group_id, "identity": identity}
        else:
            group_id = ""
        row["group_id"] = group_id
        rows.append(row)
    by_id = {row["candidate_row_id"]: row for row in rows}
    _require(len(rows) == len(by_id) == CURRENT_ROW_COUNT, "H3 review inventory row identity drifted")
    for group_id, members in grouped.items():
        _require(1 <= len(members) <= MAX_SCOPE_MEMBERS, "H3 safe batch exceeds its member bound")
        groups[group_id]["members"] = tuple(members)
        groups[group_id]["member_set_sha256"] = _sha256_json(members)
    individual_required = sum(not row["safe_batch"] for row in rows)
    contract = {
        "schema_version": 1,
        "review_set_sha256": packet["review_set_sha256"],
        "row_count": len(rows),
        "individual_required_count": individual_required,
        "safe_batch_count": len(groups),
        "safe_batch_fields": list(SAFE_BATCH_FIELDS),
        "groups": [
            {
                "group_id": item["group_id"],
                "identity": item["identity"],
                "member_count": len(item["members"]),
                "member_set_sha256": item["member_set_sha256"],
            }
            for item in sorted(groups.values(), key=lambda value: value["group_id"])
        ],
        "automatic_approval": False,
        "p0_batch_approval_allowed": False,
    }
    return {
        "rows": rows,
        "by_id": by_id,
        "groups": groups,
        "contract": contract,
        "contract_sha256": _sha256_json(contract),
    }


def validate_current_inventory(inventory: dict[str, Any]) -> None:
    contract = inventory["contract"]
    _require(
        contract["row_count"] == CURRENT_ROW_COUNT
        and contract["individual_required_count"] == CURRENT_INDIVIDUAL_REQUIRED_COUNT
        and contract["safe_batch_count"] == CURRENT_SAFE_BATCH_COUNT,
        "current H3 safe-batch contract drifted",
    )


def _proposed_values(row: dict[str, Any]) -> dict[str, str]:
    source = row["source"]
    return {
        "final_account_code": source["account_code"],
        "final_parent_code": source["parent_code"],
        "final_name_hy": source["account_name_hy"],
        "final_normal_balance": source["normal_balance"],
        "final_statement_section": source["statement_section"],
    }


def validate_decision(row: dict[str, Any], values: dict[str, Any]) -> dict[str, str]:
    expected = {"decision", *workbook.EDITABLE_FIELDS[1:]}
    _require(set(values) == expected, "H3 decision fields drifted")
    decision = _text(values["decision"], field="decision", maximum=16, allow_empty=False)
    _require(decision in workbook.VALID_DECISIONS, "H3 decision is invalid")
    result = {
        "decision": decision,
        "final_account_code": _text(
            values["final_account_code"], field="final_account_code", maximum=32, allow_empty=False
        ),
        "final_parent_code": _text(values["final_parent_code"], field="final_parent_code", maximum=32),
        "final_name_hy": _text(values["final_name_hy"], field="final_name_hy", maximum=workbook.MAX_CELL_TEXT, allow_empty=False),
        "final_normal_balance": _text(
            values["final_normal_balance"], field="final_normal_balance", maximum=32, allow_empty=False
        ),
        "final_statement_section": _text(
            values["final_statement_section"], field="final_statement_section", maximum=64, allow_empty=False
        ),
        "reviewer_note": _text(values["reviewer_note"], field="reviewer_note", maximum=workbook.MAX_REVIEW_NOTE),
    }
    _require(result["final_normal_balance"] in workbook.VALID_NORMAL_BALANCES, "normal balance is invalid")
    _require(result["final_statement_section"] in workbook.VALID_STATEMENT_SECTIONS, "statement section is invalid")
    proposed = _proposed_values(row)
    changed = {field for field, value in proposed.items() if result[field] != value}
    if decision == "APPROVE":
        _require(not changed, "APPROVE cannot alter proposed H3 values")
    elif decision == "CORRECT":
        _require(bool(changed), "CORRECT must alter at least one proposed H3 value")
        _require(bool(result["reviewer_note"]), "CORRECT requires a reviewer note")
    else:
        _require(not changed, "REJECT cannot include unapplied H3 corrections")
        _require(bool(result["reviewer_note"]), "REJECT requires a reviewer note")
    return result


class H3ReviewStore:
    """Append-only owner-local review state bound to one exact H3 packet."""

    _SCHEMA = """
        CREATE TABLE metadata (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        ) WITHOUT ROWID;
        CREATE TABLE audit_event (
            revision INTEGER PRIMARY KEY CHECK (revision > 0),
            event_type TEXT NOT NULL CHECK (event_type IN ('DECISION', 'CLEAR', 'EXPORT')),
            scope_id TEXT NOT NULL,
            member_count INTEGER NOT NULL CHECK (member_count >= 0),
            created_at TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            payload_sha256 TEXT NOT NULL CHECK (length(payload_sha256) = 64),
            previous_event_sha256 TEXT NOT NULL,
            event_sha256 TEXT NOT NULL UNIQUE CHECK (length(event_sha256) = 64)
        ) WITHOUT ROWID;
        CREATE TABLE decision_event_item (
            revision INTEGER NOT NULL REFERENCES audit_event(revision),
            candidate_row_id TEXT NOT NULL,
            action TEXT NOT NULL CHECK (action IN ('DECISION', 'CLEAR')),
            decision TEXT NOT NULL,
            final_account_code TEXT NOT NULL,
            final_parent_code TEXT NOT NULL,
            final_name_hy TEXT NOT NULL,
            final_normal_balance TEXT NOT NULL,
            final_statement_section TEXT NOT NULL,
            reviewer_note TEXT NOT NULL,
            static_row_sha256 TEXT NOT NULL CHECK (length(static_row_sha256) = 64),
            PRIMARY KEY (revision, candidate_row_id)
        ) WITHOUT ROWID;
        CREATE TRIGGER audit_event_no_update BEFORE UPDATE ON audit_event BEGIN
            SELECT RAISE(ABORT, 'audit events are immutable');
        END;
        CREATE TRIGGER audit_event_no_delete BEFORE DELETE ON audit_event BEGIN
            SELECT RAISE(ABORT, 'audit events are immutable');
        END;
        CREATE TRIGGER decision_event_item_no_update BEFORE UPDATE ON decision_event_item BEGIN
            SELECT RAISE(ABORT, 'decision events are immutable');
        END;
        CREATE TRIGGER decision_event_item_no_delete BEFORE DELETE ON decision_event_item BEGIN
            SELECT RAISE(ABORT, 'decision events are immutable');
        END;
    """

    def __init__(self, path: Path, packet: dict[str, Any], inventory: dict[str, Any]):
        self.path = path.expanduser().absolute()
        self.packet = packet
        self.inventory = inventory
        self.rows = inventory["by_id"]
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
                    "schema_version": str(SCHEMA_VERSION),
                    "review_set_sha256": self.packet["review_set_sha256"],
                    "base_workbook_sha256": self.packet["manifest"]["base_workbook_sha256"],
                    "batch_contract_sha256": self.inventory["contract_sha256"],
                    "row_count": str(len(self.rows)),
                    "revision": "0",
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
            "H3 assistant database must be an owner-only regular file (0600)",
        )

    @staticmethod
    def _metadata(connection: sqlite3.Connection) -> dict[str, str]:
        return {row["key"]: row["value"] for row in connection.execute("SELECT key, value FROM metadata")}

    @staticmethod
    def _item_payload(item: sqlite3.Row) -> dict[str, Any]:
        return {
            "candidate_row_id": item["candidate_row_id"],
            "action": item["action"],
            "values": {field: item[field] for field in workbook.EDITABLE_FIELDS},
            "static_row_sha256": item["static_row_sha256"],
        }

    def validate_integrity(self) -> dict[str, Any]:
        self._validate_file_boundary()
        connection = self._connect()
        try:
            _require(connection.execute("PRAGMA quick_check").fetchone()[0] == "ok", "H3 SQLite integrity check failed")
            _require(
                connection.execute("PRAGMA application_id").fetchone()[0] == APPLICATION_ID
                and connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION,
                "H3 review database identity drifted",
            )
            objects = {
                (item["type"], item["name"])
                for item in connection.execute(
                    "SELECT type, name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type, name"
                )
            }
            _require(
                objects
                == {
                    ("table", "metadata"),
                    ("table", "audit_event"),
                    ("table", "decision_event_item"),
                    ("trigger", "audit_event_no_update"),
                    ("trigger", "audit_event_no_delete"),
                    ("trigger", "decision_event_item_no_update"),
                    ("trigger", "decision_event_item_no_delete"),
                },
                "H3 review database schema inventory drifted",
            )
            metadata = self._metadata(connection)
            _require(
                metadata.get("schema_version") == str(SCHEMA_VERSION)
                and metadata.get("review_set_sha256") == self.packet["review_set_sha256"]
                and metadata.get("base_workbook_sha256") == self.packet["manifest"]["base_workbook_sha256"]
                and metadata.get("batch_contract_sha256") == self.inventory["contract_sha256"]
                and metadata.get("row_count") == str(len(self.rows)),
                "H3 review database is bound to a different packet or batch contract",
            )
            revision = int(metadata["revision"])
            events = list(connection.execute("SELECT * FROM audit_event ORDER BY revision"))
            _require([event["revision"] for event in events] == list(range(1, revision + 1)), "H3 audit revisions drifted")
            previous = ""
            item_count = 0
            replayed: dict[str, dict[str, Any]] = {}
            for event in events:
                items = list(
                    connection.execute(
                        "SELECT * FROM decision_event_item WHERE revision = ? ORDER BY candidate_row_id",
                        (event["revision"],),
                    )
                )
                payload = json.loads(event["payload_json"])
                _require(event["payload_json"] == _canonical_bytes(payload).decode().rstrip("\n"), "H3 event payload is not canonical")
                _require(event["payload_sha256"] == _sha256_json(payload), "H3 event payload hash differs")
                if event["event_type"] in {"DECISION", "CLEAR"}:
                    expected_payload = {
                        "items": [self._item_payload(item) for item in items],
                        "scope_id": event["scope_id"],
                    }
                    _require(payload == expected_payload, "H3 event payload differs from immutable decision items")
                    _require(event["member_count"] == len(items) > 0, "H3 decision event member count differs")
                else:
                    _require(not items and event["member_count"] == 0, "H3 export event must not contain decision items")
                for item in items:
                    row = self.rows.get(item["candidate_row_id"])
                    _require(row is not None and item["static_row_sha256"] == row["static_row_sha256"], "H3 event row binding drifted")
                    if item["action"] == "DECISION":
                        validate_decision(row, {field: item[field] for field in workbook.EDITABLE_FIELDS})
                    else:
                        _require(all(item[field] == "" for field in workbook.EDITABLE_FIELDS), "H3 clear item contains values")
                if event["event_type"] == "DECISION" and event["scope_id"].startswith("H3G-"):
                    group = self.inventory["groups"].get(event["scope_id"])
                    _require(group is not None, "H3 audit references an unknown batch")
                    member_ids = {item["candidate_row_id"] for item in items}
                    _require(
                        member_ids == set(group["members"]) - replayed.keys()
                        and all(item["decision"] == "APPROVE" and self.rows[item["candidate_row_id"]]["safe_batch"] for item in items),
                        "H3 batch audit differs from the exact pending safe group",
                    )
                elif event["event_type"] in {"DECISION", "CLEAR"}:
                    _require(
                        len(items) == 1 and items[0]["candidate_row_id"] == event["scope_id"],
                        "H3 individual audit scope differs from its row",
                    )
                else:
                    _require(event["scope_id"] == "review-export", "H3 export audit scope drifted")
                identity = {
                    "revision": event["revision"],
                    "event_type": event["event_type"],
                    "scope_id": event["scope_id"],
                    "member_count": event["member_count"],
                    "created_at": event["created_at"],
                    "payload_sha256": event["payload_sha256"],
                    "previous_event_sha256": event["previous_event_sha256"],
                }
                _require(event["previous_event_sha256"] == previous, "H3 audit hash chain is broken")
                _require(event["event_sha256"] == _sha256_json(identity), "H3 audit event hash is invalid")
                previous = event["event_sha256"]
                item_count += len(items)
                for item in items:
                    if item["action"] == "CLEAR":
                        _require(item["candidate_row_id"] in replayed, "H3 audit clears a row without a decision")
                        replayed.pop(item["candidate_row_id"])
                    else:
                        replayed[item["candidate_row_id"]] = self._item_payload(item)
            _require(previous == metadata.get("last_event_sha256", ""), "H3 audit head differs from metadata")
            _require(replayed == {
                candidate: {
                    "candidate_row_id": candidate,
                    "action": "DECISION",
                    "values": {field: values[field] for field in workbook.EDITABLE_FIELDS},
                    "static_row_sha256": self.rows[candidate]["static_row_sha256"],
                }
                for candidate, values in self._current(connection).items()
            }, "H3 replayed decision state differs from the append-only event log")
            return {"revision": revision, "events": len(events), "decision_items": item_count}
        finally:
            connection.close()

    def _current(self, connection: sqlite3.Connection) -> dict[str, dict[str, Any]]:
        current: dict[str, dict[str, Any]] = {}
        for item in connection.execute("SELECT * FROM decision_event_item ORDER BY revision, candidate_row_id"):
            if item["action"] == "CLEAR":
                current.pop(item["candidate_row_id"], None)
            else:
                current[item["candidate_row_id"]] = {
                    **{field: item[field] for field in workbook.EDITABLE_FIELDS},
                    "revision": item["revision"],
                }
        return current

    def snapshot(self) -> dict[str, Any]:
        connection = self._connect()
        try:
            metadata = self._metadata(connection)
            decisions = self._current(connection)
            counts = Counter(item["decision"] for item in decisions.values())
            return {
                "revision": int(metadata["revision"]),
                "last_event_sha256": metadata["last_event_sha256"],
                "decisions": decisions,
                "stats": {
                    "total": len(self.rows),
                    "pending": len(self.rows) - len(decisions),
                    "approved": counts["APPROVE"],
                    "corrected": counts["CORRECT"],
                    "rejected": counts["REJECT"],
                },
            }
        finally:
            connection.close()

    @staticmethod
    def _event_identity(
        *, revision: int, event_type: str, scope_id: str, member_count: int, created_at: str,
        payload_sha256: str, previous_event_sha256: str,
    ) -> dict[str, Any]:
        return {
            "revision": revision,
            "event_type": event_type,
            "scope_id": scope_id,
            "member_count": member_count,
            "created_at": created_at,
            "payload_sha256": payload_sha256,
            "previous_event_sha256": previous_event_sha256,
        }

    def _append_event(
        self, connection: sqlite3.Connection, *, revision: int, event_type: str, scope_id: str,
        items: list[dict[str, Any]], payload: dict[str, Any] | None = None,
    ) -> str:
        metadata = self._metadata(connection)
        event_payload = payload if payload is not None else {"items": items, "scope_id": scope_id}
        payload_json = _canonical_bytes(event_payload).decode().rstrip("\n")
        created_at = _utc_now()
        identity = self._event_identity(
            revision=revision,
            event_type=event_type,
            scope_id=scope_id,
            member_count=len(items),
            created_at=created_at,
            payload_sha256=_sha256_json(event_payload),
            previous_event_sha256=metadata["last_event_sha256"],
        )
        event_sha256 = _sha256_json(identity)
        connection.execute(
            "INSERT INTO audit_event VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                revision, event_type, scope_id, len(items), created_at, payload_json,
                identity["payload_sha256"], identity["previous_event_sha256"], event_sha256,
            ),
        )
        for item in items:
            values = item["values"]
            connection.execute(
                "INSERT INTO decision_event_item VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    revision, item["candidate_row_id"], item["action"], values["decision"],
                    values["final_account_code"], values["final_parent_code"], values["final_name_hy"],
                    values["final_normal_balance"], values["final_statement_section"], values["reviewer_note"],
                    item["static_row_sha256"],
                ),
            )
        connection.executemany(
            "UPDATE metadata SET value = ? WHERE key = ?",
            ((str(revision), "revision"), (event_sha256, "last_event_sha256"), (_utc_now(), "updated_at")),
        )
        return event_sha256

    def _transaction(self, expected_revision: int) -> tuple[sqlite3.Connection, dict[str, str]]:
        _integer(expected_revision, field="expected_revision")
        connection = self._connect()
        connection.execute("BEGIN IMMEDIATE")
        metadata = self._metadata(connection)
        if int(metadata["revision"]) != expected_revision:
            connection.rollback()
            connection.close()
            raise H3ReviewConflictError("H3 review state changed; reload before saving")
        return connection, metadata

    def save_row(self, *, expected_revision: int, candidate_row_id: str, values: dict[str, Any]) -> int:
        row = self.rows.get(candidate_row_id)
        _require(row is not None, "candidate_row_id is outside the exact H3 packet")
        validated = validate_decision(row, values)
        connection, metadata = self._transaction(expected_revision)
        try:
            revision = int(metadata["revision"]) + 1
            item = {
                "candidate_row_id": candidate_row_id,
                "action": "DECISION",
                "values": validated,
                "static_row_sha256": row["static_row_sha256"],
            }
            self._append_event(
                connection, revision=revision, event_type="DECISION", scope_id=candidate_row_id, items=[item]
            )
            connection.commit()
            return revision
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def approve_group(self, *, expected_revision: int, group_id: str) -> tuple[int, int]:
        group = self.inventory["groups"].get(group_id)
        _require(group is not None, "group_id is outside the exact H3 batch contract")
        connection, metadata = self._transaction(expected_revision)
        try:
            current = self._current(connection)
            members = [candidate for candidate in group["members"] if candidate not in current]
            _require(bool(members), "H3 group has no pending rows")
            items = []
            for candidate_row_id in members:
                row = self.rows[candidate_row_id]
                _require(row["safe_batch"] and row["review_tier"] != "P0", "P0 or unsafe H3 rows cannot be batch-approved")
                values = validate_decision(
                    row,
                    {"decision": "APPROVE", **_proposed_values(row), "reviewer_note": ""},
                )
                items.append(
                    {
                        "candidate_row_id": candidate_row_id,
                        "action": "DECISION",
                        "values": values,
                        "static_row_sha256": row["static_row_sha256"],
                    }
                )
            items.sort(key=lambda item: item["candidate_row_id"])
            revision = int(metadata["revision"]) + 1
            self._append_event(
                connection, revision=revision, event_type="DECISION", scope_id=group_id, items=items
            )
            connection.commit()
            return revision, len(items)
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def clear_row(self, *, expected_revision: int, candidate_row_id: str) -> int:
        row = self.rows.get(candidate_row_id)
        _require(row is not None, "candidate_row_id is outside the exact H3 packet")
        connection, metadata = self._transaction(expected_revision)
        try:
            _require(candidate_row_id in self._current(connection), "H3 row has no saved decision")
            revision = int(metadata["revision"]) + 1
            item = {
                "candidate_row_id": candidate_row_id,
                "action": "CLEAR",
                "values": {field: "" for field in workbook.EDITABLE_FIELDS},
                "static_row_sha256": row["static_row_sha256"],
            }
            self._append_event(
                connection, revision=revision, event_type="CLEAR", scope_id=candidate_row_id, items=[item]
            )
            connection.commit()
            return revision
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def record_export(self, *, expected_revision: int, payload: dict[str, Any]) -> int:
        connection, metadata = self._transaction(expected_revision)
        try:
            revision = int(metadata["revision"]) + 1
            self._append_event(
                connection, revision=revision, event_type="EXPORT", scope_id="review-export", items=[], payload=payload
            )
            connection.commit()
            return revision
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()


class H3ReviewApplication:
    """Packet-aware queue, low-click decisions, and validator-bound export."""

    def __init__(self, packet: dict[str, Any], inventory: dict[str, Any], store: H3ReviewStore, *, export_dir: Path):
        self.packet = packet
        self.inventory = inventory
        self.store = store
        self.export_dir = _owner_directory(export_dir)
        self.rows = inventory["rows"]
        self.by_id = inventory["by_id"]
        self.groups = inventory["groups"]
        self.session_token = secrets.token_urlsafe(32)
        self.csrf_token = secrets.token_urlsafe(32)

    @staticmethod
    def _filters(params: dict[str, str]) -> dict[str, Any]:
        status = params.get("status", "pending")
        tier = params.get("tier", "")
        search = params.get("q", "").strip()
        try:
            offset = int(params.get("offset", "0"))
        except ValueError as exc:
            raise H3ReviewAssistantError("offset must be an integer") from exc
        _require(status in {"pending", "reviewed", "all"}, "status filter is invalid")
        _require(tier in {"", "P0", "P1", "P2", "P3"}, "tier filter is invalid")
        _require(0 <= offset <= 1_000_000, "offset is outside the accepted range")
        _require(len(search) <= MAX_SEARCH_LENGTH, "search query is too long")
        return {"status": status, "tier": tier, "search": search, "offset": offset}

    @staticmethod
    def _row_payload(row: dict[str, Any], saved: dict[str, Any] | None) -> dict[str, Any]:
        return {
            "candidate_row_id": row["candidate_row_id"],
            "review_tier": row["review_tier"],
            "review_reason": row["review_reason"],
            "class_code": row["class_code"],
            "account_code": row["proposed_account_code"],
            "parent_code": row["proposed_parent_code"],
            "account_kind": row["proposed_account_kind"],
            "name_hy": row["proposed_name_hy"],
            "normal_balance": row["proposed_normal_balance"],
            "statement_section": row["proposed_statement_section"],
            "suggestion_basis": row["h3_suggestion_basis"],
            "source_correction": row["h3_source_correction"],
            "extraction_issues": row["extraction_issues"],
            "instruction_ref": row["instruction_ref"],
            "source_account_code_raw": row["source_account_code_raw"],
            "source_name_raw": row["source_name_raw"],
            "source_locator": row["source_locator"],
            "safe_batch": row["safe_batch"],
            "saved": saved,
        }

    @staticmethod
    def _matches(row: dict[str, Any], *, tier: str, search: str) -> bool:
        if tier and row["review_tier"] != tier:
            return False
        if not search:
            return True
        needle = search.casefold()
        return any(
            needle in str(row[field]).casefold()
            for field in (
                "proposed_account_code", "proposed_name_hy", "proposed_parent_code", "instruction_ref",
                "source_account_code_raw", "source_name_raw", "source_locator", "h3_suggestion_basis",
            )
        )

    def _pending_units(self, snapshot: dict[str, Any], filters: dict[str, Any]) -> list[dict[str, Any]]:
        saved = snapshot["decisions"]
        units: list[dict[str, Any]] = []
        grouped: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in self.rows:
            if row["candidate_row_id"] in saved or not self._matches(row, tier=filters["tier"], search=filters["search"]):
                continue
            if row["safe_batch"]:
                grouped[row["group_id"]].append(row)
            else:
                units.append({"type": "row", "sort": (row["review_tier"], int(row["row_number"])), "row": row})
        for group_id, rows in grouped.items():
            rows.sort(key=lambda row: int(row["row_number"]))
            units.append(
                {
                    "type": "group",
                    "sort": (rows[0]["review_tier"], int(rows[0]["row_number"])),
                    "group_id": group_id,
                    "rows": rows,
                }
            )
        units.sort(key=lambda unit: unit["sort"])
        return units

    def _row_units(self, snapshot: dict[str, Any], filters: dict[str, Any]) -> list[dict[str, Any]]:
        saved = snapshot["decisions"]
        result = []
        for row in self.rows:
            reviewed = row["candidate_row_id"] in saved
            if filters["status"] == "reviewed" and not reviewed:
                continue
            if (filters["status"] == "all" or reviewed) and self._matches(
                row, tier=filters["tier"], search=filters["search"]
            ):
                result.append({"type": "row", "sort": (row["review_tier"], int(row["row_number"])), "row": row})
        result.sort(key=lambda unit: unit["sort"])
        return result

    def review_payload(self, params: dict[str, str]) -> dict[str, Any]:
        filters = self._filters(params)
        snapshot = self.store.snapshot()
        units = self._pending_units(snapshot, filters) if filters["status"] == "pending" else self._row_units(snapshot, filters)
        position = min(filters["offset"], len(units) - 1) if units else -1
        unit = units[position] if position >= 0 else None
        item: dict[str, Any] | None = None
        if unit is not None and unit["type"] == "row":
            row = unit["row"]
            item = {
                "type": "row",
                "row": self._row_payload(row, snapshot["decisions"].get(row["candidate_row_id"])),
            }
        elif unit is not None:
            rows = unit["rows"]
            group = self.groups[unit["group_id"]]
            item = {
                "type": "group",
                "group_id": unit["group_id"],
                "review_tier": rows[0]["review_tier"],
                "identity": group["identity"],
                "member_count": len(rows),
                "full_group_member_count": len(group["members"]),
                "member_set_sha256": _sha256_json([row["candidate_row_id"] for row in rows]),
                "rows": [self._row_payload(row, None) for row in rows],
            }
        pending_actions = len(self._pending_units(snapshot, {"status": "pending", "tier": "", "search": "", "offset": 0}))
        return {
            "schema_version": 1,
            "review_set_sha256": self.packet["review_set_sha256"],
            "batch_contract_sha256": self.inventory["contract_sha256"],
            "revision": snapshot["revision"],
            "stats": {**snapshot["stats"], "pending_actions": pending_actions},
            "filtered_count": len(units),
            "position": position,
            "item": item,
        }

    def save(self, body: dict[str, Any]) -> dict[str, Any]:
        expected = {"expected_revision", "candidate_row_id", *workbook.EDITABLE_FIELDS}
        _require(set(body) == expected, "H3 decision request fields drifted")
        candidate_row_id = _text(body["candidate_row_id"], field="candidate_row_id", maximum=128, allow_empty=False)
        revision = self.store.save_row(
            expected_revision=_integer(body["expected_revision"], field="expected_revision"),
            candidate_row_id=candidate_row_id,
            values={field: body[field] for field in workbook.EDITABLE_FIELDS},
        )
        return {"ok": True, "revision": revision, "row_count": 1}

    def approve_group(self, body: dict[str, Any]) -> dict[str, Any]:
        _require(set(body) == {"expected_revision", "group_id"}, "H3 batch request fields drifted")
        group_id = _text(body["group_id"], field="group_id", maximum=80, allow_empty=False)
        revision, row_count = self.store.approve_group(
            expected_revision=_integer(body["expected_revision"], field="expected_revision"),
            group_id=group_id,
        )
        return {"ok": True, "revision": revision, "row_count": row_count}

    def clear(self, body: dict[str, Any]) -> dict[str, Any]:
        _require(set(body) == {"expected_revision", "candidate_row_id"}, "H3 clear request fields drifted")
        candidate_row_id = _text(body["candidate_row_id"], field="candidate_row_id", maximum=128, allow_empty=False)
        revision = self.store.clear_row(
            expected_revision=_integer(body["expected_revision"], field="expected_revision"),
            candidate_row_id=candidate_row_id,
        )
        return {"ok": True, "revision": revision}

    def export(self, body: dict[str, Any]) -> dict[str, Any]:
        _require(set(body) == {"expected_revision"}, "H3 export request fields drifted")
        expected_revision = _integer(body["expected_revision"], field="expected_revision")
        snapshot = self.store.snapshot()
        _require(snapshot["revision"] == expected_revision, "H3 review state changed; reload before exporting")
        _require(snapshot["stats"]["pending"] == 0, "all 961 H3 rows must be decided before export")
        _require(snapshot["stats"]["rejected"] == 0, "rejected H3 rows must be resolved before export")

        modules = workbook._xlsx_imports()
        value = modules["load_workbook"](io.BytesIO(self.packet["workbook_bytes"]))
        sheet = value[workbook.SHEETS[2]]
        columns = {field: workbook.REVIEW_FIELDS.index(field) + 1 for field in workbook.EDITABLE_FIELDS}
        for row_number in range(2, sheet.max_row + 1):
            candidate = sheet.cell(row_number, workbook.REVIEW_FIELDS.index("candidate_row_id") + 1).value
            saved = snapshot["decisions"][candidate]
            for field, column in columns.items():
                sheet.cell(row_number, column).value = saved[field]
        buffer = io.BytesIO()
        value.save(buffer)
        payload = workbook._canonicalize_xlsx(buffer.getvalue())
        stem = f"arlis_39n_coa_h3_reviewed-r{expected_revision:08d}"
        paths = {
            "workbook": self.export_dir / f"{stem}.xlsx",
            "reviewed_csv": self.export_dir / f"{stem}.csv",
            "validator_receipt": self.export_dir / f"{stem}-validator.json",
            "signoff_template": self.export_dir / f"{stem}-signature.json",
        }
        reviewed_workbook = workbook._write_new(paths["workbook"], payload)
        try:
            exported = workbook.export_review(
                reviewed_workbook=reviewed_workbook,
                packet=self.packet,
                reviewed_csv=paths["reviewed_csv"],
                validator_receipt=paths["validator_receipt"],
                signoff_template=paths["signoff_template"],
            )
        except Exception:
            reviewed_workbook.unlink(missing_ok=True)
            raise
        event_payload = {
            "paths": {key: str(path) for key, path in paths.items()},
            "reviewed_workbook_sha256": exported["reviewed_workbook_sha256"],
            "reviewed_csv_sha256": exported["reviewed_csv_sha256"],
            "validator_receipt_sha256": exported["validator_receipt_sha256"],
        }
        try:
            revision = self.store.record_export(expected_revision=expected_revision, payload=event_payload)
        except Exception:
            for path in paths.values():
                path.unlink(missing_ok=True)
            raise
        return {
            "ok": True,
            "revision": revision,
            **event_payload,
            "accountable_signature_required": True,
            "promotion_authorized": False,
        }


class H3ReviewHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 8

    def __init__(self, server_address: tuple[str, int], app: H3ReviewApplication):
        self.app = app
        super().__init__(server_address, H3ReviewRequestHandler)


class H3ReviewRequestHandler(BaseHTTPRequestHandler):
    server: H3ReviewHTTPServer
    server_version = "A1H3Review/1"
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

    def _send_bytes(self, status: int, payload: bytes, *, content_type: str, set_session: bool = False) -> None:
        _require(len(payload) <= MAX_RESPONSE_BYTES, "response exceeds the bounded payload size")
        self.send_response(status)
        self._security_headers(content_type=content_type)
        if set_session:
            self.send_header(
                "Set-Cookie", f"{SESSION_COOKIE}={self.server.app.session_token}; Path=/; HttpOnly; SameSite=Strict"
            )
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(payload)

    def _send_json(self, status: int, value: Any) -> None:
        payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        self._send_bytes(status, payload, content_type="application/json; charset=utf-8")

    def _error(self, status: int, message: str) -> None:
        self._send_json(status, {"error": message})

    def _parse_json(self) -> dict[str, Any]:
        _require(not self.headers.get("Transfer-Encoding"), "chunked request bodies are not accepted")
        _require(
            self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() == "application/json",
            "request Content-Type must be application/json",
        )
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError as exc:
            raise H3ReviewAssistantError("request Content-Length is invalid") from exc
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
            value = json.loads(raw.decode(), object_pairs_hook=pairs_hook)
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise H3ReviewAssistantError("request JSON is invalid") from exc
        _require(not duplicate and isinstance(value, dict), "request JSON must be an object without duplicate keys")
        return value

    def _authorize_api(self, *, write: bool) -> bool:
        if not self._host_valid():
            self._error(HTTPStatus.MISDIRECTED_REQUEST, "invalid loopback Host header")
            return False
        if not self._session_valid():
            self._error(HTTPStatus.FORBIDDEN, "H3 review session is missing or invalid")
            return False
        if write:
            token = self.headers.get("X-A1-CSRF", "")
            if not self._origin_valid() or not secrets.compare_digest(token, self.server.app.csrf_token):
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
                self._send_json(HTTPStatus.OK, {"ok": True, "service": "arlis-coa-h3-review"})
                return
            if parsed.path == "/":
                if not self._host_valid():
                    self._error(HTTPStatus.MISDIRECTED_REQUEST, "invalid loopback Host header")
                    return
                html = (STATIC_ROOT / "index.html").read_text(encoding="utf-8")
                html = html.replace("__A1_CSRF_TOKEN__", self.server.app.csrf_token)
                self._send_bytes(
                    HTTPStatus.OK, html.encode(), content_type="text/html; charset=utf-8", set_session=True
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
                query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True, max_num_fields=12)
                _require(all(len(values) == 1 for values in query.values()), "query fields must be singular")
                self._send_json(
                    HTTPStatus.OK, self.server.app.review_payload({key: values[0] for key, values in query.items()})
                )
                return
            self._error(HTTPStatus.NOT_FOUND, "not found")
        except H3ReviewAssistantError as exc:
            self._error(HTTPStatus.BAD_REQUEST, str(exc))
        except OSError:
            self._error(HTTPStatus.INTERNAL_SERVER_ERROR, "local H3 reviewer asset cannot be read")

    def do_POST(self) -> None:  # noqa: N802
        if not self._authorize_api(write=True):
            return
        try:
            handlers = {
                "/api/decision": self.server.app.save,
                "/api/batch-approve": self.server.app.approve_group,
                "/api/clear": self.server.app.clear,
                "/api/export": self.server.app.export,
            }
            handler = handlers.get(urllib.parse.urlsplit(self.path).path)
            if handler is None:
                self._error(HTTPStatus.NOT_FOUND, "not found")
                return
            self._send_json(HTTPStatus.OK, handler(self._parse_json()))
        except H3ReviewConflictError as exc:
            self._error(HTTPStatus.CONFLICT, str(exc))
        except (H3ReviewAssistantError, workbook.H3WorkbookError) as exc:
            self._error(HTTPStatus.BAD_REQUEST, str(exc))
        except OSError:
            self._error(HTTPStatus.INTERNAL_SERVER_ERROR, "owner-local H3 output could not be written")

    def do_HEAD(self) -> None:  # noqa: N802
        self.do_GET()

    def do_PUT(self) -> None:  # noqa: N802
        self._error(HTTPStatus.METHOD_NOT_ALLOWED, "method not allowed")

    do_DELETE = do_PUT
    do_PATCH = do_PUT


def _validate_static_assets() -> None:
    expected = {"app.js", "index.html", "style.css"}
    actual = {path.name for path in STATIC_ROOT.iterdir() if path.is_file()} if STATIC_ROOT.is_dir() else set()
    _require(actual == expected, "H3 reviewer static asset inventory drifted")
    for name in expected:
        path = STATIC_ROOT / name
        _require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= 128 * 1024, "H3 reviewer asset is invalid")
    combined = "\n".join((STATIC_ROOT / name).read_text(encoding="utf-8") for name in sorted(expected))
    _require("https://" not in combined and "http://" not in combined, "H3 reviewer assets must not load external resources")


def _validate_bind(host: str, port: int) -> None:
    _require(host == "127.0.0.1", "H3 review assistant may bind only to 127.0.0.1")
    _require(1024 <= port <= 65535, "H3 review assistant port is outside the accepted range")


def check_contract() -> dict[str, Any]:
    _validate_static_assets()
    status = json.loads((ROOT / "data/review/arlis_39n_coa_h3_pre_review_status.json").read_text(encoding="utf-8"))
    _require(
        status.get("status") == "PRE_REVIEW_READY_H3_HOLD"
        and status.get("row_count") == status.get("pending_h3_decision_count") == 961
        and status.get("review_tier_counts") == {"P0": 21, "P1": 76, "P2": 661, "P3": 203}
        and status.get("promotion_authorized") is False,
        "public H3 review status is not an eligible pending packet",
    )
    return {
        "schema_version": 1,
        "status": "PASS_LOCAL_H3_REVIEW_ASSISTANT",
        "release_effect": "HOLD_ACCOUNTABLE_H3",
        "row_count": 961,
        "individual_required_count": 21,
        "safe_batch_count": 71,
        "maximum_review_actions": 92,
        "loopback_only": True,
        "automatic_approval": False,
        "accountable_signature_required": True,
        "promotion_authorized": False,
        "assets": {name: _sha256_file(STATIC_ROOT / name) for name in sorted(("app.js", "index.html", "style.css"))},
    }


def build_application(args: argparse.Namespace) -> H3ReviewApplication:
    packet = workbook.load_packet(args.pre_review_csv, args.pre_review_receipt, args.manifest)
    inventory = build_review_inventory(packet)
    validate_current_inventory(inventory)
    state_dir = _owner_directory(args.state_dir)
    store = H3ReviewStore(state_dir / "review.sqlite3", packet, inventory)
    return H3ReviewApplication(packet, inventory, store, export_dir=state_dir / "exports")


def _path_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--pre-review-csv", type=Path, default=DEFAULT_PRE_REVIEW_CSV)
    parser.add_argument("--pre-review-receipt", type=Path, default=DEFAULT_PRE_REVIEW_RECEIPT)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--state-dir", type=Path, default=DEFAULT_STATE_DIR)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    _path_arguments(parser)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check")
    commands.add_parser("status")
    export = commands.add_parser("export")
    export.add_argument("--expected-revision", type=int, required=True)
    serve = commands.add_parser("serve")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=DEFAULT_PORT)
    serve.add_argument("--open", action="store_true")
    args = parser.parse_args(argv)
    try:
        os.umask(0o077)
        if args.command == "check":
            print(json.dumps(check_contract(), ensure_ascii=False, indent=2, sort_keys=True))
            return 0
        app = build_application(args)
        if args.command == "status":
            result = app.store.validate_integrity()
            result.update(app.store.snapshot()["stats"])
            print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
            return 0
        if args.command == "export":
            print(json.dumps(app.export({"expected_revision": args.expected_revision}), ensure_ascii=False, indent=2, sort_keys=True))
            return 0
        _validate_bind(args.host, args.port)
        server = H3ReviewHTTPServer((args.host, args.port), app)
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"[arlis-coa-h3-review] READY {url}", flush=True)
        print(f"[arlis-coa-h3-review] STATE {app.store.path}", flush=True)
        if args.open:
            threading.Timer(0.25, lambda: webbrowser.open(url)).start()
        try:
            server.serve_forever(poll_interval=0.25)
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
        return 0
    except (OSError, H3ReviewAssistantError, workbook.H3WorkbookError, json.JSONDecodeError) as exc:
        print(f"[arlis-coa-h3-review] FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
