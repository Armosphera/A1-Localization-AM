"""Deterministic least-privilege SQL provisioning and value-free proof receipts."""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import stat
from pathlib import Path
from typing import Any

from .canonical import canonical_json, sha256_text
from .contract import MirrorContract
from .errors import ContractError
from .source import ReadOnlySqlExtractor, SqlSourceProfile


PRINCIPAL_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.@#$\\ \-]{0,127}\Z")
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
RECEIPT_KEYS = frozenset(
    {
        "all_required_imported_tables_present",
        "database_read_only",
        "database_role_membership_count",
        "database_updateability",
        "database_wide_select",
        "database_write_capability",
        "financial_values_emitted",
        "imported_table_count",
        "imported_table_set_sha256",
        "inspected_at",
        "known_table_count",
        "mirror_contract_sha256",
        "mirror_version",
        "network_exposed",
        "nonimported_select_capability",
        "object_write_capability",
        "physical_inventory_sha256",
        "physical_table_count",
        "principal_identity_sha256",
        "private_data_emitted",
        "production_certified",
        "profile_binding_sha256",
        "read_only_principal_certified",
        "schema_version",
        "source_access_read_only",
        "source_database_identity_sha256",
        "source_schema_sha256",
        "status",
        "unknown_physical_table_count",
    }
)


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("Armsoft SQL principal receipt contains a duplicate object key")
        result[key] = value
    return result


def _quote_principal(principal: str) -> str:
    if not isinstance(principal, str) or not PRINCIPAL_RE.fullmatch(principal):
        raise ContractError("Armsoft SQL principal name is invalid")
    return f"[{principal}]"


def profile_binding_sha256(profile: SqlSourceProfile) -> str:
    return sha256_text(
        canonical_json(
            {
                "profile_id": profile.profile_id,
                "source_company_code": profile.source_company_code,
                "source_product": profile.source_product,
                "source_version": profile.source_version,
                "source_database_identity_sha256": profile.source_database_identity_sha256,
                "source_schema_sha256": profile.source_schema_sha256,
            }
        )
    )


def render_provisioning_sql(principal: str, contract: MirrorContract | None = None) -> str:
    """Render a DBA-reviewed permission script without creating users or handling passwords."""

    active_contract = contract or MirrorContract.load()
    quoted = _quote_principal(principal)
    literal = principal
    lines = [
        "-- A1 Suite Armsoft least-privilege database-user permissions",
        f"-- mirror_contract_sha256: {active_contract.digest}",
        "-- Run only inside the exact approved Armsoft database as a database security administrator.",
        "-- The login and database user must already exist; this script never handles credentials.",
        "SET NOCOUNT ON;",
        "SET XACT_ABORT ON;",
        f"IF DATABASE_PRINCIPAL_ID(N'{literal}') IS NULL",
        "    THROW 51000, 'A1 Armsoft database principal does not exist', 1;",
        f"IF IS_SRVROLEMEMBER(N'sysadmin', N'{literal}') = 1",
        "    THROW 51001, 'A1 Armsoft principal must not be sysadmin', 1;",
        "IF EXISTS (",
        "    SELECT 1 FROM sys.database_role_members drm",
        "    WHERE drm.member_principal_id = DATABASE_PRINCIPAL_ID(N'" + literal + "')",
        ")",
        "    THROW 51002, 'A1 Armsoft principal must not inherit a database role', 1;",
        "BEGIN TRANSACTION;",
        f"REVOKE SELECT, INSERT, UPDATE, DELETE, EXECUTE, ALTER, CONTROL, TAKE OWNERSHIP TO {quoted};",
        f"REVOKE VIEW DEFINITION TO {quoted};",
    ]
    for table_name in sorted(active_contract.tables):
        lines.append(
            "REVOKE SELECT, INSERT, UPDATE, DELETE, ALTER, CONTROL "
            f"ON OBJECT::[dbo].[{table_name}] TO {quoted};"
        )
    for table_name, table in sorted(active_contract.tables.items()):
        if table.imports_rows:
            lines.append(f"GRANT SELECT ON OBJECT::[dbo].[{table_name}] TO {quoted};")
    lines.extend(
        (
            f"GRANT VIEW DEFINITION TO {quoted};",
            "COMMIT TRANSACTION;",
            "-- Run the A1 principal certification command before enabling synchronization.",
            "",
        )
    )
    return "\n".join(lines)


