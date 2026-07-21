"""Checksummed Armsoft 7.x source-mirror and inventory contract."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from .errors import ContractError


PACKAGE_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LOCK = PACKAGE_ROOT / "contract_lock.json"
DEFAULT_DIGEST = PACKAGE_ROOT / "contract_lock.sha256"
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
TABLE_RE = re.compile(r"[A-Z][A-Z0-9_]{0,63}\Z")
FIELD_RE = re.compile(r"f[A-Z0-9_]{1,63}\Z")
DISPOSITIONS = frozenset(
    {"imported", "staged", "analytics-only", "excluded", "requires-review", "rejected"}
)
REQUIRED_TRACE_TABLES = frozenset(
    {
        "ACCREST",
        "CHARTOFACC",
        "CURR",
        "DOCUMENTS",
        "ENTRIES",
        "LOCATIONS",
        "MATERIALS",
        "MTHI",
        "MTINCOMELIST",
        "MTINVOICELIST",
        "MTMOVELIST",
        "PARTIES",
        "PARTNERS",
        "QNTUNIT",
        "RECEIVEDSERVICELIST",
        "RECEIVEDTAXINVOICELIST",
        "SERVICES",
        "STORAGE",
    }
)
REQUIRED_TRACE_IDENTITIES = {
    "ACCREST": ("fACC", "fPARTID", "fANALYTIC1", "fANALYTIC2", "fCUR"),
    "CHARTOFACC": ("fACC",),
    "CURR": ("fCUR",),
    "DOCUMENTS": ("fISN",),
    "ENTRIES": ("fBASE", "fTRANS", "fDBCR"),
    "LOCATIONS": ("fCODE",),
    "MATERIALS": ("fMTID",),
    "MTHI": ("fBASE", "fTRANS", "fROWID", "fDBCR"),
    "MTINCOMELIST": ("fISN", "fROWID"),
    "MTINVOICELIST": ("fISN", "fROWID"),
    "MTMOVELIST": ("fISN", "fROWID"),
    "PARTIES": ("fPARTYBASE", "fPARTYROW"),
    "PARTNERS": ("fPARTID",),
    "QNTUNIT": ("fCODE",),
    "RECEIVEDSERVICELIST": ("fISN", "fROWNUM"),
    "RECEIVEDTAXINVOICELIST": ("fISN", "fROWNUM"),
    "SERVICES": ("fSERVID",),
    "STORAGE": ("fCODE",),
}
REQUIRED_LINK_FIELDS = {
    "DOCUMENTS": frozenset({"fISN", "fPARTID", "fMTID"}),
    "ENTRIES": frozenset({"fBASE", "fTRANS", "fDBCR", "fPARTID", "fPARTIDCOR"}),
    "MATERIALS": frozenset({"fMTID"}),
    "MTHI": frozenset({"fBASE", "fTRANS", "fDBCR", "fMTID", "fROWID"}),
    "MTINCOMELIST": frozenset({"fISN", "fROWNUM", "fMTID", "fROWID"}),
    "MTINVOICELIST": frozenset({"fISN", "fROWNUM", "fITEMTYPE", "fITEMID", "fROWID"}),
    "MTMOVELIST": frozenset({"fISN", "fROWNUM", "fMTID", "fROWID"}),
    "PARTIES": frozenset({"fPARTYBASE", "fPARTYROW", "fTRANS", "fPARTID", "fMTID"}),
    "PARTNERS": frozenset({"fPARTID"}),
    "RECEIVEDSERVICELIST": frozenset({"fISN", "fROWNUM", "fSERVID"}),
    "RECEIVEDTAXINVOICELIST": frozenset({"fISN", "fROWNUM", "fITEMID"}),
}
REQUIRED_ROW_NUMBER_FIELDS = {
    "MTHI": "fROWID",
    "MTINCOMELIST": "fROWNUM",
    "MTINVOICELIST": "fROWNUM",
    "MTMOVELIST": "fROWNUM",
    "PARTIES": "fPARTYROW",
    "RECEIVEDSERVICELIST": "fROWNUM",
    "RECEIVEDTAXINVOICELIST": "fROWNUM",
}


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("Armsoft mirror contract contains a duplicate object key")
        result[key] = value
    return result


@dataclass(frozen=True)
class TableContract:
    name: str
    disposition: str
    reason: str
    identity: tuple[str, ...]
    fields: tuple[str, ...]
    change_strategy: str
    row_number_field: str | None = None

    @property
    def imports_rows(self) -> bool:
        return self.disposition == "imported"


@dataclass(frozen=True)
class MirrorContract:
    version: str
    digest: str
    source_family: str
    tables: Mapping[str, TableContract]
    full_scan_interval_days: int
    overlap_seconds: int
    maximum_rows_per_table: int
    maximum_payload_bytes: int

    @classmethod
    def load(
        cls,
        lock_path: Path = DEFAULT_LOCK,
        digest_path: Path = DEFAULT_DIGEST,
    ) -> "MirrorContract":
        try:
            raw = lock_path.read_bytes()
            expected, filename = digest_path.read_text(encoding="ascii").strip().split("  ", 1)
            payload = json.loads(raw, object_pairs_hook=_strict_object)
        except ContractError:
            raise
        except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
            raise ContractError("Armsoft mirror contract cannot be loaded") from exc
        actual = hashlib.sha256(raw).hexdigest()
        if filename != lock_path.name or not SHA256_RE.fullmatch(expected) or expected != actual:
            raise ContractError("Armsoft mirror contract digest does not match")
        if not isinstance(payload, dict) or payload.get("schema_version") != 1:
            raise ContractError("Armsoft mirror contract shape is invalid")
        if (
            payload.get("mirror_version") != "0.2.0"
            or payload.get("source_family") != "armsoft-accountant-onprem-source-mirror"
            or payload.get("source_access") != "approved_read_only_only"
            or payload.get("armsoft_writes_permitted") is not False
            or payload.get("native_odoo_accounting_permitted") is not False
            or payload.get("amount_only_links_permitted") is not False
        ):
            raise ContractError("Armsoft mirror safety boundary drifted")
        runtime = payload.get("runtime")
        if not isinstance(runtime, dict):
            raise ContractError("Armsoft mirror runtime contract is missing")
        numeric = {
            "full_scan_interval_days": (1, 31),
            "overlap_seconds": (60, 604_800),
            "maximum_rows_per_table": (1, 10_000_000),
            "maximum_payload_bytes": (1024, 2_147_483_647),
        }
        for name, (minimum, maximum) in numeric.items():
            value = runtime.get(name)
            if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
                raise ContractError(f"Armsoft mirror runtime value {name} is invalid")
        raw_tables = payload.get("tables")
        if not isinstance(raw_tables, dict) or not REQUIRED_TRACE_TABLES <= set(raw_tables):
            raise ContractError("Armsoft mirror required table inventory is incomplete")
        tables: dict[str, TableContract] = {}
        for name, definition in raw_tables.items():
            if not TABLE_RE.fullmatch(name) or not isinstance(definition, dict):
                raise ContractError("Armsoft mirror table contract is invalid")
            disposition = definition.get("disposition")
            reason = definition.get("reason")
            identity = definition.get("identity", [])
            fields = definition.get("fields", [])
            strategy = definition.get("change_strategy", "count_only")
            row_number = definition.get("row_number_field")
            if disposition not in DISPOSITIONS or not isinstance(reason, str) or not reason.strip():
                raise ContractError(f"Armsoft mirror disposition for {name} is invalid")
            if not isinstance(identity, list) or not isinstance(fields, list):
                raise ContractError(f"Armsoft mirror field contract for {name} is invalid")
            if any(not isinstance(item, str) or not FIELD_RE.fullmatch(item) for item in [*identity, *fields]):
                raise ContractError(f"Armsoft mirror field name for {name} is invalid")
            if len(set(identity)) != len(identity) or len(set(fields)) != len(fields):
                raise ContractError(f"Armsoft mirror field contract for {name} contains duplicates")
            if disposition == "imported":
                if not identity or not fields or not set(identity) <= set(fields):
                    raise ContractError(f"Armsoft mirror row contract for {name} is incomplete")
                if strategy not in {"rowversion", "parent-document", "full-snapshot"}:
                    raise ContractError(f"Armsoft mirror change strategy for {name} is invalid")
            elif identity or fields or strategy != "count_only":
                raise ContractError(f"Count-only Armsoft table {name} may not claim a row contract")
            if row_number is not None and (row_number not in fields or not FIELD_RE.fullmatch(row_number)):
                raise ContractError(f"Armsoft row-number control for {name} is invalid")
            tables[name] = TableContract(
                name=name,
                disposition=disposition,
                reason=reason.strip(),
                identity=tuple(identity),
                fields=tuple(fields),
                change_strategy=strategy,
                row_number_field=row_number,
            )
        for name in REQUIRED_TRACE_TABLES:
            if tables[name].disposition != "imported":
                raise ContractError(f"Required Armsoft trace table {name} must be imported")
        for name, identity in REQUIRED_TRACE_IDENTITIES.items():
            if tables[name].identity != identity:
                raise ContractError(f"Required Armsoft exact identity for {name} drifted")
        for name, required_fields in REQUIRED_LINK_FIELDS.items():
            if not required_fields <= set(tables[name].fields):
                raise ContractError(f"Required Armsoft linkage fields for {name} drifted")
        for name, row_number_field in REQUIRED_ROW_NUMBER_FIELDS.items():
            if tables[name].row_number_field != row_number_field:
                raise ContractError(f"Required Armsoft row-number linkage for {name} drifted")
        return cls(
            version=payload["mirror_version"],
            digest=actual,
            source_family=payload["source_family"],
            tables=tables,
            full_scan_interval_days=runtime["full_scan_interval_days"],
            overlap_seconds=runtime["overlap_seconds"],
            maximum_rows_per_table=runtime["maximum_rows_per_table"],
            maximum_payload_bytes=runtime["maximum_payload_bytes"],
        )

    def table(self, name: str) -> TableContract:
        if not isinstance(name, str) or not TABLE_RE.fullmatch(name):
            raise ContractError("Armsoft source table identity is invalid")
        contract = self.tables.get(name)
        if contract is not None:
            return contract
        return TableContract(
            name=name,
            disposition="requires-review",
            reason="Populated table is not present in the certified source-table contract.",
            identity=(),
            fields=(),
            change_strategy="count_only",
        )
