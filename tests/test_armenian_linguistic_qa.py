from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import apply_translation_h2_receipt as h2
from scripts import armenian_linguistic_qa as qa

ROOT = Path(__file__).resolve().parents[1]


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def _minimal_root(tmp_path: Path, *, target: str, required_target: str = "Պիտակ") -> Path:
    policy = {
        "forbidden_target_fragments": [],
        "glossary": "glossary.json",
        "latin_word_advisory_threshold": 3,
        "required_targets": [{"id": "label", "source": "Label", "target": required_target}],
        "schema_version": 1,
        "target_fragment_repairs": [],
        "unexpected_script_ranges": [{"end": "9FFF", "name": "cjk", "start": "3400"}],
    }
    _write_json(tmp_path / qa.POLICY_PATH, policy)
    _write_json(tmp_path / "glossary.json", {"translations": {}})
    _write_json(
        tmp_path / "i18n/coverage.json",
        {"graph_sha256": "a" * 64, "modules": {"demo": {"origin": "a1"}}},
    )
    overlay = tmp_path / "i18n/overlays/demo/hy.po"
    overlay.parent.mkdir(parents=True, exist_ok=True)
    overlay.write_text(
        'msgid ""\nmsgstr ""\n"Language: hy_AM\\n"\n\nmsgid "Label"\nmsgstr '
        + json.dumps(target, ensure_ascii=False)
        + "\n",
        encoding="utf-8",
    )
    return tmp_path


def test_committed_report_is_current_and_has_no_blockers():
    report = qa.build_report(ROOT)
    committed = json.loads((ROOT / qa.REPORT_PATH).read_text(encoding="utf-8"))

    assert report == committed
    assert report["status"] == "PASS_ARMENIAN_LINGUISTIC_POLICY"
    assert report["release_effect"] == "PASS"
    assert report["severity_counts"].get("blocking", 0) == 0
    assert report["scope_counts"] == {"a1_supplemental": 5, "exact_graph": 129}
    assert report["modules"] == 134
    assert report["forms"] == 32_332


def test_h2_completion_validates_the_linguistic_delta():
    completion = h2.check(root=ROOT)

    assert completion["linguistic_delta_applied"] is True
    assert completion["linguistic_delta_count"] == 118
    assert completion["translation_content_change_scope"] == h2.MECHANICAL_CHROME_LINGUISTIC_SCOPE


def test_unexpected_foreign_script_is_blocking_and_fingerprint_is_stable(tmp_path: Path):
    root = _minimal_root(tmp_path, target="Պիտակ疇")

    first = qa.build_report(root)
    second = qa.build_report(root)
    foreign = [issue for issue in first["issues"] if issue["code"] == "unexpected_script"]
    second_foreign = [issue for issue in second["issues"] if issue["code"] == "unexpected_script"]

    assert first == second
    assert first["release_effect"] == "HOLD"
    assert len(foreign) == 1
    assert foreign[0]["severity"] == "blocking"
    assert foreign[0]["fingerprint"] == second_foreign[0]["fingerprint"]


def test_missing_required_source_fails_closed(tmp_path: Path):
    root = _minimal_root(tmp_path, target="Պիտակ")
    policy_path = root / qa.POLICY_PATH
    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    policy["required_targets"][0]["source"] = "Absent source"
    _write_json(policy_path, policy)

    report = qa.build_report(root)

    assert report["release_effect"] == "HOLD"
    assert any(issue["code"] == "required_source_missing" for issue in report["issues"])


def test_duplicate_policy_keys_are_rejected(tmp_path: Path):
    path = tmp_path / qa.POLICY_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"schema_version":1,"schema_version":1}', encoding="utf-8")

    with pytest.raises(qa.ArmenianLinguisticQAError, match="duplicate JSON key"):
        qa.load_policy(tmp_path)
