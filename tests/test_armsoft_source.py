"""Read-only SQL extraction and physical-schema contract regressions."""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = ROOT / "connectors" / "a1_armsoft_mirror"
sys.path.insert(0, str(PACKAGE_ROOT))

from a1_armsoft_mirror import (  # noqa: E402
    ExtractedRow,
    MirrorContract,
    MirrorRepository,
    ReadOnlySqlExtractor,
    SqlSourceProfile,
    SyncEngine,
)
from a1_armsoft_mirror.errors import ContractError, SourceError  # noqa: E402
from a1_armsoft_mirror.worker import OdbcSecret, enqueue_daily_from_env  # noqa: E402


TABLE_RE = re.compile(r"FROM \[dbo\]\.\[([A-Z0-9_]+)\]")


def physical_schema(contract: MirrorContract) -> list[tuple]:
    rows = []
    for table_name, table in sorted(contract.tables.items()):
        if not table.imports_rows:
            continue
        for column_id, field in enumerate(table.fields, start=1):
            data_type = "timestamp" if field == "fTS" else "nvarchar"
            rows.append((table_name, column_id, field, data_type, 8 if field == "fTS" else 510, 0, 0, False))
    return rows


class FakeCursor:
    def __init__(
        self,
        contract: MirrorContract,
        *,
        schema_rows: list[tuple],
        updateability: str = "READ_WRITE",
        can_view_definition: int = 1,
        database_select: int = 0,
        database_writes: tuple[int, ...] = (0, 0, 0, 0, 0),
        database_roles: tuple[str, ...] = (),
        table_select_overrides: dict[str, int] | None = None,
        table_writes: tuple[int, ...] = (0, 0, 0, 0, 0),
        extra_tables: tuple[str, ...] = (),
        fail_table: str | None = None,
        database_rowversion: bytes = bytes.fromhex("0000000000000020"),
        document_rowversion: bytes | None = None,
    ) -> None:
        self.contract = contract
        self.schema_rows = schema_rows
        self.updateability = updateability
        self.can_view_definition = can_view_definition
        self.database_select = database_select
        self.database_writes = database_writes
        self.database_roles = database_roles
        self.table_select_overrides = table_select_overrides or {}
        self.table_writes = table_writes
        self.extra_tables = extra_tables
        self.fail_table = fail_table
        self.database_rowversion = database_rowversion
        self.document_rowversion = document_rowversion
        self.description = None
        self._rows: list[tuple] = []
        self._position = 0
        self.closed = False
        self.operations: list[tuple[str, tuple]] = []

    def execute(self, operation: str, parameters=()):
        self.operations.append((operation, tuple(parameters)))
        self.description = None
        self._rows = []
        self._position = 0
        if operation.startswith("SET TRANSACTION"):
            return self
        if "DATABASEPROPERTYEX" in operation:
            self._rows = [
                (
                    self.updateability,
                    0,
                    0,
                    self.can_view_definition,
                    self.database_select,
                    *self.database_writes,
                )
            ]
            return self
        if "FROM sys.database_role_members" in operation:
            self._rows = [(role,) for role in self.database_roles]
            return self
        if "HASHBYTES('SHA2_256'" in operation:
            self._rows = [("b" * 64,)]
            return self
        if "HAS_PERMS_BY_NAME(?, 'OBJECT'" in operation:
            table_name = str(parameters[0]).split(".", 1)[-1].upper()
            default_select = int(self.contract.table(table_name).imports_rows)
            can_select = self.table_select_overrides.get(table_name, default_select)
            self._rows = [(can_select, *self.table_writes)]
            return self
        if "LEFT JOIN sys.partitions" in operation:
            self._rows = [(name, 0) for name in sorted((*self.contract.tables, *self.extra_tables))]
            return self
        if operation.startswith("SELECT COUNT_BIG(*)"):
            self._rows = [(0,)]
            return self
        if "JOIN sys.columns" in operation:
            self._rows = list(self.schema_rows)
            return self
        if "@@DBTS" in operation:
            self._rows = [(self.database_rowversion,)]
            return self
        if operation.startswith("SELECT MAX("):
            self._rows = [(self.document_rowversion,)]
            return self
        if "CONVERT(varchar(36), [fISN])" in operation:
            self._rows = []
            return self
        if "COALESCE(SUM([fSUMM])" in operation or "COALESCE(SUM([fREM])" in operation:
            self._rows = [(Decimal("0"),)]
            return self
        if "COALESCE(SUM([fTOTALSUM])" in operation or "COALESCE(SUM([fSUMMA])" in operation:
            self._rows = [(Decimal("0"),)]
            return self
        match = TABLE_RE.search(operation)
        if match:
            table_name = match.group(1)
            if self.fail_table == table_name:
                raise SourceError("synthetic source interruption")
            fields = self.contract.table(table_name).fields
            self.description = tuple((field,) for field in fields)
            self._rows = []
            return self
        raise AssertionError(f"unexpected SQL in fake source: {operation}")

    def fetchone(self):
        if self._position >= len(self._rows):
            return None
        row = self._rows[self._position]
        self._position += 1
        return row

    def fetchall(self):
        result = self._rows[self._position :]
        self._position = len(self._rows)
        return result

    def fetchmany(self, size: int):
        result = self._rows[self._position : self._position + size]
        self._position += len(result)
        return result

    def close(self):
        self.closed = True


