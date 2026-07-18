"""Static product-contract checks for the owner-only Armsoft mode selector."""

from __future__ import annotations

import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / "addons_a1" / "a1_suite_armsoft_trace"


def test_onboarding_exposes_every_governed_mode_without_secret_fields():
    governance = json.loads(
        (ROOT / "data/governance/armsoft_source_modes_v1.json").read_text(encoding="utf-8")
    )
    expected_modes = set(governance["modes"])
    model_source = (ADDON / "models/res_users.py").read_text(encoding="utf-8")
    module = ast.parse(model_source)
    assignment = next(
        node
        for node in module.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "SOURCE_MODES" for target in node.targets)
    )
    observed_modes = set(ast.literal_eval(assignment.value.args[0]))

    assert observed_modes == expected_modes
    assert "a1_armsoft_source_mode_status" in model_source
    assert "a1_armsoft_request_source_mode" in model_source
    assert all(term not in model_source.casefold() for term in ("api_key = fields", "password = fields"))


def test_connection_tab_is_request_only_and_responsive():
    javascript = (ADDON / "static/src/trace/trace.js").read_text(encoding="utf-8")
    template = (ADDON / "static/src/trace/trace.xml").read_text(encoding="utf-8")
    stylesheet = (ADDON / "static/src/trace/trace.scss").read_text(encoding="utf-8")

    assert "a1_armsoft_source_mode_status" in javascript
    assert "a1_armsoft_request_source_mode" in javascript
    assert "requestMode(mode)" in javascript
    assert "Connection-mode request recorded" in javascript
    assert "state.activeView === 'connection'" in template
    assert "requestMode(mode)" in template
    assert "Request this mode" in template
    assert "A request never stores credentials" in template
    assert "password" not in template.casefold()
    assert "api key" not in template.casefold()
    assert "grid-template-columns: repeat(2, minmax(0, 1fr))" in stylesheet
    assert "grid-template-columns: 1fr" in stylesheet
    assert "border-radius: 5px" in stylesheet
