from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from scripts.validate_telegram_bridge import REQUIRED_FILES, ValidationError, validate

ROOT = Path(__file__).resolve().parents[1]


def _copy_candidate(tmp_path: Path) -> Path:
    candidate = tmp_path / "candidate"
    for relative in REQUIRED_FILES:
        destination = candidate / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / relative, destination)
    return candidate


def test_tracked_telegram_bridge_passes_privacy_validation():
    report = validate(ROOT)
    assert report["status"] == "PASS_LOCAL_PRIVACY_CANDIDATE_DISABLED"
    assert report["network_attempted"] is False
    assert report["raw_identity_persisted_outside_registry"] is False
    assert report["production_enabled"] is False


def test_validator_rejects_plaintext_environment_secret_field(tmp_path: Path):
    candidate = _copy_candidate(tmp_path)
    environment = candidate / "services/a1_telegram_bridge/a1-telegram-bridge.env.example"
    environment.write_text(
        environment.read_text(encoding="utf-8") + "\nA1_TELEGRAM_BOT_TOKEN=not-a-real-token\n",
        encoding="utf-8",
    )
    with pytest.raises(ValidationError, match="plaintext secret field"):
        validate(candidate)


def test_validator_rejects_activation_overclaim_in_runbook(tmp_path: Path):
    candidate = _copy_candidate(tmp_path)
    runbook = candidate / "docs/runbooks/telegram_bridge_onboarding.md"
    runbook.write_text(
        runbook.read_text(encoding="utf-8").replace("signed customer activation tuple", "automatic activation"),
        encoding="utf-8",
    )
    with pytest.raises(ValidationError, match="over-claims deletion or activation"):
        validate(candidate)