class FakeConnection:
    def __init__(self, cursor: FakeCursor) -> None:
        self.active_cursor = cursor
        self.autocommit = True
        self.rollback_count = 0
        self.closed = False

    def cursor(self):
        return self.active_cursor

    def rollback(self):
        self.rollback_count += 1

    def close(self):
        self.closed = True


def schema_sha256(contract: MirrorContract, schema_rows: list[tuple]) -> str:
    cursor = FakeCursor(contract, schema_rows=schema_rows)
    return ReadOnlySqlExtractor(lambda: FakeConnection(cursor), contract=contract)._schema_fingerprint(cursor)


def profile(contract: MirrorContract, schema_rows: list[tuple]) -> SqlSourceProfile:
    return SqlSourceProfile(
        profile_id="synthetic-source",
        source_company_code="SYNTHETIC-SOURCE",
        source_product="Armsoft Accountant synthetic source",
        source_version="SYNTHETIC-7.3.33",
        source_database_identity_sha256="a" * 64,
        source_schema_sha256=schema_sha256(contract, schema_rows),
        approved_read_only=True,
        network_exposed=False,
    )


def private_repository() -> tuple[tempfile.TemporaryDirectory, MirrorRepository]:
    temporary = tempfile.TemporaryDirectory(prefix="a1-armsoft-source-")
    root = Path(temporary.name)
    os.chmod(root, 0o700)
    return temporary, MirrorRepository(root / "mirror.sqlite3")


