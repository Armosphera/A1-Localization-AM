"""Deterministic bilingual H2 packet and reviewed-evidence regressions."""

from __future__ import annotations

import csv
import io
import json
import os
from pathlib import Path

import pytest

from scripts import build_armsoft_trace_h2_packet as packet


def test_committed_h2_packet_is_exact_and_held_for_human_review():
    manifest = packet.check_packet()

    assert manifest["status"] == "PENDING_H2"
    assert manifest["release_effect"] == "HOLD"
    assert manifest["human_review_required"] is True
    assert manifest["item_count"] == 252
    assert manifest["language_counts"] == {"hy": 126, "ru": 126}
    assert manifest["automated_qa"] == {
        "status": "PASS_AUTOMATED_NOT_HUMAN",
        "pot_po_identity": True,
        "no_duplicate_identities": True,
        "no_empty_or_fuzzy": True,
        "placeholder_and_markup_integrity": True,
        "language_script_present": True,
        "no_source_identical_ui": True,
        "prohibited_product_wording_absent": True,
    }


def _approved_review(tmp_path: Path) -> tuple[Path, Path]:
    items, manifest, review_bytes, _signoff_bytes = packet.build_packet()
    reader = csv.DictReader(io.StringIO(review_bytes.decode("utf-8"), newline=""))
    rows = [{key: value or "" for key, value in row.items()} for row in reader]
    for row in rows:
        row["review_status"] = "Approved"
    reviewed = tmp_path / "reviewed.csv"
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=packet.CSV_FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    reviewed.write_text(stream.getvalue(), encoding="utf-8")
    signoff = {
        "schema_version": 1,
        "gate": "H2",
        "scope": "a1_suite_armsoft_trace Armenian and Russian catalogs",
        "catalog_set_sha256": manifest["catalog_set_sha256"],
        "item_set_sha256": manifest["item_set_sha256"],
        "base_review_csv_sha256": manifest["review_csv_sha256"],
        "reviewed_csv_sha256": packet.sha256_file(reviewed),
        "armenian": {
            "reviewer": "Synthetic Armenian Reviewer",
            "qualification": "Synthetic native-language fixture",
            "review_date": "2026-07-16",
            "decision": "APPROVE_H2",
            "evidence": "synthetic-hy-review",
        },
        "russian": {
            "reviewer": "Synthetic Russian Reviewer",
            "qualification": "Synthetic native-language fixture",
            "review_date": "2026-07-16",
            "decision": "APPROVE_H2",
            "evidence": "synthetic-ru-review",
        },
    }
    signoff_path = tmp_path / "signoff.json"
    signoff_path.write_text(json.dumps(signoff, ensure_ascii=False), encoding="utf-8")
    assert len(items) == len(rows)
    return reviewed, signoff_path


def test_completed_review_produces_current_h2_receipt(tmp_path: Path):
    reviewed, signoff = _approved_review(tmp_path)

    receipt = packet.validate_reviewed(reviewed, signoff)

    assert receipt["status"] == "PASS_H2_REVIEW"
    assert receipt["approved_items"] == 252
    assert receipt["production_translation_approved"] is True
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    output = packet._write_owner_receipt(private / "h2.json", receipt)
    assert output.stat().st_mode & 0o777 == 0o600
    assert json.loads(output.read_text(encoding="utf-8"))["item_set_sha256"] == receipt["item_set_sha256"]


def test_review_rejects_static_source_mutation(tmp_path: Path):
    reviewed, signoff = _approved_review(tmp_path)
    rows = list(csv.DictReader(io.StringIO(reviewed.read_text(encoding="utf-8"))))
    rows[0]["candidate_translation"] += " փոփոխված"
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=packet.CSV_FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    reviewed.write_text(stream.getvalue(), encoding="utf-8")

    with pytest.raises(packet.H2PacketError, match="source data drifted"):
        packet.validate_reviewed(reviewed, signoff)


def test_review_rejects_unapplied_correction(tmp_path: Path):
    reviewed, signoff = _approved_review(tmp_path)
    rows = list(csv.DictReader(io.StringIO(reviewed.read_text(encoding="utf-8"))))
    rows[0]["corrected_translation"] = "Պետք է կիրառվի կատալոգում"
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=packet.CSV_FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    reviewed.write_text(stream.getvalue(), encoding="utf-8")

    with pytest.raises(packet.H2PacketError, match="correction requires catalog update"):
        packet.validate_reviewed(reviewed, signoff)


def test_owner_receipt_rejects_group_readable_parent(tmp_path: Path):
    reviewed, signoff = _approved_review(tmp_path)
    receipt = packet.validate_reviewed(reviewed, signoff)
    os.chmod(tmp_path, 0o755)

    with pytest.raises(packet.H2PacketError, match="owner-only directory"):
        packet._write_owner_receipt(tmp_path / "h2.json", receipt)