def validate_provisioning_sql(
    sql: str,
    principal: str,
    contract: MirrorContract | None = None,
) -> None:
    active_contract = contract or MirrorContract.load()
    quoted = _quote_principal(principal)
    if not isinstance(sql, str) or not sql.endswith("\n"):
        raise ContractError("Armsoft SQL provisioning script is not canonical text")
    if f"mirror_contract_sha256: {active_contract.digest}" not in sql:
        raise ContractError("Armsoft SQL provisioning script is not contract-bound")
    forbidden = ("CREATE LOGIN", "ALTER LOGIN", "CREATE USER", "PASSWORD", "DROP USER", "DROP LOGIN")
    if any(token in sql.upper() for token in forbidden):
        raise ContractError("Armsoft SQL provisioning script handles a forbidden credential or principal operation")
    expected_imported = sorted(name for name, table in active_contract.tables.items() if table.imports_rows)
    observed_grants = re.findall(
        rf"^GRANT SELECT ON OBJECT::\[dbo\]\.\[([A-Z0-9_]+)\] TO {re.escape(quoted)};$",
        sql,
        re.MULTILINE,
    )
    observed_revokes = re.findall(
        rf"^REVOKE SELECT, INSERT, UPDATE, DELETE, ALTER, CONTROL ON OBJECT::\[dbo\]\.\[([A-Z0-9_]+)\] "
        rf"TO {re.escape(quoted)};$",
        sql,
        re.MULTILINE,
    )
    if observed_grants != expected_imported or observed_revokes != sorted(active_contract.tables):
        raise ContractError("Armsoft SQL provisioning script table scope is incomplete")
    if sql.count(f"GRANT VIEW DEFINITION TO {quoted};") != 1:
        raise ContractError("Armsoft SQL provisioning script metadata scope is invalid")
    expected_database_revoke = (
        f"REVOKE SELECT, INSERT, UPDATE, DELETE, EXECUTE, ALTER, CONTROL, TAKE OWNERSHIP TO {quoted};"
    )
    if sql.count(expected_database_revoke) != 1 or sql.count(f"REVOKE VIEW DEFINITION TO {quoted};") != 1:
        raise ContractError("Armsoft SQL provisioning script database scope is invalid")
    if "sys.database_role_members" not in sql or "IS_SRVROLEMEMBER" not in sql:
        raise ContractError("Armsoft SQL provisioning script lacks inherited-role guards")


def certify_principal(
    *,
    extractor: ReadOnlySqlExtractor,
    profile: SqlSourceProfile,
    inspected_at: dt.datetime | None = None,
) -> dict[str, Any]:
    receipt = extractor.inspect_principal(profile=profile, inspected_at=inspected_at)
    validate_principal_receipt(receipt, profile=profile, contract=extractor.contract)
    return receipt