def test_exact_physical_schema_and_read_only_principal_support_incremental_empty_sync():
    contract = MirrorContract.load()
    schema_rows = physical_schema(contract)
    source_profile = profile(contract, schema_rows)
    temporary, repository = private_repository()
    try:
        first_connection = FakeConnection(FakeCursor(contract, schema_rows=schema_rows))
        first = ReadOnlySqlExtractor(lambda: first_connection, contract=contract).extract(
            repository=repository,
            profile=source_profile,
            extraction_id="source-empty-full",
            extracted_at=dt.datetime(2026, 7, 15, tzinfo=dt.timezone.utc),
        )
        first_result = SyncEngine(repository, contract).sync(first)
        second_connection = FakeConnection(FakeCursor(contract, schema_rows=schema_rows))
        second = ReadOnlySqlExtractor(lambda: second_connection, contract=contract).extract(
            repository=repository,
            profile=source_profile,
            extraction_id="source-empty-delta",
            extracted_at=dt.datetime(2026, 7, 16, tzinfo=dt.timezone.utc),
        )
        second_result = SyncEngine(repository, contract).sync(second)

        assert first_result.published
        assert second_result.published
        assert any(item.mode == "delta" for item in second.tables)
        assert any(item.mode == "full" for item in second.tables)
        assert not any(item.mode == "parent-delta" for item in second.tables)
        rowversion_deltas = [
            item
            for item in second.tables
            if contract.table(item.table).change_strategy == "rowversion"
            and item.mode == "delta"
        ]
        assert rowversion_deltas
        assert {
            item.window_start for item in rowversion_deltas
        } == {"2026-07-14T00:00:00Z"}
        assert all(item.cursor_after is not None for item in rowversion_deltas)
        assert any(
            "WHERE [fTS] >= ?" in operation
            for operation, _parameters in second_connection.active_cursor.operations
        )
        assert first.metadata["source_schema_sha256"] == source_profile.source_schema_sha256
        assert first.metadata["source_access_read_only"] is True
        assert first.metadata["inventory_count_basis"] == "exact-imported-metadata-only-nonimported"
        assert first.metadata["least_privilege_select_scope"] is True
        exact_count_tables = {
            TABLE_RE.search(operation).group(1)
            for operation, _parameters in first_connection.active_cursor.operations
            if operation.startswith("SELECT COUNT_BIG(*)")
        }
        assert exact_count_tables == {name for name, table in contract.tables.items() if table.imports_rows}
        operations = first_connection.active_cursor.operations
        last_permission_probe = max(
            index
            for index, (operation, _parameters) in enumerate(operations)
            if "HAS_PERMS_BY_NAME(?, 'OBJECT'" in operation
        )
        first_exact_count = min(
            index
            for index, (operation, _parameters) in enumerate(operations)
            if operation.startswith("SELECT COUNT_BIG(*)")
        )
        assert last_permission_probe < first_exact_count
        assert first_connection.rollback_count == 1 and first_connection.closed
        assert second_connection.rollback_count == 1 and second_connection.closed
    finally:
        temporary.cleanup()


def test_rowversion_count_guard_forces_full_scan_when_a_source_row_was_deleted():
    contract = MirrorContract.load()
    table = contract.table("DOCUMENTS")

    class ExistingRows:
        @staticmethod
        def current_identity_hashes(_profile_id, _table):
            return frozenset({"a" * 64})

    requires_full = ReadOnlySqlExtractor._rowversion_delta_requires_full(
        repository=ExistingRows(),
        profile_id="synthetic-source",
        table=table,
        rows=(),
        source_row_count=0,
    )
    accepts_increment = ReadOnlySqlExtractor._rowversion_delta_requires_full(
        repository=ExistingRows(),
        profile_id="synthetic-source",
        table=table,
        rows=(
            ExtractedRow(
                values={field: ("a" * 64 if field == "fISN" else "") for field in table.fields},
                change_token="00",
            ),
        ),
        source_row_count=2,
    )

    assert requires_full is True
    assert accepts_increment is False


def test_odbc_secret_rejects_invalid_port_and_control_characters():
    baseline = {
        "driver": "ODBC Driver 18 for SQL Server",
        "server": "127.0.0.1,1433",
        "database": "Synthetic",
        "username": "reader",
        "password": "synthetic-secret",
        "encrypt": True,
        "trust_server_certificate": False,
    }
    OdbcSecret(**baseline).validate(restore_lab=False)
    with pytest.raises(ContractError, match="port"):
        OdbcSecret(**{**baseline, "server": "127.0.0.1,99999"}).validate(restore_lab=False)
    with pytest.raises(ContractError, match="password"):
        OdbcSecret(**{**baseline, "password": "line\nbreak"}).validate(restore_lab=False)


def test_physical_schema_drift_fails_before_publication_and_closes_source():
    contract = MirrorContract.load()
    baseline = physical_schema(contract)
    source_profile = profile(contract, baseline)
    drifted = [(*row[:3], "int", *row[4:]) if row[0:3] == ("DOCUMENTS", 1, "fISN") else row for row in baseline]
    connection = FakeConnection(FakeCursor(contract, schema_rows=drifted))
    temporary, repository = private_repository()
    try:
        with pytest.raises(SourceError, match="schema differs"):
            ReadOnlySqlExtractor(lambda: connection, contract=contract).extract(
                repository=repository,
                profile=source_profile,
                extraction_id="source-schema-drift",
            )
        assert repository.status(source_profile.profile_id)["latest_publication"] is None
        assert connection.rollback_count == 1 and connection.closed
    finally:
        temporary.cleanup()


