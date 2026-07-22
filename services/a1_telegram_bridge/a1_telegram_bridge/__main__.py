"""Run the governed A1 Telegram bridge against local A1 services."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from a1_agent import A1Agent
from a1_agent.gateway_client import GatewayClient

from .bridge import Bridge, BridgePaths
from .registry import RegistryError, load_registry
from .secure_state import SecureStateError, read_secret_text
from .transport import TelegramTransport, TransportError


def _token() -> str:
    token_file = os.environ.get("A1_TELEGRAM_BOT_TOKEN_FILE", "").strip()
    if token_file:
        if os.environ.get("A1_TELEGRAM_BOT_TOKEN", "").strip():
            raise SecureStateError("Telegram token file and environment value cannot both be configured")
        return read_secret_text(Path(token_file), label="Telegram bot token")
    token = os.environ.get("A1_TELEGRAM_BOT_TOKEN", "").strip()
    development_override = (
        os.environ.get("A1_TELEGRAM_ALLOW_ENV_SECRETS_FOR_DEVELOPMENT", "false").strip().lower()
        == "true"
    )
    if token and development_override:
        return token
    if token:
        raise SecureStateError("Telegram environment token is disabled outside explicit development")
    raise SecureStateError("Telegram bot token file is required")


def _retention_days(value: str) -> int:
    try:
        days = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("audit retention must be an integer") from exc
    if not 1 <= days <= 365:
        raise argparse.ArgumentTypeError("audit retention must be between 1 and 365 days")
    return days


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path,
                        default=os.environ.get("A1_TELEGRAM_REGISTRY", "") or None)
    parser.add_argument("--state-dir", type=Path,
                        default=os.environ.get("A1_TELEGRAM_STATE_DIR", "/var/lib/a1-telegram-bridge"))
    parser.add_argument("--audit-key", type=Path,
                        default=os.environ.get("A1_TELEGRAM_AUDIT_KEY_FILE", "") or None)
    parser.add_argument(
        "--audit-retention-days",
        type=_retention_days,
        default=os.environ.get("A1_TELEGRAM_AUDIT_RETENTION_DAYS", "30"),
    )
    parser.add_argument("--socket", type=Path,
                        default=os.environ.get("A1_COPILOT_GATEWAY_SOCKET") or None)
    parser.add_argument("--once", action="store_true",
                        help="serve one poll batch and exit (smoke test)")
    arguments = parser.parse_args(argv)

    if not arguments.registry:
        parser.error("--registry (or A1_TELEGRAM_REGISTRY) is required")
    if not arguments.audit_key:
        parser.error("--audit-key (or A1_TELEGRAM_AUDIT_KEY_FILE) is required")
    try:
        registry = load_registry(arguments.registry)
    except (RegistryError, SecureStateError) as exc:
        parser.error(str(exc))
    if not registry:
        parser.error("identity registry has no telegram entries; refusing to start")

    try:
        transport = TelegramTransport(_token())
    except (SecureStateError, TransportError) as exc:
        parser.error(str(exc))

    state = Path(arguments.state_dir)
    try:
        bridge = Bridge(
            transport,
            A1Agent(GatewayClient(socket_path=arguments.socket)),
            registry,
            BridgePaths(
                offset_path=state / "offset",
                audit_path=state / "audit.jsonl",
                audit_key_path=arguments.audit_key,
            ),
            audit_retention_days=arguments.audit_retention_days,
        )
    except SecureStateError as exc:
        parser.error(str(exc))
    print(f"a1-telegram-bridge: serving {len(registry)} identity(ies)", file=sys.stderr, flush=True)
    if arguments.once:
        print(f"served {bridge.poll_once()} message(s)", file=sys.stderr)
        return 0
    bridge.run_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
