"""Run the A1 Copilot Unix gateway."""

from __future__ import annotations

import os
from pathlib import Path

from .errors import ContractError
from .gateway import GatewayDispatcher, UnixServer
from .policy import RuntimePolicy
from .service import CopilotService


def main() -> int:
    configured = os.environ.get("A1_COPILOT_GATEWAY_SOCKET", "").strip()
    if not configured:
        raise ContractError("A1_COPILOT_GATEWAY_SOCKET is required")
    policy = RuntimePolicy.from_env()
    server = UnixServer(Path(configured), GatewayDispatcher(CopilotService(policy=policy)))
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
