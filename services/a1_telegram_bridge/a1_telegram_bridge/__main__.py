"""Run the A1 Telegram bridge against the local model-off agent."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from a1_agent import A1Agent
from a1_agent.gateway_client import GatewayClient

from .bridge import Bridge, BridgePaths
from .registry import RegistryError, load_registry
from .transport import TelegramTransport, TransportError


def _token() -> str:
    token_file = os.environ.get("A1_TELEGRAM_BOT_TOKEN_FILE", "")
    if token_file:
        # Preferred: a mode-0600 file, so the token never sits in the
        # process environment or a systemd unit.
        return Path(token_file).read_text(encoding="utf-8").strip()
    return os.environ.get("A1_TELEGRAM_BOT_TOKEN", "").strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path,
                        default=os.environ.get("A1_TELEGRAM_REGISTRY", "") or None)
    parser.add_argument("--state-dir", type=Path,
                        default=os.environ.get("A1_TELEGRAM_STATE_DIR", "/var/lib/a1-telegram-bridge"))
    parser.add_argument("--socket", type=Path,
                        default=os.environ.get("A1_COPILOT_GATEWAY_SOCKET") or None)
    parser.add_argument("--once", action="store_true",
                        help="serve one poll batch and exit (smoke test)")
    arguments = parser.parse_args(argv)

    if not arguments.registry:
        parser.error("--registry (or A1_TELEGRAM_REGISTRY) is required")
    try:
        registry = load_registry(arguments.registry)
    except RegistryError as exc:
        parser.error(str(exc))
    if not registry:
        parser.error("identity registry has no telegram entries; refusing to start")

    try:
        transport = TelegramTransport(_token())
    except TransportError as exc:
        parser.error(str(exc))

    state = Path(arguments.state_dir)
    bridge = Bridge(
        transport,
        A1Agent(GatewayClient(socket_path=arguments.socket)),
        registry,
        BridgePaths(offset_path=state / "offset", audit_path=state / "audit.jsonl"),
    )
    print(f"a1-telegram-bridge: serving {len(registry)} identity(ies)", file=sys.stderr, flush=True)
    if arguments.once:
        print(f"served {bridge.poll_once()} message(s)", file=sys.stderr)
        return 0
    bridge.run_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