def test_production_source_principal_with_any_table_write_permission_is_rejected():
    contract = MirrorContract.load()
    schema_rows = physical_schema(contract)
    source_profile = profile(contract, schema_rows)
    connection = FakeConnection(FakeCursor(contract, schema_rows=schema_rows, table_writes=(0, 1, 0, 0, 0)))
    temporary, repository = private_repository()
    try:
        with pytest.raises(SourceError, match="table write capability"):
            ReadOnlySqlExtractor(lambda: connection, contract=contract).extract(
                repository=repository,
                profile=source_profile,
                extraction_id="source-write-principal",
            )
        assert connection.rollback_count == 1 and connection.closed
    finally:
        temporary.cleanup()


def test_production_source_principal_with_database_wide_select_is_rejected():
    contract = MirrorContract.load()
    schema_rows = physical_schema(contract)
    source_profile = profile(contract, schema_rows)
    connection = FakeConnection(FakeCursor(contract, schema_rows=schema_rows, database_select=1))
    temporary, repository = private_repository()
    try:
        with pytest.raises(SourceError, match="database-wide row access"):
            ReadOnlySqlExtractor(lambda: connection, contract=contract).extract(
                repository=repository,
                profile=source_profile,
                extraction_id="source-database-select-principal",
            )
        assert connection.rollback_count == 1 and connection.closed
    finally:
        temporary.cleanup()


def test_production_source_principal_with_inherited_database_role_is_rejected():
    contract = MirrorContract.load()
    schema_rows = physical_schema(contract)
    source_profile = profile(contract, schema_rows)
    connection = FakeConnection(
        FakeCursor(contract, schema_rows=schema_rows, database_roles=("db_datareader",))
    )
    temporary, repository = private_repository()
    try:
        with pytest.raises(SourceError, match="database role membership"):
            ReadOnlySqlExtractor(lambda: connection, contract=contract).extract(
                repository=repository,
                profile=source_profile,
                extraction_id="source-role-principal",
            )
        assert connection.rollback_count == 1 and connection.closed
    finally:
        temporary.cleanup()


def test_production_source_principal_with_nonimported_table_select_is_rejected():
    contract = MirrorContract.load()
    schema_rows = physical_schema(contract)
    source_profile = profile(contract, schema_rows)
    connection = FakeConnection(
        FakeCursor(
            contract,
            schema_rows=schema_rows,
            table_select_overrides={"EMPLOYEES": 1},
        )
    )
    temporary, repository = private_repository()
    try:
        with pytest.raises(SourceError, match="non-imported source table"):
            ReadOnlySqlExtractor(lambda: connection, contract=contract).extract(
                repository=repository,
                profile=source_profile,
                extraction_id="source-nonimported-select-principal",
            )
        assert connection.rollback_count == 1 and connection.closed
    finally:
        temporary.cleanup()


def test_source_interruption_rolls_back_closes_and_leaves_cursor_unchanged():
    contract = MirrorContract.load()
    schema_rows = physical_schema(contract)
    source_profile = profile(contract, schema_rows)
    connection = FakeConnection(FakeCursor(contract, schema_rows=schema_rows, fail_table="DOCUMENTS"))
    temporary, repository = private_repository()
    try:
        with pytest.raises(SourceError, match="synthetic source interruption"):
            ReadOnlySqlExtractor(lambda: connection, contract=contract).extract(
                repository=repository,
                profile=source_profile,
                extraction_id="source-interrupted",
            )
        assert repository.cursor(source_profile.profile_id, "DOCUMENTS") is None
        assert connection.rollback_count == 1 and connection.closed
    finally:
        temporary.cleanup()


