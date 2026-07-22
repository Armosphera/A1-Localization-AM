from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import customer_readiness


def test_contract_covers_sellable_external_components() -> None:
    contract, digest = customer_readiness.load_contract(customer_readiness.DEFAULT_CONTRACT)
    assert len(digest) == 64
    assert {item["id"] for item in contract["components"]} == {
        "armsoft",
        "bank",
        "copilot",
        "distribution",
        "telegram",
        "voice_receptionist",
        "voice_stt",
        "voice_tts",
        "whatsapp",
    }


def test_contract_cannot_inject_an_engineering_command(tmp_path: Path) -> None:
    value = json.loads(customer_readiness.DEFAULT_CONTRACT.read_text(encoding="utf-8"))
    value["components"][0]["engineering_checks"] = ["../../bin/sh"]
    path = tmp_path / "contract.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(customer_readiness.ReadinessError, match="unknown or duplicate engineering check"):
        customer_readiness.load_contract(path)


def test_contract_rejects_duplicate_external_gate(tmp_path: Path) -> None:
    value = json.loads(customer_readiness.DEFAULT_CONTRACT.read_text(encoding="utf-8"))
    value["components"][0]["external_gates"] *= 2
    path = tmp_path / "contract.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(customer_readiness.ReadinessError, match="external gates are invalid"):
        customer_readiness.load_contract(path)


def test_report_never_promotes_engineering_pass(monkeypatch: pytest.MonkeyPatch) -> None:
    contract, digest = customer_readiness.load_contract(customer_readiness.DEFAULT_CONTRACT)
    monkeypatch.setattr(
        customer_readiness,
        "run_check",
        lambda check_id, **_kwargs: {"check": check_id, "status": "PASS", "exit_code": 0, "reason": "ok"},
    )
    report = customer_readiness.build_report(contract, digest, {"bank"})
    assert report["status"] == "HOLD_EXTERNAL_EVIDENCE"
    assert report["production_approved"] is False
    assert report["components"][0]["activation_status"] == "HOLD_EXTERNAL_EVIDENCE"


def test_failed_validator_blocks_component(monkeypatch: pytest.MonkeyPatch) -> None:
    contract, digest = customer_readiness.load_contract(customer_readiness.DEFAULT_CONTRACT)
    monkeypatch.setattr(
        customer_readiness,
        "run_check",
        lambda check_id, **_kwargs: {"check": check_id, "status": "FAIL", "exit_code": 1, "reason": "no"},
    )
    report = customer_readiness.build_report(contract, digest, {"telegram"})
    assert report["status"] == "FAIL_ENGINEERING"
    assert report["engineering_failure_count"] == 1
    assert report["components"][0]["activation_status"] == "BLOCKED_ENGINEERING_FAILURE"


def test_unknown_component_fails_closed(capsys: pytest.CaptureFixture[str]) -> None:
    assert customer_readiness.main(["--component", "not-a-component"]) == 1
    assert json.loads(capsys.readouterr().out)["status"] == "FAIL_CLOSED"
