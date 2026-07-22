"""Regression tests for the immutable incremental Armsoft source mirror."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import sys
import tempfile
import time
import unittest
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = ROOT / "connectors" / "a1_armsoft_mirror"
sys.path.insert(0, str(PACKAGE_ROOT))

from a1_armsoft_mirror import (  # noqa: E402
    Entity,
    ExtractedRow,
    ExtractionBundle,
    InventoryRecord,
    Issue,
    MirrorContract,
    MirrorRepository,
    SourceControls,
    SqlSourceProfile,
    SyncEngine,
    SyncWorker,
    TableExtract,
    load_sql_publication_evidence,
)
from a1_armsoft_mirror.canonical import sha256_text  # noqa: E402
from a1_armsoft_mirror.errors import (  # noqa: E402
    AmbiguousSourceIdentityError,
    ContractError,
    SourceError,
)
from a1_armsoft_mirror.normalization import TraceNormalizer  # noqa: E402

PURCHASE_ISN = "00000000-0000-4000-8000-000000000501"
INVOICE_ISN = "00000000-0000-4000-8000-000000000502"
OUTBOUND_INVOICE_ISN = "00000000-0000-4000-8000-000000000503"
CHANGED_AT = "2026-07-15T08:00:00Z"


def _ts(value: int) -> str:
    return f"{value:016X}"


def synthetic_rows(amount: str = "120.0000") -> dict[str, list[dict]]:
    return {
        "ACCREST": [
            {
                "fACC": "2111",
                "fPARTID": -1,
                "fANALYTIC1": "",
                "fANALYTIC2": "",
                "fCUR": "AMD",
                "fINITREM": "0.0000",
                "fINITCURREM": "0.0000",
                "fREM": amount,
                "fCURREM": amount,
            },
            {
                "fACC": "5211",
                "fPARTID": 200,
                "fANALYTIC1": "",
                "fANALYTIC2": "",
                "fCUR": "AMD",
                "fINITREM": "0.0000",
                "fINITCURREM": "0.0000",
                "fREM": f"-{amount}",
                "fCURREM": f"-{amount}",
            },
        ],
        "CHARTOFACC": [
            {
                "fACC": account,
                "fCAPTION": caption,
                "fPATH": account,
                "fPARENT": account[:2],
                "fLEAF": True,
                "fTYPE": "A",
                "fIDENT": False,
                "fANALYTIC1": False,
                "fANALYTIC2": False,
                "fOFFBALANCE": False,
                "fCURRENCIES": "AMD",
                "fTS": _ts(index),
                "fCAPTIONRU": None,
                "fACCISN": f"00000000-0000-4000-8000-{index:012d}",
            }
            for index, (account, caption) in enumerate(
                (("2111", "Synthetic inventory"), ("5211", "Synthetic payable")), start=1
            )
        ],
        "CURR": [
            {
                "fCUR": "AMD",
                "fCAPTION": "Armenian dram",
                "fUNITNAME": "dram",
                "fCENTNAME": "luma",
                "fTS": _ts(3),
            }
        ],
        "DOCUMENTS": [
            {
                "fISN": PURCHASE_ISN,
                "fDOCTYPE": 8,
                "fDOCSTATE": 2,
                "fDATE": "2026-01-02",
                "fDOCNUM": "SYN-001",
                "fCUR": "AMD",
                "fSUMM": amount,
                "fPARTNAME": "Synthetic supplier",
                "fBASEISN": INVOICE_ISN,
                "fPARTID": 200,
                "fCRPARTID": -1,
                "fMTID": -1,
                "fINVN": "SYN-001",
                "fINVDATE": "2026-01-02",
                "fENTRYSTATE": 2,
                "fCHANGEDATE": "2026-07-15T08:00:00.000",
                "fTS": _ts(4),
            },
            {
                "fISN": INVOICE_ISN,
                "fDOCTYPE": 21,
                "fDOCSTATE": 2,
                "fDATE": "2026-01-02",
                "fDOCNUM": "SYN-001",
                "fCUR": "AMD",
                "fSUMM": "0.0000",
                "fPARTNAME": "",
                "fBASEISN": None,
                "fPARTID": -1,
                "fCRPARTID": -1,
                "fMTID": -1,
                "fINVN": "SYN-001",
                "fINVDATE": "2026-01-02",
                "fENTRYSTATE": 0,
                "fCHANGEDATE": "2026-07-15T08:00:00.000",
                "fTS": _ts(5),
            },
        ],
        "ENTRIES": [
            {
                "fDATE": "2026-01-02",
                "fACC": "5211",
                "fACCCOR": "2111",
                "fPARTID": 200,
                "fPARTIDCOR": -1,
                "fANALYTIC1": "",
                "fANALYTIC1COR": "",
                "fANALYTIC2": "",
                "fANALYTIC2COR": "",
                "fCUR": "AMD",
                "fCURCOR": "AMD",
                "fDBCR": False,
                "fSUMM": amount,
                "fCURSUMM": amount,
                "fBASE": PURCHASE_ISN,
                "fDOCNUM": "SYN-001",
                "fTRANS": 1,
                "fOP": "M",
                "fSYSTEMGENERATE": True,
            },
            {
                "fDATE": "2026-01-02",
                "fACC": "2111",
                "fACCCOR": "5211",
                "fPARTID": -1,
                "fPARTIDCOR": 200,
                "fANALYTIC1": "",
                "fANALYTIC1COR": "",
                "fANALYTIC2": "",
                "fANALYTIC2COR": "",
                "fCUR": "AMD",
                "fCURCOR": "AMD",
                "fDBCR": True,
                "fSUMM": amount,
                "fCURSUMM": amount,
                "fBASE": PURCHASE_ISN,
                "fDOCNUM": "SYN-001",
                "fTRANS": 1,
                "fOP": "M",
                "fSYSTEMGENERATE": True,
            },
        ],
        "LOCATIONS": [{"fCODE": "AM", "fCAPTION": "Synthetic location", "fTYPE": "C"}],
        "MATERIALS": [
            {
                "fMTID": 300,
                "fMTCODE": "SYN-ITEM",
                "fCAPTION": "Synthetic packaged item",
                "fFULLCAPTION": "Synthetic packaged item",
                "fUNIT": "001",
                "fGROUP": "SYN",
                "fCPACODE": "0000",
                "fACC": "2111",
                "fBARCODE": "",
                "fEXTERNALCODE": "",
                "fINCOMEACC": "",
                "fRETAILINCOMEACC": "",
                "fEXPENSEACC": "",
                "fTS": _ts(6),
                "fRETURNINCOMEACC": "",
            }
        ],
        "MTHI": [
            {
                "fPARTYBASE": PURCHASE_ISN,
                "fPARTYROW": 0,
                "fDATE": "2026-01-02",
                "fMTID": 300,
                "fSTORAGE": "001",
                "fACC": "2111",
                "fANALYTIC1": "",
                "fANALYTIC2": "",
                "fQTY": "2.0000",
                "fCOSTSUMM": amount,
                "fCOSTVATSUMM": amount,
                "fSUMM": "0.0000",
                "fVATSUMM": "0.0000",
                "fCUR": "AMD",
                "fCURCOSTSUMM": amount,
                "fCURSUMM": "0.0000",
                "fDBCR": True,
                "fBASE": PURCHASE_ISN,
                "fTRANS": 2,
                "fROWID": 0,
                "fDOCNUM": "SYN-001",
                "fOP": "I",
                "fPARTIDCOROBJECT": -1,
                "fOTHERCOROBJECT": "",
            }
        ],
        "MTINCOMELIST": [
            {
                "fISN": PURCHASE_ISN,
                "fROWNUM": 0,
                "fMTID": 300,
                "fINITIALCOST": "60.0000",
                "fDISCOUNT": "0.0000",
                "fCOST": "60.0000",
                "fCOSTVAT": "60.0000",
                "fVAT": False,
                "fQUANTITY": "2.0000",
                "fSUMMA": amount,
                "fACC": "2111",
                "fCPACODE": "0000",
                "fROWID": 0,
            }
        ],
        "MTINVOICELIST": [],
        "MTMOVELIST": [],
        "PARTIES": [
            {
                "fDATE": "2026-01-02",
                "fPARTYBASE": PURCHASE_ISN,
                "fPARTYROW": 0,
                "fMTID": 300,
                "fPARTID": 200,
                "fCOST": "60.0000",
                "fCOSTVAT": "60.0000",
                "fVAT": False,
                "fGLOBALPARTYBASE": PURCHASE_ISN,
                "fGLOBALPARTYROW": 0,
                "fTRANS": 1,
                "fEXPIREDDATE": "2099-12-31",
                "fEXPDATEDOCISN": "00000000-0000-0000-0000-000000000000",
            }
        ],
        "PARTNERS": [
            {
                "fPARTID": 200,
                "fPARTCODE": "SYN-SUP",
                "fCAPTION": "Synthetic supplier",
                "fFULLCAPTION": "Synthetic supplier LLC",
                "fTYPE": "01",
                "fTAXCODE": "00000000",
                "fVATPAYER": True,
                "fFOREIGN": False,
                "fPARTISN": "00000000-0000-4000-8000-000000000200",
                "fTS": _ts(7),
            }
        ],
        "QNTUNIT": [
            {
                "fCODE": "001",
                "fCAPTION": "Synthetic box",
                "fBRIEF": "box",
                "fFRACTION": False,
                "fUNITID": 0,
                "fTS": _ts(8),
            },
            {
                "fCODE": "002",
                "fCAPTION": "Synthetic piece",
                "fBRIEF": "pc",
                "fFRACTION": False,
                "fUNITID": 0,
                "fTS": _ts(9),
            },
        ],
        "RECEIVEDSERVICELIST": [],
        "RECEIVEDTAXINVOICELIST": [
            {
                "fISN": INVOICE_ISN,
                "fROWNUM": 0,
                "fITEMTYPE": "1",
                "fITEMTYPECAPTION": "Material",
                "fITEMID": 300,
                "fITEMCODE": "SYN-ITEM",
                "fITEMNAMEFROMDIRECTORY": "Synthetic packaged item",
                "fITEMEXTERNALCODE": "",
                "fITEMNAME": "Synthetic packaged item",
                "fUNITID": 0,
                "fUNITBRIEF": "box",
                "fVOLUME": "0.0000",
                "fQTY": "2.0000",
                "fPRICE": "60.0000",
                "fDISCOUNT": "0.0000",
                "fSUMMA": amount,
                "fTAREPRICE": "0.0000",
                "fEXCISERATE": "0.0000",
                "fEXCISE": "0.0000",
                "fVAT": "0.0000",
                "fSUMMAVAT": "0.0000",
                "fTOTALSUM": amount,
                "fDEALTYPE": "1",
                "fCPACODE": "0000",
            }
        ],
        "SERVICES": [],
        "STORAGE": [{"fCODE": "001", "fCAPTION": "Synthetic main warehouse", "fDEFAULT": True, "fTS": _ts(10)}],
    }


def synthetic_outbound_invoice_line() -> dict:
    return {
        "fISN": OUTBOUND_INVOICE_ISN,
        "fROWNUM": 1,
        "fITEMTYPE": 1,
        "fITEMID": 300,
        "fITEMNAME": "Synthetic packaged item",
        "fUNITBRIEF": "box",
        "fSTORAGE": "001",
        "fQUANTITY": "6.0000",
        "fINITPRICE": "32.0000",
        "fDISCOUNT": "0.0000",
        "fPRICE": "32.0000",
        "fSUMMA": "192.0000",
        "fSUMMA1": "192.0000",
        "fENVFEEPERCENT": "0.0000",
        "fENVFEESUMMA": "0.0000",
        "fVAT": False,
        "fEXPMETHOD": "1",
        "fACCEXPENSE": "7111",
        "fACCINCOME": "6111",
        "fPARTYMETHOD": False,
        "fROWID": 0,
        "fROWISN": None,
        "fDEALTYPE": "",
    }


def make_bundle(
    contract: MirrorContract,
    *,
    extraction_id: str = "synthetic-extract-001",
    rows: dict[str, list[dict]] | None = None,
    tables: set[str] | None = None,
    mode: str = "full",
    retry_of: str | None = None,
    controls_override: dict | None = None,
    extra_inventory: dict[str, int] | None = None,
    changed_parents: tuple[str, ...] = (PURCHASE_ISN, INVOICE_ISN),
) -> ExtractionBundle:
    source_rows = copy.deepcopy(rows or synthetic_rows())
    document_cursor = max(
        (str(row["fTS"]) for row in source_rows["DOCUMENTS"] if row.get("fTS")),
        default="00",
    )
    selected = tables or {name for name, table in contract.tables.items() if table.imports_rows}
    extracts = []
    for table in sorted(selected):
        table_contract = contract.table(table)
        table_rows = source_rows[table]
        if mode == "full":
            table_mode = "full"
        elif table_contract.change_strategy == "rowversion":
            table_mode = "delta"
        elif table_contract.change_strategy == "parent-document":
            table_mode = "parent-delta"
        else:
            table_mode = "full"
        extracted_rows = []
        for row in table_rows:
            token = row.get("fTS") if table_contract.change_strategy == "rowversion" else None
            extracted_rows.append(
                ExtractedRow(
                    values=row,
                    change_token=token,
                    changed_at=CHANGED_AT,
                )
            )
        extracts.append(
            TableExtract(
                table=table,
                mode=table_mode,
                rows=tuple(extracted_rows),
                schema_columns=table_contract.fields,
                cursor_after=(
                    max((row.change_token for row in extracted_rows if row.change_token), default="00")
                    if table_contract.change_strategy == "rowversion"
                    else document_cursor
                    if table_contract.change_strategy == "parent-document"
                    else None
                ),
                cursor_changed_at=CHANGED_AT,
                window_start=None if mode == "full" else "2026-07-13T08:00:00Z",
                window_end=CHANGED_AT,
                parent_document_ids=changed_parents if table_mode == "parent-delta" else (),
            )
        )
    counts = {name: len(source_rows[name]) if table.imports_rows else 0 for name, table in contract.tables.items()}
    counts.update(extra_inventory or {})
    controls = {
        "journal_debit_total": sum(
            (
                Decimal(row["fSUMM"])
                for row in source_rows["ENTRIES"]
                if not bool(row["fDBCR"])
            ),
            Decimal("0"),
        ),
        "journal_credit_total": sum(
            (
                Decimal(row["fSUMM"])
                for row in source_rows["ENTRIES"]
                if bool(row["fDBCR"])
            ),
            Decimal("0"),
        ),
        "supplier_balance_total": sum(
            (Decimal(row["fREM"]) for row in source_rows["ACCREST"] if int(row["fPARTID"]) >= 0),
            Decimal("0"),
        ),
        "invoice_total": sum(
            (Decimal(row["fTOTALSUM"]) for row in source_rows["RECEIVEDTAXINVOICELIST"]),
            Decimal("0"),
        ),
        "product_line_total": sum(
            (Decimal(row["fSUMMA"]) for row in source_rows["RECEIVEDTAXINVOICELIST"]),
            Decimal("0"),
        ),
    }
    controls.update(controls_override or {})
    return ExtractionBundle(
        profile_id="synthetic-profile",
        source_company_code="SYNTHETIC-COMPANY",
        source_product="Armsoft Accountant synthetic fixture",
        source_version="SYNTHETIC-7.3.33",
        source_database_identity_sha256="a" * 64,
        extracted_at=CHANGED_AT,
        inventory=tuple(InventoryRecord(name, count) for name, count in sorted(counts.items())),
        tables=tuple(extracts),
        controls=SourceControls(table_row_counts=counts, **controls),
        contract_sha256=contract.digest,
        extraction_id=extraction_id,
        retry_of=retry_of,
        metadata={
            "synthetic_only": True,
            "inventory_complete": True,
            "inventory_count_basis": "synthetic-exact",
            "database_read_only": True,
            "source_access_read_only": True,
            "least_privilege_select_scope": True,
            "snapshot_consistent": True,
            "network_exposed": False,
            "schema_verified": True,
            "source_schema_sha256": "3" * 64,
        },
    )


class TestArmsoftMirror(unittest.TestCase):
    def setUp(self):
        self.contract = MirrorContract.load()
        self.temp = tempfile.TemporaryDirectory(prefix="a1-armsoft-mirror-")
        root = Path(self.temp.name)
        os.chmod(root, 0o700)
        self.database = root / "mirror.sqlite3"
        self.repository = MirrorRepository(self.database)
        self.engine = SyncEngine(self.repository, self.contract)

    def test_publication_requires_inventory_count_basis_and_select_scope(self):
        baseline = make_bundle(self.contract)
        for key in ("inventory_count_basis", "least_privilege_select_scope"):
            metadata = dict(baseline.metadata)
            metadata.pop(key)
            with self.assertRaisesRegex(ContractError, "complete inventory"):
                self.engine.sync(
                    replace(
                        baseline,
                        extraction_id=f"synthetic-missing-{key}",
                        metadata=metadata,
                    )
                )

    def tearDown(self):
        self.temp.cleanup()

    def test_full_sync_is_reconciled_idempotent_and_traces_exact_keys(self):
        bundle = make_bundle(self.contract)

        first = self.engine.sync(bundle)
        replay = self.engine.sync(bundle)

        self.assertTrue(first.published)
        self.assertTrue(first.reconciliation_passed)
        self.assertFalse(first.idempotent)
        self.assertTrue(replay.idempotent)
        self.assertEqual(replay.run_id, first.run_id)
        self.assertEqual(first.blocking_issue_count, 0)
        self.assertEqual(self.database.stat().st_mode & 0o777, 0o600)
        status = self.repository.status("synthetic-profile")
        self.assertEqual(
            status["cursor_count"],
            len([table for table in self.contract.tables.values() if table.imports_rows]),
        )
        self.assertEqual(
            {cursor["source_table"] for cursor in status["cursors"]},
            {name for name, table in self.contract.tables.items() if table.imports_rows},
        )
        self.assertNotIn("cursor_token", status["cursors"][0])

        self.assertTrue(status["latest_reconciliation"]["passed"])
        self.assertEqual(status["latest_reconciliation"]["failed_gate_count"], 0)

        with self.assertRaises(AmbiguousSourceIdentityError):
            self.repository.trace_document("synthetic-profile", "SYN-001")
        trace = self.repository.trace_document(
            "synthetic-profile",
            source_isn=PURCHASE_ISN,
        )
        types = [record["entity_type"] for record in trace["records"]]
        self.assertEqual(len(trace["exact_document_keys"]), 2)
        self.assertFalse(trace["amount_only_link_used"])
        self.assertIn("journal", types)
        self.assertIn("invoice_line", types)
        self.assertIn("material", types)
        self.assertIn("material_history", types)
        self.assertIn("warehouse", types)
        journal = next(record for record in trace["records"] if record["entity_type"] == "journal")
        self.assertEqual(
            journal["payload"]["source_isn"],
            "00000000-0000-4000-8000-000000000501",
        )
        line = next(record for record in trace["records"] if record["entity_type"] == "invoice_line")
        self.assertEqual(line["payload"]["quantity"], "2.0000")
        self.assertEqual(line["payload"]["unit_price"], "60.0000")
        self.assertEqual(line["payload"]["unit_link_method"], "catalog_unit_code")
        self.assertEqual(len([record for record in trace["records"] if record["entity_type"] == "invoice_line"]), 1)
        balance = next(record for record in trace["records"] if record["entity_type"] == "supplier_balance")
        self.assertEqual(balance["payload"]["amount_owed"], "120.0000")
        reconciliations = self.repository.reconciliations(first.run_id)
        self.assertTrue(all(item["passed"] for item in reconciliations))
        gates = {item["gate"] for item in reconciliations}
        self.assertIn("amount_only_link_usage", gates)
        self.assertIn("normalized_lineage_completeness", gates)
        self.assertIn("normalized_cardinality:DOCUMENTS", gates)
        self.assertIn("invoice_line_controls_by_identity", gates)
        self.assertIn("invoice_totals_by_document", gates)
        self.assertIn("product_line_totals_by_document_item", gates)
        unmapped = self.repository.unmapped_records("synthetic-profile")
        self.assertEqual(unmapped["inventory_count"], len(self.contract.tables))
        self.assertFalse(unmapped["inventory_truncated"])
        payables = self.repository.supplier_balances("synthetic-profile")
        self.assertEqual(len(payables), 1)
        self.assertEqual(payables[0]["payload"]["amount_owed"], "120.0000")
        supplier = self.repository.trace_supplier(
            "synthetic-profile",
            "partner:200",
            balance_key=payables[0]["entity_key"],
        )
        supplier_types = {record["entity_type"] for record in supplier["records"]}
        self.assertEqual(supplier["balance_key"], payables[0]["entity_key"])
        self.assertEqual(
            [record["entity_key"] for record in supplier["records"] if record["entity_type"] == "supplier_balance"],
            [payables[0]["entity_key"]],
        )
        self.assertTrue({"journal", "document", "invoice_line", "material", "unit", "warehouse"} <= supplier_types)

    def test_hybrid_sql_publication_evidence_rebinds_latest_entities_and_all_gates(self):
        result = self.engine.sync(make_bundle(self.contract))

        evidence = load_sql_publication_evidence(
            self.repository,
            profile_id="synthetic-profile",
            run_id=result.run_id,
        )

        self.assertEqual(evidence.run_id, result.run_id)
        self.assertEqual(evidence.contract_sha256, self.contract.digest)
        self.assertEqual(evidence.source_database_identity_sha256, "a" * 64)
        self.assertGreater(evidence.reconciliation_gate_count, 0)
        self.assertTrue(evidence.entities)
        self.assertRegex(evidence.entity_set_sha256, r"^[0-9a-f]{64}$")

    def test_outbound_invoice_lines_preserve_exact_links_without_financial_duplication(self):
        rows = synthetic_rows()
        rows["DOCUMENTS"].append(
            {
                "fISN": OUTBOUND_INVOICE_ISN,
                "fDOCTYPE": 77,
                "fDOCSTATE": 2,
                "fDATE": "2026-01-03",
                "fDOCNUM": "SYN-OUT-001",
                "fCUR": "AMD",
                "fSUMM": "192.0000",
                "fPARTNAME": "Synthetic customer",
                "fBASEISN": None,
                "fPARTID": -1,
                "fCRPARTID": -1,
                "fMTID": -1,
                "fINVN": "SYN-OUT-001",
                "fINVDATE": "2026-01-03",
                "fENTRYSTATE": 2,
                "fCHANGEDATE": "2026-07-15T08:00:00.000",
                "fTS": _ts(11),
            }
        )
        rows["MTINVOICELIST"] = [synthetic_outbound_invoice_line()]

        result = self.engine.sync(
            make_bundle(
                self.contract,
                extraction_id="synthetic-outbound-invoice",
                rows=rows,
                changed_parents=(PURCHASE_ISN, INVOICE_ISN, OUTBOUND_INVOICE_ISN),
            )
        )

        self.assertTrue(result.published)
        trace = self.repository.trace_document(
            "synthetic-profile",
            source_isn=OUTBOUND_INVOICE_ISN,
        )
        line = next(
            record
            for record in trace["records"]
            if record["entity_type"] == "outbound_invoice_line"
        )
        self.assertEqual(
            line["entity_key"],
            f"outbound_invoice_line:{OUTBOUND_INVOICE_ISN}:0",
        )
        self.assertEqual(line["payload"]["source_row_id"], 0)
        self.assertEqual(line["payload"]["item_key"], "material:300")
        self.assertEqual(line["payload"]["unit_key"], "unit:001")
        self.assertEqual(line["payload"]["storage_key"], "warehouse:001")
        self.assertEqual(line["payload"]["expense_method"], "1")
        self.assertFalse(line["payload"]["party_method"])
        self.assertEqual(line["payload"]["deal_type"], "")
        self.assertFalse(line["payload"]["amount_only_link_used"])
        self.assertNotIn("journal", {record["entity_type"] for record in trace["records"]})

        gates = {item["gate"]: item for item in self.repository.reconciliations(result.run_id)}
        self.assertEqual(gates["normalized_cardinality:MTINVOICELIST"]["mirror_value"], "1")
        self.assertEqual(gates["journal_debit_total"]["mirror_value"], "120.0000")
        self.assertEqual(gates["invoice_total"]["mirror_value"], "120.0000")
        self.assertEqual(gates["product_line_total"]["mirror_value"], "120.0000")

    def test_outbound_invoice_row_retains_multiple_stable_link_issues(self):
        rows = synthetic_rows()
        line = synthetic_outbound_invoice_line()
        line["fITEMID"] = 999
        line["fSTORAGE"] = "MISS"
        rows["MTINVOICELIST"] = [line]

        first = self.engine.sync(
            make_bundle(
                self.contract,
                extraction_id="synthetic-outbound-missing-links",
                rows=rows,
                changed_parents=(PURCHASE_ISN, INVOICE_ISN, OUTBOUND_INVOICE_ISN),
            )
        )
        first_issues = self.repository.unmapped_records("synthetic-profile")["issues"]
        retry = self.engine.sync(
            make_bundle(
                self.contract,
                extraction_id="synthetic-outbound-missing-links-retry",
                rows=rows,
                retry_of=first.run_id,
                changed_parents=(PURCHASE_ISN, INVOICE_ISN, OUTBOUND_INVOICE_ISN),
            )
        )
        retry_issues = self.repository.unmapped_records("synthetic-profile")["issues"]

        expected_rules = {
            "OUTBOUND_INLINE_ITEM_NO_DIRECTORY_LINK",
            "OUTBOUND_INVOICE_DOCUMENT_MISSING",
            "OUTBOUND_INVOICE_ITEM_MISSING",
            "OUTBOUND_INVOICE_STORAGE_MISSING",
        }
        self.assertEqual(first.state, "quarantined")
        self.assertEqual(retry.state, "quarantined")
        self.assertTrue(expected_rules <= {issue["rule_code"] for issue in retry_issues})
        self.assertTrue(
            {issue["fingerprint"] for issue in first_issues}
            <= {issue["fingerprint"] for issue in retry_issues}
        )

    def test_multicurrency_journal_reconciles_side_specific_currency_amounts(self):
        rows = synthetic_rows("39120.0000")
        rows["CURR"].append(
            {
                "fCUR": "USD",
                "fCAPTION": "US dollar",
                "fUNITNAME": "dollar",
                "fCENTNAME": "cent",
                "fTS": _ts(12),
            }
        )
        rows["DOCUMENTS"][0]["fCUR"] = "USD"
        rows["ENTRIES"][0].update(
            {"fCUR": "USD", "fCURCOR": "AMD", "fCURSUMM": "100.0000"}
        )
        rows["ENTRIES"][1].update(
            {"fCUR": "AMD", "fCURCOR": "USD", "fCURSUMM": "39120.0000"}
        )
        rows["ACCREST"][1].update(
            {"fCUR": "USD", "fREM": "-39120.0000", "fCURREM": "-100.0000"}
        )

        result = self.engine.sync(
            make_bundle(
                self.contract,
                extraction_id="synthetic-multicurrency-journal",
                rows=rows,
            )
        )

        self.assertTrue(result.published)
        trace = self.repository.trace_supplier(
            "synthetic-profile",
            "partner:200",
            balance_key="balance:5211:200:-:-:USD",
        )
        journal = next(
            record for record in trace["records"] if record["entity_type"] == "journal"
        )
        self.assertEqual(journal["payload"]["debit_currency"], "AMD")
        self.assertEqual(journal["payload"]["debit_currency_amount"], "39120.0000")
        self.assertEqual(journal["payload"]["credit_currency"], "USD")
        self.assertEqual(journal["payload"]["credit_currency_amount"], "100.0000")
        self.assertTrue(trace["dimension_reconciled"])
        self.assertTrue(
            next(
                gate
                for gate in self.repository.reconciliations(result.run_id)
                if gate["gate"] == "supplier_balance_dimensions"
            )["passed"]
        )

    def test_same_currency_journal_amount_mismatch_remains_blocking(self):
        rows = synthetic_rows()
        rows["ENTRIES"][1]["fCURSUMM"] = "119.9900"

        result = self.engine.sync(
            make_bundle(
                self.contract,
                extraction_id="synthetic-same-currency-amount-mismatch",
                rows=rows,
            )
        )
        rules = {
            item["rule_code"]
            for item in self.repository.unmapped_records("synthetic-profile")["issues"]
        }

        self.assertEqual(result.state, "quarantined")
        self.assertIn("JOURNAL_SAME_CURRENCY_AMOUNT_MISMATCH", rules)

    def test_invoice_line_allows_half_amd_rounding_but_rejects_more(self):
        rounded_rows = synthetic_rows()
        rounded_rows["RECEIVEDTAXINVOICELIST"][0]["fSUMMAVAT"] = "0.5000"
        rounded = self.engine.sync(
            make_bundle(
                self.contract,
                extraction_id="synthetic-invoice-half-amd-rounding",
                rows=rounded_rows,
            )
        )

        excessive_rows = synthetic_rows()
        excessive_rows["RECEIVEDTAXINVOICELIST"][0]["fSUMMAVAT"] = "0.5100"
        excessive = self.engine.sync(
            make_bundle(
                self.contract,
                extraction_id="synthetic-invoice-rounding-exceeded",
                rows=excessive_rows,
            )
        )
        rules = {
            item["rule_code"]
            for item in self.repository.unmapped_records("synthetic-profile")["issues"]
        }

        self.assertTrue(rounded.published)
        self.assertEqual(excessive.state, "quarantined")
        self.assertIn("INVOICE_LINE_TOTAL_MISMATCH", rules)

    def test_runtime_contract_rejects_exact_identity_and_linkage_drift(self):
        source = PACKAGE_ROOT / "contract_lock.json"
        for field, expected_message in (("fDBCR", "exact identity"), ("fPARTIDCOR", "linkage fields")):
            payload = json.loads(source.read_text(encoding="utf-8"))
            if field == "fDBCR":
                payload["tables"]["ENTRIES"]["identity"].remove(field)
            else:
                payload["tables"]["ENTRIES"]["fields"].remove(field)
            lock = Path(self.temp.name) / f"contract-{field}.json"
            digest = Path(self.temp.name) / f"contract-{field}.sha256"
            raw = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            lock.write_bytes(raw)
            digest.write_text(f"{hashlib.sha256(raw).hexdigest()}  {lock.name}\n", encoding="ascii")

            with self.assertRaisesRegex(ContractError, expected_message):
                MirrorContract.load(lock, digest)

    def test_published_profile_rejects_source_tuple_drift_before_staging(self):
        first = self.engine.sync(make_bundle(self.contract))
        self.assertTrue(first.published)
        before = self.repository.status("synthetic-profile")["latest_run"]["run_id"]
        drifted = replace(
            make_bundle(
                self.contract,
                extraction_id="synthetic-cross-source-drift",
            ),
            source_database_identity_sha256="b" * 64,
        )

        with self.assertRaisesRegex(ContractError, "different published source tuple"):
            self.engine.sync(drifted)

        after = self.repository.status("synthetic-profile")["latest_run"]["run_id"]
        self.assertEqual(after, before)

    def test_document_number_and_exact_isn_pair_must_both_resolve(self):
        result = self.engine.sync(make_bundle(self.contract))
        self.assertTrue(result.published)

        with self.assertRaisesRegex(ContractError, "do not identify the same document"):
            self.repository.trace_document(
                "synthetic-profile",
                "SYN-001",
                source_isn="00000000-0000-4000-8000-000000000999",
            )

    def test_exact_invoice_line_gate_rejects_row_swap_hidden_by_global_and_group_totals(self):
        rows = synthetic_rows("180.0000")
        first_line = rows["RECEIVEDTAXINVOICELIST"][0]
        first_line.update(
            {
                "fQTY": "2.0000",
                "fPRICE": "60.0000",
                "fSUMMA": "120.0000",
                "fTOTALSUM": "120.0000",
            }
        )
        second_line = copy.deepcopy(first_line)
        second_line.update(
            {
                "fROWNUM": 1,
                "fQTY": "1.0000",
                "fSUMMA": "60.0000",
                "fTOTALSUM": "60.0000",
            }
        )
        rows["RECEIVEDTAXINVOICELIST"].append(second_line)
        bundle = make_bundle(
            self.contract,
            extraction_id="synthetic-two-invoice-lines",
            rows=rows,
        )
        result = self.engine.sync(bundle)
        snapshot = self.repository.current_rows("synthetic-profile")
        entities, issues = TraceNormalizer(snapshot).build()
        tampered = []
        for entity in entities:
            if entity.entity_type != "invoice_line":
                tampered.append(entity)
                continue
            payload = dict(entity.payload)
            payload["source_row_number"] = 1 - int(payload["source_row_number"])
            tampered.append(Entity(entity.entity_type, entity.entity_key, payload, entity.lineage))

        gates = {
            item.gate: item
            for item in self.engine.reconciler.reconcile(
                bundle=bundle,
                snapshot=snapshot,
                entities=tuple(tampered),
            )
        }

        self.assertTrue(result.published)
        self.assertFalse([issue for issue in issues if issue.severity == "blocking"])
        self.assertTrue(gates["invoice_total"].passed)
        self.assertTrue(gates["product_line_total"].passed)
        self.assertTrue(gates["invoice_totals_by_document"].passed)
        self.assertTrue(gates["product_line_totals_by_document_item"].passed)
        self.assertFalse(gates["invoice_line_controls_by_identity"].passed)
        self.assertEqual(gates["invoice_line_controls_by_identity"].detail["mismatch_count"], 2)

    def test_duplicate_document_number_requires_exact_source_identity(self):
        rows = synthetic_rows()
        disconnected_isn = "00000000-0000-4000-8000-000000000999"
        disconnected = copy.deepcopy(rows["DOCUMENTS"][0])
        disconnected.update(
            {
                "fISN": disconnected_isn,
                "fBASEISN": None,
                "fSUMM": "0.0000",
                "fTS": _ts(99),
            }
        )
        rows["DOCUMENTS"].append(disconnected)

        result = self.engine.sync(
            make_bundle(
                self.contract,
                extraction_id="synthetic-ambiguous-document-number",
                rows=rows,
            )
        )

        self.assertTrue(result.published)
        with self.assertRaises(AmbiguousSourceIdentityError):
            self.repository.trace_document("synthetic-profile", "SYN-001")
        exact = self.repository.trace_document(
            "synthetic-profile",
            source_isn=disconnected_isn,
        )
        self.assertEqual(exact["lookup_basis"], "source_fISN")
        self.assertEqual(exact["source_isn"], disconnected_isn)
        documents = [item for item in exact["records"] if item["entity_type"] == "document"]
        self.assertEqual(len(documents), 1)
        self.assertEqual(documents[0]["payload"]["source_isn"], disconnected_isn)

    def test_profile_requests_are_serialized_and_stale_attempts_cannot_publish(self):
        first_id, _ = self.repository.enqueue_sync(
            "synthetic-profile", "synthetic-owner", "manual-serial-1"
        )
        second_id, _ = self.repository.enqueue_sync(
            "synthetic-profile", "synthetic-owner", "manual-serial-2"
        )
        first_claim = self.repository.claim_sync_request("synthetic-profile", lease_seconds=30)
        self.assertIsNotNone(first_claim)
        self.assertIsNone(
            self.repository.claim_sync_request("synthetic-profile", lease_seconds=30)
        )
        self.repository.finish_sync_request(
            first_claim["request_id"],
            request_attempt=first_claim["attempt_count"],
            run_id=None,
            state="failed",
        )
        second_claim = self.repository.claim_sync_request("synthetic-profile", lease_seconds=30)
        self.assertIsNotNone(second_claim)
        self.assertEqual(
            {first_claim["request_id"], second_claim["request_id"]},
            {first_id, second_id},
        )
        with self.repository._connect() as connection:
            connection.execute(
                "UPDATE sync_requests SET lease_expires_at='2000-01-01T00:00:00Z' WHERE request_id=?",
                (second_claim["request_id"],),
            )
        with self.assertRaisesRegex(SourceError, "not actively leased"):
            self.repository.finish_sync_request(
                second_claim["request_id"],
                request_attempt=second_claim["attempt_count"],
                run_id=None,
                state="failed",
            )
        replacement_claim = self.repository.claim_sync_request(
            "synthetic-profile", lease_seconds=30
        )
        self.assertIsNotNone(replacement_claim)
        self.assertEqual(replacement_claim["request_id"], second_claim["request_id"])
        self.assertEqual(
            replacement_claim["attempt_count"], second_claim["attempt_count"] + 1
        )

        stale = self.engine.sync(
            make_bundle(
                self.contract,
                extraction_id="synthetic-stale-attempt-publication",
            ),
            request_id=second_claim["request_id"],
            request_attempt=second_claim["attempt_count"],
        )

        self.assertFalse(stale.published)
        self.assertEqual(stale.state, "failed")
        self.assertIsNone(self.repository.status("synthetic-profile")["latest_publication"])
        with self.assertRaisesRegex(SourceError, "not actively leased"):
            self.repository.finish_sync_request(
                second_claim["request_id"],
                request_attempt=second_claim["attempt_count"],
                run_id=stale.run_id,
                state="failed",
            )

    def test_worker_completes_an_exact_idempotent_replay_without_republishing(self):
        profile = SqlSourceProfile(
            profile_id="synthetic-profile",
            source_company_code="SYNTHETIC-COMPANY",
            source_product="Armsoft Accountant synthetic fixture",
            source_version="SYNTHETIC-7.3.33",
            source_database_identity_sha256="a" * 64,
            source_schema_sha256="3" * 64,
        )
        worker = SyncWorker(
            repository=self.repository,
            profile=profile,
            connection_factory=lambda: None,
            actor="synthetic-owner",
            contract=self.contract,
        )
        replay_bundle = make_bundle(self.contract, extraction_id="synthetic-exact-replay")

        class ReplayExtractor:
            def extract(self, **_kwargs):
                return replay_bundle

        worker.extractor = ReplayExtractor()
        first_id, _ = self.repository.enqueue_sync(
            "synthetic-profile", "synthetic-owner", "manual-exact-replay-1"
        )
        first = worker.run_once()
        second_id, _ = self.repository.enqueue_sync(
            "synthetic-profile", "synthetic-owner", "manual-exact-replay-2"
        )
        second = worker.run_once()

        self.assertEqual(first["request_id"], first_id)
        self.assertTrue(first["published"])
        self.assertEqual(second["request_id"], second_id)
        self.assertTrue(second["published"])
        self.assertEqual(second["state"], "published")
        self.assertEqual(second["run_id"], first["run_id"])
        with self.repository._connect() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM sync_runs").fetchone()[0], 1)

    def test_selected_payable_dimension_excludes_sibling_document_transactions(self):
        rows = synthetic_rows()
        rows["ACCREST"][0]["fREM"] = "170.0000"
        rows["ACCREST"][0]["fCURREM"] = "170.0000"
        rows["ACCREST"].append(
            {
                "fACC": "5212",
                "fPARTID": 200,
                "fANALYTIC1": "",
                "fANALYTIC2": "",
                "fCUR": "AMD",
                "fINITREM": "0.0000",
                "fINITCURREM": "0.0000",
                "fREM": "-50.0000",
                "fCURREM": "-50.0000",
            }
        )
        second_account = copy.deepcopy(rows["CHARTOFACC"][1])
        second_account.update(
            {
                "fACC": "5212",
                "fCAPTION": "Second synthetic payable",
                "fPATH": "5212",
                "fTS": _ts(11),
                "fACCISN": "00000000-0000-4000-8000-000000000011",
            }
        )
        rows["CHARTOFACC"].append(second_account)
        debit_side = copy.deepcopy(rows["ENTRIES"][0])
        debit_side.update({"fACC": "5212", "fSUMM": "50.0000", "fCURSUMM": "50.0000", "fTRANS": 2})
        credit_side = copy.deepcopy(rows["ENTRIES"][1])
        credit_side.update({"fACCCOR": "5212", "fSUMM": "50.0000", "fCURSUMM": "50.0000", "fTRANS": 2})
        rows["ENTRIES"].extend((debit_side, credit_side))

        result = self.engine.sync(
            make_bundle(
                self.contract,
                extraction_id="synthetic-sibling-dimension",
                rows=rows,
                controls_override={
                    "journal_debit_total": Decimal("170.0000"),
                    "journal_credit_total": Decimal("170.0000"),
                },
            )
        )

        self.assertTrue(result.published)
        trace = self.repository.trace_supplier(
            "synthetic-profile",
            "partner:200",
            balance_key="balance:5211:200:-:-:AMD",
        )
        self.assertEqual(
            [record["payload"]["source_trans"] for record in trace["records"] if record["entity_type"] == "journal"],
            [1],
        )
        self.assertEqual(
            [record["entity_key"] for record in trace["records"] if record["entity_type"] == "supplier_balance"],
            ["balance:5211:200:-:-:AMD"],
        )
        self.assertEqual(trace["trace_basis"], "account_partner_analytic_currency_dimension")
        self.assertFalse(trace["open_item_allocation_claimed"])
        self.assertEqual(trace["dimension_journal_net"], "120.0000")
        self.assertTrue(trace["dimension_reconciled"])

    def test_supplier_trace_reconciles_nonzero_opening_payable_balance(self):
        rows = synthetic_rows()
        payable = rows["ACCREST"][1]
        payable.update(
            {
                "fINITREM": "-30.0000",
                "fINITCURREM": "-30.0000",
                "fREM": "-150.0000",
                "fCURREM": "-150.0000",
            }
        )

        result = self.engine.sync(
            make_bundle(
                self.contract,
                extraction_id="synthetic-opening-payable",
                rows=rows,
                controls_override={"supplier_balance_total": Decimal("-150.0000")},
            )
        )

        self.assertTrue(result.published)
        trace = self.repository.trace_supplier(
            "synthetic-profile",
            "partner:200",
            balance_key="balance:5211:200:-:-:AMD",
        )
        self.assertEqual(trace["dimension_journal_net"], "120.0000")
        self.assertEqual(trace["dimension_opening_balance"], "-30.0000")
        self.assertEqual(trace["dimension_calculated_amount_owed"], "150.0000")
        self.assertTrue(trace["dimension_reconciled"])

    def test_schema_drift_and_partial_failure_do_not_advance_cursors(self):
        valid = self.engine.sync(make_bundle(self.contract))
        cursor_before = self.repository.cursor("synthetic-profile", "DOCUMENTS")
        rows = synthetic_rows()
        changed = copy.deepcopy(rows["DOCUMENTS"][0])
        changed["fTS"] = _ts(50)
        rows["DOCUMENTS"] = [changed]
        bundle = make_bundle(
            self.contract,
            extraction_id="synthetic-schema-drift",
            rows=rows,
            mode="delta",
        )
        extract = next(item for item in bundle.tables if item.table == "DOCUMENTS")
        drifted = TableExtract(
            table=extract.table,
            mode=extract.mode,
            rows=extract.rows,
            schema_columns=extract.schema_columns[:-1],
            cursor_after=extract.cursor_after,
            cursor_changed_at=extract.cursor_changed_at,
            window_start=extract.window_start,
            window_end=extract.window_end,
        )
        bundle = ExtractionBundle(
            **{
                **bundle.__dict__,
                "tables": tuple(drifted if item.table == "DOCUMENTS" else item for item in bundle.tables),
            }
        )

        result = self.engine.sync(bundle)

        self.assertTrue(valid.published)
        self.assertEqual(result.state, "quarantined")
        self.assertFalse(result.published)
        self.assertEqual(self.repository.cursor("synthetic-profile", "DOCUMENTS"), cursor_before)
        unmapped = self.repository.unmapped_records("synthetic-profile")
        self.assertIn("SOURCE_SCHEMA_DRIFT", {item["rule_code"] for item in unmapped["issues"]})

    def test_regressed_source_cursor_is_quarantined_without_advancing_state(self):
        first = self.engine.sync(make_bundle(self.contract))
        cursor_before = self.repository.cursor("synthetic-profile", "DOCUMENTS")
        delta = make_bundle(
            self.contract,
            extraction_id="synthetic-regressed-cursor",
            mode="delta",
        )
        regressed = tuple(
            replace(item, cursor_after=_ts(1)) if item.table == "DOCUMENTS" else item
            for item in delta.tables
        )

        result = self.engine.sync(replace(delta, tables=regressed))

        self.assertTrue(first.published)
        self.assertEqual(result.state, "quarantined")
        self.assertEqual(self.repository.cursor("synthetic-profile", "DOCUMENTS"), cursor_before)
        rules = {
            item["rule_code"]
            for item in self.repository.unmapped_records("synthetic-profile")["issues"]
        }
        self.assertIn("SOURCE_CURSOR_REGRESSION", rules)

    def test_every_incremental_bundle_must_include_every_imported_table(self):
        first = self.engine.sync(make_bundle(self.contract))
        imported = {name for name, table in self.contract.tables.items() if table.imports_rows}
        incomplete = make_bundle(
            self.contract,
            extraction_id="synthetic-missing-incremental-table",
            tables=imported - {"SERVICES"},
            mode="delta",
        )

        result = self.engine.sync(incomplete)
        rules = {item["rule_code"] for item in self.repository.unmapped_records("synthetic-profile")["issues"]}

        self.assertTrue(first.published)
        self.assertEqual(result.state, "quarantined")
        self.assertIn("REQUIRED_TABLE_EXTRACT_MISSING", rules)

    def test_missing_document_and_product_emit_multiple_stable_issues(self):
        rows = synthetic_rows()
        rows["DOCUMENTS"] = [rows["DOCUMENTS"][0]]
        rows["RECEIVEDTAXINVOICELIST"][0]["fITEMID"] = 999
        first_bundle = make_bundle(self.contract, extraction_id="synthetic-missing-links", rows=rows)
        first = self.engine.sync(first_bundle)
        first_unmapped = self.repository.unmapped_records("synthetic-profile")
        fingerprints = {item["fingerprint"] for item in first_unmapped["issues"]}

        retry_bundle = make_bundle(
            self.contract,
            extraction_id="synthetic-missing-links-retry",
            rows=rows,
            retry_of=first.run_id,
        )
        retry = self.engine.sync(retry_bundle)
        retry_unmapped = self.repository.unmapped_records("synthetic-profile")

        self.assertEqual(first.state, "quarantined")
        self.assertEqual(retry.state, "quarantined")
        rules = {item["rule_code"] for item in retry_unmapped["issues"]}
        self.assertIn("INVOICE_DOCUMENT_MISSING", rules)
        self.assertIn("INVOICE_ITEM_MISSING", rules)
        self.assertTrue(fingerprints <= {item["fingerprint"] for item in retry_unmapped["issues"]})

    def test_backdated_correction_versions_raw_rows_without_rewriting_history(self):
        first = self.engine.sync(make_bundle(self.contract))
        rows = synthetic_rows(amount="130.0000")
        rows["DOCUMENTS"] = [copy.deepcopy(rows["DOCUMENTS"][0])]
        rows["DOCUMENTS"][0]["fTS"] = _ts(60)
        rows["ENTRIES"] = copy.deepcopy(rows["ENTRIES"])
        rows["RECEIVEDTAXINVOICELIST"] = copy.deepcopy(synthetic_rows()["RECEIVEDTAXINVOICELIST"])
        delta = make_bundle(
            self.contract,
            extraction_id="synthetic-backdated-correction",
            rows=rows,
            mode="delta",
            controls_override={"invoice_total": Decimal("120.0000"), "product_line_total": Decimal("120.0000")},
            changed_parents=(PURCHASE_ISN,),
        )
        # Complete daily child snapshots retain the unchanged received-invoice line.
        counts = dict(delta.controls.table_row_counts)
        counts["DOCUMENTS"] = 2
        counts["RECEIVEDTAXINVOICELIST"] = 1
        delta = ExtractionBundle(
            **{
                **delta.__dict__,
                "controls": SourceControls(
                    table_row_counts=counts,
                    journal_debit_total=Decimal("130.0000"),
                    journal_credit_total=Decimal("130.0000"),
                    supplier_balance_total=Decimal("-130.0000"),
                    invoice_total=Decimal("120.0000"),
                    product_line_total=Decimal("120.0000"),
                ),
                "inventory": tuple(InventoryRecord(name, value) for name, value in sorted(counts.items())),
            }
        )

        second = self.engine.sync(delta)

        self.assertTrue(first.published)
        self.assertTrue(second.published)
        trace = self.repository.trace_document(
            "synthetic-profile",
            source_isn=PURCHASE_ISN,
        )
        journal = next(record for record in trace["records"] if record["entity_type"] == "journal")
        self.assertEqual(journal["payload"]["date"], "2026-01-02")
        self.assertEqual(journal["payload"]["amount"], "130.0000")
        with self.repository._connect() as connection:
            document_versions = connection.execute(
                "SELECT COUNT(*) FROM raw_versions WHERE source_table='DOCUMENTS' AND identity_json LIKE ?",
                (f"%{PURCHASE_ISN}%",),
            ).fetchone()[0]
            current_raw = connection.execute(
                """
                SELECT rv.source_table, rv.identity_sha256, rv.content_sha256
                FROM current_rows cr JOIN raw_versions rv ON rv.id=cr.raw_version_id
                WHERE cr.profile_id='synthetic-profile'
                """
            ).fetchall()
            current_entities = connection.execute(
                """
                SELECT ev.entity_type, ev.entity_key, ev.content_sha256
                FROM current_entities ce JOIN entity_versions ev ON ev.id=ce.entity_version_id
                WHERE ce.profile_id='synthetic-profile'
                """
            ).fetchall()
        snapshot_basis = [
            f"raw:{row['source_table']}:{row['identity_sha256']}:{row['content_sha256']}" for row in current_raw
        ] + [f"entity:{row['entity_type']}:{row['entity_key']}:{row['content_sha256']}" for row in current_entities]
        expected_snapshot = sha256_text("\n".join(sorted(snapshot_basis)))
        self.assertEqual(document_versions, 2)
        self.assertEqual(
            self.repository.status("synthetic-profile")["latest_publication"]["snapshot_sha256"],
            expected_snapshot,
        )

    def test_reconciliation_failure_quarantines_and_preserves_published_snapshot(self):
        first = self.engine.sync(make_bundle(self.contract))
        bad = make_bundle(
            self.contract,
            extraction_id="synthetic-bad-control",
            controls_override={"invoice_total": Decimal("999.0000")},
        )

        result = self.engine.sync(bad)

        self.assertTrue(first.published)
        self.assertEqual(result.state, "quarantined")
        failed = {item["gate"] for item in self.repository.reconciliations(result.run_id) if not item["passed"]}
        self.assertEqual(failed, {"invoice_total"})
        status = self.repository.status("synthetic-profile")
        self.assertEqual(status["latest_publication"]["run_id"], first.run_id)

    def test_unknown_populated_table_is_visible_and_blocks_publication(self):
        bundle = make_bundle(
            self.contract,
            extraction_id="synthetic-unknown-table",
            extra_inventory={"NEWVENDORFEATURE": 3},
        )

        result = self.engine.sync(bundle)
        unmapped = self.repository.unmapped_records("synthetic-profile")

        self.assertEqual(result.state, "quarantined")
        self.assertIn("POPULATED_TABLE_REQUIRES_REVIEW", {item["rule_code"] for item in unmapped["issues"]})
        inventory = {item["source_table"]: item for item in unmapped["inventory"]}
        self.assertEqual(inventory["NEWVENDORFEATURE"]["disposition"], "requires-review")

    def test_every_populated_non_imported_table_is_visible_with_its_reason(self):
        result = self.engine.sync(
            make_bundle(
                self.contract,
                extraction_id="synthetic-known-non-imported",
                extra_inventory={"ACCCORRS": 1, "PARAMS": 2, "FORMULAS": 3},
            )
        )
        inventory = {
            item["source_table"]: item for item in self.repository.unmapped_records("synthetic-profile")["inventory"]
        }

        self.assertTrue(result.published)
        self.assertEqual(inventory["ACCCORRS"]["disposition"], "analytics-only")
        self.assertEqual(inventory["PARAMS"]["disposition"], "excluded")
        self.assertEqual(inventory["FORMULAS"]["disposition"], "rejected")
        self.assertTrue(all(item["reason"] for item in inventory.values()))

    def test_missing_partner_links_are_quarantined_without_inference(self):
        rows = synthetic_rows()
        rows["PARTNERS"] = []

        result = self.engine.sync(
            make_bundle(
                self.contract,
                extraction_id="synthetic-missing-partner",
                rows=rows,
            )
        )
        rules = {item["rule_code"] for item in self.repository.unmapped_records("synthetic-profile")["issues"]}

        self.assertEqual(result.state, "quarantined")
        self.assertIn("DOCUMENT_PARTNER_MISSING", rules)
        self.assertIn("JOURNAL_PARTNER_MISSING", rules)
        self.assertIn("BALANCE_PARTNER_MISSING", rules)

    def test_deleted_document_missing_master_is_historical_and_not_financial(self):
        rows = synthetic_rows()
        rows["DOCUMENTS"][0]["fDOCSTATE"] = 99
        rows["DOCUMENTS"][0]["fPARTID"] = 999
        rows["ENTRIES"] = []
        rows["ACCREST"] = []

        result = self.engine.sync(
            make_bundle(
                self.contract,
                extraction_id="synthetic-deleted-document-missing-master",
                rows=rows,
            )
        )
        unmapped = self.repository.unmapped_records("synthetic-profile")
        rules = {item["rule_code"] for item in unmapped["issues"]}
        trace = self.repository.trace_document(
            "synthetic-profile",
            source_isn=PURCHASE_ISN,
        )
        document = next(
            item for item in trace["records"] if item["entity_type"] == "document"
            and item["payload"]["source_isn"] == PURCHASE_ISN
        )
        linked = [
            item
            for item in trace["records"]
            if item["payload"].get("document_key") == document["entity_key"]
        ]
        gates = {
            item["gate"]: item
            for item in self.repository.reconciliations(result.run_id)
        }

        self.assertTrue(result.published)
        self.assertIn("DELETED_DOCUMENT_PARTNER_MASTER_MISSING", rules)
        self.assertNotIn("DOCUMENT_PARTNER_MISSING", rules)
        self.assertTrue(document["payload"]["is_deleted"])
        self.assertFalse(document["payload"]["financial_reporting_eligible"])
        self.assertIsNone(document["payload"]["partner_key"])
        self.assertEqual(document["payload"]["source_partner_id"], 999)
        self.assertEqual(document["payload"]["partner_resolution"], "deleted_master_missing")
        self.assertTrue(linked)
        self.assertTrue(
            all(item["payload"]["financial_reporting_eligible"] is False for item in linked)
        )
        self.assertTrue(gates["financial_reporting_eligibility"]["passed"])

    def test_non_registered_document_with_journal_remains_blocking(self):
        rows = synthetic_rows()
        rows["DOCUMENTS"][0]["fDOCSTATE"] = 99

        result = self.engine.sync(
            make_bundle(
                self.contract,
                extraction_id="synthetic-deleted-document-with-journal",
                rows=rows,
            )
        )
        rules = {
            item["rule_code"]
            for item in self.repository.unmapped_records("synthetic-profile")["issues"]
        }

        self.assertEqual(result.state, "quarantined")
        self.assertIn("JOURNAL_DOCUMENT_NOT_REGISTERED", rules)
        self.assertEqual(self.repository.status("synthetic-profile")["cursor_count"], 0)

    def test_repository_rejects_non_private_paths(self):
        root = Path(self.temp.name) / "open"
        root.mkdir(mode=0o755)
        os.chmod(root, 0o755)
        with self.assertRaisesRegex(Exception, "owner-only"):
            MirrorRepository(root / "mirror.sqlite3")

    def test_issue_fingerprints_are_stable_but_isolated_by_customer_profile(self):
        rows = synthetic_rows()
        rows["DOCUMENTS"] = [rows["DOCUMENTS"][0]]
        first = self.engine.sync(make_bundle(self.contract, extraction_id="profile-one-issues", rows=rows))
        second_bundle = replace(
            make_bundle(self.contract, extraction_id="profile-two-issues", rows=rows),
            profile_id="synthetic-profile-2",
            source_company_code="SYNTHETIC-COMPANY-2",
        )
        second = self.engine.sync(second_bundle)

        self.assertEqual(first.state, "quarantined")
        self.assertEqual(second.state, "quarantined")
        first_fingerprints = {
            item["fingerprint"] for item in self.repository.unmapped_records("synthetic-profile")["issues"]
        }
        second_fingerprints = {
            item["fingerprint"] for item in self.repository.unmapped_records("synthetic-profile-2")["issues"]
        }
        self.assertTrue(first_fingerprints)
        self.assertTrue(second_fingerprints)
        self.assertTrue(first_fingerprints.isdisjoint(second_fingerprints))

    def test_issue_fingerprint_cannot_change_immutable_audit_metadata(self):
        first_run = self.repository.create_run(
            make_bundle(self.contract, extraction_id="issue-definition-first")
        )
        second_run = self.repository.create_run(
            make_bundle(self.contract, extraction_id="issue-definition-second")
        )
        issue = Issue(
            table="DOCUMENTS",
            source_identity='{"fISN":"00000000-0000-4000-8000-000000000501"}',
            rule_code="SOURCE_LINK_KEY_AMBIGUOUS",
            severity="blocking",
            field="fISN",
            message="Exact source identity is ambiguous.",
            expected="One row per exact identity.",
            evidence={"identity_sha256": "a" * 64},
        )
        self.repository.record_issues(first_run, "synthetic-profile", (issue,))
        self.repository.record_issues(second_run, "synthetic-profile", (issue,))

        with self.assertRaisesRegex(SourceError, "immutable audit metadata"):
            self.repository.record_issues(
                second_run,
                "synthetic-profile",
                (replace(issue, message="Changed message under the same fingerprint."),),
            )

    def test_long_worker_run_renews_lease_and_terminal_attempt_cannot_renew(self):
        profile = SqlSourceProfile(
            profile_id="synthetic-profile",
            source_company_code="SYNTHETIC-COMPANY",
            source_product="Armsoft Accountant synthetic fixture",
            source_version="SYNTHETIC-7.3.33",
            source_database_identity_sha256="a" * 64,
            source_schema_sha256="3" * 64,
        )
        worker = SyncWorker(
            repository=self.repository,
            profile=profile,
            connection_factory=lambda: None,
            actor="synthetic-owner",
            contract=self.contract,
            lease_seconds=30,
            heartbeat_seconds=0.01,
        )

        class SlowBundleExtractor:
            def extract(inner_self, *, extraction_id, retry_of, **_kwargs):
                time.sleep(0.05)
                return make_bundle(
                    self.contract,
                    extraction_id=extraction_id,
                    retry_of=retry_of,
                )

        worker.extractor = SlowBundleExtractor()
        original_renew = self.repository.renew_sync_request_lease
        renewal_count = 0

        def count_renewal(*args, **kwargs):
            nonlocal renewal_count
            result = original_renew(*args, **kwargs)
            renewal_count += 1
            return result

        self.repository.renew_sync_request_lease = count_renewal
        request_id, created = self.repository.enqueue_sync(
            "synthetic-profile",
            "synthetic-owner",
            "long-running-sync",
        )
        self.assertTrue(created)

        result = worker.run_once()

        self.assertTrue(result["published"])
        self.assertGreaterEqual(renewal_count, 1)
        request = self.repository.sync_request(
            request_id,
            profile_id="synthetic-profile",
        )
        self.assertEqual(request["state"], "published")
        with self.assertRaisesRegex(SourceError, "no longer renewable"):
            original_renew(
                request_id,
                profile_id="synthetic-profile",
                request_attempt=int(request["attempt_count"]),
                lease_seconds=30,
            )

    def test_partial_stage_failure_is_leased_retried_and_published_without_cursor_advance(self):
        profile = SqlSourceProfile(
            profile_id="synthetic-profile",
            source_company_code="SYNTHETIC-COMPANY",
            source_product="Armsoft Accountant synthetic fixture",
            source_version="SYNTHETIC-7.3.33",
            source_database_identity_sha256="a" * 64,
            source_schema_sha256="3" * 64,
        )
        worker = SyncWorker(
            repository=self.repository,
            profile=profile,
            connection_factory=lambda: None,
            actor="synthetic-owner",
            contract=self.contract,
        )

        class BundleExtractor:
            def extract(inner_self, *, extraction_id, retry_of, **_kwargs):
                return make_bundle(
                    self.contract,
                    extraction_id=extraction_id,
                    retry_of=retry_of,
                )

        worker.extractor = BundleExtractor()
        request_id, created = self.repository.enqueue_sync("synthetic-profile", "synthetic-owner", "daily-2026-07-15")
        self.assertTrue(created)
        original_stage = self.repository.stage_raw_version
        failed_once = False

        def fail_after_one_raw(**kwargs):
            nonlocal failed_once
            result = original_stage(**kwargs)
            if not failed_once:
                failed_once = True
                raise SourceError("synthetic partial-stage interruption")
            return result

        self.repository.stage_raw_version = fail_after_one_raw
        first = worker.run_once()
        self.repository.stage_raw_version = original_stage

        self.assertEqual(first["request_id"], request_id)
        self.assertEqual(first["state"], "queued")
        self.assertFalse(first["published"])
        self.assertEqual(first["failure_code"], "SOURCE_EXTRACTION_INTERRUPTED")
        self.assertIsNone(self.repository.cursor("synthetic-profile", "DOCUMENTS"))
        prior = self.repository.run(first["run_id"], profile_id="synthetic-profile")
        self.assertEqual(prior["state"], "failed")
        self.assertEqual(
            self.repository.unmapped_records("synthetic-profile")["latest_sync_request"]["failure_code"],
            "SOURCE_EXTRACTION_INTERRUPTED",
        )

        second = worker.run_once()

        self.assertEqual(second["state"], "published")
        self.assertTrue(second["published"])
        current = self.repository.run(second["run_id"], profile_id="synthetic-profile")
        self.assertEqual(current["retry_of"], first["run_id"])
        self.assertIsNotNone(self.repository.cursor("synthetic-profile", "DOCUMENTS"))


if __name__ == "__main__":
    unittest.main()
