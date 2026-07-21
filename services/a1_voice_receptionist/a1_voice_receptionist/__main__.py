"""Run the local voice gateway or its value-free Linux certification."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .audit import JsonlAuditSink
from .canonical import canonical_bytes
from .gateway import GatewayDispatcher, UnixServer
from .orchestrator import ReceptionistOrchestrator
from .policy import RuntimePolicy


def _gateway() -> int:
    policy = RuntimePolicy.from_env()
    orchestrator = ReceptionistOrchestrator(audit=JsonlAuditSink(policy.audit_path))
    dispatcher = GatewayDispatcher(policy=policy, orchestrator=orchestrator)
    with UnixServer(policy.socket_path, dispatcher) as server:
        server.serve_forever()
    return 0


def _certify(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Emit a value-free native-Linux runtime receipt")
    parser.add_argument("--emit-linux-runtime-receipt", action="store_true", required=True)
    parser.add_argument("--service-root", type=Path, required=True)
    parser.add_argument("--lock", type=Path, required=True)
    parser.add_argument("--lock-digest", type=Path, required=True)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--selection-digest", type=Path, required=True)
    arguments = parser.parse_args(argv)
    from .contract import load_selection
    from .linux_certification import collect_linux_runtime_receipt, load_linux_certification_lock

    service_root = arguments.service_root.resolve(strict=True)
    lock, _ = load_linux_certification_lock(
        arguments.lock,
        arguments.lock_digest,
        service_root=service_root,
    )
    selection = load_selection(arguments.selection, arguments.selection_digest)
    if selection.sha256 != lock["selection_sha256"]:
        raise SystemExit("voice media selection differs from the certification lock")
    sys.stdout.buffer.write(canonical_bytes(collect_linux_runtime_receipt(service_root=service_root, lock=lock)))
    return 0


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments:
        return _certify(arguments)
    return _gateway()


if __name__ == "__main__":
    raise SystemExit(main())
