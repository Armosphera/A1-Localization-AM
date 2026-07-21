"""Exact installed-graph Armenian H2 packet regressions."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from scripts import apply_translation_h2_receipt
from scripts import build_translation_h2_packet as packet

openpyxl = pytest.importorskip("openpyxl", reason="H2 workbook tests require the pinned openpyxl runtime")


def _decision(decision_id: str, source: str, candidate: str) -> dict:
    static = {
        "decision_id": decision_id,
        "priority": "P1",
        "risk_flags": "visible_ui",
        "review_states": "machine_draft",
        "source": source,
        "candidate_armenian": candidate,
        "context": "",
        "source_plural": "",
        "candidate_plural_0": "",
        "candidate_plural_1": "",
        "occurrence_count": 1,
        "module_count": 1,
        "modules": "synthetic_module",
        "origins": "a1",
        "source_sha256": packet.sha256_json({"context": "", "source": source, "source_plural": ""}),
        "candidate_sha256": packet.sha256_json({"singular": candidate, "plural": []}),
    }
    static["static_row_sha256"] = packet.sha256_json(static)
    return {**static, **{field: "" for field in packet.EDITABLE_FIELDS}}


@pytest.fixture(scope="module")
def current_packet() -> dict:
    decisions = [
        _decision("H2-" + "A" * 64, "A1 Stock Lockdown Installation Receipt", "A1 տեղադրման անդորրագիր"),
        _decision("H2-" + "B" * 64, "Company", "Ընկերություն"),
    ]
    occurrences = []
    for index, decision in enumerate(decisions, start=1):
        occurrence = {
            "occurrence_id": f"synthetic-{index}",
            "decision_id": decision["decision_id"],
            "module": "synthetic_module",
            "origin": "a1",
            "source_line": index,
            "review_state": "machine_draft",
            "references": f"model:synthetic,{index}",
            "provenance": "synthetic-fixture",
        }
        occurrence["occurrence_sha256"] = packet.sha256_json(occurrence)
        occurrences.append(occurrence)
    inventory = {
        "coverage": {
            "graph_sha256": "1" * 64,
            "installed_modules_sha256": "2" * 64,
            "source_inventory_sha256": "3" * 64,
        },
        "decisions": decisions,
        "occurrences": occurrences,
        "priority_counts": {"P1": 2},
        "risk_counts": {"visible_ui": 2},
        "review_state_counts": {"machine_draft": 2},
    }
    workbook_bytes = packet.build_workbook(inventory)
    manifest = {
        "graph_sha256": inventory["coverage"]["graph_sha256"],
        "packet_set_sha256": packet._packet_set_sha256(inventory),
        "carryforward_manifest_sha256": "4" * 64,
        "carryforward_covered_decisions": 1,
        "carryforward_covered_occurrences": 1,
        "base_workbook_sha256": packet.sha256_bytes(workbook_bytes),
        "scope": "Synthetic exact H2 packet",
        "decision_count": len(decisions),
        "occurrence_count": len(occurrences),
        "exact_graph_review_pending_occurrences": len(occurrences) + 1,
    }
    signoff_template = {
        "schema_version": 1,
        "gate": "TRANSLATION_H2",
        "scope": manifest["scope"],
        "graph_sha256": manifest["graph_sha256"],
        "packet_set_sha256": manifest["packet_set_sha256"],
        "carryforward_manifest_sha256": manifest["carryforward_manifest_sha256"],
        "carryforward_covered_decisions": manifest["carryforward_covered_decisions"],
        "carryforward_covered_occurrences": manifest["carryforward_covered_occurrences"],
        "base_workbook_sha256": manifest["base_workbook_sha256"],
        "reviewed_workbook_sha256": "",
        "reviewer_identity": "",
        "reviewer_authority": "",
        "reviewer_qualification": "",
        "review_date": "",
        "decision": "",
        "evidence": "",
        "declaration": (
            "I reviewed every decision in the exact workbook, preserved immutable source fields, "
            "and understand that automated QA does not replace Armenian linguistic H2 approval."
        ),
    }
    return {
        "inventory": inventory,
        "manifest": manifest,
        "signoff_template": signoff_template,
        "workbook_bytes": workbook_bytes,
    }


@pytest.fixture(scope="module")
def approved_workbook(tmp_path_factory: pytest.TempPathFactory, current_packet: dict) -> Path:
    path = tmp_path_factory.mktemp("translation-h2") / "reviewed.xlsx"
    workbook = openpyxl.load_workbook(io.BytesIO(current_packet["workbook_bytes"]))
    sheet = workbook["Review"]
    decision_column = packet.REVIEW_FIELDS.index("decision") + 1
    for row in range(2, sheet.max_row + 1):
        sheet.cell(row, decision_column).value = "APPROVE"
    workbook.save(path)
    return path


def test_current_exact_graph_is_completed_and_bound():
    completion = apply_translation_h2_receipt.check(root=packet.ROOT)

    assert completion["status"] == "PASS_H2_COMPLETE"
    assert completion["schema_version"] == 3
    assert completion["review_cycle"] == 3
    assert completion["cycle_total_approved_decisions"] == 1_281
    assert completion["cycle_total_approved_occurrences"] == 1_700
    assert completion["total_approved_decisions"] == 11_606
    assert completion["total_approved_occurrences"] == 15_436
    assert completion["newly_approved_decisions"] == 1_051
    assert completion["newly_approved_occurrences"] == 1_177


def test_workbook_build_is_byte_reproducible(current_packet: dict):
    assert packet.build_workbook(current_packet["inventory"]) == current_packet["workbook_bytes"]


def test_incomplete_review_is_rejected(tmp_path: Path, current_packet: dict):
    path = tmp_path / "incomplete.xlsx"
    path.write_bytes(current_packet["workbook_bytes"])
    with pytest.raises(packet.TranslationH2PacketError, match="field decision is required"):
        packet.inspect_reviewed_workbook(path, current_packet)


def test_immutable_source_cell_mutation_is_rejected(tmp_path: Path, current_packet: dict):
    path = tmp_path / "tampered.xlsx"
    workbook = openpyxl.load_workbook(io.BytesIO(current_packet["workbook_bytes"]))
    workbook["Review"].cell(2, packet.REVIEW_FIELDS.index("source") + 1).value = "tampered source"
    workbook.save(path)
    with pytest.raises(packet.TranslationH2PacketError, match="immutable cell drifted"):
        packet.inspect_reviewed_workbook(path, current_packet)


def test_formula_input_is_rejected(tmp_path: Path, approved_workbook: Path, current_packet: dict):
    path = tmp_path / "formula.xlsx"
    workbook = openpyxl.load_workbook(approved_workbook)
    workbook["Review"].cell(2, packet.REVIEW_FIELDS.index("reviewer_note") + 1).value = '=HYPERLINK("https://invalid.example")'
    workbook.save(path)
    with pytest.raises(packet.TranslationH2PacketError, match="contains a formula"):
        packet.inspect_reviewed_workbook(path, current_packet)


def test_structurally_valid_correction_remains_on_hold(tmp_path: Path, approved_workbook: Path, current_packet: dict):
    path = tmp_path / "corrected.xlsx"
    workbook = openpyxl.load_workbook(approved_workbook)
    sheet = workbook["Review"]
    sheet.cell(2, packet.REVIEW_FIELDS.index("decision") + 1).value = "CORRECT"
    sheet.cell(2, packet.REVIEW_FIELDS.index("corrected_armenian") + 1).value = "Ճշտված անվանում"
    workbook.save(path)
    result = packet.inspect_reviewed_workbook(path, current_packet)
    assert result["outcomes"]["CORRECT"] == 1
    assert result["expected_signoff_decision"] == "RETURN_FOR_CORRECTION"


def test_completed_approval_requires_bound_signoff_and_still_needs_application(
    tmp_path: Path,
    approved_workbook: Path,
    current_packet: dict,
    monkeypatch: pytest.MonkeyPatch,
):
    review = packet.inspect_reviewed_workbook(approved_workbook, current_packet)
    signoff = dict(current_packet["signoff_template"])
    signoff.update(
        {
            "reviewed_workbook_sha256": review["reviewed_workbook_sha256"],
            "reviewer_identity": "Synthetic reviewer",
            "reviewer_authority": "Synthetic authority",
            "reviewer_qualification": "Synthetic fixture",
            "review_date": "2026-07-18",
            "decision": "APPROVE_H2",
            "evidence": "synthetic-translation-h2-review",
        }
    )
    signoff_path = tmp_path / "signoff.json"
    signoff_path.write_text(json.dumps(signoff, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(packet, "build_packet", lambda _root=packet.ROOT: current_packet)
    monkeypatch.setattr(packet, "check_public_files", lambda _root=packet.ROOT, packet=None: current_packet["manifest"])

    receipt = packet.validate_reviewed(approved_workbook, signoff_path)

    assert receipt["status"] == "PASS_H2_REVIEW"
    assert receipt["decision_count"] == 2
    assert receipt["catalog_review_state_applied"] is False
    assert receipt["production_translation_approved"] is False
