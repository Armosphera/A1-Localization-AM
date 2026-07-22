"""Command-line boundary for the disabled-by-default WhatsApp bridge."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .activation import (
    MAX_COMPONENT_BUNDLE_BYTES,
    ActivationError,
    load_activation,
    release_binding_from_tuple,
    trusted_file_sha256,
)
from .linux_certification import LinuxCertificationError
from .registry import RegistryError, load_registry, read_private_file
from .sender import PermanentSendError, load_access_token
from .server import ServerError, UnixWebhookServer, serve
from .store import InboxStore, StoreError
from .worker import build_worker


def _path(value: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise argparse.ArgumentTypeError("path must be absolute")
    return path


def _secret(path: Path, *, label: str, minimum: int, maximum: int) -> bytes:
    payload = read_private_file(path, label=label, maximum_bytes=maximum).rstrip(b"\r\n")
    if not minimum <= len(payload) <= maximum or b"\x00" in payload or b"\n" in payload or b"\r" in payload:
        raise RegistryError(f"{label} is invalid")
    return payload


def _verify_token(path: Path) -> str:
    payload = _secret(path, label="WhatsApp verify token", minimum=16, maximum=512)
    try:
        token = payload.decode("ascii")
    except UnicodeDecodeError as exc:
        raise RegistryError("WhatsApp verify token is invalid") from exc
    if any(character.isspace() or not character.isprintable() for character in token):
        raise RegistryError("WhatsApp verify token is invalid")
    return token


def _common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--registry", required=True, type=_path)
    parser.add_argument("--activation", required=True, type=_path)
    parser.add_argument("--activation-public-key", required=True, type=_path)
    parser.add_argument("--contract", required=True, type=_path)
    parser.add_argument("--release-tuple", required=True, type=_path)
    parser.add_argument("--evidence-dir", required=True, type=_path)
    parser.add_argument("--customer-profile-id", required=True)
    parser.add_argument("--peer-uid", required=True, type=int)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="a1-whatsapp-bridge")
    subparsers = parser.add_subparsers(dest="command", required=True)

    check = subparsers.add_parser("check", help="validate configuration without opening a socket or provider")
    _common(check)
    check.add_argument("--scope", choices=("registration", "production"), default="registration")
    check.add_argument("--component-bundle", type=_path)
    check.add_argument("--gateway-socket")

    registration = subparsers.add_parser("serve-registration", help="serve only Meta's GET challenge")
    _common(registration)
    registration.add_argument("--socket", required=True, type=_path)
    registration.add_argument("--verify-token-file", required=True, type=_path)

    webhook = subparsers.add_parser("serve-webhook", help="serve signed webhook POSTs after production activation")
    _common(webhook)
    webhook.add_argument("--socket", required=True, type=_path)
    webhook.add_argument("--verify-token-file", required=True, type=_path)
    webhook.add_argument("--app-secret-file", required=True, type=_path)
    webhook.add_argument("--database", required=True, type=_path)
    webhook.add_argument("--component-bundle", required=True, type=_path)
    webhook.add_argument("--gateway-socket", required=True)

    worker = subparsers.add_parser("worker-once", help="process at most one inbound and one outbound message")
    _common(worker)
    worker.add_argument("--database", required=True, type=_path)
    worker.add_argument("--access-token-file", required=True, type=_path)
    worker.add_argument("--gateway-socket", required=True, type=_path)
    worker.add_argument("--component-bundle", required=True, type=_path)

    status = subparsers.add_parser("status", help="print non-sensitive local evidence counts")
    _common(status)
    status.add_argument("--database", required=True, type=_path)
    status.add_argument("--component-bundle", required=True, type=_path)
    status.add_argument("--gateway-socket", required=True)

    runtime = subparsers.add_parser("emit-linux-runtime-receipt", help=argparse.SUPPRESS)
    runtime.add_argument("--bridge-root", required=True, type=_path)
    runtime.add_argument("--agent-root", required=True, type=_path)
    runtime.add_argument("--lock", required=True, type=_path)
    runtime.add_argument("--lock-digest", required=True, type=_path)
    runtime.add_argument("--requirements", required=True, type=_path)
    return parser


def _load_common(args: argparse.Namespace, *, scope: str):  # noqa: ANN202
    registry = load_registry(args.registry)
    contract_sha256 = trusted_file_sha256(args.contract, label="WhatsApp API contract")
    release = release_binding_from_tuple(args.release_tuple)
    component_path = getattr(args, "component_bundle", None)
    gateway_socket = getattr(args, "gateway_socket", None)
    if scope == "registration":
        if component_path is not None or gateway_socket is not None:
            raise ActivationError("WhatsApp registration cannot bind production component or gateway inputs")
        component_sha256 = None
    else:
        if component_path is None or gateway_socket is None:
            raise ActivationError("WhatsApp production component and gateway inputs are required")
        component_sha256 = trusted_file_sha256(
            component_path,
            label="WhatsApp signed component bundle",
            maximum=MAX_COMPONENT_BUNDLE_BYTES,
        )
    activation = load_activation(
        args.activation,
        args.activation_public_key,
        registry=registry,
        contract_sha256=contract_sha256,
        bridge_version=__version__,
        required_scope=scope,
        customer_profile_id=args.customer_profile_id,
        release=release,
        evidence_dir=args.evidence_dir,
        expected_peer_uid=args.peer_uid,
        gateway_socket=str(gateway_socket) if gateway_socket is not None else None,
        component_bundle_sha256=component_sha256,
    )
    return registry, activation


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "emit-linux-runtime-receipt":
            from .linux_certification import collect_linux_runtime_receipt, load_linux_certification_lock

            lock, _lock_sha256 = load_linux_certification_lock(
                args.lock,
                args.lock_digest,
                bridge_root=args.bridge_root,
                agent_root=args.agent_root,
                requirements_path=args.requirements,
            )
            receipt = collect_linux_runtime_receipt(
                bridge_root=args.bridge_root,
                agent_root=args.agent_root,
                lock=lock,
            )
            sys.stdout.buffer.write(json.dumps(receipt, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())
            return 0
        required_scope = (
            args.scope
            if args.command == "check"
            else "registration"
            if args.command == "serve-registration"
            else "production"
        )
        registry, activation = _load_common(args, scope=required_scope)
        if args.command == "check":
            print(
                json.dumps(
                    {
                        "bridge_version": __version__,
                        "customer_profile_id": activation.customer_profile_id,
                        "production_enabled": activation.production_enabled,
                        "scope": activation.scope,
                        "status": "PASS",
                    },
                    sort_keys=True,
                )
            )
            return 0
        if args.command == "serve-registration":
            server = UnixWebhookServer(
                args.socket,
                activation=activation,
                registry=registry,
                verify_token=_verify_token(args.verify_token_file),
                app_secret=None,
                store=None,
                production_mode=False,
            )
            serve(server)
            return 0
        if args.command == "serve-webhook":
            app_secret = _secret(
                args.app_secret_file,
                label="WhatsApp app secret",
                minimum=16,
                maximum=16_384,
            )
            with InboxStore(args.database) as store:
                server = UnixWebhookServer(
                    args.socket,
                    activation=activation,
                    registry=registry,
                    verify_token=_verify_token(args.verify_token_file),
                    app_secret=app_secret,
                    store=store,
                    production_mode=True,
                )
                serve(server)
            return 0
        if not args.database.exists() or args.database.is_symlink():
            raise StoreError("WhatsApp inbox does not exist")
        with InboxStore(args.database) as store:
            if args.command == "status":
                print(
                    json.dumps(
                        {
                            "counts": store.counts(),
                            "privacy": store.privacy_status(),
                            "status": "PASS",
                        },
                        sort_keys=True,
                    )
                )
                return 0
            access_token = load_access_token(args.access_token_file)
            worker = build_worker(
                store=store,
                registry=registry,
                activation=activation,
                gateway_socket=args.gateway_socket,
                access_token=access_token,
            )
            results = worker.run_once()
            print(json.dumps({"actions": [item.action for item in results], "status": "PASS"}, sort_keys=True))
            return 0
    except (
        ActivationError,
        LinuxCertificationError,
        PermanentSendError,
        RegistryError,
        ServerError,
        StoreError,
    ) as exc:
        print(f"a1-whatsapp-bridge: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
