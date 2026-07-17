"""Value objects passed between the deterministic extraction and mirror planes."""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Mapping

from .canonical import canonical_json, digest, timestamp_text
from .contract import TABLE_RE
from .errors import ContractError


SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
SAFE_VERSION = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+() /:-]{0,127}\Z")
CURSOR_RE = re.compile(r"[A-F0-9]{2,128}\Z")


@dataclass(frozen=True)
class InventoryRecord:
    table: str
    row_count: int

    def __post_init__(self) -> None:
        if not TABLE_RE.fullmatch(self.table):
            raise ContractError("Armsoft inventory table identity is invalid")
        if isinstance(self.row_count, bool) or not isinstance(self.row_count, int) or self.row_count < 0:
            raise ContractError("Armsoft inventory row count is invalid")


@dataclass(frozen=True)
class ExtractedRow:
    values: Mapping[str, Any]
    change_token: str | None = None
    changed_at: str | None = None
    deleted: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.values, Mapping):
            raise ContractError("Armsoft extracted row must be an object")
        if self.change_token is not None and not CURSOR_RE.fullmatch(self.change_token):
            raise ContractError("Armsoft row change token is invalid")
        if self.changed_at is not None:
            timestamp_text(self.changed_at, field="changed_at")
        canonical_json(dict(self.values))


@dataclass(frozen=True)
class TableExtract:
    table: str
    mode: str
    rows: tuple[ExtractedRow, ...]
    schema_columns: tuple[str, ...]
    cursor_after: str | None
    cursor_changed_at: str | None
    window_start: str | None
    window_end: str
    parent_document_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not TABLE_RE.fullmatch(self.table):
            raise ContractError("Armsoft extract table identity is invalid")
        if self.mode not in {"full", "delta", "parent-delta"}:
            raise ContractError("Armsoft extract mode is invalid")
        if not isinstance(self.rows, tuple) or not isinstance(self.schema_columns, tuple):
            raise ContractError("Armsoft extract rows and columns must be immutable tuples")
        if len(set(self.schema_columns)) != len(self.schema_columns):
            raise ContractError("Armsoft extract schema contains duplicate columns")
        if self.cursor_after is not None and not CURSOR_RE.fullmatch(self.cursor_after):
            raise ContractError("Armsoft extract cursor is invalid")
        if self.cursor_changed_at is not None:
            timestamp_text(self.cursor_changed_at, field="cursor_changed_at")
        if self.window_start is not None:
            timestamp_text(self.window_start, field="window_start")
        timestamp_text(self.window_end, field="window_end")
        if self.mode == "parent-delta" and self.rows and not self.parent_document_ids:
            raise ContractError("Non-empty parent-delta extracts require exact parent document identities")


@dataclass(frozen=True)
class SourceControls:
    table_row_counts: Mapping[str, int]
    journal_debit_total: Decimal
    journal_credit_total: Decimal
    supplier_balance_total: Decimal
    invoice_total: Decimal
    product_line_total: Decimal

    def __post_init__(self) -> None:
        if not isinstance(self.table_row_counts, Mapping):
            raise ContractError("Armsoft source row-count controls are invalid")
        for table, count in self.table_row_counts.items():
            InventoryRecord(str(table), count)
        for value in (
            self.journal_debit_total,
            self.journal_credit_total,
            self.supplier_balance_total,
            self.invoice_total,
            self.product_line_total,
        ):
            if not isinstance(value, Decimal) or not value.is_finite():
                raise ContractError("Armsoft source monetary control is invalid")