def test_source_cursor_regression_is_rejected_before_a_new_bundle_is_published():
    contract = MirrorContract.load()
    schema_rows = physical_schema(contract)
    source_profile = profile(contract, schema_rows)
    temporary, repository = private_repository()
    try:
        first_connection = FakeConnection(
            FakeCursor(
                contract,
                schema_rows=schema_rows,
                database_rowversion=bytes.fromhex("0000000000000020"),
            )
        )
        first_bundle = ReadOnlySqlExtractor(
            lambda: first_connection, contract=contract
        ).extract(
            repository=repository,
            profile=source_profile,
            extraction_id="source-cursor-baseline",
            extracted_at=dt.datetime(2026, 7, 15, tzinfo=dt.timezone.utc),
        )
        first = SyncEngine(repository, contract).sync(first_bundle)
        cursor_before = repository.cursor(source_profile.profile_id, "DOCUMENTS")
        regressed_connection = FakeConnection(
            FakeCursor(
                contract,
                schema_rows=schema_rows,
                database_rowversion=bytes.fromhex("0000000000000010"),
            )
        )

        with pytest.raises(SourceError, match="cursor regressed"):
            ReadOnlySqlExtractor(lambda: regressed_connection, contract=contract).extract(
                repository=repository,
                profile=source_profile,
                extraction_id="source-cursor-regressed",
                extracted_at=dt.datetime(2026, 7, 16, tzinfo=dt.timezone.utc),
            )

        assert first.published
        assert repository.cursor(source_profile.profile_id, "DOCUMENTS") == cursor_before
        assert regressed_connection.rollback_count == 1 and regressed_connection.closed
    finally:
        temporary.cleanup()


def test_daily_schedule_requires_owner_approval_and_activation_receipt():
    contract = MirrorContract.load()
    schema_rows = physical_schema(contract)
    source_profile = profile(contract, schema_rows)
    temporary, repository = private_repository()
    root = Path(temporary.name)
    profile_path = root / "profile.json"
    profile_path.write_text(
        json.dumps(
            {
                "profile_id": source_profile.profile_id,
                "source_company_code": source_profile.source_company_code,
                "source_product": source_profile.source_product,
                "source_version": source_profile.source_version,
                "source_database_identity_sha256": source_profile.source_database_identity_sha256,
                "source_schema_sha256": source_profile.source_schema_sha256,
                "allow_privileged_restore_lab": False,
                "approved_read_only": True,
                "network_exposed": False,
            }
        ),
        encoding="utf-8",
    )
    os.chmod(profile_path, 0o600)
    environment = {
        "A1_ARMSOFT_PROFILE_FILE": str(profile_path),
        "A1_ARMSOFT_MIRROR_DB": str(repository.path),
        "A1_ARMSOFT_WORKER_ACTOR": "synthetic-owner",
    }
    try:
        with pytest.raises(ContractError, match="not owner-approved"):
            enqueue_daily_from_env(environment)
        with pytest.raises(ContractError, match="environment is incomplete"):
            enqueue_daily_from_env({**environment, "A1_ARMSOFT_SCHEDULED_SYNC_APPROVED": "true"})
    finally:
        temporary.cleanup()


@pytest.mark.parametrize(
    "payload",
    (
        (
            '{"profile_id":"profile-a","profile_id":"profile-b",'
            '"source_company_code":"SYNTHETIC-COMPANY",'
            '"source_product":"Armsoft Accountant synthetic fixture",'
            '"source_version":"SYNTHETIC-7.3.33",'
            '"source_database_identity_sha256":"' + ("a" * 64) + '",'
            '"source_schema_sha256":"' + ("b" * 64) + '",'
            '"allow_privileged_restore_lab":false,'
            '"approved_read_only":true,"network_exposed":false}'
        ),
        json.dumps(
            {
                "profile_id": "synthetic-profile",
                "source_company_code": "SYNTHETIC-COMPANY",
                "source_product": "Armsoft Accountant synthetic fixture",
                "source_version": "SYNTHETIC-7.3.33",
                "source_database_identity_sha256": "a" * 64,
                "source_schema_sha256": "b" * 64,
                "allow_privileged_restore_lab": "false",
                "approved_read_only": True,
                "network_exposed": False,
            }
        ),
    ),
)
def test_source_profile_rejects_duplicate_keys_and_non_boolean_safety_flags(payload):
    temporary = tempfile.TemporaryDirectory(prefix="a1-armsoft-profile-")
    try:
        path = Path(temporary.name) / "profile.json"
        path.write_text(payload, encoding="utf-8")
        os.chmod(path, 0o600)
        with pytest.raises(ContractError):
            SqlSourceProfile.load(path)
    finally:
        temporary.cleanup()
