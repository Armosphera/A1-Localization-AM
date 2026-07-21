from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

import pytest

from scripts import apply_translation_h2_receipt as h2
from scripts import repair_chrome_menu_translations as chrome
from scripts.exact_translation_graph import load_unique_entries, sha256_file

ROOT = Path(__file__).resolve().parents[1]

POT = """\
msgid ""
msgstr ""

#. module: demo
#: model:ir.ui.menu,name:demo.menu_subtypes
msgid "Subtypes"
msgstr ""

#. module: demo
#: model:ir.ui.menu,name:demo.menu_apps
msgid "Apps"
msgstr ""
"""

OVERLAY = """\
msgid ""
msgstr ""

#. module: demo
#. A1 provenance: reference-module-exact
#. A1 review-state: owner_reviewed_reference
#: model:ir.ui.menu,name:demo.menu_subtypes
msgid "Subtypes"
msgstr "Առաջարկել հաջորդ գործունեությունը"

#. module: demo
#. A1 provenance: reference-module-exact
#. A1 review-state: owner_reviewed_reference
#: model:ir.ui.menu,name:demo.menu_apps
msgid "Apps"
msgstr "Հավելվածներ"
"""

TOY_REPAIRS = {
    ("demo", "Subtypes"): (
        "Առաջարկել հաջորդ գործունեությունը",
        "Ենթատեսակներ",
        "copy of an unrelated string",
    ),
}


def _toy_root(tmp_path: Path, *, completion_schema: int = 2) -> Path:
    (tmp_path / "i18n/exact_pot").mkdir(parents=True)
    (tmp_path / "i18n/overlays/demo").mkdir(parents=True)
    (tmp_path / "data/review").mkdir(parents=True)
    pot = tmp_path / "i18n/exact_pot/demo.pot"
    pot.write_text(POT, encoding="utf-8")
    (tmp_path / "i18n/overlays/demo/hy.po").write_text(OVERLAY, encoding="utf-8")
    graph_sha = "0" * 64
    inventory = {
        "schema_version": 1,
        "graph_sha256": graph_sha,
        "installed_modules_sha256": "1" * 64,
        "modules": {
            "demo": {
                "origin": "odoo",
                "source_export_state": "exported",
                "terms": 2,
                "translated": 2,
                "coverage_percent": 100.0,
                "pot_sha256": sha256_file(pot),
            }
        },
        "totals": {"modules": 1, "terms": 2, "translated": 2, "missing": 0},
    }
    (tmp_path / "i18n/exact_pot/inventory.json").write_text(
        json.dumps(inventory), encoding="utf-8"
    )
    (tmp_path / "i18n/coverage.json").write_text(
        json.dumps({"graph_sha256": graph_sha}), encoding="utf-8"
    )
    completion = {
        "schema_version": completion_schema,
        "status": "PASS_H2_COMPLETE",
        "release_effect": "PASS",
        "production_translation_approved": True,
        "mechanical_content_delta_applied": True,
        "translation_content_changed": True,
        "graph_sha256": graph_sha,
    }
    (tmp_path / "data/review/translation_h2_completion.json").write_text(
        json.dumps(completion), encoding="utf-8"
    )
    return tmp_path


def _authorization_file(tmp_path: Path, *, graph_sha: str, repair_set: str) -> Path:
    path = tmp_path / "authorization.json"
    path.write_text(
        json.dumps(
            {
                "decision": chrome.AUTHORIZATION_DECISION,
                "owner_statement": "Approved for the demo fixture.",
                "date": "2026-07-21",
                "binding": {
                    "graph_sha256": graph_sha,
                    "repair_set_sha256": repair_set,
                },
            }
        ),
        encoding="utf-8",
    )
    return path


def _chrome_delta_binding():
    graph_sha = "0" * 64
    manifest_sha = "1" * 64
    receipt_sha = "2" * 64
    superseded_sha = "3" * 64
    repairs = chrome.repair_records(TOY_REPAIRS)
    delta = {
        "schema_version": 1,
        "gate": "TRANSLATION_CHROME_MENU_DELTA",
        "status": "PASS_CHROME_MENU_DELTA",
        "release_effect": "PASS",
        "graph_sha256": graph_sha,
        "owner_authorization_sha256": "4" * 64,
        "repair_count": len(repairs),
        "repair_set_sha256": chrome.repair_set_sha256(TOY_REPAIRS),
        "repairs": repairs,
        "superseded_completion_sha256": superseded_sha,
    }
    completion = {
        "graph_sha256": graph_sha,
        "chrome_menu_delta_applied": True,
        "chrome_menu_delta_count": len(repairs),
        "chrome_menu_delta_manifest_sha256": manifest_sha,
        "chrome_menu_delta_receipt_sha256": receipt_sha,
        "superseded_completion_sha256": superseded_sha,
    }
    return completion, delta, manifest_sha


