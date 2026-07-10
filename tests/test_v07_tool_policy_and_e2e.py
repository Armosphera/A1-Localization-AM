from __future__ import annotations

import json
from pathlib import Path

from scripts.e2e_mock_legacy_to_odoo_staging import run_e2e
from scripts.validate_tool_policy import validate

ROOT = Path(__file__).resolve().parents[1]


def test_v07_tool_policy_validates():
    errors = validate(ROOT / "data/governance/tool_policy_v0.7.json")
    assert errors == []


def test_v07_mock_e2e(tmp_path):
    report = run_e2e(
        ROOT / "tests/fixtures/legacy_records/partner_records.json",
        ROOT / "tests/fixtures/legacy_mapping/field_map_partner_approved.csv",
        tmp_path / "report.json",
    )
    assert report["ok"] is True
    assert report["records_in_payload"] >= 1
    assert report["json2_calls_recorded"] == 1
    first_call = report["first_call"]
    assert first_call["model"] == "a1.legacy.bridge"
    assert first_call["method"] == "json2_stage_records"
    assert first_call["database"] == "a1suite_test"
    assert json.loads((tmp_path / "report.json").read_text())["ok"] is True