@dataclass(frozen=True)
class ExtractionBundle:
    profile_id: str
    source_company_code: str
    source_product: str
    source_version: str
    source_database_identity_sha256: str
    extracted_at: str
    inventory: tuple[InventoryRecord, ...]
    tables: tuple[TableExtract, ...]
    controls: SourceControls
    contract_sha256: str
    extraction_id: str
    retry_of: str | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for value in (self.profile_id, self.source_company_code, self.extraction_id):
            if not isinstance(value, str) or not SAFE_ID.fullmatch(value):
                raise ContractError("Armsoft extraction identity is invalid")
        for value in (self.source_product, self.source_version):
            if not isinstance(value, str) or not SAFE_VERSION.fullmatch(value):
                raise ContractError("Armsoft source product/version identity is invalid")
        if not re.fullmatch(r"[0-9a-f]{64}", self.source_database_identity_sha256):
            raise ContractError("Armsoft source database identity digest is invalid")
        if not re.fullmatch(r"[0-9a-f]{64}", self.contract_sha256):
            raise ContractError("Armsoft source contract digest is invalid")
        timestamp_text(self.extracted_at, field="extracted_at")
        if self.retry_of is not None and not SAFE_ID.fullmatch(self.retry_of):
            raise ContractError("Armsoft retry identity is invalid")
        inventory_names = [item.table for item in self.inventory]
        table_names = [item.table for item in self.tables]
        if len(set(inventory_names)) != len(inventory_names) or len(set(table_names)) != len(table_names):
            raise ContractError("Armsoft extraction contains duplicate table identities")
        if set(self.controls.table_row_counts) != set(inventory_names):
            raise ContractError("Armsoft inventory and source row-count controls differ")
        canonical_json(dict(self.metadata))

    @property
    def content_sha256(self) -> str:
        return digest(
            {
                "profile_id": self.profile_id,
                "source_company_code": self.source_company_code,
                "source_product": self.source_product,
                "source_version": self.source_version,
                "source_database_identity_sha256": self.source_database_identity_sha256,
                "extracted_at": self.extracted_at,
                "inventory": [item.__dict__ for item in self.inventory],
                "tables": [
                    {
                        "table": table.table,
                        "mode": table.mode,
                        "schema_columns": list(table.schema_columns),
                        "cursor_after": table.cursor_after,
                        "cursor_changed_at": table.cursor_changed_at,
                        "window_start": table.window_start,
                        "window_end": table.window_end,
                        "parent_document_ids": list(table.parent_document_ids),
                        "rows": [
                            {
                                "values": dict(row.values),
                                "change_token": row.change_token,
                                "changed_at": row.changed_at,
                                "deleted": row.deleted,
                            }
                            for row in table.rows
                        ],
                    }
                    for table in self.tables
                ],
                "controls": {
                    "table_row_counts": dict(self.controls.table_row_counts),
                    "journal_debit_total": str(self.controls.journal_debit_total),
                    "journal_credit_total": str(self.controls.journal_credit_total),
                    "supplier_balance_total": str(self.controls.supplier_balance_total),
                    "invoice_total": str(self.controls.invoice_total),
                    "product_line_total": str(self.controls.product_line_total),
                },
                "contract_sha256": self.contract_sha256,
                "extraction_id": self.extraction_id,
                "retry_of": self.retry_of,
                "metadata": dict(self.metadata),
            }
        )


@dataclass(frozen=True)
class CursorState:
    table: str
    cursor_token: str | None
    changed_at: str | None
    last_full_at: str | None
    run_id: str


@dataclass(frozen=True)
class Issue:
    table: str
    source_identity: str
    rule_code: str
    severity: str
    field: str | None
    message: str
    expected: str | None = None
    evidence: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.severity not in {"warning", "blocking"}:
            raise ContractError("Armsoft issue severity is invalid")
        if not re.fullmatch(r"[A-Z][A-Z0-9_]{2,95}", self.rule_code):
            raise ContractError("Armsoft issue rule code is invalid")

    @property
    def fingerprint(self) -> str:
        return digest(
            {
                "table": self.table,
                "source_identity": self.source_identity,
                "rule_code": self.rule_code,
                "field": self.field,
                "expected": self.expected,
                "evidence": dict(self.evidence),
            }
        )


@dataclass(frozen=True)
class Entity:
    entity_type: str
    entity_key: str
    payload: Mapping[str, Any]
    lineage: tuple[Mapping[str, str], ...]

    @property
    def content_sha256(self) -> str:
        return digest({"payload": dict(self.payload), "lineage": list(self.lineage)})


@dataclass(frozen=True)
class ReconciliationResult:
    gate: str
    source_value: str
    mirror_value: str
    passed: bool
    detail: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SyncResult:
    run_id: str
    state: str
    published: bool
    idempotent: bool
    raw_versions_added: int
    entity_versions_added: int
    issue_count: int
    blocking_issue_count: int
    reconciliation_passed: bool


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
