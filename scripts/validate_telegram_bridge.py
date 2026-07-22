#!/usr/bin/env python3
"""Fail-closed validation for the optional Telegram bridge privacy boundary."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import sys
import tempfile
from pathlib import Path
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "a1_agent"))
sys.path.insert(0, str(ROOT / "services" / "a1_telegram_bridge"))

from a1_telegram_bridge import (  # noqa: E402
    Bridge,
    BridgePaths,
    Incoming,
    Pseudonymizer,
    engine,
    load_registry,
    transport,
)

REQUIRED_FILES = (
    Path("services/a1_telegram_bridge/VERSION"),
    Path("services/a1_telegram_bridge/README.md"),
    Path("services/a1_telegram_bridge/a1-telegram-bridge.env.example"),
    Path("services/a1_telegram_bridge/a1-telegram-identities.example.json"),
    Path("services/a1_telegram_bridge/a1_telegram_bridge/__init__.py"),
    Path("services/a1_telegram_bridge/a1_telegram_bridge/__main__.py"),
    Path("services/a1_telegram_bridge/a1_telegram_bridge/bridge.py"),
    Path("services/a1_telegram_bridge/a1_telegram_bridge/engine.py"),
    Path("services/a1_telegram_bridge/a1_telegram_bridge/registry.py"),
    Path("services/a1_telegram_bridge/a1_telegram_bridge/secure_state.py"),
    Path("services/a1_telegram_bridge/a1_telegram_bridge/transport.py"),
    Path("services/a1_telegram_bridge/a1_telegram_bridge/webtools.py"),
    Path("docs/runbooks/telegram_bridge_onboarding.md"),
    Path("tests/test_telegram_bridge.py"),
    Path("tests/test_telegram_bridge_validator.py"),
)


class ValidationError(RuntimeError):
    """The tracked Telegram candidate violates its reviewed boundary."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValidationError(message)


def _environment(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        _require("=" in line, "Telegram environment example contains a malformed line")
        key, value = line.split("=", 1)
        _require(key and key not in values, "Telegram environment example contains a duplicate key")
        values[key] = value
    return values


class _NoNetworkTransport:
    def get_updates(self, offset: int) -> list[dict]:
        raise AssertionError(f"validator attempted Telegram networking at offset {offset}")

    def send_message(self, chat_id: int, text: str) -> None:
        raise AssertionError(f"validator attempted Telegram delivery to {chat_id}: {text}")


class _NoAgent:
    def handle(self, *args: Any, **kwargs: Any) -> None:
        raise AssertionError("validator unexpectedly invoked the operational agent")


def _runtime_privacy_probe() -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="a1-telegram-validate-") as temporary:
        state = Path(temporary)
        state.chmod(0o700)
        key = state / "audit.key"
        key.write_bytes(b"\x91" * 32)
        key.chmod(0o600)
        registry_path = state / "registry.json"
        registry_path.write_text(
            json.dumps(
                [
                    {
                        "channel": "telegram",
                        "chat_id": 420000001,
                        "actor_id": 2,
                        "company_id": 1,
                        "role": "viewer",
                        "locale": "hy_AM",
                        "roles": [],
                    }
                ]
            ),
            encoding="utf-8",
        )
        registry_path.chmod(0o600)
        registry = load_registry(registry_path)
        paths = BridgePaths(
            offset_path=state / "offset",
            audit_path=state / "audit.jsonl",
            audit_key_path=key,
        )
        scrubbed_environment = {
            "A1_BRIDGE_ODOO_APIKEY": "",
            "A1_BRIDGE_ODOO_APIKEY_FILE": "",
            "A1_TELEGRAM_ALLOW_ENV_SECRETS_FOR_DEVELOPMENT": "false",
        }
        with patch.dict(os.environ, scrubbed_environment):
            bridge = Bridge(_NoNetworkTransport(), _NoAgent(), registry, paths)
        response = bridge.handle(Incoming(update_id=7, chat_id=420000001, text="/help"))
        _require("/ask" in response, "Telegram value-free command probe did not complete")
        bridge._prefs.set_voice_lang(420000001, "hy")
        bridge._save_offset(7)

        audit = json.loads(paths.audit_path.read_text(encoding="utf-8"))
        expected_audit = {"chat_id_hmac", "message_hmac", "outcome", "ts", "version"}
        _require(set(audit) == expected_audit and audit["version"] == 2, "Telegram audit shape is not exact")
        _require(
            audit["message_hmac"] != hashlib.sha256(b"/help").hexdigest(),
            "Telegram message evidence is an unkeyed digest",
        )
        pseudonymizer = Pseudonymizer.from_file(key)
        _require(
            audit["chat_id_hmac"] == pseudonymizer.chat(420000001)
            and audit["message_hmac"] == pseudonymizer.message("/help"),
            "Telegram audit evidence is not bound to the customer HMAC key",
        )
        preferences = json.loads((state / "prefs.json").read_text(encoding="utf-8"))
        _require(
            list(preferences) == [pseudonymizer.chat(420000001)]
            and "420000001" not in (state / "prefs.json").read_text(encoding="utf-8"),
            "Telegram preferences retain a raw chat identity",
        )
        _require(paths.offset_path.read_text(encoding="ascii") == "8\n", "Telegram cursor is not canonical")
        for path in (paths.audit_path, paths.offset_path, state / "prefs.json"):
            _require(stat.S_IMODE(path.stat().st_mode) == 0o600, f"Telegram state is not mode 0600: {path.name}")
        return {
            "audit_schema_version": audit["version"],
            "network_attempted": False,
            "raw_identity_persisted_outside_registry": False,
        }


