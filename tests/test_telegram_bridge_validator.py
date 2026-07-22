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
    assert report["status"] == "PASS_SIGNED_ACTIVATION_CANDIDATE_PROVIDER_DISABLED"
    assert report["network_attempted"] is False
    assert report["raw_identity_persisted_outside_registry"] is False
    assert report["production_enabled"] is False
    assert report["activation_certifier_implemented"] is True
    assert report["signed_activation_present"] is False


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
        runbook.read_text(encoding="utf-8").replace(
            "signed customer-bound activation receipt", "automatic activation"
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValidationError, match="over-claims deletion or activation"):
        validate(candidate)


def test_validator_rejects_direct_production_boolean(tmp_path: Path):
    candidate = _copy_candidate(tmp_path)
    environment = candidate / "services/a1_telegram_bridge/a1-telegram-bridge.env.example"
    environment.write_text(
        environment.read_text(encoding="utf-8").replace(
            "A1_TELEGRAM_PRODUCTION_ENABLED=false", "A1_TELEGRAM_PRODUCTION_ENABLED=true"
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValidationError, match="runtime or bypass defaults"):
        validate(candidate)


def test_validator_rejects_launcher_without_activation_preflight(tmp_path: Path):
    candidate = _copy_candidate(tmp_path)
    service = candidate / "packaging/systemd/a1-suite-telegram-bridge.service"
    service.write_text(
        service.read_text(encoding="utf-8").replace(
            "ExecStartPre=/usr/bin/python3 scripts/telegram_activation.py validate-env "
            "--distribution-root /opt/a1-suite/current --extracted-source\n",
            "",
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValidationError, match="lacks fail-closed activation preflight"):
        validate(candidate)


def test_validator_rejects_release_receipt_overclaim(tmp_path: Path):
    candidate = _copy_candidate(tmp_path)
    release = candidate / "release/telegram_bridge_development.yml"
    release.write_text(
        release.read_text(encoding="utf-8").replace(
            "production_receipt_present: false", "production_receipt_present: true"
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValidationError, match="over-claims activation"):
        validate(candidate)
