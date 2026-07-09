from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "libs" / "a1_legacy_discovery"))
from a1_legacy_discovery.html_probe import discover_html  # noqa: E402


def test_discovery_redacts_hidden_and_pii_values():
    html = (ROOT / "tests/fixtures/legacy_html/main_aspx_record_fixture.html").read_text(encoding="utf-8")
    artifact = discover_html(html, url="fixture://main.aspx", fragment="#5781982")
    text = json.dumps(artifact, ensure_ascii=False)
    assert "SECRET VIEWSTATE" not in text
    assert "Spayka LLC" not in text
    assert artifact["summary"]["hidden_field_count"] == 2
    assert any(c["name"] == "txtPartnerCode" for c in artifact["controls"])


def test_probe_cli_writes_safe_artifact(tmp_path):
    out = tmp_path / "discovery.json"
    subprocess.run([
        sys.executable,
        str(ROOT / "scripts/run_legacy_discovery_probe.py"),
        "--fixture-html",
        str(ROOT / "tests/fixtures/legacy_html/main_aspx_record_fixture.html"),
        "--fragment",
        "#5781982",
        "--out",
        str(out),
    ], check=True, cwd=ROOT)
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["schema_version"] == "a1.legacy.discovery.v0.5"
    assert "__VIEWSTATE" in data["hidden_field_names"]
    assert "Finance2024" not in out.read_text(encoding="utf-8")
