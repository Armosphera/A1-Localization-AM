"""Publication gates that compare the normalized snapshot with source controls."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from collections.abc import Mapping, Sequence
from decimal import Decimal

from .canonical import canonical_json, decimal, integer, sha256_text, text, uuid_text
from .contract import MirrorContract
from .errors import ArmsoftMirrorError
from .models import Entity, ExtractionBundle, ReconciliationResult
from .repository import RawVersion

REGISTERED_DOCUMENT_STATE = 2
NORMALIZED_CARDINALITY = {
    "ACCREST": "supplier_balance",
    "CHARTOFACC": "source_account",
    "CURR": "currency",
    "DOCUMENTS": "document",
    "LOCATIONS": "location",
    "MATERIALS": "material",
    "MTHI": "material_history",
    "MTINCOMELIST": "material_receipt",
    "MTINVOICELIST": "outbound_invoice_line",
    "MTMOVELIST": "material_movement",
    "PARTIES": "party",
    "PARTNERS": "partner",
    "QNTUNIT": "unit",
    "RECEIVEDSERVICELIST": "received_service_line",
    "RECEIVEDTAXINVOICELIST": "invoice_line",
    "SERVICES": "service",
    "STORAGE": "warehouse",
}


class Reconciler:
    def __init__(self, contract: MirrorContract) -> None:
        self.contract = contract

    def reconcile(
        self,
        *,
        bundle: ExtractionBundle,
        snapshot: Mapping[str, Mapping[str, RawVersion]],
        entities: Sequence[Entity],
    ) -> tuple[ReconciliationResult, ...]:
        results: list[ReconciliationResult] = []
        for table in sorted(bundle.controls.table_row_counts):
            source_count = bundle.controls.table_row_counts[table]
            table_contract = self.contract.table(table)
            if table_contract.imports_rows:
                mirror_count = len(snapshot.get(table, {}))
                results.append(
                    ReconciliationResult(
                        gate=f"row_count:{table}",
                        source_value=str(source_count),
                        mirror_value=str(mirror_count),
                        passed=source_count == mirror_count,
                        detail={"disposition": table_contract.disposition},
                    )
                )
            else:
                results.append(
                    ReconciliationResult(
                        gate=f"inventory_count:{table}",
                        source_value=str(source_count),
                        mirror_value=str(source_count),
                        passed=True,
                        detail={
                            "disposition": table_contract.disposition,
                            "count_only": True,
                            "count_basis": bundle.metadata["inventory_count_basis"],
                            "reason": table_contract.reason,
                        },
                    )
                )

        journals = [entity for entity in entities if entity.entity_type == "journal"]
        journal_total = sum((Decimal(str(entity.payload["amount"])) for entity in journals), Decimal("0"))
        results.extend(
            (
                self._money_gate("journal_debit_total", bundle.controls.journal_debit_total, journal_total),
                self._money_gate("journal_credit_total", bundle.controls.journal_credit_total, journal_total),
            )
        )
        balances = [entity for entity in entities if entity.entity_type == "supplier_balance"]
        balance_total = sum(
            (
                Decimal(str(entity.payload["current_balance"]))
                for entity in balances
                if entity.payload.get("partner_key") is not None
            ),
            Decimal("0"),
        )
        results.append(
            self._money_gate("supplier_balance_total", bundle.controls.supplier_balance_total, balance_total)
        )
        dimension_delta: defaultdict[tuple[str, int, str, str, str], Decimal] = defaultdict(lambda: Decimal("0"))
        currency_delta: defaultdict[tuple[str, int, str, str, str], Decimal] = defaultdict(lambda: Decimal("0"))
        for journal in journals:
            payload = journal.payload
            amount = Decimal(str(payload["amount"]))
            debit_currency_amount = Decimal(str(payload["debit_currency_amount"]))
            credit_currency_amount = Decimal(str(payload["credit_currency_amount"]))
            debit_key = (
                str(payload["debit_account"]),
                int(payload["debit_partner_id"]),
                str(payload["debit_analytic1"]),
                str(payload["debit_analytic2"]),
                str(payload["debit_currency"]),
            )
            credit_key = (
                str(payload["credit_account"]),
                int(payload["credit_partner_id"]),
                str(payload["credit_analytic1"]),
                str(payload["credit_analytic2"]),
                str(payload["credit_currency"]),
            )
            dimension_delta[debit_key] += amount
            dimension_delta[credit_key] -= amount
            currency_delta[debit_key] += debit_currency_amount
            currency_delta[credit_key] -= credit_currency_amount
        source_dimensions: set[tuple[str, int, str, str, str]] = set()
        dimension_mismatches: list[str] = []
        for balance in balances:
            payload = balance.payload
            key = (
                str(payload["source_account"]),
                int(payload["source_partner_id"]),
                str(payload["analytic1"]),
                str(payload["analytic2"]),
                str(payload["currency"]),
            )
            source_dimensions.add(key)
            opening = Decimal(str(payload["opening_balance"]))
            current = Decimal(str(payload["current_balance"]))
            opening_currency = Decimal(str(payload["opening_currency_balance"]))
            current_currency = Decimal(str(payload["current_currency_balance"]))
            if (
                opening + dimension_delta.get(key, Decimal("0")) != current
                or opening_currency + currency_delta.get(key, Decimal("0")) != current_currency
            ):
                dimension_mismatches.append("|".join(str(value) for value in key))
        ledger_only = sorted((set(dimension_delta) | set(currency_delta)) - source_dimensions)
        dimension_mismatches.extend("ledger-only:" + "|".join(str(value) for value in key) for key in ledger_only)
        results.append(
            ReconciliationResult(
                gate="supplier_balance_dimensions",
                source_value=str(len(source_dimensions)),
                mirror_value=str(len(source_dimensions) - len(dimension_mismatches)),
                passed=not dimension_mismatches,
                detail={
                    "mismatch_count": len(dimension_mismatches),
                    "mismatch_dimension_hashes": [
                        hashlib.sha256(value.encode("utf-8")).hexdigest() for value in dimension_mismatches[:20]
                    ],
                    "truncated": len(dimension_mismatches) > 20,
                },
            )
        )
        invoice_lines = [entity for entity in entities if entity.entity_type == "invoice_line"]
        invoice_total = sum(
            (Decimal(str(entity.payload["total"])) for entity in invoice_lines),
            Decimal("0"),
        )
        product_line_total = sum(
            (Decimal(str(entity.payload["subtotal"])) for entity in invoice_lines),
            Decimal("0"),
        )
        results.extend(
            (
                self._money_gate("invoice_total", bundle.controls.invoice_total, invoice_total),
                self._money_gate("product_line_total", bundle.controls.product_line_total, product_line_total),
            )
        )
        source_line_controls: dict[tuple[str, ...], str] = {}
        mirror_line_controls: dict[tuple[str, ...], str] = {}
        source_line_errors = 0
        mirror_line_errors = 0
        source_line_duplicates = 0
        mirror_line_duplicates = 0
        source_invoice_by_document: defaultdict[tuple[str, ...], Decimal] = defaultdict(
            lambda: Decimal("0")
        )
        source_product_by_document_item: defaultdict[tuple[str, ...], Decimal] = defaultdict(
            lambda: Decimal("0")
        )
        source_group_errors = 0
        for version in snapshot.get("RECEIVEDTAXINVOICELIST", {}).values():
            payload = version.payload
            try:
                source_isn = uuid_text(payload["fISN"], field="RECEIVEDTAXINVOICELIST.fISN")
                assert source_isn is not None
                row_number = integer(
                    payload["fROWNUM"],
                    field="RECEIVEDTAXINVOICELIST.fROWNUM",
                    signed=False,
                )
                item_type = text(
                    payload["fITEMTYPE"],
                    field="RECEIVEDTAXINVOICELIST.fITEMTYPE",
                    required=True,
                    maximum=1,
                )
                item_id = (
                    integer(payload["fITEMID"], field="RECEIVEDTAXINVOICELIST.fITEMID")
                    if payload["fITEMID"] is not None
                    else -1
                )
                key = (source_isn, str(row_number))
                control = {
                    "item_type": item_type,
                    "item_id": item_id,
                    "item_code": text(
                        payload["fITEMCODE"],
                        field="RECEIVEDTAXINVOICELIST.fITEMCODE",
                        maximum=20,
                    ),
                    "item_name": text(
                        payload["fITEMNAME"],
                        field="RECEIVEDTAXINVOICELIST.fITEMNAME",
                        required=True,
                        maximum=255,
                    ),
                    "unit_id": integer(
                        payload["fUNITID"], field="RECEIVEDTAXINVOICELIST.fUNITID"
                    ),
                    "unit_brief": text(
                        payload["fUNITBRIEF"],
                        field="RECEIVEDTAXINVOICELIST.fUNITBRIEF",
                        maximum=6,
                    ),
                    "quantity": format(
                        decimal(payload["fQTY"], field="RECEIVEDTAXINVOICELIST.fQTY"),
                        "f",
                    ),
                    "unit_price": format(
                        decimal(payload["fPRICE"], field="RECEIVEDTAXINVOICELIST.fPRICE"),
                        "f",
                    ),
                    "discount": format(
                        decimal(
                            payload["fDISCOUNT"],
                            field="RECEIVEDTAXINVOICELIST.fDISCOUNT",
                        ),
                        "f",
                    ),
                    "subtotal": format(
                        decimal(payload["fSUMMA"], field="RECEIVEDTAXINVOICELIST.fSUMMA"),
                        "f",
                    ),
                    "vat_amount": format(
                        decimal(
                            payload["fSUMMAVAT"],
                            field="RECEIVEDTAXINVOICELIST.fSUMMAVAT",
                        ),
                        "f",
                    ),
                    "excise_amount": format(
                        decimal(payload["fEXCISE"], field="RECEIVEDTAXINVOICELIST.fEXCISE"),
                        "f",
                    ),
                    "total": format(
                        decimal(
                            payload["fTOTALSUM"],
                            field="RECEIVEDTAXINVOICELIST.fTOTALSUM",
                        ),
                        "f",
                    ),
                }
                if key in source_line_controls:
                    source_line_duplicates += 1
                source_line_controls[key] = sha256_text(canonical_json(control))
                source_invoice_by_document[(source_isn,)] += Decimal(control["total"])
                source_product_by_document_item[(source_isn, item_type, str(item_id))] += Decimal(
                    control["subtotal"]
                )
            except (AssertionError, KeyError, ArithmeticError, ValueError, ArmsoftMirrorError):
                source_line_errors += 1
                source_group_errors += 1
        mirror_invoice_by_document: defaultdict[tuple[str, ...], Decimal] = defaultdict(
            lambda: Decimal("0")
        )
        mirror_product_by_document_item: defaultdict[tuple[str, ...], Decimal] = defaultdict(
            lambda: Decimal("0")
        )
        mirror_group_errors = 0
        for entity in invoice_lines:
            payload = entity.payload
            try:
                source_isn = uuid_text(payload["source_isn"], field="invoice_line.source_isn")
                assert source_isn is not None
                row_number = integer(
                    payload["source_row_number"],
                    field="invoice_line.source_row_number",
                    signed=False,
                )
                item_type = text(
                    payload["source_item_type"],
                    field="invoice_line.source_item_type",
                    required=True,
                    maximum=1,
                )
                item_id = integer(payload["source_item_id"], field="invoice_line.source_item_id")
                key = (source_isn, str(row_number))
                control = {
                    "item_type": item_type,
                    "item_id": item_id,
                    "item_code": text(payload["item_code"], field="invoice_line.item_code", maximum=20),
                    "item_name": text(
                        payload["item_name"],
                        field="invoice_line.item_name",
                        required=True,
                        maximum=255,
                    ),
                    "unit_id": integer(
                        payload["source_unit_id"], field="invoice_line.source_unit_id"
                    ),
                    "unit_brief": text(
                        payload["unit_brief"], field="invoice_line.unit_brief", maximum=6
                    ),
                    "quantity": format(decimal(payload["quantity"], field="invoice_line.quantity"), "f"),
                    "unit_price": format(
                        decimal(payload["unit_price"], field="invoice_line.unit_price"), "f"
                    ),
                    "discount": format(
                        decimal(payload["discount"], field="invoice_line.discount"), "f"
                    ),
                    "subtotal": format(decimal(payload["subtotal"], field="invoice_line.subtotal"), "f"),
                    "vat_amount": format(
                        decimal(payload["vat_amount"], field="invoice_line.vat_amount"), "f"
                    ),
                    "excise_amount": format(
                        decimal(payload["excise_amount"], field="invoice_line.excise_amount"),
                        "f",
                    ),
                    "total": format(decimal(payload["total"], field="invoice_line.total"), "f"),
                }
                if key in mirror_line_controls:
                    mirror_line_duplicates += 1
                mirror_line_controls[key] = sha256_text(canonical_json(control))
                mirror_invoice_by_document[(source_isn,)] += Decimal(control["total"])
                mirror_product_by_document_item[(source_isn, item_type, str(item_id))] += Decimal(
                    control["subtotal"]
                )
            except (AssertionError, KeyError, ArithmeticError, ValueError, ArmsoftMirrorError):
                mirror_line_errors += 1
                mirror_group_errors += 1
        results.extend(
            (
                self._identity_control_gate(
                    "invoice_line_controls_by_identity",
                    source_line_controls,
                    mirror_line_controls,
                    source_errors=source_line_errors,
                    mirror_errors=mirror_line_errors,
                    source_duplicates=source_line_duplicates,
                    mirror_duplicates=mirror_line_duplicates,
                ),
                self._group_money_gate(
                    "invoice_totals_by_document",
                    source_invoice_by_document,
                    mirror_invoice_by_document,
                    source_errors=source_group_errors,
                    mirror_errors=mirror_group_errors,
                ),
                self._group_money_gate(
                    "product_line_totals_by_document_item",
                    source_product_by_document_item,
                    mirror_product_by_document_item,
                    source_errors=source_group_errors,
                    mirror_errors=mirror_group_errors,
                ),
            )
        )
        pair_count = len(journals)
        entry_count = len(snapshot.get("ENTRIES", {}))
        results.append(
            ReconciliationResult(
                gate="journal_pair_cardinality",
                source_value=str(entry_count),
                mirror_value=str(pair_count * 2),
                passed=entry_count == pair_count * 2,
                detail={"logical_journal_count": pair_count, "required_sides": [0, 1]},
            )
        )
        document_keys = {entity.entity_key for entity in entities if entity.entity_type == "document"}
        dangling = sorted(
            entity.entity_key
            for entity in entities
            if entity.entity_type
            in {
                "invoice_line",
                "journal",
                "material_history",
                "material_movement",
                "material_receipt",
                "party",
                "received_service_line",
            }
            and entity.payload.get("document_key") not in document_keys
        )
        results.append(
            ReconciliationResult(
                gate="document_link_cardinality",
                source_value="0",
                mirror_value=str(len(dangling)),
                passed=not dangling,
                detail={"dangling_entity_keys": dangling[:20], "truncated": len(dangling) > 20},
            )
        )
        documents_by_key = {
            entity.entity_key: entity
            for entity in entities
            if entity.entity_type == "document"
        }
        linked_entity_types = {
            "invoice_line",
            "journal",
            "material_history",
            "material_movement",
            "material_receipt",
            "party",
            "received_service_line",
        }
        reporting_eligibility_errors: list[str] = []
        for entity in entities:
            if entity.entity_type == "document":
                document = entity
            elif entity.entity_type in linked_entity_types:
                document = documents_by_key.get(str(entity.payload.get("document_key")))
                if document is None:
                    continue
            else:
                continue
            expected = document.payload.get("document_state") == REGISTERED_DOCUMENT_STATE
            if entity.payload.get("financial_reporting_eligible") is not expected:
                reporting_eligibility_errors.append(f"{entity.entity_type}:{entity.entity_key}")
        results.append(
            ReconciliationResult(
                gate="financial_reporting_eligibility",
                source_value="0",
                mirror_value=str(len(reporting_eligibility_errors)),
                passed=not reporting_eligibility_errors,
                detail={
                    "mismatch_entity_hashes": [
                        hashlib.sha256(value.encode("utf-8")).hexdigest()
                        for value in reporting_eligibility_errors[:20]
                    ],
                    "truncated": len(reporting_eligibility_errors) > 20,
                    "registered_source_state": REGISTERED_DOCUMENT_STATE,
                },
            )
        )
        entity_counts: defaultdict[str, int] = defaultdict(int)
        amount_only_entities: list[str] = []
        missing_lineage: list[str] = []
        for entity in entities:
            entity_counts[entity.entity_type] += 1
            if entity.payload.get("amount_only_link_used") is True:
                amount_only_entities.append(f"{entity.entity_type}:{entity.entity_key}")
            if not entity.lineage:
                missing_lineage.append(f"{entity.entity_type}:{entity.entity_key}")
        for table, entity_type in sorted(NORMALIZED_CARDINALITY.items()):
            raw_count = len(snapshot.get(table, {}))
            entity_count = entity_counts[entity_type]
            results.append(
                ReconciliationResult(
                    gate=f"normalized_cardinality:{table}",
                    source_value=str(raw_count),
                    mirror_value=str(entity_count),
                    passed=raw_count == entity_count,
                    detail={"entity_type": entity_type, "one_to_one_required": True},
                )
            )
        results.extend(
            (
                ReconciliationResult(
                    gate="amount_only_link_usage",
                    source_value="0",
                    mirror_value=str(len(amount_only_entities)),
                    passed=not amount_only_entities,
                    detail={
                        "entity_key_hashes": [
                            hashlib.sha256(value.encode("utf-8")).hexdigest()
                            for value in amount_only_entities[:20]
                        ],
                        "truncated": len(amount_only_entities) > 20,
                    },
                ),
                ReconciliationResult(
                    gate="normalized_lineage_completeness",
                    source_value="0",
                    mirror_value=str(len(missing_lineage)),
                    passed=not missing_lineage,
                    detail={
                        "entity_key_hashes": [
                            hashlib.sha256(value.encode("utf-8")).hexdigest()
                            for value in missing_lineage[:20]
                        ],
                        "truncated": len(missing_lineage) > 20,
                    },
                ),
            )
        )
        return tuple(sorted(results, key=lambda item: item.gate))

    @staticmethod
    def _money_gate(gate: str, source: Decimal, mirror: Decimal) -> ReconciliationResult:
        return ReconciliationResult(
            gate=gate,
            source_value=format(source, "f"),
            mirror_value=format(mirror, "f"),
            passed=source == mirror,
            detail={"tolerance": "0", "exact_decimal": True},
        )

    @staticmethod
    def _group_money_gate(
        gate: str,
        source: Mapping[tuple[str, ...], Decimal],
        mirror: Mapping[tuple[str, ...], Decimal],
        *,
        source_errors: int,
        mirror_errors: int,
    ) -> ReconciliationResult:
        keys = set(source) | set(mirror)
        mismatches = sorted(
            key for key in keys if source.get(key, Decimal("0")) != mirror.get(key, Decimal("0"))
        )
        return ReconciliationResult(
            gate=gate,
            source_value=str(len(source)),
            mirror_value=str(len(keys) - len(mismatches)),
            passed=not mismatches and source_errors == 0 and mirror_errors == 0,
            detail={
                "source_group_count": len(source),
                "mirror_group_count": len(mirror),
                "source_error_count": source_errors,
                "mirror_error_count": mirror_errors,
                "mismatch_count": len(mismatches),
                "mismatch_identity_hashes": [
                    hashlib.sha256("\x1f".join(key).encode("utf-8")).hexdigest()
                    for key in mismatches[:20]
                ],
                "truncated": len(mismatches) > 20,
                "tolerance": "0",
                "exact_decimal": True,
            },
        )

    @staticmethod
    def _identity_control_gate(
        gate: str,
        source: Mapping[tuple[str, ...], str],
        mirror: Mapping[tuple[str, ...], str],
        *,
        source_errors: int,
        mirror_errors: int,
        source_duplicates: int,
        mirror_duplicates: int,
    ) -> ReconciliationResult:
        keys = set(source) | set(mirror)
        mismatches = sorted(key for key in keys if source.get(key) != mirror.get(key))
        return ReconciliationResult(
            gate=gate,
            source_value=str(len(source)),
            mirror_value=str(len(keys) - len(mismatches)),
            passed=(
                not mismatches
                and source_errors == 0
                and mirror_errors == 0
                and source_duplicates == 0
                and mirror_duplicates == 0
            ),
            detail={
                "identity_fields": ["fISN", "fROWNUM"],
                "source_identity_count": len(source),
                "mirror_identity_count": len(mirror),
                "source_error_count": source_errors,
                "mirror_error_count": mirror_errors,
                "source_duplicate_count": source_duplicates,
                "mirror_duplicate_count": mirror_duplicates,
                "mismatch_count": len(mismatches),
                "mismatch_identity_hashes": [
                    hashlib.sha256("\x1f".join(key).encode("utf-8")).hexdigest()
                    for key in mismatches[:20]
                ],
                "truncated": len(mismatches) > 20,
                "control_fields": [
                    "fITEMTYPE",
                    "fITEMID",
                    "fITEMCODE",
                    "fITEMNAME",
                    "fUNITID",
                    "fUNITBRIEF",
                    "fQTY",
                    "fPRICE",
                    "fDISCOUNT",
                    "fSUMMA",
                    "fSUMMAVAT",
                    "fEXCISE",
                    "fTOTALSUM",
                ],
            },
        )
