"""Run the governed A1 Telegram bridge against local A1 services."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from a1_agent import A1Agent
from a1_agent.gateway_client import GatewayClient

from . import __version__
from .activation import (
    ActivationError,
    features_for_registry,
    load_activation,
    registry_sha256,
    release_binding_from_tuple,
    token_bot_id,
    validate_contract,
)
from .bridge import Bridge, BridgePaths
from .registry import RegistryError, load_registry
from .secure_state import SecureStateError, read_secret_text
from .transport import TelegramTransport, TransportError

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONTRACT = ROOT / "data/governance/telegram_bridge_contract_v1.json"
DEFAULT_RELEASE_TUPLE = ROOT / "release/a1-suite-release-tuple.json"
RUNTIME_MODES = ("disabled", "development", "production")


def _environment_boolean(name: str, *, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    normalized = raw.strip().lower()
    if normalized not in {"true", "false"}:
        raise SecureStateError(f"{name} must be true or false")
    return normalized == "true"


def _token(runtime_mode: str = "development") -> str:
    token_file = os.environ.get("A1_TELEGRAM_BOT_TOKEN_FILE", "").strip()
    if token_file:
        if os.environ.get("A1_TELEGRAM_BOT_TOKEN", "").strip():
            raise SecureStateError("Telegram token file and environment value cannot both be configured")
        return read_secret_text(Path(token_file), label="Telegram bot token")
    token = os.environ.get("A1_TELEGRAM_BOT_TOKEN", "").strip()
    development_override = _environment_boolean("A1_TELEGRAM_ALLOW_ENV_SECRETS_FOR_DEVELOPMENT")
    if token and runtime_mode == "development" and development_override:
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


def _required_path(parser: argparse.ArgumentParser, value: Path | None, label: str) -> Path:
    if value is None or not value.is_absolute():
        parser.error(f"{label} must be an absolute path in production")
    return value


def _production_activation(
    parser: argparse.ArgumentParser,
    arguments: argparse.Namespace,
    registry,
    token: str,
) -> bool:
    if _environment_boolean("A1_TELEGRAM_ALLOW_DEVELOPMENT_RUNTIME"):
        parser.error("Telegram development runtime override is forbidden in production")
    if _environment_boolean("A1_TELEGRAM_ALLOW_ENV_SECRETS_FOR_DEVELOPMENT"):
        parser.error("Telegram environment-secret override is forbidden in production")
    if _environment_boolean("A1_TELEGRAM_PRODUCTION_ENABLED"):
        parser.error("direct Telegram production booleans are not authoritative")

    receipt = _required_path(parser, arguments.activation_receipt, "--activation-receipt")
    public_key = _required_path(parser, arguments.activation_public_key, "--activation-public-key")
    evidence_dir = _required_path(parser, arguments.evidence_dir, "--evidence-dir")
    registry_path = _required_path(parser, arguments.registry, "--registry")
    contract_path = _required_path(parser, arguments.contract, "--contract")
    release_tuple = _required_path(parser, arguments.release_tuple, "--release-tuple")
    if not arguments.customer_profile_id:
        parser.error("--customer-profile-id is required in production")
    if arguments.socket is None:
        parser.error("--socket is required in production")

    contract_sha256 = validate_contract(contract_path, bridge_version=__version__)
    release = release_binding_from_tuple(release_tuple)
    features = features_for_registry(registry, voice_enabled=arguments.voice_enabled)
    activation = load_activation(
        receipt,
        public_key,
        customer_profile_id=arguments.customer_profile_id,
        bot_id=token_bot_id(token),
        identity_registry_sha256=registry_sha256(registry_path),
        contract_sha256=contract_sha256,
        bridge_version=__version__,
        audit_retention_days=arguments.audit_retention_days,
        gateway_socket=str(arguments.socket),
        features=features,
        release=release,
        evidence_dir=evidence_dir,
    )
    return activation.features["voice"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--runtime-mode",
        choices=RUNTIME_MODES,
        default=os.environ.get("A1_TELEGRAM_RUNTIME_MODE", "disabled"),
    )
    parser.add_argument("--registry", type=Path, default=os.environ.get("A1_TELEGRAM_REGISTRY", "") or None)
    parser.add_argument(
        "--state-dir",
        type=Path,
        default=os.environ.get("A1_TELEGRAM_STATE_DIR", "/var/lib/a1-telegram-bridge"),
    )
    parser.add_argument(
        "--audit-key",
        type=Path,
        default=os.environ.get("A1_TELEGRAM_AUDIT_KEY_FILE", "") or None,
    )
    parser.add_argument(
        "--audit-retention-days",
        type=_retention_days,
        default=os.environ.get("A1_TELEGRAM_AUDIT_RETENTION_DAYS", "30"),
    )
    parser.add_argument("--socket", type=Path, default=os.environ.get("A1_COPILOT_GATEWAY_SOCKET") or None)
    parser.add_argument(
        "--voice-enabled",
        action=argparse.BooleanOptionalAction,
        default=None,
    )
    parser.add_argument(
        "--activation-receipt",
        type=Path,
        default=os.environ.get("A1_TELEGRAM_ACTIVATION_RECEIPT", "") or None,
    )
    parser.add_argument(
        "--activation-public-key",
        type=Path,
        default=os.environ.get("A1_TELEGRAM_ACTIVATION_PUBLIC_KEY", "") or None,
    )
    parser.add_argument(
        "--evidence-dir",
        type=Path,
        default=os.environ.get("A1_TELEGRAM_EVIDENCE_DIR", "") or None,
    )
    parser.add_argument(
        "--customer-profile-id",
        default=os.environ.get("A1_TELEGRAM_CUSTOMER_PROFILE_ID", ""),
    )
    parser.add_argument(
        "--contract",
        type=Path,
        default=Path(os.environ.get("A1_TELEGRAM_CONTRACT", str(DEFAULT_CONTRACT))),
    )
    parser.add_argument(
        "--release-tuple",
        type=Path,
        default=Path(os.environ.get("A1_TELEGRAM_RELEASE_TUPLE", str(DEFAULT_RELEASE_TUPLE))),
    )
    parser.add_argument("--once", action="store_true", help="serve one poll batch and exit (smoke test)")
    arguments = parser.parse_args(argv)

    if arguments.runtime_mode == "disabled":
        parser.error("Telegram runtime is disabled; select an explicitly approved runtime mode")
    try:
        if arguments.voice_enabled is None:
            arguments.voice_enabled = _environment_boolean("A1_TELEGRAM_VOICE_ENABLED")
        if arguments.runtime_mode == "development" and not _environment_boolean(
            "A1_TELEGRAM_ALLOW_DEVELOPMENT_RUNTIME"
        ):
            raise SecureStateError("Telegram development runtime requires its explicit local override")
        if not arguments.registry:
            parser.error("--registry (or A1_TELEGRAM_REGISTRY) is required")
        if not arguments.audit_key:
            parser.error("--audit-key (or A1_TELEGRAM_AUDIT_KEY_FILE) is required")
        registry = load_registry(arguments.registry)
        if not registry:
            parser.error("identity registry has no telegram entries; refusing to start")
        token = _token(arguments.runtime_mode)
        voice_enabled = arguments.voice_enabled
        if arguments.runtime_mode == "production":
            voice_enabled = _production_activation(parser, arguments, registry, token)
        transport = TelegramTransport(token)
        state = Path(arguments.state_dir)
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
            voice_enabled=voice_enabled,
        )
    except (ActivationError, RegistryError, SecureStateError, TransportError) as exc:
        parser.error(str(exc))
    print(
        f"a1-telegram-bridge: serving {len(registry)} identity(ies) in {arguments.runtime_mode} mode",
        file=sys.stderr,
        flush=True,
    )
    if arguments.once:
        print(f"served {bridge.poll_once()} message(s)", file=sys.stderr)
        return 0
    bridge.run_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
