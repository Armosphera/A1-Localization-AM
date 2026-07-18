"""Run the A1 Copilot Unix gateway."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .audit import NullAuditSink
from .canonical import canonical_json
from .errors import ContractError
from .gateway import GatewayDispatcher, UnixServer
from .policy import RuntimePolicy
from .providers import UnavailableArmsoftProvider, UnavailableLegalProvider
from .service import CopilotService


def _preflight(policy: RuntimePolicy) -> dict[str, object]:
    actor_id = min(policy.owner_user_ids)
    company_id = min(policy.allowed_company_ids)
    peer = min(policy.peer_uids)
    service = CopilotService(
        policy=policy,
        legal=UnavailableLegalProvider(),
        armsoft=UnavailableArmsoftProvider(),
        audit=NullAuditSink(),
    )
    result = service.handle(
        request_id="linux-preflight",
        actor_id=actor_id,
        company_id=company_id,
        role="owner",
        channel="odoo",
        capability="copilot.status",
        payload={},
        peer_uid=peer,
    )
    data = result["data"]
    if (
        result["model_used"] is not False
        or data["model_required"] is not False
        or data["legal_available"] is not False
        or data["armsoft_available"] is not False
        or data["external_channels"]
    ):
        raise ContractError("copilot model-off preflight boundary failed")
    return {
        "armsoft_available": False,
        "external_channels_enabled": False,
        "legal_available": False,
        "model_required": False,
        "model_used": False,
        "schema_version": 1,
        "status": "PASS_MODEL_OFF_PREFLIGHT",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--preflight", action="store_true", help="validate the model-off runtime without starting a socket")
    action.add_argument("--emit-linux-runtime-receipt", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--service-root", type=Path, default=Path("/opt/a1/gateway"), help=argparse.SUPPRESS)
    parser.add_argument("--lock", type=Path, default=Path("/opt/a1/linux-cert/lock.json"), help=argparse.SUPPRESS)
    parser.add_argument(
        "--lock-digest",
        type=Path,
        default=Path("/opt/a1/linux-cert/lock.sha256"),
        help=argparse.SUPPRESS,
    )
    arguments = parser.parse_args(argv)
    if arguments.emit_linux_runtime_receipt:
        from .linux_certification import collect_linux_runtime_receipt, load_linux_certification_lock

        lock, _lock_sha256 = load_linux_certification_lock(
            arguments.lock,
            arguments.lock_digest,
            service_root=arguments.service_root,
        )
        receipt = collect_linux_runtime_receipt(service_root=arguments.service_root, lock=lock)
        sys.stdout.buffer.write(canonical_json(receipt))
        return 0
    policy = RuntimePolicy.from_env()
    if arguments.preflight:
        sys.stdout.buffer.write(canonical_json(_preflight(policy)))
        return 0
    configured = os.environ.get("A1_COPILOT_GATEWAY_SOCKET", "").strip()
    if not configured:
        raise ContractError("A1_COPILOT_GATEWAY_SOCKET is required")
    server = UnixServer(Path(configured), GatewayDispatcher(CopilotService(policy=policy)))
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
