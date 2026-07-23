"""Regression tests for the Odoo Apps discovery and admission registry."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
import yaml

from scripts import validate_marketplace_admission as marketplace

ROOT = Path(__file__).resolve().parents[1]


def _registry() -> dict:
    return json.loads(marketplace.REGISTRY.read_text(encoding="utf-8"))


def _write_registry(tmp_path: Path, payload: dict) -> Path:
    path = tmp_path / "marketplace.json"
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def _write_pins(tmp_path: Path, payload: dict) -> Path:
    path = tmp_path / "pins.yml"
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    return path


def test_current_marketplace_registry_is_exact_pin_bound():
    messages = marketplace.validate(ROOT)

    assert "marketplace admission registry valid: 2 integrated, 2 held, 27 rejected" in messages
    assert "marketplace integrated tiers: 2 default, 0 optional" in messages


def test_admission_fails_when_the_exact_oca_pin_is_missing(tmp_path):
    pins = yaml.safe_load(marketplace.PINS.read_text(encoding="utf-8"))
    pins["certified_modules"] = [
        item for item in pins["certified_modules"] if item["module"] != "report_xlsx"
    ]

    with pytest.raises(marketplace.MarketplaceAdmissionError, match="not exact-pinned: report_xlsx"):
        marketplace.validate(pins_path=_write_pins(tmp_path, pins))


def test_admission_fails_when_the_content_pin_changes(tmp_path):
    payload = _registry()
    payload["admitted_modules"][0]["pin"]["content_sha256"] = "0" * 64

    with pytest.raises(marketplace.MarketplaceAdmissionError, match="pin binding drifted"):
        marketplace.validate(registry_path=_write_registry(tmp_path, payload))


def test_proprietary_or_restricted_license_cannot_be_admitted(tmp_path):
    payload = _registry()
    payload["admitted_modules"][0]["pin"]["license"] = "OPL-1"

    with pytest.raises(marketplace.MarketplaceAdmissionError, match="prohibited license admitted"):
        marketplace.validate(registry_path=_write_registry(tmp_path, payload))


def test_native_accounting_risk_cannot_be_admitted(tmp_path):
    payload = _registry()
    payload["admitted_modules"][0]["risk_codes"] = ["native_accounting"]

    with pytest.raises(marketplace.MarketplaceAdmissionError, match="forbidden risk admitted"):
        marketplace.validate(registry_path=_write_registry(tmp_path, payload))


def test_every_rejected_candidate_requires_a_stable_reason(tmp_path):
    payload = _registry()
    payload["candidate_decisions"][0]["reason"] = ""

    with pytest.raises(marketplace.MarketplaceAdmissionError, match="decision reason is missing"):
        marketplace.validate(registry_path=_write_registry(tmp_path, payload))


def test_reviewed_candidates_cannot_be_silently_duplicated(tmp_path):
    payload = _registry()
    payload["candidate_decisions"].append(copy.deepcopy(payload["candidate_decisions"][0]))
    payload["summary"]["reviewed"] += 1

    with pytest.raises(marketplace.MarketplaceAdmissionError, match="duplicate reviewed marketplace candidate"):
        marketplace.validate(registry_path=_write_registry(tmp_path, payload))


def test_every_current_ranked_module_must_have_a_disposition(tmp_path):
    payload = _registry()
    payload["candidate_decisions"] = [
        item for item in payload["candidate_decisions"] if item["module"] != "hr_zk_attendance"
    ]

    with pytest.raises(marketplace.MarketplaceAdmissionError, match="ranked marketplace candidate lacks a disposition"):
        marketplace.validate(registry_path=_write_registry(tmp_path, payload))


def test_snapshot_hash_is_bound_by_the_registry(tmp_path):
    payload = _registry()
    payload["discovery_snapshot"]["canonical_entries_sha256"] = "0" * 64

    with pytest.raises(marketplace.MarketplaceAdmissionError, match="snapshot hash drifted"):
        marketplace.validate(registry_path=_write_registry(tmp_path, payload))


def test_snapshot_path_cannot_escape_the_repository(tmp_path):
    payload = _registry()
    payload["discovery_snapshot"]["path"] = "../../outside.json"

    with pytest.raises(marketplace.MarketplaceAdmissionError, match="unsafe marketplace snapshot path"):
        marketplace.validate(registry_path=_write_registry(tmp_path, payload))


def test_admitted_module_requires_complete_evidence(tmp_path):
    payload = _registry()
    del payload["admitted_modules"][0]["evidence"]["translation_inventory"]

    with pytest.raises(marketplace.MarketplaceAdmissionError, match="evidence is incomplete for report_xlsx"):
        marketplace.validate(registry_path=_write_registry(tmp_path, payload))


def test_held_modules_cannot_silently_be_relabelled_rejected(tmp_path):
    payload = _registry()
    payload["candidate_decisions"][0]["disposition"] = "rejected"

    with pytest.raises(marketplace.MarketplaceAdmissionError, match="held-module set drifted"):
        marketplace.validate(registry_path=_write_registry(tmp_path, payload))