def validate_principal_receipt(
    receipt: dict[str, Any],
    *,
    profile: SqlSourceProfile | None = None,
    contract: MirrorContract | None = None,
) -> None:
    active_contract = contract or MirrorContract.load()
    if not isinstance(receipt, dict) or set(receipt) != RECEIPT_KEYS:
        raise ContractError("Armsoft SQL principal receipt shape is invalid")
    if (
        receipt["schema_version"] != 1
        or receipt["status"] != "PASS_READ_ONLY_PRINCIPAL"
        or receipt["mirror_version"] != active_contract.version
        or receipt["mirror_contract_sha256"] != active_contract.digest
        or receipt["known_table_count"] != len(active_contract.tables)
        or receipt["imported_table_count"]
        != sum(table.imports_rows for table in active_contract.tables.values())
    ):
        raise ContractError("Armsoft SQL principal receipt contract identity is invalid")
    for field in (
        "profile_binding_sha256",
        "source_database_identity_sha256",
        "source_schema_sha256",
        "principal_identity_sha256",
        "imported_table_set_sha256",
        "physical_inventory_sha256",
    ):
        if not isinstance(receipt[field], str) or not SHA256_RE.fullmatch(receipt[field]):
            raise ContractError("Armsoft SQL principal receipt contains an invalid digest")
    try:
        inspected_at = dt.datetime.fromisoformat(str(receipt["inspected_at"]).replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractError("Armsoft SQL principal receipt timestamp is invalid") from exc
    if inspected_at.tzinfo is None or inspected_at.utcoffset() is None:
        raise ContractError("Armsoft SQL principal receipt timestamp lacks a timezone")
    if receipt["database_updateability"] not in {"READ_ONLY", "READ_WRITE"}:
        raise ContractError("Armsoft SQL principal receipt database state is invalid")
    if receipt["database_read_only"] is not (receipt["database_updateability"] == "READ_ONLY"):
        raise ContractError("Armsoft SQL principal receipt database read-only flag is inconsistent")
    required_true = (
        "all_required_imported_tables_present",
        "read_only_principal_certified",
        "source_access_read_only",
    )
    required_false = (
        "database_wide_select",
        "database_write_capability",
        "financial_values_emitted",
        "network_exposed",
        "nonimported_select_capability",
        "object_write_capability",
        "private_data_emitted",
        "production_certified",
    )
    if any(receipt[field] is not True for field in required_true) or any(
        receipt[field] is not False for field in required_false
    ):
        raise ContractError("Armsoft SQL principal receipt weakens the security boundary")
    for field in (
        "database_role_membership_count",
        "physical_table_count",
        "unknown_physical_table_count",
    ):
        if isinstance(receipt[field], bool) or not isinstance(receipt[field], int) or receipt[field] < 0:
            raise ContractError("Armsoft SQL principal receipt contains an invalid count")
    if receipt["database_role_membership_count"] != 0:
        raise ContractError("Armsoft SQL principal receipt records inherited database roles")
    if (
        receipt["physical_table_count"] < receipt["imported_table_count"]
        or receipt["unknown_physical_table_count"] > receipt["physical_table_count"]
    ):
        raise ContractError("Armsoft SQL principal receipt table counts are inconsistent")
    expected_imported = sorted(name for name, table in active_contract.tables.items() if table.imports_rows)
    if receipt["imported_table_set_sha256"] != sha256_text(canonical_json(expected_imported)):
        raise ContractError("Armsoft SQL principal receipt imported-table scope is invalid")
    if profile is not None:
        if (
            receipt["profile_binding_sha256"] != profile_binding_sha256(profile)
            or receipt["source_database_identity_sha256"] != profile.source_database_identity_sha256
            or receipt["source_schema_sha256"] != profile.source_schema_sha256
        ):
            raise ContractError("Armsoft SQL principal receipt is bound to another source profile")


def _write_new_owner_only(path: Path, payload: bytes, *, label: str) -> Path:
    candidate = Path(os.path.abspath(os.path.expanduser(str(path))))
    try:
        parent_info = os.lstat(candidate.parent)
    except OSError as exc:
        raise ContractError(f"{label} parent cannot be inspected") from exc
    if (
        candidate.exists()
        or candidate.is_symlink()
        or stat.S_ISLNK(parent_info.st_mode)
        or not stat.S_ISDIR(parent_info.st_mode)
        or parent_info.st_uid != os.getuid()
        or stat.S_IMODE(parent_info.st_mode) & 0o077
    ):
        raise ContractError(f"{label} must be a new file in an owner-only directory")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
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


def write_provisioning_sql(
    path: Path,
    sql: str,
    *,
    principal: str,
    contract: MirrorContract | None = None,
) -> Path:
    validate_provisioning_sql(sql, principal, contract)
    return _write_new_owner_only(path, sql.encode("utf-8"), label="Armsoft SQL provisioning script")


def write_principal_receipt(path: Path, receipt: dict[str, Any]) -> Path:
    validate_principal_receipt(receipt)
    payload = (canonical_json(receipt) + "\n").encode("utf-8")
    return _write_new_owner_only(path, payload, label="Armsoft SQL principal receipt")


def load_principal_receipt(
    path: Path,
    *,
    profile: SqlSourceProfile | None = None,
    contract: MirrorContract | None = None,
) -> dict[str, Any]:
    candidate = Path(os.path.abspath(os.path.expanduser(str(path))))
    try:
        info = os.lstat(candidate)
    except OSError as exc:
        raise ContractError("Armsoft SQL principal receipt cannot be inspected") from exc
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
        raise ContractError("Armsoft SQL principal receipt must be owner-only mode 0600")
    if stat.S_IMODE(info.st_mode) != 0o600 or not 0 < info.st_size <= 64 * 1024:
        raise ContractError("Armsoft SQL principal receipt must be owner-only mode 0600")
    try:
        raw = candidate.read_text(encoding="utf-8")
        after = os.lstat(candidate)
        receipt = json.loads(raw, object_pairs_hook=_strict_object)
    except ContractError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ContractError("Armsoft SQL principal receipt cannot be loaded") from exc
    if (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns) != (
        after.st_dev,
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
    ):
        raise ContractError("Armsoft SQL principal receipt changed while it was read")
    validate_principal_receipt(receipt, profile=profile, contract=contract)
    if raw != canonical_json(receipt) + "\n":
        raise ContractError("Armsoft SQL principal receipt is not canonical JSON")
    return receipt