def test_repair_table_shape_is_sound():
    assert len(chrome.REPAIRS) == 35
    for (module, source), (before, after, rationale) in chrome.REPAIRS.items():
        assert module and source and before and after and rationale
        assert before != after


def test_repair_set_sha256_is_deterministic():
    assert chrome.repair_set_sha256(TOY_REPAIRS) == chrome.repair_set_sha256(
        dict(TOY_REPAIRS)
    )
    assert chrome.repair_set_sha256(TOY_REPAIRS) != chrome.repair_set_sha256(
        chrome.REPAIRS
    )


@pytest.mark.skipif(
    (ROOT / chrome.DELTA_PATH).exists(),
    reason="chrome-menu delta already applied to this tree",
)
def test_every_production_repair_binds_to_the_current_overlays():
    staged = chrome.stage_repairs(ROOT, chrome.REPAIRS, provenance="pin-test")
    assert len(staged) == len({module for module, _source in chrome.REPAIRS})
    for original, repaired in staged.values():
        assert original != repaired


def test_stage_repairs_swaps_translation_and_keeps_review_state(tmp_path):
    root = _toy_root(tmp_path)
    staged = chrome.stage_repairs(root, TOY_REPAIRS, provenance="test-prov")
    overlay_path = root / "i18n/overlays/demo/hy.po"
    overlay_path.write_bytes(staged[overlay_path][1])
    entries = {e.msgid: e for e in load_unique_entries(overlay_path).values()}
    assert entries["Subtypes"].msgstr == "Ենթատեսակներ"
    assert "A1 review-state: owner_reviewed_reference" in entries[
        "Subtypes"
    ].extracted_comments
    assert "A1 provenance: test-prov" in entries["Subtypes"].extracted_comments
    assert entries["Apps"].msgstr == "Հավելվածներ"
    assert "A1 provenance: reference-module-exact" in entries[
        "Apps"
    ].extracted_comments


def test_stage_repairs_requires_exact_before_text(tmp_path):
    root = _toy_root(tmp_path)
    drifted = {("demo", "Subtypes"): ("Այլ տեքստ", "Ենթատեսակներ", "r")}
    with pytest.raises(chrome.ChromeMenuRepairError, match="exact before text"):
        chrome.stage_repairs(root, drifted, provenance="test")


def test_stage_repairs_requires_every_source_to_exist(tmp_path):
    root = _toy_root(tmp_path)
    unknown = {("demo", "No Such Term"): ("a", "b", "r")}
    with pytest.raises(chrome.ChromeMenuRepairError, match="incomplete"):
        chrome.stage_repairs(root, unknown, provenance="test")


def test_authorization_must_bind_graph_and_repair_set(tmp_path):
    repair_set = chrome.repair_set_sha256(TOY_REPAIRS)
    path = _authorization_file(tmp_path, graph_sha="0" * 64, repair_set=repair_set)
    value = chrome._authorization(
        path, graph_sha256="0" * 64, expected_repair_set=repair_set
    )
    assert value["date"] == "2026-07-21"
    with pytest.raises(chrome.ChromeMenuRepairError, match="current exact graph"):
        chrome._authorization(
            path, graph_sha256="f" * 64, expected_repair_set=repair_set
        )
    with pytest.raises(chrome.ChromeMenuRepairError, match="exact repair set"):
        chrome._authorization(
            path, graph_sha256="0" * 64, expected_repair_set="f" * 64
        )


def test_h2_validator_binds_complete_chrome_delta():
    completion, delta, manifest_sha = _chrome_delta_binding()
    h2._validate_chrome_menu_delta(
        completion, delta, manifest_sha256=manifest_sha
    )


def test_h2_validator_accepts_explicit_inherited_chrome_delta_graph():
    completion, delta, manifest_sha = _chrome_delta_binding()
    completion["graph_sha256"] = "9" * 64
    completion["chrome_menu_delta_graph_sha256"] = delta["graph_sha256"]

    h2._validate_chrome_menu_delta(
        completion, delta, manifest_sha256=manifest_sha
    )