def validate(root: Path = ROOT) -> dict[str, Any]:
    root = root.resolve()
    for relative in REQUIRED_FILES:
        path = root / relative
        _require(path.is_file() and not path.is_symlink(), f"required Telegram file is missing or linked: {relative}")

    version = (root / "services/a1_telegram_bridge/VERSION").read_text(encoding="ascii").strip()
    _require(version == "0.2.0", "Telegram bridge version is not the reviewed privacy candidate")
    environment = _environment(root / "services/a1_telegram_bridge/a1-telegram-bridge.env.example")
    _require(
        environment.get("A1_TELEGRAM_BOT_TOKEN_FILE") == "/etc/a1-suite/telegram-bot-token"
        and environment.get("A1_BRIDGE_ODOO_APIKEY_FILE") == "/etc/a1-suite/telegram-odoo-api-key"
        and environment.get("A1_TELEGRAM_AUDIT_KEY_FILE") == "/etc/a1-suite/telegram-audit-hmac.key",
        "Telegram production secrets are not file-bound",
    )
    _require(
        environment.get("A1_TELEGRAM_ALLOW_ENV_SECRETS_FOR_DEVELOPMENT") == "false",
        "Telegram environment-secret override is not disabled",
    )
    _require(
        "A1_TELEGRAM_BOT_TOKEN" not in environment and "A1_BRIDGE_ODOO_APIKEY" not in environment,
        "Telegram environment example contains a plaintext secret field",
    )
    _require(
        environment.get("A1_TELEGRAM_STATE_DIR") == "/var/lib/a1-telegram-bridge"
        and environment.get("A1_COPILOT_GATEWAY_SOCKET") == "/run/a1-suite-copilot/copilot.sock",
        "Telegram local state or Unix gateway boundary drifted",
    )
    service_source = "\n".join(
        path.read_text(encoding="utf-8")
        for path in sorted((root / "services/a1_telegram_bridge/a1_telegram_bridge").glob("*.py"))
    )
    _require("setWebhook" not in service_source, "Telegram bridge contains an inbound webhook path")
    _require("A1_TELEGRAM_AUDIT_KEY_FILE" in service_source, "Telegram keyed audit is not required")
    _require("A1_TELEGRAM_ALLOW_ENV_SECRETS_FOR_DEVELOPMENT" in service_source, "secret override gate is missing")
    expected_methods = {"getFile", "getUpdates", "sendAudio", "sendMessage", "sendVoice"}
    _require(
        transport.API_ROOT == "https://api.telegram.org" and expected_methods == transport.METHODS,
        "Telegram Bot API origin or method allowlist drifted",
    )
    _require(engine.STT_ENGINES == ("auto", "local", "chirp"), "Telegram STT choices drifted")
    runbook = (root / "docs/runbooks/telegram_bridge_onboarding.md").read_text(encoding="utf-8")
    _require(
        "does not claim physical erasure" in runbook
        and "signed customer activation tuple" in runbook,
        "Telegram runbook over-claims deletion or activation",
    )
    probe = _runtime_privacy_probe()
    return {
        "status": "PASS_LOCAL_PRIVACY_CANDIDATE_DISABLED",
        "component": "a1_telegram_bridge",
        "version": version,
        "production_enabled": False,
        "customer_activation_required": True,
        **probe,
    }


def main() -> int:
    try:
        report = validate()
    except (OSError, UnicodeError, ValidationError, ValueError) as exc:
        print(f"Telegram bridge validation failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
