from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_field_map_generation_and_validation(tmp_path):
    discovery = tmp_path / "discovery.json"
    fmap = tmp_path / "field_map.csv"
    subprocess.run([
        sys.executable, str(ROOT / "scripts/run_legacy_discovery_probe.py"),
        "--fixture-html", str(ROOT / "tests/fixtures/legacy_html/main_aspx_record_fixture.html"),
        "--out", str(discovery),
    ], check=True, cwd=ROOT)
    subprocess.run([
        sys.executable, str(ROOT / "scripts/generate_legacy_field_map.py"),
        "--discovery", str(discovery), "--out", str(fmap),
    ], check=True, cwd=ROOT)
    rows = list(csv.DictReader(fmap.open("r", encoding="utf-8")))
    assert any(r["source_field"] == "txtPartnerCode" for r in rows)
    subprocess.run([sys.executable, str(ROOT / "scripts/validate_legacy_field_map.py"), str(fmap)], check=True, cwd=ROOT)


def test_build_and_validate_non_accounting_staging_payload(tmp_path):
    out = tmp_path / "payload.json"
    subprocess.run([
        sys.executable, str(ROOT / "scripts/build_odoo_staging_payload.py"),
        "--records-json", str(ROOT / "tests/fixtures/legacy_records/partner_records.json"),
        "--field-map", str(ROOT / "tests/fixtures/legacy_mapping/field_map_partner_approved.csv"),
        "--entity", "partner",
        "--out", str(out),
    ], check=True, cwd=ROOT)
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload[0]["ref"] == "CUST-001"
    assert payload[0]["name"] == "Spayka LLC"
    subprocess.run([
        sys.executable, str(ROOT / "scripts/validate_odoo_staging_payload.py"),
        str(out), "--entity", "partner",
    ], check=True, cwd=ROOT)
