"""Run the local Unix-domain voice control gateway."""

from __future__ import annotations

from .audit import JsonlAuditSink
from .gateway import GatewayDispatcher, UnixServer
from .orchestrator import ReceptionistOrchestrator
from .policy import RuntimePolicy


def main() -> int:
    policy = RuntimePolicy.from_env()
    orchestrator = ReceptionistOrchestrator(audit=JsonlAuditSink(policy.audit_path))
    dispatcher = GatewayDispatcher(policy=policy, orchestrator=orchestrator)
    with UnixServer(policy.socket_path, dispatcher) as server:
        server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
