"""Approved read-only SQL Server extraction boundary for the Armsoft mirror."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable, Iterable, Protocol, Sequence

from .canonical import canonical_json, json_value, sha256_text
from .contract import FIELD_RE, MirrorContract, TableContract
from .errors import ContractError, SourceError
from .models import (
    ExtractedRow,
    ExtractionBundle,
    InventoryRecord,
    SourceControls,
    TableExtract,
)
from .repository import MirrorRepository


SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
SQL_IDENTIFIER = re.compile(r"[A-Z][A-Z0-9_]{0,63}\Z")
PARENT_FIELDS = {
    "ENTRIES": "fBASE",
    "MTHI": "fBASE",
    "MTINCOMELIST": "fISN",
    "MTMOVELIST": "fISN",
    "PARTIES": "fPARTYBASE",
    "RECEIVEDSERVICELIST": "fISN",
    "RECEIVEDTAXINVOICELIST": "fISN",
}
PRINCIPAL_SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


class CursorProtocol(Protocol):
    description: Sequence[Sequence[Any]] | None

    def execute(self, operation: str, parameters: Sequence[Any] = ()) -> Any: ...

    def fetchone(self) -> Sequence[Any] | None: ...

    def fetchall(self) -> Sequence[Sequence[Any]]: ...

    def fetchmany(self, size: int) -> Sequence[Sequence[Any]]: ...

    def close(self) -> None: ...


class ConnectionProtocol(Protocol):
    autocommit: bool

    def cursor(self) -> CursorProtocol: ...

    def rollback(self) -> None: ...

    def close(self) -> None: ...


@dataclass(frozen=True)
class SqlSourceProfile:
    profile_id: str
    source_company_code: str
    source_product: str
    source_version: str
    source_database_identity_sha256: str
    source_schema_sha256: str
    allow_privileged_restore_lab: bool = False
    approved_read_only: bool = True
    network_exposed: bool = False

    def __post_init__(self) -> None:
        for value in (self.profile_id, self.source_company_code):
            if not isinstance(value, str) or not SAFE_ID.fullmatch(value):
                raise ContractError("Armsoft SQL source profile identity is invalid")
        if (
            not isinstance(self.source_product, str)
            or not 1 <= len(self.source_product.strip()) <= 128
            or any(ord(character) < 32 or ord(character) == 127 for character in self.source_product)
            or not isinstance(self.source_version, str)
            or not 1 <= len(self.source_version.strip()) <= 128
            or any(ord(character) < 32 or ord(character) == 127 for character in self.source_version)
            or "unknown" in self.source_version.casefold()
        ):
            raise ContractError("Armsoft SQL source requires an exact product/version identity")
        if not re.fullmatch(r"[0-9a-f]{64}", self.source_database_identity_sha256):
            raise ContractError("Armsoft SQL source database identity digest is invalid")
        if not re.fullmatch(r"[0-9a-f]{64}", self.source_schema_sha256):
            raise ContractError("Armsoft SQL source schema digest is invalid")
        if (
            not isinstance(self.allow_privileged_restore_lab, bool)
            or not isinstance(self.approved_read_only, bool)
            or not isinstance(self.network_exposed, bool)
            or not self.approved_read_only
            or self.network_exposed
        ):
            raise ContractError("Armsoft SQL source must be approved read-only and not publicly exposed")

    @classmethod
    def load(cls, path: Path) -> "SqlSourceProfile":
        candidate = Path(path).expanduser()
        if not candidate.is_absolute() or candidate.is_symlink():
            raise ContractError("Armsoft SQL profile must be an absolute non-symlink path")
        try:
            info = os.lstat(candidate)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600:
                raise ContractError("Armsoft SQL profile must be owner-only mode 0600")
            payload = json.loads(
                candidate.read_text(encoding="utf-8"),
                object_pairs_hook=_strict_object,
            )
        except ContractError:
            raise
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
            raise ContractError("Armsoft SQL profile cannot be loaded") from exc
        expected = {
            "profile_id",
            "source_company_code",
            "source_product",
            "source_version",
            "source_database_identity_sha256",
            "source_schema_sha256",
            "allow_privileged_restore_lab",
            "approved_read_only",
            "network_exposed",
        }
        if not isinstance(payload, dict) or set(payload) != expected:
            raise ContractError("Armsoft SQL profile shape is invalid")
        return cls(**payload)


def _quote(identifier: str) -> str:
    if not (SQL_IDENTIFIER.fullmatch(identifier) or FIELD_RE.fullmatch(identifier)):
        raise ContractError("Armsoft SQL identifier is outside the static allowlist")
    return f"[{identifier}]"


class ReadOnlySqlExtractor:
    """Extract exact minimized rows through an injected secret-free DB-API connection factory."""

    def __init__(
        self,
        connection_factory: Callable[[], ConnectionProtocol],
        *,
        contract: MirrorContract | None = None,
        batch_size: int = 1000,
    ) -> None:
        if isinstance(batch_size, bool) or not isinstance(batch_size, int) or not 1 <= batch_size <= 10_000:
            raise ContractError("Armsoft SQL fetch batch size is invalid")
        self.connection_factory = connection_factory
        self.contract = contract or MirrorContract.load()
        self.batch_size = batch_size

    def inspect_principal(
        self,
        *,
        profile: SqlSourceProfile,
        inspected_at: dt.datetime | None = None,
    ) -> dict[str, Any]:
        """Return a value-free proof that the current SQL principal is least-privileged."""

        if profile.allow_privileged_restore_lab:
            raise ContractError("Privileged restore-lab access cannot produce a principal certification")
        now = inspected_at or dt.datetime.now(dt.timezone.utc)
        if now.tzinfo is None or now.utcoffset() is None:
            raise ContractError("Armsoft SQL principal inspection timestamp must include a timezone")
        now_text = now.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        connection = self.connection_factory()
        cursor = connection.cursor()
        try:
            connection.autocommit = False
            cursor.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
            updateability = self._assert_read_only(cursor, profile)
            inventory = self._inventory(cursor)
            self._assert_select_scope(cursor, profile, inventory)
            missing = sorted(
                name
                for name, table in self.contract.tables.items()
                if table.imports_rows and name not in {item.table for item in inventory}
            )
            if missing:
                raise SourceError("Armsoft SQL source lacks required imported tables")
            source_schema_sha256 = self._schema_fingerprint(cursor)
            if source_schema_sha256 != profile.source_schema_sha256:
                raise SourceError("Armsoft SQL source schema differs from the approved private profile")
            principal_identity_sha256 = self._principal_identity_sha256(cursor)
            imported_tables = sorted(name for name, table in self.contract.tables.items() if table.imports_rows)
            physical_tables = sorted(item.table for item in inventory)
            unknown_tables = sorted(set(physical_tables) - set(self.contract.tables))
            profile_binding = {
                "profile_id": profile.profile_id,
                "source_company_code": profile.source_company_code,
                "source_product": profile.source_product,
                "source_version": profile.source_version,
                "source_database_identity_sha256": profile.source_database_identity_sha256,
                "source_schema_sha256": profile.source_schema_sha256,
            }
            receipt = {
                "schema_version": 1,
                "status": "PASS_READ_ONLY_PRINCIPAL",
                "inspected_at": now_text,
                "mirror_contract_sha256": self.contract.digest,
                "mirror_version": self.contract.version,
                "profile_binding_sha256": sha256_text(canonical_json(profile_binding)),
                "source_database_identity_sha256": profile.source_database_identity_sha256,
                "source_schema_sha256": source_schema_sha256,
                "principal_identity_sha256": principal_identity_sha256,
                "database_updateability": updateability,
                "database_read_only": updateability == "READ_ONLY",
                "source_access_read_only": True,
                "network_exposed": False,
                "database_wide_select": False,
                "database_write_capability": False,
                "database_role_membership_count": 0,
                "object_write_capability": False,
                "nonimported_select_capability": False,
                "known_table_count": len(self.contract.tables),
                "imported_table_count": len(imported_tables),
                "physical_table_count": len(physical_tables),
                "unknown_physical_table_count": len(unknown_tables),
                "imported_table_set_sha256": sha256_text(canonical_json(imported_tables)),
                "physical_inventory_sha256": sha256_text(
                    canonical_json(
                        [{"table": item.table, "metadata_row_count": item.row_count} for item in inventory]
                    )
                ),
                "all_required_imported_tables_present": True,
                "read_only_principal_certified": True,
                "production_certified": False,
                "private_data_emitted": False,
                "financial_values_emitted": False,
            }
            connection.rollback()
            return receipt
        except Exception:
            try:
                connection.rollback()
            except Exception:
                pass
            raise
        finally:
            try:
                cursor.close()
            finally:
                connection.close()

    def extract(
        self,
        *,
        repository: MirrorRepository,
        profile: SqlSourceProfile,
        extraction_id: str,
        extracted_at: dt.datetime | None = None,
        force_full: bool = False,
        retry_of: str | None = None,
    ) -> ExtractionBundle:
        if not SAFE_ID.fullmatch(extraction_id):
            raise ContractError("Armsoft SQL extraction identity is invalid")
        now = extracted_at or dt.datetime.now(dt.timezone.utc)
        if now.tzinfo is None or now.utcoffset() is None:
            raise ContractError("Armsoft SQL extraction timestamp must include a timezone")
        now = now.astimezone(dt.timezone.utc).replace(microsecond=0)
        now_text = now.isoformat().replace("+00:00", "Z")
        connection = self.connection_factory()
        cursor = connection.cursor()
        try:
            connection.autocommit = False
            cursor.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
            updateability = self._assert_read_only(cursor, profile)
            inventory = self._inventory(cursor)
            self._assert_select_scope(cursor, profile, inventory)
            inventory = self._exact_imported_counts(cursor, inventory)
            inventory_map = {item.table: item.row_count for item in inventory}
            missing = [
                name
                for name, contract in self.contract.tables.items()
                if contract.imports_rows and name not in inventory_map
            ]
            if missing:
                raise SourceError("Armsoft SQL source lacks required imported tables")
            source_schema_sha256 = self._schema_fingerprint(cursor)
            if source_schema_sha256 != profile.source_schema_sha256:
                raise SourceError("Armsoft SQL source schema differs from the approved private profile")
            database_cursor = self._database_rowversion(cursor)
            document_cursor = self._maximum_rowversion(cursor, "DOCUMENTS", "fTS") or database_cursor
            extracts: list[TableExtract] = []
            for table_name, table_contract in sorted(self.contract.tables.items()):
                if not table_contract.imports_rows:
                    continue
                previous = repository.cursor(profile.profile_id, table_name)
                current_cursor = (
                    database_cursor
                    if table_contract.change_strategy == "rowversion"
                    else document_cursor
                    if table_contract.change_strategy == "parent-document"
                    else None
                )
                if (
                    previous is not None
                    and previous.cursor_token is not None
                    and current_cursor is not None
                    and int(current_cursor, 16) < int(previous.cursor_token, 16)
                ):
                    raise SourceError(
                        "Armsoft source cursor regressed from the last published snapshot"
                    )
                full_due = force_full or previous is None or self._full_due(previous.last_full_at, now)
                if table_contract.change_strategy == "full-snapshot":
                    full_due = True
                if full_due:
                    rows = self._select_full(cursor, table_contract, now_text)
                    extracts.append(
                        self._table_extract(
                            table_contract,
                            "full",
                            rows,
                            now_text=now_text,
                            cursor_after=(
                                database_cursor
                                if table_contract.change_strategy == "rowversion"
                                else document_cursor
                                if table_contract.change_strategy == "parent-document"
                                else None
                            ),
                        )
                    )
                    continue
                assert previous is not None
                window_start = self._window_start(previous.changed_at, now)
                if table_contract.change_strategy == "rowversion":
                    rows = self._select_rowversion_delta(cursor, table_contract, previous.cursor_token, now_text)
                    delta_requires_full = self._rowversion_delta_requires_full(
                        repository=repository,
                        profile_id=profile.profile_id,
                        table=table_contract,
                        rows=rows,
                        source_row_count=inventory_map[table_name],
                    )
                    if delta_requires_full:
                        rows = self._select_full(cursor, table_contract, now_text)
                        mode = "full"
                        effective_window_start = None
                    else:
                        mode = "delta"
                        effective_window_start = window_start
                    cursor_after = database_cursor or self._maximum_token(rows) or previous.cursor_token
                    extracts.append(
                        self._table_extract(
                            table_contract,
                            mode,
                            rows,
                            now_text=now_text,
                            cursor_after=cursor_after,
                            window_start=effective_window_start,
                        )
                    )
                elif table_contract.change_strategy == "parent-document":
                    parent_ids = self._changed_document_ids(cursor, previous.cursor_token)
                    rows = self._select_parent_delta(cursor, table_contract, parent_ids, now_text)
                    extracts.append(
                        self._table_extract(
                            table_contract,
                            "parent-delta",
                            rows,
                            now_text=now_text,
                            cursor_after=document_cursor or previous.cursor_token,
                            window_start=window_start,
                            parent_document_ids=tuple(parent_ids),
                        )
                    )
                else:
                    raise SourceError("Armsoft SQL change strategy is not implemented")
            controls = self._controls(cursor, inventory)
            connection.rollback()
            return ExtractionBundle(
                profile_id=profile.profile_id,
                source_company_code=profile.source_company_code,
                source_product=profile.source_product,
                source_version=profile.source_version,
                source_database_identity_sha256=profile.source_database_identity_sha256,
                extracted_at=now_text,
                inventory=tuple(inventory),
                tables=tuple(extracts),
                controls=controls,
                contract_sha256=self.contract.digest,
                extraction_id=extraction_id,
                retry_of=retry_of,
                metadata={
                    "database_read_only": updateability == "READ_ONLY",
                    "source_access_read_only": True,
                    "database_updateability": updateability,
                    "inventory_complete": True,
                    "inventory_count_basis": "exact-imported-metadata-only-nonimported",
                    "least_privilege_select_scope": not profile.allow_privileged_restore_lab,
                    "network_exposed": False,
                    "snapshot_consistent": True,
                    "source_route": "approved-read-only-sql",
                    "schema_verified": True,
                    "source_schema_sha256": source_schema_sha256,
                    "privileged_restore_lab": profile.allow_privileged_restore_lab,
                },
            )
        except Exception:
            try:
                connection.rollback()
            except Exception:
                pass
            raise
        finally:
            try:
                cursor.close()
            finally:
                connection.close()

    def _assert_read_only(self, cursor: CursorProtocol, profile: SqlSourceProfile) -> str:
        cursor.execute(
            "SELECT CAST(DATABASEPROPERTYEX(DB_NAME(), 'Updateability') AS nvarchar(20)), "
            "IS_SRVROLEMEMBER('sysadmin'), IS_MEMBER('db_owner'), "
            "HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE', 'VIEW DEFINITION'), "
            "HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE', 'SELECT'), "
            "HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE', 'INSERT'), "
            "HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE', 'UPDATE'), "
            "HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE', 'DELETE'), "
            "HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE', 'ALTER'), "
            "HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE', 'CONTROL')"
        )
        row = cursor.fetchone()
        if row is None or len(row) != 10:
            raise SourceError("Armsoft SQL read-only capability probe returned no result")
        (
            updateability,
            sysadmin,
            db_owner,
            can_view_definition,
            database_select,
            *database_writes,
        ) = row
        updateability_text = str(updateability).upper()
        if updateability_text not in {"READ_ONLY", "READ_WRITE"}:
            raise SourceError("Armsoft SQL database updateability is invalid")
        if profile.allow_privileged_restore_lab and updateability_text != "READ_ONLY":
            raise SourceError("Privileged Armsoft restore-lab access requires a read-only database")
        if not profile.allow_privileged_restore_lab and (int(sysadmin or 0) == 1 or int(db_owner or 0) == 1):
            raise SourceError("Armsoft SQL production source principal is over-privileged")
        if not profile.allow_privileged_restore_lab and int(can_view_definition or 0) != 1:
            raise SourceError("Armsoft SQL production source principal lacks metadata-only inventory visibility")
        if not profile.allow_privileged_restore_lab and int(database_select or 0) == 1:
            raise SourceError("Armsoft SQL production source principal has database-wide row access")
        if not profile.allow_privileged_restore_lab and any(int(value or 0) == 1 for value in database_writes):
            raise SourceError("Armsoft SQL production source principal has database write capability")
        if not profile.allow_privileged_restore_lab:
            cursor.execute(
                "SELECT r.name FROM sys.database_role_members drm "
                "JOIN sys.database_principals r ON r.principal_id=drm.role_principal_id "
                "WHERE drm.member_principal_id=DATABASE_PRINCIPAL_ID() ORDER BY r.name"
            )
            role_memberships = tuple(str(item[0]) for item in cursor.fetchall())
            if role_memberships:
                raise SourceError("Armsoft SQL production source principal has database role membership")
        return updateability_text

    @staticmethod
    def _principal_identity_sha256(cursor: CursorProtocol) -> str:
        cursor.execute(
            "SELECT LOWER(CONVERT(varchar(64), HASHBYTES('SHA2_256', "
            "CONCAT(COALESCE(SUSER_SNAME(),N''),N'|',COALESCE(USER_NAME(),N''),N'|',"
            "COALESCE(ORIGINAL_LOGIN(),N''))),2))"
        )
        row = cursor.fetchone()
        value = "" if row is None else str(row[0]).lower()
        if not PRINCIPAL_SHA256_RE.fullmatch(value):
            raise SourceError("Armsoft SQL principal identity probe returned no valid digest")
        return value

    def _assert_select_scope(
        self,
        cursor: CursorProtocol,
        profile: SqlSourceProfile,
        inventory: Sequence[InventoryRecord],
    ) -> None:
        if profile.allow_privileged_restore_lab:
            return
        for item in inventory:
            cursor.execute(
                "SELECT HAS_PERMS_BY_NAME(?, 'OBJECT', 'SELECT'), "
                "HAS_PERMS_BY_NAME(?, 'OBJECT', 'INSERT'), "
                "HAS_PERMS_BY_NAME(?, 'OBJECT', 'UPDATE'), "
                "HAS_PERMS_BY_NAME(?, 'OBJECT', 'DELETE'), "
                "HAS_PERMS_BY_NAME(?, 'OBJECT', 'ALTER'), "
                "HAS_PERMS_BY_NAME(?, 'OBJECT', 'CONTROL')",
                tuple(f"dbo.{item.table}" for _ in range(6)),
            )
            permissions = cursor.fetchone()
            if permissions is None or len(permissions) != 6:
                raise SourceError("Armsoft SQL object-permission probe returned no result")
            can_select, *writes = (int(value or 0) for value in permissions)
            imports_rows = self.contract.table(item.table).imports_rows
            if imports_rows and can_select != 1:
                raise SourceError("Armsoft SQL production source principal lacks an imported-table SELECT grant")
            if not imports_rows and can_select == 1:
                raise SourceError("Armsoft SQL production source principal can read a non-imported source table")
            if any(value == 1 for value in writes):
                raise SourceError("Armsoft SQL production source principal has table write capability")

    @staticmethod
    def _inventory(cursor: CursorProtocol) -> list[InventoryRecord]:
        cursor.execute(
            "SELECT UPPER(t.name), COALESCE(SUM(CASE WHEN p.index_id IN (0,1) THEN p.rows ELSE 0 END),0) "
            "FROM sys.tables t LEFT JOIN sys.partitions p ON p.object_id=t.object_id "
            "WHERE SCHEMA_NAME(t.schema_id)='dbo' GROUP BY t.name ORDER BY t.name"
        )
        counts: dict[str, int] = {}
        for table_name, row_count in cursor.fetchall():
            normalized = str(table_name).upper()
            if not SQL_IDENTIFIER.fullmatch(normalized):
                raise SourceError("Armsoft SQL inventory contains an invalid table identity")
            if normalized in counts:
                raise SourceError("Armsoft SQL inventory contains a duplicate table identity")
            if isinstance(row_count, bool) or not isinstance(row_count, int) or row_count < 0:
                raise SourceError("Armsoft SQL metadata row count is invalid")
            counts[normalized] = int(row_count)
        if not counts:
            raise SourceError("Armsoft SQL source-table inventory is empty")
        return [InventoryRecord(name, count) for name, count in sorted(counts.items())]

    def _exact_imported_counts(
        self,
        cursor: CursorProtocol,
        inventory: Sequence[InventoryRecord],
    ) -> list[InventoryRecord]:
        counts = {item.table: item.row_count for item in inventory}
        for normalized in sorted(counts):
            if not self.contract.table(normalized).imports_rows:
                continue
            cursor.execute(f"SELECT COUNT_BIG(*) FROM [dbo].{_quote(normalized)}")
            row = cursor.fetchone()
            if row is None or isinstance(row[0], bool) or not isinstance(row[0], int) or row[0] < 0:
                raise SourceError("Armsoft SQL exact table row count is invalid")
            counts[normalized] = int(row[0])
        return [InventoryRecord(name, count) for name, count in sorted(counts.items())]

    @staticmethod
    def _rowversion_delta_requires_full(
        *,
        repository: MirrorRepository,
        profile_id: str,
        table: TableContract,
        rows: Sequence[ExtractedRow],
        source_row_count: int,
    ) -> bool:
        projected = set(repository.current_identity_hashes(profile_id, table.name))
        for row in rows:
            identity = {field: row.values[field] for field in table.identity}
            projected.add(sha256_text(canonical_json(identity)))
        return len(projected) != source_row_count

    def _schema_fingerprint(self, cursor: CursorProtocol) -> str:
        imported = {name for name, table in self.contract.tables.items() if table.imports_rows}
        cursor.execute(
            "SELECT t.name, c.column_id, c.name, ty.name, c.max_length, c.precision, "
            "c.scale, c.is_nullable FROM sys.tables t "
            "JOIN sys.columns c ON c.object_id=t.object_id "
            "JOIN sys.types ty ON ty.user_type_id=c.user_type_id "
            "WHERE SCHEMA_NAME(t.schema_id)='dbo' ORDER BY t.name, c.column_id"
        )
        rows: list[dict[str, Any]] = []
        seen_fields: dict[str, set[str]] = {name: set() for name in imported}
        for table, column_id, column, type_name, maximum, precision, scale, nullable in cursor.fetchall():
            table_name = str(table).upper()
            if table_name not in imported:
                continue
            column_name = str(column)
            if column_name in seen_fields[table_name]:
                raise SourceError("Armsoft SQL source schema contains a duplicate column identity")
            seen_fields[table_name].add(column_name)
            rows.append(
                {
                    "table": table_name,
                    "column_id": int(column_id),
                    "column": column_name,
                    "type": str(type_name).lower(),
                    "maximum_length": int(maximum),
                    "precision": int(precision),
                    "scale": int(scale),
                    "nullable": bool(nullable),
                }
            )
        for table_name in sorted(imported):
            expected = set(self.contract.table(table_name).fields)
            if not expected <= seen_fields[table_name]:
                raise SourceError("Armsoft SQL source schema lacks a minimized contract column")
        if not rows:
            raise SourceError("Armsoft SQL source schema metadata is empty")
        return sha256_text(canonical_json(rows))

    def _select_full(
        self,
        cursor: CursorProtocol,
        table: TableContract,
        observed_at: str,
    ) -> list[ExtractedRow]:
        columns = ", ".join(_quote(field) for field in table.fields)
        order = ", ".join(_quote(field) for field in table.identity)
        cursor.execute(f"SELECT {columns} FROM [dbo].{_quote(table.name)} ORDER BY {order}")
        return self._fetch_rows(cursor, table, observed_at)

    def _select_rowversion_delta(
        self,
        cursor: CursorProtocol,
        table: TableContract,
        previous_token: str | None,
        observed_at: str,
    ) -> list[ExtractedRow]:
        if previous_token is None:
            raise SourceError("Armsoft rowversion delta has no persisted cursor")
        columns = ", ".join(_quote(field) for field in table.fields)
        order = ", ".join(_quote(field) for field in table.identity)
        cursor.execute(
            f"SELECT {columns} FROM [dbo].{_quote(table.name)} WHERE [fTS] >= ? ORDER BY {order}",
            (bytes.fromhex(previous_token),),
        )
        return self._fetch_rows(cursor, table, observed_at)

    def _select_parent_delta(
        self,
        cursor: CursorProtocol,
        table: TableContract,
        parent_ids: Sequence[str],
        observed_at: str,
    ) -> list[ExtractedRow]:
        if not parent_ids:
            return []
        parent_field = PARENT_FIELDS.get(table.name)
        if parent_field is None:
            raise SourceError("Armsoft parent-document table has no exact parent field")
        result: list[ExtractedRow] = []
        columns = ", ".join(_quote(field) for field in table.fields)
        order = ", ".join(_quote(field) for field in table.identity)
        for offset in range(0, len(parent_ids), 500):
            chunk = parent_ids[offset : offset + 500]
            placeholders = ",".join("?" for _ in chunk)
            cursor.execute(
                f"SELECT {columns} FROM [dbo].{_quote(table.name)} "
                f"WHERE {_quote(parent_field)} IN ({placeholders}) ORDER BY {order}",
                tuple(chunk),
            )
            result.extend(self._fetch_rows(cursor, table, observed_at))
        return result

    def _fetch_rows(
        self,
        cursor: CursorProtocol,
        table: TableContract,
        observed_at: str,
    ) -> list[ExtractedRow]:
        description = cursor.description
        if description is None:
            raise SourceError("Armsoft SQL SELECT returned no column metadata")
        columns = tuple(str(item[0]) for item in description)
        if columns != table.fields:
            raise SourceError("Armsoft SQL SELECT projection drifted from the minimized contract")
        result = []
        while True:
            rows = list(cursor.fetchmany(self.batch_size)) if hasattr(cursor, "fetchmany") else list(cursor.fetchall())
            if not rows:
                break
            for values in rows:
                if len(values) != len(columns):
                    raise SourceError("Armsoft SQL row width differs from the minimized contract")
                payload = {column: json_value(value) for column, value in zip(columns, values, strict=True)}
                token = payload.get("fTS") if table.change_strategy == "rowversion" else None
                result.append(ExtractedRow(values=payload, change_token=token, changed_at=observed_at))
                if len(result) > self.contract.maximum_rows_per_table:
                    raise SourceError("Armsoft SQL table exceeds the bounded row contract")
            if not hasattr(cursor, "fetchmany"):
                break
        return result

    @staticmethod
    def _maximum_rowversion(cursor: CursorProtocol, table: str, field: str) -> str | None:
        cursor.execute(f"SELECT MAX({_quote(field)}) FROM [dbo].{_quote(table)}")
        row = cursor.fetchone()
        if row is None or row[0] is None:
            return None
        value = json_value(row[0])
        if not isinstance(value, str) or not re.fullmatch(r"[A-F0-9]{2,128}", value):
            raise SourceError("Armsoft SQL maximum rowversion is invalid")
        return value

    @staticmethod
    def _database_rowversion(cursor: CursorProtocol) -> str:
        cursor.execute("SELECT CONVERT(varbinary(8), @@DBTS)")
        row = cursor.fetchone()
        if row is None or row[0] is None:
            raise SourceError("Armsoft SQL database rowversion is unavailable")
        value = json_value(row[0])
        if not isinstance(value, str) or not re.fullmatch(r"[A-F0-9]{16}", value):
            raise SourceError("Armsoft SQL database rowversion is invalid")
        return value

    @staticmethod
    def _changed_document_ids(cursor: CursorProtocol, previous_token: str | None) -> list[str]:
        if previous_token is None:
            raise SourceError("Armsoft parent-document delta has no persisted cursor")
        cursor.execute(
            "SELECT CONVERT(varchar(36), [fISN]) FROM [dbo].[DOCUMENTS] WHERE [fTS] >= ? ORDER BY [fISN]",
            (bytes.fromhex(previous_token),),
        )
        result = [str(row[0]).upper() for row in cursor.fetchall()]
        if any(
            not re.fullmatch(
                r"[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}",
                value,
            )
            for value in result
        ):
            raise SourceError("Armsoft changed-document query returned an invalid source identity")
        if len(result) != len(set(result)):
            raise SourceError("Armsoft changed-document query returned duplicate identities")
        return result

    @staticmethod
    def _maximum_token(rows: Iterable[ExtractedRow]) -> str | None:
        values = [row.change_token for row in rows if row.change_token is not None]
        return max(values, default=None)

    def _table_extract(
        self,
        table: TableContract,
        mode: str,
        rows: Sequence[ExtractedRow],
        *,
        now_text: str,
        cursor_after: str | None,
        window_start: str | None = None,
        parent_document_ids: tuple[str, ...] = (),
    ) -> TableExtract:
        return TableExtract(
            table=table.name,
            mode=mode,
            rows=tuple(rows),
            schema_columns=table.fields,
            cursor_after=cursor_after,
            cursor_changed_at=now_text,
            window_start=window_start,
            window_end=now_text,
            parent_document_ids=parent_document_ids,
        )

    def _controls(
        self,
        cursor: CursorProtocol,
        inventory: Sequence[InventoryRecord],
    ) -> SourceControls:
        queries = {
            "journal_debit": "SELECT COALESCE(SUM([fSUMM]),0) FROM [dbo].[ENTRIES] WHERE [fDBCR]=0",
            "journal_credit": "SELECT COALESCE(SUM([fSUMM]),0) FROM [dbo].[ENTRIES] WHERE [fDBCR]=1",
            "supplier": "SELECT COALESCE(SUM([fREM]),0) FROM [dbo].[ACCREST] WHERE [fPARTID]>=0",
            "invoice": "SELECT COALESCE(SUM([fTOTALSUM]),0) FROM [dbo].[RECEIVEDTAXINVOICELIST]",
            "product": "SELECT COALESCE(SUM([fSUMMA]),0) FROM [dbo].[RECEIVEDTAXINVOICELIST]",
        }
        values: dict[str, Decimal] = {}
        for name, query in queries.items():
            cursor.execute(query)
            row = cursor.fetchone()
            if row is None:
                raise SourceError("Armsoft SQL source control query returned no value")
            values[name] = Decimal(str(row[0]))
            if not values[name].is_finite():
                raise SourceError("Armsoft SQL source control is non-finite")
        return SourceControls(
            table_row_counts={item.table: item.row_count for item in inventory},
            journal_debit_total=values["journal_debit"],
            journal_credit_total=values["journal_credit"],
            supplier_balance_total=values["supplier"],
            invoice_total=values["invoice"],
            product_line_total=values["product"],
        )

    def _full_due(self, last_full_at: str | None, now: dt.datetime) -> bool:
        if last_full_at is None:
            return True
        try:
            parsed = dt.datetime.fromisoformat(last_full_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise SourceError("Persisted Armsoft full-scan cursor is invalid") from exc
        return now - parsed >= dt.timedelta(days=self.contract.full_scan_interval_days)

    def _window_start(self, changed_at: str | None, now: dt.datetime) -> str:
        if changed_at is None:
            parsed = now
        else:
            try:
                parsed = dt.datetime.fromisoformat(changed_at.replace("Z", "+00:00"))
            except ValueError as exc:
                raise SourceError("Persisted Armsoft cursor timestamp is invalid") from exc
        return (
            (parsed - dt.timedelta(seconds=self.contract.overlap_seconds))
            .astimezone(dt.timezone.utc)
            .isoformat(timespec="seconds")
            .replace("+00:00", "Z")
        )


def database_identity_sha256(server_identity: str, database_identity: str, backup_sha256: str) -> str:
    """Bind a private profile to approved non-secret source identities without storing them."""

    values = (server_identity.strip(), database_identity.strip(), backup_sha256.strip())
    if any(not value for value in values) or not re.fullmatch(r"[0-9a-f]{64}", values[2]):
        raise ContractError("Armsoft database identity inputs are incomplete")
    return hashlib.sha256("\x1f".join(values).encode("utf-8")).hexdigest()