def test_h2_validator_checks_inherited_repairs_remain_in_current_overlay(tmp_path):
    root = _toy_root(tmp_path)
    overlay_path = root / "i18n/overlays/demo/hy.po"
    staged = chrome.stage_repairs(root, TOY_REPAIRS, provenance="inherited")
    overlay_path.write_bytes(staged[overlay_path][1])

    h2._validate_chrome_menu_repairs_present(
        root, chrome.repair_records(TOY_REPAIRS)
    )
    overlay_path.write_text(OVERLAY, encoding="utf-8")
    with pytest.raises(
        h2.TranslationH2ApplicationError,
        match="inherited chrome-menu repair differs",
    ):
        h2._validate_chrome_menu_repairs_present(
            root, chrome.repair_records(TOY_REPAIRS)
        )


def test_h2_validator_rejects_tampered_chrome_translation():
    completion, delta, manifest_sha = _chrome_delta_binding()
    tampered = deepcopy(delta)
    tampered["repairs"][0]["after"] = "Փոփոխված"

    with pytest.raises(
        h2.TranslationH2ApplicationError,
        match="repair records are invalid",
    ):
        h2._validate_chrome_menu_delta(
            completion, tampered, manifest_sha256=manifest_sha
        )


def test_apply_end_to_end_on_toy_root(tmp_path, monkeypatch):
    root = _toy_root(tmp_path)
    monkeypatch.setattr(chrome, "REPAIRS", TOY_REPAIRS)
    authorization = _authorization_file(
        tmp_path,
        graph_sha="0" * 64,
        repair_set=chrome.repair_set_sha256(TOY_REPAIRS),
    )
    receipt = tmp_path / "owner" / "receipt.json"
    superseding = chrome.apply(
        root=root, authorization=authorization, receipt=receipt
    )

    entries = {
        e.msgid: e
        for e in load_unique_entries(root / "i18n/overlays/demo/hy.po").values()
    }
    assert entries["Subtypes"].msgstr == "Ենթատեսակներ"

    delta = json.loads((root / chrome.DELTA_PATH).read_text(encoding="utf-8"))
    assert delta["status"] == "PASS_CHROME_MENU_DELTA"
    assert delta["repair_count"] == 1
    assert delta["repairs"][0]["after"] == "Ենթատեսակներ"

    assert superseding["schema_version"] == 3
    assert superseding["chrome_menu_delta_applied"] is True
    completion = json.loads(
        (root / "data/review/translation_h2_completion.json").read_text(
            encoding="utf-8"
        )
    )
    assert completion["chrome_menu_delta_count"] == 1
    assert (
        completion["translation_content_change_scope"]
        == "owner_authorized_mechanical_placeholder_and_chrome_menu_repairs"
    )

    status = json.loads(
        (root / "i18n/validation_status.json").read_text(encoding="utf-8")
    )
    assert status["production_ready"] is True
    coverage = json.loads((root / "i18n/coverage.json").read_text(encoding="utf-8"))
    assert coverage["production_ready"] is True
    assert receipt.exists()


def test_apply_accepts_current_successor_h2_completion_schema(tmp_path, monkeypatch):
    root = _toy_root(tmp_path, completion_schema=3)
    monkeypatch.setattr(chrome, "REPAIRS", TOY_REPAIRS)
    authorization = _authorization_file(
        tmp_path,
        graph_sha="0" * 64,
        repair_set=chrome.repair_set_sha256(TOY_REPAIRS),
    )

    completion = chrome.apply(
        root=root,
        authorization=authorization,
        receipt=tmp_path / "owner" / "receipt.json",
    )

    assert completion["schema_version"] == 3
    assert completion["chrome_menu_delta_applied"] is True


def test_apply_refuses_a_second_run(tmp_path, monkeypatch):
    root = _toy_root(tmp_path)
    monkeypatch.setattr(chrome, "REPAIRS", TOY_REPAIRS)
    authorization = _authorization_file(
        tmp_path,
        graph_sha="0" * 64,
        repair_set=chrome.repair_set_sha256(TOY_REPAIRS),
    )
    receipt = tmp_path / "owner" / "receipt.json"
    chrome.apply(root=root, authorization=authorization, receipt=receipt)
    with pytest.raises(chrome.ChromeMenuRepairError, match="already exists"):
        chrome.apply(
            root=root,
            authorization=authorization,
            receipt=tmp_path / "owner" / "receipt2.json",
        )
