"""Completed exact-content H2 carry-forward regressions."""

from __future__ import annotations

import hashlib
from pathlib import Path

from scripts import apply_translation_h2_receipt
from scripts import build_translation_h2_packet as packet
from scripts import translation_h2_carryforward as carryforward

ROOT = Path(__file__).resolve().parents[1]


def test_completed_h2_binds_the_historical_carryforward():
    completion = apply_translation_h2_receipt.check(root=ROOT)
    path = ROOT / carryforward.MANIFEST_PATH

    assert hashlib.sha256(path.read_bytes()).hexdigest() == completion["carryforward_manifest_sha256"]
    assert completion["carryforward_covered_decisions"] == 4_544
    assert completion["carryforward_covered_occurrences"] == 6_662


def test_completed_graph_has_no_pending_inventory():
    inventory = packet.load_full_pending_inventory()

    assert inventory["decisions"] == []
    assert inventory["occurrences"] == []
    assert inventory["coverage"]["review_pending"] == 0
    assert inventory["coverage"]["production_ready"] is True


def test_completion_counts_cover_the_entire_preapproval_graph():
    completion = apply_translation_h2_receipt.check(root=ROOT)

    assert completion["carryforward_covered_decisions"] + completion["newly_approved_decisions"] == 9_504
    assert completion["carryforward_covered_occurrences"] + completion["newly_approved_occurrences"] == 12_036
