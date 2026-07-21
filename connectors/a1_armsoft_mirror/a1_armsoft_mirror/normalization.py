"""Build an exact-key normalized Armsoft trace graph from immutable raw versions."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Mapping
from decimal import Decimal
from typing import Any

from .canonical import boolean, date_text, decimal, integer, text, uuid_text
from .models import Entity, Issue
from .repository import RawVersion

INVOICE_LINE_ROUNDING_TOLERANCE = Decimal("0.50")
REGISTERED_DOCUMENT_STATE = 2
DELETED_DOCUMENT_STATE = 99


def _key(prefix: str, *parts: Any) -> str:
    return ":".join((prefix, *(str(part) for part in parts)))


def _lineage(*versions: RawVersion) -> tuple[Mapping[str, str], ...]:
    return tuple(
        {
            "table": version.table,
            "identity_sha256": version.identity_sha256,
            "content_sha256": version.content_sha256,
        }
        for version in sorted(versions, key=lambda item: (item.table, item.identity_sha256))
    )


def _source_identity(version: RawVersion) -> str:
    return version.identity_json


def _document_controls(document: RawVersion | None) -> tuple[int | None, bool, bool]:
    if document is None:
        return None, False, False
    state = integer(
        document.payload["fDOCSTATE"],
        field="DOCUMENTS.fDOCSTATE",
        signed=False,
    )
    return state, state == DELETED_DOCUMENT_STATE, state == REGISTERED_DOCUMENT_STATE


def _value_issue(version: RawVersion, exc: Exception) -> Issue:
    return Issue(
        table=version.table,
        source_identity=_source_identity(version),
        rule_code="ROW_VALUE_INVALID",
        severity="blocking",
        field=None,
        message=str(exc),
        expected="Value must satisfy the checksummed minimized source schema.",
        evidence={"content_sha256": version.content_sha256},
    )


class TraceNormalizer:
    """Normalize a complete overlay snapshot without amount-based inference."""

    def __init__(self, snapshot: Mapping[str, Mapping[str, RawVersion]]) -> None:
        self.snapshot = snapshot
        self.entities: list[Entity] = []
        self.issues: list[Issue] = []
        self._entity_keys: set[tuple[str, str]] = set()

    def build(self) -> tuple[tuple[Entity, ...], tuple[Issue, ...]]:
        units = self._units()
        partners = self._partners()
        accounts = self._accounts()
        currencies = self._currencies()
        materials = self._materials(units)
        services = self._services(units)
        warehouses = self._warehouses()
        self._locations()
        documents = self._documents(partners, currencies)
        self._journals(documents, partners, accounts, currencies)
        self._balances(partners, accounts, currencies)
        self._invoice_lines(documents, materials, services, units)
        self._outbound_invoice_lines(documents, materials, services, units, warehouses)
        self._received_service_lines(documents, services)
        receipt_lines = self._material_lines("MTINCOMELIST", "material_receipt", documents, materials)
        self._material_lines("MTMOVELIST", "material_movement", documents, materials)
        parties = self._parties(documents, materials, partners)
        self._material_history(documents, materials, warehouses, parties, receipt_lines)
        return (
            tuple(sorted(self.entities, key=lambda item: (item.entity_type, item.entity_key))),
            tuple(sorted(self.issues, key=lambda item: item.fingerprint)),
        )

    def _versions(self, table: str) -> list[RawVersion]:
        return sorted(self.snapshot.get(table, {}).values(), key=lambda item: item.identity_sha256)

    def _add(self, entity: Entity, *, version: RawVersion | None = None) -> None:
        identity = (entity.entity_type, entity.entity_key)
        if identity in self._entity_keys:
            if version is not None:
                self._issue(
                    version,
                    "NORMALIZED_IDENTITY_AMBIGUOUS",
                    "Multiple source rows resolve to the same normalized identity.",
                    evidence={"entity_type": entity.entity_type, "entity_key": entity.entity_key},
                )
            return
        self._entity_keys.add(identity)
        self.entities.append(entity)

    def _issue(
        self,
        version: RawVersion,
        rule: str,
        message: str,
        *,
        field: str | None = None,
        severity: str = "blocking",
        expected: str | None = None,
        evidence: Mapping[str, Any] | None = None,
    ) -> None:
        self.issues.append(
            Issue(
                table=version.table,
                source_identity=_source_identity(version),
                rule_code=rule,
                severity=severity,
                field=field,
                message=message,
                expected=expected,
                evidence=evidence or {},
            )
        )

    def _index(
        self,
        table: str,
        key_fn: Callable[[Mapping[str, Any]], Any],
        *,
        label: str,
    ) -> dict[Any, RawVersion]:
        result: dict[Any, RawVersion] = {}
        for version in self._versions(table):
            try:
                key = key_fn(version.payload)
            except Exception as exc:
                self.issues.append(_value_issue(version, exc))
                continue
            if key in result:
                self._issue(
                    version,
                    "SOURCE_LINK_KEY_AMBIGUOUS",
                    f"{label} is not unique in the source snapshot.",
                    expected="Exact source linkage key must identify one row.",
                    evidence={"link_key": str(key)},
                )
                self._issue(
                    result[key],
                    "SOURCE_LINK_KEY_AMBIGUOUS",
                    f"{label} is not unique in the source snapshot.",
                    expected="Exact source linkage key must identify one row.",
                    evidence={"link_key": str(key)},
                )
                continue
            result[key] = version
        return result

    def _units(self) -> dict[str, RawVersion]:
        units = self._index(
            "QNTUNIT",
            lambda row: text(row["fCODE"], field="QNTUNIT.fCODE", required=True, maximum=3),
            label="QNTUNIT.fCODE",
        )
        unit_ids: defaultdict[int, list[str]] = defaultdict(list)
        for code, version in units.items():
            row = version.payload
            try:
                unit_id = integer(row["fUNITID"], field="QNTUNIT.fUNITID")
                unit_ids[unit_id].append(code)
                payload = {
                    "unit_code": code,
                    "caption": text(row["fCAPTION"], field="QNTUNIT.fCAPTION", maximum=50),
                    "brief": text(row["fBRIEF"], field="QNTUNIT.fBRIEF", maximum=6),
                    "fractional": boolean(row["fFRACTION"], field="QNTUNIT.fFRACTION"),
                    "source_unit_id": unit_id,
                    "source_unit_id_unique": False,
                }
                self._add(Entity("unit", _key("unit", code), payload, _lineage(version)), version=version)
            except Exception as exc:
                self.issues.append(_value_issue(version, exc))
        for unit_id, codes in unit_ids.items():
            unique = len(codes) == 1
            for entity_index, entity in enumerate(self.entities):
                if entity.entity_type == "unit" and entity.payload.get("source_unit_id") == unit_id:
                    payload = dict(entity.payload)
                    payload["source_unit_id_unique"] = unique
                    self.entities[entity_index] = Entity(
                        entity.entity_type, entity.entity_key, payload, entity.lineage
                    )
        return units

    def _partners(self) -> dict[int, RawVersion]:
        partners = self._index(
            "PARTNERS",
            lambda row: integer(row["fPARTID"], field="PARTNERS.fPARTID"),
            label="PARTNERS.fPARTID",
        )
        for partner_id, version in partners.items():
            row = version.payload
            try:
                partner_key = _key("partner", partner_id)
                payload = {
                    "partner_key": partner_key,
                    "source_partner_id": partner_id,
                    "code": text(row["fPARTCODE"], field="PARTNERS.fPARTCODE", maximum=20),
                    "name": text(row["fCAPTION"], field="PARTNERS.fCAPTION", required=True, maximum=50),
                    "full_name": text(row["fFULLCAPTION"], field="PARTNERS.fFULLCAPTION", maximum=255),
                    "partner_type": text(row["fTYPE"], field="PARTNERS.fTYPE", maximum=5),
                    "tax_code": text(row["fTAXCODE"], field="PARTNERS.fTAXCODE", maximum=20),
                    "vat_payer": boolean(row["fVATPAYER"], field="PARTNERS.fVATPAYER"),
                    "foreign": boolean(row["fFOREIGN"], field="PARTNERS.fFOREIGN"),
                }
                self._add(Entity("partner", partner_key, payload, _lineage(version)), version=version)
            except Exception as exc:
                self.issues.append(_value_issue(version, exc))
        return partners

    def _accounts(self) -> dict[str, RawVersion]:
        accounts = self._index(
            "CHARTOFACC",
            lambda row: text(row["fACC"], field="CHARTOFACC.fACC", required=True, maximum=12),
            label="CHARTOFACC.fACC",
        )
        for account, version in accounts.items():
            row = version.payload
            try:
                payload = {
                    "source_account": account,
                    "caption": text(row["fCAPTION"], field="CHARTOFACC.fCAPTION", maximum=255),
                    "parent": text(row["fPARENT"], field="CHARTOFACC.fPARENT", maximum=12),
                    "leaf": boolean(row["fLEAF"], field="CHARTOFACC.fLEAF"),
                    "off_balance": boolean(row["fOFFBALANCE"], field="CHARTOFACC.fOFFBALANCE"),
                }
                self._add(Entity("source_account", _key("account", account), payload, _lineage(version)), version=version)
            except Exception as exc:
                self.issues.append(_value_issue(version, exc))
        return accounts

    def _currencies(self) -> dict[str, RawVersion]:
        currencies = self._index(
            "CURR",
            lambda row: text(row["fCUR"], field="CURR.fCUR", required=True, maximum=3).upper(),
            label="CURR.fCUR",
        )
        for code, version in currencies.items():
            row = version.payload
            try:
                self._add(
                    Entity(
                        "currency",
                        _key("currency", code),
                        {
                            "currency": code,
                            "caption": text(row["fCAPTION"], field="CURR.fCAPTION", maximum=50),
                            "unit_name": text(row["fUNITNAME"], field="CURR.fUNITNAME", maximum=10),
                            "cent_name": text(row["fCENTNAME"], field="CURR.fCENTNAME", maximum=10),
                        },
                        _lineage(version),
                    ),
                    version=version,
                )
            except Exception as exc:
                self.issues.append(_value_issue(version, exc))
        return currencies

    def _catalog(
        self,
        table: str,
        entity_type: str,
        id_field: str,
        code_field: str,
        units: Mapping[str, RawVersion],
    ) -> dict[int, RawVersion]:
        catalog = self._index(
            table,
            lambda row: integer(row[id_field], field=f"{table}.{id_field}"),
            label=f"{table}.{id_field}",
        )
        codes: dict[str, RawVersion] = {}
        for item_id, version in catalog.items():
            row = version.payload
            try:
                code = text(row[code_field], field=f"{table}.{code_field}", required=True, maximum=20)
                if code in codes:
                    self._issue(
                        version,
                        "CATALOG_CODE_AMBIGUOUS",
                        "Catalog code identifies more than one source item.",
                        field=code_field,
                        evidence={"code": code},
                    )
                else:
                    codes[code] = version
                unit_code = text(row["fUNIT"], field=f"{table}.fUNIT", required=True, maximum=3)
                unit_key = _key("unit", unit_code)
                if unit_code not in units:
                    self._issue(
                        version,
                        "CATALOG_UNIT_MISSING",
                        "Catalog unit code has no exact QNTUNIT.fCODE row.",
                        field="fUNIT",
                        expected="MATERIALS/SERVICES.fUNIT = QNTUNIT.fCODE",
                        evidence={"unit_code": unit_code},
                    )
                item_key = _key(entity_type, item_id)
                payload = {
                    "item_key": item_key,
                    "source_item_id": item_id,
                    "item_code": code,
                    "name": text(row["fCAPTION"], field=f"{table}.fCAPTION", required=True, maximum=200),
                    "full_name": text(row["fFULLCAPTION"], field=f"{table}.fFULLCAPTION", maximum=255),
                    "unit_key": unit_key,
                    "unit_code": unit_code,
                    "barcode": text(row["fBARCODE"], field=f"{table}.fBARCODE", maximum=20),
                }
                self._add(Entity(entity_type, item_key, payload, _lineage(version)), version=version)
            except Exception as exc:
                self.issues.append(_value_issue(version, exc))
        return catalog

    def _materials(self, units: Mapping[str, RawVersion]) -> dict[int, RawVersion]:
        return self._catalog("MATERIALS", "material", "fMTID", "fMTCODE", units)

    def _services(self, units: Mapping[str, RawVersion]) -> dict[int, RawVersion]:
        return self._catalog("SERVICES", "service", "fSERVID", "fSERVCODE", units)

    def _warehouses(self) -> dict[str, RawVersion]:
        warehouses = self._index(
            "STORAGE",
            lambda row: text(row["fCODE"], field="STORAGE.fCODE", required=True, maximum=5),
            label="STORAGE.fCODE",
        )
        for code, version in warehouses.items():
            row = version.payload
            try:
                warehouse_key = _key("warehouse", code)
                self._add(
                    Entity(
                        "warehouse",
                        warehouse_key,
                        {
                            "warehouse_key": warehouse_key,
                            "warehouse_code": code,
                            "name": text(row["fCAPTION"], field="STORAGE.fCAPTION", required=True, maximum=50),
                            "default": boolean(row["fDEFAULT"], field="STORAGE.fDEFAULT"),
                        },
                        _lineage(version),
                    ),
                    version=version,
                )
            except Exception as exc:
                self.issues.append(_value_issue(version, exc))
        return warehouses

    def _locations(self) -> None:
        locations = self._index(
            "LOCATIONS",
            lambda row: text(row["fCODE"], field="LOCATIONS.fCODE", required=True, maximum=7),
            label="LOCATIONS.fCODE",
        )
        for code, version in locations.items():
            row = version.payload
            try:
                self._add(
                    Entity(
                        "location",
                        _key("location", code),
                        {
                            "location_code": code,
                            "name": text(row["fCAPTION"], field="LOCATIONS.fCAPTION", required=True, maximum=50),
                            "location_type": text(row["fTYPE"], field="LOCATIONS.fTYPE", maximum=1),
                        },
                        _lineage(version),
                    ),
                    version=version,
                )
            except Exception as exc:
                self.issues.append(_value_issue(version, exc))

    def _documents(
        self,
        partners: Mapping[int, RawVersion],
        currencies: Mapping[str, RawVersion],
    ) -> dict[str, RawVersion]:
        documents = self._index(
            "DOCUMENTS",
            lambda row: uuid_text(row["fISN"], field="DOCUMENTS.fISN"),
            label="DOCUMENTS.fISN",
        )
        for isn, version in documents.items():
            row = version.payload
            try:
                assert isn is not None
                document_state = integer(
                    row["fDOCSTATE"],
                    field="DOCUMENTS.fDOCSTATE",
                    signed=False,
                )
                is_deleted = document_state == DELETED_DOCUMENT_STATE
                is_registered = document_state == REGISTERED_DOCUMENT_STATE
                partner_id = integer(row["fPARTID"], field="DOCUMENTS.fPARTID")
                partner_key = None
                partner_resolution = "not_applicable"
                if partner_id >= 0:
                    if partner_id in partners:
                        partner_key = _key("partner", partner_id)
                        partner_resolution = "exact_master"
                    elif is_deleted:
                        partner_resolution = "deleted_master_missing"
                        self._issue(
                            version,
                            "DELETED_DOCUMENT_PARTNER_MASTER_MISSING",
                            "Deleted source document retains a partner ID whose master row is no longer present.",
                            severity="warning",
                            field="fPARTID",
                            expected="Retain the exact source partner ID without creating or inferring a partner link.",
                            evidence={"partner_id": partner_id, "document_state": document_state},
                        )
                    else:
                        partner_resolution = "missing_master"
                        self._issue(
                            version,
                            "DOCUMENT_PARTNER_MISSING",
                            "Document partner has no exact PARTNERS.fPARTID row.",
                            field="fPARTID",
                            evidence={"partner_id": partner_id},
                        )
                currency = text(row["fCUR"], field="DOCUMENTS.fCUR", required=True, maximum=3).upper()
                if currency not in currencies:
                    self._issue(
                        version,
                        "DOCUMENT_CURRENCY_MISSING",
                        "Document currency has no exact CURR.fCUR row.",
                        field="fCUR",
                        evidence={"currency": currency},
                    )
                base_isn = uuid_text(row["fBASEISN"], field="DOCUMENTS.fBASEISN", nullable=True)
                document_key = _key("document", isn)
                payload = {
                    "document_key": document_key,
                    "source_isn": isn,
                    "document_type": integer(row["fDOCTYPE"], field="DOCUMENTS.fDOCTYPE", signed=False),
                    "document_state": document_state,
                    "is_deleted": is_deleted,
                    "is_registered": is_registered,
                    "financial_reporting_eligible": is_registered,
                    "entry_state": integer(row["fENTRYSTATE"], field="DOCUMENTS.fENTRYSTATE", signed=False),
                    "date": date_text(row["fDATE"], field="DOCUMENTS.fDATE"),
                    "document_number": text(row["fDOCNUM"], field="DOCUMENTS.fDOCNUM", maximum=12),
                    "invoice_number": text(row["fINVN"], field="DOCUMENTS.fINVN", maximum=20),
                    "invoice_date": date_text(row["fINVDATE"], field="DOCUMENTS.fINVDATE", nullable=True),
                    "currency": currency,
                    "amount": format(decimal(row["fSUMM"], field="DOCUMENTS.fSUMM"), "f"),
                    "partner_key": partner_key,
                    "partner_resolution": partner_resolution,
                    "source_partner_id": partner_id,
                    "source_partner_name": text(row["fPARTNAME"], field="DOCUMENTS.fPARTNAME", maximum=50),
                    "base_document_key": _key("document", base_isn) if base_isn else None,
                    "source_base_isn": base_isn,
                    "source_material_id": integer(row["fMTID"], field="DOCUMENTS.fMTID"),
                }
                self._add(Entity("document", document_key, payload, _lineage(version)), version=version)
            except Exception as exc:
                self.issues.append(_value_issue(version, exc))
        for _isn, version in documents.items():
            try:
                base = uuid_text(version.payload["fBASEISN"], field="DOCUMENTS.fBASEISN", nullable=True)
            except Exception:
                continue
            if base and base not in documents:
                self._issue(
                    version,
                    "BASE_DOCUMENT_MISSING",
                    "Document base identity has no exact DOCUMENTS.fISN row.",
                    field="fBASEISN",
                    evidence={"base_isn": base},
                )
        return documents

    def _journals(
        self,
        documents: Mapping[str, RawVersion],
        partners: Mapping[int, RawVersion],
        accounts: Mapping[str, RawVersion],
        currencies: Mapping[str, RawVersion],
    ) -> None:
        grouped: defaultdict[tuple[str, int], dict[bool, RawVersion]] = defaultdict(dict)
        for version in self._versions("ENTRIES"):
            row = version.payload
            try:
                base = uuid_text(row["fBASE"], field="ENTRIES.fBASE")
                trans = integer(row["fTRANS"], field="ENTRIES.fTRANS", signed=False)
                side = boolean(row["fDBCR"], field="ENTRIES.fDBCR")
                assert base is not None
                if side in grouped[(base, trans)]:
                    self._issue(
                        version,
                        "JOURNAL_SIDE_DUPLICATED",
                        "Logical journal has more than one row for the same fDBCR side.",
                        evidence={"fBASE": base, "fTRANS": trans, "fDBCR": int(side)},
                    )
                else:
                    grouped[(base, trans)][side] = version
            except Exception as exc:
                self.issues.append(_value_issue(version, exc))
        for (base, trans), sides in sorted(grouped.items()):
            if set(sides) != {False, True}:
                for version in sides.values():
                    self._issue(
                        version,
                        "JOURNAL_PAIR_INCOMPLETE",
                        "Logical journal must contain exactly fDBCR sides 0 and 1.",
                        expected="Exact raw identities (fBASE, fTRANS, 0) and (fBASE, fTRANS, 1).",
                        evidence={"present_sides": sorted(int(value) for value in sides)},
                    )
                continue
            zero = sides[False]
            one = sides[True]
            left = zero.payload
            right = one.payload
            same_fields = ("fDATE", "fSUMM", "fDOCNUM", "fOP", "fSYSTEMGENERATE")
            swapped = (
                ("fACC", "fACCCOR"),
                ("fPARTID", "fPARTIDCOR"),
                ("fANALYTIC1", "fANALYTIC1COR"),
                ("fANALYTIC2", "fANALYTIC2COR"),
                ("fCUR", "fCURCOR"),
            )
            mismatch_fields = [field for field in same_fields if left.get(field) != right.get(field)]
            swapped_mismatch = [
                f"{a}/{b}" for a, b in swapped
                if left.get(a) != right.get(b) or left.get(b) != right.get(a)
            ]
            if mismatch_fields:
                for version in (zero, one):
                    self._issue(
                        version,
                        "JOURNAL_PAIR_CONTROL_MISMATCH",
                        "Mirrored journal sides disagree on shared source controls.",
                        evidence={"fields": mismatch_fields},
                    )
            if swapped_mismatch:
                for version in (zero, one):
                    self._issue(
                        version,
                        "JOURNAL_PAIR_NOT_MIRRORED",
                        "Mirrored journal sides do not swap account, partner, analytic, and currency controls exactly.",
                        evidence={"fields": swapped_mismatch},
                    )
            try:
                if base not in documents:
                    self._issue(
                        zero,
                        "JOURNAL_DOCUMENT_MISSING",
                        "Journal fBASE has no exact DOCUMENTS.fISN row.",
                        field="fBASE",
                        evidence={"fBASE": base},
                    )
                document_state, document_deleted, reporting_eligible = _document_controls(
                    documents.get(base)
                )
                if document_state is not None and not reporting_eligible:
                    for version in (zero, one):
                        self._issue(
                            version,
                            "JOURNAL_DOCUMENT_NOT_REGISTERED",
                            "Journal rows reference a source document that is not in registered state 2.",
                            field="fBASE",
                            expected="Journal source document fDOCSTATE = 2.",
                            evidence={"document_state": document_state},
                        )
                debit_account = text(left["fACCCOR"], field="ENTRIES.fACCCOR", required=True, maximum=12)
                credit_account = text(left["fACC"], field="ENTRIES.fACC", required=True, maximum=12)
                for account, field_name in ((debit_account, "fACCCOR"), (credit_account, "fACC")):
                    if account not in accounts:
                        self._issue(
                            zero,
                            "JOURNAL_ACCOUNT_MISSING",
                            "Journal account has no exact CHARTOFACC.fACC row.",
                            field=field_name,
                            evidence={"account": account},
                        )
                credit_currency = text(
                    left["fCUR"], field="ENTRIES.fCUR", required=True, maximum=3
                ).upper()
                debit_currency = text(
                    left["fCURCOR"], field="ENTRIES.fCURCOR", required=True, maximum=3
                ).upper()
                for currency, field_name in (
                    (credit_currency, "fCUR"),
                    (debit_currency, "fCURCOR"),
                ):
                    if currency not in currencies:
                        self._issue(
                            zero,
                            "JOURNAL_CURRENCY_MISSING",
                            "Journal currency has no exact CURR.fCUR row.",
                            field=field_name,
                            evidence={"currency": currency},
                        )
                partner_ids = sorted(
                    {
                        value
                        for value in (
                            integer(left["fPARTID"], field="ENTRIES.fPARTID"),
                            integer(left["fPARTIDCOR"], field="ENTRIES.fPARTIDCOR"),
                        )
                        if value >= 0
                    }
                )
                for partner_id in partner_ids:
                    if partner_id not in partners:
                        self._issue(
                            zero,
                            "JOURNAL_PARTNER_MISSING",
                            "Journal partner has no exact PARTNERS.fPARTID row.",
                            field="fPARTID",
                            evidence={"partner_id": partner_id},
                        )
                partner_key = _key("partner", partner_ids[0]) if len(partner_ids) == 1 else None
                if len(partner_ids) > 1:
                    self._issue(
                        zero,
                        "JOURNAL_MULTIPLE_PARTNERS",
                        "Logical journal has two distinct positive partner controls; no primary partner was inferred.",
                        severity="warning",
                        evidence={"partner_ids": partner_ids},
                    )
                amount = decimal(left["fSUMM"], field="ENTRIES.fSUMM")
                if amount <= 0:
                    self._issue(
                        zero,
                        "JOURNAL_AMOUNT_NOT_POSITIVE",
                        "Logical journal amount must be positive.",
                        field="fSUMM",
                    )
                credit_currency_amount = decimal(
                    left["fCURSUMM"], field="ENTRIES.fCURSUMM"
                )
                debit_currency_amount = decimal(
                    right["fCURSUMM"], field="ENTRIES.fCURSUMM"
                )
                if (
                    debit_currency == credit_currency
                    and debit_currency_amount != credit_currency_amount
                ):
                    for version in (zero, one):
                        self._issue(
                            version,
                            "JOURNAL_SAME_CURRENCY_AMOUNT_MISMATCH",
                            "Mirrored journal sides in the same currency disagree on their currency amount.",
                            field="fCURSUMM",
                            expected="Equal fCURSUMM values when fCUR and fCURCOR identify the same currency.",
                            evidence={"currency": credit_currency},
                        )
                document_number = text(left["fDOCNUM"], field="ENTRIES.fDOCNUM", maximum=12)
                document_key = _key("document", base)
                payload = {
                    "journal_key": _key("journal", base, trans),
                    "document_key": document_key,
                    "source_isn": base,
                    "document_number": document_number,
                    "source_document_state": document_state,
                    "document_deleted": document_deleted,
                    "financial_reporting_eligible": reporting_eligible,
                    "date": date_text(left["fDATE"], field="ENTRIES.fDATE"),
                    "source_base": base,
                    "source_trans": trans,
                    "source_sides": [0, 1],
                    "debit_account": debit_account,
                    "credit_account": credit_account,
                    "debit_partner_id": integer(left["fPARTIDCOR"], field="ENTRIES.fPARTIDCOR"),
                    "credit_partner_id": integer(left["fPARTID"], field="ENTRIES.fPARTID"),
                    "debit_analytic1": text(left["fANALYTIC1COR"], field="ENTRIES.fANALYTIC1COR", maximum=12),
                    "debit_analytic2": text(left["fANALYTIC2COR"], field="ENTRIES.fANALYTIC2COR", maximum=12),
                    "credit_analytic1": text(left["fANALYTIC1"], field="ENTRIES.fANALYTIC1", maximum=12),
                    "credit_analytic2": text(left["fANALYTIC2"], field="ENTRIES.fANALYTIC2", maximum=12),
                    "amount": format(amount, "f"),
                    "debit_currency": debit_currency,
                    "credit_currency": credit_currency,
                    "debit_currency_amount": format(debit_currency_amount, "f"),
                    "credit_currency_amount": format(credit_currency_amount, "f"),
                    "currency": credit_currency,
                    "currency_amount": format(credit_currency_amount, "f"),
                    "partner_key": partner_key,
                    "partner_keys": [_key("partner", value) for value in partner_ids],
                    "amount_only_link_used": False,
                }
                self._add(
                    Entity("journal", payload["journal_key"], payload, _lineage(zero, one)),
                    version=zero,
                )
            except Exception as exc:
                self.issues.append(_value_issue(zero, exc))

    def _balances(
        self,
        partners: Mapping[int, RawVersion],
        accounts: Mapping[str, RawVersion],
        currencies: Mapping[str, RawVersion],
    ) -> None:
        for version in self._versions("ACCREST"):
            row = version.payload
            try:
                account = text(row["fACC"], field="ACCREST.fACC", required=True, maximum=12)
                partner_id = integer(row["fPARTID"], field="ACCREST.fPARTID")
                currency = text(row["fCUR"], field="ACCREST.fCUR", required=True, maximum=3).upper()
                if account not in accounts:
                    self._issue(
                        version,
                        "BALANCE_ACCOUNT_MISSING",
                        "Balance account has no exact CHARTOFACC.fACC row.",
                        field="fACC",
                        evidence={"account": account},
                    )
                if currency not in currencies:
                    self._issue(
                        version,
                        "BALANCE_CURRENCY_MISSING",
                        "Balance currency has no exact CURR.fCUR row.",
                        field="fCUR",
                        evidence={"currency": currency},
                    )
                partner_key = _key("partner", partner_id) if partner_id >= 0 else None
                if partner_id >= 0 and partner_id not in partners:
                    self._issue(
                        version,
                        "BALANCE_PARTNER_MISSING",
                        "Balance partner has no exact PARTNERS.fPARTID row.",
                        field="fPARTID",
                        evidence={"partner_id": partner_id},
                    )
                current = decimal(row["fREM"], field="ACCREST.fREM")
                analytic1 = text(row["fANALYTIC1"], field="ACCREST.fANALYTIC1", maximum=12)
                analytic2 = text(row["fANALYTIC2"], field="ACCREST.fANALYTIC2", maximum=12)
                balance_key = _key("balance", account, partner_id, analytic1 or "-", analytic2 or "-", currency)
                payload = {
                    "balance_key": balance_key,
                    "partner_key": partner_key,
                    "source_partner_id": partner_id,
                    "source_account": account,
                    "analytic1": analytic1,
                    "analytic2": analytic2,
                    "currency": currency,
                    "opening_balance": format(decimal(row["fINITREM"], field="ACCREST.fINITREM"), "f"),
                    "current_balance": format(current, "f"),
                    "opening_currency_balance": format(
                        decimal(row["fINITCURREM"], field="ACCREST.fINITCURREM"), "f"
                    ),
                    "current_currency_balance": format(
                        decimal(row["fCURREM"], field="ACCREST.fCURREM"), "f"
                    ),
                    "payable_candidate": account.startswith("52"),
                    "amount_owed": format(-current if account.startswith("52") and current < 0 else Decimal("0"), "f"),
                }
                self._add(Entity("supplier_balance", balance_key, payload, _lineage(version)), version=version)
            except Exception as exc:
                self.issues.append(_value_issue(version, exc))

    def _invoice_lines(
        self,
        documents: Mapping[str, RawVersion],
        materials: Mapping[int, RawVersion],
        services: Mapping[int, RawVersion],
        units: Mapping[str, RawVersion],
    ) -> None:
        for version in self._versions("RECEIVEDTAXINVOICELIST"):
            row = version.payload
            try:
                isn = uuid_text(row["fISN"], field="RECEIVEDTAXINVOICELIST.fISN")
                assert isn is not None
                row_number = integer(row["fROWNUM"], field="RECEIVEDTAXINVOICELIST.fROWNUM", signed=False)
                document_key = _key("document", isn)
                if isn not in documents:
                    self._issue(
                        version,
                        "INVOICE_DOCUMENT_MISSING",
                        "Invoice line fISN has no exact DOCUMENTS.fISN row.",
                        field="fISN",
                        evidence={"fISN": isn},
                    )
                item_type = text(row["fITEMTYPE"], field="RECEIVEDTAXINVOICELIST.fITEMTYPE", required=True, maximum=1)
                item_id = integer(row["fITEMID"], field="RECEIVEDTAXINVOICELIST.fITEMID") if row["fITEMID"] is not None else -1
                catalog: Mapping[int, RawVersion]
                entity_type: str
                if item_type == "1":
                    catalog, entity_type = materials, "material"
                elif item_type == "2":
                    catalog, entity_type = services, "service"
                elif item_type == "3":
                    catalog, entity_type = {}, "fixed_asset"
                else:
                    catalog, entity_type = {}, "unknown"
                    self._issue(
                        version,
                        "INVOICE_ITEM_TYPE_UNKNOWN",
                        "Invoice line item type is outside the certified material/service/fixed-asset set.",
                        field="fITEMTYPE",
                        evidence={"item_type": item_type},
                    )
                catalog_version = catalog.get(item_id) if item_id >= 0 else None
                if item_id >= 0 and entity_type in {"material", "service"} and catalog_version is None:
                    self._issue(
                        version,
                        "INVOICE_ITEM_MISSING",
                        "Invoice line item ID has no exact certified catalog row.",
                        field="fITEMID",
                        evidence={"item_type": item_type, "item_id": item_id},
                    )
                if catalog_version is not None:
                    source_code_field = "fMTCODE" if entity_type == "material" else "fSERVCODE"
                    source_id_field = "fMTID" if entity_type == "material" else "fSERVID"
                    item_key = _key(entity_type, integer(catalog_version.payload[source_id_field], field=source_id_field))
                    catalog_code = text(catalog_version.payload[source_code_field], field=source_code_field, maximum=20)
                    line_code = text(row["fITEMCODE"], field="RECEIVEDTAXINVOICELIST.fITEMCODE", maximum=20)
                    if line_code and line_code != catalog_code:
                        self._issue(
                            version,
                            "INVOICE_ITEM_CODE_MISMATCH",
                            "Invoice item code disagrees with the exact item-ID catalog row.",
                            field="fITEMCODE",
                            evidence={"line_code": line_code, "catalog_code": catalog_code},
                        )
                    unit_code = text(catalog_version.payload["fUNIT"], field="catalog.fUNIT", required=True, maximum=3)
                    unit_key = _key("unit", unit_code)
                    unit_version = units.get(unit_code)
                    if unit_version is None:
                        self._issue(
                            version,
                            "INVOICE_UNIT_MISSING",
                            "Catalog unit code has no exact QNTUNIT.fCODE row.",
                            field="fUNITBRIEF",
                            expected="Item directory fUNIT = QNTUNIT.fCODE",
                            evidence={"unit_code": unit_code},
                        )
                    else:
                        brief = text(row["fUNITBRIEF"], field="RECEIVEDTAXINVOICELIST.fUNITBRIEF", maximum=6)
                        catalog_brief = text(unit_version.payload["fBRIEF"], field="QNTUNIT.fBRIEF", maximum=6)
                        if brief and catalog_brief and brief != catalog_brief:
                            self._issue(
                                version,
                                "INVOICE_UNIT_BRIEF_MISMATCH",
                                "Invoice unit brief differs from the exact catalog-unit-code row.",
                                field="fUNITBRIEF",
                                severity="warning",
                                evidence={"line_brief": brief, "catalog_brief": catalog_brief},
                            )
                    unit_link_method = "catalog_unit_code"
                else:
                    item_key = _key("inline_item", isn, row_number)
                    unit_key = None
                    unit_link_method = "inline_brief_only"
                    self._issue(
                        version,
                        "INLINE_ITEM_NO_DIRECTORY_LINK",
                        "Invoice line has no usable exact directory identity; inline source text is retained without inference.",
                        field="fITEMID",
                        severity="warning" if item_id < 0 or entity_type == "fixed_asset" else "blocking",
                        evidence={"item_type": item_type, "item_id": item_id},
                    )
                    self._add(
                        Entity(
                            "inline_item",
                            item_key,
                            {
                                "item_key": item_key,
                                "item_type": entity_type,
                                "item_code": text(row["fITEMCODE"], field="fITEMCODE", maximum=20),
                                "name": text(row["fITEMNAME"], field="fITEMNAME", maximum=255),
                            },
                            _lineage(version),
                        ),
                        version=version,
                    )
                subtotal = decimal(row["fSUMMA"], field="RECEIVEDTAXINVOICELIST.fSUMMA")
                vat_amount = decimal(row["fSUMMAVAT"], field="RECEIVEDTAXINVOICELIST.fSUMMAVAT")
                excise = decimal(row["fEXCISE"], field="RECEIVEDTAXINVOICELIST.fEXCISE")
                total = decimal(row["fTOTALSUM"], field="RECEIVEDTAXINVOICELIST.fTOTALSUM")
                if (
                    abs(subtotal + vat_amount + excise - total)
                    > INVOICE_LINE_ROUNDING_TOLERANCE
                ):
                    self._issue(
                        version,
                        "INVOICE_LINE_TOTAL_MISMATCH",
                        "Invoice subtotal, VAT, and excise do not reconcile to the line total.",
                        expected="fSUMMA + fSUMMAVAT + fEXCISE = fTOTALSUM within AMD 0.50",
                        evidence={
                            "computed": format(subtotal + vat_amount + excise, "f"),
                            "source_total": format(total, "f"),
                        },
                    )
                document = documents.get(isn)
                document_state, document_deleted, reporting_eligible = _document_controls(document)
                payload = {
                    "invoice_line_key": _key("invoice_line", isn, row_number),
                    "document_key": document_key,
                    "document_number": text(document.payload["fDOCNUM"], field="DOCUMENTS.fDOCNUM", maximum=12) if document else "",
                    "date": date_text(document.payload["fDATE"], field="DOCUMENTS.fDATE") if document else None,
                    "source_document_state": document_state,
                    "document_deleted": document_deleted,
                    "financial_reporting_eligible": reporting_eligible,
                    "source_isn": isn,
                    "source_row_number": row_number,
                    "source_item_type": item_type,
                    "source_item_id": item_id,
                    "item_key": item_key,
                    "item_code": text(row["fITEMCODE"], field="RECEIVEDTAXINVOICELIST.fITEMCODE", maximum=20),
                    "item_name": text(row["fITEMNAME"], field="RECEIVEDTAXINVOICELIST.fITEMNAME", required=True, maximum=255),
                    "unit_key": unit_key,
                    "unit_brief": text(row["fUNITBRIEF"], field="RECEIVEDTAXINVOICELIST.fUNITBRIEF", maximum=6),
                    "source_unit_id": integer(row["fUNITID"], field="RECEIVEDTAXINVOICELIST.fUNITID"),
                    "unit_link_method": unit_link_method,
                    "quantity": format(decimal(row["fQTY"], field="RECEIVEDTAXINVOICELIST.fQTY"), "f"),
                    "unit_price": format(decimal(row["fPRICE"], field="RECEIVEDTAXINVOICELIST.fPRICE"), "f"),
                    "discount": format(
                        decimal(row["fDISCOUNT"], field="RECEIVEDTAXINVOICELIST.fDISCOUNT"),
                        "f",
                    ),
                    "subtotal": format(subtotal, "f"),
                    "vat_amount": format(vat_amount, "f"),
                    "excise_amount": format(excise, "f"),
                    "total": format(total, "f"),
                    "amount_only_link_used": False,
                }
                self._add(
                    Entity("invoice_line", payload["invoice_line_key"], payload, _lineage(version)),
                    version=version,
                )
            except Exception as exc:
                self.issues.append(_value_issue(version, exc))

    def _outbound_invoice_lines(
        self,
        documents: Mapping[str, RawVersion],
        materials: Mapping[int, RawVersion],
        services: Mapping[int, RawVersion],
        units: Mapping[str, RawVersion],
        warehouses: Mapping[str, RawVersion],
    ) -> None:
        """Preserve outbound invoice lines under their exact SQL identities.

        These operational trace rows never contribute journal, P&L, payable,
        or received-invoice control totals. A customer document-type profile
        must independently authorize any REST-to-SQL candidate trace.
        """

        for version in self._versions("MTINVOICELIST"):
            row = version.payload
            try:
                isn = uuid_text(row["fISN"], field="MTINVOICELIST.fISN")
                assert isn is not None
                row_id = integer(row["fROWID"], field="MTINVOICELIST.fROWID", signed=False)
                row_number = integer(row["fROWNUM"], field="MTINVOICELIST.fROWNUM", signed=False)
                document = documents.get(isn)
                if document is None:
                    self._issue(
                        version,
                        "OUTBOUND_INVOICE_DOCUMENT_MISSING",
                        "Outbound invoice line fISN has no exact DOCUMENTS.fISN row.",
                        field="fISN",
                        expected="MTINVOICELIST.fISN = DOCUMENTS.fISN",
                        evidence={"fISN": isn},
                    )

                item_type = integer(
                    row["fITEMTYPE"],
                    field="MTINVOICELIST.fITEMTYPE",
                    signed=False,
                )
                item_id = (
                    integer(row["fITEMID"], field="MTINVOICELIST.fITEMID")
                    if row["fITEMID"] is not None
                    else -1
                )
                catalog: Mapping[int, RawVersion]
                entity_type: str
                if item_type == 1:
                    catalog, entity_type = materials, "material"
                elif item_type == 2:
                    catalog, entity_type = services, "service"
                else:
                    catalog, entity_type = {}, "unknown"
                    self._issue(
                        version,
                        "OUTBOUND_INVOICE_ITEM_TYPE_UNKNOWN",
                        "Outbound invoice item type is outside the certified material/service set.",
                        field="fITEMTYPE",
                        evidence={"item_type": item_type},
                    )

                catalog_version = catalog.get(item_id) if item_id >= 0 else None
                if item_id >= 0 and entity_type in {"material", "service"} and catalog_version is None:
                    self._issue(
                        version,
                        "OUTBOUND_INVOICE_ITEM_MISSING",
                        "Outbound invoice item ID has no exact certified catalog row.",
                        field="fITEMID",
                        expected="fITEMID must identify MATERIALS.fMTID or SERVICES.fSERVID by fITEMTYPE.",
                        evidence={"item_type": item_type, "item_id": item_id},
                    )

                if catalog_version is not None:
                    source_code_field = "fMTCODE" if entity_type == "material" else "fSERVCODE"
                    source_id_field = "fMTID" if entity_type == "material" else "fSERVID"
                    catalog_item_id = integer(
                        catalog_version.payload[source_id_field],
                        field=f"catalog.{source_id_field}",
                    )
                    item_key = _key(entity_type, catalog_item_id)
                    item_code = text(
                        catalog_version.payload[source_code_field],
                        field=f"catalog.{source_code_field}",
                        maximum=20,
                    )
                    unit_code = text(
                        catalog_version.payload["fUNIT"],
                        field="catalog.fUNIT",
                        required=True,
                        maximum=3,
                    )
                    unit_key = _key("unit", unit_code)
                    unit_version = units.get(unit_code)
                    if unit_version is None:
                        self._issue(
                            version,
                            "OUTBOUND_INVOICE_UNIT_MISSING",
                            "Outbound invoice catalog unit has no exact QNTUNIT.fCODE row.",
                            field="fUNITBRIEF",
                            expected="Item directory fUNIT = QNTUNIT.fCODE",
                            evidence={"unit_code": unit_code},
                        )
                    else:
                        line_brief = text(
                            row["fUNITBRIEF"],
                            field="MTINVOICELIST.fUNITBRIEF",
                            maximum=6,
                        )
                        catalog_brief = text(
                            unit_version.payload["fBRIEF"],
                            field="QNTUNIT.fBRIEF",
                            maximum=6,
                        )
                        if line_brief and catalog_brief and line_brief != catalog_brief:
                            self._issue(
                                version,
                                "OUTBOUND_INVOICE_UNIT_BRIEF_MISMATCH",
                                "Outbound invoice unit brief differs from the exact catalog-unit row.",
                                field="fUNITBRIEF",
                                severity="warning",
                                evidence={
                                    "line_brief": line_brief,
                                    "catalog_brief": catalog_brief,
                                },
                            )
                    item_link_method = "exact_catalog_id"
                    unit_link_method = "catalog_unit_code"
                else:
                    item_key = _key("inline_item", "outbound", isn, row_id)
                    item_code = ""
                    unit_key = None
                    item_link_method = "inline_source_text"
                    unit_link_method = "inline_brief_only"
                    self._issue(
                        version,
                        "OUTBOUND_INLINE_ITEM_NO_DIRECTORY_LINK",
                        "Outbound invoice line has no usable exact directory identity; source text is retained without inference.",
                        field="fITEMID",
                        severity="warning" if item_id < 0 else "blocking",
                        evidence={"item_type": item_type, "item_id": item_id},
                    )
                    self._add(
                        Entity(
                            "inline_item",
                            item_key,
                            {
                                "item_key": item_key,
                                "item_type": entity_type,
                                "item_code": item_code,
                                "name": text(
                                    row["fITEMNAME"],
                                    field="MTINVOICELIST.fITEMNAME",
                                    maximum=255,
                                ),
                            },
                            _lineage(version),
                        ),
                        version=version,
                    )

                storage_code = text(
                    row["fSTORAGE"],
                    field="MTINVOICELIST.fSTORAGE",
                    maximum=5,
                )
                storage_key = _key("warehouse", storage_code) if storage_code else None
                if storage_code and storage_code not in warehouses:
                    self._issue(
                        version,
                        "OUTBOUND_INVOICE_STORAGE_MISSING",
                        "Outbound invoice storage code has no exact STORAGE.fCODE row.",
                        field="fSTORAGE",
                        expected="MTINVOICELIST.fSTORAGE = STORAGE.fCODE",
                        evidence={"storage_code": storage_code},
                    )

                document_state, document_deleted, reporting_eligible = _document_controls(document)
                payload = {
                    "outbound_invoice_line_key": _key("outbound_invoice_line", isn, row_id),
                    "document_key": _key("document", isn),
                    "document_number": (
                        text(document.payload["fDOCNUM"], field="DOCUMENTS.fDOCNUM", maximum=12)
                        if document
                        else ""
                    ),
                    "date": (
                        date_text(document.payload["fDATE"], field="DOCUMENTS.fDATE")
                        if document
                        else None
                    ),
                    "document_state": document_state,
                    "source_document_state": document_state,
                    "document_deleted": document_deleted,
                    "financial_reporting_eligible": reporting_eligible,
                    "source_isn": isn,
                    "source_row_id": row_id,
                    "source_row_number": row_number,
                    "source_row_isn": uuid_text(
                        row["fROWISN"],
                        field="MTINVOICELIST.fROWISN",
                        nullable=True,
                    ),
                    "source_item_type": item_type,
                    "source_item_id": item_id,
                    "item_key": item_key,
                    "item_code": item_code,
                    "item_name": text(
                        row["fITEMNAME"],
                        field="MTINVOICELIST.fITEMNAME",
                        required=True,
                        maximum=255,
                    ),
                    "item_link_method": item_link_method,
                    "unit_key": unit_key,
                    "unit_brief": text(
                        row["fUNITBRIEF"],
                        field="MTINVOICELIST.fUNITBRIEF",
                        maximum=6,
                    ),
                    "unit_link_method": unit_link_method,
                    "storage_key": storage_key,
                    "storage_code": storage_code,
                    "quantity": format(decimal(row["fQUANTITY"], field="MTINVOICELIST.fQUANTITY"), "f"),
                    "initial_unit_price": format(
                        decimal(row["fINITPRICE"], field="MTINVOICELIST.fINITPRICE"),
                        "f",
                    ),
                    "discount": format(decimal(row["fDISCOUNT"], field="MTINVOICELIST.fDISCOUNT"), "f"),
                    "unit_price": format(decimal(row["fPRICE"], field="MTINVOICELIST.fPRICE"), "f"),
                    "amount": format(decimal(row["fSUMMA"], field="MTINVOICELIST.fSUMMA"), "f"),
                    "amount_secondary": format(
                        decimal(row["fSUMMA1"], field="MTINVOICELIST.fSUMMA1"),
                        "f",
                    ),
                    "environmental_fee_percent": format(
                        decimal(row["fENVFEEPERCENT"], field="MTINVOICELIST.fENVFEEPERCENT"),
                        "f",
                    ),
                    "environmental_fee_amount": format(
                        decimal(row["fENVFEESUMMA"], field="MTINVOICELIST.fENVFEESUMMA"),
                        "f",
                    ),
                    "vat_included": boolean(row["fVAT"], field="MTINVOICELIST.fVAT"),
                    "expense_method": text(
                        row["fEXPMETHOD"],
                        field="MTINVOICELIST.fEXPMETHOD",
                        maximum=1,
                    ),
                    "expense_account": text(
                        row["fACCEXPENSE"],
                        field="MTINVOICELIST.fACCEXPENSE",
                        maximum=12,
                    ),
                    "income_account": text(
                        row["fACCINCOME"],
                        field="MTINVOICELIST.fACCINCOME",
                        maximum=12,
                    ),
                    "party_method": boolean(row["fPARTYMETHOD"], field="MTINVOICELIST.fPARTYMETHOD"),
                    "deal_type": text(
                        row["fDEALTYPE"],
                        field="MTINVOICELIST.fDEALTYPE",
                        maximum=1,
                    ),
                    "amount_only_link_used": False,
                }
                self._add(
                    Entity(
                        "outbound_invoice_line",
                        payload["outbound_invoice_line_key"],
                        payload,
                        _lineage(version),
                    ),
                    version=version,
                )
            except Exception as exc:
                self.issues.append(_value_issue(version, exc))

    def _received_service_lines(
        self,
        documents: Mapping[str, RawVersion],
        services: Mapping[int, RawVersion],
    ) -> None:
        for version in self._versions("RECEIVEDSERVICELIST"):
            row = version.payload
            try:
                isn = uuid_text(row["fISN"], field="RECEIVEDSERVICELIST.fISN")
                assert isn is not None
                row_number = integer(row["fROWNUM"], field="RECEIVEDSERVICELIST.fROWNUM", signed=False)
                service_id = integer(row["fSERVID"], field="RECEIVEDSERVICELIST.fSERVID")
                if isn not in documents:
                    self._issue(
                        version,
                        "SERVICE_LINE_DOCUMENT_MISSING",
                        "Received-service line has no exact DOCUMENTS.fISN row.",
                        evidence={"fISN": isn},
                    )
                if service_id not in services:
                    self._issue(
                        version,
                        "SERVICE_LINE_ITEM_MISSING",
                        "Received-service line has no exact SERVICES.fSERVID row.",
                        evidence={"fSERVID": service_id},
                    )
                document = documents.get(isn)
                document_state, document_deleted, reporting_eligible = _document_controls(document)
                payload = {
                    "service_line_key": _key("received_service_line", isn, row_number),
                    "document_key": _key("document", isn),
                    "document_number": text(document.payload["fDOCNUM"], field="DOCUMENTS.fDOCNUM", maximum=12) if document else "",
                    "date": date_text(document.payload["fDATE"], field="DOCUMENTS.fDATE") if document else None,
                    "source_document_state": document_state,
                    "document_deleted": document_deleted,
                    "financial_reporting_eligible": reporting_eligible,
                    "item_key": _key("service", service_id),
                    "source_row_number": row_number,
                    "quantity": format(decimal(row["fQUANTITY"], field="RECEIVEDSERVICELIST.fQUANTITY"), "f"),
                    "unit_price": format(decimal(row["fPRICE"], field="RECEIVEDSERVICELIST.fPRICE"), "f"),
                    "amount": format(decimal(row["fSUMMA"], field="RECEIVEDSERVICELIST.fSUMMA"), "f"),
                    "amount_only_link_used": False,
                }
                self._add(
                    Entity("received_service_line", payload["service_line_key"], payload, _lineage(version)),
                    version=version,
                )
            except Exception as exc:
                self.issues.append(_value_issue(version, exc))

    def _material_lines(
        self,
        table: str,
        entity_type: str,
        documents: Mapping[str, RawVersion],
        materials: Mapping[int, RawVersion],
    ) -> dict[tuple[str, int], RawVersion]:
        row_number_index: dict[tuple[str, int], RawVersion] = {}
        result: dict[tuple[str, int], RawVersion] = {}
        for version in self._versions(table):
            row = version.payload
            try:
                isn = uuid_text(row["fISN"], field=f"{table}.fISN")
                assert isn is not None
                row_id = integer(row["fROWID"], field=f"{table}.fROWID", signed=False)
                row_number = integer(row["fROWNUM"], field=f"{table}.fROWNUM", signed=False)
                alternate = (isn, row_number)
                if alternate in row_number_index:
                    self._issue(
                        version,
                        "MATERIAL_ROW_NUMBER_AMBIGUOUS",
                        "Document and fROWNUM identify more than one material line.",
                        field="fROWNUM",
                        evidence={"fISN": isn, "fROWNUM": row_number},
                    )
                    self._issue(
                        row_number_index[alternate],
                        "MATERIAL_ROW_NUMBER_AMBIGUOUS",
                        "Document and fROWNUM identify more than one material line.",
                        field="fROWNUM",
                        evidence={"fISN": isn, "fROWNUM": row_number},
                    )
                else:
                    row_number_index[alternate] = version
                material_id = integer(row["fMTID"], field=f"{table}.fMTID")
                if isn not in documents:
                    self._issue(
                        version,
                        "MATERIAL_LINE_DOCUMENT_MISSING",
                        "Material line has no exact DOCUMENTS.fISN row.",
                        evidence={"fISN": isn},
                    )
                if material_id not in materials:
                    self._issue(
                        version,
                        "MATERIAL_LINE_ITEM_MISSING",
                        "Material line has no exact MATERIALS.fMTID row.",
                        evidence={"fMTID": material_id},
                    )
                document = documents.get(isn)
                document_state, document_deleted, reporting_eligible = _document_controls(document)
                quantity_field = "fQUANTITY"
                amount_field = "fSUMMA"
                payload = {
                    "material_line_key": _key(entity_type, isn, row_id),
                    "document_key": _key("document", isn),
                    "document_number": text(document.payload["fDOCNUM"], field="DOCUMENTS.fDOCNUM", maximum=12) if document else "",
                    "date": date_text(document.payload["fDATE"], field="DOCUMENTS.fDATE") if document else None,
                    "source_document_state": document_state,
                    "document_deleted": document_deleted,
                    "financial_reporting_eligible": reporting_eligible,
                    "item_key": _key("material", material_id),
                    "source_row_id": row_id,
                    "source_row_number": row_number,
                    "quantity": format(decimal(row[quantity_field], field=f"{table}.{quantity_field}"), "f"),
                    "amount": format(decimal(row[amount_field], field=f"{table}.{amount_field}"), "f"),
                    "amount_only_link_used": False,
                }
                if table == "MTINCOMELIST":
                    payload["unit_cost"] = format(decimal(row["fCOST"], field="MTINCOMELIST.fCOST"), "f")
                self._add(Entity(entity_type, payload["material_line_key"], payload, _lineage(version)), version=version)
                result[(isn, row_id)] = version
            except Exception as exc:
                self.issues.append(_value_issue(version, exc))
        return result

    def _parties(
        self,
        documents: Mapping[str, RawVersion],
        materials: Mapping[int, RawVersion],
        partners: Mapping[int, RawVersion],
    ) -> dict[tuple[str, int], RawVersion]:
        parties: dict[tuple[str, int], RawVersion] = {}
        for version in self._versions("PARTIES"):
            row = version.payload
            try:
                base = uuid_text(row["fPARTYBASE"], field="PARTIES.fPARTYBASE")
                assert base is not None
                row_number = integer(row["fPARTYROW"], field="PARTIES.fPARTYROW", signed=False)
                identity = (base, row_number)
                material_id = integer(row["fMTID"], field="PARTIES.fMTID")
                partner_id = integer(row["fPARTID"], field="PARTIES.fPARTID")
                document = documents.get(base)
                document_state, document_deleted, reporting_eligible = _document_controls(document)
                if base not in documents:
                    self._issue(
                        version,
                        "PARTY_DOCUMENT_MISSING",
                        "Party row has no exact DOCUMENTS.fISN parent.",
                        evidence={"fPARTYBASE": base},
                    )
                if material_id not in materials:
                    self._issue(
                        version,
                        "PARTY_MATERIAL_MISSING",
                        "Party row has no exact MATERIALS.fMTID row.",
                        evidence={"fMTID": material_id},
                    )
                if partner_id >= 0 and partner_id not in partners:
                    self._issue(
                        version,
                        (
                            "DELETED_DOCUMENT_PARTY_MASTER_MISSING"
                            if document_deleted
                            else "PARTY_PARTNER_MISSING"
                        ),
                        (
                            "Deleted source document retains a party partner ID whose master row is no longer present."
                            if document_deleted
                            else "Party row has no exact PARTNERS.fPARTID row."
                        ),
                        severity="warning" if document_deleted else "blocking",
                        evidence={"fPARTID": partner_id},
                    )
                partner_key = None
                partner_resolution = "not_applicable"
                if partner_id >= 0:
                    if partner_id in partners:
                        partner_key = _key("partner", partner_id)
                        partner_resolution = "exact_master"
                    elif document_deleted:
                        partner_resolution = "deleted_master_missing"
                    else:
                        partner_resolution = "missing_master"
                party_key = _key("party", base, row_number)
                payload = {
                    "party_key": party_key,
                    "document_key": _key("document", base),
                    "document_number": text(document.payload["fDOCNUM"], field="DOCUMENTS.fDOCNUM", maximum=12) if document else "",
                    "date": date_text(row["fDATE"], field="PARTIES.fDATE"),
                    "source_document_state": document_state,
                    "document_deleted": document_deleted,
                    "financial_reporting_eligible": reporting_eligible,
                    "source_party_base": base,
                    "source_party_row": row_number,
                    "item_key": _key("material", material_id),
                    "partner_key": partner_key,
                    "partner_resolution": partner_resolution,
                    "source_trans": integer(row["fTRANS"], field="PARTIES.fTRANS", signed=False),
                    "unit_cost": format(decimal(row["fCOST"], field="PARTIES.fCOST"), "f"),
                    "amount_only_link_used": False,
                }
                self._add(Entity("party", party_key, payload, _lineage(version)), version=version)
                parties[identity] = version
            except Exception as exc:
                self.issues.append(_value_issue(version, exc))
        return parties

    def _material_history(
        self,
        documents: Mapping[str, RawVersion],
        materials: Mapping[int, RawVersion],
        warehouses: Mapping[str, RawVersion],
        parties: Mapping[tuple[str, int], RawVersion],
        receipt_lines: Mapping[tuple[str, int], RawVersion],
    ) -> None:
        for version in self._versions("MTHI"):
            row = version.payload
            try:
                base = uuid_text(row["fBASE"], field="MTHI.fBASE")
                party_base = uuid_text(row["fPARTYBASE"], field="MTHI.fPARTYBASE")
                assert base is not None and party_base is not None
                trans = integer(row["fTRANS"], field="MTHI.fTRANS", signed=False)
                row_id = integer(row["fROWID"], field="MTHI.fROWID", signed=False)
                side = boolean(row["fDBCR"], field="MTHI.fDBCR")
                party_row = integer(row["fPARTYROW"], field="MTHI.fPARTYROW", signed=False)
                material_id = integer(row["fMTID"], field="MTHI.fMTID")
                warehouse_code = text(row["fSTORAGE"], field="MTHI.fSTORAGE", required=True, maximum=5)
                if base not in documents:
                    self._issue(
                        version,
                        "MATERIAL_HISTORY_DOCUMENT_MISSING",
                        "Material history fBASE has no exact DOCUMENTS.fISN row.",
                        evidence={"fBASE": base},
                    )
                if material_id not in materials:
                    self._issue(
                        version,
                        "MATERIAL_HISTORY_ITEM_MISSING",
                        "Material history item has no exact MATERIALS.fMTID row.",
                        evidence={"fMTID": material_id},
                    )
                if warehouse_code not in warehouses:
                    self._issue(
                        version,
                        "MATERIAL_HISTORY_WAREHOUSE_MISSING",
                        "Material history warehouse has no exact STORAGE.fCODE row.",
                        evidence={"fSTORAGE": warehouse_code},
                    )
                if (party_base, party_row) not in parties:
                    self._issue(
                        version,
                        "MATERIAL_HISTORY_PARTY_MISSING",
                        "Material history has no exact (fPARTYBASE, fPARTYROW) party row.",
                        evidence={"fPARTYBASE": party_base, "fPARTYROW": party_row},
                    )
                receipt = receipt_lines.get((base, row_id))
                if receipt is not None:
                    receipt_material = integer(receipt.payload["fMTID"], field="MTINCOMELIST.fMTID")
                    if receipt_material != material_id:
                        self._issue(
                            version,
                            "MATERIAL_HISTORY_RECEIPT_ITEM_MISMATCH",
                            "Material history and exact receipt row ID reference different materials.",
                            evidence={"history_material": material_id, "receipt_material": receipt_material},
                        )
                document = documents.get(base)
                document_state, document_deleted, reporting_eligible = _document_controls(document)
                history_key = _key("material_history", base, trans, row_id, int(side))
                payload = {
                    "material_history_key": history_key,
                    "document_key": _key("document", base),
                    "document_number": text(document.payload["fDOCNUM"], field="DOCUMENTS.fDOCNUM", maximum=12) if document else "",
                    "date": date_text(row["fDATE"], field="MTHI.fDATE"),
                    "source_document_state": document_state,
                    "document_deleted": document_deleted,
                    "financial_reporting_eligible": reporting_eligible,
                    "party_key": _key("party", party_base, party_row),
                    "item_key": _key("material", material_id),
                    "warehouse_key": _key("warehouse", warehouse_code),
                    "source_trans": trans,
                    "source_row_id": row_id,
                    "source_dbcr": int(side),
                    "quantity": format(decimal(row["fQTY"], field="MTHI.fQTY"), "f"),
                    "cost_amount": format(decimal(row["fCOSTSUMM"], field="MTHI.fCOSTSUMM"), "f"),
                    "amount": format(decimal(row["fSUMM"], field="MTHI.fSUMM"), "f"),
                    "currency": text(row["fCUR"], field="MTHI.fCUR", required=True, maximum=3).upper(),
                    "amount_only_link_used": False,
                }
                lineage_versions = [version]
                if receipt is not None:
                    lineage_versions.append(receipt)
                self._add(
                    Entity("material_history", history_key, payload, _lineage(*lineage_versions)),
                    version=version,
                )
            except Exception as exc:
                self.issues.append(_value_issue(version, exc))
